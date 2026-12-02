"""Turn on Miti (Nepali date) for Memo Log.

Memo Log has a "Miti" field (posting_miti) next to Date (posting_date). A Bs
Conversion record tells the Nepali date picker (rdp_common_app) and the
server-side filler (utils/bs_miti.py) that the two belong together.

Makes that record only when no Bs Conversion exists for Memo Log, so a record
a site already has (or switched off) is left as it is. Old memos get their
miti filled once from their Date.
"""

import frappe

from avinashgroup_app.utils.bs_miti import ad_to_miti, clear_cache

DOCTYPE = "Memo Log"


def execute():
	if not frappe.db.table_exists("Bs Conversion"):
		return  # rdp_common_app not installed on this site

	if not frappe.db.exists("Bs Conversion", {"doctype_names": DOCTYPE}):
		doc = frappe.new_doc("Bs Conversion")
		doc.doctype_names = DOCTYPE
		doc.append("ad_bs", {"ad_date": "posting_date", "bs_date": "posting_miti", "bs_label": "Miti", "enabled": 1})
		doc.insert(ignore_permissions=True)
		clear_cache()

	# Fill the miti on memos saved before this field existed.
	for name, posting_date in frappe.db.sql(
		"""select name, posting_date from `tabMemo Log`
		where posting_date is not null and ifnull(posting_miti, '') = ''"""
	):
		miti = ad_to_miti(posting_date)
		if miti:
			frappe.db.set_value(DOCTYPE, name, "posting_miti", miti, update_modified=False)
