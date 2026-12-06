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
//   now   one dict per company: close, deposits, dashain, runs, gaps (for pay_month)
//
// "This month" (month close, deposits due, what to fix before payroll) came
// from the HR dashboard on 2026-12-06; it describes today, so the fiscal-year
// pick does not move it, the company pick does.

window.avinash_payroll_dashboard = (function () {
	"use strict";

	const D_DATE = 0, D_CO = 1, D_GROSS = 2, D_DED = 3, D_NET = 4, D_TAX = 5, D_SLIPS = 6, D_PAYOUT = 7;
	const TOP_DEPARTMENTS = 8;   // biggest departments by name, the rest as one row
	const GRAINS = ["year", "quarter", "month"];
	const STEP_MARK = { done: "✓", draft: "◐", todo: "○", none: "–" };
	const STEP_WORD = { done: "Done", draft: "Draft", todo: "To do", none: "Not needed" };
	const NOT_SET = encodeURIComponent(JSON.stringify(["is", "not set"]));

	// "This month" for the picked companies: rows put together, counts added up.
	function now(c) {
		const out = { close: [], deposits: new Map(), dashain: null, runs: 0, gaps: new Map(), active: 0, earlier: new Map() };
		(c.d.now || []).forEach((x, i) => {
			if (!c.co(i)) return;
			out.close.push(...x.close.map((r) => ({ ...r, co: i })));
			x.deposits.forEach((d) => { const k = `${d.label}|${d.for_month}`, p = out.deposits.get(k) || { ...d, amount: 0 }; p.amount += d.amount; out.deposits.set(k, p); });
			(x.earlier || []).forEach((r) => {
				const what = unfinished(r.steps);
				if (!what) return;
				const m = out.earlier.get(r.month) || new Map();
				m.set(what, [...(m.get(what) || []), c.d.companies[i].abbr]);
				out.earlier.set(r.month, m);
			});
			if (x.dashain && (!out.dashain || x.dashain.days_left < out.dashain.days_left)) out.dashain = x.dashain;
			out.runs += x.runs;
			out.active += x.gaps.active;
			x.gaps.items.forEach((g) => { const p = out.gaps.get(g.field) || { ...g, count: 0 }; p.count += g.count; out.gaps.set(g.field, p); });
		});
		return out;
	}
	// What is left of an earlier month's payroll, in words; null when it is closed.
	function unfinished(st) {
		if (st.payroll_entry === "todo" && st.slips === "todo") return __("not run");
		if (st.payroll_entry === "draft" || st.slips === "draft" || st.slips === "todo") return __("slips not submitted");
		if (st.journal !== "done") return __("journal not posted");
		if (st.bank !== "done") return __("not paid");
		return null;
	}
	const daysLeft = (n) => (n < 0 ? __("{0} days late", [-n]) : n === 0 ? __("today") : __("in {0} days", [n]));
	// The list a payroll gap is fixed in, narrowed to the one picked company.
	function gapHref(c, field) {
		const one = c.sel.co.size === 1 ? `&company=${encodeURIComponent(c.d.companies[[...c.sel.co][0]].name)}` : "";
		if (field === "salary_structure_assignment") return `/app/salary-structure-assignment${one ? "?" + one.slice(1) : ""}`;
		return `/app/employee?status=Active&${field}=${NOT_SET}${one}`;
	}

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
					// Titled by the payroll month itself ("Mangsir 2083"), the running BS month.
					key: "month", zone: "sales", title: (c) => c.d.pay_month || __("This month"),
					hidden: (c) => { const n = now(c); return !n.close.length && !n.deposits.size && !n.dashain && !n.runs && !n.gaps.size && !n.earlier.size; },
					cards: [
						{ name: "close", type: "html", span: "span-8", title: "Month close",
							render: (c, kit) => {
								const n = now(c);
								const links = `<p class="board-note board-links"><a href="/app/payroll-entry/new">+ ${__("Run payroll")}</a><a href="/app/payroll-entry">${__("Payroll entries")} →</a></p>`;
								if (!n.close.length) return `<div class="ceo-empty">${__("No company with payroll in this selection.")}</div>${links}`;
								const steps = n.close[0].steps.map((x) => x.label);
								// "Kartik 2083: NGI not paid · NGG, NGN, NGK not run"
								const earlier = [...n.earlier].map(([month, m]) => `<li><span><strong>${c.esc(month)}</strong><small>${[...m].map(([what, cos]) => `${c.esc(cos.join(", "))} ${c.esc(what)}`).join(" · ")}</small></span></li>`).join("");
								const warn = earlier ? `<div class="board-warn"><p>⚠ ${__("Earlier months not finished")}</p><ul class="board-list">${earlier}</ul></div>` : "";
								return warn + kit.table([__("Company"), ...steps], n.close.map((r) => [
									`<strong>${c.esc(r.abbr)}</strong>`,
									...r.steps.map((x) => `<span class="board-step ${x.state}" title="${c.esc(`${x.label}: ${__(STEP_WORD[x.state])}`)}">${STEP_MARK[x.state]} <small>${c.esc(x.note || __(STEP_WORD[x.state]))}</small></span>`),
								])) + links;
							} },
						{ name: "due", type: "html", span: "span-4", title: "Due soon",
							render: (c) => {
								const n = now(c);
								const rows = [...n.deposits.values()].sort((a, b) => a.days_left - b.days_left).map((d) =>
									`<li class="${d.days_left < 0 ? "board-late" : ""}"><span>${c.esc(d.label)}<small>${c.esc(d.for_month)} ${__("salary")} · ${__("deposit by")} ${c.esc(d.due_bs)}, <b>${c.esc(daysLeft(d.days_left))}</b></small></span><b>${c.esc(c.rs(d.amount))}</b></li>`);
								if (n.dashain) rows.push(`<li><span>${__("Dashain allowance")}<small>${__("Pay before")} ${c.esc(n.dashain.deadline_bs)}</small></span><b>${c.esc(daysLeft(n.dashain.days_left))}</b></li>`);
								return rows.length ? `<ul class="board-list board-wrap">${rows.join("")}</ul>`
									: `<div class="ceo-empty">${__("Nothing due yet. TDS and SSF deposits show here once a month's slips are submitted.")}</div>`;
							} },
						{ name: "fix", type: "html", span: "span-12", title: "Before you run payroll",
							render: (c) => {
								const n = now(c), gap = (field) => n.gaps.get(field) || { count: 0 };
								const of = (k) => __("of {0} employees", [c.num(n.active)]);
								// One box per check: big number, a bar of how much is missing, why it matters.
								const meter = (href, label, count, sub, share, why, tone) => `<a class="board-meter ${count ? tone : "good"}" href="${href}">
									<span class="board-meter-label">${c.esc(label)}</span>
									<span class="board-meter-value">${count ? c.num(count) : "✓"}</span>
									<span class="board-meter-sub">${count ? c.esc(sub) : __("All set")}</span>
									${share == null ? "" : `<span class="board-meter-bar"><i style="width:${count ? Math.max(3, Math.min(100, share * 100)) : 0}%"></i></span>`}
									<span class="board-meter-why">${c.esc(why)}</span>
								</a>`;
								const ssa = gap("salary_structure_assignment"), pcc = gap("payroll_cost_center");
								return `<div class="board-meters">
									${meter(gapHref(c, "salary_structure_assignment"), __("No Salary Structure"), ssa.count, of(), n.active ? ssa.count / n.active : 0, __("Left out of payroll: they will not be paid"), "bad")}
									${meter("/app/payroll-entry?docstatus=0", __("Payroll runs waiting"), n.runs, __("in draft"), null, __("Submit them, or delete the ones not needed"), "warn")}
									${meter(gapHref(c, "payroll_cost_center"), __("No Payroll Cost Center"), pcc.count, of(), n.active ? pcc.count / n.active : 0, __("Salary journal cannot split by cost centre"), "warn")}
								</div>`;
							} },
					],
				},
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
