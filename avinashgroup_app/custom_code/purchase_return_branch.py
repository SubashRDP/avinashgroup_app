"""A Purchase Invoice return must have the same Branch as its original invoice.

Skipped when the return has no Return Against, or when the original invoice has
no Branch, because there is nothing to compare with.
"""

import frappe
from frappe import _


def validate_purchase_invoice(doc, method=None):
	if not doc.is_return or not doc.return_against:
		return

	original_branch = frappe.db.get_value("Purchase Invoice", doc.return_against, "custom_branch")
	if not original_branch or doc.custom_branch == original_branch:
		return

	frappe.throw(
		_("Branch must be {0}, same as the original invoice {1}. This return has {2}.").format(
			frappe.bold(_branch_label(original_branch)),
			frappe.bold(doc.return_against),
			frappe.bold(_branch_label(doc.custom_branch)) if doc.custom_branch else _("no Branch"),
		),
		title=_("Branch Not Matching"),
	)


def _branch_label(branch):
	branch_name = frappe.db.get_value("Branch", branch, "branch")
	return f"{branch_name} ({branch})" if branch_name else branch
