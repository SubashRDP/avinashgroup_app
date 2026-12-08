"""Gas Estimator (/gas_estimator) for the customer portal.

The customer fills rows like a child table: Item and UOM. A new row starts on
LP Gas, 14.2 KG. On Calculate each row shows how many of that item/UOM the
full available credit buys: credit / rate incl. VAT, to 2 decimals. Rows are separate answers, for comparing sizes. The page does the row
maths; the server only sends the credit and the prices.

  * Credit left comes from get_credit_snapshot (place_order.py), the same figure
    /me prints as "Available credit limit". An advance-only account (limit 1)
    uses its leftover advance instead.
  * The rate is today's selling Item Price on the customer's default price list:
    Valid From on or before today, Valid Upto empty or on/after today, newest
    Valid From wins. A size with no own price is priced from the stock-UOM
    (per Kg) price x the size's conversion factor.
  * VAT is added to the rate before dividing, because the invoice adds it too.

This page only reads data. Nothing here changes Place Order.
"""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from avinashgroup_app.templates.pages.place_order import LP_GAS_ITEM_NAME, get_credit_snapshot

no_cache = 1

# Nepal VAT. The Sales Taxes and Charges Templates are not marked default and
# carry the VAT row twice, so the rate is kept here instead of read from them.
VAT_RATE = 13.0

# The size a new row starts on, when the item is sold in it.
DEFAULT_UOM = "14.2 KG"


def _portal_customers():
	"""Customers linked to this login through the Portal User table."""
	return frappe.db.sql(
		"""
		SELECT c.name, c.customer_name, IFNULL(c.custom_company, '') AS company
		FROM `tabPortal User` pu
		INNER JOIN `tabCustomer` c ON c.name = pu.parent
		WHERE pu.user = %s
		  AND pu.parenttype = 'Customer'
		  AND c.disabled = 0
		ORDER BY c.customer_name, c.name
		""",
		frappe.session.user,
		as_dict=True,
	)


def _todays_prices(item_code, price_list, today):
	"""{uom: rate} of the selling prices valid today, one per UOM.

	Rows are read newest Valid From first, so the first row seen for a UOM is
	the one in force today."""
	rows = frappe.db.sql(
		"""
		SELECT IFNULL(uom, '') AS uom, price_list_rate
		FROM `tabItem Price`
		WHERE item_code = %(item)s AND price_list = %(pl)s AND selling = 1
		  AND IFNULL(price_list_rate, 0) > 0
		  AND (valid_from IS NULL OR valid_from <= %(today)s)
		  AND (valid_upto IS NULL OR valid_upto >= %(today)s)
		ORDER BY valid_from DESC, modified DESC
		""",
		{"item": item_code, "pl": price_list, "today": today},
		as_dict=True,
	)
	prices = {}
	for row in rows:
		if row.uom not in prices:
			prices[row.uom] = flt(row.price_list_rate)
	return prices


def _size_rates(item_code, price_list, today):
	"""Each size of the item that has a price today, smallest first:
	[{uom, rate, vat, rate_with_vat}]."""
	stock_uom = frappe.db.get_value("Item", item_code, "stock_uom")
	sizes = frappe.db.sql(
		"""
		SELECT uom, conversion_factor
		FROM `tabUOM Conversion Detail`
		WHERE parenttype = 'Item' AND parent = %(item)s
		ORDER BY conversion_factor
		""",
		{"item": item_code},
		as_dict=True,
	)
	if stock_uom and stock_uom not in [s.uom for s in sizes]:
		sizes.insert(0, frappe._dict(uom=stock_uom, conversion_factor=1))
	prices = _todays_prices(item_code, price_list, today)
	# a price in the stock UOM (or with no UOM) prices every size
	per_stock_uom = prices.get(stock_uom) or prices.get("")

	result = []
	for size in sizes:
		rate = prices.get(size.uom)
		if not rate and per_stock_uom:
			rate = flt(per_stock_uom * flt(size.conversion_factor), 2)
		if not rate:
			continue
		vat = flt(rate * VAT_RATE / 100, 2)
		result.append({
			"uom": size.uom,
			"rate": flt(rate, 2),
			"vat": vat,
			"rate_with_vat": flt(flt(rate, 2) + vat, 2),
		})
	return result


