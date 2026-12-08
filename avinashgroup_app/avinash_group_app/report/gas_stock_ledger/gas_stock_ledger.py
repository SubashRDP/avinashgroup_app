# Copyright (c) 2026, Raindrop and contributors
# For license information, please see license.txt

"""Gas Stock Ledger -- a voucher-wise stock ledger shaped for the LPG business.

Why ERPNext's own Stock Ledger is not enough for Nepal Gas:

* **One item, many units.** Each gas company keeps one "LP Gas" item in Kg, buys
  it in MT tanker loads and sells it as 14.2 / 7.1 / 5 / 19 / 47.5 / 50 / 425 /
  450 kg cylinders, bulk MT and loose Kg. Every row states the voucher's own
  quantity and UOM in columns of their own, and In / Out / Balance in one unit,
  so a column always adds up -- on screen and in Excel. (In / Out used to be in
  each row's UOM: NGI Kartik's Out rows summed to 179,290 under a 2,549 MT total.)
* **Two warehouses that never meet.** Purchases land in "Gas Purchase / Stock",
  sales leave "Gas Purchase / Stock (Sales)", nothing transfers between them. The
  gas is one pool, so it is pooled, and the stock position above the report shows
  each warehouse and the total side by side.
* **Every sale is booked at zero cost.** gas_stock_pool values the pool itself at
  moving average. Value is off by default and "provisional" while stock is
  below zero.
* **Where the gas came from, and Nepali dates.** Refinery, PDO, challan and tanker
  per load; periods are picked in BS.
* **Is the data right?** gas_stock_checks lists what a person should look at, as
  its own view and as one line above the Ledger.

Views: Ledger (every voucher), Summary (by month, day, warehouse, party, refinery
or cylinder size), Stock Book (IRD layout), Data Check. Group By offers only what
the chosen view can group by (GROUPS_BY_VIEW).

With a Movement, Customer, Supplier, Branch or Refinery filter only some movements
are listed, so there is no stock to state: Opening and Closing are dropped and the
balance becomes a running total of the listed rows (_restate_to_shown). Values stay
at the whole pool's moving average.

MT is shown to 4 decimals: every cylinder size is whole at 100 g, so rows add up to
their totals. At 3 decimals a 14.2 kg sale read 0.014 and its rate came out 1.4% high.

What this does NOT do: write valuation back to the SLEs or the GL, or correct a
booked weight or cost. docs/gas-stock-ledger.md is the handoff.
"""

import re
from collections import OrderedDict
from functools import lru_cache

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from avinashgroup_app.avinash_group_app.report.gas_stock_ledger import gas_stock_checks as checks
from avinashgroup_app.avinash_group_app.report.gas_stock_ledger import gas_stock_pool as stock_pool
from avinashgroup_app.avinash_group_app.report.gas_stock_ledger.gas_stock_pool import (
	EPS,
	VALUE_EPS,
	sle_conditions,
)
from avinashgroup_app.custom_code.CBMS.utils import bs_date_str
from avinashgroup_app.utils.voucher_numbers import link as voucher_link
from avinashgroup_app.utils.voucher_numbers import target_fields

VIEW_LEDGER = "Ledger"
VIEW_SUMMARY = "Summary"
VIEW_STOCK_BOOK = "Stock Book (मौज्दात खाता)"
VIEW_CHECK = "Data Check"
VIEWS = (VIEW_LEDGER, VIEW_SUMMARY, VIEW_STOCK_BOOK, VIEW_CHECK)

# Display units every Kg item offers, -> kg in one unit. The item's own UOMs
# ("14.2 KG", "425 KG", ...) are added per item by _units().
UNIT_FACTORS = {"MT": 1000.0, "Kg": 1.0}
# 4 for MT: 100 g, the smallest step any cylinder size (14.2, 7.1, 47.5) needs
UNIT_PRECISION = {"MT": 4, "Kg": 2}
# headline figures (cards, stock position) are read, not added up
HEADLINE_PRECISION = {"MT": 3, "Kg": 0}
# any other unit (a cylinder size, a non-weight UOM)
OTHER_PRECISION = 2

# The "1 MT" UOM is the MT unit under another name; offering both is noise.
UNIT_ALIASES = {"1 MT": "MT"}

# Shown for a purchase whose invoice names no refinery.
NO_REFINERY = "(Not recorded)"

# Group By: what each block of the Detail view and the print is headed by.
GROUP_ITEM = "Item"
GROUP_WAREHOUSE = "Warehouse"
GROUP_PARTY = "Party"
GROUP_REFINERY = "Refinery"
GROUP_MOVEMENT = "Movement"
GROUP_MONTH = "Month"
GROUP_DAY = "Day"
GROUP_SIZE = "Cylinder Size"
# what each view can group by; the first is its default (the JS mirrors this)
GROUPS_BY_VIEW = {
	VIEW_LEDGER: (GROUP_ITEM, GROUP_WAREHOUSE, GROUP_PARTY, GROUP_REFINERY, GROUP_MOVEMENT),
	VIEW_SUMMARY: (GROUP_MONTH, GROUP_DAY, GROUP_WAREHOUSE, GROUP_PARTY, GROUP_REFINERY, GROUP_SIZE),
	VIEW_STOCK_BOOK: (GROUP_ITEM, GROUP_WAREHOUSE),
	VIEW_CHECK: (GROUP_ITEM,),
}
# views of saved reports and links from before the four views -> (view, group by)
OLD_VIEWS = {
	"Detail": (VIEW_LEDGER, None),
	"Daily Summary": (VIEW_SUMMARY, GROUP_DAY),
	"Monthly Summary (BS)": (VIEW_SUMMARY, GROUP_MONTH),
	"Refinery Summary": (VIEW_SUMMARY, GROUP_REFINERY),
}
# Item and Warehouse blocks are stock pools with a balance of their own; a party,
# a refinery or a movement type has no stock, only what moved through it.
RUNNING_GROUPS = (GROUP_ITEM, GROUP_WAREHOUSE)

# Every gas company's single stock item is named this on avinas1 (NGI-ITEM-00167,
# NGG-ITEM-00152, NGK-ITEM-00008, NGN-ITEM-00150, GEPL-ITEM-00066).
GAS_ITEM_NAME = "LP Gas"

# The domestic cylinder; "14.2-kg equivalent" is how the trade compares volumes.
DOMESTIC_CYLINDER_KG = 14.2

# A UOM at or above this many kg is bulk (the "1 MT" UOM), counted in MT not pieces.
BULK_MIN_KG = 1000.0

# Cylinder UOMs are named after their weight: "14.2 KG", "1 MT".
NOMINAL_RE = re.compile(r"([\d.]+)\s*(KG|MT)\b", re.IGNORECASE)

# How each voucher type's header names the things a gas clerk looks for. Fields
# missing on a site are skipped (checked against meta), never assumed.
HEADER_FIELDS = {
	"Sales Invoice": {
		"party": "customer_name",
		"party_id": "customer",
		"branch": "custom_branch",
		"vehicle": "custom_vehicle_no",
	},
	"Delivery Note": {
		"party": "customer_name",
		"party_id": "customer",
		"branch": "custom_branch",
		"vehicle": "vehicle_no",
	},
	"Purchase Invoice": {
		"party": "supplier_name",
		"party_id": "supplier",
		"branch": "custom_branch",
		"vehicle": "custom_vehicle_no",
		"pdo": "custom_pdo_no",
		"challan": "custom_ioc_challan_no",
		"refinery": "custom_refinery",
		"transporter": "custom_name_of_transportor",
	},
	"Purchase Receipt": {
		"party": "supplier_name",
		"party_id": "supplier",
		"branch": "custom_branch",
		"vehicle": "custom_vehicle_no",
		"pdo": "custom_pdo_no",
		"challan": "custom_ioc_challan_no",
		"refinery": "custom_refinery",
		"transporter": "custom_name_of_transportor",
	},
	"Stock Entry": {"party": "stock_entry_type"},
	"Stock Reconciliation": {"party": "purpose"},
}

ITEM_TABLES = {
	"Sales Invoice": "Sales Invoice Item",
	"Delivery Note": "Delivery Note Item",
	"Purchase Invoice": "Purchase Invoice Item",
	"Purchase Receipt": "Purchase Receipt Item",
	"Stock Entry": "Stock Entry Detail",
}

# Movement category -> (English, Nepali). Order is the column order in summaries.
CATEGORIES = OrderedDict(
	[
		("purchase", ("Purchase", "खरिद")),
		("purchase_return", ("Purchase Return", "खरिद फिर्ता")),
		("sale", ("Sale", "बिक्री")),
		("sale_return", ("Sale Return", "बिक्री फिर्ता")),
		("other", ("Transfer / Adjustment", "समायोजन")),
	]
)
# How a category reads in a column that is added (+) or taken away (−) across a
# summary row: opening + purchase − return − sale + return ± adjustment = closing.
CATEGORY_SIGN = {"purchase": 1, "purchase_return": -1, "sale": -1, "sale_return": 1, "other": 1}
CATEGORY_MARK = {"purchase": "+", "purchase_return": "−", "sale": "−", "sale_return": "+", "other": "±"}


def execute(filters=None):
	ctx, sections = prepare(filters)
	columns, data = table(ctx, sections)
	return columns, data, _message(ctx, sections), _chart(ctx, sections), _cards(ctx, sections)


