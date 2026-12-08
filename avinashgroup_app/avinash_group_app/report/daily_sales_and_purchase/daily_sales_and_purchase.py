# Copyright (c) 2026, Raindrop and contributors
# For license information, please see license.txt

"""Daily Sales and Purchase -- what came in, what went out and what is left, per
item and UOM, with the amounts. Rules in docs/daily-sales-and-purchase.md.

Why it reads the bills and not the Stock Ledger (measured on demo-nggroup,
2026-12-01, fiscal year 83/84):

* **The booked Kg is wrong on many lines.** "1 MT" lines carry conversion factor
  14.2 (NGI: 66 lines, 1,209 MT sold, 17 MT booked), "450 KG" and "5 KG" carry
  14.2, "14.2 KG" carries 1. The quantity, UOM and price on those bills are
  right, so weight here is qty x the size the UOM is named after.
* **Some purchases never reach the Stock Ledger.** GEPL bills its filled
  cylinders on Purchase Invoices with Update Stock unticked. Counted from the
  bills, GEPL's July and August purchases equal NGI's sales to GEPL exactly.
* **The books hold no opening stock.** Sales go back to 2018, purchases to 2025,
  so an all-time balance is -80,000 MT. The balance is therefore counted from
  the fiscal year start (or the latest stock count), see `_Balance`.

Purchase = goods received: every Purchase Receipt line, plus every Purchase
Invoice line that bills no receipt. A bill for a receipt already counted is
payment paper and is left out, so nothing counts twice.

What this does NOT do: change any document, or correct a bill whose *UOM* itself
is wrong (GEPL "1 MT" lines at Rs 1,623 are cylinders). Those are named in the
message by price per kg, and stay in the figures until the bill is fixed. It also
does not value stock for the accounts; Balance Amount is at last purchase rate.

Sales between group companies: a customer or supplier that *is* one of the
seven companies (same name once "Pvt. Ltd.", brackets and "(Ven)" are
stripped, or the same PAN) is a group party. With two or more companies chosen,
a sale from one chosen company to another is the same gas counted twice, so
the group lines and the cards leave it out (see `_mark_group`).

Margin: sales less the same weight at the period's average purchase price (the
last purchase price when nothing was bought in the period). It is a spread,
before filling, transport and other costs, and not the accounts' cost of sales.

Landmine: `(company, posting_date)` is the index to use on Sales Invoice; the
driving table is pinned with STRAIGHT_JOIN because MariaDB otherwise starts from
the item and reads every line since 2018.
"""

import re
from collections import OrderedDict, defaultdict

import frappe
from frappe import _
from frappe.permissions import get_user_permissions
from frappe.utils import add_days, cint, date_diff, flt, fmt_money, getdate

from erpnext.accounts.utils import get_fiscal_year

from avinashgroup_app.avinash_group_app.report.gas_stock_ledger.gas_stock_ledger import (
	DOMESTIC_CYLINDER_KG,
	GAS_ITEM_NAME,
	NOMINAL_RE,
	BULK_MIN_KG,
	period_label,
)
from avinashgroup_app.custom_code.CBMS.utils import bs_date_str
from avinashgroup_app.utils.voucher_numbers import link as voucher_link
from avinashgroup_app.utils.voucher_numbers import resolve as voucher_numbers

VIEW_SUMMARY = "Summary"
VIEW_UOM = "Day, Item and UOM"
VIEW_DAY = "Day Total"
VIEW_PERIOD = "Period by UOM"
VIEW_VOUCHER = "Vouchers"

SCOPE_GAS = "LP Gas"
SCOPE_GOODS = "All Goods"
SCOPE_ALL = "Goods and Charges"

TYPE_SALES = "Sales"
TYPE_PURCHASE = "Purchase"

# Weight In: unit -> (kg in one unit, decimals shown)
WEIGHT_UNITS = {"MT": (1000.0, 3), "Kg": (1.0, 2)}

# Plausible price of gas, Rs per kg before VAT. Real bills since 2018 run 70-230
# (5 KG returns the dearest); cylinders typed as MT or Kg fall far outside.
MIN_RATE_PER_KG = 50.0
MAX_RATE_PER_KG = 300.0

# A company that has sold this many days past its last purchase entry is told so.
PURCHASE_GAP_DAYS = 3

# Most Voucher rows the desk grid is given; beyond it, narrow the period.
VOUCHER_LIMIT = 20000

EPS = 1e-6


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not _as_list(filters.get("company")):
		# reqd never fires on a MultiSelectList; say so without a popup on open
		return [], [], _("Please select a Company.")
	ctx = _context(filters)
	lines = _lines(ctx)
	items = _items({line.item_code for line in lines})
	for line in lines:
		_weigh(line, items[line.item_code])
	_mark_group(ctx, lines)
	balances = _balances(ctx, lines, items)

	view = {
		VIEW_SUMMARY: _summary_view,
		VIEW_DAY: _day_view,
		VIEW_PERIOD: _period_view,
		VIEW_VOUCHER: _voucher_view,
	}.get(ctx.view, _uom_view)
	columns, data = view(ctx, lines, items, balances)
	return (
		columns,
		data,
		_message(ctx, lines, items, balances),
		_chart(ctx, lines, items),
		_cards(ctx, lines, items, balances),
	)


# ---------------------------------------------------------------- context


def _context(filters):
	"""Validate the filters. Raises if a date is missing or a company is not
	the user's to see."""
	if not filters.get("from_date") or not filters.get("to_date"):
		frappe.throw(_("From Date and To Date are required"))
	from_date, to_date = getdate(filters.from_date), getdate(filters.to_date)
	if from_date > to_date:
		frappe.throw(_("From Date must be before To Date"))

	allowed = frappe.get_list("Company", pluck="name", order_by="name")
	companies = _as_list(filters.get("company"))
	refused = [c for c in companies if c not in allowed]
	if refused:
		frappe.throw(_("You are not permitted to see {0}").format(", ".join(refused)), frappe.PermissionError)

	count_from = getdate(filters.count_from) if filters.get("count_from") else None
	two_years = False
	if count_from and count_from > from_date:
		frappe.throw(_("Count Stock From must be on or before From Date"))
	if not count_from:
		# Fiscal Year rows are the same Shrawan-Ashadh years for every company
		_year, year_start, year_end = get_fiscal_year(from_date, company=companies[0])
		count_from = getdate(year_start)
		# The count starts afresh each Shrawan, so a period over two years has no
		# one balance (NGI 16-17 Jul 2026: -24,831 MT against -98 MT).
		two_years = to_date > getdate(year_end)

	# A branch user's list view shows their branches and bills with no branch;
	# the raw SQL here has to keep to the same.
	own_branches = [p.get("doc") for p in get_user_permissions(frappe.session.user).get("Branch", [])]

	customer, supplier = filters.get("customer"), filters.get("supplier")
	movement = filters.get("movement")
	weight_unit = filters.get("weight_unit")
	if weight_unit not in WEIGHT_UNITS:
		weight_unit = "Kg"
	factor, precision = WEIGHT_UNITS[weight_unit]

	return frappe._dict(
		weight_unit=weight_unit,
		weight_factor=factor,
		weight_precision=precision,
		companies=companies,
		from_date=from_date,
		to_date=to_date,
		count_from=count_from,
		view=filters.get("view") or VIEW_SUMMARY,
		scope=filters.get("scope") or SCOPE_GOODS,
		item_codes=_as_list(filters.get("item_code")),
		branch=filters.get("branch"),
		own_branches=own_branches,
		customer=customer,
		supplier=supplier,
		show_vat=cint(filters.get("show_vat")),
		# a customer has no purchases and a supplier no sales
		with_sales=movement != TYPE_PURCHASE and not (supplier and not customer),
		with_purchases=movement != TYPE_SALES and not (customer and not supplier),
		# with only some movements listed there is no stock to state
		two_years=two_years,
		has_balance=not (
			two_years or movement in (TYPE_SALES, TYPE_PURCHASE)
			or customer or supplier or filters.get("branch") or own_branches
		),
	)