def _priced_items(company, price_list, today):
	"""Stock items of the customer's company that have a selling price valid
	today on their price list. LP Gas first, then by name:
	[{item_code, item_name, default_uom, sizes}]."""
	rows = frappe.db.sql(
		"""
		SELECT DISTINCT i.name, i.item_name, i.sales_uom, i.stock_uom
		FROM `tabItem` i
		INNER JOIN `tabItem Price` ip ON ip.item_code = i.name
		WHERE i.custom_company = %(company)s
		  AND i.disabled = 0 AND i.is_sales_item = 1 AND i.is_stock_item = 1
		  AND ip.price_list = %(pl)s AND ip.selling = 1
		  AND IFNULL(ip.price_list_rate, 0) > 0
		  AND (ip.valid_from IS NULL OR ip.valid_from <= %(today)s)
		  AND (ip.valid_upto IS NULL OR ip.valid_upto >= %(today)s)
		ORDER BY (i.item_name = %(lp_gas)s) DESC, i.item_name
		""",
		{"company": company, "pl": price_list, "today": today, "lp_gas": LP_GAS_ITEM_NAME},
		as_dict=True,
	)

	items = []
	for row in rows:
		sizes = _size_rates(row.name, price_list, today)
		if not sizes:
			continue
		uoms = [s["uom"] for s in sizes]
		# start on 14.2 KG, else the item's sales UOM, else the first priced size
		default_uom = next(
			(u for u in (DEFAULT_UOM, row.sales_uom, row.stock_uom) if u in uoms), uoms[0]
		)
		items.append({
			"item_code": row.name,
			"item_name": row.item_name,
			"default_uom": default_uom,
			"sizes": sizes,
		})
	return items


@frappe.whitelist()
def get_estimate(customer):
	"""Credit left, and the items and sizes the customer can pick, each with
	today's rate and VAT. The page works out the quantities."""
	if frappe.session.user == "Guest":
		frappe.throw(_("You need to be logged in to access this page"), frappe.PermissionError)

	linked = {row.name: row for row in _portal_customers()}
	if customer not in linked:
		frappe.throw(_("Not permitted"), frappe.PermissionError)

	today = nowdate()
	snapshot = get_credit_snapshot(customer) or {}
	data = {
		"today": today,
		"vat_rate": VAT_RATE,
		"currency": snapshot.get("currency") or frappe.db.get_value("Customer", customer, "default_currency") or "",
		"has_limit": bool(snapshot),
		"advance_only": snapshot.get("advance_only") or 0,
		"available": 0.0,
		"items": [],
		"message": "",
	}

	if not snapshot:
		data["message"] = _("No credit limit is set for this account. Please contact the office.")
		return data

	if snapshot.get("advance_only"):
		available = flt(snapshot.get("leftover_advance"))
	elif snapshot.get("remaining") is None:
		# limits on bill count / days only, no amount limit
		data["has_limit"] = False
		data["message"] = _("No credit amount limit is set for this account. Please contact the office.")
		return data
	else:
		available = flt(snapshot.get("remaining"))
	data["available"] = available

	price_list = frappe.db.get_value("Customer", customer, "default_price_list")
	if price_list:
		data["items"] = _priced_items(linked[customer].company, price_list, today)

	if not data["items"]:
		data["message"] = _("No price is valid today for this account. Please contact the office.")
	elif available <= 0 and snapshot.get("advance_only"):
		data["message"] = _("No advance left. This account buys on advance payment only.")
	elif available <= 0:
		data["message"] = _("No credit left. Please clear your dues to buy more gas.")
	return data


def get_context(context):
	context.no_cache = 1
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login"
		raise frappe.Redirect

	customers = _portal_customers()
	seen = {}
	for row in customers:
		seen[row.customer_name] = seen.get(row.customer_name, 0) + 1
	for row in customers:
		abbr = frappe.db.get_value("Company", row.company, "abbr") if row.company else ""
		row.label = f"{row.customer_name} · {abbr}" if seen[row.customer_name] > 1 and abbr else row.customer_name

	context.customers = [{"name": r.name, "label": r.label} for r in customers]
	context.number_format = frappe.db.get_default("number_format") or "#,###.##"
	context.title = _("Gas Estimator")