def prepare(filters):
	"""(ctx, sections) with every movement valued, described and filtered."""
	ctx = _context(frappe._dict(filters or {}))
	sections = stock_pool.build_sections(ctx, ctx.by_warehouse)
	_enrich(ctx, sections)
	return ctx, sections


def table(ctx, sections):
	"""(columns, data) of the chosen view; the screen and the table print share it."""
	if ctx.view == VIEW_STOCK_BOOK:
		return _stock_book_view(ctx, sections)
	if ctx.view == VIEW_CHECK:
		return _check_view(ctx)
	if ctx.view == VIEW_SUMMARY:
		if ctx.group_by == GROUP_WAREHOUSE:
			return _warehouse_view(ctx, sections)
		if ctx.group_by == GROUP_PARTY:
			return _party_view(ctx, sections)
		if ctx.group_by == GROUP_REFINERY:
			return _refinery_view(ctx, sections)
		if ctx.group_by == GROUP_SIZE:
			return _size_view(ctx, sections)
		return _summary_view(ctx, sections, by="day" if ctx.group_by == GROUP_DAY else "month")
	return _detail_view(ctx, sections)


# ---------------------------------------------------------------- context


def _context(filters):
	"""Validate filters and resolve everything the queries need.

	Raises if company/item/dates are missing or the user cannot see the company.
	"""
	# A caller that sends only BS mitis (the API, a saved report from the desk
	# whose AD dates were cleared) still gets its period.
	for ad_field, miti_field in (("from_date", "from_miti"), ("to_date", "to_miti")):
		if not filters.get(ad_field) and filters.get(miti_field):
			filters[ad_field] = _miti_to_ad(filters[miti_field])

	for field in ("company", "item_code", "from_date", "to_date"):
		if not filters.get(field):
			frappe.throw(_("{0} is required").format(frappe.unscrub(field)))

	company = filters.company
	if company not in frappe.get_list("Company", pluck="name"):
		frappe.throw(_("You are not permitted to see stock of {0}").format(company))

	from_date, to_date = getdate(filters.from_date), getdate(filters.to_date)
	if from_date > to_date:
		frappe.throw(_("From Date must be before To Date"))

	item = frappe.db.get_value(
		"Item", filters.item_code, ["name", "item_name", "stock_uom"], as_dict=True
	)
	if not item:
		frappe.throw(_("Item {0} not found").format(filters.item_code))

	warehouses = _as_list(filters.get("warehouse"))
	company_warehouses = frappe.get_all(
		"Warehouse", filters={"company": company, "is_group": 0}, pluck="name"
	)
	# a wrong warehouse must not quietly become "all warehouses"
	unknown = [w for w in warehouses if w not in company_warehouses]
	if unknown:
		frappe.throw(_("{0} is not a warehouse of {1}").format(", ".join(unknown), company))
	warehouses = warehouses or company_warehouses
	if not warehouses:
		frappe.throw(_("{0} has no warehouses").format(company))

	weight_item = _is_weight(item.stock_uom)
	units = OrderedDict(_units(item.name, item.stock_uom))
	unit = UNIT_ALIASES.get(filters.get("unit"), filters.get("unit"))
	if unit not in units:
		unit = "MT" if weight_item else item.stock_uom

	view, group_by = _view_and_group(filters)

	category_filter = _category_key(filters.get("voucher_category"))

	return frappe._dict(
		filters=filters,
		company=company,
		from_date=from_date,
		to_date=to_date,
		item=item,
		warehouses=warehouses,
		group_by=group_by,
		# only the Ledger and the Stock Book run a balance per warehouse
		by_warehouse=group_by == GROUP_WAREHOUSE and view in (VIEW_LEDGER, VIEW_STOCK_BOOK),
		view=view,
		unit=unit,
		weight_item=weight_item,
		factor=units[unit],
		precision=UNIT_PRECISION.get(unit, OTHER_PRECISION),
		headline=HEADLINE_PRECISION.get(unit, OTHER_PRECISION),
		show_value=cint(filters.get("show_value", 0)),
		show_cylinders=cint(filters.get("show_cylinders", 1)),
		show_narration=cint(filters.get("show_narration", 1)),
		category_filter=category_filter,
		# only some movements are listed, so no balance here is the stock
		row_filtered=bool(
			category_filter
			or any(filters.get(f) for f in ("customer", "supplier", "branch", "refinery"))
		),
		customer=filters.get("customer"),
		supplier=filters.get("supplier"),
		branch=filters.get("branch"),
		refinery=filters.get("refinery"),
	)


def _view_and_group(filters):
	view, group_by = OLD_VIEWS.get(filters.get("view"), (filters.get("view"), None))
	if view not in VIEWS:
		view = VIEW_LEDGER
	group_by = group_by or filters.get("group_by")
	if group_by not in GROUPS_BY_VIEW[view]:
		group_by = GROUPS_BY_VIEW[view][0]
	return view, group_by


def _is_weight(uom):
	return (uom or "").lower() in ("kg", "kgs", "kilogram")


def _units(item_code, stock_uom):
	"""[(unit, stock-UOM qty in one unit)] the item's quantity can be shown in.

	A Kg item offers MT and Kg, then each of its own UOMs by size ("5 KG" ...
	"450 KG"). Another item offers its stock UOM and its UOMs. The item's own
	conversion factor is used, so a mis-set one ("7.1 KG" = 7 on GEPL) shows
	the item's view of that unit -- the same factor every invoice line used.
	"""
	units = OrderedDict()
	if _is_weight(stock_uom):
		units.update(UNIT_FACTORS)
	else:
		units[stock_uom] = 1.0
	for uom, factor in frappe.get_all(
		"UOM Conversion Detail",
		filters={"parent": item_code, "parenttype": "Item"},
		fields=["uom", "conversion_factor"],
		order_by="conversion_factor",
		as_list=True,
	):
		uom = UNIT_ALIASES.get(uom, uom) if _is_weight(stock_uom) else uom
		if uom not in units and flt(factor) > 0:
			units[uom] = flt(factor)
	return list(units.items())


def _miti_to_ad(miti):
	from avinashgroup_app.utils.bs_miti import miti_to_ad

	try:
		return miti_to_ad(miti)
	except Exception:
		frappe.throw(_("{0} is not a valid Miti (use YYYY-MM-DD in BS)").format(miti))


def _as_list(value):
	if not value:
		return []
	if isinstance(value, str):
		value = value.strip()
		if value.startswith("["):
			return [v for v in frappe.parse_json(value) if v]
		return [value]
	return [v for v in value if v]


def _category_key(label):
	for key, (english, _nepali) in CATEGORIES.items():
		if label == english:
			return key
	return None


# ------------------------------------------------------------ enrichment


def _enrich(ctx, sections):
	"""Attach party, numbers, tanker details and sizes; apply the row filters."""
	moves = [m for s in sections.values() for m in s.movements]
	listing = ctx.view in (VIEW_LEDGER, VIEW_STOCK_BOOK, VIEW_CHECK)
	# Summaries by date need no header; skipping the join saves ~4s on a year of NGI.
	needs_headers = (
		listing
		or ctx.group_by in (GROUP_PARTY, GROUP_REFINERY)
		or ctx.customer
		or ctx.supplier
		or ctx.branch
		or ctx.refinery
	)
	headers = _headers(ctx, moves) if needs_headers else {}
	narrations = _narrations(moves) if ctx.show_narration and ctx.view in (VIEW_LEDGER, VIEW_STOCK_BOOK) else {}
	needs_lines = listing or ctx.show_cylinders or ctx.group_by == GROUP_SIZE
	lines = _item_lines(ctx, moves) if needs_lines else {}
	ctx.sizes = {}

	for move in moves:
		head = headers.get((move.voucher_type, move.voucher_no), {})
		move.party = head.get("party") or ""
		move.party_id = head.get("party_id")
		move.branch = head.get("branch")
		move.vehicle = head.get("vehicle") or ""
		move.refinery = head.get("refinery") or ""
		move.pdo = head.get("pdo") or ""
		move.number = head.get("number") or move.voucher_no
		move.reference = " · ".join(
			"{}: {}".format(label, head[field])
			for field, label in (
				("pdo", "PDO"),
				("challan", "Challan"),
				("transporter", "Transporter"),
			)
			if head.get(field)
		)
		move.narration = narrations.get((move.voucher_type, move.voucher_no), "")
		move.warehouse = _warehouse_label(ctx, move)
		move.cylinders = {}
		move.size_kg = {}
		move.remarks = []
		move.weight_issues = []
		move.visible = _visible(ctx, move)
		if not move.visible:
			continue
		move_lines = [line for line in (lines.get(name) for name in move.detail_nos) if line]
		for line in move_lines:
			_count_cylinders(ctx, move, line)
		move.txn = _txn_qty(move, move_lines)

	ctx.checks = []
	if ctx.view in (VIEW_LEDGER, VIEW_CHECK):
		shown = [m for m in moves if m.visible]
		# drafts cost a query per voucher type, so only the Data Check view asks
		ctx.checks = checks.run(ctx, sections, shown, drafts=ctx.view == VIEW_CHECK)
	if ctx.row_filtered:
		_restate_to_shown(ctx, sections)


def _warehouse_label(ctx, move):
	"""The warehouse without its company suffix; a count when there are several."""
	names = list(move.wh_qty)
	if len(names) != 1:
		return _("{0} warehouses").format(len(names))
	return names[0].rsplit(" - ", 1)[0]


