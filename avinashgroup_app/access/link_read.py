"""Give a role Read on the masters a document links to, once it may create that document.

The problem. An admin ticks Create on Sales Invoice for a role (and so for every
user on a Role Profile carrying it), and the user still cannot make an invoice:
every link field -- Customer, Item, Warehouse, UOM, Price List, tax template --
fails with "You do not have Read or Select Permissions" or "Cannot Fetch
Values". Select alone is not enough: ``frappe.client.validate_link`` lets a
Select-only user pick the value but refuses to fetch ``fetch_from`` fields
(customer_name, item_name ...) without Read. So the admin goes hunting for each
master by hand, every time a role is set up or changed.

This is worse on our sites than on stock ERPNext because most doctypes carry
Custom DocPerm rows, and once a doctype has *any* Custom DocPerm, Frappe ignores
its standard DocPerm -- the stock "Sales User may read Customer" rules are gone.

What this does. When a role gets Create or Write (permlevel 0) on a doctype, the
role also gets Read (permlevel 0) on every *master* that doctype links to,
directly or through its child tables. A master is a doctype that is not
submittable, not a child table, not Single, not virtual, and not on
``DENIED_TARGETS``. That filter matters: Sales Invoice links to 51 doctypes,
among them Purchase Invoice, Purchase Order and User, which a sales clerk must
not read.

Every rule this module creates or widens is stamped in
``Custom DocPerm.custom_auto_read_from`` with the doctype(s) that caused it, so
an admin can see why a rule exists and remove it by hand.

Deliberately narrow:
- Grant only, never revoke. Removing Create on Sales Invoice leaves Read on
  Customer in place: another document, or a manual rule, may need it.
- Read only. Never Write, Create or Select-only on a master.
- Does not touch User Permissions; Company/Branch scoping still applies on top.

Landmines:
- Role Permission Manager writes checkbox ticks with ``frappe.qb.update``, so no
  ``doc_events`` on Custom DocPerm ever fire. The live trigger is therefore an
  override of the page's whitelisted ``update`` (see hooks.py), not a doc hook.
- Granting on a master that has no Custom DocPerm yet first copies its standard
  DocPerm into Custom DocPerm (``setup_custom_perms``), exactly as the
  permission manager does. From then on, permission changes shipped by an app
  update for that master no longer apply on this site.
"""

import frappe
from frappe import _
from frappe.core.page.permission_manager import permission_manager as stock_pm
from frappe.permissions import setup_custom_perms

STAMP_FIELD = "custom_auto_read_from"

# Linked doctypes never granted, even though they pass the master filter:
# security/system doctypes, and recurring-billing machinery a clerk does not need.
DENIED_TARGETS = frozenset(
	{
		"User",
		"DocType",
		"Role",
		"Role Profile",
		"Module Profile",
		"Module Def",
		"Report",
		"Page",
		"Print Format",
		"Workflow",
		"Workflow State",
		"Version",
		"File",
		"Email Account",
		"Auto Repeat",
		"Subscription",
		# Personal / payroll data: a link to these must be granted by hand.
		"Employee",
		"Job Applicant",
		"Employee Health Insurance",
		"Salary Component",
		"Salary Structure",
		# Holds account numbers; Customer/Supplier link to it.
		"Bank Account",
	}
)

# Roles never granted anything: a grant to "All" would reach every user.
SKIPPED_ROLES = frozenset({"Administrator", "Guest", "All", "Desk User"})


def masters_linked_from(doctype: str) -> list[str]:
	"""Masters reachable from ``doctype`` through visible Link fields, its own or
	its child tables'. Sorted, without duplicates."""
	found = set()
	meta = frappe.get_meta(doctype)
	for df in meta.fields:
		if df.fieldtype == "Link":
			_consider(df, found)
		elif df.fieldtype in ("Table", "Table MultiSelect") and df.options and not df.hidden:
			for cdf in frappe.get_meta(df.options).fields:
				if cdf.fieldtype == "Link":
					_consider(cdf, found)
	found.discard(doctype)
	return sorted(found)


def _consider(df, found: set) -> None:
	target = df.options
	if not target or df.hidden or target in DENIED_TARGETS or target in found:
		return
	if _is_master(target):
		found.add(target)


def _is_master(doctype: str) -> bool:
	row = frappe.db.get_value(
		"DocType", doctype, ["istable", "issingle", "is_submittable", "is_virtual"], as_dict=True
	)
	return bool(row) and not (row.istable or row.issingle or row.is_submittable or row.is_virtual)


