"""Reconciliation settles a return against its own invoice, with no Journal Entry.

A return made against an already paid invoice gets "Update Outstanding for Self"
ticked by ERPNext, so it keeps its own minus outstanding. ERPNext would match it
with a Credit Note / Debit Note Journal Entry that puts the credit on another
open invoice.

Here, every reconciliation (Payment Reconciliation screen, Process Payment
Reconciliation, Bulk Payment Reconciliation) does this for each such return:

1. Unreconcile the Payment Entries linked to the return's own invoice, newest
   posting date first, until they cover the return.
2. Link the return to that invoice: its ledger rows point at the invoice, the
   same way ERPNext books a return when "Update Outstanding for Self" is off.
3. Link the freed Payment Entries back to the invoice, oldest first, for only
   what the invoice still owes. The rest stays on them as the party's advance.

Returns are kept out of ERPNext's own matching, so a Credit Note / Debit Note
Journal Entry is never made. A return that cannot be settled stays open.
"""

import frappe
from erpnext.accounts.doctype.payment_reconciliation.payment_reconciliation import PaymentReconciliation
from erpnext.accounts.doctype.unreconcile_payment.unreconcile_payment import get_linked_payments_for_doc
from erpnext.accounts.utils import reconcile_against_document, update_voucher_outstanding
from frappe.utils import flt

RETURN_DOCTYPES = ("Sales Invoice", "Purchase Invoice")
INVOICE_OF = {"Customer": "Sales Invoice", "Supplier": "Purchase Invoice"}
PARTY_FIELD = {"Sales Invoice": "customer", "Purchase Invoice": "supplier"}
ACCOUNT_FIELD = {"Sales Invoice": "debit_to", "Purchase Invoice": "credit_to"}

# Amounts below this are treated as zero.
TOLERANCE = 0.01
# A return a few paisa bigger than its unpaid invoice (rounding) unlinks no payment.
ROUNDING_DIFFERENCE = 1


class AvinashPaymentReconciliation(PaymentReconciliation):
	"""Settles returns against their own invoice before fetching entries, and
	never matches a return with a Journal Entry."""

	def get_unreconciled_entries(self):
		if self.party_type in INVOICE_OF:
			settle_open_returns(
				self.company,
				self.party_type,
				self.party,
				self.receivable_payable_account,
				from_date=self.from_payment_date,
				to_date=self.to_payment_date,
			)

		super().get_unreconciled_entries()

		# A return still open here could only be matched by a Journal Entry.
		self.set("payments", [p for p in self.payments if p.reference_type not in RETURN_DOCTYPES])

	def reconcile_allocations(self, skip_ref_details_update_for_pe=False):
		# Allocations saved earlier (Process Payment Reconciliation Log) may still hold returns.
		self.set("allocation", [row for row in self.allocation if row.reference_type not in RETURN_DOCTYPES])
		super().reconcile_allocations(skip_ref_details_update_for_pe=skip_ref_details_update_for_pe)


def open_returns(company, party_type, party=None, account=None, from_date=None, to_date=None):
	"""Submitted returns made against an invoice that hold their own minus
	outstanding ("Update Outstanding for Self" ticked)."""
	doctype = INVOICE_OF[party_type]
	party_field = PARTY_FIELD[doctype]
	account_field = ACCOUNT_FIELD[doctype]

	conditions = ""
	values = {"company": company}
	if party:
		conditions += f" AND `{party_field}` = %(party)s"
		values["party"] = party
	if account:
		conditions += f" AND `{account_field}` = %(account)s"
		values["account"] = account
	if from_date:
		conditions += " AND posting_date >= %(from_date)s"
		values["from_date"] = from_date
	if to_date:
		conditions += " AND posting_date <= %(to_date)s"
		values["to_date"] = to_date
	if doctype == "Sales Invoice":
		# POS returns are paid back at the counter, not reconciled.
		conditions += " AND is_pos = 0"

	return frappe.db.sql(
		f"""
		SELECT name, `{party_field}` AS party
		FROM `tab{doctype}`
		WHERE docstatus = 1 AND is_return = 1 AND update_outstanding_for_self = 1
			AND IFNULL(return_against, '') != '' AND company = %(company)s
			AND outstanding_amount < 0
			{conditions}
		ORDER BY posting_date, creation
		""",
		values,
		as_dict=True,
	)