def _restate_to_shown(ctx, sections):
	"""Make every balance a running total of the listed movements, from zero.

	Replaces each section's movements by the visible ones, so nothing after this
	can count a hidden one. Must run after the pool has valued every movement.
	"""
	for section in sections.values():
		qty = value = 0.0
		section.movements = [m for m in section.movements if m.visible]
		for move in section.movements:
			qty += move.qty
			value += move.value
			move.repriced = 0.0
			move.balance_qty, move.balance_value = qty, value
		section.repriced = 0.0
		section.opening = frappe._dict(qty=0.0, value=0.0, rate=0.0)
		section.closing = frappe._dict(qty=qty, value=value, rate=0.0)
	if ctx.by_warehouse:
		for key in [k for k, s in sections.items() if not s.movements]:
			del sections[key]


def _narrations(moves):
	"""(voucher_type, voucher_no) -> the remark written on the voucher itself.

	The same source fields and the same cleaning as General Ledger Posting
	Detail (Sales / Purchase Invoice `remarks`, Purchase Receipt `custom_remark`,
	...), so a voucher reads alike in both reports and a bare "No Remarks" or
	"Note:" is dropped rather than printed.
	"""
	from avinashgroup_app.avinash_group_app.report.general_ledger_posting_detail import (
		general_ledger_posting_detail as glpd,
	)

	raw = glpd._source_narrations(moves)
	out = {}
	for key, text in raw.items():
		text = glpd._clean_narration(text)
		if text:
			# Tanker remarks are typed as one comma-joined run ("Sr.n.PK955,PDO.13257,
			# Vn.no.NL01L2459,Challan no...."): with no space there is nowhere to wrap
			# but mid-word, so the print cut "Chall / an". A space after each comma
			# lets it wrap between the items.
			out[key] = re.sub(r",(?=\S)", ", ", text)
	return out


def _joined(ctx, voucher_type, table, on, fields):
	"""Rows of `table` joined from this run's SLEs of one voucher type.

	A join from the SLE index range beats `name IN (...)` lists of tens of
	thousands of names, which measured 12s for NGI's year of invoice lines.
	"""
	params = sle_conditions(ctx)
	params["voucher_type"] = voucher_type
	return frappe.db.sql(
		"""
		SELECT DISTINCT t.name, {fields}
		FROM `tabStock Ledger Entry` sle
		JOIN `tab{table}` t ON t.name = sle.{on}
		WHERE sle.item_code = %(item_code)s AND sle.warehouse IN %(warehouses)s
			AND sle.posting_datetime >= %(start)s AND sle.posting_datetime < %(end)s
			AND sle.is_cancelled = 0 AND sle.voucher_type = %(voucher_type)s
		""".format(fields=fields, table=table, on=on),
		params,
		as_dict=True,
	)


def _headers(ctx, moves):
	"""{(voucher_type, name): {party, party_id, branch, vehicle, number, ...}}."""
	numbers = target_fields()
	out = {}
	for voucher_type in {m.voucher_type for m in moves}:
		meta = frappe.get_meta(voucher_type)
		mapping = {
			alias: field
			for alias, field in HEADER_FIELDS.get(voucher_type, {}).items()
			if meta.has_field(field)
		}
		number_field = numbers.get(voucher_type)
		if number_field and meta.has_field(number_field):
			mapping["number"] = number_field
		if not mapping:
			continue
		fields = ", ".join("t.`{}` AS `{}`".format(f, a) for a, f in mapping.items())
		for row in _joined(ctx, voucher_type, voucher_type, "voucher_no", fields):
			out[(voucher_type, row.name)] = row
	return out


def _item_lines(ctx, moves):
	"""{child row name: {uom, qty, conversion_factor, stock_qty}}."""
	out = {}
	for voucher_type in {m.voucher_type for m in moves}:
		table = ITEM_TABLES.get(voucher_type)
		if not table:
			continue
		fields = "t.uom, t.qty, t.conversion_factor, t.stock_qty" if frappe.db.has_column(
			table, "stock_qty"
		) else "t.uom, t.qty, t.conversion_factor, t.transfer_qty AS stock_qty"
		for row in _joined(ctx, voucher_type, table, "voucher_detail_no", fields):
			out[row.name] = row
	return out


@lru_cache(maxsize=256)
def _size(uom, stock_uom):
	"""(key, label, nominal kg, sort order) of the size a UOM stands for.

	Untranslated: the cache outlives the request, so a translated label would
	reach users of another language.
	"""
	if not uom or uom == stock_uom:
		return ("loose", "Loose ({0})".format(stock_uom), None, 99999)
	match = NOMINAL_RE.search(uom)
	if not match:
		return (frappe.scrub(uom), uom, None, 99998)
	kg = flt(match.group(1)) * (1000 if match.group(2).upper() == "MT" else 1)
	if kg >= BULK_MIN_KG:
		return ("bulk", "Bulk (MT)", kg, 99997)
	return ("kg_" + match.group(1).replace(".", "_"), uom, kg, kg)


def _line_kg(line):
	return abs(flt(line.stock_qty) or flt(line.qty) * flt(line.conversion_factor))


def _count_cylinders(ctx, move, line):
	key, label, nominal, order = _size(line.uom, ctx.item.stock_uom)
	stock_kg = _line_kg(line)
	if key == "bulk":
		count = stock_kg / 1000.0
	elif key == "loose":
		count = stock_kg
	else:
		count = abs(flt(line.qty))
	move.cylinders[key] = move.cylinders.get(key, 0.0) + count
	move.size_kg[key] = move.size_kg.get(key, 0.0) + stock_kg
	ctx.sizes[key] = (label, order)

	if ctx.weight_item and nominal and abs(nominal - flt(line.conversion_factor)) > 0.0005:
		# booked kg is what the stock moved by; flag it, never correct it
		move.weight_issues.append(
			frappe._dict(uom=line.uom, qty=abs(flt(line.qty)), booked=stock_kg, named=abs(flt(line.qty)) * nominal)
		)
		note = _("{0} booked as {1} kg each").format(line.uom, flt(line.conversion_factor))
		if note not in move.remarks:
			move.remarks.append(note)


def _txn_qty(move, lines):
	"""(qty, uom) exactly as the voucher's lines state them, or None.

	None when the voucher has no item lines (a Stock Reconciliation) or mixes
	UOMs; a mixed voucher spells its sizes out in the sub-line instead.
	"""
	uoms = {line.uom for line in lines}
	if len(uoms) != 1:
		return None
	return (flt(sum(abs(flt(line.qty)) for line in lines), 3), uoms.pop())


def _whole(qty):
	"""Decimals a voucher quantity needs: none for a cylinder count."""
	return 0 if abs(qty - round(qty)) < 0.0005 else 3


def voucher_qty_text(ctx, move):
	"""'120 × 14.2 KG', or every size of a mixed voucher, for the prints."""
	if move.txn:
		qty, uom = move.txn
		shown = frappe.format(qty, {"fieldtype": "Float", "precision": _whole(qty)})
		return "{0} × {1}".format(shown, uom)
	return sizes_text(ctx, move)


def sizes_text(ctx, move):
	"""'14.2 KG × 20, 5 KG × 4' -- what a movement was made up of."""
	parts = []
	for key, count in sorted(move.cylinders.items(), key=lambda kv: ctx.sizes.get(kv[0], ("", 0))[1]):
		precision = 3 if key in ("bulk", "loose") else 0
		if flt(count, precision):
			shown = frappe.format(flt(count, precision), {"fieldtype": "Float", "precision": precision})
			parts.append("{0} × {1}".format(_(ctx.sizes.get(key, (key, 0))[0]), shown))
	return ", ".join(parts)


def _visible(ctx, move):
	if ctx.category_filter and move.category != ctx.category_filter:
		return False
	if ctx.customer or ctx.supplier:
		# both chosen means either: no voucher has a customer and a supplier
		mine = (ctx.customer and move.voucher_type in stock_pool.SALE_VOUCHERS and move.party_id == ctx.customer) or (
			ctx.supplier and move.voucher_type in stock_pool.PURCHASE_VOUCHERS and move.party_id == ctx.supplier
		)
		if not mine:
			return False
	if ctx.branch and move.branch != ctx.branch:
		return False
	if ctx.refinery and move.refinery != ctx.refinery:
		return False
	return True


# ------------------------------------------------------------------ views


def _q(ctx, kg):
	return flt(kg / ctx.factor, ctx.precision)


def _r(ctx, rate_per_kg):
	return flt(rate_per_kg * ctx.factor, 4)


def _size_columns(ctx):
	if not ctx.show_cylinders:
		return []
	cols = []
	for key, (label, _order) in sorted(ctx.sizes.items(), key=lambda kv: kv[1][1]):
		precision = 3 if key in ("bulk", "loose") else 0
		cols.append(
			{"fieldname": "cyl_" + key, "label": _(label), "fieldtype": "Float",
			 "precision": precision, "width": 90}
		)
	return cols


@lru_cache(maxsize=4096)
def _miti(date):
	return bs_date_str(date)


