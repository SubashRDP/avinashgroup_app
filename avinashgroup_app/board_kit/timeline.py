"""Shared server side of the module dashboards (Selling, Buying, Accounting,
Stock, Payroll, HR), built the way the CEO Dashboard is built.

Every module dashboard sends one answer per fiscal-year pick, and the browser
(public/js/board_kit.js) does every click in memory: company picks, the gear
on each time chart (Year / Quarterly / Monthly / Daily), opening a bar, bars
or line or pie. This module holds what every one of those answers starts
with: the timeline (fiscal years, BS months and their AD dates, "data
through"), the companies the user may see, and the cache.

The timeline is the same as the CEO Dashboard's (ceo_dashboard/api.py):
fiscal months from Shrawan, oldest year first, `month_bounds[i]` = AD
[first, last] day of month i. The browser places a day row on it by its AD
date. "Data through" is today, or the last day of the newest picked year when
that year has ended.

Read-only: nothing in this module writes.
"""

import datetime
import hashlib

import frappe
from frappe import _
from frappe.utils import getdate, now, today

from avinashgroup_app.ceo_dashboard import api as ceo_api
from rdp_common_app.utils.bs_boundaries import ad_to_bs, get_bs_month_name

# Fiscal years on the timeline besides the picked ones: one before the
# earliest pick, so every tile's sparkline has 24 months and the Year gear has
# last year beside this one.
YEARS_BEFORE = 1
# Most fiscal years one pick may add together (the CEO Dashboard allows 6).
MAX_PICKED = 6
# A year's figures barely move minute to minute; Refresh reads them again.
CACHE_SECONDS = 1800


def fiscal_year_names():
	"""Every enabled Fiscal Year that has started, newest first (the picker)."""
	return frappe.get_all(
		"Fiscal Year",
		filters={"disabled": 0, "year_start_date": ("<=", today())},
		order_by="year_start_date desc",
		pluck="name",
	)


def timeline(fiscal_years=None):
	"""The picked fiscal years (a comma list, a list, or None for the current
	year) and the timeline around them.

	Returns (years, picked): `years` newest first as dicts with
	name / year_start_date / year_end_date, covering the newest pick back to
	YEARS_BEFORE before the earliest; `picked` = the picked names, oldest first.
	"""
	if isinstance(fiscal_years, str):
		fiscal_years = [f.strip() for f in fiscal_years.split(",") if f.strip()]
	names = fiscal_year_names()
	picked = [f for f in (fiscal_years or []) if f in names][:MAX_PICKED]
	if not picked:
		cur = frappe.db.get_value(
			"Fiscal Year",
			{"year_start_date": ("<=", today()), "year_end_date": (">=", today()), "disabled": 0},
			"name",
		)
		if not cur:
			frappe.throw(_("No Fiscal Year covers today."))
		picked = [cur]
	picked.sort(key=lambda f: names.index(f), reverse=True)  # oldest first
	newest = picked[-1]
	span = names.index(picked[0]) - names.index(newest) + 1  # newest .. earliest pick
	years = [frappe.db.get_value("Fiscal Year", newest, ["name", "year_start_date", "year_end_date"], as_dict=True)]
	for _i in range(span - 1 + YEARS_BEFORE):
		years.extend(_one_before(years[-1]))
	return years, picked


def _one_before(year):
	start = getdate(year.year_start_date)
	prev = frappe.db.get_value(
		"Fiscal Year",
		{"year_end_date": start - datetime.timedelta(days=1)},
		["name", "year_start_date", "year_end_date"],
		as_dict=True,
	)
	# A year with no Fiscal Year row gets the dates a year earlier, so it reads
	# as empty rather than as an error (same rule as the CEO Dashboard).
	return [prev or frappe._dict(name=None, year_start_date=start.replace(year=start.year - 1), year_end_date=start - datetime.timedelta(days=1))]


def data_through(years):
	"""Today, or the last day of the newest year on the timeline once it has ended."""
	return min(getdate(today()), getdate(years[0].year_end_date))


def date_ranges(years, picked, through):
	"""AD (first, last) of every picked year, cut at `through`."""
	out = []
	for y in years:
		if y.name in picked:
			out.append((getdate(y.year_start_date), min(getdate(y.year_end_date), through)))
	return out


def span(years, through):
	"""AD (first, last) of the whole timeline, cut at `through`."""
	return getdate(years[-1].year_start_date), through


def header(years, picked, companies):
	"""What every module dashboard answer starts with (the browser's timeline)."""
	through = data_through(years)
	bs = ad_to_bs(through)
	return {
		"fiscal_year": picked[-1],
		"picked": picked,
		"fiscal_years": fiscal_year_names(),
		"years": [y.name or "" for y in reversed(years)],
		"months": [get_bs_month_name((ceo_api.FISCAL_START_BS_MONTH - 1 + i) % 12 + 1) for i in range(12)],
		"month_bounds": ceo_api._month_bounds(years),
		"through": through.isoformat(),
		"through_label": f"{bs.day} {get_bs_month_name(bs.month)} {bs.year}",
		"today": today(),
		"generated": now(),
		"companies": companies,
	}


def companies_for_user():
	"""Companies the user may see, through get_list (Company User Permissions
	apply), in the CEO Dashboard's fixed order, as [{name, abbr}]."""
	allowed = set(frappe.get_list("Company", pluck="name"))
	return [c for c in ceo_api._companies() if c["name"] in allowed]


def company_index(companies):
	return {c["name"]: i for i, c in enumerate(companies)}


def iso(d):
	return d.isoformat() if hasattr(d, "isoformat") else str(d)


def cached(parts, build, force=0, seconds=CACHE_SECONDS):
	"""build() once per user and `parts` for `seconds`; force=1 reads again."""
	key = "board_kit:" + hashlib.md5(frappe.as_json([frappe.session.user, *parts], indent=None).encode()).hexdigest()
	if not int(force or 0):
		hit = frappe.cache.get_value(key)
		if hit:
			return hit
	out = build()
	frappe.cache.set_value(key, out, expires_in_sec=seconds)
	return out