def _as_list(value):
	if not value:
		return []
	if isinstance(value, str):
		value = frappe.parse_json(value) if value.strip().startswith("[") else [value]
	return [v for v in value if v]


# ------------------------------------------------------------------ reading


def _lines(ctx):
	"""Every document line that moves goods, from `count_from` (the balance needs
	the days before the period) to `to_date`, as dicts with
	side ("sale" | "purchase"), is_return, qty, amount and vat (company currency).
	"""
	start = ctx.count_from if ctx.has_balance else ctx.from_date
	params = {
		"companies": tuple(ctx.companies),
		"start": min(start, ctx.from_date),
		"end": ctx.to_date,
		"items": tuple(ctx.item_codes) or None,
		"gas": GAS_ITEM_NAME,
		"branch": ctx.branch,
		"own_branches": tuple(ctx.own_branches) or None,
		"customer": ctx.customer,
		"supplier": ctx.supplier,
	}
	out = []
	if ctx.with_sales:
		out += _read(ctx, params, "sale", "Sales Invoice", "customer")
	if ctx.with_purchases:
		out += _read(ctx, params, "purchase", "Purchase Receipt", "supplier")
		out += _read(
			ctx, params, "purchase", "Purchase Invoice", "supplier",
			# a bill against a receipt is already counted on the receipt
			extra="AND COALESCE(c.purchase_receipt, '') = ''",
		)
	out.sort(key=lambda l: (l.posting_date, l.company, l.item_code, l.side != "purchase", l.is_return, l.voucher_no))
	return out


def _read(ctx, params, side, doctype, party, extra=""):
	party_filter = ctx.get(party)
	conditions = [extra]
	if ctx.item_codes:
		conditions.append("AND c.item_code IN %(items)s")
	if ctx.scope == SCOPE_GAS:
		conditions.append("AND i.item_name = %(gas)s AND i.is_stock_item = 1")
	elif ctx.scope == SCOPE_GOODS:
		conditions.append("AND i.is_stock_item = 1")
	if ctx.branch:
		conditions.append("AND p.custom_branch = %(branch)s")
	if ctx.own_branches:
		conditions.append("AND (p.custom_branch IN %(own_branches)s OR COALESCE(p.custom_branch, '') = '')")
	if party_filter:
		conditions.append("AND p.{0} = %({0})s".format(party))
	status = "p.per_billed" if doctype == "Purchase Receipt" else "100"
	return frappe.db.sql(
		"""
		SELECT STRAIGHT_JOIN
			'{side}' AS side, '{doctype}' AS voucher_type, p.name AS voucher_no,
			p.company, p.posting_date, p.is_return, p.{party} AS party,
			p.{party}_name AS party_name, p.custom_branch AS branch,
			p.custom_vehicle_no AS vehicle, {status} AS per_billed,
			c.item_code, c.uom, c.qty, c.conversion_factor, c.stock_qty,
			c.base_net_amount AS amount, c.custom_vat_amount AS vat
		FROM `tab{doctype}` p
		JOIN `tab{doctype} Item` c ON c.parent = p.name
		JOIN `tabItem` i ON i.name = c.item_code
		WHERE p.docstatus = 1 AND p.company IN %(companies)s
			AND p.posting_date BETWEEN %(start)s AND %(end)s
			{conditions}
		""".format(side=side, doctype=doctype, party=party, status=status, conditions=" ".join(conditions)),
		params,
		as_dict=True,
	)


def _items(codes):
	"""{item_code: {item_name, stock_uom, is_stock_item, is_weight}}"""
	if not codes:
		return {}
	out = {}
	for item in frappe.get_all(
		"Item",
		filters={"name": ("in", list(codes))},
		fields=["name", "item_name", "stock_uom", "is_stock_item"],
	):
		item.is_weight = _is_weight(item.stock_uom)
		out[item.name] = item
	return out


def _is_weight(uom):
	return (uom or "").strip().lower() in ("kg", "kgs", "kilogram")


def uom_kg(uom):
	"""Kg in one unit of a UOM named after its weight ("14.2 KG", "1 MT", "Kg"),
	else None ("Nos")."""
	if _is_weight(uom):
		return 1.0
	match = NOMINAL_RE.search(uom or "")
	if not match:
		return None
	return flt(match.group(1)) * (1000.0 if match.group(2).upper() == "MT" else 1.0)


def _weigh(line, item):
	"""Add line.stock (true quantity in the stock UOM), line.booked and the two
	marks the message reports: wrong_factor, odd_price."""
	line.qty, line.amount, line.vat = flt(line.qty), flt(line.amount), flt(line.vat)
	line.booked = flt(line.stock_qty) or line.qty * flt(line.conversion_factor)
	kg = uom_kg(line.uom) if item.is_weight else None
	line.stock = line.qty * kg if kg else line.booked
	line.wrong_factor = bool(kg) and abs(line.stock - line.booked) > 0.001
	line.odd_price = False
	if item.is_weight and item.item_name == GAS_ITEM_NAME and abs(line.stock) > EPS and abs(line.amount) > 1:
		rate = line.amount / line.stock
		line.odd_price = not (MIN_RATE_PER_KG <= rate <= MAX_RATE_PER_KG)
	# stock in is positive, stock out negative
	line.move = line.stock if line.side == "purchase" else -line.stock


# ------------------------------------------------------------------ balance


