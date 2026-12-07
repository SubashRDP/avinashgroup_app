"""Sales Invoice doc_events for the CBMS integration.

Non-negotiable rule: nothing here may ever block or fail a Sales Invoice submission. Every
code path inside the transaction does fast, local, non-throwing work. The one network call —
the realtime first send — runs only after the transaction commits (frappe.db.after_commit),
is capped at SUBMIT_SEND_TIMEOUT seconds, and on anything but success hands off to the
background queue and the retry cron.

This hook is also the ONLY place a CBMS Bill / CBMS Bill Return is ever created. No scheduled
job creates them, because reporting a bill to IRD cannot be undone (once Synced, `before_cancel`
refuses to let the invoice be cancelled). Which invoices get reported must therefore follow
deterministically from which invoices were submitted, rather than from when a cron ran and what
the config said at that instant.

The cost of that guarantee: if this hook fails, the invoice has no CBMS Bill and nothing will
create one behind your back. The failure is logged to the Error Log and the gap must be closed
by an explicit, operator-initiated backfill.
"""

import frappe
from frappe.utils import flt
from frappe.utils.nestedset import get_ancestors_of

from avinashgroup_app.custom_code.CBMS import utils
from avinashgroup_app.custom_code.CBMS.activity_log import log_cbms_activity
from avinashgroup_app.custom_code.CBMS.api_client import send_bill_to_cbms, send_return_to_cbms


def get_cbms_config(company):
	"""The enabled CBMS Config for a company, or None."""
	name = frappe.db.exists("CBMS Config", {"company": company, "enable_cbms": 1})
	return frappe.get_doc("CBMS Config", name) if name else None


def in_cbms_scope(config, posting_date):
	"""Only invoices posted ON or AFTER the company's CBMS go-live date
	(Send From Date, inclusive) are ever synced — no retroactive reporting of
	historical invoices that predate go-live."""
	if not config.enable_from_date:
		return False
	return frappe.utils.getdate(posting_date) >= frappe.utils.getdate(config.enable_from_date)


def _ird_locked(doc):
	"""True when the invoice falls under IRD e-billing: its company has an enabled
	CBMS Config and the posting date is on/after the go-live cutoff
	(enable_from_date). Such invoices are immutable — no cancel, no delete."""
	config = get_cbms_config(doc.company)
	return bool(config and in_cbms_scope(config, doc.posting_date))


def onload(doc, method=None):
	"""Tell the desk form whether this invoice is IRD-locked so it can hide the
	Cancel/Delete menu entries (sales_invoice.js). The server-side blocks below
	are the real enforcement."""
	doc.set_onload("ird_locked", _ird_locked(doc))


def on_trash(doc, method=None):
	if frappe.flags.in_install or frappe.flags.in_uninstall or frappe.flags.in_migrate:
		return
	if _ird_locked(doc):
		frappe.throw(
			frappe._(
				"Sales Invoice {0} is under IRD e-billing (on/after the CBMS cutoff date) "
				"and cannot be deleted: its invoice number is already consumed and the "
				"IRD numbering sequence must have no gaps."
			).format(doc.name)
		)


def is_export_invoice(sales_invoice):
	"""Export per the IRD mapping spec: customer territory outside Nepal, or invoice
	currency other than NPR."""
	if (sales_invoice.currency or "NPR") != "NPR":
		return True
	territory = frappe.db.get_value("Customer", sales_invoice.customer, "territory")
	# No territory / the "All Territories" root = unspecified, treated as domestic.
	if not territory or territory in ("Nepal", "All Territories"):
		return False
	return "Nepal" not in (get_ancestors_of("Territory", territory) or [])


def _invoice_vat(sales_invoice):
	"""The VAT booked on the invoice: the header custom_total_vat_amount that
	salesinvoice_taxes maintains on every save (the sum of the per-line VAT), else
	the VAT-account tax rows for a document that predates the custom fields."""
	booked = flt(sales_invoice.get("custom_total_vat_amount"))
	if booked:
		return booked
	return sum(
		flt(row.base_tax_amount)
		for row in (sales_invoice.taxes or [])
		if (row.account_head or "").upper().startswith("VAT")
	)