def _can_read(role: str, doctype: str) -> bool:
	"""True if ``role`` already has a permlevel-0, not-only-if-creator Read rule on
	``doctype``, in Custom DocPerm if it has any, else in standard DocPerm."""
	table = "Custom DocPerm" if frappe.db.exists("Custom DocPerm", {"parent": doctype}) else "DocPerm"
	return bool(
		frappe.db.exists(table, {"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0, "read": 1})
	)


def grant_for(role: str, doctype: str, dry_run: bool = False) -> list[str]:
	"""Give ``role`` Read on each master ``doctype`` links to that it cannot read yet.

	Returns the masters granted (or that would be, with ``dry_run``). Does not
	commit; the caller's request or console does.
	"""
	if role in SKIPPED_ROLES or not frappe.db.exists("Role", role):
		return []
	if not frappe.db.exists("DocType", doctype) or not _is_master_or_transaction(doctype):
		return []

	granted = []
	for master in masters_linked_from(doctype):
		if _can_read(role, master):
			continue
		granted.append(master)
		if not dry_run:
			_grant_read(role, master, source=doctype)
	return granted


def _is_master_or_transaction(doctype: str) -> bool:
	"""A doctype a user creates from its own form: not a child table, not Single."""
	row = frappe.db.get_value("DocType", doctype, ["istable", "issingle"], as_dict=True)
	return bool(row) and not (row.istable or row.issingle)


def _grant_read(role: str, master: str, source: str) -> None:
	# A site that has the app code but has not migrated yet lacks the stamp
	# column; grant anyway, just without the label.
	stamped = frappe.db.has_column("Custom DocPerm", STAMP_FIELD)
	setup_custom_perms(master)
	name = frappe.db.get_value(
		"Custom DocPerm", {"parent": master, "role": role, "permlevel": 0, "if_owner": 0}
	)
	if name:
		values = {"read": 1}
		if stamped:
			stamp = frappe.db.get_value("Custom DocPerm", name, STAMP_FIELD) or ""
			values[STAMP_FIELD] = _add_source(stamp, source)
		frappe.db.set_value("Custom DocPerm", name, values)
	else:
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": master,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": role,
				"permlevel": 0,
				"read": 1,
				STAMP_FIELD: source,
			}
		).insert(ignore_permissions=True)
	frappe.db.after_commit.add(lambda: frappe.clear_cache(doctype=master))


def _add_source(stamp: str, source: str) -> str:
	sources = [s.strip() for s in stamp.split(",") if s.strip()]
	if source not in sources:
		sources.append(source)
	return ", ".join(sources)


@frappe.whitelist()
def update(doctype, role, permlevel, ptype, value=None, if_owner=0):
	"""Role Permission Manager's ``update``, then the linked-master grant when the
	tick just gave Create or Write at permlevel 0. Replaces
	``frappe.core.page.permission_manager.permission_manager.update`` via
	``override_whitelisted_methods``."""
	out = stock_pm.update(doctype, role, permlevel, ptype, value=value, if_owner=if_owner)

	if ptype in ("create", "write") and str(value) == "1" and str(permlevel) == "0":
		granted = grant_for(role, doctype)
		if granted:
			frappe.msgprint(
				_("{0} can now read these masters linked from {1}: {2}").format(
					frappe.bold(role), frappe.bold(doctype), ", ".join(granted)
				),
				title=_("Linked masters granted"),
				indicator="green",
			)
	return out


@frappe.whitelist()
def sync_all(dry_run=1, role=None):
	"""Apply the rule to every existing (role, doctype) pair with Create or Write
	at permlevel 0, so permissions set up before this module get the same
	treatment. ``role`` limits it to one role. Returns {role: {doctype: [masters]}}.

	Only ERPNext/HRMS/custom-app doctypes are scanned as sources; Frappe's own
	(DocType, User, Web Page ...) are admin tools, not documents staff create.
	Commits when not a dry run.
	"""
	frappe.only_for("System Manager")
	dry_run = frappe.utils.cint(dry_run)

	result = {}
	for src_role, doctype in _create_or_write_pairs(role):
		granted = grant_for(src_role, doctype, dry_run=bool(dry_run))
		if granted:
			result.setdefault(src_role, {})[doctype] = granted

	if not dry_run:
		frappe.db.commit()
	return result


def _create_or_write_pairs(role=None) -> list[tuple[str, str]]:
	"""Effective (role, doctype) pairs with Create or Write at permlevel 0: Custom
	DocPerm for doctypes that have it, standard DocPerm for the rest."""
	role_filter = {"role": role} if role else {}
	custom = frappe.get_all(
		"Custom DocPerm",
		filters={"permlevel": 0, **role_filter},
		or_filters={"create": 1, "write": 1},
		fields=["role", "parent"],
	)
	customised = set(frappe.get_all("Custom DocPerm", pluck="parent", distinct=True))
	standard = frappe.get_all(
		"DocPerm",
		filters={"permlevel": 0, "parent": ["not in", list(customised) or [""]], **role_filter},
		or_filters={"create": 1, "write": 1},
		fields=["role", "parent"],
	)
	frappe_modules = set(frappe.get_all("Module Def", filters={"app_name": "frappe"}, pluck="name"))
	pairs = set()
	for row in custom + standard:
		module = frappe.db.get_value("DocType", row.parent, "module")
		if module and module not in frappe_modules:
			pairs.add((row.role, row.parent))
	return sorted(pairs)
