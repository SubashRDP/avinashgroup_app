# Copyright (c) 2026, Raindrop and contributors
# For license information, please see license.txt

"""The one calculation behind every Gas Stock Ledger figure: quantity and value.

Called by gas_stock_ledger.execute and the print; nothing else.

What was broken before this module (measured on demo-nggroup, 2026-12-01):

* **The opening and the period were worked out differently** -- the opening SLE
  by SLE, the period voucher by voucher -- so a four-line GRN landing in negative
  stock left two different rates and NGI's Ashwin closing was Rs 12.19 lakh off
  its Kartik opening. Both now go through `_apply_vouchers`.
* **Value moved without a row saying so.** Stock at or below zero is carried at
  the latest purchase rate, so a purchase reprices all of it; the old code did
  that silently and opening + movements missed closing by Rs 173 crore in one
  NGI month. `Pool.apply` now returns that change as `repriced`.
* **stock_value_difference is not the cost of a receipt.** ERPNext revalues the
  whole warehouse in it when a receipt meets stock it had carried at another
  rate: 80 kg on GEPL-PI-83/84-02146 carries Rs 220 crore. incoming_rate is the
  receipt's own cost, and equals stock_value_difference on every receipt that
  did not revalue anything (145 of 5,482 purchase rows differ).

Invariants (test_gas_stock_ledger.py holds them):
  closing qty   = opening qty   + sum(movement qty)
  closing value = opening value + sum(movement value) + sum(movement repriced)
  pool value    = pool qty * pool rate, always
  closing of one period = opening of the next

What this does NOT do: correct booked data. A wrong weight or cost is taken as
booked and reported by gas_stock_checks.

Landmine: SLE's only useful index is (item_code, warehouse, posting_datetime).
Filter on posting_date, or leave the warehouse out, and the opening scan goes
from ~1s to ~12s on NGI.
"""

from collections import OrderedDict, namedtuple

import frappe
from frappe.utils import add_days, flt

EPS = 1e-6
# below this a value is rounding, not money (half a paisa)
VALUE_EPS = 0.005
# kg: ERPNext keeps balances to three decimals
QTY_TOLERANCE = 0.01

PURCHASE_VOUCHERS = ("Purchase Invoice", "Purchase Receipt")
SALE_VOUCHERS = ("Sales Invoice", "Delivery Note")


