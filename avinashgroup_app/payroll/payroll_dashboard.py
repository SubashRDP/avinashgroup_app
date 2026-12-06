"""Data behind the Payroll dashboard at the top of the stock Payroll workspace.

public/js/trade_workspace.js mounts public/js/payroll_dashboard.js on
/app/payroll. The board is built on board_kit (board_kit/README.md), so it
looks and behaves like the CEO Dashboard: one answer per fiscal-year pick,
and every click (company, gear, opening a bar) is worked out in the browser.

Which slips count
-----------------
A Salary Slip belongs to the BS month its period starts in (`start_date`), the
same rule as the HR dashboard's Payroll card, so `start_date` is the row date.
Totals count submitted slips, including the separate Dashain /
leave-encashment payout slips (`custom_payout_type`, see special_payout.py):
they are pay too, and the "Payout slips" card shows how much of it they are.

- "SSF + income tax" adds the deduction components listed in the HR
  dashboard's STATUTORY_DEPOSITS, so the two pages agree.
- Earnings / Deductions leave out statistical and "do not include in total"
  components: those are not part of gross or net pay.
- No Branch: no employee has a branch set (2026-11-15, mysite1).

Who sees what
-------------
Only HR Manager / HR User / System Manager, and the figures only for someone
who may read Salary Slips (otherwise the rows come back empty). Every number
is read through `frappe.get_list`, so Company User Permissions apply exactly
as in the Salary Slip list.

Read-only: nothing in this module writes.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from avinashgroup_app.board_kit import timeline as tl
from avinashgroup_app.hr.hr_dashboard import STATUTORY_DEPOSITS

ROLES = ("HR Manager", "HR User", "System Manager")

# Salary components the "SSF + income tax" tile adds up (SSF and TDS on salary).
STATUTORY_COMPONENTS = tuple(component for _label, component, _day in STATUTORY_DEPOSITS)

# Earnings / deductions rows: index of the slip's child table.
SECTIONS = ("earnings", "deductions")


# ---------------------------------------------------------------------------
# The board
# ---------------------------------------------------------------------------
#
# Rows (company = index into companies; payout = 0 for a regular slip, else
# 1 + index into payout_types):
#   days:   [start_date, company, gross, deductions, net, ssf_tax, slips, payout]
#   emps:   [company, employee]                   picked years, one row per pair
#   depts:  [company, department, gross, people]  picked years, -1 = no department
#   comps:  [company, section, component, amount] picked years, section 0/1 = SECTIONS


@frappe.whitelist()
def get_board(fiscal_years=None, force=0):
	"""Every figure of the Payroll board for the picked fiscal years."""
	frappe.only_for(ROLES)
	years, picked = tl.timeline(fiscal_years)
	companies = tl.companies_for_user()
	if not companies:
		frappe.throw(_("You do not have access to any company."))
	return tl.cached(["payroll_board:v1", picked], lambda: _board(years, picked, companies), force)


def _board(years, picked, companies):
	out = tl.header(years, picked, companies)
	out.update(days=[], payout_types=[], emps=[], depts=[], dept_names=[], comps=[], comp_names=[])
	if not frappe.has_permission("Salary Slip", "read"):
		return out

	through = tl.data_through(years)
	first, _last = tl.span(years, through)
	co_ix = tl.company_index(companies)
	names = [c["name"] for c in companies]

	out["days"], out["payout_types"] = _days(names, co_ix, first, through)
	ranges = tl.date_ranges(years, picked, through)
	out["emps"] = _employees(names, co_ix, ranges)
	out["depts"], out["dept_names"] = _departments(names, co_ix, ranges)
	out["comps"], out["comp_names"] = _components(names, co_ix, ranges)
	return out


def _slip_filters(companies, start, end):
	"""Submitted slips of these companies whose period starts between two dates."""
	return [
		["Salary Slip", "company", "in", companies],
		["Salary Slip", "docstatus", "=", 1],
		["Salary Slip", "start_date", "between", [str(start), str(end)]],
	]


def _days(companies, co_ix, start, end):
	"""Day rows over the whole timeline, and the payout types they point to."""
	group = "start_date, company, custom_payout_type"
	sums = frappe.get_list(
		"Salary Slip",
		filters=_slip_filters(companies, start, end),
		fields=[
			"start_date", "company", "custom_payout_type as payout",
			"sum(base_gross_pay) as gross", "sum(base_total_deduction) as deduction",
			"sum(base_net_pay) as net", "count(name) as slips",
		],
		group_by=group,
		order_by=None,
	)
	statutory = frappe.get_list(
		"Salary Slip",
		filters=_slip_filters(companies, start, end)
		+ [
			["Salary Detail", "parentfield", "=", "deductions"],
			["Salary Detail", "salary_component", "in", STATUTORY_COMPONENTS],
		],
		fields=["start_date", "company", "custom_payout_type as payout", "sum(`tabSalary Detail`.amount) as amount"],
		group_by=group,
		order_by=None,
	)
	ssf_tax = {(r.start_date, r.company, r.payout or ""): flt(r.amount) for r in statutory}

	payout_types = sorted({r.payout for r in sums if r.payout})
	payout_ix = {p: i + 1 for i, p in enumerate(payout_types)}
	rows = [
		[
			tl.iso(r.start_date), co_ix[r.company],
			flt(r.gross, 2), flt(r.deduction, 2), flt(r.net, 2),
			flt(ssf_tax.get((r.start_date, r.company, r.payout or "")), 2),
			cint(r.slips), payout_ix.get(r.payout, 0),
		]
		for r in sums
		if r.company in co_ix
	]
	return rows, payout_types


def _employees(companies, co_ix, ranges):
	"""(company, employee) pairs with a submitted slip in the picked years, so the
	browser can count distinct people for any company pick."""
	emp_ix, pairs = {}, set()
	for a, b in ranges:
		for r in frappe.get_list(
			"Salary Slip",
			filters=_slip_filters(companies, a, b),
			fields=["company", "employee"],
			group_by="company, employee",
			order_by=None,
		):
			if r.company in co_ix:
				pairs.add((co_ix[r.company], emp_ix.setdefault(r.employee, len(emp_ix))))
	return [list(p) for p in sorted(pairs)]


def _departments(companies, co_ix, ranges):
	"""Gross pay and people per company x department (the slip's own department)
	over the picked years. People are counted per year and company, so over
	several years they are an upper bound; fine for a tooltip."""
	names, ix, sums = [], {}, {}
	for a, b in ranges:
		for r in frappe.get_list(
			"Salary Slip",
			filters=_slip_filters(companies, a, b),
			fields=["company", "department", "sum(base_gross_pay) as gross", "count(distinct employee) as people"],
			group_by="company, department",
			order_by=None,
		):
			if r.company not in co_ix:
				continue
			d = -1
			if r.department:
				if r.department not in ix:
					ix[r.department] = len(names)
					names.append(r.department)
				d = ix[r.department]
			v = sums.setdefault((co_ix[r.company], d), [0.0, 0])
			v[0] += flt(r.gross)
			v[1] = max(v[1], cint(r.people))
	return [[co, d, flt(g, 2), p] for (co, d), (g, p) in sums.items()], names


def _components(companies, co_ix, ranges):
	"""Earnings and deductions per company x salary component over the picked years."""
	names, ix, sums = [], {}, {}
	for a, b in ranges:
		for r in frappe.get_list(
			"Salary Slip",
			filters=_slip_filters(companies, a, b)
			+ [
				["Salary Detail", "statistical_component", "=", 0],
				["Salary Detail", "do_not_include_in_total", "=", 0],
			],
			fields=[
				"company",
				"`tabSalary Detail`.parentfield as section",
				"`tabSalary Detail`.salary_component as component",
				"sum(`tabSalary Detail`.amount) as amount",
			],
			group_by="company, `tabSalary Detail`.parentfield, `tabSalary Detail`.salary_component",
			order_by=None,
		):
			if r.company not in co_ix or r.section not in SECTIONS:
				continue
			if r.component not in ix:
				ix[r.component] = len(names)
				names.append(r.component)
			k = (co_ix[r.company], SECTIONS.index(r.section), ix[r.component])
			sums[k] = sums.get(k, 0.0) + flt(r.amount)
	return [[*k, flt(v, 2)] for k, v in sums.items() if v], names


# ---------------------------------------------------------------------------
# Reports list
# ---------------------------------------------------------------------------

# (group label, icon, [(report name, label)])
MENU = [
	("Salary", "wallet", [
		("Salary Register", "Salary Register"),
		("Avinas Salary Statement", "Salary Statement"),
		("Bank Remittance", "Bank Remittance"),
		("Salary Payments Based On Payment Mode", "Salary by Payment Mode"),
	]),
	("Tax & SSF", "receipt", [
		("Salary Tax and SSF Deposit", "Salary Tax and SSF Deposit"),
		("Income Tax Computation", "Income Tax Computation"),
		("Income Tax Deductions", "Income Tax Deductions"),
	]),
	("Attendance & leave", "clock", [
		("Monthly Attendance BS", "Monthly Attendance BS"),
		("Yearly Leave Details BS", "Yearly Leave Details BS"),
		("Employee Leave Balance", "Employee Leave Balance"),
		("Employee Advance Summary", "Employee Advance Summary"),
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