def _blocks(ctx, sections):
	"""The blocks Detail and the print show, in order, and whether they run a balance.

	Item / Warehouse: one block per stock section, with its own opening, running
	balance and closing. Party / Refinery / Movement: the pooled stock's visible
	movements split by that key; each block totals what moved through it.
	"""
	if ctx.group_by in RUNNING_GROUPS:
		blocks = []
		for section in sections.values():
			blocks.append(
				frappe._dict(
					code="" if section.key else ctx.item.name,
					desc=section.key or ctx.item.item_name,
					sub=bool(section.key),
					running=True,
					opening=section.opening,
					closing=section.closing,
					repriced=section.repriced,
					moves=[m for m in section.movements if m.visible],
				)
			)
		return blocks

	groups = {}
	for section in sections.values():
		for move in section.movements:
			if not move.visible:
				continue
			key, code, desc, order = _group_of(ctx, move)
			block = groups.get(key)
			if not block:
				block = groups[key] = frappe._dict(
					code=code, desc=desc, order=order, sub=True, running=False, moves=[]
				)
			block.moves.append(move)
	return sorted(groups.values(), key=lambda b: b.order)


def _group_of(ctx, move):
	"""(key, code, description, sort order) of the block a movement belongs to."""
	if ctx.group_by == GROUP_PARTY:
		if not (move.party_id or move.party):
			return ("", "", _("No Party"), (1, ""))
		return (move.party_id or move.party, move.party_id or "", move.party or move.party_id, (0, (move.party or "").lower()))
	if ctx.group_by == GROUP_REFINERY:
		if move.category in ("purchase", "purchase_return"):
			if move.refinery:
				return (move.refinery, move.refinery, _("{0} Refinery").format(move.refinery), (0, move.refinery))
			return (NO_REFINERY, "", _("Purchases, refinery not recorded"), (1, ""))
		return ("~other", "", _("Sales and other movements"), (2, ""))
	# Movement
	english, nepali = CATEGORIES[move.category]
	return (move.category, _(english), nepali, (list(CATEGORIES).index(move.category), ""))


def _pool_totals(sections):
	"""Opening and closing of the whole stock, across every section."""
	def total(attr):
		qty = sum(s[attr].qty for s in sections.values())
		value = sum(s[attr].value for s in sections.values())
		if len(sections) == 1:
			rate = next(iter(sections.values()))[attr].rate
		else:
			rate = value / qty if qty > EPS else 0.0
		return frappe._dict(qty=qty, value=value, rate=rate)

	return total("opening"), total("closing")


def _detail_view(ctx, sections):
	"""Every voucher, in blocks, laid out as General Ledger Posting Detail.

	Each row stands on its own (date, voucher, party, warehouse, voucher quantity
	and UOM, In / Out / Balance in one unit), so it survives a sort or an export.
	A bold heading per block, Opening / Period Total / Closing bands, and under a
	movement a grey sub-line and the voucher's own narration, which spill across
	the row (the JS does that).
	"""
	columns = _detail_columns(ctx)
	data = []
	blocks = _blocks(ctx, sections)
	whole_stock = not ctx.row_filtered and (ctx.group_by not in RUNNING_GROUPS or len(blocks) > 1)
	opening, closing = _pool_totals(sections)
	repriced = sum(s.repriced for s in sections.values())

	if whole_stock:
		data.append(_band(ctx, _("Opening Balance"), balance=opening))
		data.append({"_spacer": 1})

	for block in blocks:
		heading = "{0}   {1}".format(block.code, block.desc).strip() if block.code else block.desc
		data.append({"_section": 1, "party_name": heading})
		if block.running and not ctx.row_filtered:
			data.append(_band(ctx, _("Opening Balance"), balance=block.opening))
		total = _Totals()
		for move in block.moves:
			total.add(move)
			data.append(_move_row(ctx, move, block.running))
			subline = _subline(ctx, move)
			if subline:
				data.append({"voucher_type": subline, "_subline": 1})
			if ctx.show_narration and move.narration:
				data.append({"voucher_type": "Narr: {0}".format(move.narration[:400]), "narration": move.narration, "_narration": 1})
		data.append(_band(ctx, _("Period Total"), total=total))
		if block.running and not ctx.row_filtered:
			data += _reprice_band(ctx, block.repriced)
			data.append(_band(ctx, _("Closing Balance"), balance=block.closing))
		data.append({"_spacer": 1})

	if whole_stock:
		if ctx.group_by not in RUNNING_GROUPS:
			data += _reprice_band(ctx, repriced)
		data.append(_band(ctx, _("Closing Balance"), balance=closing))
	elif ctx.row_filtered and len(blocks) > 1:
		grand = _Totals()
		for block in blocks:
			for move in block.moves:
				grand.add(move)
		data.append(_band(ctx, _("Grand Total"), total=grand))
	while data and data[-1].get("_spacer"):
		data.pop()
	return columns, data


def _qty_col(ctx, fieldname, label, width=110):
	return {"fieldname": fieldname, "label": label, "fieldtype": "Float", "precision": ctx.precision, "width": width}


def _money_col(fieldname, label, width=135):
	return {"fieldname": fieldname, "label": label, "fieldtype": "Currency", "width": width}


def _detail_columns(ctx):
	u = ctx.unit
	columns = [
		{"fieldname": "date", "label": _("Date"), "fieldtype": "Date", "width": 106},
		{"fieldname": "miti", "label": _("Miti"), "fieldtype": "Data", "width": 106},
		{"fieldname": "voucher_type", "label": _("Voucher Type"), "fieldtype": "Data", "width": 108},
		{"fieldname": "voucher_no", "label": _("Voucher No."), "fieldtype": "HTML", "width": 160},
		{"fieldname": "party_name", "label": _("Party Name/Description"), "fieldtype": "Data", "width": 240},
	]
	columns += [
		{"fieldname": "voucher_qty", "label": _("Voucher Qty"), "fieldtype": "Float", "precision": 3, "width": 90},
		{"fieldname": "uom", "label": _("UOM"), "fieldtype": "Data", "width": 75},
		_qty_col(ctx, "in_qty", _("In ({0})").format(u)),
		_qty_col(ctx, "out_qty", _("Out ({0})").format(u)),
		_qty_col(ctx, "balance", _balance_label(ctx), 130),
	]
	if ctx.show_value:
		columns += [
			_money_col("rate", _("Rate / {0}").format(u), 110),
			_money_col("value", _("Value")),
			_money_col("balance_value", _("Running Value") if ctx.row_filtered else _("Stock Value"), 145),
		]
	if not ctx.by_warehouse:
		# last: a purchase or a sale already says which warehouse; kept for exports
		columns.append({"fieldname": "warehouse", "label": _("Warehouse"), "fieldtype": "Data", "width": 170})
	return columns


def _balance_label(ctx):
	label = _("Running Total ({0})") if ctx.row_filtered else _("Balance ({0})")
	return label.format(ctx.unit)


def _band(ctx, label, balance=None, total=None):
	"""An Opening / Period Total / Closing line: only the figures it means.

	Period Total states the net where the balance would be, so opening + period =
	closing reads straight down the Balance column, and the value column likewise
	(with the repriced line, where there is one).
	"""
	row = {"party_name": label, "_band": 1, "_bold": 1}
	if balance is not None:
		row["balance"] = _q(ctx, balance.qty)
		if ctx.show_value:
			row["rate"] = _r(ctx, balance.rate)
			row["balance_value"] = flt(balance.value, 2)
	else:
		row["in_qty"], row["out_qty"] = _q(ctx, total.in_kg), _q(ctx, total.out_kg)
		row["balance"] = _q(ctx, total.in_kg - total.out_kg)
		if ctx.show_value:
			row["value"] = row["balance_value"] = flt(total.in_value - total.out_value, 2)
	return row


def _reprice_band(ctx, repriced):
	"""The change in stock value no voucher caused: stock repriced at a new rate."""
	if not ctx.show_value or abs(repriced) < VALUE_EPS:
		return []
	return [{
		"party_name": _("Stock repriced at the new rate"), "_band": 1, "_bold": 1,
		"value": flt(repriced, 2), "balance_value": flt(repriced, 2),
	}]


def _move_row(ctx, move, running):
	english, _nepali = CATEGORIES[move.category]
	by_party = ctx.group_by == GROUP_PARTY and (move.party or move.party_id)
	inward = move.qty > 0
	row = {
		"date": move.posting_date,
		"miti": _miti(move.posting_date),
		"voucher_type": move.voucher_type,
		"voucher_no": voucher_link(move.voucher_type, move.voucher_no, move.number),
		"voucher_number": move.number,
		# under a party's own heading its name would only repeat; say what moved
		"party_name": _(english) if by_party else (move.party or _(english)),
		"warehouse": move.warehouse,
		"in_qty": _q(ctx, move.qty) if inward else None,
		"out_qty": _q(ctx, -move.qty) if not inward else None,
		"category": move.category,
		"refinery": move.refinery,
		"narration": move.narration,
	}
	if move.txn:
		row["voucher_qty"], row["uom"] = move.txn
		row["qty_precision"] = _whole(move.txn[0])
	elif move.cylinders:
		row["uom"] = _("Mixed")
	if move.weight_issues:
		row["flagged"] = 1
	if running:
		# a party or refinery has no stock of its own; its rows carry no balance
		row["balance"] = _q(ctx, move.balance_qty)
	if ctx.show_value:
		row["value"] = flt(move.value, 2)
		row["rate"] = _r(ctx, move.value / move.qty) if abs(move.qty) > EPS else None
		if running:
			row["balance_value"] = flt(move.balance_value, 2)
	return row


