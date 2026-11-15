"""Data behind the Stock dashboard at the top of the stock Stock workspace.

public/js/trade_workspace.js mounts public/js/stock_dashboard.js on
/app/stock. For one BS month or fiscal year it answers: how much LP Gas went
out and came in, through what (sales, returns, purchases), from which
warehouse and company, and what else moved.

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
that is all this page shows (agreed with the user, 2026-11-15).

What counts
-----------
- "LP Gas" = items whose Item Group is named "LP Gas" (one per company, kept
  in Kg). All gas figures are in Kg.
- Out = Stock Ledger Entries with negative quantity, In = positive; cancelled
  entries left out. By voucher: Sales Invoice / Delivery Note / POS Invoice
  out = sold, in = sales return; Purchase Invoice / Purchase Receipt in =
  purchased, out = purchase return; anything else (Stock Entry, Stock
  Reconciliation) = other.
- Other items each keep their own unit, so they are listed per item, never
  added together.

Who sees what
-------------
Stock User / Stock Manager / Accounts Manager / System Manager, and only with
read permission on Stock Ledger Entry. Figures go through `frappe.get_list`,
so Company User Permissions apply. Warehouses and Stock Ledger Entries carry no
branch, so there is no branch filter.

Speed: a month reads in under a second on mysite1; a fiscal year reads
~2.6 lakh wide ledger rows and took ~20 s cold there (128 MB InnoDB buffer
pool), so the year answer is cached 30 min. Periods, company scope, today's BS
date and the trend's columns are shared with sales_purchase/dashboard.py.

Read-only: nothing in this module writes. See docs/stock-dashboard.md.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from avinashgroup_app.sales_purchase.dashboard import _buckets, _period, _scope, _today_label

ROLES = ("Stock User", "Stock Manager", "Accounts Manager", "System Manager")

# The Item Group name that marks the gas items (one group per company).
GAS_GROUP_NAME = "LP Gas"

# Rows in the warehouse and "other items" cards.
TOP_N = 8

CACHE_SECONDS = {"month": 300, "year": 1800}

# Voucher types whose stock movement is a sale (out) or sales return (in), and
# a purchase (in) or purchase return (out).
SALES_VOUCHERS = ("Sales Invoice", "Delivery Note", "POS Invoice")
PURCHASE_VOUCHERS = ("Purchase Invoice", "Purchase Receipt")


@frappe.whitelist()
def get_dashboard(company=None, period="month", bs_year=None, bs_month=None, fiscal_year=None, force=0):
	"""Every figure on the Stock dashboard for one period.

	period="month" uses bs_year/bs_month (default: the current BS month);
	period="year" uses fiscal_year (default: the fiscal year of today).
	Raises PermissionError for a company the user may not see.
	"""
	frappe.only_for(ROLES)
	key = "stock_dashboard:v1:" + frappe.as_json(
		[frappe.session.user, company, period, bs_year, bs_month, fiscal_year], indent=None
	)
	if not cint(force):
		cached = frappe.cache.get_value(key)
		if cached:
			return cached
	out = _build(company, period, bs_year, bs_month, fiscal_year)
	out["generated_at"] = frappe.utils.now()
	frappe.cache.set_value(key, out, expires_in_sec=CACHE_SECONDS.get(period, CACHE_SECONDS["month"]))
	return out


def _build(company, period, bs_year, bs_month, fiscal_year):
	scope = _scope(company, None)
	window = _period(period, bs_year, bs_month, fiscal_year)
	can_read = frappe.has_permission("Stock Ledger Entry", "read")
	out = {
		"title": _("Stock"),
		"today": _today_label(),
		"period": window["public"],
		"companies": scope["all_companies"],
		"company": company or "",
		"can_read": can_read,
	}
	if not scope["companies"] or not can_read:
		return out

	gas_items = _gas_items()
	now_rows = _movements(scope, window["start"], window["end"])
	before_rows = _movements(scope, window["prev_start"], window["compare_end"])

	out["gas"] = {"now": _gas_totals(now_rows, gas_items), "before": _gas_totals(before_rows, gas_items)}
	out["trend"] = _buckets(
		_gas_daily(scope, window["start"], window["end"], gas_items),
		_gas_daily(scope, window["prev_start"], window["prev_end"], gas_items),
		window,
	)
	out["by_warehouse"] = _gas_by(now_rows, gas_items, "warehouse", labels=_warehouse_labels(now_rows, scope))
	out["by_company"] = _gas_by(now_rows, gas_items, "company", labels=scope["abbr"]) if len(scope["companies"]) > 1 else []
	out["other_items"] = _other_items(now_rows, gas_items)
	return out


# ---------------------------------------------------------------------------
# Reading the Stock Ledger
# ---------------------------------------------------------------------------

def _gas_items():
	"""Item codes in an Item Group named GAS_GROUP_NAME."""
	groups = frappe.get_all("Item Group", filters={"item_group_name": GAS_GROUP_NAME}, pluck="name")
	if not groups:
		return set()
	return set(frappe.get_all("Item", filters={"item_group": ["in", groups]}, pluck="name"))


def _sle_filters(scope, start, end):
	# posting_datetime is indexed; posting_date is not.
	return [
		["Stock Ledger Entry", "company", "in", scope["companies"]],
		["Stock Ledger Entry", "is_cancelled", "=", 0],
		["Stock Ledger Entry", "posting_datetime", "between", [f"{start} 00:00:00", f"{end} 23:59:59.999999"]],
	]


def _movements(scope, start, end):
	"""Out / in quantity and entry count per company × warehouse × item × voucher type.

	Out and in are read as two queries (negative / positive quantity), because
	get_list does not allow a CASE inside its fields.
	"""
	keys = ("company", "warehouse", "item_code", "voucher_type")
	merged = {}
	for sign, field in (("<", "qty_out"), (">", "qty_in")):
		rows = frappe.get_list(
			"Stock Ledger Entry",
			filters=_sle_filters(scope, start, end) + [["Stock Ledger Entry", "actual_qty", sign, 0]],
			fields=[*keys, "sum(actual_qty) as qty", "count(name) as entries"],
			group_by=", ".join(keys),
			order_by=None,
		)
		for r in rows:
			key = tuple(r.get(k) for k in keys)
			m = merged.setdefault(key, frappe._dict(dict(zip(keys, key)), qty_out=0.0, qty_in=0.0, entries=0))
			m[field] = abs(flt(r.qty))
			m.entries += cint(r.entries)
	return list(merged.values())


def _gas_daily(scope, start, end, gas_items):
	"""Gas out (Kg) and number of out entries per posting date, for the trend chart."""
	if not gas_items:
		return {}
	rows = frappe.get_list(
		"Stock Ledger Entry",
		filters=_sle_filters(scope, start, end)
		+ [["Stock Ledger Entry", "item_code", "in", list(gas_items)], ["Stock Ledger Entry", "actual_qty", "<", 0]],
		fields=["posting_date", "sum(actual_qty) as qty", "count(name) as entries"],
		group_by="posting_date",
		order_by=None,
	)
	return {str(r.posting_date): (abs(flt(r.qty)), cint(r.entries)) for r in rows}


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def _gas_totals(rows, gas_items):
	"""Gas out / in in Kg, split by what moved it."""
	t = {"out": 0.0, "in": 0.0, "sold": 0.0, "sales_return": 0.0, "purchased": 0.0, "purchase_return": 0.0,
		"other_out": 0.0, "other_in": 0.0, "entries": 0}
	warehouses = set()
	for r in rows:
		if r.item_code not in gas_items:
			continue
		qty_out, qty_in = flt(r.qty_out), flt(r.qty_in)
		t["out"] += qty_out
		t["in"] += qty_in
		t["entries"] += cint(r.entries)
		warehouses.add(r.warehouse)
		if r.voucher_type in SALES_VOUCHERS:
			t["sold"] += qty_out
			t["sales_return"] += qty_in
		elif r.voucher_type in PURCHASE_VOUCHERS:
			t["purchased"] += qty_in
			t["purchase_return"] += qty_out
		else:
			t["other_out"] += qty_out
			t["other_in"] += qty_in
	t["net"] = t["in"] - t["out"]
	t["warehouses"] = len(warehouses)
	return t


def _gas_by(rows, gas_items, field, labels=None):
	"""Gas out and in (Kg) per warehouse or company, biggest out first."""
	by = {}
	for r in rows:
		if r.item_code not in gas_items:
			continue
		key = r.get(field)
		b = by.setdefault(key, {"out": 0.0, "in": 0.0})
		b["out"] += flt(r.qty_out)
		b["in"] += flt(r.qty_in)
	ranked = sorted(by.items(), key=lambda kv: -kv[1]["out"])
	out = [
		{
			"key": key,
			"label": (labels or {}).get(key) or key,
			"title": key,
			"value": v["out"],
			"in": v["in"],
		}
		for key, v in ranked[:TOP_N]
	]
	rest = ranked[TOP_N:]
	if rest:
		out.append(
			{
				"label": _("{0} others").format(len(rest)),
				"value": sum(v["out"] for _k, v in rest),
				"in": sum(v["in"] for _k, v in rest),
				"muted": True,
			}
		)
	return out


def _warehouse_labels(rows, scope):
	"""Short warehouse labels with the company first: every company has a
	"Gas Purchase / Stock (Sales) - <abbr>", so the end of the name is the only
	part that tells them apart — and the end is what a narrow card cuts off."""
	labels = {}
	for r in rows:
		abbr = scope["abbr"].get(r.company, "")
		name = r.warehouse or ""
		if abbr and name.endswith(" - " + abbr):
			name = name[: -len(" - " + abbr)]
		labels[r.warehouse] = f"{abbr} · {name}" if abbr and len(scope["companies"]) > 1 else name
	return labels


def _other_items(rows, gas_items):
	"""Non-gas items that moved, each in its own unit, most entries first."""
	by = {}
	for r in rows:
		if r.item_code in gas_items:
			continue
		b = by.setdefault(r.item_code, {"out": 0.0, "in": 0.0, "entries": 0})
		b["out"] += flt(r.qty_out)
		b["in"] += flt(r.qty_in)
		b["entries"] += cint(r.entries)
	if not by:
		return {"items": [], "more": 0}
	ranked = sorted(by.items(), key=lambda kv: (-kv[1]["entries"], kv[0]))
	info = {
		i.name: i
		for i in frappe.get_all(
			"Item", filters={"name": ["in", [code for code, _v in ranked[:TOP_N]]]}, fields=["name", "item_name", "stock_uom"]
		)
	}
	items = [
		{
			"item_code": code,
			"label": (info.get(code) or {}).get("item_name") or code,
			"uom": (info.get(code) or {}).get("stock_uom") or "",
			"out": v["out"],
			"in": v["in"],
			"entries": v["entries"],
		}
		for code, v in ranked[:TOP_N]
	]
	return {"items": items, "more": max(0, len(ranked) - TOP_N)}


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
