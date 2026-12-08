"""Old-year reconcile: leave no Sales Invoice up to the last FACT year (82/83) unpaid.

The FACT migration brought sales but not the links between bills and receipts, so
thousands of old bills show outstanding even where the customer's balance is zero.
Credit control (custom_code/SalesInvoice/credit_control.py) and every ageing report
count them. Rule agreed with the user (3 Dec 2026): a bill the customer paid is linked
to that payment; whatever is still open after the year-end reversal is linked to the
reversal. Nothing dated after the last year ever takes part, so no 83/84 receipt pays
an old bill and no 83/84 bill is touched.

Two steps, run around year_end_reversal.run:

  step="pay"   BEFORE the zero. Receipts (Payment Entry, also those booked on the
               advance account) and ordinary journal credits pay the customer's bills,
               oldest bill first. Journals of JV Type "Opening Entry" (year-end
               reversals, party closing / lump entries, openings) are adjustments, not
               money, and are skipped. Linking an advance receipt makes ERPNext post
               Cr Debtors / Dr Advance on the receipt, dated in the old year. That is
               why this step must come before the zero; it refuses once a reversal of
               the last year is posted.
  step="rest"  AFTER the zero. Each customer's old balance on both accounts is then 0,
               so the open bills exactly match the unlinked credits (reversal and lump
               lines): Debtors pass links them; Advance pass links receipts still
               unallocated to the reversal's debit on the advance account. Adds no GL,
               only links.

Matching is ERPNext's own Payment Reconciliation (reconcile_allocations), driven per
customer. The oldest-first allocation is done here because ERPNext's allocate_entries
walks every invoice for every payment and is far too slow for customers with thousands
of bills. One customer is one savepoint: a customer that fails is rolled back, reported
and the run goes on. The default run reconciles everything, reports and rolls back;
commit=1 with confirm=<company name> keeps it, committing customer by customer, so a
stopped run can simply be started again.

Not called by any hook. Runbook: docs/old-year-reconcile.md
"""

import json
from contextlib import contextmanager
from collections import defaultdict

import frappe
from frappe.utils import cint, flt, now_datetime

from avinashgroup_app.scripts.year_end_reversal import REMARK

LAST_YEAR = "82/83"
JV_TYPE_ADJUSTMENT = "Opening Entry"
LOCK = "avinashgroup_old_year_reconcile"
PAISA = 0.005


class ReconcileError(frappe.ValidationError):
	"""The run stopped before touching anything, or a customer could not be reconciled."""


def run(company, step, commit=False, confirm=None, report_only=False, customers=None,
		upto=LAST_YEAR, debtors=None, advance=None, ignore_reversal=False):
	"""Reconcile old bills of `company` (abbreviation); see the module docstring for `step`.

	report_only: print what is open and stop. customers: a list or comma list, to try a few.
	ignore_reversal: run "pay" although the zero is already posted (test copies only: the
	receipt links then leave Debtors and Advance per customer off zero in the old year).
	debtors / advance: the accounts, default the company's receivable / advance received.
	"""
	commit, report_only = cint(commit), cint(report_only)
	if step not in ("pay", "rest"):
		frappe.throw('step must be "pay" (before the zero) or "rest" (after it)', ReconcileError)
	name = frappe.db.get_value("Company", {"abbr": company}) or frappe.throw(f"No company {company}", ReconcileError)
	if commit and confirm != name:
		frappe.throw(f'To keep the links pass confirm="{name}"', ReconcileError)
	if not frappe.db.sql("select get_lock(%s, 0)", LOCK)[0][0]:
		frappe.throw("Another old-year reconcile is running", ReconcileError)
	try:
		frappe.db.rollback()
		job = Job(name, company, step, upto, debtors, advance, customers)
		if not cint(ignore_reversal):
			job.check_order()
		before = job.position()
		job.print_position("Before", before)
		if report_only:
			print("\nNothing changed.")
			return dict(state="report", before=before)
		job.reconcile_all(commit)
		print("\nLeft after this step, for the customers run:")
		for k, v in job.left.items():
			print(f"  {k:<30} {v:>20,.2f}" if "amount" in k else f"  {k:<30} {int(v):>17,}")
		after = job.position() if commit else None
		if after:
			job.print_position("After", after)
		out = dict(state="committed" if commit else "trial", company=name, step=step, upto=upto,
			before=before, left=dict(job.left), after=after, linked=dict(job.linked), failed=job.failed)
		if commit:
			path = frappe.get_site_path("private", "files",
				f"old_year_reconcile_{company}_{step}_{now_datetime():%Y%m%d_%H%M%S}.json")
			with open(path, "w") as f:
				json.dump(out, f, indent=1, default=str)
			print(f"\nCOMMITTED. Log: {path}")
		else:
			frappe.db.rollback()
			print("\nTRIAL OK. Everything was rolled back; nothing is kept.")
		return out
	finally:
		frappe.db.rollback()
		frappe.db.sql("select release_lock(%s)", LOCK)


