// Customer form, Dashboard tab > Stats: shows "Cylinder" and "Gas" in place of
// ERPNext's "Total Unpaid". Annual Billing and Loyalty Points stay.
// The figures come from custom_code/customer_dashboard_balances.py (Customer
// onload). Supplier keeps ERPNext's own indicators.
//
// ERPNext's customer.js refresh calls erpnext.utils.set_party_dashboard_indicators;
// this wraps that function once and draws our version for Customer only.

(function () {
	if (!window.erpnext || !erpnext.utils || erpnext.utils.__customer_balances_wrapped) return;
	const original = erpnext.utils.set_party_dashboard_indicators;
	erpnext.utils.__customer_balances_wrapped = true;

	const color = (v) => (flt(v) ? "orange" : "green");
	const money = (v, currency) => format_currency(v, currency);

	erpnext.utils.set_party_dashboard_indicators = function (frm) {
		const rows = (frm.doc.__onload && frm.doc.__onload.dashboard_info) || [];
		// Rows without our figures (server hook failed) fall back to ERPNext's look.
		if (frm.doctype !== "Customer" || !rows.length || rows[0].gas_balance === undefined) {
			return original.call(this, frm);
		}

		if (rows.length === 1) {
			const r = rows[0];
			frm.dashboard.add_indicator(__("Annual Billing: {0}", [money(r.billing_this_year, r.currency)]), "blue");
			frm.dashboard.add_indicator(__("Cylinder: {0}", [money(r.cylinder_balance, r.currency)]), color(r.cylinder_balance));
			frm.dashboard.add_indicator(__("Gas: {0}", [money(r.gas_balance, r.currency)]), color(r.gas_balance));
			if (r.loyalty_points) {
				frm.dashboard.add_indicator(__("Loyalty Points: {0}", [r.loyalty_points]), "blue");
			}
			return;
		}

		// One block per company, laid out like ERPNext's add_indicator_for_multicompany.
		frm.dashboard.stats_area.show();
		frm.dashboard.stats_area_row.addClass("flex").css("flex-wrap", "wrap");
		const line = (text, c) =>
			`<div class="badge-link small" style="margin-bottom:10px"><span class="indicator ${c}">${frappe.utils.escape_html(text)}</span></div>`;
		rows.forEach((r) => {
			let html = `<div class="flex-column col-xs-6"><div style="margin-top:10px"><h6>${frappe.utils.escape_html(r.company)}</h6></div>`;
			html += line(__("Annual Billing: {0}", [money(r.billing_this_year, r.currency)]), "blue");
			html += line(__("Cylinder: {0}", [money(r.cylinder_balance, r.currency)]), color(r.cylinder_balance));
			html += line(__("Gas: {0}", [money(r.gas_balance, r.currency)]), color(r.gas_balance));
			if (r.loyalty_points) html += line(__("Loyalty Points: {0}", [r.loyalty_points]), "blue");
			$(html + "</div>").appendTo(frm.dashboard.stats_area_row);
		});
	};
})();
