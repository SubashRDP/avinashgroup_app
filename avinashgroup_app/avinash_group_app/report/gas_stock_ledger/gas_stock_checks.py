# Copyright (c) 2026, Raindrop and contributors
# For license information, please see license.txt

"""Data Check: is what the Gas Stock Ledger adds up actually right?

Called by gas_stock_ledger (the Data Check view, and the one-line count under
every Ledger). A stock ledger adds what it is given: 66 NGI lines of "1 MT"
booked as 14.2 kg and GEPL receipts weighing 70 times too much look like any
other row. Each check lists the vouchers a person should open, with what they
would change, and says so when it finds nothing -- a silent check reads as a
check that was not made.

Deliberately narrow: it never says which side of a mismatch is right (the UOM or
the weight), never corrects a figure, and writes nothing.
"""

from statistics import median

import frappe
from frappe import _
from frappe.utils import date_diff, flt

from avinashgroup_app.avinash_group_app.report.gas_stock_ledger import gas_stock_pool as pool

# A receipt costing over twice, or under half, the item's usual (median) cost.
# LPG moved between Rs 90 and Rs 125 / kg in 2025-26, so a real price stays inside.
COST_BAND = 2.0
# Days sales may run past the last purchase before it looks like missing purchases.
PURCHASE_GAP_DAYS = 7
# Rows listed per check; the count in its heading is always the full one.
MAX_ROWS = 500
# Lines listed under each kind of weight mismatch.
MAX_ROWS_PER_KIND = 50
QTY_TOLERANCE = pool.QTY_TOLERANCE

FIX, LOOK, INFO, OK = "fix", "look", "info", "ok"

DRAFT_TABLES = (
	("Sales Invoice", "Sales Invoice Item", "posting_date"),
	("Delivery Note", "Delivery Note Item", "posting_date"),
	("Purchase Invoice", "Purchase Invoice Item", "posting_date"),
	("Purchase Receipt", "Purchase Receipt Item", "posting_date"),
)


def run(ctx, sections, moves, drafts=True):
	"""[check], each {title, level, rows, count, note}; rows carry the movement.

	`moves` is what the filters leave. Checks of the stock itself are skipped
	when a filter hides movements: a part of the stock has no balance to check.
	"""
	checks = []
	if not ctx.row_filtered:
		checks += [_arithmetic(sections), _system(sections), _negative(ctx, sections), _gap(ctx, moves)]
	checks += [_weights(ctx, moves), _costs(sections, moves), _duplicates(moves), _refinery(moves)]
	if drafts:
		checks.append(_drafts(ctx))
	checks.append(_zero_cost(moves))
	return checks


def open_count(checks):
	return sum(c.count for c in checks if c.level in (FIX, LOOK))


def _check(title, level, rows, note="", passed=""):
	return frappe._dict(
		title=title,
		level=level if rows else OK,
		rows=rows[:MAX_ROWS],
		count=len(rows),
		hidden=max(0, len(rows) - MAX_ROWS),
		note=note if rows else passed,
	)


def _row(detail, move=None, diff=None, warehouse=None, date=None):
	return frappe._dict(detail=detail, move=move, diff=diff, warehouse=warehouse, date=date)


def _kg(value):
	return "{0:,.3f}".format(flt(value, 3)).rstrip("0").rstrip(".")


def _arithmetic(sections):
	rows = []
	for section in sections.values():
		qty = section.opening.qty + sum(m.qty for m in section.movements) - section.closing.qty
		value = (
			section.opening.value
			+ sum(m.value + m.repriced for m in section.movements)
			- section.closing.value
		)
		if abs(qty) > QTY_TOLERANCE:
			rows.append(_row(_("Quantity does not add up"), diff=qty, warehouse=section.key))
		if abs(value) > 1:
			rows.append(_row(_("Value does not add up, by {0}").format(_kg(value)), warehouse=section.key))
	return _check(
		_("Opening + movements = closing"), FIX, rows,
		passed=_("Quantity and value both add up."),
	)


