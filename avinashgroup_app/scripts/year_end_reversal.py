"""Year-end reversal: one Journal Entry per closed fiscal year that takes the year back to zero.

The companies moved from FACT to ERPNext with sales but few payments, so every old
year carries balances nobody owes. The agreed fix is one entry per company per year,
dated the last day of the year, reversing every account; FACT's opening is entered
separately afterwards. Excel files made from a copy of the site go stale with every
late entry and stop on a taken Document No. or a disabled customer. This module builds
the entries from the site's own ledger when it runs.

Lines: per account; per party on every balance-sheet account whose entries carry one;
per cost center on income and expense; per vehicle on vehicle-expense accounts (see
custom_code/vehicle_mandatory.py). What a journal cannot carry is left out, and its
total sits on the Temporary Opening account: stock accounts, Receivable / Payable
amounts without a party, income / expense without a cost center.

What it refuses to do: cancel, delete, touch stock or settings, post into the running
year, or post a company half-way. One company is one transaction: every year must come
to zero or nothing is kept. The default run posts everything, checks it and rolls back.

Landmines:
- Journal Entry.submit() queues entries over 100 lines, so _submit() is used.
- Disabled and frozen parties block a Journal Entry. They are opened inside the
  transaction, so no one else ever sees them open, and put back before it ends.
- Any commit from a hook would break all-or-nothing, so commit() raises during the run.
- The numbering row stays locked until the end: other users saving a Journal Entry of
  this company wait. Run it when nobody is entering.
- Customers look wrong from this entry until the lump clearing entries of August are
  cancelled and FACT's opening is in; the report prints both balances.

Not called by any hook. Runbook: docs/year-end-reversal.md
"""

import argparse
import json
from collections import defaultdict
from contextlib import contextmanager

import frappe
from frappe.utils import cint, flt, getdate, now_datetime, nowdate, strip_html

from avinashgroup_app.custom_code.vehicle_mandatory import account_requires_vehicle

REMARK = "Year-end reversal"
JV_TYPE = "Opening Entry"
LAST_YEAR = "82/83"  # last year before FACT's 17 Jul 2026 opening; later years are never reversed
PAISA = 0.005  # below half a paisa is float noise
TOLERANCE = 0.05  # what rounding many lines to paisa may leave on Temporary Opening
LOCK = "avinashgroup_year_end_reversal"
PARTY_FLAGS = {"Customer": ("disabled", "is_frozen"), "Supplier": ("disabled", "is_frozen")}


class ReversalError(frappe.ValidationError):
	"""The run stopped; nothing was kept."""


def run(company, years=None, commit=False, confirm=None, include_8283=False, report_only=False,
		temp_account=None, tag_party=None, since=None, top_up=False):
	"""Report, post, check and roll back; keep the result only with commit and confirm.

	company: abbreviation. years: "79/80,80/81" or a list; default every year with a balance
	left, oldest first. confirm: the full company name, needed with commit.
	temp_account: needed only if the company has none or several Temporary accounts.
	tag_party: {"<account>": ["Supplier", "<code>"]} for party-less Receivable / Payable amounts.
	since: list ledger rows of these years changed after this time.
	top_up: a year already reversed has moved since (old_year_reconcile step "pay" linking advance
	receipts posts Cr Debtors / Dr Advance in the old year): post a second, small reversal.
	Raises ReversalError; the database is then as it was. Returns the result as a dict.
	"""
	commit, include_8283, report_only = cint(commit), cint(include_8283), cint(report_only)
	company = frappe.db.get_value("Company", {"abbr": company}) or frappe.throw(f"No company {company}", ReversalError)
	if commit and confirm != company:
		frappe.throw(f'To keep the entries pass confirm="{company}"', ReversalError)
	if not frappe.db.sql("select get_lock(%s, 0)", LOCK)[0][0]:
		frappe.throw("Another year-end reversal is running", ReversalError)
	try:
		# Earlier work of this connection must not end up in our transaction.
		frappe.db.rollback()
		with guarded_run() as real_commit:
			job = Job(company, years, include_8283, temp_account, tag_party or {}, since, cint(top_up))
			job.report()
			if report_only or not job.todo:
				print("\nNothing posted." if report_only else "\nNothing to post: every year asked for is zero.")
				return job.result("report")
			job.post_all()
			if not commit:
				print("\nTRIAL OK. Everything was rolled back; nothing is kept.")
				return job.result("trial")
			real_commit()
		# Fresh snapshot: an entry another user saved meanwhile shows up here.
		late = [y.name for y in job.todo if job.unexpected(y)]
		out = dict(job.result("committed"), changed_by_others_meanwhile=late)
		path = frappe.get_site_path("private", "files", f"year_end_reversal_{job.abbr}_{now_datetime():%Y%m%d_%H%M%S}.json")
		with open(path, "w") as f:
			json.dump(out, f, indent=1, default=str)
		print(f"\nCOMMITTED. Log: {path}")
		if late:
			print(f"WARNING: entered by others during the run, not zero now: {late}")
		return out
	finally:
		frappe.db.sql("select release_lock(%s)", LOCK)


