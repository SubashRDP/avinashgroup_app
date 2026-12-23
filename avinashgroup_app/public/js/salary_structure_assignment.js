// Allowances on the assignment: the allowances this person gets, at their rate.
// Picking the Salary Structure on a draft replaces the Allowances table with the
// structure's Allowance Rates (get_structure_allowances): remove the ones this
// person does not get and type the rates left at 0. Picking an allowance on a
// row fills its Rate from the structure; change it for this person. Yearly and
// hand-entered allowances are paid when entered, so they are not offered. The
// server checks the same on save (payroll/allowance.py).
frappe.ui.form.on("Salary Structure Assignment", {
	setup(frm) {
		frm.set_query("allowance", "custom_allowances", () => ({
			filters: {
				custom_is_allowance: 1,
				disabled: 0,
				custom_allowance_kind: ["not in", ["Entered by Hand", "Yearly"]],
			},
		}));
	},

	salary_structure(frm) {
		if (frm.doc.docstatus !== 0 || !frm.doc.salary_structure) return;
		frappe.call({
			method: "avinashgroup_app.payroll.allowance.get_structure_allowances",
			args: { salary_structure: frm.doc.salary_structure },
			callback(r) {
				frm.clear_table("custom_allowances");
				(r.message || []).forEach((d) =>
					frm.add_child("custom_allowances", { allowance: d.allowance, rate: d.rate, unit: d.unit })
				);
				frm.refresh_field("custom_allowances");
			},
		});
	},
});

frappe.ui.form.on("Assignment Allowance", {
	allowance(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.allowance) {
			frappe.model.set_value(cdt, cdn, "unit", "");
			return;
		}
		if (!frm.doc.salary_structure) {
			frappe.show_alert({ message: __("Pick the Salary Structure first: it holds the usual rates"), indicator: "orange" });
		}
		frappe.call({
			method: "avinashgroup_app.payroll.allowance.get_rate_for_assignment",
			args: { salary_structure: frm.doc.salary_structure || "", allowance: row.allowance },
			callback(r) {
				if (!r.message) return;
				frappe.model.set_value(cdt, cdn, "unit", r.message.unit);
				frappe.model.set_value(cdt, cdn, "rate", r.message.rate);
			},
		});
	},
});

// Gov Increments table (payroll/grade.py): a new row starts on the assignment's
// From Date; change it for an increment that starts later. The server fills the
// Fiscal Year and adds the rows dated on or before From Date into the total.
frappe.ui.form.on("Salary Structure Assignment", {
	custom_gov_increment_rows_add(frm, cdt, cdn) {
		if (frm.doc.from_date) frappe.model.set_value(cdt, cdn, "from_date", frm.doc.from_date);
	},
});

// New fiscal year (payroll/grade.py): a new assignment whose From Date is past
// the previous assignment's fiscal year opens at last year's opening + current
// grade. Filled here as soon as Employee / From Date are set so HR sees it and
// can change it; a figure HR typed (anything but blank or last year's copied
// opening) is left alone. The server applies the same rule on first save.
function agp_fill_new_year_opening(frm) {
	if (!frm.is_new() || !frm.doc.employee || !frm.doc.from_date) return;
	frappe.call({
		method: "avinashgroup_app.payroll.grade.get_new_year_opening",
		args: { employee: frm.doc.employee, from_date: frm.doc.from_date },
		callback(r) {
			if (!r.message) return;
			const current = flt(frm.doc.custom_opening_grade, 2);
			const copied = (r.message.previous_openings || []).map((v) => flt(v, 2));
			if (current && !copied.includes(current)) return;
			frm.set_value("custom_opening_grade", r.message.opening);
		},
	});
}

frappe.ui.form.on("Salary Structure Assignment", {
	employee: agp_fill_new_year_opening,
	from_date: agp_fill_new_year_opening,
});
