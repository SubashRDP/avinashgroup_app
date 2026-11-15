// Accounting dashboard — one BS month (or fiscal year) of money in and out,
// journals by JV Type, and cash and bank balances.
//
// Mounted at the top of the stock Accounting workspace (/app/accounting) by
// public/js/trade_workspace.js. Uses the Selling / Buying dashboard's look
// (css/trade_dashboard.css, "tdb-" classes, accent via .mode-accounting) and
// its chart and number helpers (avinash_trade_dashboard.helpers), so
// trade_dashboard.js must be loaded first — trade_workspace.js does that.
// Data: avinashgroup_app.accounting.accounting_dashboard.get_dashboard, then
// get_balances (slower, ledger) in a second call so the page does not wait.
//
// Usage: avinash_accounting_dashboard.mount(element)

(function () {
	if (window.avinash_accounting_dashboard) return;

	const API = "avinashgroup_app.accounting.accounting_dashboard.";
	const STORE_KEY = "accounting-dashboard";
	const NO_BRANCH = "__none__";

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

	class AccountingDashboard {
		constructor(container) {
			// Read at mount time: trade_dashboard.js is loaded just before this.
			this.h = window.avinash_trade_dashboard.helpers;
			const saved = store();
			this.company = saved.company || "";
			this.branch = saved.branch || "";
			this.kind = saved.kind || "month";
			this.period = null; // {bs_year, bs_month} or {fiscal_year}; null = let the server pick
			this.view = "chart";
			this.flow = "Receive"; // which side the trend chart shows: Receive | Pay

			this.$root = $(`<div class="tdb mode-accounting">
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
		// dashboard's company, branch and period filled in as filters.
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
			if (this.branch && this.branch !== NO_BRANCH) f.branch = this.branch;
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
			const args = { company: this.company, branch: this.branch, period: this.kind, force: force ? 1 : 0 };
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
					this.load_balances(force);
				})
				.catch(() => {
					// A saved company/branch the user has lost access to: start clean.
					if (this.company || this.branch) {
						this.company = this.branch = "";
						store({ company: "", branch: "" });
						return this.refresh(force);
					}
				})
				.finally(() => this.$main.removeClass("is-busy"));
		}

		// Balances come from the ledger (a few seconds cold), so they fill their
		// card after the rest of the page is already on screen.
		load_balances(force) {
			const $card = this.$main.find(".tdb-balances");
			if (!$card.length) return;
			const asked_for = this.company;
			frappe
				.xcall(API + "get_balances", { company: this.company, force: force ? 1 : 0 })
				.then((b) => {
					if (asked_for !== this.company) return; // the company changed meanwhile
					this.balances = b;
					$card.replaceWith(this.balances_card(b));
				})
				.catch(() => $card.find(".tdb-balance-body").html(this.empty(__("Could not load the balances."))));
		}

		go(patch) {
			Object.assign(this, patch);
			store({ company: this.company, branch: this.branch, kind: this.kind });
			return this.refresh();
		}

		// ------------------------------------------------------------ page
		render() {
			const d = this.data;
			const { icon } = this.h;
			if (!d.can_read_pe || !d.totals) {
				this.$main.html(`${this.hero_shell(d, "")}<div class="tdb-card tdb-empty">${icon("wallet")}
					<p>${d.can_read_pe ? __("No company to show.") : __("You do not have access to Payment Entries.")}</p></div>`);
				return this.bind();
			}
			this.$main.html(`
				${this.hero_shell(d, this.hero_figures(d))}
				<section class="tdb-kpis">${this.kpis(d)}</section>
				<section class="tdb-grid">
					<div class="tdb-col">
						${this.trend_card(d)}
						<div class="tdb-pair">
							${this.list_card(icon("dn", "tdb-h-icon") + __("Money came into"), __("Bank / cash account, received"), d.accounts.Receive)}
							${this.list_card(icon("up", "tdb-h-icon") + __("Money went out of"), __("Bank / cash account, paid"), d.accounts.Pay)}
						</div>
						<div class="tdb-pair ${d.by_company.length ? "" : "is-single"}">
							${d.by_company.length ? this.company_card(d) : ""}
							${this.journals_card(d)}
						</div>
					</div>
					<div class="tdb-col tdb-side">
						${this.balances_card(null)}
						${this.list_card(__("Top payers"), __("Received from, {0}", [this.h.esc(d.period.label)]), d.parties.Receive)}
						${this.list_card(__("Top payees"), __("Paid to, {0}", [this.h.esc(d.period.label)]), d.parties.Pay)}
					</div>
				</section>`);
			this.bind();
			this.draw_chart();
		}

		hero_shell(d, figures) {
			const { esc, icon } = this.h;
			const p = d.period;
			const first = (frappe.session.user_fullname || "").split(" ")[0];
			const branches = d.branches.filter((b) => !this.company || b.company === this.company);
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
						<label class="tdb-select">${icon("branch")}
							<select class="tdb-branch" aria-label="${__("Branch")}">
								<option value="">${__("All branches")}</option>
								${branches.map((b) => `<option value="${esc(b.name)}" ${b.name === d.branch ? "selected" : ""}>${esc(b.label)}${this.company || d.companies.length === 1 ? "" : " · " + esc(b.abbr)}</option>`).join("")}
								<option value="${NO_BRANCH}" ${d.branch === NO_BRANCH ? "selected" : ""}>${__("No branch set")}</option>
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
			const progress = p.in_progress ? Math.round((100 * p.elapsed) / p.days) : 100;
			return `<div class="tdb-hero-body">
				<div class="tdb-hero-main">
					<span class="tdb-hero-label">${__("Money received")} · ${esc(p.label)}</span>
					<div class="tdb-hero-value" title="${esc(money(now.received))}">${compact(now.received)}</div>
					<div class="tdb-hero-sub">
						${delta_chip(delta(now.received, before.received, true))}
						<span>${__("vs {0}", [esc(p.compare_label)])} (${compact(before.received)})</span>
					</div>
					<div class="tdb-hero-note">${__("Paid out {0}", [compact(now.paid)])} · ${__("Net {0}", [compact(now.net)])}${now.transfers
						? " · " + __("{0} moved between own accounts", [compact(now.transfer)]) : ""} · ${__("via Payment Entry")}</div>
				</div>
				<dl class="tdb-hero-stats">
					<div><dt>${__("Receipts")}</dt><dd>${num(now.receipts)}</dd><small>${__("from {0} parties", [num(now.payers)])}</small></div>
					<div><dt>${__("Payments")}</dt><dd>${num(now.payments)}</dd><small>${__("to {0} parties", [num(now.payees)])}</small></div>
					${d.journals ? `<div><dt>${__("Journal entries")}</dt><dd>${num(d.journals.entries)}</dd><small>${__("submitted")}</small></div>` : ""}
				</dl>
				${p.in_progress ? `<div class="tdb-progress" title="${esc(__("{0} of {1} days", [p.elapsed, p.days]))}">
					<span style="width:${progress}%"></span><em>${__("Day {0} of {1}", [p.elapsed, p.days])}</em></div>` : ""}
			</div>`;
		}

		kpis(d) {
			const { esc, money, compact, delta, delta_chip, icon, num } = this.h;
			const now = d.totals.now, before = d.totals.before;
			const tiles = [
				{ ic: "dn", tone: "green", label: __("Money received"), value: now.received, before: before.received, good: true,
					sub: __("{0} receipts", [num(now.receipts)]) },
				{ ic: "up", tone: "rose", label: __("Money paid"), value: now.paid, before: before.paid, good: null,
					sub: __("{0} payments", [num(now.payments)]) },
				{ ic: "wallet", tone: "accent", label: __("Net flow"), value: now.net, before: before.net, good: true,
					sub: now.net >= 0 ? __("More came in than went out") : __("More went out than came in") },
				d.journals && { ic: "receipt", tone: "amber", label: __("Journal entries"), value: d.journals.amount, before: null, good: null,
					sub: __("{0} entries, total debit", [num(d.journals.entries)]) },
			].filter(Boolean);
			// Information only — tiles do not open other pages.
			return tiles
				.map((t) => `<div class="tdb-card tdb-kpi tone-${t.tone}" title="${esc(money(t.value))}">
					<span class="tdb-kpi-top"><span class="tdb-kpi-icon">${icon(t.ic)}</span>${t.before == null ? "" : delta_chip(delta(t.value, t.before, t.good))}</span>
					<span class="tdb-kpi-label">${t.label}</span>
					<span class="tdb-kpi-value">${compact(t.value)}</span>
					<span class="tdb-kpi-sub">${t.sub}</span>
				</div>`)
				.join("");
		}

		// ------------------------------------------------------------ trend
		trend_card(d) {
			const { esc, money, num, icon } = this.h;
			const tr = d.trend[this.flow], p = d.period;
			const has = tr.buckets.some((b) => b.value || b.before);
			const unit = tr.unit === "day" ? __("Each column is one day of {0}", [esc(p.label)]) : __("Each column is one BS month of {0}", [esc(p.label)]);
			const rows = tr.buckets
				.filter((b) => !b.future || b.before)
				.map((b) => `<tr><th scope="row">${esc(tr.unit === "day" ? `${b.label} · ${b.weekday}` : b.full_label)}</th>
					<td>${b.future ? "—" : money(b.value)}</td><td>${b.future ? "—" : num(b.bills)}</td>
					<td>${b.before == null ? "—" : money(b.before)}</td></tr>`)
				.join("");
			return `<article class="tdb-card tdb-trend">
				<div class="tdb-card-head">
					<div><h3>${this.flow === "Receive" ? __("Money received") : __("Money paid")}</h3><p>${unit}</p></div>
					<div class="tdb-filters">
						<div class="tdb-seg tdb-flow" role="group" aria-label="${__("Money in or out")}">
							<button type="button" data-flow="Receive" class="${this.flow === "Receive" ? "is-on" : ""}">${__("Received")}</button>
							<button type="button" data-flow="Pay" class="${this.flow === "Pay" ? "is-on" : ""}">${__("Paid")}</button>
						</div>
						<div class="tdb-view" role="group" aria-label="${__("View")}">
							<button type="button" data-view="chart" class="${this.view === "chart" ? "is-on" : ""}" title="${__("Chart")}">${icon("bars")}</button>
							<button type="button" data-view="table" class="${this.view === "table" ? "is-on" : ""}" title="${__("Table")}">${icon("table")}</button>
						</div>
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
					: this.empty(__("No payment entries in {0}.", [p.label]))}
			</article>`;
		}

		draw_chart() {
			const $box = this.$main.find(".tdb-chart-svg");
			if (!$box.length) return;
			const paint = () => $box.html(this.h.trend_svg(this.data.trend[this.flow], Math.max(300, $box.width())));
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
		// rows: {label, title?, value, entries?, muted?}; a bar list of amounts.
		list_card(title, subtitle, rows) {
			const { compact, num } = this.h;
			const head = `<div class="tdb-card-head"><div><h3>${title}</h3><p>${subtitle}</p></div></div>`;
			if (!rows || !rows.length) return `<article class="tdb-card">${head}${this.empty(__("Nothing this period."))}</article>`;
			return `<article class="tdb-card">${head}
				${this.bar_list(rows.map((r) => ({ label: r.label, title: r.title, value: r.value, muted: r.muted,
					text: `${compact(r.value)}${r.entries ? ` <small>· ${num(r.entries)}</small>` : ""}` })))}
			</article>`;
		}

		company_card(d) {
			const { compact, icon } = this.h;
			return `<article class="tdb-card">
				<div class="tdb-card-head"><div><h3>${icon("building", "tdb-h-icon")}${__("By company")}</h3><p>${__("Money received · paid")}</p></div></div>
				${this.bar_list(d.by_company.map((c, i) => ({ label: c.label, title: c.title, value: c.value, index: i,
					text: `${compact(c.value)} <small>· ${__("paid {0}", [compact(c.paid)])}</small>` })), "company")}
			</article>`;
		}

		journals_card(d) {
			const { compact, num } = this.h;
			if (!d.journals) return "";
			const head = `<div class="tdb-card-head"><div><h3>${__("Journal entries by JV Type")}</h3>
				<p>${__("{0} entries · total debit {1}", [num(d.journals.entries), compact(d.journals.amount)])}</p></div></div>`;
			if (!d.journals.types.length) return `<article class="tdb-card">${head}${this.empty(__("None this period."))}</article>`;
			// Bars by number of entries: a few huge opening / contra entries would
			// otherwise flatten every other type to nothing.
			return `<article class="tdb-card">${head}
				${this.bar_list(d.journals.types.map((t) => ({ label: t.label, value: t.entries,
					title: `${t.label} · ${compact(t.value)}`,
					text: `${num(t.entries)} <small>· ${compact(t.value)}</small>` })))}
			</article>`;
		}

		// rows: {label, title?, value, text (HTML, already escaped), muted?, index?}
		bar_list(rows, kind) {
			const { esc } = this.h;
			const max = Math.max(1, ...rows.map((r) => Math.abs(r.value)));
			return `<ul class="tdb-bars">${rows
				.map((r) => `<li title="${esc(r.title || r.label)}" ${kind ? `data-${kind}="${r.index}" tabindex="0" role="button"` : ""}>
					<span class="lbl">${esc(r.label)}</span>
					<span class="track"><span class="fill ${r.muted ? "is-muted" : ""}" style="width:${Math.max(1.5, (100 * Math.max(0, r.value)) / max)}%"></span></span>
					<span class="val">${r.text}</span></li>`)
				.join("")}</ul>`;
		}

		// b = null while loading.
		balances_card(b) {
			const { esc, compact, money } = this.h;
			const head = `<div class="tdb-card-head"><div><h3>${__("Cash and bank balance")}</h3>
				<p>${__("As in the ledger, up to today")}${this.branch ? " · " + __("all branches") : ""}</p></div></div>`;
			if (!b) {
				return `<article class="tdb-card tdb-balances">${head}
					<div class="tdb-balance-body"><div class="tdb-loading"><span class="tdb-spinner"></span>${__("Reading the ledger…")}</div></div></article>`;
			}
			const rows = b.accounts
				.map((a) => `<li title="${esc(a.account + " · " + money(a.balance))}"><span>${esc(a.label)}</span><b>${compact(a.balance)}</b></li>`)
				.join("");
			return `<article class="tdb-card tdb-balances">${head}
				<ul class="tdb-status">
					<li><span>${__("Cash in hand")}</span><b>${compact(b.cash)}</b></li>
					<li><span>${__("Bank")}</span><b>${compact(b.bank)}</b></li>
				</ul>
				${rows ? `<h4 class="tdb-sub-head">${__("Biggest balances")}</h4><ul class="tdb-status tdb-status-small">${rows}</ul>` : ""}
				${b.more ? `<p class="tdb-note">${__("+{0} more accounts", [b.more])}</p>` : ""}
			</article>`;
		}

		empty(text) {
			return `<div class="tdb-empty">${this.h.icon("chart")}<p>${this.h.esc(text)}</p></div>`;
		}

		// ------------------------------------------------------------ events
		bind() {
			const $m = this.$main, d = this.data;
			$m.find(".tdb-company").on("change", (e) => this.go({ company: e.target.value, branch: "" }));
			$m.find(".tdb-branch").on("change", (e) => this.go({ branch: e.target.value }));
			$m.find(".tdb-hero .tdb-seg button").on("click", (e) => {
				const kind = $(e.currentTarget).data("kind");
				if (kind !== this.kind) this.go({ kind, period: null });
			});
			$m.find(".tdb-prev").on("click", () => this.go({ period: this.step(d.period.prev) }));
			$m.find(".tdb-next").on("click", () => this.go({ period: this.step(d.period.next) }));
			$m.find(".tdb-refresh").on("click", () => this.refresh(true));
			if (!d.trend) return;

			// Clicking a company bar narrows this dashboard to it.
			$m.find("[data-company]").on("click keydown", (e) => {
				if (e.type === "keydown" && e.key !== "Enter") return;
				this.go({ company: d.by_company[$(e.currentTarget).data("company")].company, branch: "" });
			});
			this.bind_trend();
		}

		// Received / Paid switch, chart / table view and the hover tooltip —
		// bound again whenever the trend card is redrawn.
		bind_trend() {
			const { esc, money, num, delta, delta_chip } = this.h;
			const $m = this.$main, d = this.data;
			$m.find(".tdb-trend .tdb-view button").on("click", (e) => {
				this.view = $(e.currentTarget).data("view");
				$m.find(".tdb-view button").removeClass("is-on").filter(`[data-view=${this.view}]`).addClass("is-on");
				$m.find(".tdb-chart").toggleClass("is-hidden", this.view !== "chart");
				$m.find(".tdb-trend .tdb-table-wrap").toggleClass("is-hidden", this.view !== "table");
				if (this.view === "chart") this.draw_chart();
			});
			// Received / Paid switch: redraw just this card.
			$m.find(".tdb-trend .tdb-flow button").on("click", (e) => {
				const flow = $(e.currentTarget).data("flow");
				if (flow === this.flow) return;
				this.flow = flow;
				$m.find(".tdb-trend").replaceWith(this.trend_card(d));
				this.bind_trend();
				this.draw_chart();
			});
			const $chart = $m.find(".tdb-chart");
			const $tip = $chart.find(".tdb-tip");
			const tr = d.trend[this.flow];
			$chart.on("mouseenter focusin", ".col", (e) => {
				const b = tr.buckets[$(e.currentTarget).data("i")];
				$chart.find(".col").removeClass("is-hover");
				$(e.currentTarget).addClass("is-hover");
				const title = tr.unit === "day"
					? `${esc(d.period.label.split(" ")[0])} ${b.label} <span class="muted">· ${esc(b.weekday)} · ${frappe.datetime.str_to_user(b.date)}</span>`
					: esc(b.full_label);
				const dl = !b.future && b.before ? delta(b.value, b.before, this.flow === "Receive" ? true : null) : null;
				$tip.html(`<strong>${title}</strong>
					${b.future ? `<span class="muted">${__("Not reached yet")}</span>`
						: `<span><i class="sw sw-now"></i>${esc(d.period.label)} <b>${money(b.value)}</b></span>
						<span class="muted">${__("{0} entries", [num(b.bills)])}</span>`}
					${b.before != null ? `<span><i class="sw sw-prev"></i>${esc(d.period.prev ? d.period.prev.label : __("Previous"))} <b>${money(b.before)}</b></span>` : ""}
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

	window.avinash_accounting_dashboard = {
		mount(container) {
			return new AccountingDashboard(container);
		},
	};
})();
