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

- "SSF + income tax" adds the deduction components in STATUTORY_DEPOSITS
  below, the same list the "Due soon" card and the Salary Tax and SSF Deposit
  report use.
- Earnings / Deductions leave out statistical and "do not include in total"
  components: those are not part of gross or net pay.
- No Branch: no employee has a branch set (2026-11-15, mysite1).

Who sees what
-------------
Only HR Manager / HR User / System Manager, and the figures only for someone
who may read Salary Slips (otherwise the rows come back empty). Every number
is read through `frappe.get_list`, so Company User Permissions apply exactly
as in the Salary Slip list.

This month (moved from the HR dashboard, 2026-12-06)
----------------------------------------------------
Per company, for the payroll month (the current BS month, or the latest of
the last few with attendance or slips, as the HR page picked it): the month
close steps, the TDS / SSF deposits due and the Dashain allowance deadline,
payroll runs still in draft, and the employee data payroll needs. These
describe today, so the fiscal-year pick does not move them.

Read-only: nothing in this module writes.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from avinashgroup_app.board_kit import timeline as tl
from avinashgroup_app.hr.hr_dashboard import _bs_short, _default_month, _step_month
from rdp_common_app.utils.bs_boundaries import bs_to_ad, get_bs_month_name, get_bs_month_range

ROLES = ("HR Manager", "HR User", "System Manager")

# Statutory deposits on a month's salary, as (label, salary component, BS day of
# the following month by which it must be deposited).
#   TDS — Income Tax Act 2058 s.90: tax withheld is deposited within 25 days of
#         the month's end.
#   SSF — Social Security Act 2075: contributions within 15 days of the month's
#         end. The SSF deduction already holds the full 31% (the employer's 20%
#         is added to gross as "SSF Addition" and deducted with the 11%).
STATUTORY_DEPOSITS = (
	("TDS on salary", "Income Tax", 25),
	("SSF contribution", "SSF", 15),
)

# Labour Act 2074: the festival allowance is paid before the main festival.
# Dashain's first holiday differs per company and per sheet: Ghatasthapana at NGN,
# Maha Ashtami at NGG / NGK (2083 lists), Fulpati on the setup_year defaults.
# The deadline is the earliest upcoming holiday matching any of these names, in
# English or Nepali; warn this many days ahead.
DASHAIN_HOLIDAY_NAMES = (
	"Ghatasthapana", "घटस्थापना", "Fulpati", "फूलपाती", "Saptami", "सप्तमी",
	"Ashtami", "अष्टमी", "Nawami", "Navami", "नवमी", "Dashami", "दशमी",
)
DASHAIN_WARN_DAYS = 45

# "This month" also looks this many months back: a month whose payroll is not
# finished (not run, journal not posted, not paid) is listed as a warning, and
# its TDS / SSF deposits still show in "Due soon".
EARLIER_MONTHS = 3

# Nothing in the books says a deposit was made (no deposit voucher is linked to
# the month), so a late deposit is shown only this many days past its due date,
# then dropped; otherwise every old month would read "late" for ever.
LATE_DAYS_SHOWN = 30

# Employee data payroll needs: (field, label, SQL condition on tabEmployee e,
# what happens while it stays blank). Plus "no Salary Structure Assignment",
# worked out in _payroll_gaps.
PAYROLL_GAPS = [
	("payroll_cost_center", _("Payroll Cost Center"), "ifnull(e.payroll_cost_center,'')=''",
		_("Journal cannot split by cost centre")),
]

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
#   pay_month: "Mangsir 2083", the month the "now" figures describe
#   now:    one dict per company (same order as companies):
#           close (month close steps), deposits (this month's and the
#           EARLIER_MONTHS before it, late ones kept LATE_DAYS_SHOWN days),
#           dashain, runs (draft payroll entries), gaps {active, items},
#           earlier [{month, steps}] months before pay_month with payroll steps


@frappe.whitelist()
def get_board(fiscal_years=None, force=0):
	"""Every figure of the Payroll board for the picked fiscal years."""
	frappe.only_for(ROLES)
	years, picked = tl.timeline(fiscal_years)
	companies = tl.companies_for_user()
	if not companies:
		frappe.throw(_("You do not have access to any company."))
	return tl.cached(["payroll_board:v4", picked], lambda: _board(years, picked, companies), force)