def parties_with_open_returns(company, party_type, only_parties=None, from_date=None):
	"""Party IDs that have a return open_returns would pick up."""
	if party_type not in INVOICE_OF:
		return set()
	parties = {r.party for r in open_returns(company, party_type, from_date=from_date)}
	if only_parties is not None:
		parties &= set(only_parties)
	return parties


def settle_open_returns(company, party_type, party, account, from_date=None, to_date=None):
	"""Settle each open return of the party. A return that fails is rolled back
	on its own and stays open."""
	doctype = INVOICE_OF[party_type]
	for row in open_returns(company, party_type, party, account, from_date, to_date):
		frappe.db.savepoint("settle_return")
		try:
			settle_return(doctype, row.name)
		except Exception:
			frappe.db.rollback(save_point="settle_return")
			frappe.log_error(title=f"Return {row.name} not settled against its invoice")


def settle_return(doctype, name):
	"""Settle one return against its own invoice. Does nothing when it can't."""
	ret = frappe.get_doc(doctype, name)
	party_type = "Customer" if doctype == "Sales Invoice" else "Supplier"
	party = ret.get(PARTY_FIELD[doctype])
	account = ret.get(ACCOUNT_FIELD[doctype])
	invoice = frappe.get_doc(doctype, ret.return_against)

	if not can_settle(ret, invoice, party, account):
		return

	return_amount = abs(flt(ret.outstanding_amount))
	invoice_due = invoice_outstanding(invoice, party_type, party, account)
	room_needed = flt(return_amount - max(invoice_due, 0))

	# Newest payments first, until they cover the return.
	picked = []
	freed = 0
	if room_needed >= ROUNDING_DIFFERENCE:
		for payment in linked_payment_entries(invoice, account):
			if freed >= room_needed - TOLERANCE:
				break
			picked.append(payment)
			freed += payment.allocated_amount

		if freed < room_needed - TOLERANCE:
			return

	for payment in picked:
		unreconcile_payment(invoice, payment.name)

	point_return_at_invoice(ret, invoice, party_type, party, account)

	# Link the freed payments back, oldest first, for only what the invoice owes.
	still_owed = invoice_outstanding(invoice, party_type, party, account)
	for payment in reversed(picked):
		if still_owed <= TOLERANCE:
			break
		amount = min(still_owed, payment.allocated_amount)
		link_payment(invoice, payment.name, amount, party_type, party, account)
		still_owed = flt(still_owed - amount)


def can_settle(ret, invoice, party, account):
	"""The invoice is a submitted invoice of the same party, account and company,
	and no part of the return is used yet."""
	if invoice.docstatus != 1 or invoice.is_return or invoice.company != ret.company:
		return False
	if invoice.get(PARTY_FIELD[invoice.doctype]) != party:
		return False
	if invoice.get(ACCOUNT_FIELD[invoice.doctype]) != account:
		return False

	full_amount = abs(flt(ret.rounded_total) or flt(ret.grand_total))
	if abs(abs(flt(ret.outstanding_amount)) - full_amount) > TOLERANCE:
		return False

	# A refund or journal already pointing at the return.
	used = frappe.db.exists(
		"Payment Ledger Entry",
		{
			"against_voucher_type": ret.doctype,
			"against_voucher_no": ret.name,
			"voucher_no": ["!=", ret.name],
			"delinked": 0,
		},
	)
	return not used


def invoice_outstanding(invoice, party_type, party, account):
	"""The invoice's outstanding from the Payment Ledger (positive = still owed)."""
	return flt(
		frappe.db.sql(
			"""
			SELECT SUM(amount_in_account_currency) FROM `tabPayment Ledger Entry`
			WHERE against_voucher_type = %s AND against_voucher_no = %s AND delinked = 0
				AND account = %s AND party_type = %s AND party = %s
			""",
			(invoice.doctype, invoice.name, account, party_type, party),
		)[0][0]
	)


