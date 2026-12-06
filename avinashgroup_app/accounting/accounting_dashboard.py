"""Data behind the Accounting dashboard at the top of the stock Accounting workspace.

public/js/trade_workspace.js mounts public/js/accounting_dashboard.js on
/app/accounting; the page is built on public/js/board_kit.js, so it looks and
behaves like the CEO Dashboard (fiscal-year pick, company / branch picks, the
gear on each time chart, everything after the first answer worked out in the
browser). For the picked fiscal years it answers: how much money came in and
went out (Payment Entries), what was booked through Journal Entries (by JV
Type), which bank / cash accounts and parties the money moved through — and,
in a second call (get_balances), the cash and bank balances.

What counts
-----------
- Money in / out = submitted Payment Entries, Receive / Pay, in company
  currency (base_received_amount / base_paid_amount). Internal Transfers are
  counted on their own and kept out of in / out, since they only move money
  between our own accounts.
- Journal Entries are counted by JV Type (`custom_p_type`) with their total
  debit. Receipts or payments booked through a JV are not added to money in /
  out — the same rule as the CEO Dashboard and the Selling / Buying "Money
  received / paid" tiles.
- Cash and bank balance = GL balance of leaf accounts with root type Asset and
  account type Cash or Bank, up to today. Account type "Bank" is also set on
  loans (root type Liability) and on inter-company current accounts (named
  after one of our companies); both are left out, same rule as
  ceo_dashboard/money.py. Balances are shown exactly as the ledger has them —
  the data copies contain figures that cannot be right (a bank account at
  minus Rs 130 Cr); the people who own the books fix them. Branch does not
  apply: a bank account belongs to a company, not a branch.

Who sees what
-------------
Accounts User / Accounts Manager / System Manager. Payment Entry and Journal
Entry figures go through `frappe.get_list`, so Company / Branch User
Permissions and the fiscal-year rule apply as in the list views. The balance
query is raw SQL (the GL has ~5.6M rows on mysite1; get_list cannot use the
covering index) and is scoped to the companies get_list allows.

Rows sent to the browser (company / branch = index into companies /
branches, -1 = none; kind 0 = Receive, 1 = Pay, 2 = Internal Transfer):
  pe:       [date, company, branch, kind, amount, entries]   whole timeline
  jv:       [date, company, branch, jv_type, entries, debit] whole timeline
  accounts: [company, branch, kind, account, amount, entries] picked years
  parties:  [company, branch, kind, party, amount, entries]   picked years

Read-only: nothing in this module writes. See docs/accounting-dashboard.md.
"""

import frappe
from frappe import _
from frappe.utils import flt, getdate, today

from avinashgroup_app.board_kit import timeline as tl

ROLES = ("Accounts User", "Accounts Manager", "System Manager")

# Payment types in the order of the row's "kind" column: the Payment Entry
# field holding the amount in company currency, and the bank / cash account
# the money landed in / left from.
KINDS = ("Receive", "Pay", "Internal Transfer")
FLOWS = {
	"Receive": {"amount": "base_received_amount", "account": "paid_to"},
	"Pay": {"amount": "base_paid_amount", "account": "paid_from"},
}

BALANCE_CASH, BALANCE_BANK = 0, 1


@frappe.whitelist()
def get_board(fiscal_years=None, force=0):
	"""Every figure on the Accounting board except the balances (get_balances)."""
	frappe.only_for(ROLES)
	years, picked = tl.timeline(fiscal_years)
	companies = tl.companies_for_user()
	if not companies:
		frappe.throw(_("You do not have access to any company."))
	return tl.cached(["accounting_board:v1", picked], lambda: _board(years, picked, companies), force)


def _board(years, picked, companies):
	out = tl.header(years, picked, companies)
	through = tl.data_through(years)
	first, _last = tl.span(years, through)
	ranges = tl.date_ranges(years, picked, through)
	co_ix = tl.company_index(companies)
	names = [c["name"] for c in companies]

	branches = frappe.get_list(
		"Branch", filters={"custom_company": ["in", names]}, fields=["name", "branch", "custom_company"], order_by="custom_company, branch"
	)
	br_ix = {b.name: i for i, b in enumerate(branches)}
	out["branches"] = [{"name": b.name, "label": b.branch or b.name, "co": co_ix.get(b.custom_company, -1)} for b in branches]

	out["can_read_pe"] = bool(frappe.has_permission("Payment Entry", "read"))
	out["can_read_je"] = bool(frappe.has_permission("Journal Entry", "read"))
	keys = (co_ix, br_ix)

	out["pe"], out["accounts"], out["account_names"], out["parties"], out["party_names"] = [], [], [], [], []
	if out["can_read_pe"]:
		out["pe"] = _payment_days(names, first, through, keys)
		out["accounts"], out["account_names"] = _by_account(names, ranges, keys)
		out["parties"], out["party_names"] = _by_party(names, ranges, keys)

	out["jv"], out["jv_types"] = [], []
	if out["can_read_je"]:
		out["jv"], out["jv_types"] = _journal_days(names, first, through, keys)
	return out


# ---------------------------------------------------------------------------
# Payment Entries
# ---------------------------------------------------------------------------

