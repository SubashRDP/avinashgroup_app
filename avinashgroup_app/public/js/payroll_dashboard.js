// Payroll dashboard — one BS month (or fiscal year) of salary at a glance:
// what it cost, how it splits, and who is still unpaid.
//
// Mounted at the top of the stock Payroll workspace (/app/payroll) by
// public/js/trade_workspace.js. Uses the Selling / Buying dashboard's look
// (css/trade_dashboard.css, "tdb-" classes, teal accent via .mode-payroll) and
// its chart and number helpers (avinash_trade_dashboard.helpers), so
// trade_dashboard.js must be loaded first — trade_workspace.js does that.
// Data: avinashgroup_app.payroll.payroll_dashboard.get_dashboard / get_menu.
//
// Usage: avinash_payroll_dashboard.mount(element)

(function () {
	if (window.avinash_payroll_dashboard) return;

	const API = "avinashgroup_app.payroll.payroll_dashboard.";
	const STORE_KEY = "payroll-dashboard";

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

	class PayrollDashboard {
		constructor(container) {
			// Read at mount time: trade_dashboard.js is loaded just before this.
			this.h = window.avinash_trade_dashboard.helpers;
			const saved = store();
			this.company = saved.company || "";
			this.kind = saved.kind || "month";
			this.period = null; // {bs_year, bs_month} or {fiscal_year}; null = let the server pick
			this.view = "chart";

			this.$root = $(`<div class="tdb mode-payroll">
				<main class="tdb-main"><div class="tdb-loading"><span class="tdb-spinner"></span>${__("Loading…")}</div></main>
				<section class="tdb-card tdb-reports" hidden></section>
			</div>`).appendTo(container);
			this.$main = this.$root.find(".tdb-main");
			this.$reports = this.$root.find(".tdb-reports");
			this.load_reports();
			this.refresh();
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
			if (!d.can_read || !d.totals) {
				this.$main.html(`${this.hero_shell(d, "")}<div class="tdb-card tdb-empty">${icon("wallet")}
					<p>${d.can_read ? __("No company to show.") : __("You do not have access to Salary Slips.")}</p></div>`);
				return this.bind();
			}
			this.$main.html(`
				${this.hero_shell(d, this.hero_figures(d))}
				<section class="tdb-kpis">${this.kpis(d)}</section>
				<section class="tdb-grid">
					<div class="tdb-col">
						${this.trend_card(d)}
						${this.split_cards(d)}
					</div>
					<div class="tdb-col tdb-side">
						${this.status_card(d)}
						${this.components_card(d, "earnings")}
						${this.components_card(d, "deductions")}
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
			const { esc, num, money, compact, delta, delta_chip } = this.h;
			const now = d.totals.now, before = d.totals.before, p = d.period;
			// Pay going up is neither good nor bad, so the change is shown neutral.
			return `<div class="tdb-hero-body">
				<div class="tdb-hero-main">
					<span class="tdb-hero-label">${__("Net pay")} · ${esc(p.label)}</span>
					<div class="tdb-hero-value" title="${esc(money(now.net))}">${compact(now.net)}</div>
					<div class="tdb-hero-sub">
						${delta_chip(delta(now.net, before.net, null))}
						<span>${__("vs {0}", [esc(p.compare_label)])} (${compact(before.net)})</span>
					</div>
					<div class="tdb-hero-note">${money(now.net)} ${__("paid out")}${now.payout_slips
						? " · " + __("incl. {0} on {1} Dashain / leave encashment slips", [compact(now.payout_net), num(now.payout_slips)]) : ""}</div>
				</div>
				<dl class="tdb-hero-stats">
					<div><dt>${__("Employees paid")}</dt><dd>${num(now.employees)}</dd><small>${__("{0} slips", [num(now.slips)])}</small></div>
					<div><dt>${__("Average net pay")}</dt><dd>${compact(now.avg_net)}</dd><small>${__("per employee")}</small></div>
				</dl>
			</div>`;
		}

		kpis(d) {
			const { esc, money, compact, delta, delta_chip, icon } = this.h;
			const now = d.totals.now, before = d.totals.before;
			const pct = (part) => (now.gross ? ((100 * part) / now.gross).toFixed(1) + "% " + __("of gross") : "—");
			const tiles = [
				{ ic: "wallet", tone: "accent", label: __("Gross pay"), value: now.gross, before: before.gross, sub: __("Earnings before deductions") },
				{ ic: "dn", tone: "rose", label: __("Deductions"), value: now.deduction, before: before.deduction, sub: pct(now.deduction) },
				{ ic: "bank", tone: "amber", label: __("SSF + income tax"), value: now.statutory, before: before.statutory, sub: __("To deposit · {0}", [pct(now.statutory)]) },
			];
			// Information only — tiles do not open other pages.
			return tiles
				.map((t) => `<div class="tdb-card tdb-kpi tone-${t.tone}" title="${esc(money(t.value))}">
					<span class="tdb-kpi-top"><span class="tdb-kpi-icon">${icon(t.ic)}</span>${delta_chip(delta(t.value, t.before, null))}</span>
					<span class="tdb-kpi-label">${t.label}</span>
					<span class="tdb-kpi-value">${compact(t.value)}</span>
					<span class="tdb-kpi-sub">${t.sub}</span>
				</div>`)
				.join("");
		}

		// ------------------------------------------------------------ trend
		trend_card(d) {
			const { esc, money, num, compact, icon } = this.h;
			const tr = d.trend;
			const has = tr.buckets.some((b) => b.value || b.before);
			const fy = tr.fiscal_year ? __("FY {0}", [tr.fiscal_year]) : "";
			const rows = tr.buckets
				.filter((b) => !b.future || b.before)
				.map((b) => `<tr><th scope="row">${esc(b.full_label)}</th>
					<td>${b.future ? "—" : money(b.value)}</td><td>${b.future ? "—" : num(b.bills)}</td><td>${money(b.before)}</td></tr>`)
				.join("");
			return `<article class="tdb-card tdb-trend">
				<div class="tdb-card-head">
					<div><h3>${__("Payroll trend")}</h3><p>${__("Net pay per BS month of {0}", [esc(fy)])}</p></div>
					<div class="tdb-view" role="group" aria-label="${__("View")}">
						<button type="button" data-view="chart" class="${this.view === "chart" ? "is-on" : ""}" title="${__("Chart")}">${icon("bars")}</button>
						<button type="button" data-view="table" class="${this.view === "table" ? "is-on" : ""}" title="${__("Table")}">${icon("table")}</button>
					</div>
				</div>
				${has ? `<div class="tdb-legend">
						<span><i class="sw sw-now"></i>${esc(fy)}</span>
						<span><i class="sw sw-prev"></i>${__("Year before")}</span>
					</div>
					<div class="tdb-chart ${tr.buckets.some((b) => b.selected) ? "has-selected" : ""} ${this.view === "table" ? "is-hidden" : ""}">
						<div class="tdb-chart-svg"></div><div class="tdb-tip" role="status"></div></div>
					<div class="tdb-table-wrap ${this.view === "chart" ? "is-hidden" : ""}">
						<table class="tdb-table"><thead><tr><th>${__("Month")}</th><th>${__("Net pay")}</th><th>${__("Employees")}</th><th>${__("Year before")}</th></tr></thead>
						<tbody>${rows}</tbody></table></div>`
					: this.empty(__("No salary slips in {0} yet.", [fy]))}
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

		// ------------------------------------------------------------ splits
		split_cards(d) {
			const { compact, icon } = this.h;
			const cards = [];
			if (d.by_company.length) {
				cards.push(`<article class="tdb-card">
					<div class="tdb-card-head"><div><h3>${icon("building", "tdb-h-icon")}${__("By company")}</h3><p>${__("Net pay")}</p></div></div>
					${this.bar_list(d.by_company.map((p, i) => ({ label: p.label, title: p.title, value: p.value,
						text: `${compact(p.value)} <small>· ${__("{0} people", [p.employees])}</small>`, index: i })), "company")}
				</article>`);
			}
			if (d.by_department.length) {
				const none = d.by_department.find((x) => x.unset);
				const total = d.by_department.reduce((s, x) => s + x.value, 0) || 1;
				cards.push(`<article class="tdb-card">
					<div class="tdb-card-head"><div><h3>${icon("people", "tdb-h-icon")}${__("By department")}</h3>
						<p>${none && none.value / total > 0.5 ? __("Most employees have no department set") : __("Gross pay")}</p></div></div>
					${this.bar_list(d.by_department.map((p) => ({ label: p.label, value: p.value, muted: p.muted,
						text: `${compact(p.value)} <small>· ${__("{0} people", [p.employees])}</small>` })))}
				</article>`);
			}
			return cards.length ? `<div class="tdb-pair ${cards.length === 1 ? "is-single" : ""}">${cards.join("")}</div>` : "";
		}

		// rows: {label, title?, value, text (HTML, already escaped), muted?, index?}
		bar_list(rows, kind) {
			const { esc, money } = this.h;
			const max = Math.max(1, ...rows.map((r) => Math.abs(r.value)));
			return `<ul class="tdb-bars">${rows
				.map((r) => `<li title="${esc((r.title || r.label) + " · " + money(r.value))}" ${kind ? `data-${kind}="${r.index}" tabindex="0" role="button"` : ""}>
					<span class="lbl">${esc(r.label)}</span>
					<span class="track"><span class="fill ${r.muted ? "is-muted" : ""}" style="width:${Math.max(1.5, (100 * Math.max(0, r.value)) / max)}%"></span></span>
					<span class="val">${r.text}</span></li>`)
				.join("")}</ul>`;
		}

		// ------------------------------------------------------------ side
		status_card(d) {
			const { num } = this.h;
			const s = d.status;
			if (!s) return ""; // fiscal-year view: "unpaid this month" has no meaning
			const rows = [
				{ label: __("Slips submitted"), value: s.submitted, cls: s.submitted ? "is-ok" : "" },
				{ label: __("Slips in draft"), value: s.draft, cls: s.draft ? "is-warn" : "" },
				{ label: __("With salary assignment"), value: s.assigned, cls: "" },
				{ label: __("No slip yet"), value: s.no_slip, cls: s.no_slip ? "is-warn" : "is-ok" },
			];
			return `<article class="tdb-card">
				<div class="tdb-card-head"><div><h3>${__("This month's payroll")}</h3>
					<p>${s.no_slip || s.draft ? __("Not finished yet") : s.submitted ? __("All slips submitted") : __("Not started")}</p></div></div>
				<ul class="tdb-status">${rows.map((r) => `<li class="${r.cls}"><span>${r.label}</span><b>${num(r.value)}</b></li>`).join("")}</ul>
			</article>`;
		}

		components_card(d, section) {
			const { esc, compact } = this.h;
			const rows = d.components[section];
			const title = section === "earnings" ? __("Earnings") : __("Deductions");
			const head = `<div class="tdb-card-head"><div><h3>${title}</h3><p>${__("By salary component, {0}", [esc(d.period.label)])}</p></div></div>`;
			if (!rows.length) return `<article class="tdb-card">${head}${this.empty(__("None this period."))}</article>`;
			return `<article class="tdb-card">${head}
				${this.bar_list(rows.map((r) => ({ label: r.label, value: r.value, text: compact(r.value) })))}
			</article>`;
		}

		empty(text) {
			return `<div class="tdb-empty">${this.h.icon("chart")}<p>${this.h.esc(text)}</p></div>`;
		}

		// ------------------------------------------------------------ events
		bind() {
			const { esc, money, num, delta, delta_chip } = this.h;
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
				this.go({ company: d.by_company[$(e.currentTarget).data("company")].company });
			});

			if (!d.trend) return;
			// Hover layer on the trend chart: one tooltip per month.
			const $chart = $m.find(".tdb-chart");
			const $tip = $chart.find(".tdb-tip");
			$chart.on("mouseenter focusin", ".col", (e) => {
				const b = d.trend.buckets[$(e.currentTarget).data("i")];
				$chart.find(".col").removeClass("is-hover");
				$(e.currentTarget).addClass("is-hover");
				const dl = !b.future && b.before ? delta(b.value, b.before, null) : null;
				$tip.html(`<strong>${esc(b.full_label)}</strong>
					${b.future ? `<span class="muted">${__("Not reached yet")}</span>`
						: `<span><i class="sw sw-now"></i>${__("Net pay")} <b>${money(b.value)}</b></span>
						<span class="muted">${__("{0} employees", [num(b.bills)])}</span>`}
					<span><i class="sw sw-prev"></i>${__("Year before")} <b>${money(b.before)}</b></span>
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

	window.avinash_payroll_dashboard = {
		mount(container) {
			return new PayrollDashboard(container);
		},
	};
})();