def build_cbms_fields(sales_invoice):
	"""Field mapping shared by CBMS Bill and CBMS Bill Return, from a submitted Sales
	Invoice.

	The amounts are READ from the totals salesinvoice_taxes already saved on the
	invoice, not recomputed here, so the bill always says what the invoice says:

	- custom_total_amount_including_excise: sum of line custom_total (net + excise)
	- custom_total_vat_amount: sum of line VAT
	- custom_total_excise_amount: sum of line excise
	- base_grand_total / base_discount_amount: core, in company currency (NPR)

	The only split worked out here is which part of the sales value is zero-rated
	(lines with VAT Apply On = "VAT 0%"); the invoice has no header total for it.
	On a domestic invoice that part is tax_exempted_sales, on an export invoice it
	is export_sales. Lines that carry VAT stay taxable either way, with the VAT
	the invoice booked, so taxable and VAT never contradict each other.

	All amounts are reported positive; a return's sign is carried by it being a
	CBMS Bill Return.
	"""
	customer_pan = frappe.db.get_value("Customer", sales_invoice.customer, "tax_id")
	seller_pan = frappe.get_cached_value("Company", sales_invoice.company, "tax_id")

	excise = flt(sales_invoice.get("custom_total_excise_amount"))
	# custom_total_amount_including_excise is 0 only on a document saved before the
	# custom fields existed; net + excise is what it would have held.
	sales_value = flt(sales_invoice.get("custom_total_amount_including_excise")) or (
		flt(sales_invoice.base_net_total) + excise
	)
	zero_rated = sum(
		flt(item.get("custom_total")) or flt(item.base_net_amount)
		for item in sales_invoice.items
		if item.get("custom_vat_apply_on") == "VAT 0%"
	)
	# The base the excise sits on: net amount (after discount, company currency)
	# of the lines that carry excise.
	excisable_amount = sum(
		flt(item.base_net_amount)
		for item in sales_invoice.items
		if flt(item.get("custom_excise_value"))
	)

	if is_export_invoice(sales_invoice):
		export_sales, exempt_sales = zero_rated, 0
	else:
		export_sales, exempt_sales = 0, zero_rated

	return {
		"company": sales_invoice.company,
		"sales_invoice": sales_invoice.name,
		"buyer_name": sales_invoice.customer_name or sales_invoice.customer,
		"buyer_pan": customer_pan or "",
		"seller_pan": seller_pan or "",
		"fiscal_year": utils.cbms_fiscal_year(sales_invoice.posting_date, sales_invoice.company),
		# Stamped from the INVOICE, not the session: a bill can be written by the
		# retry scheduler or a backfill run long after the clerk entered the
		# invoice, and the annexure's "Entered By" means the clerk.
		#
		# custom_created_by ahead of owner, because owner is NOT the clerk here —
		# invoices created through the API carry the API user (Administrator on
		# every one of avinas1's 48,837 invoices) while custom_created_by, the
		# app-wide audit field, holds the person. owner is only the fallback for
		# a site without that field.
		"created_by": utils.user_display_name(
			sales_invoice.get("custom_created_by") or sales_invoice.owner
		),
		# Excludes exempt sales; the Materialized reports add them back
		# (total_sales + tax_exempted_sales = the invoice's grand total).
		"total_sales": flt(abs(flt(sales_invoice.base_grand_total)) - abs(exempt_sales), 2),
		"taxable_sales_vat": flt(abs(sales_value - zero_rated), 2),
		"vat": flt(abs(_invoice_vat(sales_invoice)), 2),
		"tax_exempted_sales": flt(abs(exempt_sales), 2),
		"export_sales": flt(abs(export_sales), 2),
		"excisable_amount": flt(abs(excisable_amount), 2),
		"excise": flt(abs(excise), 2),
		# Whichever way the discount was applied, core has already spread it into
		# the lines' net amounts; this reports how much it was.
		"discount": flt(abs(flt(sales_invoice.base_discount_amount)), 2),
		"datetime_client": frappe.utils.now_datetime(),
	}