def _subline(ctx, move):
	"""What a mixed voucher held and the tanker's papers, as one grey line."""
	parts = []
	if ctx.show_cylinders and not move.txn and move.cylinders:
		parts.append(sizes_text(ctx, move))
	if move.refinery:
		parts.append(_("Refinery: {0}").format(move.refinery))
	if move.reference:
		parts.append(move.reference)
	if move.vehicle:
		parts.append(_("Vehicle: {0}").format(move.vehicle))
	if move.remarks:
		parts.append("⚠ " + "; ".join(move.remarks))
	if ctx.show_value and abs(move.repriced) >= VALUE_EPS:
		parts.append(_("stock repriced by {0}").format(frappe.format(flt(move.repriced, 2), "Currency")))
	return " · ".join(part for part in parts if part)


class _Totals:
	"""Sums of movements: in/out kg and value, signed kg per category, sold sizes."""

	def __init__(self):
		self.in_kg = self.out_kg = self.in_value = self.out_value = self.repriced = 0.0
		self.vouchers = 0
		# signed: what each category did to the stock
		self.by_category = {key: 0.0 for key in CATEGORIES}
		self.sold = {}

	def add(self, move):
		self.vouchers += 1
		if move.qty > 0:
			self.in_kg += move.qty
			self.in_value += move.value
		else:
			self.out_kg -= move.qty
			self.out_value -= move.value
		self.repriced += move.repriced
		self.by_category[move.category] += move.qty
		if move.category in ("sale", "sale_return"):
			sign = 1 if move.category == "sale" else -1
			for key, count in move.cylinders.items():
				self.sold[key] = self.sold.get(key, 0.0) + sign * count


def _category_columns(ctx):
	"""A signed-heading column per movement type, so a row reads as a sum."""
	return [
		_qty_col(ctx, key, "{0} {1} ({2})".format(CATEGORY_MARK[key], _(english), ctx.unit), 125)
		for key, (english, _nepali) in CATEGORIES.items()
		if not ctx.category_filter or key == ctx.category_filter
	]


def _category_cells(ctx, flows):
	"""Each category as its column states it: a sale under "− Sale" is positive,
	an adjustment keeps its sign."""
	return {key: _q(ctx, CATEGORY_SIGN[key] * flows.get(key, 0.0)) for key in CATEGORIES}


def _summary_view(ctx, sections, by):
	"""One row per day (AD + Miti) or per BS month: opening, what moved, closing."""
	u = ctx.unit
	columns = [
		{"fieldname": "period", "label": _("Miti") if by == "day" else _("Month (BS)"), "fieldtype": "Data", "width": 130},
	]
	if by == "day":
		columns.append({"fieldname": "ad_date", "label": _("Date (AD)"), "fieldtype": "Data", "width": 95})
	if not ctx.row_filtered:
		columns.append(_qty_col(ctx, "opening_qty", _("Opening ({0})").format(u), 125))
	columns += _category_columns(ctx)
	columns.append(_qty_col(ctx, "closing_qty", _balance_label(ctx) if ctx.row_filtered else _("= Closing ({0})").format(u), 125))
	if ctx.category_filter in (None, "sale", "sale_return"):
		for col in _size_columns(ctx):
			col["label"] = _("{0} sold").format(col["label"])
			columns.append(col)
	if ctx.show_value:
		if not ctx.row_filtered:
			columns.append(_money_col("opening_value", _("Opening Value"), 145))
		columns += [_money_col("in_value", _("+ Received Value")), _money_col("out_value", _("− Cost of Issue"))]
		if not ctx.row_filtered:
			columns += [
				_money_col("repriced", _("± Repriced")),
				_money_col("closing_value", _("= Closing Value"), 145),
				_money_col("rate", _("Avg Rate / {0}").format(u), 115),
			]

	def cells(opening, closing, total):
		row = {
			"opening_qty": _q(ctx, opening.qty),
			"closing_qty": _q(ctx, closing.qty),
			"opening_value": flt(opening.value, 2),
			"in_value": flt(total.in_value, 2),
			"out_value": flt(total.out_value, 2),
			"repriced": flt(total.repriced, 2),
			"closing_value": flt(closing.value, 2),
			"rate": _r(ctx, closing.rate),
		}
		row.update(_category_cells(ctx, total.by_category))
		row.update({"cyl_" + key: count for key, count in total.sold.items()})
		return row

	data = []
	for section in sections.values():
		grand = _Totals()
		for bucket in _buckets(ctx, section, by):
			data.append(dict(cells(bucket.opening, bucket.closing, bucket.totals), period=bucket.label, ad_date=bucket.get("ad_date")))
			for move in bucket.moves:
				grand.add(move)
		data.append(dict(cells(section.opening, section.closing, grand), period=_("Total"), bold=1, is_total=1))
	return columns, data


def _warehouse_rows(ctx, sections):
	"""[(warehouse, opening, {category: kg}, closing)] and their total, in kg.

	Unfiltered it is the stock position, transfers inside the pool included; with
	a row filter it is only what the listed movements did in each warehouse.
	"""
	found = {}
	for section in sections.values():
		if ctx.row_filtered:
			for move in section.movements:
				for wh, qty in move.wh_qty.items():
					opening, flows, closing = found.get(wh, (0.0, {}, 0.0))
					flows[move.category] = flows.get(move.category, 0.0) + qty
					found[wh] = (opening, flows, closing + qty)
		else:
			for wh, position in section.positions.items():
				found[wh] = (position.opening, position.flows, position.closing)
	rows = [
		(wh, *found[wh])
		# where the gas comes in, then where it goes out
		for wh in sorted(found, key=lambda wh: (-found[wh][1].get("purchase", 0.0), -found[wh][2], wh))
		if abs(found[wh][0]) > EPS or abs(found[wh][2]) > EPS or found[wh][1]
	]
	flows = {}
	for _wh, _opening, moved, _closing in rows:
		for key, qty in moved.items():
			flows[key] = flows.get(key, 0.0) + qty
	total = (_("Total gas"), sum(r[1] for r in rows), flows, sum(r[3] for r in rows))
	return rows, total


def _warehouse_view(ctx, sections):
	"""The stock position as rows, so it can be exported and printed."""
	columns = [{"fieldname": "period", "label": _("Warehouse"), "fieldtype": "Data", "width": 260}]
	if not ctx.row_filtered:
		columns.append(_qty_col(ctx, "opening_qty", _("Opening ({0})").format(ctx.unit), 125))
	columns += _category_columns(ctx)
	columns.append(_qty_col(ctx, "closing_qty", _("Net ({0})").format(ctx.unit) if ctx.row_filtered else _("= Closing ({0})").format(ctx.unit), 125))
	rows, total = _warehouse_rows(ctx, sections)
	data = []
	for label, opening, flows, closing in rows + ([total] if rows else []):
		row = {"period": label, "opening_qty": _q(ctx, opening), "closing_qty": _q(ctx, closing)}
		row.update(_category_cells(ctx, flows))
		data.append(row)
	if data:
		data[-1].update(bold=1, is_total=1)
	return columns, data


def _party_view(ctx, sections):
	"""What each party bought or supplied, biggest first."""
	columns = [
		{"fieldname": "period", "label": _("Party"), "fieldtype": "Data", "width": 260},
		{"fieldname": "vouchers", "label": _("Vouchers"), "fieldtype": "Int", "width": 85},
	]
	columns += _category_columns(ctx)
	columns.append(_qty_col(ctx, "net", _("Net ({0})").format(ctx.unit), 125))
	columns.append({"fieldname": "last_miti", "label": _("Last (Miti)"), "fieldtype": "Data", "width": 100})
	if ctx.show_value:
		columns += [_money_col("in_value", _("Received Value")), _money_col("out_value", _("Cost of Issue"))]

	groups, grand = {}, _Totals()
	for section in sections.values():
		for move in section.movements:
			if not move.visible:
				continue
			# only an invoice names a party; a Stock Entry's "party" is its type
			key = (move.voucher_type in stock_pool.SALE_VOUCHERS, move.party_id) if move.party_id else ("", CATEGORIES[move.category][0])
			group = groups.setdefault(key, frappe._dict(
				label=(move.party or move.party_id) if move.party_id else _(CATEGORIES[move.category][0]),
				total=_Totals(), last=None,
			))
			group.total.add(move)
			grand.add(move)
			group.last = max(group.last or move.posting_date, move.posting_date)

	def cells(label, total, last):
		row = {
			"period": label, "vouchers": total.vouchers, "net": _q(ctx, total.in_kg - total.out_kg),
			"last_miti": _miti(last) if last else "",
			"in_value": flt(total.in_value, 2), "out_value": flt(total.out_value, 2),
		}
		row.update(_category_cells(ctx, total.by_category))
		return row

	ordered = sorted(groups.values(), key=lambda g: -(g.total.in_kg + g.total.out_kg))
	data = [cells(g.label, g.total, g.last) for g in ordered]
	if data:
		data.append(dict(cells(_("Total"), grand, None), bold=1, is_total=1))
	return columns, data


