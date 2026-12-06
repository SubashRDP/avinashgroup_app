// Stock dashboard at the top of the stock Stock workspace (/app/stock), built
// on board_kit.js so it looks and behaves like the CEO Dashboard. LP Gas
// movement only: out and in (Kg, shown in MT), what document moved it, from
// which warehouse and company, and what else moved. No stock in hand or value:
// the ledger's balances and valuation are not believable on these sites
// (inventory/stock_dashboard.py explains why, and a note on the page says so).
//
// Data: avinashgroup_app.inventory.stock_dashboard.get_board. Rows:
//   days  [date, co, voucher, out_kg, in_kg, entries]   gas, whole timeline
//   wh    [co, warehouse, out_kg, in_kg]               gas, picked years
//   other [co, item, out, in, entries]                 non-gas, picked years
//   voucher_types [[name, kind]]  kind 0 = sale, 1 = purchase, 2 = other
//
// Usage: avinash_stock_dashboard.mount(element)

window.avinash_stock_dashboard = (function () {
	"use strict";

	const D_DATE = 0, D_CO = 1, D_VT = 2, D_OUT = 3, D_IN = 4, D_N = 5;
	const SALE = 0, PURCHASE = 1;
	const OTHER_ITEMS_MAX = 25;
	const MT = (v) => avinash_board.fmt.mt(v);

	function mount(el) {
		const kind = (c, r) => c.d.voucher_types[r[D_VT]][1];
		const ok = (c) => (r) => c.co(r[D_CO]);
		const sold = (c) => (r) => (kind(c, r) === SALE ? r[D_OUT] : 0);
		const salesRet = (c) => (r) => (kind(c, r) === SALE ? r[D_IN] : 0);
		const bought = (c) => (r) => (kind(c, r) === PURCHASE ? r[D_IN] : 0);
		const out = (r) => r[D_OUT], inn = (r) => r[D_IN], net = (r) => r[D_IN] - r[D_OUT];
		// Own-unit quantities of other items: whole numbers stay whole.
		const qty = (c, v) => c.inr(v, Math.abs(v % 1) > 1e-9 ? 2 : 0);

		function totals(c) {
			const t = { out: 0, in: 0, sold: 0, ret: 0, bought: 0, n: 0 };
			for (const r of c.d.days) {
				if (!c.inWin(r[D_DATE]) || !c.co(r[D_CO])) continue;
				t.out += r[D_OUT]; t.in += r[D_IN]; t.n += r[D_N];
				t.sold += sold(c)(r); t.ret += salesRet(c)(r); t.bought += bought(c)(r);
			}
			return t;
		}

		return avinash_board.mount(el, {
			key: "stock",
			title: "Stock",
			method: "avinashgroup_app.inventory.stock_dashboard.get_board",
			tiles: (c) => {
				const t = totals(c), flow = (val) => c.months24(c.d.days, val, ok(c));
				return [
					{ hero: true, zone: "sales", label: __("LP Gas out"), value: c.mt(t.out), foot: `${__("In")} ${c.mt(t.in)} · ${c.num(t.n)} ${__("ledger entries")}`, spark: flow(out), sparkFmt: c.mt },
					{ zone: "sales", label: __("Gas sold"), value: c.mt(t.sold), foot: __("Out on Sales Invoices / Delivery Notes"), spark: flow(sold(c)), sparkFmt: c.mt },
					{ zone: "sales", label: __("Sales returns"), value: c.mt(t.ret), foot: t.sold ? __("{0}% of gas sold", [c.inr((t.ret / t.sold) * 100, 1)]) : "", spark: flow(salesRet(c)), sparkFmt: c.mt },
					{ zone: "buy", label: __("Gas received"), value: c.mt(t.bought), foot: __("In on Purchase Invoices / Receipts"), spark: flow(bought(c)), sparkFmt: c.mt },
					{ zone: "credit", label: __("Net change"), value: c.mt(t.in - t.out), foot: t.in >= t.out ? __("More came in than went out") : __("More went out than came in"), spark: flow(net), sparkFmt: c.mt },
				];
			},
			zones: [
				{
					key: "gas", zone: "sales", title: "Gas movement",
					label: () => __("LP Gas, metric tonnes · movement only, no stock balance"),
					cards: [
						{ name: "trend", type: "gear", span: "span-8", title: "LP Gas out and in", kind: "kg",
							series: (c) => [
								{ label: __("Out"), cls: "bill", rows: c.d.days, val: out, ok: ok(c) },
								{ label: __("In"), cls: "coll", rows: c.d.days, val: inn, ok: ok(c) },
							] },
						{ name: "company", type: "bars", span: "span-4", title: "By company", dim: "co", share: true, fmt: MT, valueLabel: "Gas out",
							hidden: (c) => c.d.companies.length < 2,
							items: (c) => {
								const outs = c.group(c.d.days, (r) => r[D_CO], out), ins = c.group(c.d.days, (r) => r[D_CO], inn);
								return c.companyItems(outs, (i) => ({
									tipRows: [["", __("Out"), c.esc(c.mt(outs.get(i) || 0))], ["", __("In"), c.esc(c.mt(ins.get(i) || 0))]],
								}));
							} },
					],
				},
				{
					key: "where", zone: "buy", title: "Where and how",
					label: () => __("Gas out; in shown under each row"),
					cards: [
						{ name: "warehouse", type: "bars", span: "span-6", title: "By warehouse", fmt: MT, valueLabel: "Gas out",
							items: (c) => {
								const outs = c.group(c.d.wh, (r) => r[1], (r) => r[2], (r) => c.co(r[0]), () => null);
								const ins = c.group(c.d.wh, (r) => r[1], (r) => r[3], (r) => c.co(r[0]), () => null);
								return [...outs.keys()].map((w) => {
									const o = outs.get(w), i = ins.get(w) || 0;
									return { val: w, label: c.d.warehouses[w], sub: `${__("in")} ${c.mt(i)}`, cur: o,
										tipRows: [["", __("Out"), c.esc(c.mt(o))], ["", __("In"), c.esc(c.mt(i))]] };
								}).filter((x) => x.cur || ins.get(x.val)).sort((a, b) => b.cur - a.cur);
							} },
						{ name: "voucher", type: "bars", span: "span-6", title: "What moved the gas", fmt: MT, valueLabel: "Gas",
							items: (c) => {
								const outs = c.group(c.d.days, (r) => r[D_VT], out, ok(c));
								const ins = c.group(c.d.days, (r) => r[D_VT], inn, ok(c));
								const what = [
									[__("sold"), __("sales return")],
									[__("purchase return"), __("purchased")],
									[__("other out"), __("other in")],
								];
								const items = [];
								c.d.voucher_types.forEach(([name, k], v) => {
									const o = outs.get(v) || 0, i = ins.get(v) || 0;
									if (o) items.push({ val: `${v}-out`, label: name, sub: `${__("Out")} · ${what[k][0]}`, cur: o });
									if (i) items.push({ val: `${v}-in`, label: name, sub: `${__("In")} · ${what[k][1]}`, cur: i });
								});
								return items.sort((a, b) => b.cur - a.cur);
							} },
					],
				},
				{
					key: "other", zone: "cust", title: "Other items",
					label: (c) => (c.multiYear ? c.picked.join(" + ") : c.picked[0]),
					cards: [
						{ name: "items", type: "table", span: "span-8", title: "Other items moved, each in its own unit",
							empty: "Only gas moved in this period.",
							rows: (c) => {
								const m = new Map();
								for (const r of c.d.other) {
									if (!c.co(r[0])) continue;
									const v = m.get(r[1]) || [0, 0, 0];
									v[0] += r[2]; v[1] += r[3]; v[2] += r[4];
									m.set(r[1], v);
								}
								const all = [...m].sort((a, b) => b[1][2] - a[1][2]);
								const rows = all.slice(0, OTHER_ITEMS_MAX).map(([i, [o, n]]) => {
									const [code, name, uom] = c.d.items[i];
									return [`<span title="${c.esc(code)}">${c.esc(name)}</span>`, c.esc(uom), o ? qty(c, o) : "—", n ? qty(c, n) : "—"];
								});
								if (all.length > OTHER_ITEMS_MAX) rows.push([`<span class="ceo-muted">${c.esc(__("{0} more items", [all.length - OTHER_ITEMS_MAX]))}</span>`, "", "", ""]);
								return { headers: [__("Item"), __("Unit"), __("Out"), __("In")], rows };
							} },
						{ name: "note", type: "html", span: "span-4", title: "Why no stock balance?",
							render: (c) => `<p class="board-note">${c.esc(__("Gas is issued from stock on every sale, but most gas purchases are not received into stock, so the ledger's stock in hand runs far below zero, and sales carry no stock value. This page shows only what moved. For balances, use the Stock Balance report."))}</p>` },
					],
				},
			],
			reports: { method: "avinashgroup_app.inventory.stock_dashboard.get_menu", args: {}, zone: "sales" },
		});
	}

	return { mount };
})();
