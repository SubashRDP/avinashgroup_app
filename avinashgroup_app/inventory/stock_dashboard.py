"""Data behind the Stock dashboard at the top of the stock Stock workspace.

public/js/trade_workspace.js mounts public/js/stock_dashboard.js on
/app/stock. It is built on the board kit (board_kit/README.md), so it looks
and behaves like the CEO Dashboard: one answer per fiscal-year pick, every
click (company, gear, bar) worked out in the browser. It answers: how much LP
Gas went out and came in, through what document, from which warehouse and
company, and what else moved.

Movement only — no "stock in hand", no stock value
--------------------------------------------------
On these sites the Stock Ledger cannot give a believable balance or value:

- Gas is issued from stock on every Sales Invoice, but most gas purchases are
  not received into stock (Shrawan 2083, NGI: ~22 lakh kg out, ~2 lakh kg in),
  so the LP Gas bins run to about minus 9.7 crore kg (mysite1, 2026-11-15).
- Every Sales Invoice stock entry has valuation rate 0 (also noted in
  ceo_dashboard/money.py), so stock value and cost of goods sold read as zero.

The movement itself — what was issued and received, per day, item, warehouse
and voucher — comes straight from submitted documents and is reliable, so
that is all this page shows (agreed with the user, 2026-11-15). The page says
so in a small note.

What counts
-----------
- "LP Gas" = items whose Item Group is named "LP Gas" (one per company, kept
  in Kg). All gas figures are in Kg; the page shows them in MT.
- Out = Stock Ledger Entries with negative quantity, In = positive; cancelled
  entries left out. By voucher: Sales Invoice / Delivery Note / POS Invoice
  out = sold, in = sales return; Purchase Invoice / Purchase Receipt in =
  purchased, out = purchase return; anything else (Stock Entry, Stock
  Reconciliation) = other. The browser applies this split (VOUCHER_KIND).
- Other items each keep their own unit, so they are listed per item, never
  added together.

Who sees what
-------------
Stock User / Stock Manager / Accounts Manager / System Manager, and only with
read permission on Stock Ledger Entry. Figures go through `frappe.get_list`,
so Company User Permissions apply. Warehouses and Stock Ledger Entries carry no
branch, so there is no branch filter.

Speed
-----
Everything is summed in SQL (get_list group_by), never per ledger row in
Python. Out and in are read as two queries each, because get_list does not
allow a CASE inside its fields. Answers are cached 30 min per user
(board_kit/timeline.cached).

Read-only: nothing in this module writes. See docs/stock-dashboard.md.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

ROLES = ("Stock User", "Stock Manager", "Accounts Manager", "System Manager")

# The Item Group name that marks the gas items (one group per company).
GAS_GROUP_NAME = "LP Gas"

# How a voucher type's movement reads: 0 = sale (out sold, in sales return),
# 1 = purchase (in purchased, out purchase return), 2 = anything else.
SALES_VOUCHERS = ("Sales Invoice", "Delivery Note", "POS Invoice")
PURCHASE_VOUCHERS = ("Purchase Invoice", "Purchase Receipt")
KIND_SALE, KIND_PURCHASE, KIND_OTHER = 0, 1, 2


def _voucher_kind(voucher_type):
	if voucher_type in SALES_VOUCHERS:
		return KIND_SALE
	if voucher_type in PURCHASE_VOUCHERS:
		return KIND_PURCHASE
	return KIND_OTHER


# ---------------------------------------------------------------------------
# CEO-style board (public/js/stock_dashboard.js on board_kit.js)
# ---------------------------------------------------------------------------
#
# Rows (company / warehouse / item / voucher = index into the lists sent beside them):
#   days:   [date, company, voucher, out_kg, in_kg, entries]   gas only, whole timeline
#   wh:     [company, warehouse, out_kg, in_kg]               gas only, picked years
#   other:  [company, item, out, in, entries]                 non-gas, picked years, own unit
#   voucher_types: [[name, kind]]   kind = KIND_SALE / KIND_PURCHASE / KIND_OTHER


@frappe.whitelist()
def get_board(fiscal_years=None, force=0):
	"""Every figure of the Stock board for the picked fiscal years.

	Raises PermissionError for a user without one of ROLES or without read
	permission on Stock Ledger Entry.
	"""
	from avinashgroup_app.board_kit import timeline as tl

	frappe.only_for(ROLES)
	if not frappe.has_permission("Stock Ledger Entry", "read"):
		raise frappe.PermissionError(_("You cannot read the Stock Ledger."))
	years, picked = tl.timeline(fiscal_years)
	companies = tl.companies_for_user()
	if not companies:
		frappe.throw(_("You do not have access to any company."))
	return tl.cached(["stock_board:v1", picked], lambda: _board(years, picked, companies), force)


def _board(years, picked, companies):
	from avinashgroup_app.board_kit import timeline as tl

	out = tl.header(years, picked, companies)
	through = tl.data_through(years)
	first, _last = tl.span(years, through)
	co_ix = tl.company_index(companies)
	names = [c["name"] for c in companies]
	gas = sorted(_gas_items())

	voucher_types, vt_ix = [], {}

	def voucher(name):
		if name not in vt_ix:
			vt_ix[name] = len(voucher_types)
			voucher_types.append([name, _voucher_kind(name)])
		return vt_ix[name]

	# Gas per day x company x voucher type, over the whole timeline.
	days = {}
	if gas:
		for field, rows in _out_and_in(
			_sle_filters(names, first, through) + [["Stock Ledger Entry", "item_code", "in", gas]],
			("posting_date", "company", "voucher_type"),
		):
			for r in rows:
				if r.company not in co_ix:
					continue
				k = (tl.iso(r.posting_date), co_ix[r.company], voucher(r.voucher_type))
				_add(days.setdefault(k, [0.0, 0.0, 0]), field, r)
	out["days"] = [[*k, flt(v[0], 3), flt(v[1], 3), v[2]] for k, v in days.items()]

	# Warehouses (gas) and other items, summed over the picked years only.
	gas_set = set(gas)
	wh, other = {}, {}
	for a, b in tl.date_ranges(years, picked, through):
		for field, rows in _out_and_in(_sle_filters(names, a, b), ("company", "warehouse", "item_code")):
			for r in rows:
				if r.company not in co_ix:
					continue
				co = co_ix[r.company]
				if r.item_code in gas_set:
					_add(wh.setdefault((co, r.warehouse), [0.0, 0.0, 0]), field, r)
				else:
					_add(other.setdefault((co, r.item_code), [0.0, 0.0, 0]), field, r)

	warehouses = sorted({w for _co, w in wh})
	w_ix = {w: i for i, w in enumerate(warehouses)}
	out["warehouses"] = [_warehouse_label(w, companies) for w in warehouses]
	out["wh"] = [[co, w_ix[w], flt(v[0], 3), flt(v[1], 3)] for (co, w), v in wh.items()]

	codes = sorted({code for _co, code in other})
	info = {
		i.name: i
		for i in frappe.get_all("Item", filters={"name": ["in", codes]}, fields=["name", "item_name", "stock_uom"])
	} if codes else {}
	i_ix = {code: i for i, code in enumerate(codes)}
	out["items"] = [[code, (info.get(code) or {}).get("item_name") or code, (info.get(code) or {}).get("stock_uom") or ""] for code in codes]
	out["other"] = [[co, i_ix[code], flt(v[0], 3), flt(v[1], 3), v[2]] for (co, code), v in other.items()]

	out["voucher_types"] = voucher_types
	return out


def _add(acc, field, r):
	"""Add one grouped row into [out, in, entries]."""
	acc[0 if field == "out" else 1] += abs(flt(r.qty))
	acc[2] += cint(r.entries)


# ---------------------------------------------------------------------------
# Reading the Stock Ledger
# ---------------------------------------------------------------------------

def _gas_items():
	"""Item codes in an Item Group named GAS_GROUP_NAME."""
	groups = frappe.get_all("Item Group", filters={"item_group_name": GAS_GROUP_NAME}, pluck="name")
	if not groups:
		return set()
	return set(frappe.get_all("Item", filters={"item_group": ["in", groups]}, pluck="name"))


def _sle_filters(companies, start, end):
	# posting_datetime is indexed; posting_date is not.
	return [
		["Stock Ledger Entry", "company", "in", companies],
		["Stock Ledger Entry", "is_cancelled", "=", 0],
		["Stock Ledger Entry", "posting_datetime", "between", [f"{start} 00:00:00", f"{end} 23:59:59.999999"]],
	]


def _out_and_in(filters, keys):
	"""[("out", rows), ("in", rows)]: quantity and entry count per `keys`,
	negative and positive quantity read as two queries (get_list allows no CASE)."""
	result = []
	for field, sign in (("out", "<"), ("in", ">")):
		rows = frappe.get_list(
			"Stock Ledger Entry",
			filters=filters + [["Stock Ledger Entry", "actual_qty", sign, 0]],
			fields=[*keys, "sum(actual_qty) as qty", "count(name) as entries"],
			group_by=", ".join(keys),
			order_by=None,
		)
		result.append((field, rows))
	return result


def _warehouse_label(warehouse, companies):
	"""Warehouse label with the company first: every company has a
	"Gas Purchase / Stock (Sales) - <abbr>", so the end of the name is the only
	part that tells them apart — and the end is what a narrow card cuts off."""
	for c in companies:
		suffix = " - " + c["abbr"]
		if warehouse.endswith(suffix):
			return f"{c['abbr']} · {warehouse[: -len(suffix)]}"
	return warehouse


# ---------------------------------------------------------------------------
# Reports list
# ---------------------------------------------------------------------------

# (group label, icon, [(report name, label)])
MENU = [
	("Gas & sales", "truck", [
		("Sales Stock Ledger", "Sales Stock Ledger"),
		("Gas Dispatch (Quota)", "Gas Dispatch (Quota)"),
		("Material In Out Report", "Material In Out"),
		("Gas Purchase Report", "Gas Purchase"),
	]),
	("Stock", "box", [
		("Stock Ledger", "Stock Ledger"),
		("Stock Balance", "Stock Balance"),
		("Stock Balance (With Zero Values)", "Stock Balance (With Zero Values)"),
		("Warehouse Wise Stock Balance", "Warehouse Wise Stock Balance"),
		("Stock Projected Qty", "Stock Projected Qty"),
	]),
	("Analysis", "chart", [
		("Stock Analytics", "Stock Analytics"),
		("Stock Ageing", "Stock Ageing"),
		("Item Shortage Report", "Item Shortage"),
		("Itemwise Recommended Reorder Level", "Reorder Level"),
	]),
]


@frappe.whitelist()
def get_menu():
	"""The reports list, minus reports that are missing, disabled or not allowed for the user."""
	frappe.only_for(ROLES)
	groups = []
	for label, icon, items in MENU:
		visible = []
		for name, item_label in items:
			if not frappe.db.exists("Report", name):
				continue
			report = frappe.get_cached_doc("Report", name)
			if report.disabled or not report.is_permitted():
				continue
			visible.append({"type": "report", "name": name, "label": _(item_label)})
		if visible:
			groups.append({"label": _(label), "icon": icon, "items": visible})
	return groups
