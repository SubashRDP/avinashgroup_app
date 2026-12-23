"""Gov increments become a table on the Salary Structure Assignment (payroll/grade.py).

The single Gov Increments amount (patch add_grade_fields) did not show who got
which increase, or when. Now each increase is a Gov Increment row (From Date,
Fiscal Year, Amount) and Gov Increments Total is their sum, worked out on save.

Re-runnable:

  1. Adds the Gov Increments table and makes Gov Increments a read-only total.
  2. Moves any amount already in the old field into one row dated on the
     assignment's From Date, on assignments that have no rows yet, so every
     total — and so every Basic — stays what it was. Submitted assignments are
     written directly; their figures do not change.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from avinashgroup_app.payroll.grade import INCREMENTS, fiscal_year_of


def execute():
	frappe.reload_doc("avinash_group_app", "doctype", "gov_increment")
	add_fields()
	moved = move_amounts()
	frappe.clear_cache(doctype="Salary Structure Assignment")
	print(f"Gov increments: {moved} assignment(s) had an amount, moved into one table row each")


def add_fields():
	create_custom_fields(
		{
			"Salary Structure Assignment": [
				{
					"fieldname": INCREMENTS,
					"label": "Gov Increments",
					"fieldtype": "Table",
					"options": "Gov Increment",
					"insert_after": "custom_grade_section",
					"description": (
						"One row per government increment: From Date and Amount. The total adds the rows "
						"dated on or before this assignment's From Date. A new assignment copies the rows."
					),
				},
				{
					"fieldname": "custom_gov_increments",
					"label": "Gov Increments Total",
					"fieldtype": "Currency",
					"read_only": 1,
					"insert_after": INCREMENTS,
					"description": "The table's rows up to this assignment's From Date, added up.",
				},
				{
					"fieldname": "custom_opening_grade",
					"label": "Opening Grade",
					"fieldtype": "Currency",
					"insert_after": "custom_gov_increments",
					"description": "Last year's opening grade + last year's current grade. Filled by the year rollover.",
				},
			]
		},
		update=True,
	)


def move_amounts() -> int:
	moved = 0
	for a in frappe.get_all(
		"Salary Structure Assignment",
		filters={"custom_gov_increments": (">", 0), "docstatus": ("<", 2)},
		fields=["name", "from_date", "company", "custom_gov_increments"],
	):
		if frappe.db.exists("Gov Increment", {"parent": a.name, "parentfield": INCREMENTS}):
			continue
		row = frappe.new_doc("Gov Increment")
		row.update(
			{
				"parent": a.name,
				"parenttype": "Salary Structure Assignment",
				"parentfield": INCREMENTS,
				"idx": 1,
				"from_date": a.from_date,
				"fiscal_year": fiscal_year_of(a.from_date, a.company),
				"amount": a.custom_gov_increments,
			}
		)
		row.db_insert()
		moved += 1
	return moved