def _system(sections):
	rows = []
	for section in sections.values():
		for wh, position in section.positions.items():
			diff = position.closing - position.system
			if abs(diff) > QTY_TOLERANCE:
				date, voucher_type, voucher_no = position.broke_at or (None, None, None)
				move = frappe._dict(
					voucher_type=voucher_type, voucher_no=voucher_no, number=voucher_no, posting_date=date, party=""
				) if voucher_no else None
				rows.append(_row(
					_("Entries add up to {0} kg, ERPNext says {1} kg; first differs at this voucher").format(
						_kg(position.closing), _kg(position.system)),
					move=move, diff=diff, warehouse=wh,
				))
	return _check(
		_("Agrees with ERPNext's own balance"), FIX, rows,
		note=_("The stock ledger needs a repost (Repost Item Valuation)."),
		passed=_("Every warehouse agrees."),
	)


def _negative(ctx, sections):
	rows = []
	for section in sections.values():
		low, since = pool.lowest(section)
		if low < -QTY_TOLERANCE:
			rows.append(_row(
				_("Lowest {0} kg; below zero {1}").format(
					_kg(low), _("since before this period") if not since else _("from this date")),
				diff=low, warehouse=section.key or _("All warehouses, as one stock"), date=since,
			))
	return _check(
		_("Stock never below zero"), LOOK, rows,
		note=_("More gas went out than the system has coming in. Values are provisional until purchases or "
			"the opening stock are complete."),
		passed=_("Stock stayed at or above zero."),
	)


def _gap(ctx, moves):
	bought = max((m.posting_date for m in moves if m.category == "purchase"), default=None)
	sold = max((m.posting_date for m in moves if m.category == "sale"), default=None)
	rows = []
	if sold and not bought:
		rows.append(_row(_("Sales but no purchase in the period"), date=sold))
	elif sold and date_diff(sold, bought) > PURCHASE_GAP_DAYS:
		rows.append(_row(
			_("Sales run {0} days past the last purchase").format(date_diff(sold, bought)), date=bought))
	return _check(
		_("Purchases keep up with sales"), LOOK, rows,
		note=_("Purchases may not be entered yet."), passed=_("No gap over {0} days.").format(PURCHASE_GAP_DAYS),
	)


def _weights(ctx, moves):
	rows, effect = [], 0.0
	for move in moves:
		for bad in move.weight_issues:
			signed = (bad.named - bad.booked) * (1 if move.qty > 0 else -1)
			effect += signed
			rows.append(_row(
				_("{0} × {1} booked as {2} kg; by its UOM name {3} kg").format(
					_kg(bad.qty), bad.uom, _kg(bad.booked), _kg(bad.named)),
				move=move, diff=signed,
			))
			rows[-1].kind = (bad.uom, flt(bad.booked / bad.qty, 3) if bad.qty else 0.0)
	# one line per kind of mismatch first: GEPL's "7.1 KG" = 7 kg alone is thousands
	# of lines, and is one thing to fix on the item
	kinds = {}
	for row in rows:
		kinds.setdefault(row.kind, []).append(row)
	ordered = []
	for kind, group in sorted(kinds.items(), key=lambda kv: -abs(sum(r.diff for r in kv[1]))):
		uom, each = kind
		ordered.append(_row(
			_("{0} booked as {1} kg each: {2} line(s)").format(uom, _kg(each), len(group)),
			diff=sum(r.diff for r in group),
		))
		ordered[-1].group = 1
		ordered += sorted(group, key=lambda r: -abs(r.diff))[:MAX_ROWS_PER_KIND]
	check = _check(
		_("Weight agrees with the UOM"), FIX, ordered,
		note=_("Either the UOM or the weight is wrong on these lines; open the voucher to see which. If the "
			"UOM names are right, stock changes by {0} kg.").format(_kg(effect)),
		passed=_("Every line weighs what its UOM says."),
	)
	check.count = len(rows)
	check.hidden = sum(max(0, len(group) - MAX_ROWS_PER_KIND) for group in kinds.values())
	return check