def create_cbms_bill(sales_invoice):
	if frappe.db.exists("CBMS Bill", {"sales_invoice": sales_invoice.name}):
		return None

	fields = build_cbms_fields(sales_invoice)
	fields.update(
		{
			"invoice_number": utils.cbms_invoice_number(sales_invoice),
			"invoice_date": sales_invoice.posting_date,
			"invoice_date_bs": utils.bs_date_str(sales_invoice.posting_date),
		}
	)
	doc = frappe.get_doc({"doctype": "CBMS Bill", **fields})
	doc.insert(ignore_permissions=True)
	return doc


def create_cbms_bill_return(sales_invoice):
	if frappe.db.exists("CBMS Bill Return", {"sales_invoice": sales_invoice.name}):
		return None

	if not sales_invoice.return_against:
		# Standalone credit note with no original invoice — nothing to reference.
		return None

	# The original invoice's branch-wise number, straight from its branch field —
	# falling back to the invoice name when the field is absent on this site or
	# blank on legacy data (mirrors utils.cbms_invoice_number, so this always
	# matches the invoice_number the original's CBMS Bill was created with).
	# send_return_to_cbms still holds this return until the original's CBMS Bill
	# is Synced, so ordering is unchanged.
	original_invoice_number = sales_invoice.return_against
	if frappe.get_meta("Sales Invoice").has_field("custom_branch_name"):
		original_invoice_number = (
			frappe.db.get_value("Sales Invoice", sales_invoice.return_against, "custom_branch_name")
			or sales_invoice.return_against
		)

	fields = build_cbms_fields(sales_invoice)
	fields.update(
		{
			"ref_invoice_number": original_invoice_number,
			"credit_note_number": utils.cbms_invoice_number(sales_invoice),
			"credit_note_date": sales_invoice.posting_date,
			"credit_note_date_bs": utils.bs_date_str(sales_invoice.posting_date),
			# Truncated to the Data field's 140-char limit. The invoice's reason is a
			# free-text field with no such cap, so a long narration used to abort the
			# whole insert with CharacterLengthExceededError -- the return then had no
			# CBMS record at all, which is far worse than a clipped reason.
			"reason_for_return": (
				sales_invoice.get("custom_reason_for_return") or "Goods Returned"
			)[:140],
		}
	)
	doc = frappe.get_doc({"doctype": "CBMS Bill Return", **fields})
	doc.insert(ignore_permissions=True)
	return doc


# Timeout for the realtime attempt made during the submit request itself. Kept
# well under api_client.REQUEST_TIMEOUT so a slow IRD only delays the user's
# submit response by a few seconds before the queue takes over.
SUBMIT_SEND_TIMEOUT = 5


def _first_send_after_commit(method_path, kwargs, send_now=False):
	"""Hand the new bill to IRD after the submit transaction commits.

	send_now is CBMS Settings "Send to IRD on Submit (Realtime)", one switch for
	every company.
	Off (the default): the bill goes straight to the background queue and the
	user's submit never waits on IRD. A direct send holds the submit for as long
	as IRD takes to answer, which on live stalled the desk. On: one direct
	attempt (Synced with isrealtime=true on success); anything else falls through
	to the queue. The send functions never raise, so the guards only protect the
	logging and the enqueue. If the queue itself is down, the 5-minute retry
	cron picks the record up."""
	if send_now:
		try:
			if frappe.get_attr(method_path)(**kwargs, timeout=SUBMIT_SEND_TIMEOUT):
				return
		except Exception:
			frappe.log_error(
				title="CBMS: realtime send on submit failed",
				message=frappe.get_traceback(),
			)
	try:
		frappe.enqueue(
			method_path,
			queue="default",
			timeout=300,
			**{**kwargs, "triggered_from": "Retry"},
		)
	except Exception:
		# Queue unavailable — the 5-minute retry cron will pick the record up.
		frappe.log_error(
			title="CBMS: fallback enqueue after submit failed",
			message=frappe.get_traceback(),
		)