def _board(years, picked, companies):
	out = tl.header(years, picked, companies)
	out.update(days=[], payout_types=[], emps=[], depts=[], dept_names=[], comps=[], comp_names=[], pay_month="", now=[])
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

	year, month = _default_month(names)
	start, end = get_bs_month_range(year, month)
	out["pay_month"] = f"{get_bs_month_name(month)} {year}"
	can_read_runs = frappe.has_permission("Payroll Entry", "read")
	earlier_months = [_step_month(year, month, -k) for k in range(1, EARLIER_MONTHS + 1)]
	for name in names:
		one = [name]
		statutory = _statutory(one, year, month, start)
		deposits, earlier = list(statutory["deposits"]), []
		for y, m in earlier_months:
			s, e = get_bs_month_range(y, m)
			deposits += [d for d in _statutory(one, y, m, s)["deposits"] if d["days_left"] >= -LATE_DAYS_SHOWN]
			for row in _month_close(one, s, e):
				earlier.append({"month": f"{get_bs_month_name(m)} {y}", "steps": {x["key"]: x["state"] for x in row["steps"]}})
		out["now"].append({
			"close": _month_close(one, start, end),
			"deposits": deposits,
			"dashain": statutory["dashain"],
			"runs": frappe.db.count("Payroll Entry", {"docstatus": 0, "company": name}) if can_read_runs else 0,
			"gaps": _payroll_gaps(one),
			"earlier": earlier,
		})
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
# This month: month close, deposits due, payroll data missing
# ---------------------------------------------------------------------------


def _month_close(companies, start, end):
	"""Where each paying company is in closing this month's payroll.

	The steps HR walks every month, in order: attendance marked, overtime
	sheets submitted, payroll entry, slips submitted, salary journal, bank
	payment. Only companies with at least one salary assignment are listed —
	GLMI, GEPL and SGU have no payroll yet and a row of blanks would read as
	a failure.
	"""
	paying = frappe.db.sql_list(
		"""select distinct company from `tabSalary Structure Assignment`
		where docstatus=1 and company in %(c)s and from_date<=%(e)s""",
		{"c": companies, "e": end},
	)
	if not paying:
		return []
	abbr = dict(frappe.get_all("Company", fields=["name", "abbr"], as_list=True))
	args = {"c": paying, "s": start, "e": end}

	def per_company(sql):
		return {r[0]: r[1:] for r in frappe.db.sql(sql, args)}

	attendance = per_company(
		"""select company, count(*) from tabAttendance where docstatus=1 and company in %(c)s
		and attendance_date between %(s)s and %(e)s group by company"""
	)
	overtime = per_company(
		"""select company, sum(docstatus=1), sum(docstatus=0) from `tabOvertime Sheet`
		where docstatus<2 and company in %(c)s and work_date between %(s)s and %(e)s group by company"""
	)
	entries = per_company(
		"""select company, max(docstatus), count(*) from `tabPayroll Entry`
		where docstatus<2 and company in %(c)s and start_date=%(s)s group by company"""
	)
	slips = per_company(
		"""select company, sum(docstatus=1), sum(docstatus=0) from `tabSalary Slip`
		where docstatus<2 and company in %(c)s and start_date=%(s)s group by company"""
	)
	journals = per_company(
		"""select pe.company, sum(je.voucher_type<>'Bank Entry'), sum(je.voucher_type='Bank Entry')
		from `tabPayroll Entry` pe
		join `tabJournal Entry` je on je.docstatus=1 and exists (
			select 1 from `tabJournal Entry Account` a
			where a.parent=je.name and a.reference_type='Payroll Entry' and a.reference_name=pe.name)
		where pe.docstatus=1 and pe.company in %(c)s and pe.start_date=%(s)s group by pe.company"""
	)

	rows = []
	for company in paying:
		ot_done, ot_draft = overtime.get(company, (0, 0))
		pe_status, _count = entries.get(company, (None, 0))
		slip_done, slip_draft = slips.get(company, (0, 0))
		je_count, bank_count = journals.get(company, (0, 0))
		steps = [
			_step("attendance", _("Attendance"), "done" if attendance.get(company) else "todo",
				_("{0} days").format(int(attendance[company][0])) if attendance.get(company) else ""),
			_step("overtime", _("Overtime"), "draft" if flt(ot_draft) else ("done" if flt(ot_done) else "none"),
				_("{0} draft").format(int(ot_draft)) if flt(ot_draft) else ""),
			_step("payroll_entry", _("Payroll entry"),
				{1: "done", 0: "draft"}.get(pe_status, "todo") if pe_status is not None else "todo", ""),
			_step("slips", _("Slips"), "draft" if flt(slip_draft) else ("done" if flt(slip_done) else "todo"),
				str(int(flt(slip_done))) if flt(slip_done) else ""),
			_step("journal", _("Journal"), "done" if flt(je_count) else "todo", ""),
			_step("bank", _("Paid"), "done" if flt(bank_count) else "todo", ""),
		]
		rows.append({"company": company, "abbr": abbr.get(company, company), "steps": steps})
	return rows