class _Balance:
	"""Running stock of one company's item, in its stock UOM.

	Starts at 0 on `count_from` unless a Stock Reconciliation says otherwise. A
	count states the stock of the whole company: the gas warehouses are one
	physical stock split for the accounts, so the counted lines are added up.
	An "Opening Stock" count is the stock at the start of its day, a "Stock
	Reconciliation" count the stock at its end (NGK's is stamped 23:59:59). One
	dated the day before `count_from` is the opening.

	`days[date]` -> opening, closing, adjustment, rate, uoms ({uom: (opening,
	closing)} for UOMs the company buys in); `at(date)` is the closing on or
	before any date.
	"""

	def __init__(self, ctx, moves, others, counts):
		self.start, self.counted = ctx.count_from, None
		self.days = OrderedDict()
		qty = rate = 0.0
		by_uom = defaultdict(float)
		# sizes bought ready filled; gas bought in bulk has no stock per size
		self.bought = {
			m.uom for m in moves
			if m.side == "purchase" and (not m.is_weight or 1 < (uom_kg(m.uom) or 0) < BULK_MIN_KG)
		}
		day_before = add_days(ctx.count_from, -1)
		if day_before in counts:
			qty = counts[day_before].qty
			self.counted = day_before
		self.opening = qty
		by_day = defaultdict(list)
		for move in moves:
			by_day[move.posting_date].append(move)
		dates = set(by_day) | set(others) | {d for d in counts if d >= ctx.count_from}
		for date in sorted(dates):
			opening, uom_opening, adjustment = qty, dict(by_uom), 0.0
			count = counts.get(date)
			if count and count.at_start:
				adjustment += count.qty - qty
				qty = count.qty
				self.counted = date
			for move in by_day.get(date, ()):
				qty += move.move
				by_uom[move.uom] += move.qty if move.side == "purchase" else -move.qty
				if move.side == "purchase" and not move.is_return and move.stock > EPS and move.amount > EPS and not move.odd_price:
					rate = move.amount / move.stock
			other = others.get(date, 0.0)
			qty += other
			adjustment += other
			if count and not count.at_start:
				adjustment += count.qty - qty
				qty = count.qty
				self.counted = date
			self.days[date] = frappe._dict(
				opening=opening, closing=qty, adjustment=adjustment, rate=rate,
				uoms={u: (uom_opening.get(u, 0.0), by_uom[u]) for u in self.bought},
			)

	def at(self, date):
		"""The day record on or before `date`; its closing is the stock then."""
		found = None
		for day, record in self.days.items():
			if day > date:
				break
			found = record
		return found or frappe._dict(
			opening=self.opening, closing=self.opening, adjustment=0.0, rate=0.0,
			uoms={u: (0.0, 0.0) for u in self.bought},
		)


def _balances(ctx, lines, items):
	"""{(company, item_code): _Balance} for stock items; {} when filtered."""
	if not ctx.has_balance:
		return {}
	others, counts = _other_movements(ctx), _stock_counts(ctx)
	moves = defaultdict(list)
	for line in lines:
		if items[line.item_code].is_stock_item:
			line.is_weight = items[line.item_code].is_weight
			moves[(line.company, line.item_code)].append(line)
	keys = set(moves) | set(others) | set(counts)
	# an item known only from an adjustment or a count still needs its name
	items.update(_items({code for _company, code in keys if code not in items}))
	out = OrderedDict()
	for key in sorted(keys, key=lambda k: (ctx.companies.index(k[0]), *_item_order(items[k[1]]))):
		out[key] = _Balance(ctx, moves.get(key, []), others.get(key, {}), counts.get(key, {}))
	return out


def _item_order(item):
	return (item.item_name != GAS_ITEM_NAME, not item.is_stock_item, item.item_name or "", item.name)


def _scope_sql(ctx):
	conditions = ["i.is_stock_item = 1"]
	if ctx.item_codes:
		conditions.append("i.name IN %(items)s")
	if ctx.scope == SCOPE_GAS:
		conditions.append("i.item_name = %(gas)s")
	return " AND ".join(conditions)


def _other_movements(ctx):
	"""{(company, item): {date: qty}} of Stock Entries -- issues, opening receipts.
	A transfer between two warehouses of the company nets to nothing."""
	out = defaultdict(dict)
	for row in frappe.db.sql(
		"""
		SELECT s.company, s.item_code, s.posting_date, SUM(s.actual_qty) AS qty
		FROM `tabStock Ledger Entry` s JOIN `tabItem` i ON i.name = s.item_code
		WHERE s.voucher_type = 'Stock Entry' AND s.is_cancelled = 0
			AND s.company IN %(companies)s AND s.posting_date BETWEEN %(start)s AND %(end)s
			AND {0}
		GROUP BY s.company, s.item_code, s.posting_date
		""".format(_scope_sql(ctx)),
		{
			"companies": tuple(ctx.companies), "start": ctx.count_from, "end": ctx.to_date,
			"items": tuple(ctx.item_codes) or None, "gas": GAS_ITEM_NAME,
		},
		as_dict=True,
	):
		if abs(row.qty) > EPS:
			out[(row.company, row.item_code)][row.posting_date] = flt(row.qty)
	return out


def _stock_counts(ctx):
	"""{(company, item): {date: {qty, at_start}}} from Stock Reconciliations."""
	out = defaultdict(dict)
	for row in frappe.db.sql(
		"""
		SELECT p.company, c.item_code, p.posting_date, SUM(c.qty) AS qty,
			MAX(p.purpose = 'Opening Stock') AS at_start
		FROM `tabStock Reconciliation` p
		JOIN `tabStock Reconciliation Item` c ON c.parent = p.name
		JOIN `tabItem` i ON i.name = c.item_code
		WHERE p.docstatus = 1 AND p.company IN %(companies)s
			AND p.posting_date BETWEEN %(start)s AND %(end)s AND {0}
		GROUP BY p.company, c.item_code, p.posting_date
		""".format(_scope_sql(ctx)),
		{
			"companies": tuple(ctx.companies), "start": add_days(ctx.count_from, -1), "end": ctx.to_date,
			"items": tuple(ctx.item_codes) or None, "gas": GAS_ITEM_NAME,
		},
		as_dict=True,
	):
		out[(row.company, row.item_code)][row.posting_date] = frappe._dict(
			qty=flt(row.qty), at_start=cint(row.at_start)
		)
	return out


# ------------------------------------------------------------------ display


def _unit(ctx, item):
	"""Label of the unit an item's balance is stated in."""
	return ctx.weight_unit if item.is_weight else item.stock_uom


def _show(ctx, item, qty):
	return _weight(ctx, qty) if item.is_weight else flt(qty, 3)


def _weight(ctx, kg):
	"""`kg` in the unit chosen in Weight In."""
	return flt(kg / ctx.weight_factor, ctx.weight_precision)


def _miti(date):
	return bs_date_str(getdate(date))


def _day_label(date):
	return "{0} {1}".format(_miti(date), _(getdate(date).strftime("%A")))


def _in_period(ctx, lines):
	return [line for line in lines if line.posting_date >= ctx.from_date]


def _tag(ctx, item, company):
	"""Item name; with several companies its company's abbreviation too, since
	every company calls its own gas "LP Gas"."""
	if len(ctx.companies) == 1:
		return item.item_name
	return "{0} - {1}".format(item.item_name, frappe.get_cached_value("Company", company, "abbr"))


def _col(fieldname, label, fieldtype="Float", width=110, **extra):
	return dict(fieldname=fieldname, label=label, fieldtype=fieldtype, width=width, **extra)


