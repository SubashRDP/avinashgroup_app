# access/ — who can do what

Code that changes **role permissions** (Custom DocPerm), so that setting up a
role or a Role Profile takes fewer manual steps.

## What `access/` owns

| File | What it owns | Entry point |
|---|---|---|
| `link_read.py` | A role that may Create or Write a document gets Read on the masters that document links to (Customer, Item, Warehouse, UOM, tax templates …), so its link fields work | Role Permission Manager tick (override of the page's `update` in `hooks.py`); `sync_all` for existing rules |

## Using it

- **Live:** tick Create or Write for a role in Role Permissions Manager. A green
  message lists the masters the role was given Read on.
- **Existing rules:** run a dry run first, then apply:

  ```python
  # bench --site <site> console
  from avinashgroup_app.access.link_read import sync_all
  sync_all(dry_run=1)            # {role: {doctype: [masters]}}, changes nothing
  sync_all(dry_run=1, role="Sales User")
  sync_all(dry_run=0)            # applies and commits
  ```

- **Why does this rule exist?** Every rule it adds or widens shows the source
  doctype(s) in Custom DocPerm's `Auto Read From` field:

  ```sql
  SELECT parent, role, custom_auto_read_from FROM `tabCustom DocPerm`
  WHERE IFNULL(custom_auto_read_from, '') != '';
  ```

## Not here

- No revoking. Taking Create away leaves the Read rules; clean up by hand using
  `custom_auto_read_from`.
- User Permissions (Company / Branch scoping) are untouched and still apply.
- Which roles a user has is the Role Profile's job, not this package's.
