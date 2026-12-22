"""Grade: the yearly step added to Basic, carried on the Salary Structure Assignment.

The rule (user, 2026-12-22), for every company, per person:

    current grade  = (base + gov increments) / 30 / 2     (half a day of scale pay)
    opening grade  = last year's opening grade + last year's current grade
    grade total    = opening grade + current grade
    Basic          = base + gov increments + grade total

Gov increments are the person's government increments, one amount per person.
Gov increments and opening grade are optional; blank is 0. The current grade
is always worked out, for everyone (user, 2026-12-22: no tick, automatic).

Amounts are cut to 2 decimals, never rounded: 12,170 / 60 = 202.8333… is 202.83.

Where it is used:
  * Salary Structure Assignment validate (hooks.py) fills Current Grade and
    Grade Total.
  * The structures' Basic row reads `base + custom_gov_increments +
    custom_grade_total` (onboarding.structure_rows; patch add_grade_fields
    for the structures already made), so SSF 20 % / 31 % follow it.
  * year_rollover carries the opening grade into the new year; Salary
    Revision and Salary Assignment Upload carry the fields over.
  * `full_basic` is the same Basic for everything priced off a month's basic:
    overtime and late fine (attendance_allowance._hourly_basic), leave
    encashment (leave_encashment.per_day_rate) and Dashain
    (festival_allowance.monthly_basic). Before the grade had its own fields it
    was folded into `base` (onboarding: basic + increments + grade), so these
    always included it; reading `base` alone now would drop it.
"""

from decimal import ROUND_DOWN, Decimal

from frappe.utils import flt

#: (base + gov increments) / DAYS / 2
DAYS = 30

#: The fields a new assignment takes over from the person's previous one.
CARRIED = ("custom_gov_increments", "custom_opening_grade")


def cut(value) -> float:
	"""`value` cut (not rounded) to 2 decimals. Decimal, so 0.29 never turns into 0.28."""
	return float(Decimal(str(flt(value))).quantize(Decimal("0.01"), rounding=ROUND_DOWN))


def current_grade(base, gov_increments) -> float:
	return cut(Decimal(str(flt(base) + flt(gov_increments))) / DAYS / 2)


def set_grade(doc, method=None):
	"""Salary Structure Assignment validate: fill Current Grade and Grade Total."""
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
	"""The opening grade of the year after `assignment`'s: its opening plus its current grade."""
	return cut(flt(assignment.get("custom_opening_grade")) + flt(assignment.get("custom_current_grade")))


def carried(assignment) -> dict:
	"""The grade inputs a new assignment takes over from `assignment` (blank when there is none)."""
	return {f: (assignment.get(f) if assignment else 0) or 0 for f in CARRIED}