def _side_columns(ctx):
	"""Purchase block, then Sales block: qty in the row's UOM, weight, rate, amount.
	Amounts are plain numbers: all are NPR, and "Rs" in every cell pushed the
	Balance off the screen."""
	columns = []
	for side, label, shown in (
		("purchase", _("Buy"), ctx.with_purchases),
		("sale", _("Sale"), ctx.with_sales),
	):
		if not shown:
			continue
		columns += [
			_col(side + "_qty", _("{0} Qty").format(label), width=90, precision=2),
			_col(side + "_weight", _("{0} {1}").format(label, ctx.weight_unit), width=95, precision=ctx.weight_precision),
			_col(side + "_rate", _("{0} Rate").format(label), width=105, precision=2),
			_col(side + "_amount", _("{0} Amount").format(label), width=130, precision=2),
		]
		if ctx.show_vat:
			columns += [
				_col(side + "_vat", _("{0} VAT").format(label), width=120, precision=2),
				_col(side + "_total", _("{0} incl. VAT").format(label), width=135, precision=2),
			]
	return columns


class _Sum:
	"""Purchase and sales totals of some lines; cells() is their part of a row."""

	def __init__(self, ctx, lines=()):
		self.ctx = ctx
		self.sides = {
			side: frappe._dict(n=0, qty=0.0, stock=0.0, weight=0.0, amount=0.0, vat=0.0)
			for side in ("purchase", "sale")
		}
		for line, item in lines:
			self.add(line, item)

	def add(self, line, item):
		s = self.sides[line.side]
		s.n += 1
		s.qty += line.qty
		s.stock += line.stock
		s.weight += line.stock if item.is_weight else 0.0
		s.amount += line.amount
		s.vat += line.vat

	def cells(self, qty=None, rate_base=None):
		"""`qty`: "line" (the row is one UOM), "stock" (one non-weight item) or
		None (UOMs are mixed, so no quantity). `rate_base`: "qty" (per UOM), "weight" (per
		MT or Kg, as chosen) or None."""
		row = {}
		for side, s in self.sides.items():
			if not s.n:
				continue
			if qty:
				row[side + "_qty"] = flt(s.qty if qty == "line" else s.stock, 3)
			if abs(s.weight) > EPS:
				row[side + "_weight"] = _weight(self.ctx, s.weight)
			if rate_base == "qty" and abs(s.qty) > EPS:
				row[side + "_rate"] = flt(s.amount / s.qty, 2)
			elif rate_base == "weight" and abs(s.weight) > EPS:
				row[side + "_rate"] = flt(s.amount / s.weight * self.ctx.weight_factor, 2)
			row[side + "_amount"] = flt(s.amount, 2)
			row[side + "_vat"] = flt(s.vat, 2)
			row[side + "_total"] = flt(s.amount + s.vat, 2)
		return row


def _balance_cells(ctx, item, qty, rate):
	"""Closing balance: quantity, unit, and what it is worth at the last purchase
	rate -- blank when the stock is not positive or no purchase price is known."""
	row = {"balance": _show(ctx, item, qty), "balance_unit": _unit(ctx, item)}
	if qty > EPS and rate > EPS:
		row["balance_amount"] = flt(qty * rate, 2)
	return row


def _balance_columns(ctx, data):
	"""UOM Balance when some size has one; the unit in the heading when all rows
	share it (gas alone), else in a column of its own."""
	if not ctx.has_balance:
		return []
	columns = []
	if any("uom_balance" in row for row in data):
		columns.append(_col("uom_balance", _("UOM Balance"), width=105, precision=2))
	units = {row["balance_unit"] for row in data if row.get("balance_unit")}
	one = units.pop() if len(units) == 1 else None
	columns.append(_col("balance", _("Balance ({0})").format(one) if one else _("Balance"), width=115, precision=ctx.weight_precision if one == ctx.weight_unit else 3))
	if not one:
		columns.append(_col("balance_unit", _("Unit"), "Data", 55))
	columns.append(_col("balance_amount", _("Balance Amount"), width=135, precision=2))
	return columns


def _adjustment_column(data):
	"""Shown only when a Stock Entry or a stock count moved something."""
	if any(abs(flt(row.get("adjustment"))) > EPS for row in data):
		return [_col("adjustment", _("Adjustment"), precision=3)]
	return []


def _uom_sort(item, uom):
	kg = uom_kg(uom) if item.is_weight else None
	return (-(kg or 0), uom or "")


def _blocks(ctx, lines, items, balances, date=None):
	"""[(company, item, lines)] in company, gas-first order, with items that have
	only an adjustment on `date` (or in the period) included. A period in which
	nothing moved still states its gas balance."""
	grouped = defaultdict(list)
	if not lines and not date:
		grouped.update({key: [] for key in balances if items[key[1]].item_name == GAS_ITEM_NAME})
	for line in lines:
		grouped[(line.company, line.item_code)].append(line)
	for key, balance in balances.items():
		for day, record in balance.days.items():
			wanted = day == date if date else ctx.from_date <= day <= ctx.to_date
			if wanted and abs(record.adjustment) > EPS:
				grouped.setdefault(key, [])
	order = sorted(grouped, key=lambda k: (ctx.companies.index(k[0]), *_item_order(items[k[1]])))
	return [(key, items[key[1]], grouped[key]) for key in order]


def _block_rows(ctx, key, item, lines, balance, first, last):
	"""Opening, one row per UOM (returns apart), adjustment, total and closing of
	one company's item between two dates."""
	rows = []
	tag = _tag(ctx, item, key[0])
	opening = balance.at(add_days(first, -1)) if balance else None
	closing = balance.at(last) if balance else None
	if balance:
		row = {"particulars": _("Opening Balance"), "item": tag, "_kind": "opening"}
		row.update(_balance_cells(ctx, item, opening.closing, opening.rate))
		rows.append(row)

	by_uom = defaultdict(lambda: _Sum(ctx))
	for line in lines:
		by_uom[(cint(line.is_return), line.uom)].add(line, item)
	for is_return, uom in sorted(by_uom, key=lambda k: (k[0], _uom_sort(item, k[1]))):
		total = by_uom[(is_return, uom)]
		row = {"particulars": tag, "item": tag, "uom": uom, "_kind": "return" if is_return else "line"}
		if is_return:
			row["particulars"] = _("{0} (Return)").format(tag)
		row.update(total.cells(qty="line", rate_base="qty"))
		# one balance per UOM: a size with a return row shows it on the sale row
		shown_before = is_return and (0, uom) in by_uom
		if closing and uom in closing.uoms and not shown_before and item.is_weight:
			row["uom_balance"] = flt(closing.uoms[uom][1], 3)
		rows.append(row)

	if balance:
		adjustment = sum(r.adjustment for d, r in balance.days.items() if first <= d <= last)
		if abs(adjustment) > EPS:
			rows.append({
				"particulars": _("Stock Adjustment"), "item": tag, "uom": _unit(ctx, item),
				"adjustment": _show(ctx, item, adjustment), "_kind": "adjustment",
			})

	total = _Sum(ctx, [(line, item) for line in lines])
	row = {"particulars": _("{0} Total").format(tag), "item": tag, "_kind": "total"}
	row.update(total.cells(qty=None if item.is_weight else "stock", rate_base="weight" if item.is_weight else None))
	if balance:
		row.update(_balance_cells(ctx, item, closing.closing, closing.rate))
	rows.append(row)
	return rows