@contextmanager
def guarded_run():
	"""Quiet, commit-proof transaction. Yields the real commit; anything not committed is rolled back."""
	db, real_commit = frappe.db, frappe.db.commit
	saved = {k: frappe.flags.get(k) for k in ("in_import", "mute_emails", "mute_messages")}

	def refuse(*args, **kwargs):
		raise ReversalError("something tried to commit during the run")

	def finish():
		db.commit = real_commit
		# Alerts and jobs queued by hooks are not wanted; cache clearing is, or others read stale documents.
		keep = [f for f in db.after_commit._functions if "clear_document_cache" in getattr(f, "__qualname__", "")]
		db.after_commit.reset()
		for f in keep:
			db.after_commit.add(f)
		real_commit()

	db.commit = refuse
	# in_import + mute_emails: no notifications, and a taken Document No. fails instead of being renumbered
	frappe.flags.update({"in_import": True, "mute_emails": True, "mute_messages": True})
	try:
		yield finish
	finally:
		db.commit = real_commit
		db.rollback()
		frappe.flags.update(saved)
		frappe.clear_messages()


class Job:
	def __init__(self, company, years, include_8283, temp_account, tag_party, since, top_up=0):
		self.company, self.tag_party, self.since, self.top_up = company, tag_party, since, top_up
		self.abbr = frappe.get_cached_value("Company", company, "abbr")
		self.temp = find_temp_account(company, temp_account)
		self.posted, self.parties = [], defaultdict(list)
		last = frappe.db.get_value("Fiscal Year", LAST_YEAR, "year_end_date") or frappe.throw(
			f"No fiscal year {LAST_YEAR}", ReversalError)
		if getdate(last) >= getdate(nowdate()):
			frappe.throw(f"{LAST_YEAR} is not over", ReversalError)
		every = frappe.get_all("Fiscal Year", {"year_end_date": ["<=", last]},
			["name", "year_start_date as start", "year_end_date as end"], order_by="year_start_date")
		asked = [y.strip() for y in years.split(",")] if isinstance(years, str) else list(years or [])
		if set(asked) - {y.name for y in every}:
			frappe.throw(f"Not a closed year up to {LAST_YEAR}: {set(asked) - {y.name for y in every}}", ReversalError)
		if LAST_YEAR in asked and not include_8283:
			frappe.throw(f"{LAST_YEAR} needs include_8283=1", ReversalError)
		self.years = [y for y in every if (y.name in asked if asked else y.name != LAST_YEAR or include_8283)]
		self.todo = [y for y in self.years if self.lines(y)[0]]

	# ---- ledger -------------------------------------------------------------------------

	def movement(self, start, end, skip=None):
		"""Net per line key. Aliases differ from columns: MariaDB groups by the column first."""
		return frappe.db.sql("""
			select g.account, a.root_type root, ifnull(a.account_type,'') atype,
				if(a.root_type not in ('Income','Expense') and ifnull(g.party,'')<>'', ifnull(g.party_type,''), '') l_pt,
				if(a.root_type not in ('Income','Expense'), ifnull(g.party,''), '') l_party,
				if(a.root_type in ('Income','Expense'), ifnull(g.cost_center,''), '') l_cc,
				sum(g.debit - g.credit) net
			from `tabGL Entry` g join tabAccount a on a.name = g.account
			where g.company=%s and g.is_cancelled=0 and g.posting_date between %s and %s and g.voucher_no<>%s
			group by g.account, l_pt, l_party, l_cc having abs(net) >= %s""",
			(self.company, start, end, skip or "", PAISA), as_dict=True)

	def why_left_out(self, r):
		if r.atype == "Stock":
			return "stock account"
		if r.atype in ("Receivable", "Payable") and not r.l_party and r.account not in self.tag_party:
			return "no party"
		if r.root in ("Income", "Expense") and not r.l_cc:
			return "no cost center"

	def lines(self, year):
		"""(journal lines, left-out rows) that take the year to zero, in whole paisa."""
		out, left = [], []
		for r in self.movement(year.start, year.end):
			paisa = -round(flt(r.net) * 100)
			if not paisa:
				continue
			if r.account == self.temp and not r.l_party:
				continue  # the balancing line below sets it: reversing it first comes to the same figure
			if self.why_left_out(r):
				left.append(frappe._dict(r, paisa=paisa, why=self.why_left_out(r)))
				continue
			pt, party = (r.l_pt, r.l_party)
			if r.atype in ("Receivable", "Payable") and not party:
				pt, party = self.tag_party[r.account]
			out += self.by_vehicle(year, r, paisa) if account_requires_vehicle(r.account) else [
				frappe._dict(account=r.account, pt=pt, party=party, cc=r.l_cc, vehicle="", paisa=paisa)]
		gap = -sum(l.paisa for l in out)
		if gap:
			own = next((l for l in out if l.account == self.temp and not l.party), None)
			if not own:
				own = frappe._dict(account=self.temp, pt="", party="", cc="", vehicle="", paisa=0)
				out.append(own)
			own.paisa += gap
		out = [l for l in out if l.paisa]
		return sorted(out, key=lambda l: (bool(l.party), l.account, l.pt, l.party, l.cc, l.vehicle)), left

	def by_vehicle(self, year, row, paisa):
		"""A vehicle-expense line must name the vehicle, which only the source documents carry."""
		args = (self.company, year.start, year.end, row.account, row.l_cc)
		net = defaultdict(int)
		for sql in (
			"""select ifnull(a.custom_subtype,'') v, sum(a.debit-a.credit) n from `tabJournal Entry Account` a
				join `tabJournal Entry` j on j.name=a.parent where j.company=%s and j.docstatus=1
				and j.posting_date between %s and %s and a.account=%s and ifnull(a.cost_center,'')=%s group by v""",
			"""select ifnull(i.custom_subtype,'') v, sum(i.base_net_amount) n from `tabPurchase Invoice Item` i
				join `tabPurchase Invoice` p on p.name=i.parent where p.company=%s and p.docstatus=1
				and p.posting_date between %s and %s and i.expense_account=%s and ifnull(i.cost_center,'')=%s group by v"""):
			for v, n in frappe.db.sql(sql, args):
				net[v] -= round(flt(n) * 100)
		parts = [[v, p] for v, p in sorted(net.items()) if p]
		if not parts or not all(v for v, _ in parts) or abs(sum(p for _, p in parts) - paisa) > TOLERANCE * 100:
			frappe.throw(f"{year.name} {row.account}: vehicles add up to {parts}, the ledger has {paisa / 100}", ReversalError)
		parts[0][1] += paisa - sum(p for _, p in parts)
		return [frappe._dict(account=row.account, pt="", party="", cc=row.l_cc, vehicle=v, paisa=p) for v, p in parts]

	def unexpected(self, year):
		"""What is not zero but should be: the year itself, and balance-sheet balances up to its end."""
		bad = []
		for label, rows in (("year", self.movement(year.start, year.end)),
				("balance", [r for r in self.movement("1900-01-01", year.end) if r.root not in ("Income", "Expense")])):
			temp, left = 0, 0
			tagged = defaultdict(float)  # a tagged amount cancels its party-less original
			for r in rows:
				if r.account in self.tag_party and not r.l_party or [r.l_pt, r.l_party] == list(self.tag_party.get(r.account, ())):
					tagged[r.account] += flt(r.net)
				elif r.account == self.temp and not r.l_party:
					temp = flt(r.net)
				elif r.atype == "Stock" or r.l_cc == "" and r.root in ("Income", "Expense") or (
						r.atype in ("Receivable", "Payable") and not r.l_party):
					left += flt(r.net)
				elif abs(flt(r.net)) >= 0.01:
					bad.append((label, r.account, r.l_party or r.l_cc, flt(r.net, 2)))
			bad += [(label, a, "tagged", flt(n, 2)) for a, n in tagged.items() if abs(n) >= 0.01]
			if abs(temp + left) > TOLERANCE:
				bad.append((label, self.temp, "does not equal what was left out", flt(temp + left, 2)))
		return bad

	# ---- report -------------------------------------------------------------------------

	def report(self):
		print(f"{self.company}\nTemporary Opening: {self.temp}")
		blocks = list(self.blocks())
		for y in self.years:
			lines, left = self.lines(y)
			state = f"{len(lines)} lines, Dr {money(sum(l.paisa for l in lines if l.paisa > 0))}" if lines else "already zero"
			print(f"  {y.name}  {y.end}  {state}")
			for l in left:
				print(f"      left out ({l.why}): {l.account} {money(-l.paisa)}")
			drafts = frappe.db.count("Journal Entry", {"company": self.company, "docstatus": 0, "posting_date": ["between", [y.start, y.end]]})
			if drafts:
				print(f"      note: {drafts} draft Journal Entries in this year")
		if self.since and self.years:
			n, when = frappe.db.sql("""select count(*), max(modified) from `tabGL Entry` where company=%s and posting_date<=%s
				and modified>%s""", (self.company, self.years[-1].end, self.since))[0]
			print(f"  ledger rows dated in these years and changed since {self.since}: {n} (last {when})")
		self.report_customers()
		if blocks:
			frappe.throw("\n".join(["Cannot run:"] + blocks), ReversalError)

	def blocks(self):
		"""Reasons to stop before anything is written."""
		for y in self.todo:
			for name, ds in frappe.get_all("Journal Entry", {"company": self.company, "posting_date": y.end, "docstatus": ["<", 2],
					"user_remark": ["like", f"{REMARK} {y.name}:%"]}, ["name", "docstatus"], as_list=True):
				if self.top_up and ds == 1:
					continue
				yield f"{y.name}: {name} is a {'posted' if ds else 'draft'} reversal, but the year is not zero. Review it first."
			for name in frappe.get_all("Journal Entry", {"company": self.company, "posting_date": y.end, "docstatus": 1,
					"custom_p_type": JV_TYPE, "user_remark": ["not like", f"{REMARK} {y.name}:%"]}, pluck="name"):
				if self.is_mirror(y, name):
					yield f"{y.name}: {name} already reverses this year."
			closed = frappe.db.sql("""select name from `tabAccounting Period` where company=%s and start_date<=%s and end_date>=%s
				and exists (select 1 from `tabClosed Document` c where c.parent=`tabAccounting Period`.name
				and c.document_type='Journal Entry' and c.closed=1)""", (self.company, y.end, y.end))
			if closed:
				yield f"{y.name}: accounting period {closed[0][0]} is closed"
			if frappe.db.exists("Period Closing Voucher", {"company": self.company, "docstatus": 1, "fiscal_year": y.name}):
				yield f"{y.name}: has a Period Closing Voucher"
		frozen = frappe.db.get_single_value("Accounts Settings", "acc_frozen_upto")
		if frozen and self.todo and getdate(frozen) >= getdate(self.todo[0].start):
			yield f"accounts are frozen up to {frozen}"
		used, parties = set(), set()
		for y in self.todo:
			for l in self.lines(y)[0]:
				used.add(l.account)
				if l.party:
					parties.add((l.pt, l.party))
		for a in frappe.get_all("Account", {"name": ["in", list(used) or [""]]}, ["name", "is_group", "disabled", "freeze_account"]):
			if a.is_group or a.disabled or a.freeze_account == "Yes":
				yield f"account {a.name} is a group, disabled or frozen"
		by_type = defaultdict(set)
		for pt, p in parties:
			by_type[pt].add(p)
		for pt, names in by_type.items():
			for p in sorted(names - set(frappe.get_all(pt, {"name": ["in", list(names)]}, pluck="name"))):
				yield f"{pt} {p} does not exist"

	def is_mirror(self, year, voucher):
		"""True if the voucher is the reversal of everything else in the year (one imported without our remark)."""
		rest, own = defaultdict(float), defaultdict(float)
		for r in self.movement(year.start, year.end, skip=voucher):
			if r.atype != "Stock" and r.account != self.temp:
				rest[r.account] += flt(r.net)
		for a, n in frappe.db.sql("""select account, sum(debit-credit) from `tabGL Entry` where voucher_no=%s
				and company=%s and is_cancelled=0 group by account""", (voucher, self.company)):
			if a != self.temp:
				own[a] += flt(n)
		return bool(own) and all(abs(rest[a] + own[a]) < 0.01 for a in set(rest) | set(own))

	def report_customers(self):
		"""Customers now and after posting, and the later lump entries that clear them a second time."""
		if not self.todo:
			return
		now = flt(frappe.db.sql("""select sum(g.debit-g.credit) from `tabGL Entry` g where g.company=%s and g.is_cancelled=0
			and g.party_type='Customer'""", self.company)[0][0])
		change = sum(l.paisa for y in self.todo for l in self.lines(y)[0] if l.pt == "Customer") / 100
		print(f"  customers now {money(now * 100)}, after posting {money((now + change) * 100)}")
		lumps = frappe.db.sql("""select j.name, j.posting_date, sum(a.debit-a.credit) net from `tabJournal Entry` j
			join `tabJournal Entry Account` a on a.parent=j.name where j.company=%s and j.docstatus=1
			and j.custom_p_type=%s and j.posting_date>%s and a.party_type='Customer' and ifnull(a.party,'')<>''
			group by j.name having count(*)>=20 order by 2, 1""", (self.company, JV_TYPE, frappe.db.get_value(
				"Fiscal Year", LAST_YEAR, "year_end_date")))
		for name, date, net in lumps:
			print(f"  WARNING lump entry still posted: {name} {date} customers {money(flt(net) * 100)}")

	# ---- posting ------------------------------------------------------------------------

	def post_all(self):
		for y in self.todo:
			self.post(y)

	def post(self, year):
		lines, left = self.lines(year)
		opened = self.open_parties({(l.pt, l.party) for l in lines if l.pt in PARTY_FLAGS})
		try:
			je = frappe.new_doc("Journal Entry")
			je.update({
				"naming_series": "ACC-JV-.YYYY.-", "voucher_type": "Journal Entry", "custom_p_type": JV_TYPE,
				"custom_document_no": self.free_document_no(year), "company": self.company, "posting_date": year.end,
				"title": f"{REMARK} {year.name.replace('/', '.')}",
				"user_remark": f"{REMARK} {year.name}: " + ("top-up: what moved after the first reversal of the year "
					"(receipts linked to bills by old_year_reconcile) reversed. " if self.top_up else "") +
					f"every account's movement for {year.name} reversed, one line per account "
					f"(per party / cost center where ERPNext needs it). The real figures for {year.name} from FACT replace it.",
			})
			for l in lines:
				je.append("accounts", {"account": l.account, "party_type": l.pt or None, "party": l.party or None,
					"debit_in_account_currency": max(l.paisa, 0) / 100, "credit_in_account_currency": max(-l.paisa, 0) / 100,
					"cost_center": l.cc or None, "custom_subtype": l.vehicle or None})
			je.insert()
			je._submit()
		finally:
			self.close_parties(opened)
		n, dr, cr = frappe.db.sql("select count(*), sum(debit), sum(credit) from `tabGL Entry` where voucher_no=%s and is_cancelled=0", je.name)[0]
		want = sum(l.paisa for l in lines if l.paisa > 0) / 100
		if abs(flt(dr) - flt(cr)) >= 0.01 or abs(flt(dr) - want) > TOLERANCE:
			frappe.throw(f"{year.name}: ledger Dr {dr} Cr {cr}, expected {want}", ReversalError)
		bad = self.unexpected(year)
		if bad:
			frappe.throw(f"{year.name} is not zero, nothing is kept: {bad[:10]} ({len(bad)} in all)", ReversalError)
		self.posted.append({"year": year.name, "name": je.name, "date": year.end, "lines": len(lines), "total": want,
			"left_out": [{"account": l.account, "amount": -l.paisa / 100, "why": l.why} for l in left]})
		print(f"  {year.name}: {je.name}, {len(lines)} lines, Dr {money(want * 100)}, zero; {len(opened)} parties opened and closed", flush=True)

	def free_document_no(self, year):
		"""First number no draft or posted Opening Entry of the year holds. The numbering engine checks it again."""
		used = {cint(n) for n in frappe.get_all("Journal Entry", {"company": self.company, "custom_p_type": JV_TYPE,
			"docstatus": ["<", 2], "posting_date": ["between", [year.start, year.end]]}, pluck="custom_document_no")}
		return next(i for i in range(1, 10**6) if i not in used)

	def open_parties(self, parties):
		opened = []
		for pt, p in sorted(parties):
			flags = {f: 1 for f in PARTY_FLAGS[pt] if cint(frappe.db.get_value(pt, p, f))}
			if flags:
				opened.append((pt, p, flags))
				frappe.db.set_value(pt, p, {f: 0 for f in flags}, update_modified=False)
		return opened

	def close_parties(self, opened):
		for pt, p, flags in opened:
			frappe.db.set_value(pt, p, flags, update_modified=False)
			frappe.clear_document_cache(pt, p)
			if [pt, p] not in self.parties["opened_and_closed"]:
				self.parties["opened_and_closed"].append([pt, p])

	def result(self, state):
		return {"site": frappe.local.site, "company": self.company, "state": state, "time": str(now_datetime()),
			"temporary_opening": self.temp, "entries": self.posted, "parties": dict(self.parties)}


