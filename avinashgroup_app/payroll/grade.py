"""Grade: the yearly step added to Basic, carried on the Salary Structure Assignment.

The rule (user, 2026-12-22), for every company, per person:

    current grade  = (base + gov increments) / 30 / 2     (half a day of scale pay)
    opening grade  = last year's opening grade + last year's current grade
    grade total    = opening grade + current grade
    Basic          = base + gov increments + grade total

Gov increments are kept as a table on the assignment (Gov Increment: From
Date, Fiscal Year, Amount), one row per increase, because a person's increments
come in different years and HR needs to see who got what, when. The table
replaced a single amount field (user, 2026-12-22). Gov Increments Total
(`custom_gov_increments`, read only) is the sum of the rows dated on or before
the assignment's From Date — a row dated later counts on the assignment that
starts then. A new assignment copies the rows (Duplicate in the desk, year
rollover, Salary Revision, Salary Assignment Upload). Gov increments and
opening grade are optional; blank is 0. The current grade is always worked out,
for everyone (user, 2026-12-22: no tick, automatic).

Amounts are cut to 2 decimals, never rounded: 12,170 / 60 = 202.8333… is 202.83.

Where it is used:
  * Salary Structure Assignment validate (hooks.py) fills Current Grade and
    Grade Total.
  * The structures' Basic row reads `base + custom_gov_increments +
    custom_grade_total` (onboarding.structure_rows; patch add_grade_fields
    for the structures already made), so SSF 20 % / 31 % follow it.
  * A new fiscal year's assignment opens at last year's opening + last year's
    current grade (user, 2026-12-23: calculated, but editable). `set_grade`
    fills it on a new assignment whose From Date is past the end of the fiscal
    year of the person's previous assignment, unless HR typed another figure —
    it replaces only a blank or the copied previous opening (Duplicate copies
    it). The form fills it as soon as From Date / Employee are set
    (`get_new_year_opening`). A saved assignment is never recalculated, so an
    edit stays. Same fiscal year (Salary Revision, a mid-year change): the
    opening is carried unchanged. year_rollover sets it the same way.
    "Last year" is the person's assignment in that fiscal year with the highest
    Gov Increments Total (latest on a tie) — a year can hold several (user,
    2026-12-23) — and its current grade is (base + gov increments) / 30 / 2.
  * `full_basic` is the same Basic for everything priced off a month's basic:
    overtime and late fine (attendance_allowance._hourly_basic), leave
    encashment (leave_encashment.per_day_rate) and Dashain
    (festival_allowance.monthly_basic). Before the grade had its own fields it
    was folded into `base` (onboarding: basic + increments + grade), so these
    always included it; reading `base` alone now would drop it.
"""

from decimal import ROUND_DOWN, Decimal

import frappe
from frappe.utils import flt, getdate

#: (base + gov increments) / DAYS / 2
DAYS = 30

#: The fields a new assignment takes over from the person's previous one
#: (the Gov Increment rows are copied with `copy_increments`).
CARRIED = ("custom_opening_grade",)
INCREMENTS = "custom_gov_increment_rows"


def cut(value) -> float:
	"""`value` cut (not rounded) to 2 decimals. Decimal, so 0.29 never turns into 0.28."""
	return float(Decimal(str(flt(value))).quantize(Decimal("0.01"), rounding=ROUND_DOWN))


def current_grade(base, gov_increments) -> float:
	return cut(Decimal(str(flt(base) + flt(gov_increments))) / DAYS / 2)


def fiscal_year_of(date, company=None):
	"""The Fiscal Year spanning `date` (the company's own first, if it has one), or None."""
	if not date:
		return None
	date = getdate(date)
	years = frappe.get_all(
		"Fiscal Year",
		filters={"year_start_date": ("<=", date), "year_end_date": (">=", date), "disabled": 0},
		pluck="name",
	)
	if company and len(years) > 1:
		own = frappe.get_all(
			"Fiscal Year Company", filters={"parent": ("in", years), "company": company}, pluck="parent"
		)
		years = own or years
	return years[0] if years else None


def gov_increments_total(doc) -> float:
	"""The rows dated on or before the assignment's From Date, added up. Fills each row's dates on the way."""
	start = getdate(doc.from_date) if doc.get("from_date") else None
	total = 0.0
	for row in doc.get(INCREMENTS) or []:
		row.from_date = row.from_date or doc.get("from_date")
		row.fiscal_year = fiscal_year_of(row.from_date, doc.get("company"))
		if start is None or (row.from_date and getdate(row.from_date) <= start):
			total += flt(row.amount)
	return flt(total, 2)


