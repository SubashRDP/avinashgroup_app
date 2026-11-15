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
// The dashboards: public/js/trade_dashboard.js (Selling / Buying) and
// public/js/payroll_dashboard.js / accounting_dashboard.js / stock_dashboard.js,
// all styled by css/trade_dashboard.css,
// loaded only when one of these workspaces is opened.

(function () {
	// No "?v=" here: frappe.require picks its loader from the file extension,
	// and a query string makes it read "js?v=1" and throw. (It adds the site's
	// own version to the URL itself.)
	const TRADE_ASSETS = ["/assets/avinashgroup_app/js/trade_dashboard.js", "/assets/avinashgroup_app/css/trade_dashboard.css"];
	// payroll_dashboard.js uses trade_dashboard.js's helpers, so it comes after
	// it; frappe.require runs the files in this order.
	const PAYROLL_ASSETS = [...TRADE_ASSETS, "/assets/avinashgroup_app/js/payroll_dashboard.js"];
	const ACCOUNTING_ASSETS = [...TRADE_ASSETS, "/assets/avinashgroup_app/js/accounting_dashboard.js"];
	const STOCK_ASSETS = [...TRADE_ASSETS, "/assets/avinashgroup_app/js/stock_dashboard.js"];

	// workspace name → dashboard, and the roles that see it. The server checks
	// the same roles (sales_purchase/dashboard.py MODES, payroll/payroll_dashboard.py and
	// accounting/accounting_dashboard.py, inventory/stock_dashboard.py ROLES); this copy only avoids loading the assets for someone who would be refused.
	const BOARDS = {
		Selling: {
			mode: "selling",
			roles: ["Sales User", "Sales Manager", "Accounts User", "Accounts Manager", "System Manager"],
			assets: TRADE_ASSETS,
			mount: (el) => avinash_trade_dashboard.mount(el, { mode: "selling" }),
		},
		Buying: {
			mode: "buying",
			roles: ["Purchase User", "Purchase Manager", "Accounts User", "Accounts Manager", "System Manager"],
			assets: TRADE_ASSETS,
			mount: (el) => avinash_trade_dashboard.mount(el, { mode: "buying" }),
		},
		Accounting: {
			mode: "accounting",
			roles: ["Accounts User", "Accounts Manager", "System Manager"],
			assets: ACCOUNTING_ASSETS,
			mount: (el) => avinash_accounting_dashboard.mount(el),
		},
		Stock: {
			mode: "stock",
			roles: ["Stock User", "Stock Manager", "Accounts Manager", "System Manager"],
			assets: STOCK_ASSETS,
			mount: (el) => avinash_stock_dashboard.mount(el),
		},
		Payroll: {
			mode: "payroll",
			roles: ["HR Manager", "HR User", "System Manager"],
			assets: PAYROLL_ASSETS,
			mount: (el) => avinash_payroll_dashboard.mount(el),
		},
	};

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

		// Hide every board that is not for this page.
		workspace.body.children(".trade-workspace-dashboard").each(function () {
			$(this).toggle(!!allowed && $(this).data("mode") === board.mode);
		});
		if (!allowed) return;

		let $box = workspace.body.children(`.trade-workspace-dashboard[data-mode="${board.mode}"]`);
		if (!$box.length) {
			$box = $(`<div class="trade-workspace-dashboard" data-mode="${board.mode}"></div>`).prependTo(workspace.body);
			frappe.require(board.assets, () => {
				workspace.trade_dashboards[board.mode] = board.mount($box[0]);
			});
		} else if (workspace.trade_dashboards[board.mode]) {
			workspace.trade_dashboards[board.mode].refresh(); // back on the page: fresh numbers (cached ≤5 min)
		}
		$box.show();
	}

	$(document).ready(patch);
	patch();
})();
