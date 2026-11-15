"""Data behind the Payroll dashboard at the top of the stock Payroll workspace.

public/js/trade_workspace.js mounts public/js/payroll_dashboard.js on
/app/payroll. The page answers, for one BS month or one fiscal year: what did
payroll cost, how is it split (components, companies, departments), and who
is still unpaid this month.

Which slips count
-----------------
A Salary Slip belongs to the BS month its period starts in (`start_date`), the
same rule as the HR dashboard's Payroll card. Totals count submitted slips,
including the separate Dashain / leave-encashment payout slips
(`custom_payout_type`, see special_payout.py) — they are pay too; the hero
says how much of the total they are.

Who sees what
-------------
Only HR Manager / HR User / System Manager, and the figures only for someone
who may read Salary Slips. Every number is read through `frappe.get_list`, so
Company User Permissions apply exactly as in the Salary Slip list.

Periods, the fiscal-year lookup and today's BS date are shared with the
Selling / Buying dashboard (sales_purchase/dashboard.py) so the two pages
always agree on what "Kartik 2083" or "FY 83/84" means.

Read-only: nothing in this module writes.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, today

from avinashgroup_app.hr.hr_dashboard import STATUTORY_DEPOSITS
from avinashgroup_app.sales_purchase.dashboard import (
	_fiscal_year_containing,
	_period,
	_short_month,
	_step_month,
	_today_label,
)
from rdp_common_app.utils.bs_boundaries import ad_to_bs, get_bs_month_name, get_bs_month_range

ROLES = ("HR Manager", "HR User", "System Manager")

# When no month is asked for, step back at most this many months to the latest
# month that has slips. Payroll runs after the month ends, so the current month
# is empty for most of its days and would show "Rs 0".
FALLBACK_MONTHS = 3

# Salary components the "Statutory" tile adds up: SSF and income tax (TDS),
# taken from the HR dashboard's deposit list so the two pages agree.
STATUTORY_COMPONENTS = tuple(component for _label, component, _day in STATUTORY_DEPOSITS)

# How long one user's answer is reused (seconds). Refresh button skips it.
CACHE_SECONDS = {"month": 300, "year": 1800}

# "By department" shows the biggest few and adds the rest up into one row —
# with all companies there are 40+ departments (2026-11-15, mysite1).
TOP_DEPARTMENTS = 8


@frappe.whitelist()
def get_dashboard(company=None, period="month", bs_year=None, bs_month=None, fiscal_year=None, force=0):
	"""Every figure on the Payroll dashboard for one period.

	period="month" uses bs_year/bs_month (default: the latest month with slips,
	looking back FALLBACK_MONTHS); period="year" uses fiscal_year (default: the
	fiscal year of today). Raises PermissionError for a company the user may
	not see.
	"""
	frappe.only_for(ROLES)
	key = "payroll_dashboard:v1:" + frappe.as_json(
		[frappe.session.user, company, period, bs_year, bs_month, fiscal_year], indent=None
	)
	if not cint(force):
		cached = frappe.cache.get_value(key)
		if cached:
			return cached
	out = _build(company, period, bs_year, bs_month, fiscal_year)
	out["generated_at"] = frappe.utils.now()
	frappe.cache.set_value(key, out, expires_in_sec=CACHE_SECONDS.get(period, CACHE_SECONDS["month"]))
	return out


def _build(company, period, bs_year, bs_month, fiscal_year):
	companies = _companies(company)
	if period != "year" and not (bs_year and bs_month):
		bs_year, bs_month = _default_month(companies)
	window = _period(period, bs_year, bs_month, fiscal_year)

	can_read = frappe.has_permission("Salary Slip", "read")
	out = {
		"title": _("Payroll"),
		"today": _today_label(),
		"period": window["public"],
		"companies": [{"name": c} for c in _companies(None)],
		"company": company or "",
		"can_read": can_read,
	}
	if not companies or not can_read:
		return out

	out["totals"] = {
		"now": _totals(companies, window["start"], window["end"]),
		"before": _totals(companies, window["prev_start"], window["compare_end"]),
	}
	out["trend"] = _trend(companies, window)
	out["components"] = _components(companies, window["start"], window["end"])
	out["by_company"] = _by_company(companies, window["start"], window["end"]) if len(companies) > 1 else []
	out["by_department"] = _by_department(companies, window["start"], window["end"])
	out["status"] = _status(companies, window["start"], window["end"]) if window["kind"] == "month" else None
	return out


# ---------------------------------------------------------------------------
# Scope and period
# ---------------------------------------------------------------------------

def _companies(company):
	"""Companies the user may see (User Permissions apply), narrowed to `company`."""
	allowed = frappe.get_list("Company", pluck="name", order_by="name")
	if not company:
		return allowed
	if company not in allowed:
		frappe.throw(_("Not permitted for company {0}").format(company), frappe.PermissionError)
	return [company]


def _default_month(companies):
	"""The current BS month, or the latest of the last few months that has slips."""
	bs = ad_to_bs(getdate(today()))
	year, month = bs.year, bs.month
	if not companies:
		return year, month
	for step in range(FALLBACK_MONTHS + 1):
		y, m = _step_month(year, month, -step)
		start, end = get_bs_month_range(y, m)
		if frappe.get_list("Salary Slip", filters=_slip_filters(companies, start, end, submitted_only=False), limit=1):
			return y, m
	return year, month


def _slip_filters(companies, start, end, submitted_only=True):
	"""Slips of these companies whose period starts between two dates.

	submitted_only=False also takes drafts (for "is this month started?" checks).
	"""
	return [
		["Salary Slip", "company", "in", companies],
		["Salary Slip", "docstatus", "=", 1] if submitted_only else ["Salary Slip", "docstatus", "<", 2],
		["Salary Slip", "start_date", "between", [str(start), str(end)]],
	]


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def _totals(companies, start, end):
	"""Gross, deductions, net, slips and people paid, plus statutory and payouts."""
	filters = _slip_filters(companies, start, end)
	row = frappe.get_list(
		"Salary Slip",
		filters=filters,
		fields=[
			"count(name) as slips",
			"count(distinct employee) as employees",
			"sum(base_gross_pay) as gross",
			"sum(base_total_deduction) as deduction",
			"sum(base_net_pay) as net",
		],
		order_by=None,
	)[0]
	payout = frappe.get_list(
		"Salary Slip",
		filters=filters + [["Salary Slip", "custom_payout_type", "is", "set"]],
		fields=["count(name) as slips", "sum(base_net_pay) as net"],
		order_by=None,
	)[0]
	statutory = frappe.get_list(
		"Salary Slip",
		filters=filters
		+ [
			["Salary Detail", "parentfield", "=", "deductions"],
			["Salary Detail", "salary_component", "in", STATUTORY_COMPONENTS],
		],
		fields=["sum(`tabSalary Detail`.amount) as amount"],
		order_by=None,
	)[0]
	employees = cint(row.employees)
	return {
		"slips": cint(row.slips),
		"employees": employees,
		"gross": flt(row.gross),
		"deduction": flt(row.deduction),
		"net": flt(row.net),
		"avg_net": flt(row.net) / employees if employees else 0,
		"statutory": flt(statutory.amount),
		"payout_slips": cint(payout.slips),
		"payout_net": flt(payout.net),
	}


def _net_by_month(companies, start, end):
	"""Net pay and people paid per BS month, keyed (bs_year, bs_month)."""
	rows = frappe.get_list(
		"Salary Slip",
		filters=_slip_filters(companies, start, end),
		fields=["start_date", "sum(base_net_pay) as net", "count(distinct employee) as employees"],
		group_by="start_date",
		order_by=None,
	)
	months = {}
	for r in rows:
		bs = ad_to_bs(getdate(r.start_date))
		net, people = months.get((bs.year, bs.month), (0.0, 0))
		# A month normally has one start date; people can only be added up
		# across start dates as an upper bound, which is fine for a tooltip.
		months[(bs.year, bs.month)] = (net + flt(r.net), max(people, cint(r.employees)))
	return months


def _trend(companies, window):
	"""Net pay per BS month of the fiscal year, with the year before under it.

	Payroll is paid once a month, so even the month view shows the whole
	fiscal year by month; the chosen month is flagged.
	"""
	fy = _fiscal_year_containing(window["start"])
	if not fy:
		return {"unit": "month", "buckets": []}
	start, end = getdate(fy.year_start_date), getdate(fy.year_end_date)
	prev_start = add_days(start, -1)
	prev_fy = _fiscal_year_containing(prev_start)
	prev_from = getdate(prev_fy.year_start_date) if prev_fy else start.replace(year=start.year - 1)

	now = _net_by_month(companies, start, end)
	before = _net_by_month(companies, prev_from, prev_start)
	first = ad_to_bs(start)
	selected = ad_to_bs(window["start"]) if window["kind"] == "month" else None
	date_today = getdate(today())

	buckets = []
	for i in range(12):
		y, m = _step_month(first.year, first.month, i)
		month_start, _month_end = get_bs_month_range(y, m)
		value, people = now.get((y, m), (0.0, 0))
		buckets.append(
			{
				"label": _short_month(m),
				"full_label": f"{get_bs_month_name(m)} {y}",
				"value": value,
				"bills": people,
				"before": before.get((y - 1, m), (0.0, 0))[0],
				"future": month_start > date_today,
				"selected": bool(selected and (selected.year, selected.month) == (y, m)),
			}
		)
	return {"unit": "month", "buckets": buckets, "fiscal_year": fy.name}


def _components(companies, start, end):
	"""Earnings and deductions per salary component, biggest first.

	Statistical and "do not include in total" rows are left out — they are not
	part of gross or net pay.
	"""
	rows = frappe.get_list(
		"Salary Slip",
		filters=_slip_filters(companies, start, end)
		+ [
			["Salary Detail", "statistical_component", "=", 0],
			["Salary Detail", "do_not_include_in_total", "=", 0],
		],
		fields=[
			"`tabSalary Detail`.parentfield as section",
			"`tabSalary Detail`.salary_component as component",
			"sum(`tabSalary Detail`.amount) as amount",
		],
		group_by="`tabSalary Detail`.parentfield, `tabSalary Detail`.salary_component",
		order_by=None,
	)
	out = {"earnings": [], "deductions": []}
	for r in rows:
		if r.section in out and flt(r.amount):
			out[r.section].append({"label": r.component, "value": flt(r.amount)})
	for section in out.values():
		section.sort(key=lambda x: -x["value"])
	return out


def _by_company(companies, start, end):
	rows = frappe.get_list(
		"Salary Slip",
		filters=_slip_filters(companies, start, end),
		fields=["company", "sum(base_net_pay) as net", "count(distinct employee) as employees"],
		group_by="company",
		order_by=None,
	)
	abbr = dict(frappe.get_all("Company", fields=["name", "abbr"], as_list=True))
	return sorted(
		(
			{
				"company": r.company,
				"label": abbr.get(r.company) or r.company,
				"title": r.company,
				"value": flt(r.net),
				"employees": cint(r.employees),
			}
			for r in rows
		),
		key=lambda x: -x["value"],
	)


def _by_department(companies, start, end):
	"""Gross pay per department (the slip's own department, set from the Employee):
	the biggest TOP_DEPARTMENTS, then "N other departments", then "No department"."""
	rows = frappe.get_list(
		"Salary Slip",
		filters=_slip_filters(companies, start, end),
		fields=["department", "sum(base_gross_pay) as gross", "count(distinct employee) as employees"],
		group_by="department",
		order_by=None,
	)
	named = sorted(
		({"label": r.department, "value": flt(r.gross), "employees": cint(r.employees), "muted": False} for r in rows if r.department),
		key=lambda x: -x["value"],
	)
	out = named[:TOP_DEPARTMENTS]
	rest = named[TOP_DEPARTMENTS:]
	if rest:
		out.append(
			{
				"label": _("{0} other departments").format(len(rest)),
				"value": sum(x["value"] for x in rest),
				"employees": sum(x["employees"] for x in rest),
				"muted": True,
			}
		)
	unset = [r for r in rows if not r.department]
	if unset:
		out.append(
			{"label": _("No department"), "value": flt(unset[0].gross), "employees": cint(unset[0].employees), "muted": True, "unset": True}
		)
	return out


def _status(companies, start, end):
	"""Where this month's payroll stands: slips submitted / in draft, and people
	with a salary assignment but no slip yet."""
	slip_rows = frappe.get_list(
		"Salary Slip",
		filters=_slip_filters(companies, start, end, submitted_only=False),
		fields=["docstatus", "count(name) as n"],
		group_by="docstatus",
		order_by=None,
	)
	counts = {cint(r.docstatus): cint(r.n) for r in slip_rows}

	# People expected on this month's payroll: an active employee with a
	# submitted assignment that started on or before the month's last day.
	assigned = set(
		frappe.get_list(
			"Salary Structure Assignment",
			filters={"docstatus": 1, "company": ["in", companies], "from_date": ["<=", str(end)]},
			pluck="employee",
			distinct=True,
		)
	)
	if assigned:
		assigned &= set(
			frappe.get_list("Employee", filters={"name": ["in", list(assigned)], "status": "Active"}, pluck="name")
		)
	with_slip = set(
		frappe.get_list(
			"Salary Slip",
			filters=_slip_filters(companies, start, end, submitted_only=False)
			+ [["Salary Slip", "custom_payout_type", "is", "not set"]],
			pluck="employee",
			distinct=True,
		)
	)
	return {
		"submitted": counts.get(1, 0),
		"draft": counts.get(0, 0),
		"assigned": len(assigned),
		"no_slip": len(assigned - with_slip),
	}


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