def _size_view(ctx, sections):
	"""How many of each cylinder size were sold, and what they weigh as booked."""
	columns = [
		{"fieldname": "period", "label": _("Cylinder Size"), "fieldtype": "Data", "width": 160},
		{"fieldname": "sold", "label": _("Sold (pcs)"), "fieldtype": "Int", "width": 110},
		{"fieldname": "returned", "label": _("Returned (pcs)"), "fieldtype": "Int", "width": 120},
		{"fieldname": "net", "label": _("Net (pcs)"), "fieldtype": "Int", "width": 110},
		_qty_col(ctx, "net_qty", _("Net Sold ({0})").format(ctx.unit), 135),
		{"fieldname": "share", "label": _("Share %"), "fieldtype": "Percent", "width": 90},
	]
	sizes = {}
	for section in sections.values():
		for move in section.movements:
			if not move.visible or move.category not in ("sale", "sale_return"):
				continue
			out = move.category == "sale"
			for key, count in move.cylinders.items():
				size = sizes.setdefault(key, frappe._dict(sold=0.0, returned=0.0, kg=0.0))
				size["sold" if out else "returned"] += count
				size.kg += move.size_kg[key] * (1 if out else -1)
	whole = sum(size.kg for size in sizes.values())
	data = []
	for key, size in sorted(sizes.items(), key=lambda kv: ctx.sizes[kv[0]][1]):
		row = {
			"period": _(ctx.sizes[key][0]),
			"net_qty": _q(ctx, size.kg),
			"share": flt(size.kg / whole * 100, 2) if abs(whole) > EPS else 0,
		}
		if key not in ("bulk", "loose"):
			# bulk and loose gas is weight, it has no pieces
			row.update(sold=size.sold, returned=size.returned, net=size.sold - size.returned)
		data.append(row)
	if data:
		data.append({"period": _("Total"), "net_qty": _q(ctx, whole), "share": 100, "bold": 1, "is_total": 1})
	return columns, data


def _check_view(ctx):
	"""Every check, what it found, and the vouchers to open."""
	columns = [
		{"fieldname": "detail", "label": _("Check"), "fieldtype": "Data", "width": 470},
		{"fieldname": "miti", "label": _("Miti"), "fieldtype": "Data", "width": 105},
		{"fieldname": "voucher_no", "label": _("Voucher No."), "fieldtype": "HTML", "width": 195},
		{"fieldname": "party", "label": _("Party"), "fieldtype": "Data", "width": 205},
		{"fieldname": "warehouse", "label": _("Warehouse"), "fieldtype": "Data", "width": 170},
		{"fieldname": "diff", "label": _("Kg concerned"), "fieldtype": "Float", "precision": 3, "width": 130},
	]
	order = {checks.FIX: 0, checks.LOOK: 1, checks.INFO: 2, checks.OK: 3}
	mark = {checks.FIX: "✖", checks.LOOK: "⚠", checks.INFO: "ℹ", checks.OK: "✔"}
	data = []
	for check in sorted(ctx.checks, key=lambda c: order[c.level]):
		title = "{0}  {1}".format(mark[check.level], check.title)
		if check.level in (checks.FIX, checks.LOOK):
			title += " — {0}".format(_("{0} to check").format(check.count))
		data.append({"detail": title, "check_level": check.level, "bold": 1, "is_heading": 1, "indent": 0})
		if check.note:
			data.append({"detail": check.note, "_note": 1, "indent": 1})
		for row in check.rows:
			move = row.move or frappe._dict()
			date = move.posting_date or row.date
			data.append({
				"detail": row.detail,
				"miti": _miti(getdate(date)) if date else "",
				"voucher_no": voucher_link(move.voucher_type, move.voucher_no, move.number) if move else "",
				"voucher_number": move.number,
				"party": move.party,
				"warehouse": row.warehouse or move.warehouse,
				"diff": flt(row.diff, 3) if row.diff is not None else None,
				"indent": 2 if row.kind else 1,
				"bold": 1 if row.group else 0,
			})
		if check.hidden:
			data.append({"detail": _("… and {0} more").format(check.hidden), "_note": 1, "indent": 1})
		data.append({"_spacer": 1})
	while data and data[-1].get("_spacer"):
		data.pop()
	return columns, data


def _buckets(ctx, section, by):
	"""Group a section's movements by day or BS month.

	Opening / closing of a bucket are the section's running balance. Monthly lists
	every BS month in the range, quiet ones included, so a month with no sale
	still shows its stock.
	"""
	from rdp_common_app.utils.bs_boundaries import ad_to_bs, get_bs_month_name

	def month_key(date):
		bs = ad_to_bs(date)
		return (bs.year, bs.month)

	buckets = OrderedDict()
	if by == "month":
		start, end = month_key(ctx.from_date), month_key(ctx.to_date)
		year, month = start
		while (year, month) <= end:
			buckets[(year, month)] = frappe._dict(
				label="{} {}".format(get_bs_month_name(month), year), moves=[]
			)
			year, month = (year + 1, 1) if month == 12 else (year, month + 1)

	balance = frappe._dict(section.opening)
	for move in section.movements:
		key = move.posting_date if by == "day" else month_key(move.posting_date)
		bucket = buckets.get(key)
		if bucket is None:
			bucket = buckets[key] = frappe._dict(
				label=_miti(move.posting_date),
				ad_date=frappe.format(move.posting_date, "Date"),
				moves=[],
			)
		bucket.setdefault("opening", balance)
		bucket.moves.append(move)
		balance = frappe._dict(qty=move.balance_qty, value=move.balance_value, rate=move.rate)
		bucket.closing = balance

	carried = frappe._dict(section.opening)
	for bucket in buckets.values():
		bucket.setdefault("opening", carried)
		bucket.setdefault("closing", bucket.opening)
		carried = bucket.closing
		bucket.totals = _Totals()
		for move in bucket.moves:
			if move.visible:
				bucket.totals.add(move)
	return list(buckets.values())


def _stock_book_view(ctx, sections):
	"""The IRD-style stock book: receipts, issues and balance, each qty/rate/amount."""
	u = ctx.unit
	num = lambda f, label, w=110: {"fieldname": f, "label": label, "fieldtype": "Float", "precision": ctx.precision, "width": w}
	cur = lambda f, label, w=130: {"fieldname": f, "label": label, "fieldtype": "Currency", "width": w}
	columns = [
		{"fieldname": "miti", "label": "मिति", "fieldtype": "Data", "width": 95},
		{"fieldname": "particulars", "label": "विवरण", "fieldtype": "Data", "width": 230},
		{"fieldname": "voucher_no", "label": "बीजक / भौचर नं.", "fieldtype": "HTML", "width": 150},
		num("in_qty", "आम्दानी परिमाण ({})".format(u)),
		cur("in_rate", "आम्दानी दर", 100),
		cur("in_value", "आम्दानी रकम"),
		num("out_qty", "खर्च परिमाण ({})".format(u)),
		cur("out_rate", "खर्च दर", 100),
		cur("out_value", "खर्च रकम"),
	]
	if not ctx.row_filtered:
		columns += [
			num("balance_qty", "बाँकी परिमाण ({})".format(u)),
			cur("rate", "बाँकी दर", 100),
			cur("balance_value", "बाँकी रकम", 140),
		]
	columns.append({"fieldname": "remarks", "label": "कैफियत", "fieldtype": "Data", "width": 180})

	data = []
	for section in sections.values():
		if ctx.by_warehouse:
			data.append({"particulars": section.key, "bold": 1, "is_heading": 1})
		if not ctx.row_filtered:
			op = section.opening
			data.append({
				"miti": _miti(ctx.from_date), "particulars": "अघिल्लो मौज्दात (Opening)",
				"balance_qty": _q(ctx, op.qty), "rate": _r(ctx, op.rate),
				"balance_value": flt(op.value, 2), "bold": 1, "is_balance": 1,
			})
		total = _Totals()
		for move in section.movements:
			if not move.visible:
				continue
			total.add(move)
			english, nepali = CATEGORIES[move.category]
			qty = _q(ctx, abs(move.qty))
			# from the exact kg: the shown quantity is rounded
			rate = _r(ctx, abs(move.value / move.qty)) if abs(move.qty) > EPS else 0
			inward = move.qty > 0
			data.append({
				"miti": _miti(move.posting_date),
				"particulars": "{} — {}".format(nepali, move.party) if move.party else nepali,
				"voucher_no": voucher_link(move.voucher_type, move.voucher_no, move.number),
				"voucher_number": move.number,
				"in_qty": qty if inward else 0,
				"in_rate": rate if inward else 0,
				"in_value": flt(move.value, 2) if inward else 0,
				"out_qty": qty if not inward else 0,
				"out_rate": rate if not inward else 0,
				"out_value": flt(-move.value, 2) if not inward else 0,
				"balance_qty": _q(ctx, move.balance_qty),
				"rate": _r(ctx, move.rate),
				"balance_value": flt(move.balance_value, 2),
				"remarks": "; ".join([move.narration] + move.remarks if move.narration else move.remarks),
				"category": move.category,
			})
		data.append({
			"particulars": "जम्मा (Total)",
			"in_qty": _q(ctx, total.in_kg), "in_value": flt(total.in_value, 2),
			"out_qty": _q(ctx, total.out_kg), "out_value": flt(total.out_value, 2),
			"bold": 1, "is_total": 1,
		})
		if not ctx.row_filtered:
			if abs(section.repriced) >= VALUE_EPS:
				data.append({
					"particulars": "मौज्दात पुनर्मूल्याङ्कन (Repriced)",
					"balance_value": flt(section.repriced, 2), "bold": 1,
				})
			cl = section.closing
			data.append({
				"miti": _miti(ctx.to_date), "particulars": "बाँकी मौज्दात (Closing)",
				"balance_qty": _q(ctx, cl.qty), "rate": _r(ctx, cl.rate),
				"balance_value": flt(cl.value, 2), "bold": 1, "is_balance": 1,
			})
	return columns, data


