// Board kit: the CEO Dashboard's look and behaviour for every module
// dashboard (Selling, Buying, Accounting, Stock, Payroll, HR), so they read as
// one product made by one hand.
//
// Same as the CEO Dashboard (public/js/ceo_dashboard.js), on purpose:
//   - the same stylesheet (css/ceo_dashboard.css, everything under .ceo), so
//     colours, tiles, cards, zones, tooltips and dark mode are identical;
//   - the server sends one answer per fiscal-year pick (day rows, the
//     timeline, the companies) and every click is computed here in memory;
//   - the filter bar: Fiscal year (tick several to add them together),
//     Company (tick several), a chip per pick with "Clear all", the section
//     strip, the period on screen and when the figures were read;
//   - top tiles: label, large figure with a small unit, one line of facts, a
//     24-month sparkline; figures run up from zero when they change;
//   - time charts with the gear (Year / Quarterly / Monthly / Daily), a click on
//     a bar opens it one unit down with "‹ Back" and crumbs, a funnel button for
//     Bars / Line / Pie and a Table button;
//   - bar lists with a share bar: a click picks (filters by) that row, the
//     picked ones stay, the rest fall away; "Show all N" past eight rows.
//
// Not copied: the CEO's comparison badges (off there too), URL state (these
// boards sit on stock workspaces whose URL is not ours), the Map screen and the
// CEO's own cards. Each dashboard is a small spec (see README in
// board_kit/README.md):
//
//   avinash_board.mount(el, {
//     key: "selling", title: "Selling",
//     method: "avinashgroup_app.sales_purchase.dashboard.get_board", args: { mode: "selling" },
//     extras: [{ key: "bal", method, args }],      // later calls, after the page is drawn
//     dims: { br: { label: "Branch", name: (v, ctx) => ..., picker: true, items: (ctx) => [...] } },
//     tiles: (ctx) => [{ zone, label, value, foot, spark, sparkFmt, hero, loading }],
//     zones: [{ key, zone, title, kpis: (ctx) => tiles, cards: [card, ...] }],
//     reports: { method, args },                   // the Reports card at the bottom
//   })
//
// Card types: "gear" (time chart), "bars" (bar list), "table", "html". See
// renderCard below for what each takes.

