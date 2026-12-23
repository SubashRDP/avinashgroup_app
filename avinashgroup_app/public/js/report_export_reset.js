// One report's Excel export leaking into the next report.
//
// Frappe builds the query-report screen ONCE (frappe.query_report) and reuses
// it for every report opened in the tab; switching reports only calls
// load_report() on the same object. Seven of our reports replace that object's
// export_report() in their onload with their own Excel builder (Purchase
// Register, Sales Register, Party Ledger, Party Ledger Summary, Materialized
// Report, Materialized Return Report, Custom Supplier Quotation Comparison).
// load_report() resets the export dialog but never that function, so the next
// report's Menu → Export → Excel ran the previous report's code: a client
// exporting the TDS report got the Purchase Register file, and a page refresh
// (a fresh object) "fixed" it.
//
// Fix, for every report at once: when a new report loads, drop the previous
// report's export_report so Frappe's own (the prototype's) is back. A report
// with its own export installs it again in its onload, which Frappe runs later
// in the same load (load_report → refresh_report → onload). Reopening the same
// report does not call load_report, so its export stays.
//
// Deliberately narrow: only export_report is reset; the seven reports are not
// changed. Frappe's report.bundle.js (where QueryReport lives) is in frappe's
// app_include_js, which loads before this app's.
(function () {
	const QueryReport = frappe.views && frappe.views.QueryReport;
	if (!QueryReport || QueryReport.prototype.__agp_export_reset) return;

	const load_report = QueryReport.prototype.load_report;
	QueryReport.prototype.load_report = function (...args) {
		if (Object.prototype.hasOwnProperty.call(this, "export_report")) {
			delete this.export_report;
		}
		return load_report.apply(this, args);
	};
	QueryReport.prototype.__agp_export_reset = true;
})();