def _branch_fields(doctype):
	"""(select field, group-by suffix) for the branch, empty when the doctype has none."""
	if frappe.get_meta(doctype).has_field("custom_branch"):
		return ["custom_branch as br"], ", custom_branch"
	return [], ""


def _pe_filters(names, start, end, payment_type=None):
	filters = [
		["Payment Entry", "company", "in", names],
		["Payment Entry", "docstatus", "=", 1],
		["Payment Entry", "posting_date", "between", [str(start), str(end)]],
	]
	if payment_type:
		filters.append(["Payment Entry", "payment_type", "=", payment_type])
	else:
		filters.append(["Payment Entry", "payment_type", "in", KINDS])
	return filters


def _payment_days(names, start, end, keys):
	"""Money in, out and moved between own accounts per day, company and branch."""
	co_ix, br_ix = keys
	br_f, br_g = _branch_fields("Payment Entry")
	rows = frappe.get_list(
		"Payment Entry",
		filters=_pe_filters(names, start, end),
		fields=[
			"posting_date", "company", *br_f, "payment_type",
			"sum(base_received_amount) as received", "sum(base_paid_amount) as paid", "count(name) as entries",
		],
		group_by="posting_date, company, payment_type" + br_g,
		order_by=None,
	)
	out = []
	for r in rows:
		if r.company not in co_ix:
			continue
		amount = r.received if r.payment_type == "Receive" else r.paid  # a transfer counts what left
		out.append([tl.iso(r.posting_date), co_ix[r.company], br_ix.get(r.get("br"), -1), KINDS.index(r.payment_type), flt(amount, 2), r.entries])
	return out


def _account_label(account):
	"""'151102 - Nabil Bank - NGI' → 'Nabil Bank - NGI': the account number dropped, the company kept."""
	parts = [p.strip() for p in (account or "").split(" - ")]
	if len(parts) >= 3 and parts[0].replace(".", "").isdigit():
		parts = parts[1:]
	return " - ".join(parts) or account


def _by_account(names, ranges, keys):
	"""The bank / cash accounts money came into (Receive) or went out of (Pay), over the picked years."""
	co_ix, br_ix = keys
	br_f, br_g = _branch_fields("Payment Entry")
	sums, acc_ix, acc_names = {}, {}, []
	for kind, flow in FLOWS.items():
		for a, b in ranges:
			for r in frappe.get_list(
				"Payment Entry",
				filters=_pe_filters(names, a, b, kind),
				fields=["company", *br_f, f"{flow['account']} as account", f"sum({flow['amount']}) as amount", "count(name) as entries"],
				group_by=f"company, {flow['account']}" + br_g,
				order_by=None,
			):
				if r.account not in acc_ix:
					acc_ix[r.account] = len(acc_names)
					acc_names.append([r.account, _account_label(r.account)])
				k = (co_ix.get(r.company, -1), br_ix.get(r.get("br"), -1), KINDS.index(kind), acc_ix[r.account])
				v = sums.setdefault(k, [0.0, 0])
				v[0] += flt(r.amount)
				v[1] += r.entries
	return [[*k, flt(v[0], 2), v[1]] for k, v in sums.items()], acc_names


def _by_party(names, ranges, keys):
	"""Who paid us (Receive) / whom we paid (Pay), over the picked years.

	Every party is sent, not only the largest, so the tiles can count the
	distinct payers and payees for any company / branch pick.
	"""
	co_ix, br_ix = keys
	br_f, br_g = _branch_fields("Payment Entry")
	sums, party_ix, party_names = {}, {}, []
	for kind, flow in FLOWS.items():
		for a, b in ranges:
			for r in frappe.get_list(
				"Payment Entry",
				filters=_pe_filters(names, a, b, kind) + [["Payment Entry", "party", "is", "set"]],
				fields=["company", *br_f, "party_type", "party", "max(party_name) as pname", f"sum({flow['amount']}) as amount", "count(name) as entries"],
				group_by="company, party_type, party" + br_g,
				order_by=None,
			):
				key = (r.party_type, r.party)
				if key not in party_ix:
					party_ix[key] = len(party_names)
					party_names.append([r.party_type, r.party, r.pname or r.party])
				k = (co_ix.get(r.company, -1), br_ix.get(r.get("br"), -1), KINDS.index(kind), party_ix[key])
				v = sums.setdefault(k, [0.0, 0])
				v[0] += flt(r.amount)
				v[1] += r.entries
	return [[*k, flt(v[0], 2), v[1]] for k, v in sums.items()], party_names


# ---------------------------------------------------------------------------
# Journal Entries
# ---------------------------------------------------------------------------

