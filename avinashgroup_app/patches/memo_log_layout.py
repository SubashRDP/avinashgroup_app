"""Memo Log form layout on every site: memo section in 3 columns x 2 rows,
Miti right below Date, Approval History at the bottom.

memo_log.json already has this order, but two things can override it:

* The approval engine (custom_code/dynamic_approval.py) adds its Approval
  History section with insert_after = amended_from, i.e. between the top
  details and the memo text. Here its insert_after is moved to the last field.
* A site where the form was rearranged in Customize Form keeps a saved
  "field_order" (Property Setter). That saved order beats the JSON and
  insert_after, so on such a site the order is fixed inside it as well:
  the memo fields are put in the new order right after the Memo section
  break, Miti right after Date, and the two Approval History fields at the
  very end. Everything else in the saved order is left as it is.

Safe to run again: it only moves fields into the places described above.
Landmine: pressing "Setup Workflow" for Memo Log resets the history's
insert_after (and un-hides the Approval Hierarchy table), so run this patch's
execute() and memo_log_hide_approval_fields.execute() again after that.
"""

import json

import frappe

DOCTYPE = "Memo Log"
HISTORY_FIELDS = ["custom_section_approval_history", "custom_approval_history"]
LAST_JSON_FIELD = "approvers"

# Frappe fills columns top to bottom, so this reads as two rows:
#   Memo Heading | To      | From
#   CC           | Subject |
MEMO_SECTION = "memo_section"
MEMO_FIELDS = ["memo_title", "memo_cc", "column_break_memo", "memo_to", "subject", "column_break_memo2", "memo_from"]


def execute():
	name = frappe.db.get_value("Custom Field", {"dt": DOCTYPE, "fieldname": HISTORY_FIELDS[0]})
	if name:
		frappe.db.set_value("Custom Field", name, "insert_after", LAST_JSON_FIELD)

	fix_saved_field_order()
	frappe.clear_cache(doctype=DOCTYPE)


def fix_saved_field_order():
	setter = frappe.db.get_value(
		"Property Setter", {"doc_type": DOCTYPE, "property": "field_order"}, ["name", "value"], as_dict=True
	)
	if not setter or not setter.value:
		return  # no saved order: the JSON order and insert_after apply

	order = json.loads(setter.value)

	# memo fields, in the new order, right after the Memo section break
	if MEMO_SECTION in order:
		order = [f for f in order if f not in MEMO_FIELDS]
		at = order.index(MEMO_SECTION) + 1
		order[at:at] = MEMO_FIELDS

	# Miti right after Date
	if "posting_date" in order:
		order = [f for f in order if f != "posting_miti"]
		order.insert(order.index("posting_date") + 1, "posting_miti")

	# Approval History at the very end
	order = [f for f in order if f not in HISTORY_FIELDS] + HISTORY_FIELDS

	frappe.db.set_value("Property Setter", setter.name, "value", json.dumps(order))