class Job:
	def __init__(self, company, abbr, step, upto, debtors, advance, customers):
		self.company, self.abbr, self.step, self.upto = company, abbr, step, upto
		fy = frappe.db.get_value("Fiscal Year", upto, ["year_start_date", "year_end_date"], as_dict=True)
		if not fy:
			frappe.throw(f"No Fiscal Year {upto}", ReconcileError)
		self.end = fy.year_end_date
		co = frappe.db.get_value("Company", company,
			["default_receivable_account", "default_advance_received_account"], as_dict=True)
		self.debtors = debtors or co.default_receivable_account
		self.advance = advance or co.default_advance_received_account
		for acc in (self.debtors, self.advance):
			if not acc or frappe.db.get_value("Account", acc, "account_type") != "Receivable":
				frappe.throw(f"{acc or 'Account'} must be a Receivable account of {company}", ReconcileError)
		if isinstance(customers, str):
			customers = [c.strip() for c in customers.split(",") if c.strip()]
		self.only = customers
		self.linked = defaultdict(lambda: [0, 0.0])  # "pass: payment type -> bill type": [links, amount]
		self.failed = []
		self.left = defaultdict(float)  # summed per customer right after its turn
		self.adjustment_jes = set(frappe.get_all("Journal Entry", {"company": company, "docstatus": 1,
			"custom_p_type": JV_TYPE_ADJUSTMENT, "posting_date": ["<=", self.end]}, pluck="name"))

	def check_order(self):
		reversed_last = frappe.db.exists("Journal Entry", {"company": self.company, "docstatus": 1,
			"user_remark": ["like", f"{REMARK} {self.upto}:%"]})
		if self.step == "pay" and reversed_last:
			frappe.throw(f'{reversed_last} already reverses {self.upto}. Step "pay" must run before the zero: '
				"linking advance receipts posts ledger rows in the old year.", ReconcileError)
		if self.step == "rest" and not reversed_last:
			frappe.throw(f'No year-end reversal of {self.upto} yet. Run step "pay", then the zero, then "rest".',
				ReconcileError)

	# ---- what is open --------------------------------------------------------------

	def position(self):
		"""Open old bills and unallocated old money, from the Payment Ledger (what ERPNext itself uses)."""
		args = dict(company=self.company, end=self.end, accounts=(self.debtors, self.advance))
		bills = frappe.db.sql("""select count(*) n, ifnull(sum(os), 0) amt, count(distinct party) parties from (
				select p.party, sum(p.amount) os from `tabPayment Ledger Entry` p
				join `tabSales Invoice` s on s.name = p.against_voucher_no
				where p.company=%(company)s and p.delinked=0 and p.party_type='Customer'
				  and p.against_voucher_type='Sales Invoice' and s.posting_date<=%(end)s and s.is_return=0
				group by p.against_voucher_no, p.party having sum(p.amount) > 0.005) t""", args, as_dict=True)[0]
		pes = frappe.db.sql("""select count(*) n, ifnull(sum(unallocated_amount), 0) amt from `tabPayment Entry`
			where company=%(company)s and docstatus=1 and party_type='Customer' and payment_type='Receive'
			  and posting_date<=%(end)s and unallocated_amount > 0.005""", args, as_dict=True)[0]
		late = frappe.db.sql("""select count(*) n, ifnull(sum(r.allocated_amount), 0) amt
			from `tabPayment Entry Reference` r join `tabPayment Entry` e on e.name = r.parent
			join `tabSales Invoice` s on s.name = r.reference_name
			where e.company=%(company)s and e.docstatus=1 and r.reference_doctype='Sales Invoice'
			  and e.posting_date > %(end)s and s.posting_date <= %(end)s""", args, as_dict=True)[0]
		stale = frappe.db.sql("""select count(*) from `tabSales Invoice` s where s.company=%(company)s
			and s.docstatus=1 and s.is_return=0 and s.posting_date<=%(end)s and abs(s.outstanding_amount - ifnull((
				select sum(p.amount) from `tabPayment Ledger Entry` p where p.delinked=0
				and p.against_voucher_type='Sales Invoice' and p.against_voucher_no=s.name), 0)) > 0.005""",
			args)[0][0]
		return dict(open_bills=bills.n, open_amount=flt(bills.amt, 2), customers=bills.parties,
			unallocated_receipts=pes.n, unallocated_amount=flt(pes.amt, 2),
			later_receipts_on_old_bills=late.n, later_amount=flt(late.amt, 2), stale_outstanding_field=stale)

	def print_position(self, label, p):
		print(f"\n{label} ({self.company}, bills and money up to {self.end}):")
		print(f"  Bills open:              {p['open_bills']:>7,}  {p['open_amount']:>20,.2f}  ({p['customers']} customers)")
		print(f"  Receipts unallocated:    {p['unallocated_receipts']:>7,}  {p['unallocated_amount']:>20,.2f}")
		print(f"  Later receipts on old bills (not changed): {p['later_receipts_on_old_bills']:,}  {p['later_amount']:,.2f}")
		print(f"  Bills whose outstanding field differs from the ledger: {p['stale_outstanding_field']:,}")

	def parties(self):
		if self.only:
			return list(self.only)
		return frappe.db.sql_list("""select distinct party from `tabPayment Ledger Entry`
			where company=%s and delinked=0 and party_type='Customer' and account in (%s, %s)
			  and posting_date<=%s order by party""", (self.company, self.debtors, self.advance, self.end))

	# ---- reconciling ---------------------------------------------------------------

	def reconcile_all(self, commit):
		real_commit = frappe.db.commit
		saved = {k: frappe.flags.get(k) for k in ("ignore_party_validation", "mute_messages", "mute_emails")}
		# Disabled / frozen customers still get their old bills linked; nothing new is billed to them.
		frappe.flags.update({"ignore_party_validation": True, "mute_messages": True, "mute_emails": True})

		def refuse(*a, **k):
			raise ReconcileError("something tried to commit during the run")

		frappe.db.commit = refuse
		# A customer with thousands of bills writes more than Frappe's 200,000 per transaction.
		frappe.db.MAX_WRITES_PER_TRANSACTION = 5_000_000
		try:
			parties = self.parties()
			print(f"\n{len(parties)} customers to look at ...")
			for i, party in enumerate(parties, 1):
				frappe.db.savepoint("oyr")
				try:
					for pass_ in self.passes():
						self.reconcile(party, *pass_)
				except Exception as e:
					frappe.db.rollback(save_point="oyr")
					self.failed.append((party, f"{type(e).__name__}: {frappe.utils.strip_html(str(e))[:300]}"))
				# Trial: what this customer would have left, then undo it. One customer per
				# transaction either way, so the database never holds the whole run uncommitted.
				for k, v in self.left_for(party).items():
					self.left[k] += v
				if commit:
					real_commit()
				else:
					frappe.db.rollback()
				if i % 25 == 0:
					print(f"  {i}/{len(parties)} done, {len(self.failed)} failed", flush=True)
		finally:
			frappe.db.commit = real_commit
			del frappe.db.MAX_WRITES_PER_TRANSACTION
			frappe.flags.update(saved)
			frappe.clear_messages()
		print("\nLinked:")
		for key, (n, amt) in sorted(self.linked.items()):
			print(f"  {key:<55} {n:>7,}  {amt:>20,.2f}")
		if self.failed:
			print(f"\nNOT reconciled ({len(self.failed)} customers, rolled back for them):")
			for party, err in self.failed:
				print(f"  {party}: {err}")

	def left_for(self, party):
		"""Old bills still open and old receipts still unallocated for one customer."""
		args = dict(company=self.company, party=party, end=self.end)
		bills = frappe.db.sql("""select count(*), ifnull(sum(os), 0) from (
				select sum(p.amount) os from `tabPayment Ledger Entry` p
				join `tabSales Invoice` s on s.name = p.against_voucher_no
				where p.company=%(company)s and p.delinked=0 and p.party_type='Customer' and p.party=%(party)s
				  and p.against_voucher_type='Sales Invoice' and s.posting_date<=%(end)s and s.is_return=0
				group by p.against_voucher_no having sum(p.amount) > 0.005) t""", args)[0]
		pes = frappe.db.sql("""select count(*), ifnull(sum(unallocated_amount), 0) from `tabPayment Entry`
			where company=%(company)s and docstatus=1 and party_type='Customer' and party=%(party)s
			  and payment_type='Receive' and posting_date<=%(end)s and unallocated_amount > 0.005""", args)[0]
		return {"bills open": bills[0], "bills open amount": flt(bills[1]),
			"receipts unallocated": pes[0], "receipts unallocated amount": flt(pes[1]),
			"customers with bills open": int(bills[0] > 0)}

	def passes(self):
		"""(account, advance account, which payments, which bills) per pass."""
		if self.step == "pay":
			return [(self.debtors, self.advance, "money", ("Sales Invoice",))]
		return [
			(self.debtors, None, "all", ("Sales Invoice", "Journal Entry")),
			(self.advance, None, "all", ("Journal Entry",)),
		]

	def reconcile(self, party, account, advance_account, which, bill_types):
		pr = frappe.get_doc("Payment Reconciliation")
		pr.update(dict(company=self.company, party_type="Customer", party=party,
			receivable_payable_account=account, default_advance_account=advance_account,
			to_invoice_date=self.end, to_payment_date=self.end, invoice_limit=0, payment_limit=0))
		pr.get_unreconciled_entries()

		payments = [p for p in pr.payments if flt(p.amount) > PAISA and self.usable(p, which)]
		# Bills first, oldest first; journal debits (other side of a reversal) after them.
		bills = sorted((b for b in pr.invoices if b.invoice_type in bill_types and flt(b.outstanding_amount) > PAISA),
			key=lambda b: (b.invoice_type != "Sales Invoice", b.invoice_date, b.invoice_number))
		if not payments or not bills:
			return

		pr.set("allocation", [])
		left = {b.invoice_number: flt(b.outstanding_amount) for b in bills}
		amount = {id(p): flt(p.amount) for p in payments}
		side = "Advance" if account == self.advance else "Debtors"

		def link(p, b, how):
			take = flt(min(amount[id(p)], left[b.invoice_number]), 2)
			pr.append("allocation", {
				"reference_type": p.reference_type, "reference_name": p.reference_name,
				"reference_row": p.reference_row, "invoice_type": b.invoice_type,
				"invoice_number": b.invoice_number, "unreconciled_amount": flt(p.amount),
				"amount": amount[id(p)], "allocated_amount": take, "difference_amount": 0,
				"exchange_rate": 1, "currency": b.currency, "cost_center": p.cost_center,
				"is_advance": p.is_advance, "gain_loss_posting_date": p.posting_date,
			})
			amount[id(p)] = flt(amount[id(p)] - take, 2)
			left[b.invoice_number] = flt(left[b.invoice_number] - take, 2)
			key = f"{side}: {self.kind(p)} -> {b.invoice_type} ({how})"
			self.linked[key][0] += 1
			self.linked[key][1] += take

		# 1. A receipt goes to its own bill: same day, same amount (cash / POS sales are one receipt per bill).
		same = defaultdict(list)
		for b in bills:
			if b.invoice_type == "Sales Invoice":
				same[(str(b.invoice_date), flt(b.outstanding_amount, 2))].append(b)
		for p in payments:
			match = same.get((str(p.posting_date), flt(p.amount, 2)))
			while match:
				b = match.pop(0)
				if left[b.invoice_number] > PAISA:
					link(p, b, "same day and amount")
					break

		# 2. What is left: oldest receipt to oldest bill.
		bi = 0
		for p in payments:
			while amount[id(p)] > PAISA and bi < len(bills):
				b = bills[bi]
				if left[b.invoice_number] > PAISA:
					link(p, b, "oldest first")
				if left[b.invoice_number] <= PAISA:
					bi += 1
		if pr.allocation:
			with journal_saved_once():
				pr.reconcile_allocations(skip_ref_details_update_for_pe=True)
			# Same as ERPNext's Process Payment Reconciliation: fill due date etc. on the new rows only.
			for pe in sorted({a.reference_name for a in pr.allocation if a.reference_type == "Payment Entry"}):
				doc = frappe.get_doc("Payment Entry", pe)
				doc.flags.ignore_validate_update_after_submit = True
				doc.set_missing_ref_details(update_ref_details_only_for=[(a.invoice_type, a.invoice_number)
					for a in pr.allocation if a.reference_name == pe])
				doc.save(ignore_permissions=True)

	def usable(self, p, which):
		if p.reference_type not in ("Payment Entry", "Journal Entry"):
			return False  # credit notes would make ERPNext create a new journal; none are open up to 82/83
		if which == "money" and p.reference_type == "Journal Entry" and p.reference_name in self.adjustment_jes:
			return False
		return True

	def kind(self, p):
		if p.reference_type == "Payment Entry":
			return "receipt"
		return "adjustment journal" if p.reference_name in self.adjustment_jes else "journal"