def _step(key, label, state, note):
	# state: done | draft | todo | none (step not needed this month)
	return {"key": key, "label": label, "state": state, "note": note}


def _statutory(companies, year, month, start):
	"""Deposits owed on this month's salary, and the Dashain allowance deadline."""
	next_y, next_m = _step_month(year, month, 1)
	amounts = dict(
		frappe.db.sql(
			"""select sd.salary_component, sum(sd.amount) from `tabSalary Detail` sd
			join `tabSalary Slip` s on s.name=sd.parent
			where s.docstatus=1 and s.company in %(c)s and s.start_date=%(s)s
				and sd.parentfield='deductions' and sd.salary_component in %(comp)s
			group by sd.salary_component""",
			{"c": companies, "s": start, "comp": [c for _l, c, _d in STATUTORY_DEPOSITS]},
		)
	)
	date_today = getdate(today())
	items = []
	for label, component, bs_day in STATUTORY_DEPOSITS:
		amount = flt(amounts.get(component))
		if not amount:
			continue
		due = bs_to_ad(next_y, next_m, bs_day)
		items.append(
			{
				"label": _(label),
				"amount": amount,
				"due": str(due),
				"due_bs": f"{bs_day} {get_bs_month_name(next_m)}",
				"days_left": (due - date_today).days,
				"for_month": f"{get_bs_month_name(month)} {year}",
			}
		)

	dashain = _dashain_deadline(companies, date_today)
	return {"deposits": items, "dashain": dashain}


def _dashain_deadline(companies, date_today):
	holiday_lists = [
		h for h in frappe.get_all("Company", filters={"name": ["in", companies]}, pluck="default_holiday_list") if h
	]
	if not holiday_lists:
		return None
	name_match = " or ".join(f"description like %(n{i})s" for i in range(len(DASHAIN_HOLIDAY_NAMES)))
	fulpati = frappe.db.sql(
		f"""select min(holiday_date) from tabHoliday where parent in %(h)s
		and weekly_off = 0 and ({name_match}) and holiday_date >= %(t)s""",
		{
			"h": holiday_lists,
			"t": date_today,
			**{f"n{i}": f"%{n}%" for i, n in enumerate(DASHAIN_HOLIDAY_NAMES)},
		},
	)[0][0]
	if not fulpati or (fulpati - date_today).days > DASHAIN_WARN_DAYS:
		return None
	return {
		"deadline": str(fulpati),
		"deadline_bs": _bs_short(fulpati),
		"days_left": (fulpati - date_today).days,
	}