class Pool:
	"""Running quantity, value and moving-average rate of one stock pool, in kg."""

	__slots__ = ("qty", "value", "rate", "by_warehouse", "system_qty", "broke_at")

	def __init__(self):
		self.qty = self.value = self.rate = 0.0
		self.by_warehouse = {}
		# what ERPNext says each warehouse held after its last entry
		self.system_qty = {}
		# the first entry after which that stopped agreeing with the entries
		self.broke_at = {}

	def normalise(self, sle):
		moved = self._normalise(sle)
		if (
			sle.warehouse not in self.broke_at
			and abs(self.by_warehouse[sle.warehouse] - self.system_qty[sle.warehouse]) > QTY_TOLERANCE
		):
			self.broke_at[sle.warehouse] = (sle.posting_datetime.date(), sle.voucher_type, sle.voucher_no)
		return moved

	def _normalise(self, sle):
		"""(qty, booked_qty, booked_value) one SLE moves.

		booked_qty is the part that brings its own cost; the rest moves at the
		running average, which is what values the zero-cost sales.

		A Stock Reconciliation SLE without batches carries actual_qty 0 and *sets*
		the warehouse to qty_after_transaction, so its movement is the difference
		from what that warehouse held. A count-up arrives at its own rate, a
		count-down leaves at the average, a change of rate alone is a revaluation.
		"""
		held = self.by_warehouse.get(sle.warehouse, 0.0)
		qty, booked = flt(sle.actual_qty), flt(sle.stock_value_difference)
		self.system_qty[sle.warehouse] = flt(sle.qty_after_transaction)

		if sle.voucher_type == "Stock Reconciliation" and abs(qty) < EPS:
			qty = flt(sle.qty_after_transaction) - held
			self.by_warehouse[sle.warehouse] = held + qty
			if qty > EPS:
				return qty, qty, qty * flt(sle.valuation_rate)
			if abs(qty) <= EPS:
				return 0.0, 0.0, booked
			return qty, 0.0, 0.0

		self.by_warehouse[sle.warehouse] = held + qty
		if qty > 0:
			if flt(sle.incoming_rate) > 0:
				return qty, qty, qty * flt(sle.incoming_rate)
			if booked > VALUE_EPS:
				return qty, qty, booked
		elif qty < 0:
			if flt(sle.outgoing_rate) > 0 and abs(booked) > VALUE_EPS:
				return qty, qty, qty * flt(sle.outgoing_rate)
			if booked < -VALUE_EPS:
				return qty, qty, booked
		return qty, 0.0, 0.0

	def apply(self, qty, booked_qty, booked_value):
		"""Move `qty` kg, of which `booked_qty` carries `booked_value`.

		Returns (value of the movement, value the rest of the stock changed by
		because its rate did).
		"""
		moved = 0.0
		if abs(booked_qty) > EPS or abs(booked_value) > VALUE_EPS:
			before = self.qty
			self.qty += booked_qty
			self.value += booked_value
			moved += booked_value
			if booked_qty > EPS and before <= EPS:
				# into empty or negative stock a receipt sets the rate
				self.rate = booked_value / booked_qty
			elif self.qty > EPS and self.value > 0:
				self.rate = self.value / self.qty

		rest = qty - booked_qty
		if abs(rest) > EPS:
			value = rest * self.rate
			self.qty += rest
			self.value += value
			moved += value

		at_rate = self.qty * self.rate
		repriced, self.value = at_rate - self.value, at_rate
		return moved, repriced


def sle_conditions(ctx):
	return {
		"item_code": ctx.item.name,
		"warehouses": tuple(ctx.warehouses),
		"start": "{} 00:00:00".format(ctx.from_date),
		"end": "{} 00:00:00".format(add_days(ctx.to_date, 1)),
	}


SLE_FIELDS = (
	"posting_datetime", "creation", "warehouse", "voucher_type", "voucher_no", "actual_qty", "stock_value_difference", "qty_after_transaction",
	"valuation_rate", "incoming_rate", "outgoing_rate", "voucher_detail_no",
)
# a tuple, not a dict: the opening reads every earlier entry (150,221 on NGI)
Sle = namedtuple("Sle", SLE_FIELDS)


def _read(ctx, where, detail=True):
	# Sorted here, not in SQL: with several warehouses the index cannot hand rows
	# back in posting order, and the filesort took 7.5s of a 0.6s query on NGI.
	rows = frappe.db.sql(
		"""
		SELECT {fields}
		FROM `tabStock Ledger Entry`
		WHERE item_code = %(item_code)s AND warehouse IN %(warehouses)s
			AND is_cancelled = 0 AND {where}
		""".format(where=where, fields=", ".join(SLE_FIELDS[:-1]) + (", voucher_detail_no" if detail else ", NULL")),
		sle_conditions(ctx),
	)
	rows = [Sle(*row) for row in rows]
	rows.sort(key=lambda sle: (sle.posting_datetime, sle.creation))
	return rows


def _vouchers(sles, pool):
	"""One dict per voucher, in order of its first entry, not yet valued."""
	vouchers = OrderedDict()
	for sle in sles:
		move = vouchers.get((sle.voucher_type, sle.voucher_no))
		if not move:
			move = vouchers[(sle.voucher_type, sle.voucher_no)] = frappe._dict(
				posting_date=sle.posting_datetime.date(),
				voucher_type=sle.voucher_type,
				voucher_no=sle.voucher_no,
				qty=0.0,
				booked_qty=0.0,
				booked_value=0.0,
				stored_zero=0,
				wh_qty={},
				detail_nos=[],
			)
		qty, booked_qty, booked_value = pool.normalise(sle)
		move.qty += qty
		move.booked_qty += booked_qty
		move.booked_value += booked_value
		move.wh_qty[sle.warehouse] = move.wh_qty.get(sle.warehouse, 0.0) + qty
		if qty < 0 and not booked_qty:
			move.stored_zero += 1
		if sle.voucher_detail_no and sle.voucher_detail_no not in move.detail_nos:
			move.detail_nos.append(sle.voucher_detail_no)
	return list(vouchers.values())