@contextmanager
def journal_saved_once():
	"""Link all of a customer's bills to a journal with one save of that journal, not one per bill.

	reconcile_against_document calls update_reference_in_journal_entry(do_not_save=False) for
	every allocation, then saves the journal once more itself. Step "rest" links thousands of
	bills to the same few journals (lump and reversal entries), each growing a line per bill,
	so saving the whole journal per bill made the run slower with every bill. do_not_save=True
	is ERPNext's own switch; the rows are split in memory exactly the same way, and the save
	reconcile_against_document does after the loop writes them.
	"""
	import erpnext.accounts.utils as acc_utils

	original = acc_utils.update_reference_in_journal_entry

	def no_save(d, journal_entry, do_not_save=False):
		return original(d, journal_entry, do_not_save=True)

	acc_utils.update_reference_in_journal_entry = no_save
	try:
		yield
	finally:
		acc_utils.update_reference_in_journal_entry = original


def main():
	import argparse

	ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	ap.add_argument("--site", required=True)
	ap.add_argument("--company", required=True)
	ap.add_argument("--step", required=True, choices=("pay", "rest"))
	ap.add_argument("--commit", action="store_true")
	ap.add_argument("--confirm")
	ap.add_argument("--report-only", action="store_true")
	ap.add_argument("--customers")
	a = ap.parse_args()
	frappe.init(site=a.site)
	frappe.connect()
	try:
		run(a.company, a.step, a.commit, a.confirm, a.report_only, a.customers)
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main()
