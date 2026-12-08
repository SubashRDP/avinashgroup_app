# Copyright (c) 2026, Raindrop and contributors
# For license information, please see license.txt

"""The promises the Gas Stock Ledger makes about its figures.

No database: movements are built in memory, so these hold on any site.

	cd sites && ../env/bin/python -m unittest \
		avinashgroup_app.avinash_group_app.report.gas_stock_ledger.test_gas_stock_ledger
"""

import unittest
from collections import OrderedDict
from datetime import datetime
from unittest.mock import patch

import frappe

from avinashgroup_app.avinash_group_app.report.gas_stock_ledger import gas_stock_checks as checks
from avinashgroup_app.avinash_group_app.report.gas_stock_ledger import gas_stock_ledger as gsl
from avinashgroup_app.avinash_group_app.report.gas_stock_ledger import gas_stock_pool as sp

BUY, SELL = "Gas Purchase / Stock - NGI", "Gas Purchase / Stock (Sales) - NGI"
_clock = [0]


def sle(voucher_type, no, qty, warehouse=None, rate=0.0, svd=None, after=0.0, valuation=0.0, outgoing=0.0, day=1):
	_clock[0] += 1
	if svd is None:
		svd = qty * (rate or outgoing)
	return sp.Sle(
		posting_datetime=datetime(2026, 8, day), creation=_clock[0],
		warehouse=warehouse or (BUY if qty > 0 else SELL), voucher_type=voucher_type, voucher_no=no,
		actual_qty=qty, stock_value_difference=svd, qty_after_transaction=after, valuation_rate=valuation,
		incoming_rate=rate, outgoing_rate=outgoing, voucher_detail_no=None,
	)


def buy(no, qty, rate, **kw):
	return sle("Purchase Receipt", no, qty, rate=rate, **kw)


def sell(no, qty, **kw):
	return sle("Sales Invoice", no, -qty, **kw)


def section_of(sles, pool=None):
	return sp._section("", pool or sp.Pool(), [], sles)


class TestPool(unittest.TestCase):
	def assertAddsUp(self, section):
		self.assertAlmostEqual(section.opening.qty + sum(m.qty for m in section.movements), section.closing.qty, 6)
		self.assertAlmostEqual(
			section.opening.value + sum(m.value + m.repriced for m in section.movements), section.closing.value, 4
		)
		self.assertAlmostEqual(section.closing.value, section.closing.qty * section.closing.rate, 4)
		self.assertAlmostEqual(sum(p.closing for p in section.positions.values()), section.closing.qty, 6)

	def test_sale_at_zero_cost_moves_at_the_average(self):
		section = section_of([buy("P1", 100, 100), buy("P2", 100, 120), sell("S1", 50)])
		self.assertAlmostEqual(section.movements[-1].value, -50 * 110)
		self.assertAddsUp(section)

	def test_value_adds_up_below_zero_and_across_zero(self):
		section = section_of([
			buy("P1", 10, 100), sell("S1", 60), buy("P2", 20, 120), buy("P3", 200, 90), sell("S2", 170), buy("P4", 5, 130),
		])
		self.assertTrue(any(abs(m.repriced) > 1 for m in section.movements))
		self.assertAddsUp(section)

	def test_closing_is_the_next_opening_for_a_many_line_receipt_into_negative_stock(self):
		# NGI-GRN-83/84-00481-2: lines at slightly different rates
		sles = [sell("S1", 1000), buy("P1", 71, 117.30), buy("P1", 71, 117.30), buy("P1", 63.9, 117.3015)]
		one = section_of(sles)
		pool = sp.Pool()
		before = sp._apply_vouchers(sp._vouchers(sles, pool), pool)
		two = sp._section("", pool, before, [])
		self.assertAlmostEqual(one.closing.value, two.opening.value, 6)
		self.assertAlmostEqual(one.closing.rate, two.opening.rate, 9)

	def test_receipt_costs_its_own_rate_not_the_revaluation_booked_with_it(self):
		# GEPL-PI-83/84-02146: 80 kg carrying Rs 220 crore of stock value difference
		section = section_of([buy("P1", 1000, 120), buy("P2", 80, 124.95, svd=2205177708.2)])
		self.assertAlmostEqual(section.movements[-1].value, 80 * 124.95)

	def test_purchase_return_leaves_at_its_own_rate(self):
		section = section_of([
			buy("P1", 100, 100), buy("P2", 100, 120), sle("Purchase Receipt", "R1", -50, BUY, outgoing=120),
		])
		self.assertEqual(section.movements[-1].category, "purchase_return")
		self.assertAlmostEqual(section.movements[-1].value, -6000)
		self.assertAddsUp(section)

	def test_reconciliation_sets_the_warehouse(self):
		up = sle("Stock Reconciliation", "R1", 0.0, BUY, svd=0, after=150, valuation=110)
		down = sle("Stock Reconciliation", "R2", 0.0, BUY, svd=-9999, after=40)
		section = section_of([buy("P1", 100, 100), up, down])
		self.assertEqual([m.qty for m in section.movements], [100, 50, -110])
		self.assertAddsUp(section)

	def test_transfer_inside_the_pool_is_not_listed_but_moves_the_warehouses(self):
		section = section_of([
			buy("P1", 100, 100),
			sle("Stock Entry", "T1", -30, BUY, outgoing=100), sle("Stock Entry", "T1", 30, SELL, rate=100),
		])
		self.assertEqual(len(section.movements), 1)
		self.assertEqual(section.positions[BUY].closing, 70)
		self.assertEqual(section.positions[SELL].closing, 30)
		self.assertAddsUp(section)

	def test_disagreement_with_erpnext_names_its_first_voucher(self):
		section = section_of([buy("P1", 100, 100, after=100), buy("P2", 100, 100, after=250), buy("P3", 1, 100, after=251)])
		self.assertEqual(section.positions[BUY].broke_at[2], "P2")
		self.assertEqual(checks._system({"": section}).count, 1)