def _refinery_view(ctx, sections):
	"""Where the gas came from: loads, quantity and landed cost per refinery.

	Counts purchases and purchase returns only (a return nets against its
	refinery's loads). Purchases whose invoice names no refinery are one row of
	their own, so the total always equals the period's purchases.
	"""
	u = ctx.unit
	columns = [
		{"fieldname": "refinery", "label": _("Refinery"), "fieldtype": "Data", "width": 160},
		{"fieldname": "loads", "label": _("Loads"), "fieldtype": "Int", "width": 80},
		{"fieldname": "received", "label": _("Received ({0})").format(u), "fieldtype": "Float", "precision": ctx.precision, "width": 125},
		{"fieldname": "returned", "label": _("Returned ({0})").format(u), "fieldtype": "Float", "precision": ctx.precision, "width": 125},
		{"fieldname": "net", "label": _("Net ({0})").format(u), "fieldtype": "Float", "precision": ctx.precision, "width": 125},
		{"fieldname": "share", "label": _("Share %"), "fieldtype": "Percent", "width": 90},
	]
	if ctx.show_value:
		columns += [
			{"fieldname": "value", "label": _("Net Cost"), "fieldtype": "Currency", "width": 140},
			{"fieldname": "rate", "label": _("Avg Cost / {0}").format(u), "fieldtype": "Currency", "width": 125},
		]
	columns += [
		{"fieldname": "first_miti", "label": _("First Load (Miti)"), "fieldtype": "Data", "width": 120},
		{"fieldname": "last_miti", "label": _("Last Load (Miti)"), "fieldtype": "Data", "width": 120},
	]

	rows = {}
	for section in sections.values():
		for move in section.movements:
			if not move.visible or move.category not in ("purchase", "purchase_return"):
				continue
			key = move.refinery or NO_REFINERY
			row = rows.setdefault(key, frappe._dict(refinery=key, loads=0, in_kg=0.0, out_kg=0.0, value=0.0, first=None, last=None))
			if move.category == "purchase":
				row.loads += 1
				row.in_kg += move.qty
				row.first = min(row.first or move.posting_date, move.posting_date)
				row.last = max(row.last or move.posting_date, move.posting_date)
			else:
				row.out_kg -= move.qty
			row.value += move.value

	net_total = sum(r.in_kg - r.out_kg for r in rows.values())
	# biggest supplier of gas first, "(Not recorded)" always last
	ordered = sorted(rows.values(), key=lambda r: (r.refinery == NO_REFINERY, -(r.in_kg - r.out_kg)))
	data = [_refinery_row(ctx, r, net_total) for r in ordered]
	if data:
		total = frappe._dict(
			refinery=_("Total"),
			loads=sum(r.loads for r in rows.values()),
			in_kg=sum(r.in_kg for r in rows.values()),
			out_kg=sum(r.out_kg for r in rows.values()),
			value=sum(r.value for r in rows.values()),
			first=min((r.first for r in rows.values() if r.first), default=None),
			last=max((r.last for r in rows.values() if r.last), default=None),
		)
		data.append(dict(_refinery_row(ctx, total, net_total), bold=1, is_total=1))
	return columns, data


def _refinery_row(ctx, r, net_total):
	net = r.in_kg - r.out_kg
	return {
		"refinery": r.refinery,
		"loads": r.loads,
		"received": _q(ctx, r.in_kg),
		"returned": _q(ctx, r.out_kg),
		"net": _q(ctx, net),
		"share": flt(net / net_total * 100, 2) if abs(net_total) > EPS else 0,
		"value": flt(r.value, 2),
		"rate": _r(ctx, r.value / net) if abs(net) > EPS else 0,
		"first_miti": _miti(r.first) if r.first else "",
		"last_miti": _miti(r.last) if r.last else "",
	}


# ----------------------------------------------- message, chart, cards


def _shows_position(ctx):
	"""Whether the panel states the stock; the cards then would only repeat it."""
	if ctx.row_filtered or ctx.view == VIEW_CHECK:
		return False
	return not (ctx.view == VIEW_SUMMARY and ctx.group_by == GROUP_WAREHOUSE)


def _message(ctx, sections):
	"""The panel above the table: stock position, and what to know before reading it."""
	if ctx.view == VIEW_CHECK:
		# the table says it all, check by check
		return None
	notes = []
	if ctx.row_filtered:
		notes.append(_("A filter is on: only the matching movements are listed and totalled. Opening and closing "
			"stock are not shown; clear Movement, Refinery, Customer, Supplier and Branch to see them."))
	else:
		negative = False
		for section in sections.values():
			low, since = stock_pool.lowest(section)
			if low < -EPS:
				negative = True
				notes.append(_("Stock{0} is below zero {1} (lowest {2} {3}): more gas has gone out than the system has "
					"coming in.").format(
					" ({})".format(section.key) if section.key else "",
					_("since before this period") if not since else _("from {0}").format(_miti(since)),
					_headline(ctx, low), ctx.unit))
		if negative and ctx.show_value:
			notes.append(_("Values are provisional while stock is below zero."))
	if ctx.show_value:
		for section in sections.values():
			if not section.has_cost:
				notes.append(_("No purchase cost is recorded{0} up to {1}, so values show 0.").format(
					" ({})".format(section.key) if section.key else "", _miti(ctx.to_date)))

	html = []
	if _shows_position(ctx):
		html.append(_position_html(ctx, sections))
	if notes:
		html.append('<ul class="gsl-notes">{}</ul>'.format(
			"".join("<li>{}</li>".format(frappe.utils.escape_html(n)) for n in notes)))
	if ctx.view == VIEW_LEDGER:
		count = checks.open_count(ctx.checks)
		text = _("{0} item(s) to check in this period").format(count) if count else _("The data checks found nothing wrong")
		html.append('<div class="gsl-check-line {0}"><span>{1}</span> <a class="gsl-open-checks">{2}</a></div>'.format(
			"gsl-bad" if count else "gsl-good", frappe.utils.escape_html(text), _("Open Data Check")))
	return '<div class="gsl-panel">{}</div>'.format("".join(html)) if html else None


def _headline(ctx, kg):
	return frappe.format(flt(kg / ctx.factor, ctx.headline), {"fieldtype": "Float", "precision": ctx.headline})


def _position_html(ctx, sections):
	"""Opening + purchase − sale … = closing, per warehouse and for the gas as one."""
	rows, total = _warehouse_rows(ctx, sections)
	if not rows:
		return ""
	if len(rows) == 1:
		rows = []
	# a column nothing moved through is left out, the sale and purchase ones never
	keys = [k for k in CATEGORIES if k in ("purchase", "sale") or abs(total[2].get(k, 0.0)) > EPS or any(abs(r[2].get(k, 0.0)) > EPS for r in rows)]
	esc = frappe.utils.escape_html

	def number(kg):
		shown = _headline(ctx, kg)
		return '<td class="{0}">{1}</td>'.format("gsl-neg" if flt(kg / ctx.factor, ctx.headline) < 0 else "", esc(str(shown)))

	head = [_("Stock ({0})").format(ctx.unit), _("Opening")]
	head += ["{0} {1}".format(CATEGORY_MARK[k], _(CATEGORIES[k][0])) for k in keys] + [_("= Closing")]
	body = []
	for label, opening, flows, closing in rows + [total]:
		cells = "".join(number(CATEGORY_SIGN[k] * flows.get(k, 0.0) + 0.0) for k in keys)
		label = label.rsplit(" - ", 1)[0]
		body.append("<tr><td>{0}</td>{1}{2}{3}</tr>".format(esc(label), number(opening), cells, number(closing)))

	facts = [period_label(ctx.from_date, ctx.to_date) or "{0} – {1}".format(_miti(ctx.from_date), _miti(ctx.to_date))]
	sold = -(total[2].get("sale", 0.0) + total[2].get("sale_return", 0.0))
	if ctx.weight_item and sold > EPS:
		pieces = frappe.format(cint(sold / DOMESTIC_CYLINDER_KG), {"fieldtype": "Float", "precision": 0})
		facts.append(_("net sale = {0} cylinders of 14.2 kg").format(pieces))
	if ctx.show_value:
		label = _("closing value (provisional) {0}") if total[3] < -EPS else _("closing value {0}")
		value = flt(sum(s.closing.value for s in sections.values()), 2)
		facts.append(label.format(frappe.utils.fmt_money(value, currency="NPR")))
	caption = '<div class="gsl-caption">{0}</div>'.format(esc("   ·   ".join(facts)))
	return caption + '<div class="gsl-position-wrap"><table class="gsl-position"><thead><tr>{0}</tr></thead><tbody>{1}</tbody></table></div>'.format(
		"".join("<th>{}</th>".format(esc(h)) for h in head), "".join(body))


def _chart(ctx, sections):
	"""Summary by month or day: what came in against what went out."""
	if ctx.view != VIEW_SUMMARY or ctx.group_by not in (GROUP_MONTH, GROUP_DAY) or len(sections) != 1:
		return None
	buckets = _buckets(ctx, next(iter(sections.values())), "day" if ctx.group_by == GROUP_DAY else "month")
	if len(buckets) < 2:
		return None
	return {
		"data": {
			# a day reads "07-15": the year is the period's
			"labels": [b.label[5:] if ctx.group_by == GROUP_DAY else b.label for b in buckets],
			"datasets": [
				{"name": _("In ({0})").format(ctx.unit), "values": [flt(b.totals.in_kg / ctx.factor, ctx.headline) for b in buckets]},
				{"name": _("Out ({0})").format(ctx.unit), "values": [flt(b.totals.out_kg / ctx.factor, ctx.headline) for b in buckets]},
			],
		},
		"type": "bar",
		"colors": ["#16a34a", "#2563eb"],
		"fieldtype": "Float",
	}


