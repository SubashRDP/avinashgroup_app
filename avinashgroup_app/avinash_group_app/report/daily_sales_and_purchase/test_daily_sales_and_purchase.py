# Copyright (c) 2026, Raindrop and contributors
# For license information, please see license.txt

"""Group-party matching and margin -- no database needed.

cd sites && ../env/bin/python -m unittest \
  avinashgroup_app.avinash_group_app.report.daily_sales_and_purchase.test_daily_sales_and_purchase
"""

import unittest

import frappe

from avinashgroup_app.avinash_group_app.report.daily_sales_and_purchase.daily_sales_and_purchase import (
	_Figures,
	_norm_name,
	_real_pan,
)


class TestGroupParties(unittest.TestCase):
	def test_party_spellings_match_the_company(self):
		# spellings found on demo-nggroup customers and suppliers
		company = _norm_name("Nepal Gas Udhyog (Narayani) Pvt. Ltd.")
		for party in (
			"Nepal Gas Udyog ( Narayani ) Pvt.Ltd.",
			"Nepal Gas Udhyog Narayani Pvt Ltd",
			"Nepal Gas Udhyog (Narayani) Pvt Ltd",
		):
			self.assertEqual(_norm_name(party), company, party)
		self.assertEqual(_norm_name("Nepal Gas Udhyog Pvt. Ltd (Ven)"), _norm_name("Nepal Gas Udhyog Pvt. Ltd."))
		self.assertEqual(_norm_name("Grihalaxmi Metal Industries"), _norm_name("Grihalaxmi Metal Industries Pvt. Ltd"))

	def test_other_gas_companies_do_not_match(self):
		group = {_norm_name(n) for n in ("Nepal Gas Udhyog Pvt. Ltd.", "Sambriddhi Gas Udhyog Pvt. Ltd.", "Grihalaxmi Metal Industries Pvt. Ltd")}
		for party in ("Nepal LP Gas Udhyog Sangh", "Sambriddhi Traders", "Grihalaxmi Gas Co. Pvt. Ltd. (Frieght)", "Narayani Gas Udhyog Pvt Ltd"):
			self.assertNotIn(_norm_name(party), group, party)

	def test_placeholder_pan_is_not_matched(self):
		self.assertIsNone(_real_pan("999999999"))
		self.assertIsNone(_real_pan(""))
		self.assertEqual(_real_pan(" 300047536 "), "300047536")


def _line(side, stock, amount, group=None):
	return frappe._dict(side=side, stock=stock, amount=amount, group=group)


class TestMargin(unittest.TestCase):
	item = frappe._dict(is_stock_item=1, is_weight=1)

	def test_margin_is_sales_less_same_weight_at_average_purchase_price(self):
		fig = _Figures(self.item, [_line("purchase", 1000, 100000), _line("sale", 500, 60000, "NGG")])
		self.assertAlmostEqual(fig.buy_rate, 100)
		self.assertAlmostEqual(fig.margin, 60000 - 500 * 100)

	def test_no_purchase_uses_last_price_or_gives_no_margin(self):
		self.assertAlmostEqual(_Figures(self.item, [_line("sale", 10, 1200)], 100).margin, 200)
		self.assertIsNone(_Figures(self.item, [_line("sale", 10, 1200)]).margin)