def _uom_columns(ctx, data):
	columns = [
		_col("particulars", _("Particulars"), "Data", 235),
		_col("uom", _("UOM"), "Data", 70),
	]
	return columns + _side_columns(ctx) + _adjustment_column(data) + _balance_columns(ctx, data)


def _uom_view(ctx, lines, items, balances):
	data = []
	period = _in_period(ctx, lines)
	by_day = defaultdict(list)
	for line in period:
		by_day[line.posting_date].append(line)
	for balance in balances.values():
		for day, record in balance.days.items():
			if ctx.from_date <= day <= ctx.to_date and abs(record.adjustment) > EPS:
				by_day.setdefault(day, [])

	for date in sorted(by_day):
		blocks = _blocks(ctx, by_day[date], items, balances, date)
		# the AD date stands in the UOM cell, which a day heading does not need
		data.append({"particulars": _day_label(date), "uom": str(date), "_kind": "day"})
		for key, item, block in blocks:
			data += _block_rows(ctx, key, item, block, balances.get(key), date, date)
		if len(blocks) > 1:
			total = _Sum(ctx, [(line, items[line.item_code]) for line in by_day[date]])
			data.append({"particulars": _("Day Total"), "_kind": "daytotal", **total.cells()})
	if not by_day:
		for key, item, block in _blocks(ctx, [], items, balances):
			data += _block_rows(ctx, key, item, block, balances.get(key), ctx.from_date, ctx.to_date)
	if len(by_day) > 1:
		total = _Sum(ctx, [(line, items[line.item_code]) for line in period])
		data.append({"particulars": _("Period Total"), "_kind": "grand", **total.cells()})
	return _uom_columns(ctx, data), data


def _period_view(ctx, lines, items, balances):
	data = []
	period = _in_period(ctx, lines)
	blocks = _blocks(ctx, period, items, balances)
	for key, item, block in blocks:
		data += _block_rows(ctx, key, item, block, balances.get(key), ctx.from_date, ctx.to_date)
	if len(blocks) > 1:
		total = _Sum(ctx, [(line, items[line.item_code]) for line in period])
		data.append({"particulars": _("Period Total"), "_kind": "grand", **total.cells()})
	return _uom_columns(ctx, data), data


def _day_view(ctx, lines, items, balances):
	"""One row per day and item: opening, purchase, sales, closing."""
	data = []
	period = _in_period(ctx, lines)
	for key, item, block in _blocks(ctx, period, items, balances):
		balance = balances.get(key)
		by_day = defaultdict(list)
		for line in block:
			by_day[line.posting_date].append(line)
		if balance:
			for day, record in balance.days.items():
				if ctx.from_date <= day <= ctx.to_date and abs(record.adjustment) > EPS:
					by_day.setdefault(day, [])
		tag = _tag(ctx, item, key[0])
		grand = _Sum(ctx)
		for date in sorted(by_day):
			total = _Sum(ctx)
			for line in by_day[date]:
				total.add(line, item)
				grand.add(line, item)
			row = {"miti": _miti(date), "date": date, "particulars": tag, "_kind": "line"}
			row.update(total.cells(qty=None if item.is_weight else "stock", rate_base="weight" if item.is_weight else None))
			if balance:
				record = balance.days[date]
				row["opening"] = _show(ctx, item, record.opening)
				row["adjustment"] = _show(ctx, item, record.adjustment) or None
				row.update(_balance_cells(ctx, item, record.closing, record.rate))
			data.append(row)
		row = {"particulars": _("{0} Total").format(tag), "_kind": "total"}
		row.update(grand.cells(qty=None if item.is_weight else "stock", rate_base="weight" if item.is_weight else None))
		if balance:
			opening, closing = balance.at(add_days(ctx.from_date, -1)), balance.at(ctx.to_date)
			row["opening"] = _show(ctx, item, opening.closing)
			row.update(_balance_cells(ctx, item, closing.closing, closing.rate))
		data.append(row)
	columns = [
		_col("miti", _("Miti"), "Data", 100),
		_col("date", _("Date (AD)"), "Date", 100),
		_col("particulars", _("Item"), "Data", 200),
	]
	if ctx.has_balance:
		columns.append(_col("opening", _("Opening"), width=120, precision=3))
	# a weight item has no single quantity; drop the column when nothing uses it
	sides = [
		c for c in _side_columns(ctx)
		if not c["fieldname"].endswith("_qty") or any(c["fieldname"] in row for row in data)
	]
	return columns + sides + _adjustment_column(data) + _balance_columns(ctx, data), data


def _voucher_view(ctx, lines, items, balances):
	"""Every line of every bill, with a running balance per item."""
	period = _in_period(ctx, lines)
	if len(period) > VOUCHER_LIMIT:
		frappe.throw(_("{0} lines in this period. Vouchers lists at most {1}; choose fewer days.").format(len(period), VOUCHER_LIMIT))
	numbers = voucher_numbers([(line.voucher_type, line.voucher_no) for line in period])
	branches = _branch_names({line.branch for line in period if line.branch})
	data = []
	for key, item, block in _blocks(ctx, period, items, balances):
		balance = balances.get(key)
		tag = _tag(ctx, item, key[0])
		running = None
		if balance:
			opening = balance.at(add_days(ctx.from_date, -1))
			running = opening.closing
			row = {"particulars": _("{0} - Opening Balance").format(tag), "_kind": "opening"}
			row.update(balance=_show(ctx, item, running), balance_unit=_unit(ctx, item))
			data.append(row)
		by_day = defaultdict(list)
		for line in block:
			by_day[line.posting_date].append(line)
		if balance:
			for day, record in balance.days.items():
				if ctx.from_date <= day <= ctx.to_date and abs(record.adjustment) > EPS:
					by_day.setdefault(day, [])
		for date in sorted(by_day):
			for line in by_day[date]:
				kind = {"sale": _("Sale"), "purchase": _("Purchase")}[line.side]
				if line.is_return:
					kind = _("{0} Return").format(kind)
				elif line.voucher_type == "Purchase Receipt" and flt(line.per_billed) < 99.99:
					kind = _("Purchase (not billed)")
				row = {
					"miti": _miti(date), "type": kind,
					"voucher": voucher_link(line.voucher_type, line.voucher_no, numbers.get((line.voucher_type, line.voucher_no))),
					"particulars": line.party_name or line.party,
					"branch": branches.get(line.branch, ""), "vehicle": line.vehicle,
					"item": tag, "uom": line.uom,
					"_kind": "return" if line.is_return else "line",
					**_Sum(ctx, [(line, item)]).cells(qty="line", rate_base="qty"),
				}
				if balance:
					running += line.move
					row.update(balance=_show(ctx, item, running), balance_unit=_unit(ctx, item))
				data.append(row)
			if balance and abs(balance.days[date].adjustment) > EPS:
				# an opening count belongs before the day's bills, but a day's
				# close is what must tie to the other views
				running = balance.days[date].closing
				data.append({
					"miti": _miti(date), "type": _("Adjustment"), "particulars": _("Stock Adjustment"),
					"item": tag, "adjustment": _show(ctx, item, balance.days[date].adjustment),
					"balance": _show(ctx, item, running), "balance_unit": _unit(ctx, item), "_kind": "adjustment",
				})
		row = {"particulars": _("{0} Total").format(tag), "_kind": "total", **_Sum(ctx, [(l, item) for l in block]).cells()}
		if balance:
			closing = balance.at(ctx.to_date)
			row.update(_balance_cells(ctx, item, closing.closing, closing.rate))
		data.append(row)
	columns = [
		_col("miti", _("Miti"), "Data", 100),
		_col("type", _("Type"), "Data", 130),
		_col("voucher", _("Voucher No"), "Data", 165),
		_col("particulars", _("Party"), "Data", 230),
		_col("branch", _("Branch"), "Data", 100),
		_col("vehicle", _("Vehicle"), "Data", 110),
		_col("item", _("Item"), "Data", 130),
		_col("uom", _("UOM"), "Data", 80),
	]
	return columns + _side_columns(ctx) + _adjustment_column(data) + _balance_columns(ctx, data), data


