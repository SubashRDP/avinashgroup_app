// Customer / Supplier form, "View" menu: the reports open with the party's own
// company (custom_company). ERPNext's buttons pass only the party, so the
// report's Company stays blank, or on the user's default company.
// Also adds "Ageing Report Summary" for the same party.

const PARTY_REPORTS = {
	Customer: [
		{ label: "Accounts Receivable", report: "Accounts Receivable" },
		{ label: "Accounting Ledger", report: "General Ledger" },
		{ label: "Ageing Report Summary", report: "Ageing Report Summary" },
	],
	Supplier: [
		{ label: "Accounting Ledger", report: "General Ledger" },
		{ label: "Accounts Payable", report: "Accounts Payable" },
		{ label: "Ageing Report Summary", report: "Ageing Report Summary" },
	],
};

frappe.ui.form.on("Customer", { refresh: add_party_report_buttons });
frappe.ui.form.on("Supplier", { refresh: add_party_report_buttons });

function add_party_report_buttons(frm) {
	if (frm.is_new()) return;

	PARTY_REPORTS[frm.doctype].forEach(({ label, report }) => {
		// The Ageing report is open to the accounts roles only; do not offer it to others.
		if (report === "Ageing Report Summary" && !(frappe.boot.user.all_reports || {})[report]) return;

		remove_view_button(frm, label);
		frm.add_custom_button(__(label), () => open_party_report(frm, report), __("View"));
	});
}

// Drops ERPNext's own button: the one in the View group, and its copy in the
// "..." menu that phones show. (Adding a second one with the same label would
// be ignored, so it has to go first.)
function remove_view_button(frm, label) {
	frm.remove_custom_button(label, "View");
	const menu_label = `${__("View")} > ${__(label)}`;
	frm.page.menu
		.find(".menu-item-label")
		.filter((i, el) => $(el).text().trim() === menu_label)
		.closest("li")
		.remove();
}

function open_party_report(frm, report) {
	const options = {
		party_type: frm.doctype,
		party: [frm.doc.name],
	};
	if (report === "General Ledger") {
		options.party_name = frm.doc[frm.doctype === "Customer" ? "customer_name" : "supplier_name"];
	}
	// No company on the party (Supplier's is optional): leave the report's own default.
	if (frm.doc.custom_company) options.company = frm.doc.custom_company;

	frappe.set_route("query-report", report, options);
}
