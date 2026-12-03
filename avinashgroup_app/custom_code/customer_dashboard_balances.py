"""Cylinder and Gas balances on the Customer form's Dashboard tab.

Stock ERPNext shows "Total Unpaid" there: the customer's GL balance over EVERY
account that carries the customer as party (debtors, advances, cylinder and
security deposits, ...) lumped into one figure. For a gas dealer that mixes
money owed for gas with refundable cylinder deposits, so the figure means
nothing to the sales team.

This replaces it with two figures per company (Annual Billing stays):

  Gas      = Debtors (143101) + Advance from Customer (347959)
  Cylinder = Record of Deposit Cylinders "1013" (313102) + Gas

Called from hooks.py doc_events Customer.onload, after ERPNext's own
Customer.onload has filled __onload.dashboard_info (one row per company).
public/js/customer_dashboard_balances.js draws the figures. Doc:
docs/customer-dashboard-balances.md.

Accounts are matched by account NUMBER, so every company uses its own
accounts; a company without one of them simply adds nothing for it. Each
balance is debit - credit of non-cancelled GL Entries, as ERPNext computes
Total Unpaid (positive = customer owes us, negative = we hold their money).

Deliberately not here: Supplier's dashboard (unchanged, still Total Unpaid),
and any change to how Total Unpaid is computed elsewhere (Accounts Receivable,
credit limits). Decoration only: an error is logged and the form still opens.
"""

import frappe
from frappe.utils import flt

# Account numbers from the group's chart of accounts (same in every company).
CYLINDER_DEPOSIT_NO = "313102"  # "Record of Deposit Cylinders (1013)"
DEBTORS_NO = "143101"  # "Debtors A/c - Domestic"
ADVANCE_NO = "347959"  # "Advance from Customer"


def add_cylinder_and_gas(doc, method=None):
	"""doc_events Customer.onload: add cylinder_balance / gas_balance to each
	company row of __onload.dashboard_info."""
	if doc.is_new():
		return

	info = doc.get_onload().get("dashboard_info")
	if info is None:
		return

	try:
		balances = _balances_by_company(doc.name)
	except Exception:
		frappe.log_error(title="Customer dashboard balances", message=f"Customer {doc.name}\n{frappe.get_traceback()}")
		return

	# ERPNext lists only companies with a submitted Sales Invoice. A company
	# where the customer has only a deposit or an advance gets a row too.
	listed = {row.get("company") for row in info}
	for company in balances:
		if company not in listed:
			info.append(
				{
					"company": company,
					"billing_this_year": 0,
					"total_unpaid": 0,
					"currency": frappe.get_cached_value("Company", company, "default_currency"),
				}
			)

	for row in info:
		b = balances.get(row.get("company"), {})
		gas = flt(b.get(DEBTORS_NO)) + flt(b.get(ADVANCE_NO))
		row["gas_balance"] = gas
		row["cylinder_balance"] = flt(b.get(CYLINDER_DEPOSIT_NO)) + gas


def _balances_by_company(customer):
	"""{company: {account_number: debit - credit}} for this customer."""
	accounts = frappe.get_all(
		"Account",
		filters={"account_number": ["in", [CYLINDER_DEPOSIT_NO, DEBTORS_NO, ADVANCE_NO]], "is_group": 0},
		fields=["name", "account_number"],
	)
	if not accounts:
		return {}

	number_of = {a.name: a.account_number for a in accounts}
	rows = frappe.db.sql(
		"""
		SELECT company, account, SUM(debit) - SUM(credit) AS balance
		FROM `tabGL Entry`
		WHERE party_type = 'Customer' AND party = %(customer)s
			AND is_cancelled = 0 AND account IN %(accounts)s
		GROUP BY company, account
		""",
		{"customer": customer, "accounts": tuple(number_of)},
		as_dict=True,
	)

	out = {}
	for r in rows:
		per_company = out.setdefault(r.company, {})
		number = number_of[r.account]
		per_company[number] = flt(per_company.get(number)) + flt(r.balance)
	return out
