// Payroll dashboard at the top of the stock Payroll workspace (/app/payroll),
// built on board_kit.js so it looks and behaves like the CEO Dashboard.
// Mounted by public/js/trade_workspace.js after board_kit.js is loaded.
// Data: avinashgroup_app.payroll.payroll_dashboard.get_board (one answer per
// fiscal-year pick, read through get_list so permissions apply).
//
// Payroll runs once a month, so the gear has no Daily: a slip is dated by the
// start of its period (start_date).
//
// Rows (see payroll_dashboard.py):
//   days  [start_date, co, gross, deductions, net, ssf_tax, slips, payout]
//         payout = 0 for a regular slip, else 1 + index into payout_types
//   emps  [co, employee]                    picked years
//   depts [co, department, gross, people]   picked years, department -1 = none
//   comps [co, section, component, amount]  picked years, section 0 earnings / 1 deductions

window.avinash_payroll_dashboard = (function () {
	"use strict";

	const D_DATE = 0, D_CO = 1, D_GROSS = 2, D_DED = 3, D_NET = 4, D_TAX = 5, D_SLIPS = 6, D_PAYOUT = 7;
	const TOP_DEPARTMENTS = 8;   // biggest departments by name, the rest as one row
	const GRAINS = ["year", "quarter", "month"];

	function mount(el) {
		const ok = (c) => (r) => c.co(r[D_CO]);
		const okList = (c) => (r) => c.co(r[0]);
		const noDate = () => null;

		function totals(c) {
			const t = { gross: 0, ded: 0, net: 0, tax: 0, slips: 0 };
			for (const r of c.d.days) {
				if (!c.inWin(r[D_DATE]) || !c.co(r[D_CO])) continue;
				t.gross += r[D_GROSS]; t.ded += r[D_DED]; t.net += r[D_NET]; t.tax += r[D_TAX]; t.slips += r[D_SLIPS];
			}
			t.people = new Set(c.d.emps.filter(okList(c)).map((r) => r[1])).size;
			return t;
		}

		// Biggest TOP_DEPARTMENTS, then "N other departments", then "No department".
		function departments(c) {
			const gross = c.group(c.d.depts, (r) => r[1], (r) => r[2], okList(c), noDate);
			const people = c.group(c.d.depts, (r) => r[1], (r) => r[3], okList(c), noDate);
			const row = (label, v, n, val) => ({
				val, label, cur: v, sub: `${c.inr(n)} ${n === 1 ? __("person") : __("people")}`,
				tipRows: [["", __("Gross pay"), c.esc(c.rs(v))], ["", __("People paid"), c.esc(c.num(n))]],
			});
			const named = [...gross].filter(([d, v]) => d >= 0 && v).sort((a, b) => b[1] - a[1]);
			const out = named.slice(0, TOP_DEPARTMENTS).map(([d, v]) => row(c.d.dept_names[d], v, people.get(d), d));
			const rest = named.slice(TOP_DEPARTMENTS);
			if (rest.length) out.push(row(__("{0} other departments", [rest.length]), rest.reduce((a, [, v]) => a + v, 0), rest.reduce((a, [d]) => a + people.get(d), 0), "other"));
			if (gross.get(-1)) out.push(row(__("No department"), gross.get(-1), people.get(-1), -1));
			return out;
		}

		function components(c, section) {
			const m = c.group(c.d.comps, (r) => r[2], (r) => r[3], (r) => c.co(r[0]) && r[1] === section, noDate);
			return [...m].filter(([, v]) => v).map(([k, v]) => ({ val: k, label: c.d.comp_names[k], cur: v })).sort((a, b) => b.cur - a.cur);
		}

		function payouts(c) {
			const net = c.group(c.d.days, (r) => r[D_PAYOUT], (r) => r[D_NET], (r) => r[D_PAYOUT] > 0 && c.co(r[D_CO]));
			const slips = c.group(c.d.days, (r) => r[D_PAYOUT], (r) => r[D_SLIPS], (r) => r[D_PAYOUT] > 0 && c.co(r[D_CO]));
			return [...net].filter(([, v]) => v).map(([p, v]) => ({
				val: p, label: c.d.payout_types[p - 1], sub: c.cnt(slips.get(p), "slip"), cur: v,
				tipRows: [["", __("Net pay"), c.esc(c.rs(v))], ["", __("Slips"), c.esc(c.num(slips.get(p)))]],
			})).sort((a, b) => b.cur - a.cur);
		}

		return avinash_board.mount(el, {
			key: "payroll",
			title: "Payroll",
			method: "avinashgroup_app.payroll.payroll_dashboard.get_board",
			tiles: (c) => {
				const t = totals(c);
				const flow = (val) => c.months24(c.d.days, val, ok(c));
				const payout = c.sum(c.d.days, (r) => r[D_NET], (r) => r[D_PAYOUT] > 0 && c.co(r[D_CO]));
				return [
					{ hero: true, zone: "money", label: __("Net pay"), value: c.rs(t.net), foot: `${c.cnt(t.slips, "slip")}${payout ? ` · ${__("payouts")} ${c.rs(payout)}` : ""}`, spark: flow((r) => r[D_NET]), sparkFmt: c.rs },
					{ zone: "money", label: __("Gross pay"), value: c.rs(t.gross), foot: t.gross ? `${__("Net")} ${c.inr((t.net / t.gross) * 100, 0)}% ${__("of gross")}` : "", spark: flow((r) => r[D_GROSS]), sparkFmt: c.rs },
					{ zone: "credit", label: __("Deductions"), value: c.rs(t.ded), foot: t.gross ? `${c.inr((t.ded / t.gross) * 100, 0)}% ${__("of gross")}` : "", spark: flow((r) => r[D_DED]), sparkFmt: c.rs },
					{ zone: "credit", label: __("SSF + income tax"), value: c.rs(t.tax), foot: t.ded ? `${c.inr((t.tax / t.ded) * 100, 0)}% ${__("of deductions")}` : "", spark: flow((r) => r[D_TAX]), sparkFmt: c.rs },
					// Sparkline: regular slips per month (one per person paid that month).
					{ zone: "cust", label: __("Employees paid"), value: c.num(t.people), foot: t.people ? `${__("Average net")} ${c.rs(t.net / t.people)}` : "", spark: flow((r) => (r[D_PAYOUT] ? 0 : r[D_SLIPS])), sparkFmt: c.num },
				];
			},
			zones: [
				{
					key: "pay", zone: "money", title: "Payroll",
					cards: [
						{ name: "trend", type: "gear", span: "span-8", title: "Gross and net pay", kind: "amt", grains: GRAINS, ratio: "Net / gross",
							series: (c) => [
								{ label: __("Gross pay"), cls: "bill", rows: c.d.days, val: (r) => r[D_GROSS], ok: ok(c) },
								{ label: __("Net pay"), cls: "coll", rows: c.d.days, val: (r) => r[D_NET], ok: ok(c) },
							] },
						{ name: "company", type: "bars", span: "span-4", title: "By company", dim: "co", share: true, valueLabel: "Net pay",
							hidden: (c) => c.d.companies.length < 2,
							items: (c) => c.companyItems(c.group(c.d.days, (r) => r[D_CO], (r) => r[D_NET])) },
					],
				},
				{
					key: "people", zone: "cust", title: "People",
					cards: [
						{ name: "dept", type: "bars", span: "span-8", title: "By department", valueLabel: "Gross pay", max: TOP_DEPARTMENTS + 2, items: departments },
						{ name: "payout", type: "bars", span: "span-4", title: "Payout slips", valueLabel: "Net pay",
							hidden: (c) => !payouts(c).length, items: payouts },
					],
				},
				{
					key: "comp", zone: "credit", title: "Components",
					cards: [
						{ name: "earn", type: "bars", span: "span-6", title: "Earnings", valueLabel: "Amount", max: 10, items: (c) => components(c, 0) },
						{ name: "ded", type: "bars", span: "span-6", title: "Deductions", valueLabel: "Amount", max: 10, items: (c) => components(c, 1) },
					],
				},
			],
			reports: { method: "avinashgroup_app.payroll.payroll_dashboard.get_menu", args: {}, zone: "money" },
		});
	}

	return { mount };
})();