window.avinash_board = (function () {
	"use strict";

	// The gear on each time chart, as on the CEO Dashboard (Weekly removed there too).
	const GEAR = [["year", "Year", "Year"], ["quarter", "Quarterly", "Qtr"], ["month", "Monthly", "Month"], ["day", "Daily", "Day"]];
	const GEAR_CHILD = { year: "quarter", quarter: "month", month: "day" };
	const GEAR_WHEEL_GAP = 180;   // ms between wheel steps, so one flick moves one notch
	const PIE_MAX = 12;           // more slices than months in a year cannot be read as a pie
	const MAX_FYS = 6;            // board_kit/timeline.py MAX_PICKED
	const FY_APPLY_DELAY = 120;   // ticks applied this long after the last one (CEO value)
	const MEMO_MS = 10 * 60 * 1000;   // answers kept in the page this long (CEO value)
	const NEG_AXIS_MIN = 0.05;
	const BAR_LABELS_MAX = 14;
	const FEW_BARS = 6;
	const COMPANY_LIST_MAX = 8, SHARE_PARTS_MAX = 6;
	const WEEKDAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
	// Three letters, except Ashwin and Ashadh, which would both be "Ash".
	const MONTH_SHORT = { Ashwin: "Asoj", Ashoj: "Asoj", Asoj: "Asoj", Ashadh: "Asar", Ashad: "Asar", Asar: "Asar", Asadh: "Asar" };

	// ------------------------------------------------------------ formatting (CEO's)
	const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
	const inr = (v, d = 0) => Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d });
	function rs(v) {
		const a = Math.abs(v || 0), sign = v < 0 ? "−" : "";
		if (a >= 1e7) return `${sign}Rs ${inr(a / 1e7, a >= 1e9 ? 0 : 2)} Cr`;
		if (a >= 1e5) return `${sign}Rs ${inr(a / 1e5, 1)} L`;
		return `${sign}Rs ${inr(a)}`;
	}
	function mt(kg) {
		const t = (kg || 0) / 1000, a = Math.abs(t);
		return `${t < 0 ? "−" : ""}${inr(a, a < 10 ? 1 : 0)} MT`;
	}
	const num = (v) => inr(v);
	const cnt = (n, word) => `${inr(n)} ${n === 1 ? __(word) : __(word + "s")}`;
	const FMT = { amt: rs, kg: mt, count: num };
	function axisNum(v, kind, exact) {
		const a = Math.abs(v), dp = (x, d) => (!exact ? d : Math.abs(x - Math.round(x)) < 1e-9 ? 0 : Math.abs(x * 10 - Math.round(x * 10)) < 1e-9 ? 1 : 2);
		if (kind === "amt") return a >= 1e7 ? `${inr(v / 1e7, dp(v / 1e7, a >= 1e8 || v === 0 ? 0 : 1))} Cr` : a >= 1e5 ? `${inr(v / 1e5, dp(v / 1e5, 0))} L` : inr(v);
		if (kind === "count") return inr(v, exact ? dp(v, 0) : 0);
		const t = v / 1000;
		return Math.abs(t) >= 10000 ? `${inr(t / 1000, dp(t / 1000, 0))}K` : inr(t, dp(t, 0));
	}
	// "43,541 MT" -> 43,541 with a small MT; "Rs 508 Cr" -> small Rs, 508, small Cr.
	function bigNum(v) {
		const m = /^(−?)(Rs )?([\d,.]+)( [A-Za-z]+)?$/.exec(String(v));
		if (!m) return esc(v);
		return `${m[1]}${m[2] ? `<small class="pre">Rs</small>` : ""}<span class="ceo-num">${m[3]}</span>${m[4] ? `<small>${m[4].trim()}</small>` : ""}`;
	}
	function niceTicks(lo, hi, count = 4) {
		if (!(hi > lo)) hi = lo + 1;
		const raw = (hi - lo) / count, mag = Math.pow(10, Math.floor(Math.log10(raw)));
		const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || 10 * mag;
		const out = [];
		for (let v = Math.floor(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(v);
		if (out[out.length - 1] < hi) out.push(out[out.length - 1] + step);
		return out;
	}
	const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 86400000);
	const isoAdd = (iso, n) => new Date(Date.parse(iso + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);
	const dow = (iso) => new Date(iso + "T00:00:00Z").getUTCDay();
	const minIso = (a, b) => (a < b ? a : b), maxIso = (a, b) => (a > b ? a : b);
	function roundTop(x, y, w, h, r) {
		if (!(h > 0)) return "";
		r = Math.min(r, w / 2, h);
		return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
	}
	const fyNum = (f) => parseInt(f, 10);
	const fyCmp = (a, b) => fyNum(a) - fyNum(b);
	const ICON_PRINT = `<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M4 6V2h8v4M4 12H2.5A1.5 1.5 0 0 1 1 10.5v-3A1.5 1.5 0 0 1 2.5 6h11A1.5 1.5 0 0 1 15 7.5v3a1.5 1.5 0 0 1-1.5 1.5H12M4 9.5h8V14H4z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg>`;
	const ICON_REFRESH = `<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M13.5 7.5a5.5 5.5 0 1 0-1.6 3.9M13.5 2.5v5h-5" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
	const ICON_FUNNEL = `<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M1.5 2.5h13L9.5 8.6V13l-3 1.6V8.6z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>`;

	// ------------------------------------------------------------ the board
	function mount(root, spec) {
		const dimKeys = ["co", ...Object.keys(spec.dims || {})];
		const st = {
			data: null,
			extra: {},          // answers of spec.extras, by key
			fys: [],            // picked fiscal years (oldest first); empty = the server's default
			fyDraft: null, fyOpen: false, fyTimer: null,
			dd: null, ddSearch: "",   // the open dropdown (a dim key) and its search text
			sel: Object.fromEntries(dimKeys.map((k) => [k, new Set()])),
			sw: Object.fromEntries(Object.entries(spec.switches || {}).map(([k, w]) => [k, w.def])),   // switch key -> picked value
			want: Object.fromEntries(dimKeys.map((k) => [k, new Set()])),   // picks carried over a reload, by stable key
			tables: new Set(),
			shape: {},          // card name -> "bar" | "line" | "pie" where it differs from the card's own
			pop: null,          // the card whose funnel panel is open
			grain: {}, drill: {}, gearB: {},
			showAll: {},
			tips: [],
			gen: 0,
			drawer: null,
			reports: null, repQ: "",
		};
		const cards = {};
		(spec.zones || []).forEach((z) => (z.cards || []).forEach((c) => { cards[c.name] = c; if (c.type === "gear") { st.grain[c.name] = c.grain || "month"; st.drill[c.name] = []; } }));

		root.classList.add("ceo-host", "board-host");
		root.innerHTML = `<div class="ceo board" data-board="${esc(spec.key)}" role="region" aria-label="${esc(__(spec.title))}">
			<div class="ceo-filters" data-slot="filters"></div>
			<div class="ceo-chips" data-slot="chips" hidden></div>
			<div data-slot="main">${skeleton()}</div>
			<aside class="ceo-drawer" data-slot="drawer" hidden aria-label="${esc(__("Details"))}"></aside>
			<div class="ceo-tip" role="tooltip" hidden></div>
			<svg class="ceo-defs" width="0" height="0" aria-hidden="true" focusable="false"><defs>
				<linearGradient id="ceo-g-cur" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="g-cur-a"/><stop offset="1" class="g-cur-b"/></linearGradient>
				<linearGradient id="ceo-g-coll" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="g-coll-a"/><stop offset="1" class="g-coll-b"/></linearGradient>
				<linearGradient id="ceo-g-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="g-area-a"/><stop offset="1" class="g-area-b"/></linearGradient>
			</defs></svg>
		</div>`;
		const $ = (sel) => root.querySelector(sel);
		const slot = (n) => root.querySelector(`[data-slot="${n}"]`);
		const tipEl = $(".ceo-tip");

		function skeleton() {
			const b = (cls) => `<div class="ceo-skel ${cls}"></div>`;
			return `<div class="ceo-kpis six five">${b("kpi hero")}${b("kpi")}${b("kpi")}${b("kpi")}${b("kpi")}</div><div class="ceo-grid">${b("span-8 tall")}${b("span-4 tall")}${b("span-12 tall")}</div>`;
		}

		// -------------------------------------------------------- timeline
		const D = () => st.data;
		const NM = () => D().years.length * 12;
		const monthName = (m) => D().months[((m % 12) + 12) % 12];
		const monthShort = (m) => MONTH_SHORT[monthName(m)] || monthName(m).slice(0, 3);
		const yearOf = (m) => D().years[Math.floor(m / 12)] || "";
		function bsYear(m) {   // "83/84" -> 2083 for Shrawan..Chaitra, 2084 for Baisakh..Ashadh
			const y = 2000 + parseInt(yearOf(m), 10);
			return isNaN(y) ? "" : y + (m % 12 >= 9 ? 1 : 0);
		}
		const monthLabel = (m, short) => `${short ? monthShort(m) : monthName(m)} ${bsYear(m)}`;
		// AD date -> { m: timeline month, day: BS day }, memoised; null off the timeline.
		const dayMemo = new Map();
		function bsDay(iso) {
			let x = dayMemo.get(iso);
			if (x !== undefined) return x;
			const mb = D().month_bounds;
			let lo = 0, hi = mb.length - 1;
			x = null;
			while (lo <= hi) {
				const mid = (lo + hi) >> 1;
				if (iso < mb[mid][0]) hi = mid - 1;
				else if (iso > mb[mid][1]) lo = mid + 1;
				else { x = { m: mid, day: daysBetween(mb[mid][0], iso) + 1 }; break; }
			}
			dayMemo.set(iso, x);
			return x;
		}
		const bsShort = (iso) => { const x = bsDay(iso); return x ? `${x.day} ${monthName(x.m)}` : iso; };
		const fullBs = (iso) => { const x = bsDay(iso); return x ? `${x.day} ${monthName(x.m)} ${bsYear(x.m)}` : iso; };
		const PM = () => { const x = bsDay(D().through); return x ? x.m : NM() - 1; };
		const partMonth = () => D().through < D().month_bounds[PM()][1];
		const picked = () => (st.fys.length ? st.fys : D().picked);
		const multiYear = () => picked().length > 1;
		const pickedIdx = () => picked().map((f) => D().years.indexOf(f)).filter((y) => y >= 0);
		// Inside the picked fiscal years, up to "data through".
		function inWin(iso) {
			if (!iso || iso > D().through) return false;
			const x = bsDay(iso);
			return !!x && pickedIdx().includes(Math.floor(x.m / 12));
		}
		function windowDates() {
			const ys = pickedIdx().sort((a, b) => a - b), mb = D().month_bounds;
			if (!ys.length) return [D().through, D().through];
			return [mb[ys[0] * 12][0], minIso(mb[ys[ys.length - 1] * 12 + 11][1], D().through)];
		}

		// -------------------------------------------------------- selection
		const on = (dim, v, skip = "") => !st.sel[dim] || !st.sel[dim].size || skip.split(",").includes(dim) || st.sel[dim].has(v);
		const co = (i, skip = "") => on("co", i, skip);
		const narrowed = () => dimKeys.some((k) => st.sel[k].size);
		const dimState = (dim, val) => (!dim || !st.sel[dim] || !st.sel[dim].size ? "" : st.sel[dim].has(val) ? "is-sel" : "is-dim");
		function toggle(dim, val, additive) {
			const set = st.sel[dim];
			if (!set) return;
			if (additive) set.has(val) ? set.delete(val) : set.add(val);
			else if (set.size === 1 && set.has(val)) set.clear();
			else { set.clear(); set.add(val); }
			render(true);
		}
		const dimLabel = (dim) => (dim === "co" ? __("Company") : __(spec.dims[dim].label));
		const dimName = (dim, v) => (dim === "co" ? (D().companies[v] || {}).abbr || v : spec.dims[dim].name(v, ctx()));
		// A pick is kept by a stable key over a reload (lists are rebuilt per answer).
		const dimKeyOf = (dim, v) => (dim === "co" ? (D().companies[v] || {}).abbr : spec.dims[dim].key ? spec.dims[dim].key(v, ctx()) : v);
		const dimFromKey = (dim, k) => {
			if (dim === "co") { const i = D().companies.findIndex((c) => c.abbr === k); return i < 0 ? null : i; }
			return spec.dims[dim].fromKey ? spec.dims[dim].fromKey(k, ctx()) : k;
		};

		// -------------------------------------------------------- the context a spec reads
		let ctxCache = null;
		function ctx() {
			if (ctxCache && ctxCache.gen === st.renderGen) return ctxCache;
			const c = {
				gen: st.renderGen,
				d: D(), extra: st.extra, sel: st.sel, sw: st.sw, picked: picked(), multiYear: multiYear(),
				inWin, on, co, narrowed, windowDates, bsDay, fullBs, monthLabel, monthName,
				rs, mt, num, inr, cnt, esc,
				companies: D().companies,
				// Sum of val(r) over rows in the window that pass ok(r).
				sum(rows, val, ok = () => true, date = (r) => r[0]) {
					let t = 0;
					for (const r of rows || []) if (inWin(date(r)) && ok(r)) t += val(r);
					return t;
				},
				// Map key -> sum over rows in the window (rows with no date: every row).
				group(rows, key, val, ok = () => true, date = (r) => r[0]) {
					const out = new Map();
					for (const r of rows || []) { const dt = date(r); if ((dt == null || inWin(dt)) && ok(r)) { const k = key(r); out.set(k, (out.get(k) || 0) + val(r)); } }
					return out;
				},
				// The 24 months up to "data through", for a tile's sparkline. A flow
				// leaves the part month off (its total is always low); a balance keeps it.
				months24(rows, val, ok = () => true, { flow = true, date = (r) => r[0] } = {}) {
					const pm = PM(), from = pm - 23, out = new Array(24).fill(0);
					for (const r of rows || []) { const x = bsDay(date(r)); if (x && x.m >= from && x.m <= pm && date(r) <= D().through && ok(r)) out[x.m - from] += val(r); }
					if (flow && partMonth()) out[23] = null;
					return out;
				},
				// Company bar-list items from a Map company index -> value.
				companyItems(map, extra = () => ({})) {
					return D().companies.map((cmp, i) => ({ val: i, label: cmp.abbr, sub: cmp.name, title: cmp.name, cur: map.get(i) || 0, ...extra(i) }))
						.filter((x) => x.cur && co(x.val)).sort((a, b) => b.cur - a.cur);
				},
			};
			ctxCache = c;
			return c;
		}

		// -------------------------------------------------------- tooltip
		function tip(html) { st.tips.push(html); return st.tips.length - 1; }
		function showTip(el, ev) {
			const i = el.getAttribute("data-tip");
			if (i == null || st.tips[i] == null) return hideTip();
			tipEl.innerHTML = st.tips[i];
			tipEl.hidden = false;
			const host = $(".ceo").getBoundingClientRect();
			let x, y;
			if (ev && ev.clientX != null && ev.type !== "focusin") { x = ev.clientX; y = ev.clientY; }
			else { const b = el.getBoundingClientRect(); x = b.left + b.width / 2; y = b.top; }
			const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
			let left = x - host.left + 16, top = y - host.top - h - 14;
			if (left + w > host.width - 4) left = x - host.left - w - 16;
			if (top < 0) top = y - host.top + 20;
			tipEl.style.left = `${Math.max(4, left)}px`;
			tipEl.style.top = `${top}px`;
		}
		function hideTip() { tipEl.hidden = true; }
		function tipRows(title, rows) {
			return `<div class="ceo-tip-title">${esc(title)}</div>` + rows.map(([key, label, value]) =>
				`<div class="ceo-tip-row"><span class="ceo-key ${key || ""}"></span><strong>${value}</strong><span>${esc(label)}</span></div>`).join("");
		}

		// -------------------------------------------------------- events
		root.addEventListener("click", (ev) => {
			const act = ev.target.closest("[data-act]");
			if (act) {
				const a = act.dataset.act, v = act.dataset.val;
				if (a === "rep-link") return;   // a plain link to a report: let the browser open it
				ev.preventDefault();
				if (a === "gear") setGear(act.closest("[data-gear]")?.dataset.gear, v);
				else if (a === "gdrill") gearDrill(act.dataset.name, +v);
				else if (a === "gback") gearBack(act.dataset.name);
				else if (a === "gcrumb") gearBack(act.dataset.name, +v);
				else if (a === "reset") { dimKeys.forEach((k) => st.sel[k].clear()); render(true); }
				else if (a === "unsel") { const dim = act.dataset.dim; st.sel[dim].delete(dim === "co" ? +v : parseVal(dim, v)); render(true); }
				else if (a === "table") { const n = act.dataset.name; st.tables.has(n) ? st.tables.delete(n) : st.tables.add(n); renderCard(n); syncTableButtons(); }
				else if (a === "copts") { st.pop = st.pop === v ? null : v; renderPop(); }
				else if (a === "shape") { st.shape[act.dataset.name] = v; renderCard(act.dataset.name); renderPop(); }
				else if (a === "show-all") { st.showAll[v] = !st.showAll[v]; renderCard(v); }
				else if (a === "sw") { st.sw[act.dataset.key] = v; render(true); }
				else if (a === "print") window.print();
				else if (a === "refresh") { load(true); }
				else if (a === "fy-toggle") { st.fyOpen = !st.fyOpen; st.dd = null; renderFilters(); }
				else if (a === "fy-pick") {
					const cur = st.fyDraft || picked().slice();
					const next = cur.includes(v) ? cur.filter((f) => f !== v) : [...cur, v].slice(0, MAX_FYS);
					if (!next.length) return;   // at least one year stays ticked
					st.fyDraft = next;
					renderFilters();
					clearTimeout(st.fyTimer);
					st.fyTimer = setTimeout(() => { st.fyTimer = null; applyFys(); }, FY_APPLY_DELAY);
				}
				else if (a === "dd-toggle") { st.dd = st.dd === v ? null : v; st.ddSearch = ""; st.fyOpen = false; renderFilters(); if (st.dd) { const i = root.querySelector(".ceo-ddsearch"); i && i.focus(); } }
				else if (a === "dd-close") { st.dd = null; renderFilters(); }
				else if (a === "dd-all") { st.sel[v].clear(); st.dd = null; render(true); }
				else if (a === "dd-pick") { const dim = act.dataset.dim, x = dim === "co" ? +v : parseVal(dim, v); st.sel[dim].has(x) ? st.sel[dim].delete(x) : st.sel[dim].add(x); render(true); }
				else if (a === "goto") { const t = root.querySelector(`[data-anchor="${v}"]`); t && t.scrollIntoView({ behavior: "smooth", block: "start" }); }
				else if (a === "drill") openDrawer(act.dataset.kind, act.dataset.val);
				else if (a === "close-drawer") closeDrawer();
				else if (a === "open-doc") frappe.set_route("Form", act.dataset.doctype, v);
				return;
			}
			const m = ev.target.closest("[data-dim]");
			if (m && m.dataset.dim) { ev.preventDefault(); toggle(m.dataset.dim, parseVal(m.dataset.dim, m.dataset.val), ev.ctrlKey || ev.metaKey || ev.shiftKey); }
		});
		// Dim values travel through data-val as text: companies and numeric dims back to numbers.
		const parseVal = (dim, v) => (dim === "co" || (spec.dims[dim] && spec.dims[dim].numeric !== false) ? +v : v);
		document.addEventListener("pointerdown", (ev) => {
			if (!root.isConnected) return;
			if (st.dd && !ev.target.closest(".ceo-dd")) { st.dd = null; st.data && renderFilters(); }
			if (st.fyOpen && !ev.target.closest("[data-dd='fy']")) { st.fyOpen = false; st.data && renderFilters(); }
			if (st.pop && !ev.target.closest(".ceo-optwrap")) { st.pop = null; renderPop(); }
		});
		root.addEventListener("keydown", (ev) => {
			if (ev.key === "Escape") {
				if (st.dd) { st.dd = null; renderFilters(); return; }
				if (st.fyOpen) { st.fyOpen = false; renderFilters(); return; }
				if (st.pop) { st.pop = null; renderPop(); return; }
				if (st.drawer) { closeDrawer(); return; }
			}
			const gb = ev.target.closest("[data-gear]");
			if (gb) {
				const dir = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key];
				if (dir) { ev.preventDefault(); stepGear(gb.dataset.gear, dir); root.querySelector(`[data-gear="${gb.dataset.gear}"] [aria-checked='true']`)?.focus(); return; }
			}
			if (ev.key !== "Enter" && ev.key !== " ") return;
			const m = ev.target.closest("[data-dim]");
			if (m && m.dataset.dim && !ev.target.closest("input,select,button")) { ev.preventDefault(); toggle(m.dataset.dim, parseVal(m.dataset.dim, m.dataset.val), ev.ctrlKey || ev.metaKey || ev.shiftKey); }
		});
		let gearWheelAt = 0;
		root.addEventListener("wheel", (ev) => {
			if (!ev.target.closest("[data-gear]")) return;
			ev.preventDefault();
			const t = Date.now();
			if (t - gearWheelAt < GEAR_WHEEL_GAP || Math.abs(ev.deltaY || ev.deltaX) < 1) return;
			gearWheelAt = t;
			stepGear(ev.target.closest("[data-gear]").dataset.gear, (ev.deltaY || ev.deltaX) > 0 ? 1 : -1);
		}, { passive: false });
		// Drag the gear's thumb: it follows the pointer notch by notch; let go to apply.
		root.addEventListener("pointerdown", (ev) => {
			const box = ev.target.closest("[data-gear]");
			if (!box || ev.button !== 0) return;
			const g = gearsOf(box.dataset.gear);
			const notch = (x) => { const r = box.getBoundingClientRect(); return Math.max(0, Math.min(g.length - 1, Math.floor(((x - r.left) / r.width) * g.length))); };
			let j = null;
			const move = (e) => { const n = notch(e.clientX); if (n !== j) { j = n; box.style.setProperty("--i", n); } };
			const up = () => { document.removeEventListener("pointermove", move); document.removeEventListener("pointerup", up); box.classList.remove("is-drag"); if (j != null) setGear(box.dataset.gear, g[j][0]); };
			box.classList.add("is-drag");
			document.addEventListener("pointermove", move);
			document.addEventListener("pointerup", up);
		});
		root.addEventListener("pointermove", (ev) => {
			const t = ev.target.closest("[data-tip]");
			t ? showTip(t, ev) : hideTip();
			root.querySelectorAll(".ceo-band.hover").forEach((b) => b !== t && b.classList.remove("hover"));
			if (t && t.classList.contains("ceo-band")) t.classList.add("hover");
		});
		root.addEventListener("pointerleave", () => { hideTip(); root.querySelectorAll(".ceo-band.hover").forEach((b) => b.classList.remove("hover")); });
		root.addEventListener("focusin", (ev) => { const t = ev.target.closest("[data-tip]"); t ? showTip(t, ev) : hideTip(); });
		root.addEventListener("focusout", hideTip);
		root.addEventListener("input", (ev) => {
			if (ev.target.matches("[data-input='dd-search']")) {
				st.ddSearch = ev.target.value;
				const pos = ev.target.selectionStart;
				renderFilters();
				const i = root.querySelector(".ceo-ddsearch"); if (i) { i.focus(); i.setSelectionRange(pos, pos); }
			}
			if (ev.target.matches("[data-input='rep-search']")) {
				st.repQ = ev.target.value.trim().toLowerCase();
				root.querySelectorAll("[data-rep]").forEach((a) => (a.hidden = !!st.repQ && !a.dataset.rep.includes(st.repQ)));
				root.querySelectorAll(".board-repgroup").forEach((g) => (g.hidden = !g.querySelector("[data-rep]:not([hidden])")));
			}
		});
		let rzTimer, lastW = 0;
		new ResizeObserver(() => {
			const w = root.clientWidth;
			if (!w || Math.abs(w - lastW) < 8) return;
			lastW = w;
			clearTimeout(rzTimer);
			rzTimer = setTimeout(() => st.data && render(false), 150);
		}).observe(root);

		// -------------------------------------------------------- load
		// frappe.call with the answer remembered per method and arguments
		// (MEMO_MS); Refresh (force) empties the memory. Same as the CEO's.
		const memo = new Map();
		function call(o) {
			const { force, ...rest } = o.args;
			const key = o.method + JSON.stringify(Object.keys(rest).sort().map((k) => [k, rest[k]]));
			if (force) memo.clear();
			const hit = memo.get(key);
			if (hit && Date.now() - hit.at < MEMO_MS) { o.callback({ message: hit.msg }); return; }
			frappe.call({ method: o.method, args: o.args, error: o.error, callback: (r) => {
				if (r.message) memo.set(key, { at: Date.now(), msg: r.message });
				o.callback(r);
			} });
		}
		function load(force) {
			// Only the answer to the latest request is used (years ticked quickly).
			const el = $(".ceo"), gen = ++st.gen;
			el.classList.add("is-loading");
			const args = { ...(spec.args || {}), fiscal_years: st.fys.join(","), force: force ? 1 : 0 };
			call({
				method: spec.method, args,
				callback: (r) => {
					if (gen !== st.gen) return;
					el.classList.remove("is-loading");
					if (!r.message) return;
					// Picks are indexes into the old lists: carry them over by key.
					if (st.data) dimKeys.forEach((k) => { st.sel[k].forEach((v) => st.want[k].add(dimKeyOf(k, v))); st.sel[k].clear(); });
					st.data = r.message;
					dayMemo.clear();
					infoMemo.clear();   // both index dates on the timeline, which moves with the years
					if (st.fyDraft && !st.fyTimer) st.fyDraft = null;
					st.renderGen = (st.renderGen || 0) + 1;
					dimKeys.forEach((k) => { st.want[k].forEach((key) => { const v = dimFromKey(k, key); if (v != null) st.sel[k].add(v); }); st.want[k].clear(); });
					st.extra = {};
					render(true);
					(spec.extras || []).forEach((x) => loadExtra(x, force, gen));
					if (spec.reports && !st.reports) loadReports();
				},
				error: () => { if (gen === st.gen) el.classList.remove("is-loading"); },
			});
		}
		function loadExtra(x, force, gen) {
			call({
				method: x.method, args: { ...(x.args || {}), fiscal_years: picked().join(","), force: force ? 1 : 0 },
				callback: (r) => { if (gen !== st.gen) return; st.extra[x.key] = r.message || { failed: true }; st.renderGen++; render(false); },
				error: () => { if (gen !== st.gen) return; st.extra[x.key] = { failed: true }; st.renderGen++; render(false); },
			});
		}
		function applyFys() {
			const p = (st.fyDraft || []).slice().sort(fyCmp);
			if (!p.length) return;
			st.fys = p;
			Object.keys(st.drill).forEach((k) => (st.drill[k] = []));
			closeDrawer();
			load(false);
		}

		// -------------------------------------------------------- layout
		// A zone title is text, or a function of the context (e.g. the payroll month's name).
		const zoneTitle = (z) => (typeof z.title === "function" ? z.title(ctx()) : __(z.title));
		function layout() {
			const zoneHead = (z) => `<span class="ceo-zone-key" aria-hidden="true"></span><h2>${esc(zoneTitle(z))}</h2>`;
			const card = (c) => `<section class="ceo-card ${c.span || "span-12"}" data-card="${esc(c.name)}"><header><div><h3 data-title="${esc(c.name)}">${esc(__(c.title || ""))}</h3></div>${tools(c)}</header><div class="ceo-body" data-slot="${esc(c.name)}"></div></section>`;
			return `
				<div class="ceo-kpis six ceo-top" data-slot="kpis"></div>
				${(spec.zones || []).map((z) => `<section class="ceo-zone" data-zone="${esc(z.zone || z.key)}" data-anchor="${esc(z.key)}">
					<div class="ceo-section">${zoneHead(z)}<span data-slot="zone-${esc(z.key)}"></span></div>
					${z.kpis ? `<div class="ceo-kpis small" data-slot="kpis-${esc(z.key)}"></div>` : ""}
					<div class="ceo-grid">${(z.cards || []).map(card).join("")}</div>
				</section>`).join("")}
				${spec.reports ? `<section class="ceo-zone board-reports" data-zone="${esc(spec.reports.zone || "cust")}" data-anchor="reports" hidden>
					<div class="ceo-section">${zoneHead({ title: spec.reports.title || "Reports" })}</div>
					<div class="ceo-grid"><section class="ceo-card span-12"><div class="ceo-body" data-slot="reports"></div></section></div>
				</section>` : ""}`;
		}
		// Gear (time charts), funnel panel and Table button in a card's header.
		function tools(c) {
			if (c.type !== "gear" && !c.table) return c.tools ? `<div class="ceo-tools" data-slot="tools-${esc(c.name)}"></div>` : "";
			const gear = c.type === "gear" ? `<div class="ceo-gear" data-slot="gear-${esc(c.name)}"></div>` : "";
			const funnel = c.type === "gear" ? `<span class="ceo-optwrap"><button class="ceo-icon small" data-act="copts" data-val="${esc(c.name)}" aria-haspopup="dialog" title="${esc(__("Chart options"))}" aria-label="${esc(__("Chart options"))}">${ICON_FUNNEL}</button><div class="ceo-pop" data-pop="${esc(c.name)}" role="dialog" hidden></div></span>` : "";
			return `<div class="ceo-tools">${gear}${funnel}<button class="ceo-ghost" data-act="table" data-name="${esc(c.name)}" aria-pressed="false" title="${esc(__("Show as table"))}">${__("Table")}</button></div>`;
		}
		const syncTableButtons = () => root.querySelectorAll("[data-act='table']").forEach((b) => b.setAttribute("aria-pressed", st.tables.has(b.dataset.name)));

		// -------------------------------------------------------- render
		function render(animate) {
			if (!st.data) return;
			st.tips = [];
			const main = slot("main");
			if (!main.querySelector("[data-slot='kpis']")) main.innerHTML = layout();
			const host = $(".ceo");
			host.classList.remove("anim");
			if (animate) { void host.offsetWidth; host.classList.add("anim"); }
			st.renderGen = (st.renderGen || 0) + 1;
			renderFilters();
			renderChips();
			renderTiles(slot("kpis"), spec.tiles ? spec.tiles(ctx()) : [], true);
			for (const z of spec.zones || []) {
				const lab = slot(`zone-${z.key}`);
				if (lab) lab.textContent = z.label ? z.label(ctx()) : "";
				if (z.kpis) renderTiles(slot(`kpis-${z.key}`), z.kpis(ctx()), false);
				const zoneEl = root.querySelector(`.ceo-zone[data-anchor="${z.key}"]`);
				if (zoneEl) zoneEl.hidden = !!(z.hidden && z.hidden(ctx()));
			}
			Object.keys(cards).forEach(renderCard);
			if (st.reports) renderReports();   // report links carry the picks
			if (st.drawer) renderDrawer();
			syncTableButtons();
		}

		function navButtons() {
			return (spec.zones || []).filter((z) => !(z.hidden && z.hidden(ctx()))).map((z) => `<button data-act="goto" data-val="${esc(z.key)}" data-zone="${esc(z.zone || z.key)}"><i aria-hidden="true"></i>${esc(zoneTitle(z))}</button>`).join("")
				+ (spec.reports && st.reports && st.reports.length ? `<button data-act="goto" data-val="reports" data-zone="${esc(spec.reports.zone || "cust")}"><i aria-hidden="true"></i>${esc(__(spec.reports.title || "Reports"))}</button>` : "");
		}
		function periodRange() {
			const [a, b] = windowDates();
			return a === b ? `<strong>${esc(fullBs(a))}</strong>` : `<strong>${esc(fullBs(a))}</strong> <span>–</span> <strong>${esc(fullBs(b))}</strong>`;
		}
		function updatedAt() {
			const g = D().generated;
			if (!g) return "";
			const t = String(g).slice(11, 16), day = String(g).slice(0, 10);
			return `<span class="ceo-upd" title="${esc(__("Figures read from the books at {0}. Refresh reads them again.", [frappe.datetime.str_to_user(g)]))}">${esc(__("Updated {0}", [day === frappe.datetime.get_today() ? t : frappe.datetime.str_to_user(g)]))}</span>`;
		}
		function renderFilters() {
			const pickers = Object.entries(spec.dims || {}).filter(([, d]) => d.picker && (!d.show || d.show(ctx())));
			slot("filters").innerHTML = `
				${fyPicker()}
				${D().companies.length > 1 ? ddPicker("co", __("Company"), __("All companies"), D().companies.map((c, i) => ({ val: i, label: c.abbr, sub: c.name }))) : ""}
				${pickers.map(([k, d]) => ddPicker(k, __(d.label), __(d.all || "All"), d.items(ctx()))).join("")}
				${switches()}
				<nav class="ceo-nav" aria-label="${esc(__("Sections"))}">${navButtons()}</nav>
				<div class="ceo-asof" title="${esc(__("Data through {0}", [D().through_label]))}">${periodRange()}${updatedAt()}
					<button class="ceo-icon" data-act="refresh" title="${esc(__("Refresh"))}" aria-label="${esc(__("Refresh"))}">${ICON_REFRESH}</button>
					<button class="ceo-icon" data-act="print" title="${esc(__("Print / PDF"))}" aria-label="${esc(__("Print / PDF"))}">${ICON_PRINT}</button></div>`;
		}
		// spec.switches: { key: { label, options: [[value, text], ...], def, show(ctx) } },
		// each drawn as the CEO's button pair (e.g. "Excl. inter-company | Incl.").
		function switches() {
			return Object.entries(spec.switches || {}).filter(([, w]) => !w.show || w.show(ctx())).map(([k, w]) =>
				`<div class="ceo-seg" role="group" aria-label="${esc(__(w.label))}" title="${esc(__(w.label))}">${w.options.map(([v, l]) =>
					`<button data-act="sw" data-key="${esc(k)}" data-val="${esc(v)}" aria-pressed="${st.sw[k] === v}">${esc(__(l))}</button>`).join("")}</div>`).join("");
		}
		function fyPicker() {
			const d = D(), cur = st.fyDraft || picked();
			const label = cur.length > 1 ? cur.slice().sort(fyCmp).join(" + ") : cur[0];
			return `<div class="ceo-dd ${st.fyOpen ? "open" : ""}" data-dd="fy">
				<button class="ceo-ddbtn ${cur.length > 1 ? "has-sel" : ""}" data-act="fy-toggle" aria-haspopup="listbox" aria-expanded="${st.fyOpen}"><span class="ceo-ddlbl">${__("Fiscal year")}</span><strong>${esc(label)}</strong><span class="ceo-ddcaret" aria-hidden="true">▾</span></button>
				${st.fyOpen ? `<div class="ceo-ddpanel" role="listbox" aria-multiselectable="true">
					<div class="ceo-ddlist">${d.fiscal_years.map((f) => `<label class="ceo-ddopt"><input type="checkbox" data-act="fy-pick" data-val="${esc(f)}" ${cur.includes(f) ? "checked" : ""} ${!cur.includes(f) && cur.length >= MAX_FYS ? "disabled" : ""}><strong>${esc(f)}</strong></label>`).join("")}</div>
				</div>` : ""}
			</div>`;
		}
		// A dropdown of ticks for one dim (Company, Branch ...), as the CEO's company picker.
		function ddPicker(dim, title, allLabel, items) {
			const n = st.sel[dim].size, open = st.dd === dim;
			const label = !n ? allLabel : n === 1 ? dimName(dim, [...st.sel[dim]][0]) : __("{0} picked", [n]);
			const q = open ? st.ddSearch.trim().toLowerCase() : "";
			const shown = items.filter((x) => !q || `${x.label} ${x.sub || ""}`.toLowerCase().includes(q));
			return `<div class="ceo-dd ${open ? "open" : ""}">
				<button class="ceo-ddbtn ${n ? "has-sel" : ""}" data-act="dd-toggle" data-val="${esc(dim)}" aria-haspopup="listbox" aria-expanded="${open}"><span class="ceo-ddlbl">${esc(title)}</span><strong>${esc(label)}</strong><span class="ceo-ddcaret" aria-hidden="true">▾</span></button>
				${open ? `<div class="ceo-ddpanel" role="listbox" aria-multiselectable="true">
					${items.length > 6 ? `<input type="search" class="ceo-search ceo-ddsearch" data-input="dd-search" value="${esc(st.ddSearch)}" placeholder="${esc(__("Find"))}" aria-label="${esc(__("Find"))}">` : ""}
					<div class="ceo-ddlist">${shown.map((x) => `<label class="ceo-ddopt"><input type="checkbox" data-act="dd-pick" data-dim="${esc(dim)}" data-val="${esc(x.val)}" ${st.sel[dim].has(x.val) ? "checked" : ""}><strong>${esc(x.label)}</strong>${x.sub ? `<span>${esc(x.sub)}</span>` : ""}</label>`).join("") || `<div class="ceo-empty">${__("No match")}</div>`}</div>
					<div class="ceo-ddfoot"><button class="ceo-ghost" data-act="dd-all" data-val="${esc(dim)}">${esc(allLabel)}</button><button class="ceo-ghost" data-act="dd-close">${__("Done")}</button></div>
				</div>` : ""}
			</div>`;
		}
		function renderChips() {
			const parts = [];
			dimKeys.forEach((dim) => st.sel[dim].forEach((v) => parts.push(
				`<button class="ceo-chip" data-act="unsel" data-dim="${esc(dim)}" data-val="${esc(v)}" title="${esc(__("Remove filter"))}"><span>${esc(dimLabel(dim))}</span>${esc(dimName(dim, v))}<span aria-hidden="true">✕</span></button>`)));
			const el = slot("chips");
			el.hidden = !parts.length;
			el.innerHTML = parts.length ? `<span class="ceo-chips-label">${__("Showing")}</span>${parts.join("")}<button class="ceo-ghost" data-act="reset">${__("Clear all")}</button>` : "";
		}

		// -------------------------------------------------------- tiles
		function renderTiles(box, tiles, top) {
			if (!box) return;
			tiles = tiles.filter(Boolean);
			if (top) { box.classList.toggle("five", tiles.length === 5); box.classList.toggle("six", tiles.length >= 5); box.classList.toggle("board-four", tiles.length <= 4); }
			const months = winMonths24();
			box.innerHTML = tiles.map((x) => x.loading
				? `<div class="ceo-kpi" data-zone="${esc(x.zone || "")}"><div class="ceo-kpi-label">${esc(x.label)}</div><div class="ceo-skel line"></div><div class="ceo-skel line short"></div></div>`
				: `<div class="ceo-kpi ${x.hero ? "hero" : ""}" data-zone="${esc(x.zone || "")}" ${x.goto ? `data-act="goto" data-val="${esc(x.goto)}" tabindex="0" role="link"` : ""} ${x.tip ? `data-tip="${tip(x.tip)}"` : ""}>
					<div class="ceo-kpi-label">${esc(x.label)}</div>
					<div class="ceo-kpi-value">${bigNum(x.value)}</div>
					${x.foot ? `<div class="ceo-kpi-foot">${esc(x.foot)}</div>` : ""}
					${x.spark ? spark(x.spark, months, x.hero, x.sparkFmt) : ""}
				</div>`).join("");
			countUp(box);
		}
		// Which of the 24 sparkline months fall in the picked years (drawn in the accent).
		function winMonths24() {
			const pm = PM(), ys = pickedIdx();
			return Array.from({ length: 24 }, (_, i) => ys.includes(Math.floor((pm - 23 + i) / 12)));
		}
		function countUp(box) {
			if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
			const seen = st.kpiSeen || (st.kpiSeen = new Map());
			box.querySelectorAll(".ceo-kpi").forEach((k) => {
				const el = k.querySelector(".ceo-num"), key = k.querySelector(".ceo-kpi-label")?.textContent || "";
				if (!el) return;
				const txt = el.textContent;
				if (seen.get(key) === txt) return;
				seen.set(key, txt);
				const to = parseFloat(txt.replace(/,/g, ""));
				if (!isFinite(to) || to === 0) return;
				const dec = (txt.split(".")[1] || "").length, grp = txt.includes(","), t0 = performance.now(), dur = 750;
				const fmt = (n) => (grp ? n.toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec }) : n.toFixed(dec));
				const step = (t) => {
					if (!el.isConnected) return;
					const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
					el.textContent = p < 1 ? fmt(to * e) : txt;
					if (p < 1) requestAnimationFrame(step);
				};
				requestAnimationFrame(step);
			});
		}
		// 24-month sparkline; months inside the picked years are drawn in the accent.
		function spark(vals, inW, big, fmt) {
			const pts = vals.map((v, i) => [i, v]).filter((p) => p[1] != null && isFinite(p[1]));
			if (pts.length < 2) return "";
			const w = 240, h = big ? 48 : 34, ys = pts.map((p) => p[1]);
			const max = Math.max(...ys), lo = Math.min(...ys), min = lo > max * 0.6 ? lo - (max - lo) * 0.3 : Math.min(0, lo);
			const x = (i) => 3 + (i / 23) * (w - 6), y = (v) => h - 4 - ((v - min) / (max - min || 1)) * (h - 8);
			let path = "", win = "", pen = false, wpen = false;
			pts.forEach(([i, v]) => {
				path += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true;
				if (inW[i]) { win += `${wpen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; wpen = true; } else wpen = false;
			});
			const lp = pts[pts.length - 1];
			const area = `${path}L${x(lp[0]).toFixed(1)},${h}L${x(pts[0][0]).toFixed(1)},${h}Z`;
			const from = PM() - 23;
			const tipAttr = fmt ? ` data-tip="${tip(tipRows(__("Last 24 months, {0} to {1}", [monthLabel(from + pts[0][0]), monthLabel(from + lp[0])]), [["", __("Highest month"), esc(fmt(max))], ["", __("Lowest month"), esc(fmt(lo))], ["", monthLabel(from + lp[0]), esc(fmt(lp[1]))]]))}"` : "";
			return `<svg class="ceo-spark ${big ? "big" : ""}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"${tipAttr}><path class="area" d="${area}"/><path class="all" d="${path}"/><path class="win" d="${win}"/><circle cx="${x(lp[0])}" cy="${y(lp[1])}" r="3.5"/></svg>`;
		}

		// -------------------------------------------------------- cards
		const chartLoading = () => `<div class="ceo-skel chart"></div>`;
		const setTitle = (name, text) => { const h = root.querySelector(`[data-title="${name}"]`); if (h) h.textContent = text; };
		function renderCard(name) {
			const c = cards[name], el = slot(name);
			if (!c || !el || !st.data) return;
			const section = el.closest(".ceo-card");
			const hide = !!(c.hidden && c.hidden(ctx()));
			if (section) section.hidden = hide;
			if (hide) return;
			if (c.titleFn && c.type !== "gear") setTitle(name, c.titleFn(ctx()));
			if (c.needs && !st.extra[c.needs]) { el.innerHTML = chartLoading(); return; }
			if (c.needs && st.extra[c.needs].failed) { el.innerHTML = `<div class="ceo-empty">${__("Could not be read.")}</div>`; return; }
			if (c.type === "gear") return renderGear(name);
			if (c.type === "bars") return renderBars(name);
			if (c.type === "table") { const t = c.rows(ctx()); el.innerHTML = t.rows.length ? table(t.headers, t.rows) : `<div class="ceo-empty">${esc(c.empty || __("Nothing to show for this selection."))}</div>`; return; }
			if (c.type === "html") { el.innerHTML = c.render(ctx(), { tip, tipRows, barList: (items, o) => barList(name, items, o), table }) || ""; return; }
		}

		// Bar list card: { items(ctx) -> [{ val, label, sub, title, cur, tipRows? }], dim, fmt, share, drill, cap }
		function renderBars(name) {
			const c = cards[name], el = slot(name), items = c.items(ctx());
			if (!items.length) { el.innerHTML = `<div class="ceo-empty">${esc(c.empty || __("Nothing to show for this selection."))}</div>`; return; }
			if (st.tables.has(name)) { el.innerHTML = table([__(c.title), __(c.valueLabel || "Value")], items.map((x) => [esc(x.title || x.label), esc((c.fmt || rs)(x.cur))])); return; }
			const total = items.reduce((a, x) => a + Math.max(0, x.cur), 0);
			const cap = c.cap === false ? items : capped(items, name, c.dim);
			el.innerHTML = (c.share ? shareBar(items, total, c) : "") + barList(name, cap, c) + (c.cap === false ? "" : showAllBtn(items, name, c));
		}
		function barList(name, items, { dim, fmt = rs, drill, fill, named = true } = {}) {
			const max = Math.max(1, ...items.map((x) => x.cur));
			return `<div class="ceo-bars ${named ? "named" : ""}" role="list">${items.map((x, k) => {
				const w = (Math.max(0, x.cur) / max) * 100, color = x.color || fill || "var(--ceo-cur)";
				const t = x.tip || tipRows(x.title || x.label, x.tipRows || [["", __("Value"), esc(fmt(x.cur))]]);
				return `<div class="ceo-barrow nochg ${dimState(dim, x.val)}" role="listitem" tabindex="0" ${dim ? `data-dim="${esc(dim)}" data-val="${esc(x.val)}"` : ""} data-tip="${tip(t)}">
					<div class="ceo-barlabel"><span title="${esc(x.title || x.label)}">${esc(x.label)}${x.sub ? `<small>${esc(x.sub)}</small>` : ""}</span></div>
					<div class="ceo-bartrack"><div class="ceo-barfill" style="width:${w}%;background:${color};--i:${k}"></div></div>
					<div class="ceo-barval">${esc(x.valText || fmt(x.cur))}</div>
					${drill ? `<button class="ceo-drill" data-act="drill" data-kind="${esc(drill)}" data-val="${esc(x.val)}" title="${esc(__("Details"))}" aria-label="${esc(__("Details"))}">›</button>` : ""}
				</div>`;
			}).join("")}</div>`;
		}
		// One-colour segmented bar: the largest parts by name, the rest as "Other".
		function shareBar(items, total, c) {
			if (!(total > 0)) return "";
			const fmt = c.fmt || rs, dim = c.dim;
			const pos = items.filter((x) => x.cur > 0).sort((a, b) => b.cur - a.cur);
			const head = pos.slice(0, SHARE_PARTS_MAX), rest = pos.slice(SHARE_PARTS_MAX), restV = rest.reduce((a, x) => a + x.cur, 0);
			const lab = (sh, name) => (sh > 0.15 ? `<span>${esc(name)} ${inr(sh * 100, 0)}%</span>` : sh > 0.06 ? `<span>${inr(sh * 100, 0)}%</span>` : "");
			const part = (x, sh) => `<div class="ceo-share-part ${dimState(dim, x.val)}" style="flex:${sh}" ${dim ? `data-dim="${esc(dim)}" data-val="${esc(x.val)}"` : ""} data-tip="${tip(tipRows(x.title || x.label, [["", __("Share"), `${inr(sh * 100, 1)}%`], ["", __(c.valueLabel || "Value"), esc(fmt(x.cur))]]))}">${lab(sh, x.label)}</div>`;
			return `<div class="ceo-share" role="img" aria-label="${esc(__("Share"))}">${head.map((x) => part(x, x.cur / total)).join("")}${restV > 0 ? `<div class="ceo-share-part other" style="flex:${restV / total}" data-tip="${tip(tipRows(__("Other {0}", [rest.length]), [["", __("Share"), `${inr((restV / total) * 100, 1)}%`], ["", __(c.valueLabel || "Value"), esc(fmt(restV))]]))}">${lab(restV / total, __("Other"))}</div>` : ""}</div>`;
		}
		// Largest eight unless "Show all"; a picked row always stays visible.
		function capped(items, key, dim) {
			const max = cards[key] && cards[key].max || COMPANY_LIST_MAX;
			if (st.showAll[key] || items.length <= max) return items;
			return [...items.slice(0, max), ...items.slice(max).filter((x) => dim && st.sel[dim] && st.sel[dim].has(x.val))];
		}
		const showAllBtn = (items, key) => {
			const max = cards[key] && cards[key].max || COMPANY_LIST_MAX;
			return items.length > max ? `<button class="ceo-ghost ceo-showall" data-act="show-all" data-val="${esc(key)}">${st.showAll[key] ? __("Show the largest {0}", [max]) : __("Show all {0}", [items.length])}</button>` : "";
		};
		function table(headers, rows) {
			return `<div class="ceo-tablewrap"><table class="ceo-table"><thead><tr>${headers.map((h, i) => `<th class="${i ? "num" : ""}">${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => `<td class="${i ? "num" : ""}">${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
		}
		const legend = (items) => (items.length < 2 ? "" : `<div class="ceo-legend">${items.map(([cls, label, shape]) => `<span><i class="ceo-lk ${shape || "line"} ${cls}"></i>${esc(label)}</span>`).join("")}</div>`);

		// -------------------------------------------------------- the time axis (CEO's)
		const yTitleOf = (kind) => ({ kg: __("Metric tonnes (MT)"), amt: __("Rupees (L = lakh, Cr = crore)"), count: __("Number") })[kind];
		function timeAxis(el, { series, kind, tipFor, height, axis, yTitle }) {
			const A = axis, N = A.n, hasSub = !!A.sub, xb = A.xTitle ? 24 : 0;
			const W = Math.max(300, el.clientWidth || 600), H = (height || Math.max(200, Math.min(260, W * 0.3))) + (hasSub ? 12 : 0) + xb;
			let yT = yTitle || yTitleOf(kind);
			const m = { t: 12, r: 8, b: (hasSub ? 62 : 48) + xb, l: 66 + (yT ? 24 : 0) }, iw = W - m.l - m.r, ih = H - m.t - m.b, band = iw / N;
			if (yT && (ih < 190 || yT.length * 7.8 > ih)) yT = yT.replace(/[,(].*$/, "").trim();
			const all = series.flatMap((s) => s.vals).filter((v) => v != null && isFinite(v));
			if (!all.length || !all.some((v) => v)) return `<div class="ceo-empty">${__("Nothing to show for this selection.")}</div>`;
			let lo = Math.min(0, ...all), hi = Math.max(...all, kind === "count" ? 4 : 1);
			if (lo < 0 && -lo < hi * NEG_AXIS_MIN) lo = 0;
			const ticks = niceTicks(lo, hi), y0 = ticks[0], y1 = ticks[ticks.length - 1];
			const y = (v) => m.t + ih - ((v - y0) / (y1 - y0 || 1)) * ih, xc = (i) => m.l + band * i + band / 2;
			const narrow = band < 32, every = A.every || (narrow ? Math.ceil(32 / band) : 1);
			let s = `<svg class="ceo-svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img">`;
			if (yT) s += `<text class="ceo-axis-title" transform="translate(16 ${m.t + ih / 2}) rotate(-90)" text-anchor="middle">${esc(yT)}</text>`;
			const xT = A.xTitle && A.xTitle.length * 7.8 > iw ? A.xTitle.replace(/\s*\(.*$/, "") : A.xTitle;
			if (xT) s += `<text class="ceo-axis-title" x="${m.l + iw / 2}" y="${H - 3}" text-anchor="middle">${esc(xT)}</text>`;
			for (const t of ticks) s += `<line class="ceo-grid-l" x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text class="ceo-tick" x="${m.l - 8}" y="${y(t) + 4}" text-anchor="end">${esc(axisNum(t, kind, true))}</text>`;
			s += `<line class="ceo-base" x1="${m.l}" x2="${W - m.r}" y1="${y(y0)}" y2="${y(y0)}"/>`;
			for (let i = 0; i < N; i++) {
				if (i % every === 0) {
					s += `<text class="ceo-tick" x="${xc(i)}" y="${H - xb - (hasSub ? 44 : 30)}" text-anchor="middle">${esc(A.label(i, false))}</text>`;
					if (hasSub && !narrow) s += `<text class="ceo-tick sub" x="${xc(i)}" y="${H - xb - 27}" text-anchor="middle">${esc(A.sub(i))}</text>`;
				}
				const g = A.group(i);
				if (g) s += `<text class="ceo-tick yr" x="${m.l + band * i + 3}" y="${H - xb - 8}">${esc(g)}</text>${i ? `<line class="ceo-yr" x1="${m.l + band * i}" x2="${m.l + band * i}" y1="${m.t}" y2="${H - xb - 4}"/>` : ""}`;
			}
			const bars = series.filter((x) => x.type === "bar");
			bars.forEach((se, bi) => {
				const nb = bars.length, few = N <= FEW_BARS, bw = Math.min(nb > 1 ? (few ? 38 : 24) : (few ? 76 : 46), band * (nb > 1 ? 0.36 : 0.62)), off = (bi - (nb - 1) / 2) * (bw + 3);
				const base = y(Math.max(y0, 0)), labels = nb === 1 && N <= BAR_LABELS_MAX && bw >= 26 && !series.some((x) => x.type === "line");
				se.vals.forEach((v, i) => {
					const x0 = xc(i) - bw / 2 + off;
					if (v > 0) s += `<path class="ceo-bar ${se.cls}" style="--i:${i}" d="${roundTop(x0, y(v), bw, base - y(v), Math.min(5, bw / 2))}"/><path class="ceo-bar cap ${se.cls}" d="${roundTop(x0, y(v), bw, Math.min(3, base - y(v)), Math.min(3, bw / 2))}"/>`;
					else if (v < 0 && y0 < 0) s += `<path class="ceo-bar ${se.cls} is-below" style="--i:${i}" d="M${x0},${base}h${bw}V${y(v)}h${-bw}Z"/>`;
					if (labels && v > 0) s += `<text class="ceo-barlbl" x="${xc(i) + off}" y="${y(v) - 7}" text-anchor="middle">${esc(axisNum(v, kind))}</text>`;
				});
			});
			const lines = series.filter((x) => x.type === "line");
			for (const se of lines) {
				let path = "", pen = false, first = null, last = null;
				se.vals.forEach((v, i) => { if (v == null || !isFinite(v)) { pen = false; return; } path += `${pen ? "L" : "M"}${xc(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true; if (first == null) first = i; last = i; });
				if (lines.length === 1 && !bars.length && se.area !== false && last != null) s += `<path class="ceo-area ${se.cls}" d="${path}L${xc(last).toFixed(1)},${y(Math.max(y0, 0))}L${xc(first).toFixed(1)},${y(Math.max(y0, 0))}Z"/>`;
				s += `<path class="ceo-line ${se.cls}" d="${path}"/>`;
				if (last != null) s += `<circle class="ceo-mark ${se.cls}" cx="${xc(last)}" cy="${y(se.vals[last])}" r="4.5"/>`;
			}
			for (let i = 0; i < N; i++) s += `<rect class="ceo-band" x="${m.l + band * i}" y="${m.t}" width="${band}" height="${ih}" ${A.band(i)} data-tip="${tip(tipFor(i))}" tabindex="0" aria-label="${esc(A.aria(i))}"/>`;
			return s + "</svg>";
		}

		// -------------------------------------------------------- gear charts (CEO's)
		// Gear card: { series(ctx) -> [{ label, cls, rows, val(r), ok(r), date(r)? }], kind, grains, shape, yTitle }
		// Day rows are bucketed here by the card's gear, so a switch is instant.
		// Year = one bar per fiscal year on the timeline (the picked ones when
		// several are added together); the other units cover the picked years.
		const gearsOf = (name) => { const g = cards[name] && cards[name].grains; return g ? GEAR.filter(([k]) => g.includes(k)) : GEAR; };
		const gearCtx = (name) => { const s = st.drill[name]; return s && s.length ? s[s.length - 1] : null; };
		const litGrain = (name) => (gearCtx(name) || {}).grain || st.grain[name];
		const shapeOf = (name) => st.shape[name] || cards[name].shape || "bar";
		const childOf = (name, g) => { const c = GEAR_CHILD[g]; return c && gearsOf(name).some(([k]) => k === c) ? c : null; };
		function gearInto(name) {
			const g = slot(`gear-${name}`);
			if (!g) return;
			const gears = gearsOf(name), i = Math.max(0, gears.findIndex(([k]) => k === litGrain(name)));
			let box = g.querySelector("[data-gear]");
			if (!box) {
				g.innerHTML = `<div class="ceo-gearbox" data-gear="${esc(name)}" role="radiogroup" aria-label="${esc(__("Show by"))}" style="--n:${gears.length};--i:${i}"><span class="ceo-gearthumb" aria-hidden="true"></span>${gears.map(([k, l, sh]) => `<button role="radio" data-act="gear" data-val="${k}"><span class="l">${esc(__(l))}</span><span class="s">${esc(__(sh))}</span></button>`).join("")}</div>`;
				box = g.querySelector("[data-gear]");
			}
			box.style.setProperty("--i", i);
			box.querySelectorAll("button").forEach((b, j) => { b.setAttribute("aria-checked", String(j === i)); b.tabIndex = j === i ? 0 : -1; });
		}
		function setGear(name, k) {
			if (!cards[name] || !gearsOf(name).some(([g]) => g === k)) return;
			if (st.grain[name] === k && !gearCtx(name)) return;
			st.grain[name] = k;
			st.drill[name] = [];
			renderGear(name);
		}
		function stepGear(name, dir) {
			const g = gearsOf(name), j = g.findIndex(([k]) => k === litGrain(name)) + dir;
			if (j >= 0 && j < g.length) setGear(name, g[j][0]);
		}
		function gearDrill(name, i) {
			const B = st.gearB[name];
			const child = B && childOf(name, B.grain);
			if (!child || i < 0 || i >= B.n) return;
			const [ra, rb] = B.range(i);
			st.drill[name] = [...(st.drill[name] || []), { grain: child, y: B.yOf(i), a: ra, b: rb, label: B.crumb(i) }];
			renderGear(name);
		}
		function gearBack(name, to) {
			const s = st.drill[name] || [];
			st.drill[name] = to == null ? s.slice(0, -1) : s.slice(0, to);
			renderGear(name);
		}
		// The buckets of one fiscal year (timeline year index y) at one grain.
		function yearBuckets(grain, y) {
			const mb = D().month_bounds, m0 = y * 12, fyStart = mb[m0][0], fyEnd = mb[m0 + 11][1];
			const days = daysBetween(fyStart, fyEnd) + 1, mname = (i) => monthName(m0 + i), monthStart = (mi) => mb[m0 + mi][0];
			const specs = {
				quarter: { n: 4, of: (x) => Math.floor(x.mi / 3), start: (i) => monthStart(i * 3), label: (i) => `Q${i + 1}`, sub: (i) => `${monthShort(m0 + i * 3)}–${monthShort(m0 + i * 3 + 2)}`, long: (i) => `Q${i + 1} · ${mname(i * 3)} – ${mname(i * 3 + 2)}`, xTitle: __("Quarter (Nepali calendar)") },
				month: { n: 12, of: (x) => x.mi, start: (i) => monthStart(i), label: (i, nar) => (nar ? mname(i).slice(0, 1) : monthShort(m0 + i)), long: (i) => mname(i), xTitle: __("Month (Nepali calendar)") },
				day: { n: days, of: (x) => x.off, start: (i) => isoAdd(fyStart, i), label: (i) => { const x = bsDay(isoAdd(fyStart, i)); return x && x.day % 10 === 1 && x.day < 31 ? String(x.day) : ""; }, long: (i) => { const iso = isoAdd(fyStart, i); return `${bsShort(iso)} · ${WEEKDAY[dow(iso)]}`; }, xTitle: __("Day (Nepali calendar)"), every: 1 },
			};
			return { ...specs[grain], fyStart, year: y };
		}
		// AD date -> { y, mi, off } on the timeline (off = day of its fiscal year).
		const infoMemo = new Map();
		function dayInfo(iso) {
			let x = infoMemo.get(iso);
			if (x === undefined) {
				const b = bsDay(iso);
				x = b ? { y: Math.floor(b.m / 12), mi: b.m % 12, off: daysBetween(D().month_bounds[b.m - (b.m % 12)][0], iso) } : null;
				infoMemo.set(iso, x);
			}
			return x;
		}
		function gearBuckets(name) {
			const d = D(), thr = d.through, ctxG = gearCtx(name), grain = ctxG ? ctxG.grain : st.grain[name], mb = d.month_bounds;
			const pIdx = pickedIdx();
			if (grain === "year") {
				const ys = d.years.map((_, yy) => yy).filter((yy) => mb[yy * 12][0] <= thr && (!multiYear() || pIdx.includes(yy)));
				const partial = (yy) => mb[yy * 12 + 11][1] > thr;
				return {
					grain, n: ys.length, ys, every: 1, xTitle: __("Fiscal year"), group: () => null,
					label: (i) => d.years[ys[i]], sub: (i) => (partial(ys[i]) ? __("to {0}", [d.through_label]) : ""),
					long: (i) => `${__("Fiscal year")} ${d.years[ys[i]]}${partial(ys[i]) ? ` (${__("to {0}", [d.through_label])})` : ""}`,
					range: (i) => [mb[ys[i] * 12][0], minIso(mb[ys[i] * 12 + 11][1], thr)], yOf: (i) => ys[i], crumb: (i) => d.years[ys[i]],
				};
			}
			const yrs = ctxG ? [ctxG.y] : pIdx.slice().sort((a, b) => a - b);
			const items = [];
			for (const yy of yrs) {
				const F = yearBuckets(grain, yy), fyEnd = mb[yy * 12 + 11][1];
				const endOf = (k) => (k + 1 < F.n ? isoAdd(F.start(k + 1), -1) : fyEnd);
				const lo = ctxG ? ctxG.a : F.fyStart, hi = minIso(ctxG ? ctxG.b : fyEnd, thr);
				for (let k = 0; k < F.n; k++) if (F.start(k) <= hi && endOf(k) >= lo) items.push({ y: yy, k, F, lo, hi, end: endOf(k) });
			}
			const F0 = items.length ? items[0].F : yearBuckets(grain, yrs[0] ?? 0), at = (i) => items[i];
			const drilledDays = ctxG && grain === "day", multi = yrs.length > 1;
			return {
				grain, items, n: items.length, xTitle: F0.xTitle,
				every: drilledDays && items.length <= 31 && window.innerWidth >= 760 ? 1 : Math.max(1, Math.ceil(items.length / (window.innerWidth < 760 ? 6 : 16))),
				long: (i) => `${at(i).F.long(at(i).k)}${multi && grain !== "day" ? ` · ${d.years[at(i).y]}` : ""}`,
				sub: F0.sub ? (i) => at(i).F.sub(at(i).k) : undefined,
				label: (i, nar) => { const x = at(i); return grain === "day" ? String((bsDay(x.F.start(x.k)) || {}).day || "") : x.F.label(x.k, nar); },
				group: (i) => {
					const x = at(i), prev = i ? at(i - 1) : null;
					if (grain === "day" && items.length > 26) return !prev || prev.y !== x.y ? d.years[x.y] : null;
					if (grain === "day") {
						const m = (bsDay(maxIso(x.F.start(x.k), x.lo)) || { m: x.y * 12 }).m, pm2 = prev ? (bsDay(maxIso(prev.F.start(prev.k), prev.lo)) || { m: -1 }).m : -1;
						return m !== pm2 ? (i === 0 || m % 12 === 0 ? monthLabel(m) : monthName(m)) : null;
					}
					return !prev || prev.y !== x.y ? d.years[x.y] : null;
				},
				range: (i) => [maxIso(at(i).F.start(at(i).k), at(i).lo), minIso(at(i).end, at(i).hi)], yOf: (i) => at(i).y,
				crumb: (i) => { const x = at(i); return grain === "month" ? monthLabel(x.y * 12 + x.k) : `${x.F.long(x.k).split(" · ")[0]} · ${d.years[x.y]}`; },
			};
		}
		// One series' value in every bucket: rows passing ok(r), up to "data through".
		function gearValues(se, B) {
			const thr = D().through, date = se.date || ((r) => r[0]), ok = se.ok || (() => true);
			if (B.grain === "year") {
				const out = new Array(B.n).fill(0), pos = new Map(B.ys.map((yy, i) => [yy, i]));
				for (const r of se.rows || []) { const dt = date(r); if (dt > thr) continue; const x = dayInfo(dt); if (!x || !pos.has(x.y) || !ok(r)) continue; out[pos.get(x.y)] += se.val(r); }
				return out;
			}
			const idx = new Map(), yearF = new Map();   // "y:k" -> bucket index; year -> its buckets
			B.items.forEach((x, i) => { idx.set(`${x.y}:${x.k}`, i); yearF.set(x.y, x.F); });
			const lo = B.items.length ? B.items[0].lo : null, hi = B.items.length ? B.items[B.items.length - 1].hi : null;
			const out = new Array(B.n).fill(0);
			for (const r of se.rows || []) {
				const dt = date(r);
				if (dt > thr || dt < lo || dt > hi) continue;
				const x = dayInfo(dt), F = x && yearF.get(x.y);
				if (!F) continue;
				const i = idx.get(`${x.y}:${F.of(x)}`);
				if (i == null || dt < B.items[i].lo || dt > B.items[i].hi) continue;
				if (!ok(r)) continue;
				out[i] += se.val(r);
			}
			return out;
		}
		// Donut per series: one slice per bucket (CEO's gearPie).
		function gearPie(name, B, lines, fmt) {
			if (B.n > PIE_MAX) return `<div class="ceo-empty">${__("A pie can show up to {0} slices. Choose Year, Quarterly or Monthly, or open a period first.", [PIE_MAX])}</div>`;
			const drill = childOf(name, B.grain);
			const op = (i) => (B.n < 2 ? 1 : 0.45 + (0.55 * i) / (B.n - 1));
			const one = (x) => {
				const vals = x.vals.map((v) => (v > 0 ? v : 0)), tot = vals.reduce((a, v) => a + v, 0);
				if (!tot) return `<div class="ceo-pieblock"><div class="ceo-empty small">${esc(x.label)}: ${__("nothing in this period")}</div></div>`;
				const R = 92, r = 58, c = 100, pt = (rad, a) => `${(c + rad * Math.cos(a)).toFixed(2)} ${(c + rad * Math.sin(a)).toFixed(2)}`;
				let a0 = -Math.PI / 2, svg = "";
				vals.forEach((v, i) => {
					if (!v) return;
					const a1 = a0 + (v / tot) * Math.PI * 2, big = a1 - a0 > Math.PI ? 1 : 0;
					const attrs = `class="ceo-pie ${x.cls}" style="fill-opacity:${op(i).toFixed(2)}" data-tip="${tip(tipRows(B.long(i), [["", x.label, esc(fmt(x.vals[i]))], ["", __("Share"), `${inr((v / tot) * 100, 1)}%`]]))}" ${drill ? `data-act="gdrill" data-name="${esc(name)}" data-val="${i}" tabindex="0"` : ""}`;
					svg += v === tot
						? `<path ${attrs} fill-rule="evenodd" d="M${pt(R, 0)}A${R} ${R} 0 1 1 ${pt(R, Math.PI)}A${R} ${R} 0 1 1 ${pt(R, 0)}ZM${pt(r, 0)}A${r} ${r} 0 1 0 ${pt(r, Math.PI)}A${r} ${r} 0 1 0 ${pt(r, 0)}Z"/>`
						: `<path ${attrs} d="M${pt(R, a0)}A${R} ${R} 0 ${big} 1 ${pt(R, a1)}L${pt(r, a1)}A${r} ${r} 0 ${big} 0 ${pt(r, a0)}Z"/>`;
					a0 = a1;
				});
				const list = vals.map((v, i) => `<li ${drill ? `data-act="gdrill" data-name="${esc(name)}" data-val="${i}" class="is-click"` : ""}><i class="ceo-lk rect ${x.cls}" style="opacity:${op(i).toFixed(2)}"></i><span>${esc(B.long(i).split(" · ")[0])}</span><b>${esc(fmt(x.vals[i]))}</b><small>${tot ? `${inr((v / tot) * 100, v / tot < 0.1 || (v / tot > 0.99 && v < tot) ? 1 : 0)}%` : ""}</small></li>`).join("");
				return `<div class="ceo-pieblock"><svg class="ceo-piesvg" viewBox="0 0 200 200" role="img" aria-label="${esc(x.label)}">${svg}<text x="100" y="96" text-anchor="middle" class="ceo-pietot">${esc(fmt(tot))}</text><text x="100" y="116" text-anchor="middle" class="ceo-pielbl">${esc(x.label)}</text></svg><ul class="ceo-pielist">${list}</ul></div>`;
			};
			return `<div class="ceo-pies">${lines.map(one).join("")}</div>`;
		}
		function renderGear(name) {
			const c = cards[name], el = slot(name);
			if (!c || !el) return;
			gearInto(name);
			const ctxG = gearCtx(name), grain = litGrain(name), word = (GEAR.find(([k]) => k === grain) || [])[1];
			const title = c.titleFn ? c.titleFn(ctx()) : __(c.title);
			setTitle(name, ctxG ? `${title} · ${ctxG.label} · ${__(word)}` : `${title} · ${__(word)}${grain === "year" ? "" : ` · ${picked().join(" + ")}`}`);
			if (c.needs && !st.extra[c.needs]) { el.innerHTML = chartLoading(); return; }
			const B = (st.gearB[name] = gearBuckets(name));
			const kind = c.kind || "amt", fmt = (v) => (v == null ? "—" : FMT[kind](v));
			const lines = c.series(ctx()).map((se) => ({ label: se.label, cls: se.cls || "cur", vals: gearValues(se, B) }));
			const path = st.drill[name] || [];
			const top = st.grain[name] === "year" ? (multiYear() ? picked().join(" + ") : __("All years")) : picked().join(" + ");
			const bar = path.length ? `<div class="ceo-drillbar"><button class="ceo-drillback" data-act="gback" data-name="${esc(name)}">‹ ${__("Back")}</button><nav class="ceo-crumbs"><button data-act="gcrumb" data-name="${esc(name)}" data-val="0">${esc(top)}</button>${path.map((p, k) => (k === path.length - 1 ? `<span>${esc(p.label)}</span>` : `<button data-act="gcrumb" data-name="${esc(name)}" data-val="${k + 1}">${esc(p.label)}</button>`)).join("")}</nav></div>` : "";
			const drillable = !!childOf(name, B.grain);
			if (st.tables.has(name)) {
				el.innerHTML = bar + table([__("Period"), ...lines.map((x) => x.label)], Array.from({ length: B.n }, (_, i) => [esc(B.long(i)), ...lines.map((x) => esc(fmt(x.vals[i])))]));
				return;
			}
			const sh = shapeOf(name);
			if (sh === "pie") { el.innerHTML = bar + gearPie(name, B, lines, fmt); return; }
			const shape = sh === "line" ? "line" : "bar", lk = shape === "line" ? "line" : "rect";
			const hint = drillable ? `<div class="ceo-drillhint">${__("Click a bar to open it")}</div>` : "";
			el.innerHTML = bar + (lines.length > 1 ? legend(lines.map((x) => [x.cls, x.label, lk])) : "") + timeAxis(el, {
				axis: { n: B.n, label: B.label, sub: B.sub, group: B.group, band: (i) => (drillable ? `data-act="gdrill" data-name="${esc(name)}" data-val="${i}"` : ""), aria: B.long, xTitle: B.xTitle, every: B.every },
				series: lines.map((x) => ({ type: shape, vals: x.vals, cls: x.cls, area: shape === "line" && lines.length === 1 })),
				kind, yTitle: c.yTitle, height: c.height,
				tipFor: (i) => tipRows(B.long(i), [
					...lines.map((x) => [`${x.cls} rect`, x.label, esc(fmt(x.vals[i]))]),
					...(c.ratio && lines[0].vals[i] ? [["", __(c.ratio), `${inr((lines[1].vals[i] / lines[0].vals[i]) * 100, 0)}%`]] : []),
					...(drillable ? [["", "", esc(__("Click to open"))]] : []),
				]),
			}) + hint;
		}
		function popHtml(name) {
			const seg = (items, cur) => `<div class="ceo-seg small">${items.map(([v, l]) => `<button data-act="shape" data-name="${esc(name)}" data-val="${v}" aria-pressed="${cur === v}">${esc(__(l))}</button>`).join("")}</div>`;
			return `<section><h5>${__("Shape")}</h5>${seg([["bar", "Bars"], ["line", "Line"], ["pie", "Pie"]], shapeOf(name))}</section>`;
		}
		function renderPop() {
			root.querySelectorAll("[data-pop]").forEach((e) => {
				const open = e.dataset.pop === st.pop;
				e.hidden = !open;
				if (open) e.innerHTML = popHtml(e.dataset.pop);
				const b = e.parentElement.querySelector("[data-act='copts']");
				if (b) { b.setAttribute("aria-expanded", open); b.classList.toggle("is-on", !!st.shape[e.dataset.pop]); }
			});
		}

		// -------------------------------------------------------- reports
		// The reports this user's role may open (the spec's method checks), each a
		// link to the desk's report page in a new tab with the board's company and
		// period filled in. A report sets only the filters it has.
		function loadReports() {
			st.reports = [];
			frappe.call({ method: spec.reports.method, args: spec.reports.args || {}, callback: (r) => { st.reports = r.message || []; renderReports(); renderFilters(); } });
		}
		function reportQuery() {
			const [a, b] = windowDates(), q = { from_date: a, to_date: b };
			const cos = st.sel.co.size ? [...st.sel.co] : D().companies.length === 1 ? [0] : [];
			if (cos.length === 1) q.company = D().companies[cos[0]].name;
			if (picked().length === 1) q.fiscal_year = picked()[0];
			if (spec.reports.extra) Object.assign(q, spec.reports.extra(ctx()));
			return new URLSearchParams(q).toString();
		}
		// A report gets the board's filters; a list, a new form or a page opens as it is.
		function repHref(i, q) {
			const slug = (n) => encodeURIComponent(frappe.router.slug(n));
			if (i.type === "doctype") return `/app/${slug(i.name)}`;
			if (i.type === "new") return `/app/${slug(i.name)}/new`;
			if (i.type === "page") return `/app/${encodeURIComponent(i.name)}`;
			return `/app/query-report/${encodeURIComponent(i.name)}?${q}`;
		}
		function renderReports() {
			const el = slot("reports"), zone = root.querySelector(".board-reports");
			if (!el || !zone) return;
			zone.hidden = !st.reports || !st.reports.length;
			if (zone.hidden) return;
			const q = reportQuery();
			el.innerHTML = `<input type="search" class="ceo-search board-repsearch" data-input="rep-search" placeholder="${esc(__("Find a report"))}" aria-label="${esc(__("Find a report"))}" value="${esc(st.repQ)}">
				<div class="board-repgrid">${st.reports.map((g) => `<div class="board-repgroup"><h4>${esc(g.label)}</h4>${g.items.map((i) => `<a class="board-rep" data-act="rep-link" data-rep="${esc((i.label + " " + i.name).toLowerCase())}" target="_blank" rel="noopener" href="${repHref(i, q)}">${esc(i.label)}<span aria-hidden="true">↗</span></a>`).join("")}</div>`).join("")}</div>`;
		}

		// -------------------------------------------------------- drawer
		// A row's "›" opens a side panel: spec.drawer(kind, val, ctx) returns
		// { title, sub, html } or a Promise of it.
		function openDrawer(kind, val) {
			if (!spec.drawer) return;
			st.drawer = { kind, val, body: null };
			renderDrawer();
			Promise.resolve(spec.drawer(kind, val, ctx())).then((b) => { if (st.drawer && st.drawer.kind === kind && st.drawer.val === val) { st.drawer.body = b; renderDrawer(); } });
		}
		function closeDrawer() { st.drawer = null; const el = slot("drawer"); if (el) { el.hidden = true; el.innerHTML = ""; } }
		function renderDrawer() {
			const el = slot("drawer"), b = st.drawer && st.drawer.body;
			if (!st.drawer) return;
			el.hidden = false;
			el.innerHTML = `<header><div><h3>${esc(b ? b.title : __("Details"))}</h3>${b && b.sub ? `<p>${esc(b.sub)}</p>` : ""}</div><button class="ceo-icon" data-act="close-drawer" aria-label="${esc(__("Close"))}">✕</button></header><div class="ceo-drawer-body">${b ? b.html : `<div class="ceo-skel chart"></div>`}</div>`;
		}

		load(false);
		return {
			refresh: () => load(false),
			reload: () => load(true),
			state: st,
		};
	}

	return { mount, fmt: { esc, inr, rs, mt, num, cnt, bigNum } };
})();