# ------------------------------------------------------------ group parties


# Words a party's name may add to or drop from the company's own name.
_NAME_NOISE = {"pvt", "p", "ltd", "private", "limited"}


def _norm_name(name):
	"""'Nepal Gas Udyog ( Narayani ) Pvt.Ltd. (Ven)' -> 'nepal gas udhyog narayani'."""
	name = (name or "").lower().replace("udyog", "udhyog")
	name = re.sub(r"\((ven|vendor)\)", " ", name)
	name = re.sub(r"[^a-z0-9]+", " ", name)
	return " ".join(w for w in name.split() if w not in _NAME_NOISE)


def _real_pan(pan):
	"""A PAN worth matching on: nine digits, not a placeholder like 999999999."""
	pan = (pan or "").strip()
	return pan if len(pan) == 9 and pan.isdigit() and len(set(pan)) > 1 else None


def _group_parties(lines):
	"""{(side, party): company} for every customer or supplier in `lines` that is
	one of the group's companies."""
	by_name, by_pan = {}, {}
	for company in frappe.get_all("Company", fields=["name", "company_name", "tax_id"]):
		by_name[_norm_name(company.name)] = company.name
		by_name[_norm_name(company.company_name)] = company.name
		if _real_pan(company.tax_id):
			by_pan[company.tax_id.strip()] = company.name
	out = {}
	for side, doctype, title in (("sale", "Customer", "customer_name"), ("purchase", "Supplier", "supplier_name")):
		names = list({line.party for line in lines if line.side == side and line.party})
		if not names:
			continue
		for party in frappe.get_all(
			doctype, filters={"name": ("in", names)}, fields=["name", title, "tax_id", "represents_company"]
		):
			company = (
				party.represents_company
				or by_name.get(_norm_name(party.get(title)))
				or by_pan.get(_real_pan(party.tax_id) or "")
			)
			if company:
				out[(side, party.name)] = company
	return out


def _mark_group(ctx, lines):
	"""line.group = the group company on the other side, if any; line.within =
	that company is also chosen, so the group would count the gas twice."""
	parties = _group_parties(lines)
	for line in lines:
		other = parties.get((line.side, line.party))
		line.group = other if other and other != line.company else None
		line.within = bool(line.group) and line.group in ctx.companies


# ------------------------------------------------------------------ summary


def _previous_period(ctx):
	"""(from, to, label) of the period before: the Nepali month before when the
	period is one whole month, else the same number of days just before."""
	from rdp_common_app.utils.bs_boundaries import ad_to_bs, get_bs_month_range

	if period_label(ctx.from_date, ctx.to_date):
		start = ad_to_bs(ctx.from_date)
		year, month = (start.year - 1, 12) if start.month == 1 else (start.year, start.month - 1)
		first, last = get_bs_month_range(year, month)
		return getdate(first), getdate(last), period_label(first, last)
	days = date_diff(ctx.to_date, ctx.from_date) + 1
	last = add_days(ctx.from_date, -1)
	first = add_days(last, -(days - 1))
	label = _miti(first) if days == 1 else "{0} to {1}".format(_miti(first), _miti(last))
	return getdate(first), getdate(last), label


def _previous_lines(ctx, items):
	start, end, label = _previous_period(ctx)
	prev = frappe._dict(ctx)
	prev.update(from_date=start, to_date=end, has_balance=False)
	lines = _lines(prev)
	items.update(_items({line.item_code for line in lines if line.item_code not in items}))
	for line in lines:
		_weigh(line, items[line.item_code])
	_mark_group(ctx, lines)
	return lines, label


class _Figures:
	"""Bought, sold and margin of one item over some lines, in its stock unit."""

	def __init__(self, item, lines, fallback_rate=0.0):
		self.item = item
		self.bought = self.bought_amount = self.sold = self.sold_amount = 0.0
		for line in lines:
			if line.side == "purchase":
				self.bought += line.stock
				self.bought_amount += line.amount
			else:
				self.sold += line.stock
				self.sold_amount += line.amount
		self.has_qty = bool(item.is_stock_item)
		self.buy_rate = self.bought_amount / self.bought if self.has_qty and self.bought > EPS else fallback_rate
		self.sale_rate = self.sold_amount / self.sold if self.has_qty and self.sold > EPS else 0.0
		self.margin_rate = self.margin = None
		if self.buy_rate > EPS and self.sale_rate > EPS:
			self.margin_rate = self.sale_rate - self.buy_rate
			self.margin = self.margin_rate * self.sold


def _rate(ctx, item, per_stock_unit):
	"""A rate per kg (or per stock unit) as a rate per MT / Kg as chosen."""
	if per_stock_unit is None:
		return None
	return flt(per_stock_unit * (ctx.weight_factor if item.is_weight else 1), 2)


def _qty_cell(ctx, item, qty):
	return _show(ctx, item, qty) if abs(qty) > EPS else None


def _summary_rows(ctx, item, fig, prev=None):
	"""Purchase, Sales and Margin of one item, as rows sharing the same
	Quantity, Rate and Amount columns."""
	rows = []
	unit = _unit(ctx, item) if fig.has_qty else ""

	def add(kind, label, qty=None, rate=None, amount=None, before=None):
		row = {"particulars": label, "_kind": kind, "unit": unit if qty is not None else ""}
		if fig.has_qty and qty is not None:
			row["qty"] = _qty_cell(ctx, item, qty)
		if rate:
			row["rate"] = _rate(ctx, item, rate)
		if amount is not None:
			row["amount"] = flt(amount, 2)
		if before is not None and fig.has_qty:
			row["prev"] = _qty_cell(ctx, item, before)
			if before > EPS and qty is not None:
				row["change"] = flt((qty - before) / before * 100, 1)
		rows.append(row)

	if ctx.with_purchases and (fig.bought or fig.bought_amount):
		add("line", _("Purchase"), fig.bought, fig.buy_rate if fig.bought > EPS else None, fig.bought_amount, prev.bought if prev else None)
	if ctx.with_sales and (fig.sold or fig.sold_amount):
		add("line", _("Sales"), fig.sold, fig.sale_rate, fig.sold_amount, prev.sold if prev else None)
	if ctx.with_sales and ctx.with_purchases and fig.margin is not None:
		add("margin", _("Margin"), None, fig.margin_rate, fig.margin)
	return rows


