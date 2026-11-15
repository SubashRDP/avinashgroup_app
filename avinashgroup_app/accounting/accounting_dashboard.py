"""Data behind the Accounting dashboard at the top of the stock Accounting workspace.

public/js/trade_workspace.js mounts public/js/accounting_dashboard.js on
/app/accounting. For one BS month or fiscal year it answers: how much money
came in and went out (Payment Entries), what was booked through Journal
Entries (by JV Type), which bank / cash accounts and parties it moved through
— and, in a second call, the cash and bank balances.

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
  minus Rs 130 Cr); the people who own the books fix them.

Who sees what
-------------
Accounts User / Accounts Manager / System Manager. Payment Entry and Journal
Entry figures go through `frappe.get_list`, so Company / Branch User
Permissions and the fiscal-year rule apply as in the list views. The balance
query is raw SQL (the GL has ~5.6M rows on mysite1; get_list cannot use the
covering index) and is scoped to the companies get_list allows.

Periods, scope (company / branch), today's BS date and the trend's columns are
shared with the Selling / Buying dashboard (sales_purchase/dashboard.py).

Read-only: nothing in this module writes. See docs/accounting-dashboard.md.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from avinashgroup_app.sales_purchase.dashboard import (
	_base_filters,
	_between,
	_buckets,
	_period,
	_scope,
	_today_label,
)

ROLES = ("Accounts User", "Accounts Manager", "System Manager")

# Rows in the "into / out of which account", "top payers / payees" and JV Type cards.
TOP_N = 8

# How long one user's answer is reused (seconds); the refresh button skips it.
CACHE_SECONDS = {"month": 300, "year": 1800}

# Balances barely move minute to minute and cost ~2-5 s on mysite1, so they
# are kept longer, like ceo_dashboard/money.py.
BALANCE_CACHE_SECONDS = 1800

# Money in / out per payment type: the Payment Entry field holding the amount
# in company currency, and the account the money landed in / left from.
FLOWS = {
	"Receive": {"amount": "base_received_amount", "account": "paid_to"},
	"Pay": {"amount": "base_paid_amount", "account": "paid_from"},
}


@frappe.whitelist()
def get_dashboard(company=None, branch=None, period="month", bs_year=None, bs_month=None, fiscal_year=None, force=0):
	"""Every figure on the Accounting dashboard except the balances (get_balances).

	period="month" uses bs_year/bs_month (default: the current BS month);
	period="year" uses fiscal_year (default: the fiscal year of today).
	Raises PermissionError for a company or branch the user may not see.
	"""
	frappe.only_for(ROLES)
	key = "accounting_dashboard:v1:" + frappe.as_json(
		[frappe.session.user, company, branch, period, bs_year, bs_month, fiscal_year], indent=None
	)
	if not cint(force):
		cached = frappe.cache.get_value(key)
		if cached:
			return cached
	out = _build(company, branch, period, bs_year, bs_month, fiscal_year)
	out["generated_at"] = frappe.utils.now()
	frappe.cache.set_value(key, out, expires_in_sec=CACHE_SECONDS.get(period, CACHE_SECONDS["month"]))
	return out


def _build(company, branch, period, bs_year, bs_month, fiscal_year):
	scope = _scope(company, branch)
	window = _period(period, bs_year, bs_month, fiscal_year)
	can_read_pe = frappe.has_permission("Payment Entry", "read")
	can_read_je = frappe.has_permission("Journal Entry", "read")
	out = {
		"title": _("Accounting"),
		"today": _today_label(),
		"period": window["public"],
		"companies": scope["all_companies"],
		"branches": scope["all_branches"],
		"company": company or "",
		"branch": branch or "",
		"can_read_pe": can_read_pe,
		"can_read_je": can_read_je,
	}
	if not scope["companies"]:
		return out

	if can_read_pe:
		out["totals"] = {
			"now": _pe_totals(scope, window["start"], window["end"]),
			"before": _pe_totals(scope, window["prev_start"], window["compare_end"]),
		}
		out["trend"] = {pt: _trend(scope, window, pt) for pt in FLOWS}
		out["accounts"] = {pt: _by_account(scope, window, pt) for pt in FLOWS}
		out["parties"] = {pt: _top_parties(scope, window, pt) for pt in FLOWS}
		out["by_company"] = _by_company(scope, window) if len(scope["companies"]) > 1 else []
	if can_read_je:
		out["journals"] = _journals(scope, window)
	return out


# ---------------------------------------------------------------------------
# Payment Entries
# ---------------------------------------------------------------------------

def _pe_filters(scope, start, end, payment_type=None):
	filters = _base_filters("Payment Entry", scope) + [_between("Payment Entry", start, end)]
	if payment_type:
		filters.append(["Payment Entry", "payment_type", "=", payment_type])
	return filters


def _pe_totals(scope, start, end):
	"""Money in, out and moved between our own accounts, with entry counts."""
	rows = frappe.get_list(
		"Payment Entry",
		filters=_pe_filters(scope, start, end),
		fields=[
			"payment_type",
			"count(name) as entries",
			"count(distinct party) as parties",
			"sum(base_received_amount) as received",
			"sum(base_paid_amount) as paid",
		],
		group_by="payment_type",
		order_by=None,
	)
	by_type = {r.payment_type: r for r in rows}

	def pick(payment_type, field):
		row = by_type.get(payment_type)
		return flt(row.get(field)) if row else 0.0

	received = pick("Receive", "received")
	paid = pick("Pay", "paid")
	return {
		"received": received,
		"paid": paid,
		"net": received - paid,
		"receipts": cint(pick("Receive", "entries")),
		"payments": cint(pick("Pay", "entries")),
		"payers": cint(pick("Receive", "parties")),
		"payees": cint(pick("Pay", "parties")),
		"transfer": pick("Internal Transfer", "paid"),
		"transfers": cint(pick("Internal Transfer", "entries")),
	}


def _daily(scope, start, end, payment_type):
	amount = FLOWS[payment_type]["amount"]
	rows = frappe.get_list(
		"Payment Entry",
		filters=_pe_filters(scope, start, end, payment_type),
		fields=["posting_date", f"sum({amount}) as amount", "count(name) as entries"],
		group_by="posting_date",
		order_by=None,
	)
	return {str(r.posting_date): (flt(r.amount), cint(r.entries)) for r in rows}


def _trend(scope, window, payment_type):
	"""Money in (or out) per BS day / BS month, with the previous window under it."""
	now = _daily(scope, window["start"], window["end"], payment_type)
	before = _daily(scope, window["prev_start"], window["prev_end"], payment_type)
	return _buckets(now, before, window)


def _account_label(account):
	"""'151102 - Nabil Bank - NGI' → 'Nabil Bank - NGI': the account number dropped, the company kept."""
	parts = [p.strip() for p in (account or "").split(" - ")]
	if len(parts) >= 3 and parts[0].replace(".", "").isdigit():
		parts = parts[1:]
	return " - ".join(parts) or account


def _by_account(scope, window, payment_type):
	"""The bank / cash accounts money came into (Receive) or went out of (Pay)."""
	flow = FLOWS[payment_type]
	rows = frappe.get_list(
		"Payment Entry",
		filters=_pe_filters(scope, window["start"], window["end"], payment_type),
		fields=[f"{flow['account']} as account", f"sum({flow['amount']}) as amount", "count(name) as entries"],
		group_by=flow["account"],
		order_by=None,
	)
	rows = sorted(rows, key=lambda r: -flt(r.amount))
	out = [
		{"label": _account_label(r.account), "title": r.account, "value": flt(r.amount), "entries": cint(r.entries)}
		for r in rows[:TOP_N]
	]
	rest = rows[TOP_N:]
	if rest:
		out.append(
			{
				"label": _("{0} other accounts").format(len(rest)),
				"value": sum(flt(r.amount) for r in rest),
				"entries": sum(cint(r.entries) for r in rest),
				"muted": True,
			}
		)
	return out


def _top_parties(scope, window, payment_type):
	"""Who paid us the most (Receive) / whom we paid the most (Pay)."""
	flow = FLOWS[payment_type]
	rows = frappe.get_list(
		"Payment Entry",
		filters=_pe_filters(scope, window["start"], window["end"], payment_type) + [["Payment Entry", "party", "is", "set"]],
		fields=["party_type", "party", "party_name", f"sum({flow['amount']}) as amount", "count(name) as entries"],
		group_by="party_type, party",
		order_by=f"sum({flow['amount']}) desc",
		limit=TOP_N,
	)
	return [
		{"label": r.party_name or r.party, "title": f"{r.party_type}: {r.party}", "value": flt(r.amount), "entries": cint(r.entries)}
		for r in rows
	]


def _by_company(scope, window):
	rows = frappe.get_list(
		"Payment Entry",
		filters=_pe_filters(scope, window["start"], window["end"]),
		fields=["company", "payment_type", "sum(base_received_amount) as received", "sum(base_paid_amount) as paid"],
		group_by="company, payment_type",
		order_by=None,
	)
	totals = {}
	for r in rows:
		t = totals.setdefault(r.company, {"received": 0.0, "paid": 0.0})
		if r.payment_type == "Receive":
			t["received"] += flt(r.received)
		elif r.payment_type == "Pay":
			t["paid"] += flt(r.paid)
	return sorted(
		(
			{
				"company": company,
				"label": scope["abbr"].get(company) or company,
				"title": company,
				"value": t["received"],
				"paid": t["paid"],
			}
			for company, t in totals.items()
		),
		key=lambda x: -x["value"],
	)


# ---------------------------------------------------------------------------
# Journal Entries
# ---------------------------------------------------------------------------

def _journals(scope, window):
	"""Submitted Journal Entries in the period, by JV Type."""
	rows = frappe.get_list(
		"Journal Entry",
		filters=_base_filters("Journal Entry", scope) + [_between("Journal Entry", window["start"], window["end"])],
		fields=["custom_p_type as jv_type", "count(name) as entries", "sum(total_debit) as amount"],
		group_by="custom_p_type",
		order_by=None,
	)
	types = sorted(
		({"label": r.jv_type or _("No JV Type"), "value": flt(r.amount), "entries": cint(r.entries)} for r in rows),
		key=lambda x: -x["entries"],
	)
	return {
		"entries": sum(t["entries"] for t in types),
		"amount": sum(t["value"] for t in types),
		"types": types,
	}


# ---------------------------------------------------------------------------
# Cash and bank balances (second call)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def get_balances(company=None, force=0):
	"""Cash and bank balances up to today, per company and per account.

	Separate from get_dashboard so the page does not wait for the ledger.
	Branch is not applied: a bank account belongs to a company, not a branch.
	"""
	frappe.only_for(ROLES)
	if not frappe.has_permission("GL Entry", "read"):
		frappe.throw(_("Not permitted to read the ledger"), frappe.PermissionError)
	companies = _scope(company, None)["companies"]
	key = "accounting_dashboard:balances:v1:" + frappe.as_json([frappe.session.user, company], indent=None)
	if not cint(force):
		cached = frappe.cache.get_value(key)
		if cached:
			return cached
	out = _balances(companies)
	out["generated_at"] = frappe.utils.now()
	frappe.cache.set_value(key, out, expires_in_sec=BALANCE_CACHE_SECONDS)
	return out


def _balances(companies):
	if not companies:
		return {"cash": 0.0, "bank": 0.0, "accounts": []}
	accounts = frappe.get_all(
		"Account",
		filters={
			"company": ["in", companies],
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
		return {"cash": 0.0, "bank": 0.0, "accounts": []}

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
			{"companies": companies, "accounts": [a.name for a in accounts], "today": getdate(today())},
		)
	)
	abbr = dict(frappe.get_all("Company", fields=["name", "abbr"], as_list=True))
	rows = [
		{
			"account": a.name,
			"label": _account_label(a.name),
			"type": a.account_type,
			"company": abbr.get(a.company, a.company),
			"balance": flt(balances.get(a.name)),
		}
		for a in accounts
		if flt(balances.get(a.name))
	]
	rows.sort(key=lambda r: -abs(r["balance"]))
	return {
		"cash": sum(r["balance"] for r in rows if r["type"] == "Cash"),
		"bank": sum(r["balance"] for r in rows if r["type"] == "Bank"),
		"accounts": rows[:TOP_N],
		"more": max(0, len(rows) - TOP_N),
	}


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