def _costs(sections, moves):
	rates = sorted(r for s in sections.values() for r in s.receipt_rates if r > 0)
	usual = median(rates) if rates else 0.0
	rows = []
	for move in moves:
		if move.category != "purchase":
			continue
		rate = move.booked_value / move.booked_qty if move.booked_qty > pool.EPS else 0.0
		if not rate:
			rows.append(_row(_("Purchase has no cost"), move=move))
		elif usual and not usual / COST_BAND <= rate <= usual * COST_BAND:
			rows.append(_row(
				_("Rs {0} a kg; usually about Rs {1}").format(_kg(flt(rate, 2)), _kg(flt(usual, 2))), move=move))
	return _check(
		_("Purchase cost is normal"), FIX, rows,
		note=_("A cost far out of line usually means the weight or UOM is wrong."),
		passed=_("Every purchase is near Rs {0} a kg.").format(_kg(flt(usual, 2))) if usual else _("No purchases."),
	)


def _duplicates(moves):
	seen = {}
	for move in moves:
		if move.category == "purchase" and move.pdo:
			seen.setdefault((move.pdo.strip().lower(), move.refinery), []).append(move)
	rows = [
		_row(_("PDO {0} is on {1} purchases").format(move.pdo, len(group)), move=move, diff=move.qty)
		for group in seen.values() if len(group) > 1 for move in group
	]
	return _check(
		_("No PDO entered twice"), LOOK, rows,
		note=_("The same PDO and refinery on more than one purchase; check the load was not entered twice."),
		passed=_("No PDO repeats in the period."),
	)


def _refinery(moves):
	# gas bought from a sister company or another bottler has no refinery to name:
	# only a supplier that names one on other loads is asked for it
	bought = [m for m in moves if m.category == "purchase"]
	refiners = {m.party_id for m in bought if m.refinery}
	rows = [
		_row(_("Purchase names no refinery"), move=m) for m in bought if not m.refinery and m.party_id in refiners
	]
	return _check(_("Purchases name their refinery"), LOOK, rows, passed=_("All do."))


def _drafts(ctx):
	rows = []
	for doctype, table, date_field in DRAFT_TABLES:
		for name, date, qty in frappe.db.sql(
			"""
			SELECT p.name, p.{date}, SUM(i.stock_qty)
			FROM `tab{doctype}` p JOIN `tab{table}` i ON i.parent = p.name AND i.parenttype = %(doctype)s
			WHERE p.docstatus = 0 AND p.company = %(company)s AND i.item_code = %(item)s
				AND p.{date} BETWEEN %(start)s AND %(end)s
			GROUP BY p.name, p.{date}
			""".format(date=date_field, doctype=doctype, table=table),
			dict(doctype=doctype, company=ctx.company, item=ctx.item.name, start=ctx.from_date, end=ctx.to_date),
		):
			move = frappe._dict(voucher_type=doctype, voucher_no=name, number=name, posting_date=date, party="")
			rows.append(_row(_("Draft {0}, {1} kg, not counted").format(_(doctype), _kg(qty)), move=move))
	return _check(
		_("No drafts left unsubmitted"), LOOK, rows,
		note=_("Drafts do not move stock."), passed=_("No drafts in the period."),
	)


def _zero_cost(moves):
	count = sum(m.stored_zero for m in moves)
	rows = [_row(_("{0} issue entries carry no cost in ERPNext").format(count))] if count else []
	return _check(
		_("Sales carry a cost"), INFO, rows,
		note=_("Known: values here are this report's moving average, so they differ from ERPNext's Stock "
			"Ledger and the GL."),
		passed=_("All do."),
	)