def _cards(ctx, sections):
	"""Headline figures where the panel does not already state them."""
	if ctx.view == VIEW_CHECK or _shows_position(ctx):
		return None
	opening = sum(s.opening.qty for s in sections.values())
	closing = sum(s.closing.qty for s in sections.values())
	value = sum(s.closing.value for s in sections.values())
	total = _Totals()
	for section in sections.values():
		for move in section.movements:
			if move.visible:
				total.add(move)
	received = total.by_category["purchase"] + total.by_category["purchase_return"]
	sold = -(total.by_category["sale"] + total.by_category["sale_return"])
	adjusted = total.by_category["other"]

	def q(kg):
		return _headline(ctx, kg)

	month = period_label(ctx.from_date, ctx.to_date)
	cards = [
		{
			"label": _("Period"),
			"value": month or "{0} – {1}".format(_miti(ctx.from_date), _miti(ctx.to_date)),
			"datatype": "Data",
		},
	]
	if ctx.row_filtered:
		return cards + _filtered_cards(ctx, sections, total, received, sold, q)
	cards += [
		{"label": _("Opening ({0})").format(ctx.unit), "value": q(opening), "datatype": "Data"},
		{"label": _("Purchased, net ({0})").format(ctx.unit), "value": q(received), "datatype": "Data", "indicator": "Green"},
		{"label": _("Sold, net ({0})").format(ctx.unit), "value": q(sold), "datatype": "Data", "indicator": "Blue"},
	]
	if abs(adjusted) > EPS:
		cards.append({"label": _("Adjusted ({0})").format(ctx.unit), "value": q(adjusted), "datatype": "Data", "indicator": "Orange"})
	cards += [
		{"label": _("Closing ({0})").format(ctx.unit), "value": q(closing), "datatype": "Data",
		 "indicator": "Red" if closing < -EPS else "Green"},
	]
	if ctx.weight_item:
		cards.append({"label": _("Sold as 14.2 kg cylinders"), "value": cint(sold / DOMESTIC_CYLINDER_KG), "datatype": "Int"})
	if ctx.show_value:
		label = _("Closing Value (provisional)") if closing < -EPS else _("Closing Value")
		cards.append({"label": label, "value": value, "datatype": "Currency"})
	return cards


def _filtered_cards(ctx, sections, total, received, sold, q):
	"""Cards of a filtered report: what the listed movements add up to."""
	cards = [{"label": _("Vouchers"), "value": sum(len(s.movements) for s in sections.values()), "datatype": "Int"}]
	if ctx.category_filter:
		cards.append({
			"label": "{0} ({1})".format(_(CATEGORIES[ctx.category_filter][0]), ctx.unit),
			"value": q(CATEGORY_SIGN[ctx.category_filter] * total.by_category[ctx.category_filter]),
			"datatype": "Data",
			"indicator": "Blue",
		})
	else:
		cards += [
			{"label": _("Purchased, net ({0})").format(ctx.unit), "value": q(received), "datatype": "Data", "indicator": "Green"},
			{"label": _("Sold, net ({0})").format(ctx.unit), "value": q(sold), "datatype": "Data", "indicator": "Blue"},
		]
	if ctx.weight_item and abs(sold) > EPS:
		cards.append({"label": _("Sold as 14.2 kg cylinders"), "value": cint(sold / DOMESTIC_CYLINDER_KG), "datatype": "Int"})
	if ctx.show_value:
		cards.append({"label": _("Net Value"), "value": total.in_value - total.out_value, "datatype": "Currency"})
	return cards


# ------------------------------------------------------------ filter helpers


# BS months in fiscal-year order: Shrawan (4) opens the year, Ashadh (3) closes it.
BS_FY_MONTHS = (4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3)

# Period choices around the months, in the order the dropdown lists them.
PERIODS_BEFORE_MONTHS = ("Fiscal Year", "Last Fiscal Year", "This Fiscal Quarter", "Last Fiscal Quarter")
PERIODS_AFTER_MONTHS = ("Today", "Yesterday", "Custom Dates")


def _bs_month_number(name):
	"""1-12 for a BS month name ("Shrawan" -> 4), else 0."""
	from rdp_common_app.utils.bs_boundaries import BS_MONTH_NAMES

	return next((number for number, month in BS_MONTH_NAMES.items() if month == name), 0)


def _fy_start_bs_year(fiscal_year=None):
	"""The BS year a fiscal year's Shrawan falls in (FY 83/84 -> 2083)."""
	from rdp_common_app.utils.bs_boundaries import ad_to_bs

	start = fiscal_year and frappe.db.get_value("Fiscal Year", fiscal_year, "year_start_date")
	if start:
		return ad_to_bs(getdate(start)).year
	today = ad_to_bs(getdate(frappe.utils.nowdate()))
	return today.year if today.month >= 4 else today.year - 1


@frappe.whitelist()
def get_period_options(fiscal_year=None):
	"""The Period dropdown: the fixed choices, with the selected fiscal year's
	twelve Nepali months (Shrawan .. Ashadh) in it, and This / Last Month saying
	which month they are."""
	from rdp_common_app.utils.bs_boundaries import get_bs_month_name

	this, last = get_bs_month_period("This Month"), get_bs_month_period("Last Month")
	first_year = _fy_start_bs_year(fiscal_year)
	options = [{"value": p, "label": _(p)} for p in PERIODS_BEFORE_MONTHS]
	options.append({"value": "This Month", "label": _("This Month ({0})").format(this["label"])})
	options.append({"value": "Last Month", "label": _("Last Month ({0})").format(last["label"])})
	for month in BS_FY_MONTHS:
		year = first_year if month >= 4 else first_year + 1
		name = get_bs_month_name(month)
		options.append({"value": name, "label": "{0} {1}".format(name, year)})
	options += [{"value": p, "label": _(p)} for p in PERIODS_AFTER_MONTHS]
	return options


@frappe.whitelist()
def get_bs_month_period(preset=None, fiscal_year=None, bs_year=None, bs_month=None):
	"""AD dates of a Nepali month, and which month it is.

	`preset` is "This Month", "Last Month", or a month's name ("Kartik"), which
	is that month of `fiscal_year` (the current one if none). A caller may give
	`bs_year` and `bs_month` (1 = Baisakh) instead.
	"""
	from rdp_common_app.utils.bs_boundaries import ad_to_bs, get_bs_month_range

	named = _bs_month_number(preset)
	if named:
		first_year = _fy_start_bs_year(fiscal_year)
		year, month = (first_year if named >= 4 else first_year + 1), named
	elif preset in ("This Month", "Last Month") or not (cint(bs_year) and cint(bs_month)):
		today = ad_to_bs(getdate(frappe.utils.nowdate()))
		year, month = today.year, today.month
		if preset == "Last Month":
			year, month = (year - 1, 12) if month == 1 else (year, month - 1)
	else:
		year, month = cint(bs_year), cint(bs_month)
		if not 1 <= month <= 12:
			frappe.throw(_("Month must be 1 to 12"))
	start, end = get_bs_month_range(year, month)
	return {
		"from_date": str(start),
		"to_date": str(end),
		"bs_year": year,
		"bs_month": month,
		"label": _month_label(year, month),
	}


def _month_label(year, month):
	from rdp_common_app.utils.bs_boundaries import get_bs_month_name

	return "{0} {1}".format(get_bs_month_name(month), year)


def period_label(from_date, to_date):
	"""'Kartik 2083' when the period is exactly one Nepali month, else ''."""
	from rdp_common_app.utils.bs_boundaries import ad_to_bs, get_bs_month_range

	start = ad_to_bs(getdate(from_date))
	if start.day != 1:
		return ""
	first, last = get_bs_month_range(start.year, start.month)
	if getdate(first) == getdate(from_date) and getdate(last) == getdate(to_date):
		return _month_label(start.year, start.month)
	return ""


@frappe.whitelist()
def get_units(item_code):
	"""The units the Show Quantity In filter offers: MT (the default) and Kg, then
	the item's UOMs by size."""
	stock_uom = frappe.db.get_value("Item", item_code, "stock_uom")
	if not stock_uom:
		return []
	return [unit for unit, _factor in _units(item_code, stock_uom)]


@frappe.whitelist()
def get_refineries():
	"""The Refinery options, read from the Purchase Invoice field itself."""
	df = frappe.get_meta("Purchase Invoice").get_field(HEADER_FIELDS["Purchase Invoice"]["refinery"])
	if not df or df.fieldtype != "Select":
		return []
	return [o for o in (df.options or "").split("\n") if o]


@frappe.whitelist()
def get_default_item(company):
	"""The company's gas item, so the report opens on the thing people ask about."""
	if company not in frappe.get_list("Company", pluck="name"):
		return None
	return frappe.db.get_value(
		"Item",
		{"item_name": GAS_ITEM_NAME, "custom_company": company, "disabled": 0, "is_stock_item": 1},
		"name",
	)