def _opening_known(ctx, balance):
	"""True when a stock count gives this balance a real starting point. A count
	of 0 closing the old year (NGK-SR-82/83-00001) is not an opening."""
	return bool(balance and balance.counted) and not (
		balance.counted < ctx.count_from and abs(balance.opening) < EPS
	)


def _purchase_lag(lines, company, code):
	"""Miti of the last purchase entered, when sales run further than it."""
	sales = [l.posting_date for l in lines if l.company == company and l.item_code == code and l.side == "sale"]
	buys = [l.posting_date for l in lines if l.company == company and l.item_code == code and l.side == "purchase"]
	if not sales:
		return None
	if not buys:
		return _("none")
	if date_diff(max(sales), max(buys)) > PURCHASE_GAP_DAYS:
		return _miti(max(buys))
	return None


def _summary_view(ctx, lines, items, balances):
	"""Per company and item: a heading (closing stock, how far purchases are
	entered), then Purchase, Sales and Margin rows in one set of columns. With
	several companies, a Group block per item without their sales to each other."""
	period = _in_period(ctx, lines)
	prev_lines, prev_label = _previous_lines(ctx, items)
	multi = len(ctx.companies) > 1

	by_key, prev_by_key = defaultdict(list), defaultdict(list)
	for line in period:
		by_key[(line.company, line.item_code)].append(line)
	for line in prev_lines:
		prev_by_key[(line.company, line.item_code)].append(line)
	keys = sorted(set(by_key), key=lambda k: (ctx.companies.index(k[0]), *_item_order(items[k[1]])))

	data, margin_total = [], 0.0
	totals = defaultdict(float)
	for company in ctx.companies:
		mine = [k for k in keys if k[0] == company]
		if not mine:
			continue
		abbr = frappe.get_cached_value("Company", company, "abbr")
		if multi:
			data.append({"particulars": company, "_kind": "day"})
		for key in mine:
			item, balance = items[key[1]], balances.get(key)
			rate = balance.at(ctx.to_date).rate if balance else 0.0
			fig = _Figures(item, by_key[key], rate)
			head = {"particulars": item.item_name, "company": abbr, "_kind": "opening"}
			if balance and _opening_known(ctx, balance):
				head["closing"] = _show(ctx, item, balance.at(ctx.to_date).closing)
			lag = _purchase_lag(lines, *key) if ctx.with_purchases and ctx.with_sales else None
			if lag:
				head["entered_to"] = lag
			data.append(head)
			rows = _summary_rows(ctx, item, fig, _Figures(item, prev_by_key.get(key, [])))
			for row in rows:
				row["company"] = abbr
			data += rows
			if not multi:
				margin_total += flt(fig.margin)
				totals["purchase"] += fig.bought_amount
				totals["sale"] += fig.sold_amount

	if multi:
		# the group: per item name, without the goods the chosen companies sold each other
		data.append({"particulars": _("Group, sales outside the group only"), "_kind": "day"})
		names = OrderedDict()
		for key in keys:
			names.setdefault(items[key[1]].item_name, []).append(key)
		for name, group_keys in names.items():
			item = items[group_keys[0][1]]
			outside = [l for k in group_keys for l in by_key[k] if not l.within]
			prev_outside = [l for k in group_keys for l in prev_by_key.get(k, []) if not l.within]
			fig = _Figures(item, outside)
			data.append({"particulars": name, "company": _("Group"), "_kind": "opening"})
			rows = _summary_rows(ctx, item, fig, _Figures(item, prev_outside))
			for row in rows:
				row["company"] = _("Group")
			data += rows
			margin_total += flt(fig.margin)
			totals["purchase"] += fig.bought_amount
			totals["sale"] += fig.sold_amount

	if len(keys) > 1 or multi:
		data.append({"particulars": _("Total, all items"), "_kind": "day"})
		if ctx.with_purchases:
			data.append({"particulars": _("Purchase"), "_kind": "grand", "amount": flt(totals["purchase"], 2)})
		if ctx.with_sales:
			data.append({"particulars": _("Sales"), "_kind": "grand", "amount": flt(totals["sale"], 2)})
		if ctx.with_sales and ctx.with_purchases:
			data.append({"particulars": _("Margin"), "_kind": "margin", "amount": flt(margin_total, 2)})

	columns = [
		_col("particulars", _("Particulars"), "Data", 240),
		_col("company", _("Company"), "Data", 70),
		_col("qty", _("Quantity"), width=120, precision=3),
		_col("unit", _("Unit"), "Data", 55),
		_col("rate", _("Rate"), width=110, precision=2),
		_col("amount", _("Amount"), width=150, precision=2),
		_col("prev", _("Qty, {0}").format(prev_label), width=140, precision=3),
		_col("change", _("Change %"), "Percent", 90),
	]
	if any("closing" in row for row in data):
		columns.append(_col("closing", _("Closing Stock"), width=115, precision=3))
	if any(row.get("entered_to") for row in data):
		columns.append(_col("entered_to", _("Purchases Entered To"), "Data", 140))
	return columns, data


def _branch_names(names):
	if not names:
		return {}
	return dict(frappe.get_all("Branch", filters={"name": ("in", list(names))}, fields=["name", "branch"], as_list=True))


# ----------------------------------------------------------- message, totals


