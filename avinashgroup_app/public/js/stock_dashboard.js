// Stock dashboard — one BS month (or fiscal year) of LP Gas movement: out and
// in (Kg), what moved it, from which warehouse and company, and what else
// moved. Movement only, no stock in hand or value: the ledger's balances and
// valuation are not believable on these sites (inventory/stock_dashboard.py
// explains why).
//
// Mounted at the top of the stock Stock workspace (/app/stock) by
// public/js/trade_workspace.js. Uses the Selling / Buying dashboard's look
// (css/trade_dashboard.css, "tdb-" classes, accent via .mode-stock) and its
// chart and number helpers (avinash_trade_dashboard.helpers), so
// trade_dashboard.js must be loaded first — trade_workspace.js does that.
// Data: avinashgroup_app.inventory.stock_dashboard.get_dashboard / get_menu.
//
// Usage: avinash_stock_dashboard.mount(element)

(function () {
	if (window.avinash_stock_dashboard) return;

	const API = "avinashgroup_app.inventory.stock_dashboard.";
	const STORE_KEY = "stock-dashboard";

	function store(patch) {
		let state = {};
		try {
			state = JSON.parse(localStorage.getItem(STORE_KEY) || "{}");
			if (patch) localStorage.setItem(STORE_KEY, JSON.stringify(Object.assign(state, patch)));
		} catch (e) {
			// Storage can be blocked (private window); the page works without it.
		}
		return state;
	}

	class StockDashboard {
		constructor(container) {
			// Read at mount time: trade_dashboard.js is loaded just before this.
			this.h = window.avinash_trade_dashboard.helpers;
			const saved = store();
			this.company = saved.company || "";
			this.kind = saved.kind || "month";
			this.period = null; // {bs_year, bs_month} or {fiscal_year}; null = let the server pick
			this.view = "chart";

			this.$root = $(`<div class="tdb mode-stock">
				<main class="tdb-main"><div class="tdb-loading"><span class="tdb-spinner"></span>${__("Loading…")}</div></main>
				<section class="tdb-card tdb-reports" hidden></section>
			</div>`).appendTo(container);
			this.$main = this.$root.find(".tdb-main");
			this.$reports = this.$root.find(".tdb-reports");
			this.load_reports();
			this.refresh();
		}

		// Kilograms the way the plant reads them: 53.30 L kg, 2.5K kg.
		kg(v) {
			return this.h.compact(v, "") + " " + __("kg");
		}

		// Full figure for tooltips: 53,29,960 kg.
		kg_full(v) {
			return format_number(Math.round(v || 0), null, 0) + " " + __("kg");
		}

		// ------------------------------------------------------------ reports
		// Plain links to the report pages, opened in a new tab, with the
		// dashboard's company and period filled in as filters.
		load_reports() {
			const { esc, icon } = this.h;
			frappe.xcall(API + "get_menu").then((groups) => {
				if (!groups.length) return;
				this.$reports.prop("hidden", false).html(`
					<div class="tdb-card-head"><div><h3>${icon("chart", "tdb-h-icon")}${__("Reports")}</h3>
						<p class="tdb-rep-hint">${__("Opens in a new tab, with the company and period above")}</p></div>
						<label class="tdb-search">${icon("search")}
							<input type="search" placeholder="${__("Find a report…")}" aria-label="${__("Find a report")}"></label></div>
					<div class="tdb-rep">
						${groups
							.map((g) => `<div class="tdb-rep-group"><h4>${icon(g.icon)}${esc(g.label)}</h4>
								${g.items.map((i) => `<a target="_blank" rel="noopener" data-report="${esc(i.name)}" data-search="${esc((i.label + " " + i.name).toLowerCase())}">${esc(i.label)}</a>`).join("")}
							</div>`)
							.join("")}
					</div>`);
				this.update_report_links();
				this.$reports.on("input", "input[type=search]", (e) => {
					const q = e.target.value.trim().toLowerCase();
					this.$reports.find("[data-report]").each((_, a) => $(a).toggle(!q || $(a).data("search").includes(q)));
					this.$reports.find(".tdb-rep-group").each((_, g) => $(g).toggle($(g).find("[data-report]:visible").length > 0));
				});
			});
		}

		update_report_links() {
			const f = {};
			const p = this.data && this.data.period;
			// "All companies" is not a value a report can take: use the user's
			// only company if they have one, else leave the report's own default.
			const company = this.company || (this.data && this.data.companies.length === 1 ? this.data.companies[0].name : "");
			if (company) f.company = company;
			if (p) {
				f.from_date = p.start;
				f.to_date = p.end;
			}
			const query = new URLSearchParams(f).toString();
			this.$reports.find("[data-report]").each((_, a) => {
				a.href = `/app/query-report/${encodeURIComponent($(a).data("report"))}?${query}`;
			});
		}

		// ------------------------------------------------------------ data
		refresh(force) {
			const args = { company: this.company, period: this.kind, force: force ? 1 : 0 };
			if (this.period) Object.assign(args, this.period);
			this.$main.addClass("is-busy");
			return frappe
				.xcall(API + "get_dashboard", args)
				.then((d) => {
					this.data = d;
					const p = d.period;
					this.period = p.kind === "year" ? { fiscal_year: p.fiscal_year } : { bs_year: p.bs_year, bs_month: p.bs_month };
					this.render();
					this.update_report_links();
				})
				.catch(() => {
					// A saved company the user has lost access to: start clean.
					if (this.company) {
						this.company = "";
						store({ company: "" });
						return this.refresh(force);
					}
				})
				.finally(() => this.$main.removeClass("is-busy"));
		}

		go(patch) {
			Object.assign(this, patch);
			store({ company: this.company, kind: this.kind });
			return this.refresh();
		}

		// ------------------------------------------------------------ page
		render() {
			const d = this.data;
			const { icon } = this.h;
			if (!d.can_read || !d.gas) {
				this.$main.html(`${this.hero_shell(d, "")}<div class="tdb-card tdb-empty">${icon("box")}
					<p>${d.can_read ? __("No company to show.") : __("You do not have access to the Stock Ledger.")}</p></div>`);
				return this.bind();
			}
			this.$main.html(`
				${this.hero_shell(d, this.hero_figures(d))}
				<section class="tdb-kpis">${this.kpis(d)}</section>
				<section class="tdb-grid">
					<div class="tdb-col">
						${this.trend_card(d)}
						<div class="tdb-pair ${d.by_company.length ? "" : "is-single"}">
							${this.place_card(icon("box", "tdb-h-icon") + __("By warehouse"), d.by_warehouse)}
							${d.by_company.length ? this.place_card(icon("building", "tdb-h-icon") + __("By company"), d.by_company, "company") : ""}
						</div>
					</div>
					<div class="tdb-col tdb-side">
						${this.movement_card(d)}
						${this.other_items_card(d)}
						${this.note_card()}
					</div>
				</section>`);
			this.bind();
			this.draw_chart();
		}

		hero_shell(d, figures) {
			const { esc, icon } = this.h;
			const p = d.period;
			const first = (frappe.session.user_fullname || "").split(" ")[0];
			const updated = d.generated_at ? moment(frappe.datetime.convert_to_user_tz(d.generated_at)).fromNow() : "";
			return `<header class="tdb-hero">
				<div class="tdb-hero-top">
					<div class="tdb-hello">
						<span class="tdb-eyebrow">${esc(d.title)}</span>
						<h2>${__("Namaste")}${first ? ", " + esc(first) : ""}</h2>
						<p>${esc(d.today.bs_label)} · ${esc(__(d.today.weekday))}</p>
					</div>
					<div class="tdb-filters">
						<label class="tdb-select">${icon("building")}
							<select class="tdb-company" aria-label="${__("Company")}">
								${d.companies.length > 1 ? `<option value="">${__("All companies")}</option>` : ""}
								${d.companies.map((c) => `<option value="${esc(c.name)}" ${c.name === d.company ? "selected" : ""}>${esc(c.name)}</option>`).join("")}
							</select>
						</label>
						<div class="tdb-seg" role="group" aria-label="${__("Period type")}">
							<button type="button" data-kind="month" class="${p.kind === "month" ? "is-on" : ""}">${__("Month")}</button>
							<button type="button" data-kind="year" class="${p.kind === "year" ? "is-on" : ""}">${__("Fiscal year")}</button>
						</div>
						<div class="tdb-stepper" role="group" aria-label="${__("Period")}">
							<button type="button" class="tdb-prev" ${p.prev ? "" : "disabled"} title="${esc(p.prev ? p.prev.label : "")}" aria-label="${__("Previous")}">${icon("chevron", "tdb-flip")}</button>
							<div class="tdb-period"><strong>${esc(p.label)}</strong>
								<span>${frappe.datetime.str_to_user(p.start)} – ${frappe.datetime.str_to_user(p.end)}</span></div>
							<button type="button" class="tdb-next" ${p.next ? "" : "disabled"} title="${esc(p.next ? p.next.label : "")}" aria-label="${__("Next")}">${icon("chevron")}</button>
						</div>
						<button type="button" class="tdb-refresh" title="${esc(__("Refresh") + (updated ? " · " + __("updated {0}", [updated]) : ""))}" aria-label="${__("Refresh")}">${icon("refresh")}</button>
					</div>
				</div>
				${figures}
			</header>`;
		}

		hero_figures(d) {
			const { esc, num, delta, delta_chip } = this.h;
			const now = d.gas.now, before = d.gas.before, p = d.period;
			const progress = p.in_progress ? Math.round((100 * p.elapsed) / p.days) : 100;
			return `<div class="tdb-hero-body">
				<div class="tdb-hero-main">
					<span class="tdb-hero-label">${__("LP Gas out")} · ${esc(p.label)}</span>
					<div class="tdb-hero-value" title="${esc(this.kg_full(now.out))}">${this.kg(now.out)}</div>
					<div class="tdb-hero-sub">
						${delta_chip(delta(now.out, before.out, true))}
						<span>${__("vs {0}", [esc(p.compare_label)])} (${this.kg(before.out)})</span>
					</div>
					<div class="tdb-hero-note">${__("In {0}", [this.kg(now.in)])} · ${__("Sales returns {0}", [this.kg(now.sales_return)])} · ${__("from the Stock Ledger")}</div>
				</div>
				<dl class="tdb-hero-stats">
					<div><dt>${__("Stock entries")}</dt><dd>${num(now.entries)}</dd><small>${__("LP Gas")}</small></div>
					<div><dt>${__("Warehouses")}</dt><dd>${num(now.warehouses)}</dd><small>${__("with gas movement")}</small></div>
				</dl>
				${p.in_progress ? `<div class="tdb-progress" title="${esc(__("{0} of {1} days", [p.elapsed, p.days]))}">
					<span style="width:${progress}%"></span><em>${__("Day {0} of {1}", [p.elapsed, p.days])}</em></div>` : ""}
			</div>`;
		}

		kpis(d) {
			const { esc, delta, delta_chip, icon } = this.h;
			const now = d.gas.now, before = d.gas.before;
			const tiles = [
				{ ic: "truck", tone: "accent", label: __("Gas sold"), value: now.sold, before: before.sold, good: true, sub: __("Out on Sales Invoices / Delivery Notes") },
				{ ic: "dn", tone: "rose", label: __("Sales returns"), value: now.sales_return, before: before.sales_return, good: false,
					sub: now.sold ? __("{0}% of gas sold", [((100 * now.sales_return) / now.sold).toFixed(1)]) : "—" },
				{ ic: "box", tone: "green", label: __("Gas received"), value: now.purchased, before: before.purchased, good: null, sub: __("In on Purchase Invoices / Receipts") },
				{ ic: "chart", tone: "amber", label: __("Net change"), value: now.net, before: null, good: null,
					sub: now.net >= 0 ? __("More came in than went out") : __("More went out than came in") },
			];
			// Information only — tiles do not open other pages.
			return tiles
				.map((t) => `<div class="tdb-card tdb-kpi tone-${t.tone}" title="${esc(this.kg_full(t.value))}">
					<span class="tdb-kpi-top"><span class="tdb-kpi-icon">${icon(t.ic)}</span>${t.before == null ? "" : delta_chip(delta(t.value, t.before, t.good))}</span>
					<span class="tdb-kpi-label">${t.label}</span>
					<span class="tdb-kpi-value">${this.kg(t.value)}</span>
					<span class="tdb-kpi-sub">${t.sub}</span>
				</div>`)
				.join("");
		}

		// ------------------------------------------------------------ trend
		trend_card(d) {
			const { esc, num, icon } = this.h;
			const tr = d.trend, p = d.period;
			const has = tr.buckets.some((b) => b.value || b.before);
			const unit = tr.unit === "day" ? __("Each column is one day of {0}", [esc(p.label)]) : __("Each column is one BS month of {0}", [esc(p.label)]);
			const rows = tr.buckets
				.filter((b) => !b.future || b.before)
				.map((b) => `<tr><th scope="row">${esc(tr.unit === "day" ? `${b.label} · ${b.weekday}` : b.full_label)}</th>
					<td>${b.future ? "—" : this.kg_full(b.value)}</td><td>${b.future ? "—" : num(b.bills)}</td>
					<td>${b.before == null ? "—" : this.kg_full(b.before)}</td></tr>`)
				.join("");
			return `<article class="tdb-card tdb-trend">
				<div class="tdb-card-head">
					<div><h3>${__("LP Gas out")}</h3><p>${unit}</p></div>
					<div class="tdb-view" role="group" aria-label="${__("View")}">
						<button type="button" data-view="chart" class="${this.view === "chart" ? "is-on" : ""}" title="${__("Chart")}">${icon("bars")}</button>
						<button type="button" data-view="table" class="${this.view === "table" ? "is-on" : ""}" title="${__("Table")}">${icon("table")}</button>
					</div>
				</div>
				${has ? `<div class="tdb-legend">
						<span><i class="sw sw-now"></i>${esc(p.label)}</span>
						<span><i class="sw sw-prev"></i>${esc(p.prev ? p.prev.label : __("previous"))}</span>
					</div>
					<div class="tdb-chart ${this.view === "table" ? "is-hidden" : ""}"><div class="tdb-chart-svg"></div><div class="tdb-tip" role="status"></div></div>
					<div class="tdb-table-wrap ${this.view === "chart" ? "is-hidden" : ""}">
						<table class="tdb-table"><thead><tr><th>${tr.unit === "day" ? __("Day") : __("Month")}</th><th>${esc(p.label)}</th>
						<th>${__("Entries")}</th><th>${esc(p.prev ? p.prev.label : __("Previous"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`
					: this.empty(__("No gas moved in {0}.", [p.label]))}
			</article>`;
		}

		draw_chart() {
			const $box = this.$main.find(".tdb-chart-svg");
			if (!$box.length) return;
			const paint = () => $box.html(this.h.trend_svg(this.data.trend, Math.max(300, $box.width())));
			paint();
			this.resize && this.resize.disconnect();
			let last = $box.width();
			this.resize = new ResizeObserver(() => {
				if ($box.width() && Math.abs($box.width() - last) > 8) {
					last = $box.width();
					paint();
				}
			});
			this.resize.observe($box[0]);
		}

		// ------------------------------------------------------------ cards
		// rows: {label, title?, value (kg out), in (kg in), muted?, key?}
		place_card(title, rows, kind) {
			const head = `<div class="tdb-card-head"><div><h3>${title}</h3><p>${__("LP Gas out · in")}</p></div></div>`;
			if (!rows.length) return `<article class="tdb-card">${head}${this.empty(__("Nothing this period."))}</article>`;
			return `<article class="tdb-card">${head}
				${this.bar_list(rows.map((r, i) => ({ label: r.label, title: r.title, value: r.value, muted: r.muted, index: i,
					text: `${this.kg(r.value)} <small>· ${__("in {0}", [this.kg(r.in)])}</small>` })), kind)}
			</article>`;
		}

		// rows: {label, title?, value, text (HTML, already escaped), muted?, index?}
		bar_list(rows, kind) {
			const { esc } = this.h;
			const max = Math.max(1, ...rows.map((r) => Math.abs(r.value)));
			return `<ul class="tdb-bars">${rows
				.map((r) => `<li title="${esc((r.title || r.label) + " · " + this.kg_full(r.value))}" ${kind && !r.muted ? `data-${kind}="${r.index}" tabindex="0" role="button"` : ""}>
					<span class="lbl">${esc(r.label)}</span>
					<span class="track"><span class="fill ${r.muted ? "is-muted" : ""}" style="width:${Math.max(1.5, (100 * Math.max(0, r.value)) / max)}%"></span></span>
					<span class="val">${r.text}</span></li>`)
				.join("")}</ul>`;
		}

		movement_card(d) {
			const g = d.gas.now;
			const rows = [
				[__("Sold"), -g.sold],
				[__("Sales returns"), g.sales_return],
				[__("Purchased"), g.purchased],
				[__("Purchase returns"), -g.purchase_return],
				[__("Other in (Stock Entry, …)"), g.other_in],
				[__("Other out (Stock Entry, …)"), -g.other_out],
			].filter(([, v]) => v);
			return `<article class="tdb-card">
				<div class="tdb-card-head"><div><h3>${__("What moved the gas")}</h3><p>${__("By document type, kg (− = out)")}</p></div></div>
				${rows.length ? `<ul class="tdb-status">${rows
					.map(([label, v]) => `<li class="${v < 0 ? "" : "is-ok"}" title="${this.h.esc(this.kg_full(v))}"><span>${label}</span><b>${v < 0 ? "−" : "+"}${this.kg(Math.abs(v))}</b></li>`)
					.join("")}</ul>` : this.empty(__("Nothing this period."))}
			</article>`;
		}

		other_items_card(d) {
			const { esc, num } = this.h;
			const o = d.other_items;
			const head = `<div class="tdb-card-head"><div><h3>${__("Other items moved")}</h3><p>${__("Each in its own unit")}</p></div></div>`;
			if (!o.items.length) return `<article class="tdb-card">${head}${this.empty(__("Only gas moved this period."))}</article>`;
			const fmt = (v) => format_number(v, null, v % 1 ? 2 : 0);
			const rows = o.items
				.map((i) => `<li title="${esc(i.item_code)} · ${__("{0} entries", [num(i.entries)])}"><span>${esc(i.label)}</span>
					<b>${i.in ? "+" + fmt(i.in) : ""}${i.in && i.out ? " / " : ""}${i.out ? "−" + fmt(i.out) : ""} <small>${esc(i.uom)}</small></b></li>`)
				.join("");
			return `<article class="tdb-card">${head}
				<ul class="tdb-status tdb-status-small">${rows}</ul>
				${o.more ? `<p class="tdb-note">${__("+{0} more items", [o.more])}</p>` : ""}
			</article>`;
		}

		// Why there is no "stock in hand" here — so nobody goes looking for it.
		note_card() {
			return `<article class="tdb-card">
				<div class="tdb-card-head"><div><h3>${__("Why no stock balance?")}</h3></div></div>
				<p class="tdb-note">${__("Gas is issued from stock on every sale, but most gas purchases are not received into stock, so the ledger's stock in hand runs far below zero. This page shows only what moved. For balances, use the Stock Balance report.")}</p>
			</article>`;
		}

		empty(text) {
			return `<div class="tdb-empty">${this.h.icon("chart")}<p>${this.h.esc(text)}</p></div>`;
		}

		// ------------------------------------------------------------ events
		bind() {
			const { esc, num, delta, delta_chip } = this.h;
			const $m = this.$main, d = this.data;
			$m.find(".tdb-company").on("change", (e) => this.go({ company: e.target.value }));
			$m.find(".tdb-seg button").on("click", (e) => {
				const kind = $(e.currentTarget).data("kind");
				if (kind !== this.kind) this.go({ kind, period: null });
			});
			$m.find(".tdb-prev").on("click", () => this.go({ period: this.step(d.period.prev) }));
			$m.find(".tdb-next").on("click", () => this.go({ period: this.step(d.period.next) }));
			$m.find(".tdb-refresh").on("click", () => this.refresh(true));
			$m.find(".tdb-view button").on("click", (e) => {
				this.view = $(e.currentTarget).data("view");
				$m.find(".tdb-view button").removeClass("is-on").filter(`[data-view=${this.view}]`).addClass("is-on");
				$m.find(".tdb-chart").toggleClass("is-hidden", this.view !== "chart");
				$m.find(".tdb-trend .tdb-table-wrap").toggleClass("is-hidden", this.view !== "table");
				if (this.view === "chart") this.draw_chart();
			});

			// Clicking a company bar narrows this dashboard to it.
			$m.find("[data-company]").on("click keydown", (e) => {
				if (e.type === "keydown" && e.key !== "Enter") return;
				const row = d.by_company[$(e.currentTarget).data("company")];
				if (row && row.key) this.go({ company: row.key });
			});

			if (!d.trend) return;
			// Hover layer on the trend chart: one tooltip per column.
			const $chart = $m.find(".tdb-chart");
			const $tip = $chart.find(".tdb-tip");
			const tr = d.trend;
			$chart.on("mouseenter focusin", ".col", (e) => {
				const b = tr.buckets[$(e.currentTarget).data("i")];
				$chart.find(".col").removeClass("is-hover");
				$(e.currentTarget).addClass("is-hover");
				const title = tr.unit === "day"
					? `${esc(d.period.label.split(" ")[0])} ${b.label} <span class="muted">· ${esc(b.weekday)} · ${frappe.datetime.str_to_user(b.date)}</span>`
					: esc(b.full_label);
				const dl = !b.future && b.before ? delta(b.value, b.before, true) : null;
				$tip.html(`<strong>${title}</strong>
					${b.future ? `<span class="muted">${__("Not reached yet")}</span>`
						: `<span><i class="sw sw-now"></i>${esc(d.period.label)} <b>${this.kg_full(b.value)}</b></span>
						<span class="muted">${__("{0} entries", [num(b.bills)])}</span>`}
					${b.before != null ? `<span><i class="sw sw-prev"></i>${esc(d.period.prev ? d.period.prev.label : __("Previous"))} <b>${this.kg_full(b.before)}</b></span>` : ""}
					${dl ? `<span>${delta_chip(dl)}</span>` : ""}`);
				const box = $chart[0].getBoundingClientRect();
				const col = e.currentTarget.getBoundingClientRect();
				const left = Math.min(box.width - 210, Math.max(0, col.left - box.left + col.width / 2 - 105));
				$tip.css({ left: left + "px" }).addClass("is-shown");
			});
			$chart.on("mouseleave focusout", () => {
				$chart.find(".col").removeClass("is-hover");
				$tip.removeClass("is-shown");
			});
		}

		step(target) {
			if (!target) return this.period;
			return this.kind === "year" ? { fiscal_year: target.fiscal_year } : { bs_year: target.bs_year, bs_month: target.bs_month };
		}

		destroy() {
			this.resize && this.resize.disconnect();
		}
	}

	window.avinash_stock_dashboard = {
		mount(container) {
			return new StockDashboard(container);
		},
	};
})();