def _send_on_submit():
	"""CBMS Settings switch. Off when unreadable (e.g. code pulled but migrate not
	yet run): the bill still goes to the queue, so nothing is lost."""
	try:
		return bool(frappe.db.get_single_value("CBMS Settings", "send_on_submit"))
	except Exception:
		return False


def on_submit(doc, method=None):
	lock_key = f"cbms_processing_{doc.name}"
	if frappe.cache().get_value(lock_key):
		return
	frappe.cache().set_value(lock_key, 1, expires_in_sec=300)

	try:
		config = get_cbms_config(doc.company)
		if not config or not in_cbms_scope(config, doc.posting_date):
			return

		if doc.is_return:
			cbms_doc = create_cbms_bill_return(doc)
			enqueue_method = "avinashgroup_app.custom_code.CBMS.api_client.send_return_to_cbms"
			enqueue_kwargs = (
				{"cbms_bill_return_name": cbms_doc.name, "triggered_from": "Submit"}
				if cbms_doc
				else None
			)
		else:
			cbms_doc = create_cbms_bill(doc)
			enqueue_method = "avinashgroup_app.custom_code.CBMS.api_client.send_bill_to_cbms"
			enqueue_kwargs = (
				{"cbms_bill_name": cbms_doc.name, "triggered_from": "Submit"} if cbms_doc else None
			)

		if not cbms_doc:
			return

		log_cbms_activity(
			cbms_doc,
			"Queued",
			details="Created on invoice submit; realtime send follows after commit",
			triggered_from="Submit",
		)
		# Whatever happens to the bill happens via frappe.db.after_commit, never
		# inside this transaction: straight to the queue when CBMS Settings
		# "Send to IRD on Submit" is off, a direct short-timeout send when on. An HTTP call
		# before commit could report an invoice to IRD (irreversible) while the
		# submit can still fail and roll back; after commit, invoice and CBMS
		# doc are durable, and a rollback discards the callback entirely, so an
		# error still means nothing happened. When the direct attempt gets
		# through, the bill is Synced with isrealtime=true. When it doesn't
		# (slow IRD, network down, held return), it falls back to the
		# background queue as a Retry (a late send must not claim realtime) and
		# the 5-minute cron keeps at it — sync_status always shows which path
		# completed.
		send_now = _send_on_submit()
		frappe.db.after_commit.add(
			lambda: _first_send_after_commit(enqueue_method, enqueue_kwargs, send_now)
		)
	except Exception:
		frappe.log_error(
			title=f"CBMS: failed to record Sales Invoice {doc.name} on submit",
			message=frappe.get_traceback(),
		)
	finally:
		frappe.cache().delete_value(lock_key)


def before_cancel(doc, method=None):
	"""Block cancelling any Sales Invoice/Return under IRD e-billing (posting date
	on/after the CBMS cutoff): an issued IRD invoice is never cancelled — it is
	reversed by a credit note. Invoices outside CBMS scope can still be cancelled,
	unless their bill somehow already reached IRD (Synced).
	"""
	if _ird_locked(doc):
		frappe.throw(
			frappe._(
				"Sales Invoice {0} is under IRD e-billing (on/after the CBMS cutoff date) "
				"and cannot be cancelled. Issue a Credit Note (Sales Return) against it instead."
			).format(doc.name)
		)

	cbms_doctype = "CBMS Bill Return" if doc.is_return else "CBMS Bill"
	sync_status = frappe.db.get_value(cbms_doctype, {"sales_invoice": doc.name}, "sync_status")
	if sync_status == "Synced":
		frappe.throw(
			frappe._(
				"{0} has already been reported to CBMS/IRD and cannot be cancelled."
			).format(doc.name)
		)