def find_temp_account(company, given=None):
	"""The company's Temporary Opening account. Its name and type differ per company, so neither alone finds it."""
	filters = {"company": company, "is_group": 0, "disabled": 0}
	if given:
		return frappe.db.get_value("Account", dict(filters, name=given)) or frappe.throw(f"No account {given}", ReversalError)
	names = set(frappe.get_all("Account", dict(filters, account_type="Temporary"), pluck="name")) | set(
		frappe.get_all("Account", dict(filters, account_name=["like", "%temporary%"]), pluck="name"))
	if len(names) != 1:
		frappe.throw(f"{company}: expected one Temporary Opening account, found {sorted(names)}. Pass temp_account.", ReversalError)
	return names.pop()


def money(paisa):
	return f"{paisa / 100:,.2f}"


def main():
	p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	p.add_argument("site")
	p.add_argument("company", help="abbreviation, e.g. NGN")
	p.add_argument("--years", help="79/80,80/81 (default: all that are not zero)")
	p.add_argument("--include-8283", action="store_true")
	p.add_argument("--report-only", action="store_true", help="read only; no trial posting")
	p.add_argument("--commit", action="store_true")
	p.add_argument("--confirm", help="full company name, needed with --commit")
	p.add_argument("--temp-account")
	p.add_argument("--tag-party", type=json.loads, help='{"account": ["Supplier", "code"]}')
	p.add_argument("--since")
	a = vars(p.parse_args())
	frappe.init(site=a.pop("site"))
	frappe.connect()
	try:
		run(**a)
	except ReversalError as e:
		raise SystemExit(f"STOPPED, nothing kept: {strip_html(str(e))}")
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main()
