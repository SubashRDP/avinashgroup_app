// Selling and Buying dashboards at the top of the stock Selling / Buying
// workspaces, built on board_kit.js so they look and behave like the CEO
// Dashboard. Data: avinashgroup_app.sales_purchase.dashboard.get_board (one
// answer per fiscal-year pick, read through get_list so permissions apply).
//
// Rows (see dashboard.py): inv [date, co, br, net, bills, is_return, ic],
// pay [date, co, br, amount, ic], parties [co, br, party, net, bills],
// items [co, br, item, qty, net, ic], party_names [code, name, ic].
// ic = 1: the customer / supplier is one of our own group companies. Those
// rows are left out unless the "Incl." switch is on, as on the CEO Dashboard.

window.avinash_trade_dashboard = (function () {
	"use strict";

	const TEXT = {
		selling: {
			title: "Selling", zone: "sales", net: "Net sales", gross: "Sales", money: "Money received",
			party: "customer", parties: "Customers", top: "Top customers", moneyLine: "Collected",
			ratio: "Collected / billed", billed: "Billed (net sales)",
		},
		buying: {
			title: "Buying", zone: "buy", net: "Net purchases", gross: "Purchases", money: "Money paid",
			party: "supplier", parties: "Suppliers", top: "Top suppliers", moneyLine: "Paid",
			ratio: "Paid / billed", billed: "Billed (net purchases)",
		},
	};
	const R_DATE = 0, R_CO = 1, R_BR = 2, R_NET = 3, R_BILLS = 4, R_RET = 5, R_IC = 6;

	function mount(el, { mode }) {
		const T = TEXT[mode];
		// A group-company row counts only when the switch says "Incl.".
		const icOk = (c, ic) => !ic || c.sw.ic === "1";
		const ok = (c) => (r) => c.co(r[R_CO]) && c.on("br", r[R_BR]) && icOk(c, r[R_IC]);
		// Payment Entries carry a branch too; with none set they still count for the company.
		const okPay = (c) => (r) => c.co(r[1]) && c.on("br", r[2]) && icOk(c, r[4]);
		const okParty = (c) => (r) => c.co(r[0]) && c.on("br", r[1]) && icOk(c, c.d.party_names[r[2]][2]);
		const okItem = (c) => (r) => c.co(r[0]) && c.on("br", r[1]) && icOk(c, r[5]);

		function totals(c) {
			const t = { gross: 0, ret: 0, bills: 0, retBills: 0, pay: 0 };
			for (const r of c.d.inv) {
				if (!c.inWin(r[R_DATE]) || !ok(c)(r)) continue;
				if (r[R_RET]) { t.ret += r[R_NET]; t.retBills += r[R_BILLS]; } else { t.gross += r[R_NET]; t.bills += r[R_BILLS]; }
			}
			t.net = t.gross + t.ret;
			t.pay = c.sum(c.d.pay, (r) => r[3], okPay(c));
			const seen = new Set();
			for (const r of c.d.parties) if (okParty(c)(r) && r[3] > 0) seen.add(r[2]);
			t.parties = seen.size;
			return t;
		}

		return avinash_board.mount(el, {
			key: mode,
			title: T.title,
			method: "avinashgroup_app.sales_purchase.dashboard.get_board",
			args: { mode },
			switches: {
				ic: {
					label: mode === "selling" ? "Sales and money received between group companies" : "Purchases and money paid between group companies",
					options: [["0", "Excl. inter-company"], ["1", "Incl."]], def: "0",
					show: (c) => !!c.d.has_ic,
				},
			},
			dims: {
				br: {
					label: "Branch", all: "All branches", picker: true,
					show: (c) => c.d.branches.some((b) => c.co(b.co)),
					name: (v, c) => (v < 0 ? __("No branch") : c.d.branches[v].label),
					key: (v, c) => (v < 0 ? "-" : c.d.branches[v].name),
					fromKey: (k, c) => { if (k === "-") return -1; const i = c.d.branches.findIndex((b) => b.name === k); return i < 0 ? null : i; },
					items: (c) => [...c.d.branches.map((b, i) => ({ val: i, label: b.label, sub: (c.d.companies[b.co] || {}).abbr })).filter((x, i) => c.co(c.d.branches[i].co)), { val: -1, label: __("No branch") }],
				},
			},
			tiles: (c) => {
				const t = totals(c), z = T.zone;
				const flow = (val, okF, rows) => c.months24(rows || c.d.inv, val, okF || ok(c));
				return [
					{ hero: true, zone: z, label: __(T.net), value: c.rs(t.net), foot: `${c.cnt(t.bills, "bill")} · ${c.cnt(t.parties, T.party)}`, spark: flow((r) => r[R_NET]), sparkFmt: c.rs },
					{ zone: z, label: __(T.gross), value: c.rs(t.gross), foot: t.bills ? `${__("Average bill")} ${c.rs(t.gross / t.bills)}` : "", spark: flow((r) => (r[R_RET] ? 0 : r[R_NET])), sparkFmt: c.rs },
					{ zone: z, label: __("Returns"), value: c.rs(-t.ret), foot: c.cnt(t.retBills, "return bill"), spark: flow((r) => (r[R_RET] ? -r[R_NET] : 0)), sparkFmt: c.rs },
					{ zone: "money", label: __(T.money), value: c.rs(t.pay), foot: mode === "selling" && t.net > 0 ? `${c.inr((t.pay / t.net) * 100, 0)}% ${__("of net sales")}` : "", spark: flow((r) => r[3], okPay(c), c.d.pay), sparkFmt: c.rs },
					{ zone: "cust", label: __(T.parties), value: c.num(t.parties), foot: t.parties ? `${__("Average")} ${c.rs(t.net / t.parties)}` : "" },
				];
			},
			zones: [
				{
					key: "trade", zone: T.zone, title: T.title,
					cards: [
						{ name: "trend", type: "gear", span: "span-8", title: T.net, kind: "amt", series: (c) => [{ label: __(T.net), cls: "cur", rows: c.d.inv, val: (r) => r[R_NET], ok: ok(c) }] },
						{ name: "company", type: "bars", span: "span-4", title: "By company", dim: "co", share: true, valueLabel: T.net,
							hidden: (c) => c.d.companies.length < 2,
							items: (c) => c.companyItems(c.group(c.d.inv, (r) => r[R_CO], (r) => r[R_NET], (r) => c.on("br", r[R_BR]) && icOk(c, r[R_IC]))) },
						{ name: "coll", type: "gear", span: "span-8", title: mode === "selling" ? "Billed and collected" : "Billed and paid", kind: "amt", ratio: T.ratio,
							series: (c) => [
								{ label: __(T.billed), cls: "bill", rows: c.d.inv, val: (r) => r[R_NET], ok: ok(c) },
								{ label: __(T.moneyLine), cls: "coll", rows: c.d.pay, val: (r) => r[3], ok: okPay(c) },
							] },
						{ name: "branch", type: "bars", span: "span-4", title: "By branch", dim: "br", share: true, valueLabel: T.net,
							hidden: (c) => !c.d.branches.some((b) => c.co(b.co)),
							items: (c) => {
								const m = c.group(c.d.inv, (r) => r[R_BR], (r) => r[R_NET], (r) => c.co(r[R_CO]) && icOk(c, r[R_IC]));
								return [...m].filter(([, v]) => v).map(([b, v]) => ({
									val: b, cur: v,
									label: b < 0 ? __("No branch") : c.d.branches[b].label,
									sub: b < 0 ? "" : (c.d.companies[c.d.branches[b].co] || {}).abbr,
								})).filter((x) => c.on("br", x.val)).sort((a, b) => b.cur - a.cur);
							} },
					],
				},
				{
					key: "parties", zone: "cust", title: T.parties,
					cards: [
						{ name: "top", type: "bars", span: "span-6", title: T.top, max: 10, valueLabel: T.net,
							items: (c) => {
								const m = c.group(c.d.parties, (r) => r[2], (r) => r[3], okParty(c), () => null);
								const bills = c.group(c.d.parties, (r) => r[2], (r) => r[4], okParty(c), () => null);
								return [...m].filter(([, v]) => v > 0).map(([p, v]) => {
									const [code, name] = c.d.party_names[p];
									return { val: p, label: name, title: `${name} (${code})`, cur: v, tipRows: [["", __(T.net), c.esc(c.rs(v))], ["", __("Bills"), c.esc(c.num(bills.get(p)))]] };
								}).sort((a, b) => b.cur - a.cur);
							} },
						{ name: "items", type: "bars", span: "span-6", title: "Top items", max: 10, valueLabel: T.net,
							items: (c) => {
								const m = c.group(c.d.items, (r) => r[2], (r) => r[4], okItem(c), () => null);
								const qty = c.group(c.d.items, (r) => r[2], (r) => r[3], okItem(c), () => null);
								return [...m].filter(([, v]) => v > 0).map(([i, v]) => {
									const [name, uom] = c.d.item_names[i];
									return { val: i, label: name, sub: `${c.inr(qty.get(i), 0)} ${uom || ""}`, cur: v, tipRows: [["", __(T.net), c.esc(c.rs(v))], ["", __("Quantity"), c.esc(`${c.inr(qty.get(i), 0)} ${uom || ""}`)]] };
								}).sort((a, b) => b.cur - a.cur);
							} },
					],
				},
			],
			reports: { method: "avinashgroup_app.sales_purchase.dashboard.get_menu", args: { mode }, zone: T.zone, extra: (c) => (c.sel.br.size === 1 && [...c.sel.br][0] >= 0 ? { branch: c.d.branches[[...c.sel.br][0]].name } : {}) },
		});
	}

	return { mount };
})();