def ctx(**kw):
	base = dict(
		unit="MT", factor=1000.0, precision=4, headline=3, weight_item=True, item=frappe._dict(name="G", item_name="LP Gas", stock_uom="Kg"),
		row_filtered=False, category_filter=None, show_value=1, show_cylinders=1, show_narration=0, by_warehouse=False,
		group_by="Item", view=gsl.VIEW_LEDGER, sizes={}, checks=[], customer=None, supplier=None, branch=None, refinery=None,
	)
	base.update(kw)
	return frappe._dict(base)


def described(section, context):
	"""Give movements what _enrich would, without its queries."""
	for move in section.movements:
		move.update(
			party="P", party_id="P", number=move.voucher_no, narration="", cylinders={}, size_kg={}, remarks=[],
			weight_issues=[], refinery="", reference="", vehicle="", warehouse="", pdo="", branch=None, txn=None, visible=True,
		)
	return OrderedDict([("", section)])


def plain_flt(value, precision=None):
	"""frappe's flt reads the site's rounding method and, without a site, returns 0."""
	value = float(value or 0)
	return value if precision is None else round(value, precision)


@patch.object(gsl, "flt", plain_flt)
@patch.object(checks, "flt", plain_flt)
@patch.object(gsl, "_", lambda text: text)
@patch.object(checks, "_", lambda text: text)
@patch.object(frappe, "format", lambda value, *args: str(value))
@patch.object(gsl, "_miti", lambda date: str(date))
class TestViews(unittest.TestCase):
	def test_fourteen_kilo_sales_add_up_and_keep_their_rate(self):
		context = ctx(view=gsl.VIEW_STOCK_BOOK)
		sections = described(section_of([buy("P0", 5000, 117.3)] + [sell("S%d" % i, 14.2) for i in range(37)]), context)
		_columns, data = gsl._stock_book_view(context, sections)
		rows = [r for r in data if r.get("voucher_number", "").startswith("S")]
		total = next(r for r in data if r.get("is_total"))
		self.assertAlmostEqual(sum(r["out_qty"] for r in rows), total["out_qty"], 6)
		for row in rows:
			self.assertAlmostEqual(row["out_rate"], 117300, 2)

	def test_summary_row_is_a_sum_and_an_adjustment_keeps_its_sign(self):
		context = ctx(view=gsl.VIEW_SUMMARY, group_by="Warehouse")
		sections = described(section_of([
			buy("P1", 5000, 100), sell("S1", 1000), sle("Sales Invoice", "S2", 200, SELL),
			sle("Stock Entry", "E1", -700, BUY, outgoing=100),
		]), context)
		_columns, data = gsl._warehouse_view(context, sections)
		for row in data:
			self.assertAlmostEqual(
				row["opening_qty"] + row["purchase"] - row["purchase_return"] - row["sale"] + row["sale_return"] + row["other"],
				row["closing_qty"], 6,
			)
		self.assertAlmostEqual(data[-1]["other"], -0.7)

	def test_ledger_columns_add_up_for_quantity_and_value(self):
		context = ctx()
		sections = described(section_of([
			buy("P1", 10, 100), sell("S1", 60), buy("P2", 20, 120), buy("P3", 200, 90), sell("S2", 14.2),
		]), context)
		_columns, data = gsl._detail_view(context, sections)
		bands = {r["party_name"]: r for r in data if r.get("_band")}
		self.assertAlmostEqual(bands["Opening Balance"]["balance"] + bands["Period Total"]["balance"], bands["Closing Balance"]["balance"], 6)
		self.assertAlmostEqual(
			bands["Opening Balance"]["balance_value"] + bands["Period Total"]["balance_value"]
			+ bands["Stock repriced at the new rate"]["balance_value"],
			bands["Closing Balance"]["balance_value"], 1,
		)
		rows = [r for r in data if r.get("category")]
		self.assertAlmostEqual(sum(r["out_qty"] or 0 for r in rows), bands["Period Total"]["out_qty"], 6)
		# every row stands on its own: none relies on the row above for its date
		self.assertTrue(all(r["date"] and r["miti"] for r in rows))
		self.assertGreater(bands["Period Total"]["in_qty"], 0)

	def test_filtered_report_is_a_running_total_from_zero(self):
		context = ctx(row_filtered=True, category_filter="purchase")
		sections = described(section_of([buy("P1", 100, 100), sell("S1", 60), buy("P2", 50, 110)]), context)
		for move in sections[""].movements:
			move.visible = move.category == "purchase"
		gsl._restate_to_shown(context, sections)
		self.assertEqual([m.balance_qty for m in sections[""].movements], [100, 150])

	def test_customer_and_supplier_together_mean_either(self):
		context = ctx(customer="C", supplier="V")
		move = lambda kind, party: frappe._dict(voucher_type=kind, party_id=party, category="sale")
		self.assertTrue(gsl._visible(context, move("Sales Invoice", "C")))
		self.assertTrue(gsl._visible(context, move("Purchase Receipt", "V")))
		self.assertFalse(gsl._visible(context, move("Purchase Receipt", "C")))

	def test_old_view_names_still_open(self):
		self.assertEqual(gsl._view_and_group(frappe._dict(view="Monthly Summary (BS)")), ("Summary", "Month"))
		self.assertEqual(gsl._view_and_group(frappe._dict(view="Detail", group_by="Party")), ("Ledger", "Party"))
		self.assertEqual(gsl._view_and_group(frappe._dict(view="Summary", group_by="Item")), ("Summary", "Month"))

	def test_wrong_weight_is_flagged_and_never_corrected(self):
		context = ctx()
		move = frappe._dict(qty=-286.272, cylinders={}, size_kg={}, remarks=[], weight_issues=[])
		line = frappe._dict(uom="1 MT", qty=20.16, conversion_factor=14.2, stock_qty=286.272)
		gsl._count_cylinders(context, move, line)
		self.assertEqual(move.qty, -286.272)
		self.assertEqual(gsl._txn_qty(move, [line]), (20.16, "1 MT"))
		check = checks._weights(context, [move])
		self.assertEqual((check.level, check.count), (checks.FIX, 1))
		self.assertAlmostEqual(check.rows[0].diff, -19873.728, 3)

	def test_checks_flag_cost_and_duplicate_pdo(self):
		section = section_of([buy("P1", 100, 100), buy("P2", 100, 102), buy("P3", 100, 98), buy("P4", 1, 117300)])
		sections = described(section, ctx())
		for move in section.movements[:2]:
			move.pdo = "2030"
		self.assertEqual([r.move.voucher_no for r in checks._costs(sections, section.movements).rows], ["P4"])
		self.assertEqual(checks._duplicates(section.movements).count, 2)


if __name__ == "__main__":
	unittest.main()