def previous_assignment(employee, from_date, exclude=None):
	"""The person's latest submitted assignment starting before `from_date`, or None."""
	if not (employee and from_date):
		return None
	filters = {"employee": employee, "docstatus": 1, "from_date": ("<", getdate(from_date))}
	if exclude:
		filters["name"] = ("!=", exclude)
	return frappe.db.get_value(
		"Salary Structure Assignment",
		filters,
		["name", "from_date", "company", "custom_opening_grade", "custom_current_grade"],
		as_dict=True,
		order_by="from_date desc",
	)


def year_of(assignment):
	"""(start, end) dates of the fiscal year `assignment` starts in, or None."""
	year = fiscal_year_of(assignment.from_date, assignment.get("company"))
	if not year:
		return None
	return frappe.db.get_value("Fiscal Year", year, ["year_start_date", "year_end_date"])


def last_years_assignment(employee, from_date, exclude=None):
	"""When `from_date` starts a new fiscal year: the person's assignment of the previous one with the
	highest Gov Increments Total (latest on a tie), and every opening that year carried; else (None, ()).

	"Starts a new year" = past the end of the fiscal year the latest earlier assignment
	began in — compared with that year's end date, so it works before next year's Fiscal
	Year record exists. No fiscal year for it → (None, ()): no guess."""
	previous = previous_assignment(employee, from_date, exclude)
	span = previous and year_of(previous)
	if not span or getdate(from_date) <= getdate(span[1]):
		return None, ()
	filters = {"employee": employee, "docstatus": 1, "from_date": ("between", span)}
	if exclude:
		filters["name"] = ("!=", exclude)
	year = frappe.get_all(
		"Salary Structure Assignment",
		filters=filters,
		fields=["name", "from_date", "base", "custom_gov_increments", "custom_opening_grade"],
		order_by="from_date desc",
	)
	best = max(year, key=lambda a: flt(a.custom_gov_increments))  # max keeps the first (latest) on a tie
	return best, tuple(flt(a.custom_opening_grade, 2) for a in year)


def new_year_opening(employee, from_date, exclude=None):
	"""(new opening grade, openings last year carried) when `from_date` starts a new fiscal year; else (None, ())."""
	last, openings = last_years_assignment(employee, from_date, exclude)
	if not last:
		return None, ()
	return next_year_opening(last), openings


@frappe.whitelist()
def get_new_year_opening(employee, from_date, name=None):
	"""For the form: the opening grade a new fiscal year's assignment starts at, or None (same year / no previous)."""
	frappe.has_permission("Salary Structure Assignment", "create", throw=True)
	opening, openings = new_year_opening(employee, from_date, name)
	if opening is None:
		return None
	return {"opening": opening, "previous_openings": list(openings)}


def set_grade(doc, method=None):
	"""Salary Structure Assignment validate: Gov Increments Total from the table, then Current Grade and Grade Total.

	On a new assignment that starts a new fiscal year, Opening Grade is also set to
	last year's opening + current grade, unless HR typed another figure."""
	if doc.is_new():
		opening, openings = new_year_opening(doc.employee, doc.from_date)
		# Replace only a blank or an opening copied from last year (Duplicate); keep a figure HR typed.
		if opening is not None and flt(doc.get("custom_opening_grade"), 2) in (0, *openings):
			doc.custom_opening_grade = opening
	doc.custom_gov_increments = gov_increments_total(doc)
	doc.custom_current_grade = current_grade(doc.base, doc.get("custom_gov_increments"))
	doc.custom_grade_total = cut(flt(doc.get("custom_opening_grade")) + flt(doc.custom_current_grade))


def full_basic(assignment) -> float:
	"""A month's Basic on `assignment` (a dict, or None → 0): base + gov increments + grade total,
	the same sum as the structures' Basic row."""
	if not assignment:
		return 0.0
	return flt(
		flt(assignment.get("base"))
		+ flt(assignment.get("custom_gov_increments"))
		+ flt(assignment.get("custom_grade_total")),
		2,
	)


def next_year_opening(assignment) -> float:
	"""The opening grade of the year after `assignment`'s: its opening plus its current grade,
	(base + gov increments) / 30 / 2 — worked out again, not read back."""
	return cut(
		flt(assignment.get("custom_opening_grade"))
		+ current_grade(assignment.get("base"), assignment.get("custom_gov_increments"))
	)


def carried(assignment) -> dict:
	"""The grade inputs a new assignment takes over from `assignment` (blank when there is none)."""
	return {f: (assignment.get(f) if assignment else 0) or 0 for f in CARRIED}


def copy_increments(source_name, target) -> None:
	"""Append every Gov Increment row of assignment `source_name` to the new assignment `target`."""
	if not source_name:
		return
	for row in frappe.get_all(
		"Gov Increment",
		filters={"parent": source_name, "parenttype": "Salary Structure Assignment", "parentfield": INCREMENTS},
		fields=["from_date", "fiscal_year", "amount"],
		order_by="idx",
	):
		target.append(INCREMENTS, row)
