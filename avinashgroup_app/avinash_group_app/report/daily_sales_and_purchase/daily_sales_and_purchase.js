// Copyright (c) 2026, Raindrop and contributors
// For license information, please see license.txt
// Rules and columns: docs/daily-sales-and-purchase.md

const DSP_REPORT = "Daily Sales and Purchase";
const DSP_ITEMS =
	"avinashgroup_app.avinash_group_app.report.material_in_out_report.material_in_out_report.get_company_items";
const DSP_MONTH =
	"avinashgroup_app.avinash_group_app.report.gas_stock_ledger.gas_stock_ledger.get_bs_month_period";

const DSP_BOLD = ["opening", "total", "daytotal", "grand", "day", "margin"];

frappe.query_reports[DSP_REPORT] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "MultiSelectList",
			reqd: 1,
			get_data: (txt) => frappe.db.get_link_options("Company", txt),
			// a MultiSelectList must be given a list, not a name
			default: [frappe.defaults.get_user_default("Company")].filter(Boolean),
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "view",
			label: __("View"),
			fieldtype: "Select",
			options: ["Summary", "Day, Item and UOM", "Day Total", "Period by UOM", "Vouchers"].join("\n"),
			default: "Summary",
			reqd: 1,
		},
		{
			fieldname: "scope",
			label: __("Items"),
			fieldtype: "Select",
			options: ["LP Gas", "All Goods", "Goods and Charges"].join("\n"),
			default: "All Goods",
		},
		{
			fieldname: "weight_unit",
			label: __("Weight In"),
			fieldtype: "Select",
			options: ["Kg", "MT"].join("\n"),
			default: "Kg",
			reqd: 1,
		},
		{
			fieldname: "item_code",
			label: __("Only Items"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				const companies = frappe.query_report.get_filter_value("company") || [];
				if (!companies.length) return [];
				return frappe
					.call({ method: DSP_ITEMS, args: { company: companies, txt: txt } })
					.then((r) => r.message || []);
			},
		},
		{
			// with this, Branch, Customer or Supplier set, only some movements
			// are listed and the report states no balance
			fieldname: "movement",
			label: __("Show"),
			fieldtype: "Select",
			options: ["Sales and Purchase", "Sales", "Purchase"].join("\n"),
			default: "Sales and Purchase",
		},
		{
			fieldname: "branch",
			label: __("Branch"),
			fieldtype: "Link",
			options: "Branch",
			get_query: () => ({
				filters: { custom_company: ["in", frappe.query_report.get_filter_value("company") || []] },
			}),
		},
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
		{
			// blank: the start of the fiscal year From Date is in
			fieldname: "count_from",
			label: __("Count Stock From"),
			fieldtype: "Date",
		},
		{ fieldname: "show_vat", label: __("Show VAT"), fieldtype: "Check", default: 0 },
	],

	formatter: function (value, row, column, data, default_formatter) {
		if (!data) return default_formatter(value, row, column, data);
		// nothing bought or sold is blank, not a 0 that reads as a figure
		if (value === undefined || value === null) return "";
		if (column.fieldname === "entered_to" && value) {
			return `<b style="color:var(--red-600)">${frappe.utils.escape_html(value)}</b>`;
		}
		if (data._kind === "day") {
			return ["particulars", "uom"].includes(column.fieldname)
				? `<b style="color:var(--heading-color)">${frappe.utils.escape_html(value)}</b>`
				: "";
		}
		const negative = typeof value === "number" && value < 0;
		// counts of cylinders read 120, weights and loose kg keep their decimals
		// (a column precision of 0 is read as "not set", so it is formatted here)
		if ((column.fieldname.endsWith("_qty") || column.fieldname === "uom_balance") && Number.isInteger(value)) {
			value = `<div style="text-align:right">${format_number(value, null, 0)}</div>`;
		} else {
			value = default_formatter(value, row, column, data);
		}
		if (negative && (["opening", "balance", "uom_balance", "closing", "change"].includes(column.fieldname) || data._kind === "margin")) {
			value = `<span style="color:var(--red-600)">${value}</span>`;
		} else if (data._kind === "return") {
			value = `<span style="color:var(--orange-600)">${value}</span>`;
		}
		return DSP_BOLD.includes(data._kind) ? `<b>${value}</b>` : value;
	},

	// Columns no wider than what is in them, so Balance is on screen beside the
	// sales. rdp_common_app's shared Fit Columns holds every column at 120px and
	// steps aside when a report defines this.
	autoFitColumns: function (dt) {
		const wrapper = dt && dt.datatableWrapper;
		if (!wrapper) return;
		const columns = dt.datamanager.getColumns(true) || [];
		columns.forEach((col) => {
			let width = 46;
			const header = wrapper.querySelector(".dt-cell__content--header-" + col.colIndex);
			const measure = (el) => {
				const range = document.createRange();
				range.selectNodeContents(el);
				return Math.ceil(range.getBoundingClientRect().width) + 18;
			};
			if (header && col.fieldname) {
				// the title's own text, not the sort and resize marks beside it
				const title = Array.from(header.childNodes).find(
					(node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim()
				);
				width = Math.max(width, measure(title || header) + 12);
			}
			const cells = wrapper.querySelectorAll(
				// body only: the filter row's inputs are as wide as the column
				".dt-scrollable .dt-cell__content--col-" + col.colIndex
			);
			for (let i = 0; i < Math.min(120, cells.length); i++) {
				// an aligned <div> is as wide as its cell: measure the text in it
				const inner = cells[i].querySelector("div, span, b, a") || cells[i];
				width = Math.max(width, measure(inner));
			}
			width = Math.min(width, 300);
			dt.datamanager.updateColumn(col.colIndex, { width: width });
			dt.columnmanager.setColumnHeaderWidth(col.colIndex);
			dt.columnmanager.setColumnWidth(col.colIndex);
		});
		if (dt.style && dt.style.setBodyStyle) dt.style.setBodyStyle();
	},

	after_datatable_render: function (dt) {
		// after the datatable's own sizing pass, or these widths are overwritten
		const me = frappe.query_reports[DSP_REPORT];
		window.requestAnimationFrame(() => setTimeout(() => me.autoFitColumns(dt), 150));
	},

	onload: function (report) {
		const set_period = (from_date, to_date) => report.set_filter_value({ from_date, to_date });
		const today = frappe.datetime.get_today();
		const yesterday = frappe.datetime.add_days(today, -1);
		const month = (preset) =>
			frappe
				.call({ method: DSP_MONTH, args: { preset: preset } })
				.then((r) => r.message && set_period(r.message.from_date, r.message.to_date));
		report.page.add_inner_button(__("Today"), () => set_period(today, today), __("Period"));
		report.page.add_inner_button(__("Yesterday"), () => set_period(yesterday, yesterday), __("Period"));
		report.page.add_inner_button(__("This Month"), () => month("This Month"), __("Period"));
		report.page.add_inner_button(__("Last Month"), () => month("Last Month"), __("Period"));
	},
};