def _apply_vouchers(moves, pool):
	"""Value every voucher against the pool; the opening and the period both come here."""
	for move in moves:
		move.value, move.repriced = pool.apply(move.qty, move.booked_qty, move.booked_value)
		move.rate = pool.rate
		move.category = categorise(move.voucher_type, move.qty)
	return moves


def categorise(voucher_type, qty):
	if voucher_type in PURCHASE_VOUCHERS:
		return "purchase" if qty > 0 else "purchase_return"
	if voucher_type in SALE_VOUCHERS:
		return "sale" if qty < 0 else "sale_return"
	return "other"


def _receipt_rates(moves):
	return [
		m.booked_value / m.booked_qty for m in moves if m.category == "purchase" and m.booked_qty > EPS
	]


def build_sections(ctx, split):
	"""{key: section}: the whole company pool (""), or one per warehouse if `split`.

	A movement is one voucher, so an invoice with a 14.2 KG and a 7.1 KG line is
	one row. A transfer between two pooled warehouses nets to nothing and is not
	listed, but still shows in each warehouse's position.
	"""
	earlier = _read(ctx, "posting_datetime < %(start)s", detail=False)
	period = _read(ctx, "posting_datetime >= %(start)s AND posting_datetime < %(end)s")

	sections = OrderedDict()
	for key in ctx.warehouses if split else [""]:
		pool = Pool()
		mine = (lambda sle: sle.warehouse == key) if split else (lambda sle: True)
		before = _apply_vouchers(_vouchers([s for s in earlier if mine(s)], pool), pool)
		section = _section(key, pool, before, [s for s in period if mine(s)])
		# a warehouse that never held this item is noise, not a zero balance
		if not split or section.movements or abs(section.opening.qty) > EPS:
			sections[key] = section
	return sections


def _section(key, pool, before, sles):
	opening = frappe._dict(qty=pool.qty, value=pool.value, rate=pool.rate)
	positions = {
		wh: frappe._dict(opening=qty, flows={}, closing=qty) for wh, qty in pool.by_warehouse.items()
	}
	moves = _apply_vouchers(_vouchers(sles, pool), pool)

	kept = []
	qty, value = opening.qty, opening.value
	for move in moves:
		for wh, moved in move.wh_qty.items():
			position = positions.setdefault(wh, frappe._dict(opening=0.0, flows={}, closing=0.0))
			position.flows[move.category] = position.flows.get(move.category, 0.0) + moved
			position.closing += moved
		if abs(move.qty) < EPS and abs(move.value) < VALUE_EPS and abs(move.repriced) < VALUE_EPS:
			continue
		qty += move.qty
		value += move.value + move.repriced
		move.balance_qty, move.balance_value = qty, value
		kept.append(move)

	for wh, position in positions.items():
		position.system = pool.system_qty.get(wh, 0.0)
		position.broke_at = pool.broke_at.get(wh)
	return frappe._dict(
		key=key,
		opening=opening,
		closing=frappe._dict(qty=pool.qty, value=pool.value, rate=pool.rate),
		movements=kept,
		positions=positions,
		repriced=sum(m.repriced for m in moves),
		receipt_rates=_receipt_rates(before) + _receipt_rates(moves),
		has_cost=any(m.booked_qty > EPS for m in before) or any(m.booked_qty > EPS for m in moves),
	)


def lowest(section):
	"""(lowest qty, date it first went below zero or None if before the period)."""
	low = min([section.opening.qty] + [m.balance_qty for m in section.movements])
	if section.opening.qty < -EPS:
		return low, None
	first = next((m for m in section.movements if m.balance_qty < -EPS), None)
	return low, first.posting_date if first else None
