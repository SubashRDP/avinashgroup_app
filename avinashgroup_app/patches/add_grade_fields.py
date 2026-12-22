"""Grade on the Salary Structure Assignment, and Basic that includes it (payroll/grade.py).

Re-runnable:

  1. Adds the assignment's Grade section: Gov Increments, Opening Grade, and
     the worked-out Current Grade and Grade Total.
  2. Gives every structure's Basic row whose formula is exactly `base` the
     formula `base + custom_gov_increments + custom_grade_total`. The current
     grade is automatic, so an assignment's Basic includes it from the next
     time the assignment is saved (existing ones keep Grade Total 0 until then).
     A Basic row with any other formula is left alone and listed, for a person
     to add the two terms to by hand.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

OLD_FORMULA = "base"
NEW_FORMULA = "base + custom_gov_increments + custom_grade_total"


def execute():
	add_fields()
	changed, left = update_basic_rows()
	frappe.clear_cache(doctype="Salary Structure Assignment")
	print(f"Grade: Basic formula updated on {changed} structure row(s)")
	if left:
		print("  Basic rows with another formula, NOT changed — add the grade by hand:")
		for parent, formula in left:
			print(f"    {parent}: {formula}")


def add_fields():
	create_custom_fields(
		{
			"Salary Structure Assignment": [
				{
					"fieldname": "custom_grade_section",
					"label": "Grade",
					"fieldtype": "Section Break",
					"insert_after": "custom_allowances",
					"description": "Basic = Base + Gov Increments + Grade Total. All optional; blank is 0.",
				},
				{
					"fieldname": "custom_gov_increments",
					"label": "Gov Increments",
					"fieldtype": "Currency",
					"insert_after": "custom_grade_section",
					"description": "This person's government increments, in total.",
				},
				{
					"fieldname": "custom_opening_grade",
					"label": "Opening Grade",
					"fieldtype": "Currency",
					"insert_after": "custom_gov_increments",
					"description": "Last year's opening grade + last year's current grade. Filled by the year rollover.",
				},
				{
					"fieldname": "custom_grade_cb",
					"fieldtype": "Column Break",
					"insert_after": "custom_opening_grade",
				},
				{
					"fieldname": "custom_current_grade",
					"label": "Current Grade",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": "custom_grade_cb",
					"description": "(Base + Gov Increments) / 30 / 2, cut to 2 decimals.",
				},
				{
					"fieldname": "custom_grade_total",
					"label": "Grade Total",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": "custom_current_grade",
					"description": "Opening Grade + Current Grade.",
				},
			]
		},
		update=True,
	)


def update_basic_rows():
	rows = frappe.db.sql(
		"""
		select name, parent, formula from `tabSalary Detail`
		where parenttype = 'Salary Structure' and parentfield = 'earnings' and salary_component = 'Basic'
		""",
		as_dict=True,
	)
	changed, left = 0, []
	for row in rows:
		formula = (row.formula or "").strip()
		if formula == OLD_FORMULA:
			frappe.db.set_value("Salary Detail", row.name, "formula", NEW_FORMULA, update_modified=False)
			changed += 1
		elif "custom_grade_total" not in formula:
			left.append((row.parent, formula))
	return changed, left
