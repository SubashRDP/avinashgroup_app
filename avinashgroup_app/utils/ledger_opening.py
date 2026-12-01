"""The opening balance rule shared by the ledger reports.

It is ERPNext General Ledger's rule, so a ledger report and General Ledger show the
same opening. The opening is every entry before the From Date plus the entries marked
Is Opening. Accounts Settings > "Ignore Is Opening check for reporting" decides how far
the Is Opening entries reach:

  unticked: they count on any date, also after the To Date
  ticked:   nothing dated after the To Date counts
"""

import frappe


def ignore_is_opening():
	"""True when Accounts Settings > Ignore Is Opening check for reporting is ticked."""
	return bool(
		frappe.db.get_single_value("Accounts Settings", "ignore_is_opening_check_for_reporting")
	)


def opening_date_condition(alias=""):
	"""SQL condition that picks the opening entries of a ledger report.

	The query must pass from_date and to_date. alias is the table alias the two
	columns are read from, e.g. "gle".
	"""
	prefix = f"{alias}." if alias else ""
	condition = (
		f"({prefix}posting_date < %(from_date)s OR {prefix}is_opening = 'Yes')"
	)
	if ignore_is_opening():
		condition = f"({condition} AND {prefix}posting_date <= %(to_date)s)"
	return condition