def _message(ctx, lines, items, balances):
	"""What a reader must know before trusting the figures, in plain words."""
	notes = []
	period = _in_period(ctx, lines)
	if ctx.two_years:
		notes.append(_("The period covers two fiscal years, so no balance is shown. Choose dates within one year, or set Count Stock From."))
	elif not ctx.has_balance:
		notes.append(_("A filter is on, so only some movements are listed and no balance is shown. Clear Show, Branch, Customer and Supplier to see the balance."))
	no_opening, lags = [], []
	for (company, code), balance in balances.items():
		item = items[code]
		if item.item_name != GAS_ITEM_NAME:
			continue
		tag = _tag(ctx, item, company)
		if _opening_known(ctx, balance):
			notes.append(_("{0}: balance follows the stock count of {1}.").format(tag, _miti(balance.counted)))
		else:
			no_opening.append(tag)
		lag = _purchase_lag(lines, company, code)
		if lag:
			last_sale = max(l.posting_date for l in lines if l.company == company and l.item_code == code and l.side == "sale")
			lags.append(_("{0}: purchases entered to {1}, sales to {2}").format(tag, lag, _miti(last_sale)))

	if lags:
		# first, before anything else: it changes how every figure reads
		notes.insert(0, _(
			"<b>Purchases are not entered as far as sales.</b> {0}. Bought, Purchase Amount and the stock are "
			"short until they are; margin uses the average purchase price, so it is not."
		).format("; ".join(lags)))
	if len(ctx.companies) > 1 and any(l.within for l in period):
		notes.append(_("Sales between the chosen companies are left out of the group lines and the cards: the same gas would count twice."))
	if no_opening:
		notes.append(_(
			"{0}: no opening stock is entered, so the balance starts from 0 on {1}. Enter the stock of that day as a "
			"Stock Reconciliation (Opening Stock) and the balance corrects itself."
		).format(", ".join(no_opening), _miti(ctx.count_from)))

	seen = lines if ctx.has_balance else period
	wrong = defaultdict(lambda: [0, 0.0, 0.0])
	odd = []
	for line in seen:
		if line.odd_price:
			odd.append(line)
		if line.wrong_factor:
			entry = wrong[(line.company, line.uom, flt(line.conversion_factor))]
			entry[0] += 1
			entry[1] += line.stock
			entry[2] += line.booked
	if wrong:
		count = sum(w[0] for w in wrong.values())
		real, booked = sum(w[1] for w in wrong.values()), sum(w[2] for w in wrong.values())
		kinds = sorted({"{0} = {1} kg".format(uom, fmt_money(factor, 1)) for _c, uom, factor in wrong})
		notes.append(_("{0} lines were billed with a wrong conversion ({1}). This report uses the real size: {2} {4}, where the Stock Ledger has {3} {4}.").format(
			count, ", ".join(kinds), fmt_money(_weight(ctx, real), ctx.weight_precision),
			fmt_money(_weight(ctx, booked), ctx.weight_precision), ctx.weight_unit))
	if odd:
		sample = ", ".join(
			"{0} ({1} {2})".format(voucher_link(l.voucher_type, l.voucher_no), flt(l.qty, 2), frappe.utils.escape_html(l.uom or ""))
			for l in odd[:5]
		)
		notes.append(_("{0} lines have a price per kg that cannot be gas, so their UOM or quantity looks wrong and the weight here is wrong with it: {1}{2}").format(
			len(odd), sample, " …" if len(odd) > 5 else ""))
	return "<br>".join(notes) or None


def _chart(ctx, lines, items):
	"""Gas bought and sold per day -- on Day Total only, where the table is
	a list of days; elsewhere it would push the table down the page."""
	if ctx.view != VIEW_DAY:
		return None
	days = OrderedDict()
	for line in _in_period(ctx, lines):
		if items[line.item_code].item_name == GAS_ITEM_NAME and items[line.item_code].is_weight:
			day = days.setdefault(line.posting_date, {"purchase": 0.0, "sale": 0.0})
			day[line.side] += line.stock
	if len(days) < 2:
		return None
	datasets = []
	for side, label, shown in (("purchase", _("Purchase ({0})").format(ctx.weight_unit), ctx.with_purchases), ("sale", _("Sales ({0})").format(ctx.weight_unit), ctx.with_sales)):
		if shown:
			datasets.append({"name": label, "values": [_weight(ctx, d[side]) for d in days.values()]})
	# the BS day alone, unless few enough days to have room for the whole miti
	labels = [_miti(d) if len(days) <= 10 else _miti(d)[8:] for d in days]
	return {
		"data": {"labels": labels, "datasets": datasets},
		"type": "bar",
		"colors": ["#2e7d32", "#1565c0"] if len(datasets) == 2 else None,
		"height": 220,
	}


def _cards(ctx, lines, items, balances):
	"""Gas first, as a reader asks: sold, bought, margin, cylinders, stock. With
	several companies, sales between them are left out."""
	multi = len(ctx.companies) > 1
	period = [l for l in _in_period(ctx, lines) if not (multi and l.within)]
	is_gas = lambda l: items[l.item_code].item_name == GAS_ITEM_NAME and items[l.item_code].is_weight
	gas = [l for l in period if is_gas(l)]
	number = lambda kg: fmt_money(_weight(ctx, kg), ctx.weight_precision)
	sold = sum(l.stock for l in gas if l.side == "sale")
	bought = sum(l.stock for l in gas if l.side == "purchase")
	amount = lambda side: flt(sum(l.amount for l in period if l.side == side), 2)
	outside = _(" (outside the group)") if multi else ""
	cards = []
	if ctx.with_sales:
		cards += [
			{"label": _("Gas Sold ({0}){1}").format(ctx.weight_unit, outside), "value": number(sold), "datatype": "Data", "indicator": "Blue"},
			{"label": _("Sales Amount{0}").format(outside), "value": amount("sale"), "datatype": "Currency", "indicator": "Blue"},
		]
	lag = None
	if ctx.with_purchases:
		lags = [_purchase_lag(lines, c, code) for c, code in {(l.company, l.item_code) for l in lines if is_gas(l)}]
		lags = [x for x in lags if x]
		lag = min(lags) if lags else None
		cards += [
			{"label": _("Gas Bought ({0}){1}").format(ctx.weight_unit, outside), "value": number(bought), "datatype": "Data", "indicator": "Orange" if lag else "Green"},
			{"label": _("Purchase Amount{0}").format(outside), "value": amount("purchase"), "datatype": "Currency", "indicator": "Orange" if lag else "Green"},
		]
	if ctx.with_sales and ctx.with_purchases and gas:
		rate = max((b.at(ctx.to_date).rate for (_c, code), b in balances.items() if items[code].item_name == GAS_ITEM_NAME), default=0.0)
		fig = _Figures(items[gas[0].item_code], gas, rate)
		if fig.margin is not None:
			cards += [
				{"label": _("Gas Gross Margin"), "value": flt(fig.margin, 2), "datatype": "Currency", "indicator": "Green" if fig.margin > 0 else "Red"},
				{"label": _("Margin per {0}").format(ctx.weight_unit), "value": fmt_money(fig.margin_rate * ctx.weight_factor, 0 if ctx.weight_unit == "MT" else 2), "datatype": "Data", "indicator": "Green" if fig.margin > 0 else "Red"},
			]
	if ctx.with_sales:
		cylinders = sum(l.qty for l in gas if l.side == "sale" and abs((uom_kg(l.uom) or 0) - DOMESTIC_CYLINDER_KG) < EPS)
		cards.append({"label": _("14.2 kg Cylinders Sold"), "value": fmt_money(cylinders, 0), "datatype": "Data", "indicator": "Blue"})
	gas_balances = [b for (_c, code), b in balances.items() if items[code].item_name == GAS_ITEM_NAME]
	if gas_balances:
		if all(_opening_known(ctx, b) for b in gas_balances):
			total = sum(b.at(ctx.to_date).closing for b in gas_balances)
			cards.append({"label": _("Gas Stock ({0})").format(ctx.weight_unit), "value": number(total), "datatype": "Data", "indicator": "Red" if total < -EPS else "Green"})
		else:
			cards.append({"label": _("Gas Stock"), "value": _("Not known: no opening stock"), "datatype": "Data", "indicator": "Grey"})
	if lag:
		cards.append({"label": _("Purchases Entered Only To"), "value": lag, "datatype": "Data", "indicator": "Red"})
	return cards