def _payroll_gaps(companies):
	"""Active employees missing data that payroll needs, in the companies that
	run payroll (at least one submitted Salary Structure Assignment), the same
	companies the month close lists. A company with no payroll in ERPNext (GLMI,
	GEPL, SGU on mysite1) would otherwise count every employee as missing, for ever."""
	companies = frappe.db.sql_list(
		"""select distinct company from `tabSalary Structure Assignment`
		where docstatus=1 and company in %(c)s and from_date<=%(d)s""",
		{"c": companies, "d": today()},
	)
	if not companies:
		return {"active": 0, "items": []}
	active = frappe.db.count("Employee", {"status": "Active", "company": ["in", companies]})
	gaps = []
	for field, label, condition, consequence in PAYROLL_GAPS:
		count = frappe.db.sql(
			f"select count(*) from tabEmployee e where e.status='Active' and e.company in %(c)s and {condition}",
			{"c": companies},
		)[0][0]
		if count:
			gaps.append({"field": field, "label": label, "count": count, "consequence": consequence})

	no_assignment = frappe.db.sql(
		"""select count(*) from tabEmployee e where e.status='Active' and e.company in %(c)s
		and not exists (select 1 from `tabSalary Structure Assignment` a
			where a.employee=e.name and a.docstatus=1 and a.from_date<=%(d)s)""",
		{"c": companies, "d": today()},
	)[0][0]
	if no_assignment:
		gaps.append(
			{
				"field": "salary_structure_assignment",
				"label": _("Salary Structure Assignment"),
				"count": no_assignment,
				"consequence": _("Left out of every payroll run"),
			}
		)
	return {"active": active, "items": gaps}


# ---------------------------------------------------------------------------
# Links and reports
# ---------------------------------------------------------------------------

# (group label, icon, [(type, name, label)]); type is report, doctype (its
# list) or new (a blank form). "Payroll work" is the monthly routine, first.
MENU = [
	("Payroll work", "wallet", [
		("new", "Payroll Entry", "Run Payroll"),
		("doctype", "Payroll Entry", "Payroll Entries"),
		("doctype", "Salary Slip", "Salary Slips"),
		("doctype", "Payroll Adjustment", "Payroll Adjustments"),
		("doctype", "Additional Salary", "Additional Salary"),
		("doctype", "Employee Advance", "Employee Advances"),
		("doctype", "Salary Revision", "Salary Revisions"),
		("doctype", "Salary Structure Assignment", "Structure Assignments"),
	]),
	("Salary", "wallet", [
		("report", "Salary Register", "Salary Register"),
		("report", "Avinas Salary Statement", "Salary Statement"),
		("report", "Bank Remittance", "Bank Remittance"),
		("report", "Salary Payments Based On Payment Mode", "Salary by Payment Mode"),
	]),
	("Tax & SSF", "receipt", [
		("report", "Salary Tax and SSF Deposit", "Salary Tax and SSF Deposit"),
		("report", "Income Tax Computation", "Income Tax Computation"),
		("report", "Income Tax Deductions", "Income Tax Deductions"),
	]),
	("Attendance & leave", "clock", [
		("report", "Monthly Attendance BS", "Monthly Attendance BS"),
		("report", "Yearly Leave Details BS", "Yearly Leave Details BS"),
		("report", "Employee Leave Balance", "Employee Leave Balance"),
		("report", "Employee Advance Summary", "Employee Advance Summary"),
	]),
	("Setup", "gear", [
		("doctype", "Salary Structure", "Salary Structures"),
		("doctype", "Salary Component", "Salary Components"),
		("doctype", "Income Tax Slab", "Income Tax Slabs"),
		("doctype", "Payroll Period", "Payroll Periods"),
		("doctype", "Payroll Settings", "Payroll Settings"),
	]),
]


@frappe.whitelist()
def get_menu():
	"""The links and reports, minus anything missing, disabled or not allowed for the user."""
	frappe.only_for(ROLES)
	groups = []
	for label, icon, items in MENU:
		visible = []
		for kind, name, item_label in items:
			if kind == "report":
				if not frappe.db.exists("Report", name):
					continue
				report = frappe.get_cached_doc("Report", name)
				if report.disabled or not report.is_permitted():
					continue
			else:
				if not frappe.db.exists("DocType", name):
					continue
				if not frappe.has_permission(name, "create" if kind == "new" else "read"):
					continue
			visible.append({"type": kind, "name": name, "label": _(item_label)})
		if visible:
			groups.append({"label": _(label), "icon": icon, "items": visible})
	return groups