def _journal_days(names, start, end, keys):
	"""Submitted Journal Entries per day, company, branch and JV Type."""
	co_ix, br_ix = keys
	br_f, br_g = _branch_fields("Journal Entry")
	rows = frappe.get_list(
		"Journal Entry",
		filters=[
			["Journal Entry", "company", "in", names],
			["Journal Entry", "docstatus", "=", 1],
			["Journal Entry", "posting_date", "between", [str(start), str(end)]],
		],
		fields=["posting_date", "company", *br_f, "custom_p_type as jv_type", "count(name) as entries", "sum(total_debit) as debit"],
		group_by="posting_date, company, custom_p_type" + br_g,
		order_by=None,
	)
	type_ix, types, out = {}, [], []
	for r in rows:
		if r.company not in co_ix:
			continue
		label = r.jv_type or _("No JV Type")
		if label not in type_ix:
			type_ix[label] = len(types)
			types.append(label)
		out.append([tl.iso(r.posting_date), co_ix[r.company], br_ix.get(r.get("br"), -1), type_ix[label], r.entries, flt(r.debit, 2)])
	return out, types


# ---------------------------------------------------------------------------
# Cash and bank balances (second call)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def get_balances(fiscal_years=None, force=0):
	"""Cash and bank balances up to today, per company and account.

	Separate from get_board so the page does not wait for the ledger. Not
	tied to the fiscal-year pick (`fiscal_years` is accepted because the board
	sends it with every call). Returns {"accounts": [[company, cash_or_bank,
	label, account, balance]]}, company = index into the board's companies.
	"""
	frappe.only_for(ROLES)
	if not frappe.has_permission("GL Entry", "read"):
		frappe.throw(_("Not permitted to read the ledger"), frappe.PermissionError)
	companies = tl.companies_for_user()
	return tl.cached(["accounting_balances:v2", today()], lambda: _balances(companies), force)


def _balances(companies):
	names = [c["name"] for c in companies]
	co_ix = tl.company_index(companies)
	if not names:
		return {"accounts": []}
	accounts = frappe.get_all(
		"Account",
		filters={
			"company": ["in", names],
			"is_group": 0,
			"root_type": "Asset",
			"account_type": ["in", ["Cash", "Bank"]],
		},
		fields=["name", "account_name", "account_type", "company"],
	)
	# An account named after one of our companies is an inter-company current
	# account, not money in hand (same rule as ceo_dashboard/money.py).
	company_names = {c.lower() for c in frappe.get_all("Company", pluck="name")}
	accounts = [a for a in accounts if (a.account_name or "").strip().lower() not in company_names]
	if not accounts:
		return {"accounts": []}

	# fin_stmt_agg_index (company, account, posting_date, is_cancelled, …, debit,
	# credit) covers this query: ~2-5 s on mysite1's 5.6M GL rows, against
	# ~17-60 s without it.
	balances = dict(
		frappe.db.sql(
			"""select account, sum(debit) - sum(credit)
			from `tabGL Entry` force index (fin_stmt_agg_index)
			where company in %(companies)s and account in %(accounts)s
				and posting_date <= %(today)s and is_cancelled = 0
			group by account""",
			{"companies": names, "accounts": [a.name for a in accounts], "today": getdate(today())},
		)
	)
	rows = [
		[
			co_ix[a.company],
			BALANCE_CASH if a.account_type == "Cash" else BALANCE_BANK,
			_account_label(a.name),
			a.name,
			flt(balances.get(a.name), 2),
		]
		for a in accounts
		if flt(balances.get(a.name))
	]
	rows.sort(key=lambda r: -abs(r[4]))
	return {"accounts": rows, "as_of": today()}


# ---------------------------------------------------------------------------
# Reports list
# ---------------------------------------------------------------------------

# (group label, icon, [(report name, label)])
MENU = [
	("Ledgers", "receipt", [
		("General Ledger", "General Ledger"),
		("General Ledger Summary", "General Ledger Summary"),
		("Party Ledger", "Party Ledger"),
		("Party Ledger Summary", "Party Ledger Summary"),
		("Custom Ledger", "Custom Ledger"),
	]),
	("Cash & bank", "bank", [
		("Bank and Cash Book", "Bank and Cash Book"),
		("Net Position of Cash and Bank", "Net Position of Cash and Bank"),
		("Receipt Register", "Receipt Register"),
		("Bank Reconciliation Statement", "Bank Reconciliation"),
		("PDC Register", "PDC Register"),
		("PDC Maturity", "PDC Maturity"),
		("Loan Summary", "Loan Summary"),
	]),
	("Statements", "chart", [
		("Trial Balance", "Trial Balance"),
		("Balance Sheet", "Balance Sheet"),
		("Profit and Loss Statement", "Profit and Loss"),
		("Cash Flow", "Cash Flow"),
	]),
	("Receivable & payable", "wallet", [
		("Debtors Summary", "Debtors Summary"),
		("Accounts Receivable", "Accounts Receivable"),
		("Accounts Payable", "Accounts Payable"),
	]),
]


@frappe.whitelist()
def get_menu():
	"""The reports list, minus reports that are missing, disabled or not allowed for the user."""
	frappe.only_for(ROLES)
	groups = []
	for label, icon, items in MENU:
		visible = []
		for name, item_label in items:
			if not frappe.db.exists("Report", name):
				continue
			report = frappe.get_cached_doc("Report", name)
			if report.disabled or not report.is_permitted():
				continue
			visible.append({"type": "report", "name": name, "label": _(item_label)})
		if visible:
			groups.append({"label": _(label), "icon": icon, "items": visible})
	return groups
