"""A TDS account must be posted with a party (Journal Entry, Purchase Invoice).

Covers the 11111, 11122, 11123 and 11124 TDS accounts of every company. They are
found by the tax code at the start of the account name, not by account number:
in GLMI the number 348101 is TDS-SST (salary), which has no party.

Journal Entry: the row must have Party Type and Party, debit or credit.

Purchase Invoice: there is nothing to tag, the supplier is put on the TDS ledger
line by excise_ledger.modify_gl_entries. That works only when the account's type
is blank or Payable, so any other type (e.g. Tax) is stopped here; otherwise the
line would post without a party.
"""

import frappe
from frappe import _

TDS_CODES = ("11111", "11122", "11123", "11124")
PARTY_ACCOUNT_TYPES = ("", "Payable")


def is_party_tds_account(account):
	if not account:
		return False
	account_name = frappe.get_cached_value("Account", account, "account_name") or ""
	return account_name.strip().startswith(TDS_CODES)


def validate_journal_entry(doc, method=None):
	missing = [
		row
		for row in doc.get("accounts") or []
		if not (row.party_type and row.party) and is_party_tds_account(row.account)
	]
	if not missing:
		return

	lines = [
		_("Row {0}: Please tag Party Type and Party for {1}").format(row.idx, frappe.bold(row.account))
		for row in missing
	]
	frappe.throw("<br>".join(lines), title=_("Party Required"))


def validate_purchase_invoice(doc, method=None):
	accounts = [row.account_head for row in doc.get("taxes") or []]
	accounts += [row.expense_account for row in doc.get("items") or []]

	for account in dict.fromkeys(accounts):
		if not is_party_tds_account(account):
			continue
		account_type = frappe.get_cached_value("Account", account, "account_type") or ""
		if account_type not in PARTY_ACCOUNT_TYPES:
			frappe.throw(
				_("The supplier cannot be tagged on {0} because its Account Type is {1}. Please make the Account Type blank.").format(
					frappe.bold(account), frappe.bold(account_type)
				),
				title=_("Party Required"),
			)