def linked_payment_entries(invoice, account):
	"""Payment Entries linked to the invoice, newest posting date first."""
	links = [
		row
		for row in get_linked_payments_for_doc(invoice.company, invoice.doctype, invoice.name)
		if row.reference_doctype == "Payment Entry" and row.account == account
	]
	if not links:
		return []

	dates = {
		pe.name: pe
		for pe in frappe.get_all(
			"Payment Entry",
			filters={"name": ["in", [row.reference_name for row in links]]},
			fields=["name", "posting_date", "creation"],
		)
	}
	payments = [
		frappe._dict(
			name=row.reference_name,
			allocated_amount=flt(row.allocated_amount),
			posting_date=dates[row.reference_name].posting_date,
			creation=dates[row.reference_name].creation,
		)
		for row in links
	]
	return sorted(payments, key=lambda p: (p.posting_date, p.creation), reverse=True)


def unreconcile_payment(invoice, payment_entry):
	"""Remove the payment's link to this invoice (its other links stay), with
	ERPNext's Unreconcile Payment."""
	doc = frappe.new_doc("Unreconcile Payment")
	doc.company = invoice.company
	doc.voucher_type = "Payment Entry"
	doc.voucher_no = payment_entry
	doc.add_references()
	doc.allocations = [
		row
		for row in doc.allocations
		if row.reference_doctype == invoice.doctype and row.reference_name == invoice.name
	]
	doc.flags.ignore_permissions = True
	doc.insert()
	doc.submit()


def point_return_at_invoice(ret, invoice, party_type, party, account):
	"""Book the return against its invoice, as ERPNext does when "Update
	Outstanding for Self" is off: the return's party rows in the General Ledger
	and Payment Ledger point at the invoice instead of the return itself."""
	values = {
		"inv_type": invoice.doctype,
		"inv": invoice.name,
		"ret_type": ret.doctype,
		"ret": ret.name,
		"account": account,
		"party_type": party_type,
		"party": party,
	}
	frappe.db.sql(
		"""
		UPDATE `tabGL Entry`
		SET against_voucher_type = %(inv_type)s, against_voucher = %(inv)s
		WHERE voucher_type = %(ret_type)s AND voucher_no = %(ret)s AND is_cancelled = 0
			AND account = %(account)s AND party_type = %(party_type)s AND party = %(party)s
			AND against_voucher = %(ret)s
		""",
		values,
	)
	frappe.db.sql(
		"""
		UPDATE `tabPayment Ledger Entry`
		SET against_voucher_type = %(inv_type)s, against_voucher_no = %(inv)s
		WHERE voucher_type = %(ret_type)s AND voucher_no = %(ret)s AND delinked = 0
			AND account = %(account)s AND party_type = %(party_type)s AND party = %(party)s
			AND against_voucher_no = %(ret)s
		""",
		values,
	)

	ret.db_set({"update_outstanding_for_self": 0, "outstanding_amount": 0}, update_modified=False)
	ret.reload()
	ret.set_status(update=True)
	update_voucher_outstanding(invoice.doctype, invoice.name, account, party_type, party)


def link_payment(invoice, payment_entry, amount, party_type, party, account):
	"""Link `amount` of the payment's unallocated money to the invoice, through
	ERPNext's own reconciliation step."""
	pe = frappe.get_doc("Payment Entry", payment_entry)
	unallocated = flt(pe.unallocated_amount)
	entry = frappe._dict(
		{
			"voucher_type": "Payment Entry",
			"voucher_no": payment_entry,
			"voucher_detail_no": None,
			"against_voucher_type": invoice.doctype,
			"against_voucher": invoice.name,
			"account": account,
			"exchange_rate": invoice.conversion_rate,
			"party_type": party_type,
			"party": party,
			"is_advance": pe.book_advance_payments_in_separate_party_account,
			"dr_or_cr": "credit_in_account_currency" if party_type == "Customer" else "debit_in_account_currency",
			"unreconciled_amount": unallocated,
			"unadjusted_amount": unallocated,
			"allocated_amount": flt(amount),
			"difference_amount": 0,
			"difference_account": None,
			"difference_posting_date": None,
			"cost_center": None,
		}
	)
	reconcile_against_document([entry])
