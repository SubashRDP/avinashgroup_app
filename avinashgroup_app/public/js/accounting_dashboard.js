// Accounting dashboard at the top of the stock Accounting workspace
// (/app/accounting), built on board_kit.js so it looks and behaves like the
// CEO Dashboard. Money in and out (Payment Entries), Journal Entries by JV
// Type, the bank / cash accounts and parties the money moved through, and the
// cash and bank balances (a second call, so the page does not wait for the
// ledger).
//
// Data: avinashgroup_app.accounting.accounting_dashboard.get_board (one answer
// per fiscal-year pick, read through get_list so permissions apply) and
// get_balances. Rows (see accounting_dashboard.py; kind 0 = Receive, 1 = Pay,
// 2 = Internal Transfer):
//   pe [date, co, br, kind, amount, entries], jv [date, co, br, jv_type, entries, debit],
//   accounts [co, br, kind, account, amount, entries], parties [co, br, kind, party, amount, entries],
//   extra.bal.accounts [co, cash_or_bank, label, account, balance].
//
// Usage: avinash_accounting_dashboard.mount(element)

window.avinash_accounting_dashboard = (function () {
	"use strict";

	const RECEIVE = 0, PAY = 1, TRANSFER = 2;
	const CASH = 0;

	function mount(el) {
		// Day rows: [date, co, br, ...]; picked-year lists: [co, br, ...].
		const okDay = (c) => (r) => c.co(r[1]) && c.on("br", r[2]);
		const okList = (c) => (r) => c.co(r[0]) && c.on("br", r[1]);
		const kindDay = (c, kind) => { const ok = okDay(c); return (r) => r[3] === kind && ok(r); };
		const kindList = (c, kind) => { const ok = okList(c); return (r) => r[2] === kind && ok(r); };

		function totals(c) {
			const t = { amt: [0, 0, 0], n: [0, 0, 0], jv: 0, jvDebit: 0 };
			const ok = okDay(c);
			for (const r of c.d.pe) if (c.inWin(r[0]) && ok(r)) { t.amt[r[3]] += r[4]; t.n[r[3]] += r[5]; }
			for (const r of c.d.jv) if (c.inWin(r[0]) && ok(r)) { t.jv += r[4]; t.jvDebit += r[5]; }
			const payers = new Set(), payees = new Set(), okL = okList(c);
			for (const r of c.d.parties) if (okL(r) && r[4]) (r[2] === RECEIVE ? payers : payees).add(r[3]);
			t.payers = payers.size;
			t.payees = payees.size;
			t.net = t.amt[RECEIVE] - t.amt[PAY];
			return t;
		}

		// Balances by company pick only: a bank account belongs to a company, not a branch.
		function balances(c) {
			const rows = ((c.extra.bal || {}).accounts || []).filter((r) => c.co(r[0]));
			const cash = rows.filter((r) => r[1] === CASH).reduce((a, r) => a + r[4], 0);
			const bank = rows.filter((r) => r[1] !== CASH).reduce((a, r) => a + r[4], 0);
			return { rows, cash, bank };
		}

		// Bar list of one kind (Receive / Pay) from a picked-year list, keyed by column 3.
		function listItems(c, rows, kind, label) {
			const ok = kindList(c, kind), noDate = () => null;
			const amt = c.group(rows, (r) => r[3], (r) => r[4], ok, noDate);
			const n = c.group(rows, (r) => r[3], (r) => r[5], ok, noDate);
			return [...amt].filter(([, v]) => v > 0).map(([k, v]) => ({
				...label(k), cur: v,
				tipRows: [["", __("Amount"), c.esc(c.rs(v))], ["", __("Entries"), c.esc(c.num(n.get(k)))]],
			})).sort((a, b) => b.cur - a.cur);
		}
		const accountLabel = (c) => (k) => { const [name, label] = c.d.account_names[k]; return { val: k, label, title: name }; };
		const partyLabel = (c) => (k) => { const [ptype, party, pname] = c.d.party_names[k]; return { val: k, label: pname, sub: ptype, title: `${pname} (${party})` }; };

		return avinash_board.mount(el, {
			key: "accounting",
			title: "Accounting",
			method: "avinashgroup_app.accounting.accounting_dashboard.get_board",
			args: {},
			extras: [{ key: "bal", method: "avinashgroup_app.accounting.accounting_dashboard.get_balances" }],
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
				const t = totals(c);
				const flow = (rows, val, ok) => c.months24(rows, val, ok);
				const bal = c.extra.bal && !c.extra.bal.failed ? balances(c) : null;
				const transfer = t.n[TRANSFER] ? ` · ${__("Transfers")} ${c.rs(t.amt[TRANSFER])}` : "";
				return [
					{ hero: true, zone: "money", label: __("Money received"), value: c.rs(t.amt[RECEIVE]), foot: `${c.cnt(t.n[RECEIVE], "receipt")} · ${c.cnt(t.payers, "payer")}`,
						spark: flow(c.d.pe, (r) => r[4], kindDay(c, RECEIVE)), sparkFmt: c.rs },
					{ zone: "money", label: __("Money paid"), value: c.rs(t.amt[PAY]), foot: `${c.cnt(t.n[PAY], "payment")} · ${c.cnt(t.payees, "payee")}`,
						spark: flow(c.d.pe, (r) => r[4], kindDay(c, PAY)), sparkFmt: c.rs },
					{ zone: "money", label: __("Net flow"), value: c.rs(t.net), foot: (t.net >= 0 ? __("More came in") : __("More went out")) + transfer,
						spark: flow(c.d.pe, (r) => (r[3] === RECEIVE ? r[4] : r[3] === PAY ? -r[4] : 0), okDay(c)), sparkFmt: c.rs },
					{ zone: "credit", label: __("Journal entries"), value: c.num(t.jv), foot: `${__("Total debit")} ${c.rs(t.jvDebit)}`,
						spark: flow(c.d.jv, (r) => r[4], okDay(c)), sparkFmt: c.num },
					c.extra.bal
						? { zone: "cust", label: __("Cash and bank"), value: bal ? c.rs(bal.cash + bal.bank) : "—", foot: bal ? `${__("Cash")} ${c.rs(bal.cash)} · ${__("Bank")} ${c.rs(bal.bank)}` : __("Could not be read.") }
						: { zone: "cust", label: __("Cash and bank"), loading: true },
				];
			},
			zones: [
				{
					key: "money", zone: "money", title: "Money in and out",
					hidden: (c) => !c.d.can_read_pe,
					cards: [
						{ name: "flow", type: "gear", span: "span-8", title: "Received and paid", kind: "amt", ratio: "Paid / received",
							series: (c) => [
								{ label: __("Received"), cls: "bill", rows: c.d.pe, val: (r) => r[4], ok: kindDay(c, RECEIVE) },
								{ label: __("Paid"), cls: "coll", rows: c.d.pe, val: (r) => r[4], ok: kindDay(c, PAY) },
							] },
						{ name: "company", type: "bars", span: "span-4", title: "By company", dim: "co", share: true, valueLabel: "Received",
							hidden: (c) => c.d.companies.length < 2,
							items: (c) => {
								const okBr = (kind) => (r) => r[3] === kind && c.on("br", r[2]);
								const received = c.group(c.d.pe, (r) => r[1], (r) => r[4], okBr(RECEIVE));
								const paid = c.group(c.d.pe, (r) => r[1], (r) => r[4], okBr(PAY));
								return c.companyItems(received, (i) => ({
									tipRows: [["", __("Received"), c.esc(c.rs(received.get(i) || 0))], ["", __("Paid"), c.esc(c.rs(paid.get(i) || 0))]],
								}));
							} },
						{ name: "net", type: "gear", span: "span-8", title: "Net flow", kind: "amt",
							series: (c) => [{ label: __("Net flow"), cls: "cur", rows: c.d.pe, val: (r) => (r[3] === RECEIVE ? r[4] : r[3] === PAY ? -r[4] : 0), ok: okDay(c) }] },
						{ name: "branch", type: "bars", span: "span-4", title: "By branch", dim: "br", share: true, valueLabel: "Received",
							hidden: (c) => !c.d.branches.some((b) => c.co(b.co)),
							items: (c) => {
								const m = c.group(c.d.pe, (r) => r[2], (r) => r[4], (r) => r[3] === RECEIVE && c.co(r[1]));
								return [...m].filter(([, v]) => v).map(([b, v]) => ({
									val: b, cur: v,
									label: b < 0 ? __("No branch") : c.d.branches[b].label,
									sub: b < 0 ? "" : (c.d.companies[c.d.branches[b].co] || {}).abbr,
								})).filter((x) => c.on("br", x.val)).sort((a, b) => b.cur - a.cur);
							} },
					],
				},
				{
					key: "accounts", zone: "credit", title: "Accounts and journals",
					cards: [
						{ name: "acc_in", type: "bars", span: "span-4", title: "Money came into", valueLabel: "Received", hidden: (c) => !c.d.can_read_pe,
							items: (c) => listItems(c, c.d.accounts, RECEIVE, accountLabel(c)) },
						{ name: "acc_out", type: "bars", span: "span-4", title: "Money went out of", valueLabel: "Paid", hidden: (c) => !c.d.can_read_pe,
							items: (c) => listItems(c, c.d.accounts, PAY, accountLabel(c)) },
						{ name: "balances", type: "html", span: "span-4", title: "Cash and bank balance", needs: "bal",
							titleFn: (c) => (c.sel.br.size ? __("Cash and bank balance · all branches") : __("Cash and bank balance")),
							render: (c, kit) => {
								const b = balances(c);
								if (!b.rows.length) return `<div class="ceo-empty">${__("No cash or bank balance.")}</div>`;
								const head = [{ val: "cash", label: __("Cash in hand"), cur: b.cash }, { val: "bank", label: __("Bank"), cur: b.bank }];
								const accounts = b.rows.slice(0, 8).map((r) => ({ val: r[3], label: r[2], sub: c.companies[r[0]].abbr, title: r[3], cur: r[4] }));
								const more = b.rows.length > 8 ? `<div class="ceo-empty small">${__("+{0} more accounts", [b.rows.length - 8])}</div>` : "";
								// Biggest balances first by size; a negative one shows its figure with no bar.
								return kit.barList(head, {}) + `<div class="ceo-subh">${__("Biggest balances")}</div>` + kit.barList(accounts, {}) + more
									+ `<div class="ceo-note">${__("As in the ledger, up to today.")}</div>`;
							} },
						{ name: "jv_trend", type: "gear", span: "span-8", title: "Journal entries", kind: "count", hidden: (c) => !c.d.can_read_je,
							series: (c) => [{ label: __("Journal entries"), cls: "cur", rows: c.d.jv, val: (r) => r[4], ok: okDay(c) }] },
						{ name: "jv_types", type: "bars", span: "span-4", title: "Journal entries by JV type", fmt: (v) => avinash_board.fmt.num(v), valueLabel: "Entries", hidden: (c) => !c.d.can_read_je,
							// Bars by number of entries: a few huge opening / contra entries
							// would flatten every other type if bars went by amount.
							items: (c) => {
								const ok = okDay(c);
								const n = c.group(c.d.jv, (r) => r[3], (r) => r[4], ok), debit = c.group(c.d.jv, (r) => r[3], (r) => r[5], ok);
								return [...n].filter(([, v]) => v).map(([k, v]) => ({
									val: k, label: c.d.jv_types[k], sub: c.rs(debit.get(k)), cur: v,
									tipRows: [["", __("Entries"), c.esc(c.num(v))], ["", __("Total debit"), c.esc(c.rs(debit.get(k)))]],
								})).sort((a, b) => b.cur - a.cur);
							} },
					],
				},
				{
					key: "parties", zone: "cust", title: "Payers and payees",
					hidden: (c) => !c.d.can_read_pe,
					cards: [
						{ name: "payers", type: "bars", span: "span-6", title: "Top payers", max: 10, valueLabel: "Received",
							items: (c) => listItems(c, c.d.parties, RECEIVE, partyLabel(c)) },
						{ name: "payees", type: "bars", span: "span-6", title: "Top payees", max: 10, valueLabel: "Paid",
							items: (c) => listItems(c, c.d.parties, PAY, partyLabel(c)) },
					],
				},
			],
			reports: {
				method: "avinashgroup_app.accounting.accounting_dashboard.get_menu", args: {}, zone: "money",
				extra: (c) => (c.sel.br.size === 1 && [...c.sel.br][0] >= 0 ? { branch: c.d.branches[[...c.sel.br][0]].name } : {}),
			},
		});
	}

	return { mount };
})();
