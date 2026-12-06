// The Selling, Buying, Accounting, Stock and Payroll dashboards at the top of
// those stock workspaces (/app/selling, /app/buying, /app/accounting, /app/stock,
// /app/payroll).
//
// Selling, Buying, Accounting and Stock belong to ERPNext, Payroll to HRMS. Editing those
// workspaces in the desk would be undone by the next update — and in developer
// mode saving writes straight into apps/erpnext or apps/hrms. So the dashboard
// is not a block in the workspace: it is placed above the workspace's editor
// after each render, where "Edit → Save" can never store it. Same approach as
// hr_workspace.js; the two patches chain, each with its own flag.
//
// Every board is built on public/js/board_kit.js and styled by the CEO
// Dashboard's own css/ceo_dashboard.css (+ the small css/board_kit.css), so all
// of them look like the CEO Dashboard. They load only when a board's workspace
// is opened, with a plain <script>/<link> and our own ?v= (as the CEO page
// does): frappe.require only busts the year-long /assets cache on `bench
// build`. Bump BOARD_ASSET_VERSION whenever a board's file changes.

(function () {
	const BOARD_ASSET_VERSION = 14;
	const BASE = "/assets/avinashgroup_app";
	const CSS = ["css/ceo_dashboard.css", "css/board_kit.css"];
	const KIT = "js/board_kit.js";

	// workspace name → board, and the roles that see it. The server checks the
	// same roles (sales_purchase/dashboard.py MODES, payroll/payroll_dashboard.py,
	// accounting/accounting_dashboard.py, inventory/stock_dashboard.py ROLES);
	// this copy only avoids loading the files for someone who would be refused.
	const BOARDS = {
		Selling: {
			mode: "selling",
			roles: ["Sales User", "Sales Manager", "Accounts User", "Accounts Manager", "System Manager"],
			js: "js/trade_dashboard.js",
			mount: (el) => avinash_trade_dashboard.mount(el, { mode: "selling" }),
		},
		Buying: {
			mode: "buying",
			roles: ["Purchase User", "Purchase Manager", "Accounts User", "Accounts Manager", "System Manager"],
			js: "js/trade_dashboard.js",
			mount: (el) => avinash_trade_dashboard.mount(el, { mode: "buying" }),
		},
		Accounting: {
			mode: "accounting",
			roles: ["Accounts User", "Accounts Manager", "System Manager"],
			js: "js/accounting_dashboard.js",
			mount: (el) => avinash_accounting_dashboard.mount(el),
		},
		Stock: {
			mode: "stock",
			roles: ["Stock User", "Stock Manager", "Accounts Manager", "System Manager"],
			js: "js/stock_dashboard.js",
			mount: (el) => avinash_stock_dashboard.mount(el),
		},
		Payroll: {
			mode: "payroll",
			roles: ["HR Manager", "HR User", "System Manager"],
			js: "js/payroll_dashboard.js",
			mount: (el) => avinash_payroll_dashboard.mount(el),
		},
	};

	const loaded = {};
	function script(path) {
		if (!loaded[path]) {
			loaded[path] = new Promise((resolve, reject) => {
				const s = document.createElement("script");
				s.src = `${BASE}/${path}?v=${BOARD_ASSET_VERSION}`;
				s.onload = resolve;
				s.onerror = () => reject(new Error(`Could not load ${path}`));
				document.head.appendChild(s);
			});
		}
		return loaded[path];
	}
	function styles() {
		for (const path of CSS) {
			if (document.querySelector(`link[data-board-css="${path}"]`)) continue;
			const link = document.createElement("link");
			link.rel = "stylesheet";
			link.href = `${BASE}/${path}?v=${BOARD_ASSET_VERSION}`;
			link.dataset.boardCss = path;
			document.head.appendChild(link);
		}
	}
	// The kit first: every board's file uses it.
	window.avinash_board_load = (js) => { styles(); return script(KIT).then(() => script(js)); };

	function patch() {
		const Workspace = frappe.views && frappe.views.Workspace;
		if (!Workspace || Workspace.prototype.__trade_dashboard_patched) return;
		const show_page = Workspace.prototype.show_page;
		Workspace.prototype.show_page = async function (page) {
			const result = await show_page.apply(this, arguments);
			place(this, page);
			return result;
		};
		Workspace.prototype.__trade_dashboard_patched = true;
	}

	function place(workspace, page) {
		const board = page && BOARDS[page.name];
		const allowed = board && board.roles.some((r) => frappe.user.has_role(r));
		workspace.trade_dashboards = workspace.trade_dashboards || {};
		// Payroll: our board replaces the workspace's own setup checklist and
		// "Outgoing Salary" chart (hidden by css/board_kit.css), on this page only.
		workspace.body.toggleClass("board-ws-payroll", !!allowed && board.mode === "payroll");

		// Hide every board that is not for this page.
		workspace.body.children(".trade-workspace-dashboard").each(function () {
			$(this).toggle(!!allowed && $(this).data("mode") === board.mode);
		});
		if (!allowed) return;

		let $box = workspace.body.children(`.trade-workspace-dashboard[data-mode="${board.mode}"]`);
		if (!$box.length) {
			$box = $(`<div class="trade-workspace-dashboard" data-mode="${board.mode}"></div>`).prependTo(workspace.body);
			window.avinash_board_load(board.js)
				.then(() => { workspace.trade_dashboards[board.mode] = board.mount($box[0]); })
				.catch((e) => frappe.msgprint(e.message));
		} else if (workspace.trade_dashboards[board.mode]) {
			workspace.trade_dashboards[board.mode].refresh(); // back on the page: answers kept 10 min in the page
		}
		$box.show();
	}

	$(document).ready(patch);
	patch();
})();
