# Copyright (c) 2026, Avinash Group and contributors
# For license information, please see license.txt

"""The first date the customer portal shows data for.

Portal users (logins in some Customer's Portal Users table) see invoices,
orders and report rows dated on or after the start of PORTAL_FROM_FISCAL_YEAR.
An entry marked Is Opening is shown whatever its date, so the year's opening
balance is never cut off.

Staff and other non-portal logins are not limited.

If the Fiscal Year record does not exist on a site, there is no cut-off.
"""

import frappe
from frappe.utils import getdate

PORTAL_FROM_FISCAL_YEAR = "83/84"


def portal_start_date():
	"""Start date of PORTAL_FROM_FISCAL_YEAR, or None if that Fiscal Year is missing."""
	start = frappe.db.get_value("Fiscal Year", PORTAL_FROM_FISCAL_YEAR, "year_start_date")
	return getdate(start) if start else None


def is_portal_user(user=None):
	"""True if the login is in some Customer's Portal Users table."""
	return bool(
		frappe.db.exists(
			"Portal User",
			{"user": user or frappe.session.user, "parenttype": "Customer"},
		)
	)


def cutoff_for_session():
	"""The cut-off date for the logged-in user, or None if they are not limited."""
	start = portal_start_date()
	if start and is_portal_user():
		return start
	return None


def clamp_period(from_date, to_date):
	"""Move from_date up to the cut-off for a portal user.

	Returns (from_date, to_date, empty). `empty` is True when the whole period
	is before the cut-off, so the caller shows nothing.
	"""
	start = cutoff_for_session()
	if not start:
		return from_date, to_date, False

	if getdate(to_date) < start:
		return from_date, to_date, True
	if getdate(from_date) < start:
		from_date = str(start)
	return from_date, to_date, False


def doc_is_visible(doc):
	"""Whether a portal user may open this Sales Invoice / Sales Order."""
	start = cutoff_for_session()
	if not start:
		return True

	if doc.get("is_opening") == "Yes":
		return True
	date = doc.get("posting_date") or doc.get("transaction_date")
	return not date or getdate(date) >= start
