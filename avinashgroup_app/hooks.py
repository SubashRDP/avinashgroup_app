from avinashgroup_app.utils.audit_file_manager import AuditEventMapper
from avinashgroup_app.custom_code.fiscal_year_filter import FILTERED_DOCTYPES

app_name = "avinashgroup_app"
app_title = "Avinash Group App"
app_publisher = "Raindrop"
app_description = "Avinash Group App"
app_email = "subash@raindropinc.com"
app_license = "mit"

page_renderer = ["avinashgroup_app.biometric.iclock.IclockRenderer"]

# the customer portal's notification bell — website pages, not the desk
# ?v= is a cache buster. Plain files under public/ are served without a content
# hash, so a phone that has the file keeps it — the bell reached a customer's
# handset in a half-finished state for exactly this reason. Bump on every edit.
# One standard menu on every customer portal page — see portal_nav.py.
update_website_context = "avinashgroup_app.portal_nav.update_website_context"

web_include_js = [
    "/assets/avinashgroup_app/js/portal_notifications.js?v=2",
    # login popup for customer portal users — see doctype "Portal Announcement".
    # Same file is in app_include_js so it also fires on the desk.
    "/assets/avinashgroup_app/js/portal_announcement.js?v=14",
    # "(n) unread" badge on the portal sidebar's Announcements link. Website only —
    # the link lives in Portal Settings, so there is nothing to decorate on the desk.
    "/assets/avinashgroup_app/js/portal_announcement_badge.js?v=2",
    # "Customer Statement" in a Sales Order's Actions menu (/orders has its own header).
    "/assets/avinashgroup_app/js/portal_orders_buttons.js?v=1",
    # Portal pages in the phone ☰ menu on custom pages (Place Order, Product Wise
    # Invoice Details, ...), which keep show_sidebar off — see portal_menu.py.
    "/assets/avinashgroup_app/js/portal_mobile_menu.js?v=1",
]

app_include_js = [
    # login popup for customer portal users, desk side — see web_include_js
    "/assets/avinashgroup_app/js/portal_announcement.js?v=14",
    # Wraps frappe.msgprint / show_alert to drop ERPNext's informational
    # negative-stock notifications (blue "Warning on Negative Stock",
    # green "valuation reposting in progress"). Load first so the wrapper is
    # in place before any transaction can emit them. Does NOT affect the red
    # blocking "Insufficient Stock" error (that is server-side).
    "/assets/avinashgroup_app/js/suppress_negative_stock_msg.js?v=1.0",
    "/assets/avinashgroup_app/js/fiscal_year_cache.js?v=1.0",
    # Shared cell renderers for the HR/payroll reports (stacked employee cell).
    "/assets/avinashgroup_app/js/hr_report_common.js?v=1.0",
    # A report that replaces Export (Purchase Register, Party Ledger, ...) must not
    # leave it on the shared report screen for the next report opened in the tab.
    "/assets/avinashgroup_app/js/report_export_reset.js?v=1.0",
    "/assets/avinashgroup_app/js/approval_workflow_common.js?v=1.0",
    "/assets/avinashgroup_app/js/purchase_taxes_common.js?v=3.3",
    # Buying amounts (line amount, VAT / TDS / excise, header-discount shares) rounded
    # half-up in the form preview; server half is custom_code/common/purchase_paisa_rounding.py.
    "/assets/avinashgroup_app/js/purchase_paisa_rounding.js?v=1.0",
    "/assets/avinashgroup_app/js/selling_taxes_common.js?v=1.2",
    "/assets/avinashgroup_app/js/sales_warehouse_common.js?v=1.3",
    # Loaded globally (not doctype_js) so it survives even when another app's
    # Sales Invoice doctype_js errors and breaks the concatenated form-script on a
    # site. Must come AFTER sales_warehouse_common.js (defines _fetch_selling_wh).
    # 4.5 = 4.4 (POS logic) merged with 3.7 (credit banner rebuild). Both sides
    # changed this file, so the buster has to clear BOTH caches.
    "/assets/avinashgroup_app/js/sales_invoice.js?v=5.1",
    # "Create > PDC Cheque" on submitted Sales / Purchase Invoices. Global for the
    # same reason as sales_invoice.js above. See pdc/lifecycle.py make_from_invoice.
    "/assets/avinashgroup_app/js/invoice_pdc.js?v=1.0",
    # Get Items From > Sales Order picker with Miti / ID / Customer / Qty / Amount.
    "/assets/avinashgroup_app/js/sales_invoice_so_picker.js?v=1.3",
    # Billing nudges toward invoicing from the Sales Order: customer popup,
    # swipe-in pending-orders drawer on the invoice, and the new-order cards
    # sales staff get live. See custom_code/SalesInvoice/pending_orders.py.
    "/assets/avinashgroup_app/js/sales_invoice_pending_orders.js?v=10",
    "/assets/avinashgroup_app/js/sales_order_alerts.js?v=4",
    # Shift Early Closure month sheet (many days / Excel import), opened from
    # Monthly Attendance BS and the Shift Early Closure list. See
    # hr/shift_early_closure_sheet.py.
    "/assets/avinashgroup_app/js/shift_early_closure_sheet.js?v=2",
    "/assets/avinashgroup_app/js/global_filter.js?v=1.9",
    "/assets/avinashgroup_app/js/company_filter.js?v=2.4",
    "/assets/avinashgroup_app/js/approval_field_visibility.js?v=1.2",
    "/assets/avinashgroup_app/js/approval_workflow_auto.js?v=1.0",
    # v3.5: stale-value clear on auto flip + wildcard scope watching (SCOPE_FIELDS removed)
    "/assets/avinashgroup_app/js/auto_update_document_no.js?v=3.5",
    "/assets/avinashgroup_app/js/auto_fiscal_year.js?v=1.0",
    "/assets/avinashgroup_app/js/report_print_orientation.js?v=11",
    "/assets/avinashgroup_app/js/vehicle_mandatory.js?v=1.0",
    # print_bridge defines avinash.print_bridge; load it before the two files
    # that route raw jobs through it — ngi_print (Print-view button) and
    # company_print (form printer icon). QZ Tray is fully replaced, so qz_sign.js
    # is no longer loaded.
    "/assets/avinashgroup_app/js/print_bridge.js?v=1.1",
    "/assets/avinashgroup_app/js/ngi_print.js?v=1.7",
    # must load after ngi_print.js — it chains that file's PrintView descriptor
    "/assets/avinashgroup_app/js/company_print.js?v=2.0",
    "/assets/avinashgroup_app/js/list_cleanup.js?v=1.2",
    # HR dashboard at the top of the stock HR workspace; loads the dashboard
    # itself (hr_dashboard.js/.css) only when HR is opened.
    "/assets/avinashgroup_app/js/hr_workspace.js?v=1",
    # Selling / Buying dashboards at the top of those stock workspaces; loads
    # trade_dashboard.js/.css only when one of them is opened.
    "/assets/avinashgroup_app/js/trade_workspace.js?v=2",
    # "Audit Trail" entry in the ⋯ menu of tracked forms; opens the Document
    # Audit Trail page (avinash_group_app/page/document_audit_trail).
    "/assets/avinashgroup_app/js/document_audit_trail_menu.js?v=1",
]

# report_print_portrait.css is no longer loaded globally — it would change every
# doctype print format too. report_print_orientation.js injects it dynamically
# only when the user is on a query-report route.
app_include_css = [
    "/assets/avinashgroup_app/css/desk_focus.css?v=1.1",
    "/assets/avinashgroup_app/css/list_cleanup.css?v=2.1",
    # glass look for the pending-order popup, drawer and new-order cards
    "/assets/avinashgroup_app/css/sales_pending_orders.css?v=8",
]

doctype_list_js = {
    # List view shows the real status ("To Deliver and Bill") instead of ERPNext's "Overdue".
    "Sales Order": "public/js/sales_order_list.js",
    # "Guide" on the list: make a memo template by duplicating "Memo".
    # memo_log_guide.js first: the template guide uses its styles and drawings.
    "Document Template": ["public/js/memo_log_guide.js", "public/js/memo_template_guide.js"],
}

doctype_js = {
    # Approval-workflow UI (banner + reject dialog) is now generic — see
    # approval_workflow_auto.js in app_include_js. No per-doctype file needed;
    # any doctype set up via setup_workflow gets it automatically.
    # moved here from app_include_js: form-only handlers, and doctype_js gets
    # automatic cache invalidation (no manual ?v= bumps)
    # "Sales Invoice": moved to app_include_js (global) — a broken doctype_js from
    # another app was aborting the concatenated Sales Invoice form-script on some
    # sites, which stopped these handlers from registering. Global load avoids that.
    "Payment Entry": "public/js/payment_entry.js",
    # buying_guide.js: the step-by-step English / Nepali "Guide" on every form of the
    # purchase flow (Material Request -> RFQ -> Supplier Quotation -> Purchase Order)
    "Material Request": ["public/js/material_request.js", "public/js/buying_guide.js"],
    "Request for Quotation": "public/js/buying_guide.js",
    "Purchase Order": ["public/js/purchase_order.js", "public/js/buying_guide.js"],
    "Supplier Quotation": ["public/js/back_to_material_request.js", "public/js/buying_guide.js"],
    # memo_log_guide.js: the same kind of English / Nepali "Guide" for Memo Log
    "Memo Log": "public/js/memo_log_guide.js",
    "Purchase Invoice": "public/js/pi.js",
    # Hold / Close / Cancel ask for a reason and save it in the "Reason" field.
    # See custom_code/sales_order_status_reason.py.
    "Sales Order": "public/js/sales_order_status_reason.js",
    "Journal Entry": "public/js/journal_entry.js",
    "Attendance": "public/js/attendance.js",
    "Payroll Entry": "public/js/payroll_entry.js",
    # Allowances on the assignment: picked allowance → the structure's rate. See payroll/allowance.py.
    "Salary Structure Assignment": "public/js/salary_structure_assignment.js",
    # The structure's Allowance Rates: allowances only. See payroll/allowance.py.
    "Salary Structure": "public/js/salary_structure.js",
    # Accounts rows: every account column filtered to the row's company. See payroll/allowance.py.
    "Salary Component": "public/js/salary_component.js",
    # "Move Staff to This Shift" on a rotational shift. See hr/shift_rotation.py.
    "Shift Type": "public/js/shift_type.js",
    # party_report_buttons.js: View menu reports open with the party's company.
    "Customer": ["public/js/party_duplicate_check.js", "public/js/party_default_account.js", "public/js/customer_portal_access_button.js", "public/js/party_report_buttons.js", "public/js/customer_dashboard_balances.js"],
    "Supplier": ["public/js/party_duplicate_check.js", "public/js/party_default_account.js", "public/js/party_report_buttons.js"],
    "Item": "public/js/item_default_account.js",
    # New Bank-type Account → popup to create its Bank Account. See custom_code/bank_account_from_account.py.
    "Account": "public/js/account.js",
}

purchase_invoice_specific_events = {
    "before_submit": "avinashgroup_app.custom_code.excise_ledger.modify_gl_entries",
    "on_submit": "avinashgroup_app.custom_code.stock_revaluation.on_purchase_invoice_submit",
    "before_validate": "avinashgroup_app.custom_code.common.purchase_taxes_handler.before_validate_purchase_invoice",
    "before_save": "avinashgroup_app.custom_code.common.purchase_taxes_handler.before_save_purchase_invoice",
    "validate": [
        "avinashgroup_app.custom_code.common.purchase_taxes_handler.validate_purchase_invoice",
        "avinashgroup_app.custom_code.vehicle_mandatory.validate_purchase_invoice",
        "avinashgroup_app.custom_code.tds_party_mandatory.validate_purchase_invoice",
        "avinashgroup_app.custom_code.return_branch.validate_return_branch",
        "avinashgroup_app.custom_code.gas_purchase_remarks.set_transport_remarks",
    ],
}

purchase_order_events = {
    "before_save": "avinashgroup_app.custom_code.common.purchase_taxes_handler.before_save_purchase_order",
    "validate": "avinashgroup_app.custom_code.common.purchase_taxes_handler.validate_purchase_order"
}

purchase_receipt_events = {
    "before_save": "avinashgroup_app.custom_code.common.purchase_taxes_handler.before_save_purchase_receipt",
    "validate": "avinashgroup_app.custom_code.common.purchase_taxes_handler.validate_purchase_receipt"
}

supplier_quotation_events = {
    "before_save": "avinashgroup_app.custom_code.common.purchase_taxes_handler.before_save_supplier_quotation",
    "validate": "avinashgroup_app.custom_code.common.purchase_taxes_handler.validate_supplier_quotation"
}

sales_invoice_specific_events = {
    "before_validate": [
        "avinashgroup_app.custom_code.SalesInvoice.salesinvoice_taxes.before_validate_salesinvoice",
        # posting_date and custom_invoice_miti are read-only on the form; the BS
        # miti is derived from the posting date here so it stays fillable.
        "avinashgroup_app.custom_code.SalesInvoice.posting_miti.set_invoice_miti",
    ],
    # Tax pipeline runs on `validate`, NOT `before_save`: desk Save on a Sales
    # Invoice draft is escalated to Submit (save_and_submit.py), and Frappe runs
    # `before_submit` instead of `before_save` on that path — a before_save hook
    # would silently skip building the taxes table on every desk-created invoice.
    # `validate` runs on both save and submit-on-create (same pitfall as
    # attendance_events below). Pipeline first, then validate_salesinvoice,
    # which asserts the taxes table matches the computed VAT/excise totals.
    # credit_control runs last: it reads doc.grand_total, which is only final
    # after the tax pipeline above has built the taxes table and totals.
    "validate": [
        "avinashgroup_app.custom_code.return_branch.validate_return_branch",
        "avinashgroup_app.custom_code.SalesInvoice.salesinvoice_taxes.before_save_salesinvoice",
        "avinashgroup_app.custom_code.SalesInvoice.salesinvoice_taxes.validate_salesinvoice",
        "avinashgroup_app.custom_code.SalesInvoice.credit_control.validate_sales_invoice",
    ],
    # IRD copy labeling: count real prints (Tax Invoice / Copy of Original / Copy of Original 2 ...)
    "before_print": "avinashgroup_app.custom_code.SalesInvoice.print_count.before_print",
}

customer_notice_events = {
    "on_submit": "avinashgroup_app.custom_code.customer_notifications.notify_customer",
}

cbms_sales_invoice_events = {
    "on_submit": "avinashgroup_app.custom_code.CBMS.sales_invoice_hooks.on_submit",
    # IRD immutability from the CBMS cutoff date (enable_from_date): in-scope
    # invoices can never be cancelled or deleted; onload flags them so the desk
    # form hides those menu entries too.
    "onload": "avinashgroup_app.custom_code.CBMS.sales_invoice_hooks.onload",
    "before_cancel": "avinashgroup_app.custom_code.CBMS.sales_invoice_hooks.before_cancel",
    "on_trash": "avinashgroup_app.custom_code.CBMS.sales_invoice_hooks.on_trash",
}

quotation_events = {
    "before_validate": "avinashgroup_app.custom_code.common.selling_taxes_handler.before_validate_quotation",
    "before_save": "avinashgroup_app.custom_code.common.selling_taxes_handler.before_save_quotation",
    "validate": "avinashgroup_app.custom_code.SalesInvoice.salesinvoice_taxes.validate_quotation"
}

sales_order_events = {
    "before_validate": "avinashgroup_app.custom_code.common.selling_taxes_handler.before_validate_sales_order",
    "before_save": "avinashgroup_app.custom_code.common.selling_taxes_handler.before_save_sales_order",
    "validate": "avinashgroup_app.custom_code.SalesInvoice.salesinvoice_taxes.validate_sales_order",
    # tells the customer their order is confirmed; never raises
    "on_submit": "avinashgroup_app.custom_code.customer_notifications.notify_customer",
}

delivery_note_events = {
    "before_validate": "avinashgroup_app.custom_code.common.selling_taxes_handler.before_validate_delivery_note",
    "before_save": "avinashgroup_app.custom_code.common.selling_taxes_handler.before_save_delivery_note",
    "validate": "avinashgroup_app.custom_code.SalesInvoice.salesinvoice_taxes.validate_delivery_note",
    "on_submit": "avinashgroup_app.custom_code.customer_notifications.notify_customer",
}

material_request_events = {
    "validate": "avinashgroup_app.custom_code.common.purchase_taxes_handler.validate_material_request"
}

rfq_events = {
    "validate": "avinashgroup_app.custom_code.common.purchase_taxes_handler.validate_request_for_quotation"
}

journal_entry_events = {
    "validate": [
        "avinashgroup_app.custom_code.vehicle_mandatory.validate_journal_entry",
        "avinashgroup_app.custom_code.tds_party_mandatory.validate_journal_entry",
    ],
}

# All three run on `validate`, NOT `before_save`: auto attendance creates
# Attendance already submitted (insert with docstatus=1), and Frappe runs
# `before_submit` instead of `before_save` on that path — before_save hooks
# would silently never fire for device-marked attendance. `validate` runs on
# both save and submit-on-create.
attendance_events = {
    "validate": [
        "avinashgroup_app.payroll.attendance_allowance.set_holiday_flag",
        # A day spent on submitted Field Duty is not Absent (hr/field_duty.py).
        "avinashgroup_app.hr.field_duty.mark_present_if_on_duty",
        "avinashgroup_app.biometric.attendance_override.set_shift_deviation_fields",
        "avinashgroup_app.biometric.attendance_override.enforce_late_arrival_half_day",
        # Came to the office while on approved leave: half a day, not a full
        # day of leave (policy 3.4). Runs after HRMS has set the status to
        # On Leave from the leave application.
        "avinashgroup_app.biometric.attendance_override.half_day_when_working_on_leave",
    ],
    # Late Excused can be ticked on a submitted day (no cancel and amend);
    # validate does not run then, so these two carry the late rule instead.
    "before_update_after_submit": "avinashgroup_app.biometric.attendance_override.check_late_excuse_change",
    "on_update_after_submit": "avinashgroup_app.biometric.attendance_override.apply_late_excuse_change",
}

# Jinja helpers for print formats (e.g. BS date on the Nepal Gas invoice)
jinja = {
    "methods": [
        "avinashgroup_app.custom_code.CBMS.utils.bs_date_str",
        "avinashgroup_app.custom_code.SalesInvoice.print_count.invoice_copy_titles",
    ],
}

doc_events = AuditEventMapper.get_doc_events()

def _add_doc_event(doctype, event, handler):
    if doctype not in doc_events:
        doc_events[doctype] = {}
    existing = doc_events[doctype].get(event)

    new_handlers = handler if isinstance(handler, list) else [handler]
    existing_list = (
        list(existing) if isinstance(existing, list) else ([existing] if existing else [])
    )

    for h in new_handlers:
        if h not in existing_list:
            existing_list.append(h)

    if not existing_list:
        return
    doc_events[doctype][event] = (
        existing_list if len(existing_list) > 1 else existing_list[0]
    )

for _event, _handler in purchase_invoice_specific_events.items():
    _add_doc_event("Purchase Invoice", _event, _handler)

for _event, _handler in purchase_order_events.items():
    _add_doc_event("Purchase Order", _event, _handler)

for _event, _handler in purchase_receipt_events.items():
    _add_doc_event("Purchase Receipt", _event, _handler)

for _event, _handler in supplier_quotation_events.items():
    _add_doc_event("Supplier Quotation", _event, _handler)

for _event, _handler in sales_invoice_specific_events.items():
    _add_doc_event("Sales Invoice", _event, _handler)

for _event, _handler in cbms_sales_invoice_events.items():
    _add_doc_event("Sales Invoice", _event, _handler)

for _event, _handler in customer_notice_events.items():
    _add_doc_event("Sales Invoice", _event, _handler)

for _event, _handler in quotation_events.items():
    _add_doc_event("Quotation", _event, _handler)

for _event, _handler in sales_order_events.items():
    _add_doc_event("Sales Order", _event, _handler)

for _event, _handler in delivery_note_events.items():
    _add_doc_event("Delivery Note", _event, _handler)

for _event, _handler in material_request_events.items():
    _add_doc_event("Material Request", _event, _handler)

for _event, _handler in rfq_events.items():
    _add_doc_event("Request for Quotation", _event, _handler)

for _event, _handler in journal_entry_events.items():
    _add_doc_event("Journal Entry", _event, _handler)

# Journals HRMS writes itself (payroll accrual, advance payout) get a JV Type
# before the numbering reads it — first in the chain, ahead of the naming hooks.
_je = doc_events.setdefault("Journal Entry", {})
_existing = _je.get("before_insert")
_je["before_insert"] = [
    "avinashgroup_app.payroll.hr_journal.default_jv_type",
    # Same for ERPNext's asset entries (depreciation, scrap). fixed_assets/asset_journal_entries.py
    "avinashgroup_app.fixed_assets.asset_journal_entries.set_jv_type",
    # And for the entry reconciliation makes when a return pays an invoice.
    # avinash_group_app/doctype/bulk_payment_reconciliation/reconciliation_journal.py
    "avinashgroup_app.avinash_group_app.doctype.bulk_payment_reconciliation.reconciliation_journal.set_jv_type",
] + (
    list(_existing) if isinstance(_existing, list) else ([_existing] if _existing else [])
)

# Supplier ticked "Is Transporter" → added to the Transporter list used by
# "Name of Transportor" on PI / PR. See custom_code/transporter.py.
_add_doc_event("Supplier", "on_update", "avinashgroup_app.custom_code.transporter.add_supplier_as_transporter")

# Accounts ticked "Is Vehicle Account" keep their Sub type list filled with the
# company's vehicles. See custom_code/vehicle_account.py.
_add_doc_event("Vehicle", "after_insert", "avinashgroup_app.custom_code.vehicle_account.add_vehicle_to_accounts")
_add_doc_event("Account", "validate", "avinashgroup_app.custom_code.vehicle_account.fill_vehicles_when_ticked")
_add_doc_event("Account", "validate", "avinashgroup_app.custom_code.vehicle_account.block_duplicate_vehicles")

# Payment unlinked from an Expense Claim → the claim goes back to Unpaid.
# See custom_code/expense_claim.py.
_add_doc_event("Unreconcile Payment", "on_submit", "avinashgroup_app.custom_code.expense_claim.update_claims_after_unlink")

for _event, _handler in attendance_events.items():
    _add_doc_event("Attendance", _event, _handler)
# Leave approved for a day the person already punched on: HRMS updates an
# existing row with db_set, so the validate hook above never sees it (policy 3.4).
_add_doc_event("Leave Application", "on_submit", "avinashgroup_app.biometric.attendance_override.on_leave_submit")
# Cancelled: HRMS cancels the leave's On Leave / Half Day rows and marks nothing
# in their place; a past day with punches is marked again from them.
_add_doc_event("Leave Application", "on_cancel", "avinashgroup_app.biometric.attendance_override.on_leave_cancel")

# Employee Checkin lifecycle: keep the day's IN/OUT alternation consistent when
# punches are entered, edited or deleted via desk/API. On a past day the hand
# change re-marks the day's attendance (hr/punch_correction: rebuilt from the
# punches, overtime re-measured, punch stamped for the report's highlight);
# today, and paid / leave days, keep the value-only refresh of a Present/Half
# Day row. before_validate drops a moved punch's attendance link so HRMS lets
# it move. Device ingest sets in_biometric_day_reconcile and is never per punch.
for _event in ("before_validate", "after_insert", "on_update", "after_delete"):
    _add_doc_event(
        "Employee Checkin",
        _event,
        f"avinashgroup_app.biometric.attendance_sync.checkin_{_event}",
    )

_add_doc_event(
    "Employee",
    "validate",
    "avinashgroup_app.biometric.employee.validate_unique_device_id",
)
# Women's Tax Rebate is ticked by HR for a woman whose only income is salary.
_add_doc_event("Employee", "validate", "avinashgroup_app.payroll.tax_relief.validate_womens_tax_rebate")
# A holiday worked earns overtime OR a replacement leave day, never both
# (policy 2.2/2.5) — the two ticks on the Employee. See hr/overtime.py.
_add_doc_event("Employee", "validate", "avinashgroup_app.hr.overtime.validate_employee_holiday_rule")
# Editing a Holiday List re-ticks Worked on Holiday on the attendance of the
# dates that changed; the flag otherwise keeps the list as it was on save.
_add_doc_event("Holiday List", "on_update", "avinashgroup_app.payroll.attendance_allowance.resync_holiday_flags")

# Dashain and leave encashment are paid on their own payout slip, not the
# month's salary slip: the slip takes its Payout from its Payroll Entry, and a
# payout slip is cut down to the payout's rows and the tax they add to the year.
# First of the slip's validate hooks; the others skip a payout slip. See
# payroll/special_payout.py.
_add_doc_event("Salary Slip", "before_validate", "avinashgroup_app.payroll.special_payout.set_slip_payout_type")
_add_doc_event("Salary Slip", "validate", "avinashgroup_app.payroll.special_payout.build_payout_slip")

# Fixed allowances from the employee's Allowances table, then the slip is
# recalculated so gross, tax and net include them. Ahead of the tax hooks below,
# which read the result. A hook, not a class: rdp_common_app owns the Salary
# Slip class override. See payroll/salary_slip.py.
_add_doc_event("Salary Slip", "validate", "avinashgroup_app.payroll.salary_slip.add_employee_allowances")

# Income tax: the slab computes it, the slip can override it by hand. Runs after
# the controller's validate, so the computed figure is already on the row.
# Retirement cap and women's rebate, which HRMS's slab cannot express. Runs
# before the manual override so a hand-typed figure still wins. See
# payroll/tax_relief.py.
_add_doc_event("Salary Slip", "validate", "avinashgroup_app.payroll.tax_relief.apply_tax_reliefs")
_add_doc_event(
    "Salary Slip",
    "validate",
    "avinashgroup_app.payroll.income_tax.apply_income_tax_override",
)

# A payroll run pays the BS month its posting date is in (the BS slip derives its
# period from the posting date). Refuse an entry posted in another month, and a
# slip whose month differs from its entry's. See payroll/bs_period_guard.py.
_add_doc_event("Payroll Entry", "validate", "avinashgroup_app.payroll.bs_period_guard.validate_payroll_entry")
_add_doc_event("Salary Slip", "validate", "avinashgroup_app.payroll.bs_period_guard.validate_salary_slip")
# Last of the slip's validate hooks: the day-by-day table needs the final net
# pay. Describes the slip only; never blocks a save. See payroll/daily_breakdown.py.
_add_doc_event("Salary Slip", "validate", "avinashgroup_app.payroll.daily_breakdown.build_daily_breakdown")

_clear_filter_cache = "avinashgroup_app.custom_code.globalfilter.globalfilter.clear_filter_config_cache"
for _dt in ("Company Filter Config", "Company Filter Field"):
    _add_doc_event(_dt, "on_update", _clear_filter_cache)
    _add_doc_event(_dt, "on_trash", _clear_filter_cache)

# Fiscal Year Filter Hooks
_clear_user_fiscal_cache = "avinashgroup_app.custom_code.fiscal_year_filter.clear_user_fiscal_cache"
_add_doc_event("User", "on_update", _clear_user_fiscal_cache)

# List view filtering via SQL WHERE conditions
permission_query_conditions = {
    _dt: f"avinashgroup_app.custom_code.fiscal_year_filter.query_conditions_{_dt.replace(' ', '_').lower()}"
    for _dt in FILTERED_DOCTYPES
}

# Per-document access control
has_permission = {
    _dt: "avinashgroup_app.custom_code.fiscal_year_filter.has_fiscal_year_permission"
    for _dt in FILTERED_DOCTYPES
}

# Portal Announcement History: the Customer role grants read in the doctype, and
# these two narrow it to logins listed in some Customer's Portal Users table.
_PAH = "avinashgroup_app.avinash_group_app.doctype.portal_announcement.portal_announcement"
permission_query_conditions["Portal Announcement History"] = f"{_PAH}.history_query_conditions"
has_permission["Portal Announcement History"] = f"{_PAH}.history_has_permission"
# ...and keeps it out of the desk search bar for staff who hold the Customer role
# without being portal users.
boot_session = f"{_PAH}.hide_history_from_non_portal_users"

# Detail page of the /portal_announcement_history portal list. A Portal
# Announcement is named after its title ("Happy Teej"), so the name carries spaces
# and only a <path:> rule delivers it intact; the page unquotes it.
website_route_rules = [
    {
        "from_route": "/portal_announcement_history/<path:name>",
        "to_route": "portal_announcement_history_detail",
    },
]

# Numbering Configuration engine: rule-driven numbering for EVERY doctype.
# Wildcard handlers run after the doctype-specific ones, preserving the old
# order (voucher logic first, engine last). Doctypes without enabled rules
# exit through a redis-cached gate at ~zero cost.
_add_doc_event("*", "validate", "avinashgroup_app.custom_code.Override.naming_series.apply_engine_numbering")
_add_doc_event("*", "before_save", "avinashgroup_app.custom_code.Override.naming_series.apply_engine_numbering")
_add_doc_event("*", "after_delete", "avinashgroup_app.custom_code.Override.naming_series.revert_engine_series_on_delete")

# An employee asking to work a different shift ("12-8 instead of 6-2 on Monday")
# cannot be approved while their standing open-ended assignment covers the date.
# Make room before HRMS inserts the requested assignment, and close the gap if
# the request is cancelled.
_add_doc_event("Shift Request", "validate", "avinashgroup_app.hr.shift_change.validate_request")
_add_doc_event("Shift Request", "before_submit", "avinashgroup_app.hr.shift_backdate.prepare_request")
_add_doc_event("Shift Request", "before_submit", "avinashgroup_app.hr.shift_change.make_room_for_request")
_add_doc_event("Shift Request", "before_cancel", "avinashgroup_app.hr.shift_backdate.prepare_request")
_add_doc_event("Shift Request", "on_cancel", "avinashgroup_app.hr.shift_change.close_gap_after_cancel")

# Shifts may be backdated. A change reaching into past days re-marks those days'
# attendance on the new shift (after the split above is complete), and is refused
# outright when those days are already paid. See hr/shift_backdate.py.
_add_doc_event("Shift Request", "validate", "avinashgroup_app.hr.shift_backdate.guard_paid_period")
_add_doc_event("Shift Request", "on_submit", "avinashgroup_app.hr.shift_backdate.rebuild_for_request")
_add_doc_event("Shift Request", "on_cancel", "avinashgroup_app.hr.shift_backdate.rebuild_for_request")
_add_doc_event("Shift Assignment", "validate", "avinashgroup_app.hr.shift_backdate.guard_paid_period")
_add_doc_event("Shift Assignment", "on_submit", "avinashgroup_app.hr.shift_backdate.rebuild_for_assignment")
_add_doc_event("Shift Assignment", "before_cancel", "avinashgroup_app.hr.shift_backdate.prepare_assignment_cancel")
_add_doc_event("Shift Assignment", "on_cancel", "avinashgroup_app.hr.shift_backdate.rebuild_for_assignment")

# Holiday work that earns replacement leave (officer / admin) is credited as a
# Compensatory Leave Request once attendance shows the day was worked; a daily
# job catches sheets approved ahead of the day. See hr/replacement_leave.py.
_add_doc_event("Overtime Sheet", "on_submit", "avinashgroup_app.hr.replacement_leave.on_sheet_submit")
_add_doc_event("Overtime Sheet", "on_cancel", "avinashgroup_app.hr.replacement_leave.on_sheet_cancel")
# Overtime paid 0 on any sheet nobody pressed "Measure from Attendance" on, so
# measuring runs on submit too. Only rows never measured — see overtime_settlement.
_add_doc_event("Overtime Sheet", "on_submit", "avinashgroup_app.hr.overtime_settlement.on_sheet_submit")

# BS (miti) dates beside the AD dates on the HR forms, filled server-side so
# slips and bulk-made documents carry them too. See hr/bs_dates.py.
for _dt in ("Leave Application", "Payroll Entry", "Employee", "Salary Slip"):
    _add_doc_event(_dt, "validate", "avinashgroup_app.hr.bs_dates.set_bs_dates")

# Allowances (payroll/allowance.py): an allowance's kind sets its attendance
# rule; the structure's Allowance Rates list the usual rates (changed only by a
# Salary Revision once submitted); the assignment's Allowances say which
# allowances each person gets, and their rate.
_add_doc_event("Salary Component", "validate", "avinashgroup_app.payroll.allowance.validate_salary_component")
# Leave encashment (payroll/leave_encashment.py): HRMS's Leave Encashment priced
# at the person's own basic per day, only at year end or separation as the
# Leave Type allows; its Additional Salary taxed in its own month, linked back
# so a cancel takes it with it; the person's draft slip refreshed.
_add_doc_event("Leave Encashment", "validate", "avinashgroup_app.payroll.leave_encashment.price_encashment")
_add_doc_event("Leave Encashment", "on_submit", "avinashgroup_app.payroll.leave_encashment.refresh_slip")
_add_doc_event("Leave Encashment", "on_cancel", "avinashgroup_app.payroll.leave_encashment.refresh_slip")
_add_doc_event("Additional Salary", "validate", "avinashgroup_app.payroll.leave_encashment.mark_additional_salary")
_add_doc_event("Additional Salary", "on_submit", "avinashgroup_app.payroll.leave_encashment.link_additional_salary")
# A festival allowance or an encashment's Additional Salary is tagged with its
# payout and kept off the monthly slip (payroll/special_payout.py).
_add_doc_event("Additional Salary", "validate", "avinashgroup_app.payroll.special_payout.tag_additional_salary")
_add_doc_event("Salary Structure", "validate", "avinashgroup_app.payroll.allowance.validate_salary_structure")
_add_doc_event("Salary Structure", "before_update_after_submit", "avinashgroup_app.payroll.allowance.guard_structure_rates")
_add_doc_event("Salary Structure Assignment", "validate", "avinashgroup_app.payroll.allowance.validate_assignment_allowances")
# Grade (payroll/grade.py): Current Grade and Grade Total worked out from Base,
# Gov Increments and Opening Grade; the structures' Basic row adds them.
_add_doc_event("Salary Structure Assignment", "validate", "avinashgroup_app.payroll.grade.set_grade")

# Maternity is for mothers, paternity for fathers — checked when the leave is
# allocated and again when it is applied for.
for _dt in ("Leave Allocation", "Leave Application"):
    _add_doc_event(_dt, "validate", "avinashgroup_app.hr.statutory_leave.validate_gender")

# The month's credit may be any size, but a year cannot grant more days than the
# employee's own Leave Policy allows — 21 + 12, or 8 + 12 at Karnali.
_add_doc_event("Leave Allocation", "validate", "avinashgroup_app.hr.leave_ceiling.validate_within_policy")
# Leave may be taken ahead of the monthly credit (Casual / Sick allow a
# negative balance) but never past the year's figure; the excess of a leaver is
# recovered on the last slip (payroll/leave_encashment.recover_month).
_add_doc_event("Leave Application", "validate", "avinashgroup_app.hr.leave_ceiling.validate_application_within_year")

_add_doc_event("*", "validate", "avinashgroup_app.custom_code.dynamic_approval.validate")
_add_doc_event("*", "before_save", "avinashgroup_app.custom_code.dynamic_approval.before_save")
_add_doc_event("*", "on_update", "avinashgroup_app.custom_code.dynamic_approval.on_update")
_add_doc_event("*", "before_workflow_action", "avinashgroup_app.custom_code.dynamic_approval.before_workflow_action")

# Sparrow SMS: which doctype/event sends an SMS is data, not code — see the
# SMS Notification Rule doctype. Same cached-gate discipline as above.
_add_doc_event("*", "on_submit", "avinashgroup_app.sparrow_sms.sms_dispatch.on_submit")
_add_doc_event("*", "on_cancel", "avinashgroup_app.sparrow_sms.sms_dispatch.on_cancel")
_add_doc_event("*", "after_insert", "avinashgroup_app.sparrow_sms.sms_dispatch.after_insert")
_add_doc_event("*", "on_update", "avinashgroup_app.sparrow_sms.sms_dispatch.on_update")

# Miti fields from AD dates on every save, for each doctype a Bs Conversion record
# maps: rdp_common_app fills them only in the browser, so documents made by code,
# imports or the API came out blank. Cached map; cleared when a record changes.
# See utils/bs_miti.py.
_add_doc_event("*", "validate", "avinashgroup_app.utils.bs_miti.set_mitis")
_add_doc_event("*", "on_update_after_submit", "avinashgroup_app.utils.bs_miti.set_mitis_after_submit")
for _event in ("on_update", "on_submit", "on_cancel", "on_trash"):
    _add_doc_event("Bs Conversion", _event, "avinashgroup_app.utils.bs_miti.clear_cache")

# PDC: an invoice an active post-dated cheque settles, or a JE a cheque posted,
# cannot be cancelled out from under the cheque. See pdc/invoice_guard.py.
_add_doc_event("Sales Invoice", "before_cancel", "avinashgroup_app.pdc.invoice_guard.block_invoice_cancel")
_add_doc_event("Purchase Invoice", "before_cancel", "avinashgroup_app.pdc.invoice_guard.block_invoice_cancel")
_add_doc_event("Journal Entry", "before_cancel", "avinashgroup_app.pdc.invoice_guard.block_je_cancel")
# A cheque entered in Payment Entry bounces, is re-presented or replaced through
# a PDC Cheque record; the PE itself is entered as before. See pdc/payment_entry_bounce.py.
_add_doc_event("Payment Entry", "before_cancel", "avinashgroup_app.pdc.payment_entry_bounce.before_cancel")
_add_doc_event("Payment Entry", "on_cancel", "avinashgroup_app.pdc.payment_entry_bounce.on_cancel")
_add_doc_event("Payment Entry", "on_submit", "avinashgroup_app.pdc.payment_entry_bounce.on_submit")

# Party account on save: default account, or advance account when there is an
# Unallocated Amount; an account the user picked is kept.
_add_doc_event(
	"Payment Entry",
	"validate",
	"avinashgroup_app.custom_code.payment_entry.advance_account_patch.set_party_account_by_unallocated",
)

# LC: a Journal Entry or Stock Entry a Letter of Credit posted cannot be
# cancelled out from under the LC (use its Undo Last Step). See lc/guards.py.
_add_doc_event("Journal Entry", "before_cancel", "avinashgroup_app.lc.guards.block_cancel")
_add_doc_event("Stock Entry", "before_cancel", "avinashgroup_app.lc.guards.block_cancel")

# Income Tax Act Schedule-2 depreciation: yearly WDV, first year by the thirds
# rule, first date at fiscal year end. See fixed_assets/nepal_wdv.py.
# Yearly WDV is forced first, so the hooks after it see a Schedule-2 row.
_add_doc_event("Asset", "before_validate", "avinashgroup_app.fixed_assets.nepal_wdv.enforce_yearly_on_asset")
_add_doc_event("Asset Category", "validate", "avinashgroup_app.fixed_assets.nepal_wdv.enforce_yearly_on_category")
_add_doc_event("Asset", "before_validate", "avinashgroup_app.fixed_assets.nepal_wdv.set_first_depreciation_date")
_add_doc_event("Asset", "before_validate", "avinashgroup_app.fixed_assets.nepal_wdv.fill_from_tax_pool")
_add_doc_event("Asset Category", "before_validate", "avinashgroup_app.fixed_assets.tax_pools.fill_category_years")
# All three accounts must belong to the category's Tax Pool (Pool A vs Pool B look alike in the dropdown).
_add_doc_event("Asset Category", "validate", "avinashgroup_app.fixed_assets.tax_pools.validate_pool_accounts")
_add_doc_event("Asset Depreciation Schedule", "validate", "avinashgroup_app.fixed_assets.nepal_wdv.snap_rows_to_fiscal_year_end")
# Customer Dashboard tab: Cylinder + Gas balances in place of Total Unpaid (adds to __onload.dashboard_info).
_add_doc_event("Customer", "onload", "avinashgroup_app.custom_code.customer_dashboard_balances.add_cylinder_and_gas")
regional_overrides = {
    "Nepal": {
        "erpnext.assets.doctype.asset_depreciation_schedule.asset_depreciation_schedule.get_wdv_or_dd_depr_amount": "avinashgroup_app.fixed_assets.nepal_wdv.get_wdv_or_dd_depr_amount",
    },
}

override_doctype_class = {
    "Material Request": "avinashgroup_app.custom_code.Override.overrides.MaterialRequest",
    "Purchase Order": "avinashgroup_app.custom_code.Override.overrides.PurchaseOrder",
    "Sales Invoice": "avinashgroup_app.custom_code.Override.overrides.CustomSalesInvoice",
    "Sales Order": "avinashgroup_app.custom_code.Override.overrides.SalesOrder",
    "Delivery Note": "avinashgroup_app.custom_code.Override.overrides.DeliveryNote",
    "Purchase Invoice": "avinashgroup_app.custom_code.Override.overrides.PurchaseInvoice",
    "Purchase Receipt": "avinashgroup_app.custom_code.Override.overrides.PurchaseReceipt",
    "Supplier Quotation": "avinashgroup_app.custom_code.Override.overrides.SupplierQuotation",
    "Request for Quotation": "avinashgroup_app.custom_code.Override.overrides.RequestforQuotation",
    # Mid-year policy assignments back-fill earned leave in BS months, matching
    # the BS accrual job (hr/leave_policy_assignment_bs.py).
    "Leave Policy Assignment": "avinashgroup_app.hr.leave_policy_assignment_bs.BSLeavePolicyAssignment",
    # Settlement-day balance counts the month's credit still due (payroll/leave_encashment.py).
    "Leave Encashment": "avinashgroup_app.payroll.leave_encashment.SettlementLeaveEncashment",
    # Each section's pay to its own account. See payroll/payroll_entry.py.
    "Payroll Entry": "avinashgroup_app.payroll.payroll_entry.AvinashPayrollEntry",
    # Holiday work earns a full replacement day for turning up at all; the
    # requests hr/replacement_leave files skip HRMS's Present / ½-day check.
    "Compensatory Leave Request": "avinashgroup_app.hr.replacement_leave.ReplacementLeaveRequest",
    # Leave over a day already marked Present is allowed (backdated leave); the
    # punched day becomes a Half Day under policy 3.4. See hr/backdated_leave.py.
    "Leave Application": "avinashgroup_app.hr.backdated_leave.BackdatedLeaveApplication",
    # Reconciliation settles a return against its own invoice, never with a Journal Entry.
    # avinash_group_app/doctype/bulk_payment_reconciliation/return_settlement.py
    "Payment Reconciliation": "avinashgroup_app.avinash_group_app.doctype.bulk_payment_reconciliation.return_settlement.AvinashPaymentReconciliation",
}

scheduler_events = {
    "hourly": [
        "avinashgroup_app.biometric.heartbeat.check_bridge_heartbeats",
    ],
    "daily_long": [
        # Self-heal: repairs the days HRMS auto attendance could not mark (late
        # punches on Absent days, poisoned skip flags, checkins stored before a
        # shift assignment existed). Daily, not hourly: it only ever touches
        # days before today, and attendance feeds a monthly payroll, so an
        # hourly pass bought nothing. Long queue because a backlog can outlast
        # the default queue's timeout. Midnight is after both shifts' checkout
        # buffer (17:00 + up to 4h) and HRMS's last hourly pass on the day.
        # Frappe shuffles the enqueue order, so grant_pending / measure_pending
        # below may run first; they re-scan their lookback window nightly, so
        # a day self-heal repairs is picked up by them the following night.
        "avinashgroup_app.biometric.attendance_self_heal.heal_unlinked_checkins",
        # Earned leave accrues on Bikram Sambat months, because the leave year runs
        # Shrawan -> Ashad. REPLACES hrms.hr.utils.allocate_earned_leaves, whose
        # Scheduled Job Type must be stopped per site or every credit lands twice
        # (setup_bs_leave_accrual does that). See hr/utils.py for why the stock job
        # is wrong twice over: 14-17 days late, and the Ashad instalment never runs.
        "avinashgroup_app.hr.utils.allocate_earned_leaves_bs",
        # On a fiscal year's first day, move companies and employees onto that
        # year's holiday lists (HRMS keeps one list per person, not per year).
        "avinashgroup_app.hr.holiday_year_switch.switch_to_current_year_lists",
        # Replacement leave for holiday work, once the day's attendance is in.
        "avinashgroup_app.hr.replacement_leave.grant_pending",
        # Overtime hours for the sheets whose attendance arrived after submission.
        "avinashgroup_app.hr.overtime_settlement.measure_pending",
    ],
    "cron": {
        # Only the send-side retry is scheduled. CBMS Bills are created solely by the
        # Sales Invoice on_submit hook — never by a background job. Reporting a bill to
        # IRD is irreversible (a Synced invoice can no longer be cancelled), so which
        # invoices become bills must be a deterministic consequence of submitting them,
        # not of when a cron happened to fire against the config of the moment.
        "*/5 * * * *": [
            "avinashgroup_app.custom_code.CBMS.scheduler.retry_failed_cbms_syncs",
        ],
        # Midday, so the day is still correctable: someone chased at 13:10 can
        # still punch out; someone chased at 09:00 the next morning cannot.
        # Reported in Asia/Kathmandu, the site time zone the scheduler uses.
        #
        # :10 rather than :00 deliberately. Every "Hourly" and "Hourly Long"
        # event fires at "0 * * * *" — including HRMS's auto attendance, which
        # marks the very rows this digest reports on. Sending at 13:00 would
        # race it. Ten minutes lets it finish, so the digest describes the
        # settled state and lands in the lunch break either way. Self-heal ran
        # at midnight, so the past days in section A are already repaired.
        "10 13 * * *": [
            "avinashgroup_app.biometric.daily_digest.send_daily_attendance_digest",
        ],
        # PDC: due-date SMS reminders, then the accounts digest of cheques to
        # deposit. 08:25, before the bank opens at 10, so today's deposits are
        # known in time; off :00 like the attendance digest. See pdc/notifications.py.
        "25 8 * * *": [
            "avinashgroup_app.pdc.notifications.daily_run",
        ],
        # LC: latest-shipment, expiry, usance maturity and customs-proof dates
        # due soon, emailed to accounts. 08:35, ten minutes after the PDC digest
        # so the two mails do not race. See lc/notifications.py.
        "35 8 * * *": [
            "avinashgroup_app.lc.notifications.daily_run",
        ],
        # CEO Dashboard credit snapshot: every customer's credit-control
        # position, ~8 min of queries, so it cannot run on page load. Every 4
        # hours at :20, off the hourly :00 pile-up; the entry only queues the
        # work on the long queue. See ceo_dashboard/credit_snapshot.py.
        "20 */4 * * *": [
            "avinashgroup_app.ceo_dashboard.credit_snapshot.scheduled_build",
        ],
        # Bulk Payment Reconciliation for customers with new invoices or payments.
        # Checked hourly at :25; Bulk Reconciliation Settings decides if it is on
        # and how many hours apart it runs.
        "25 * * * *": [
            "avinashgroup_app.avinash_group_app.doctype.bulk_payment_reconciliation.scheduled.scheduled_run",
        ],
    },
}

before_request = [
    "avinashgroup_app.custom_code.Override.auto_insert_item_price.patch_insert_item_price_set_company",
    "avinashgroup_app.custom_code.Override.repost_valuation_notify.patch_repost_valuation_disable_error_email",
    # Stock General Ledger prints the Frappe document name; adds a column
    # carrying the number actually written on the document.
    "avinashgroup_app.custom_code.Override.general_ledger_voucher_no.patch_general_ledger_voucher_no",
    # Stock Trial Balance for Party: adds a Customer Group (name, not ID) column.
    "avinashgroup_app.custom_code.Override.trial_balance_party_customer_group.patch_trial_balance_party_customer_group",
    # Frappe permanently flips prepared_report on after one slow run, after
    # which the report serves a cached result and ignores its own filters.
    "avinashgroup_app.custom_code.Override.prepared_report_guard.patch_keep_reports_interactive",
    # A check-in window of 0 on a day shift means the whole day (hr/shift_window.py):
    # the bridge's punches arrive by request, auto attendance in a job.
    "avinashgroup_app.hr.shift_window.patch_whole_day_window",
    # Exact AD <-> BS conversion whatever hour the process started (utils/bs_converter.py).
    "avinashgroup_app.utils.bs_converter.patch_converter",
]

# The repost runs in a background job, so the get_recipients patch must also be
# applied worker-side; before_request alone never fires there.
before_job = [
    "avinashgroup_app.custom_code.Override.repost_valuation_notify.patch_repost_valuation_disable_error_email",
    # Prepared Reports render in a worker, where before_request never fires.
    "avinashgroup_app.custom_code.Override.general_ledger_voucher_no.patch_general_ledger_voucher_no",
    "avinashgroup_app.custom_code.Override.trial_balance_party_customer_group.patch_trial_balance_party_customer_group",
    "avinashgroup_app.custom_code.Override.prepared_report_guard.patch_keep_reports_interactive",
    "avinashgroup_app.hr.shift_window.patch_whole_day_window",
    "avinashgroup_app.utils.bs_converter.patch_converter",
]

# The distro's unpatched-Qt wkhtmltopdf shrinks every length by 0.7688x, which
# destroys the mm-exact continuous-form invoice overlays. Render those through
# headless Chrome instead; all other print formats are unaffected.
pdf_generator = ["avinashgroup_app.custom_code.printing.chrome_pdf.render"]

# DRAFT watermark on printed drafts (not Sales Invoice) —
# see custom_code/printing/draft_mark.py.
pdf_body_html = "avinashgroup_app.custom_code.printing.draft_mark.pdf_body_html"

# Re-pins pdf_generator="chrome" on the NGI formats after every migrate, since
# re-importing a standard print format resets the field to its default.
after_migrate = [
    "avinashgroup_app.custom_code.printing.setup.ensure_chrome_generator",
    # PDC workspace number cards / charts and the default JV Type (never accounts).
    "avinashgroup_app.pdc.install.after_migrate",
    # LC Settings defaults, the default JV Type and the LC Miti mapping (never accounts).
    "avinashgroup_app.lc.install.after_migrate",
]

override_whitelisted_methods = {
    # Sales Invoice: desk Save on a draft is escalated to Submit so save+submit
    # is one atomic transaction — a failed submit rolls back the insert too,
    # leaving no draft and no consumed IRD invoice number.
     "frappe.utils.print_format.download_pdf": "avinashgroup_app.custom_code.printing.chrome_pdf.download_pdf",
    "frappe.desk.form.save.savedocs": "avinashgroup_app.custom_code.SalesInvoice.save_and_submit.savedocs",
    "frappe.utils.print_format.download_pdf": "avinashgroup_app.custom_code.printing.chrome_pdf.download_pdf",
    "erpnext.buying.doctype.request_for_quotation.request_for_quotation.create_supplier_quotation": "avinashgroup_app.templates.pages.rfq.create_supplier_quotation",
    "erpnext.stock.get_item_details.get_item_details": "avinashgroup_app.custom_code.Override.get_item_details.get_item_details",
    # Sales Order -> Sales Invoice bills at the current Item Price, not the SO rate.
    "erpnext.selling.doctype.sales_order.sales_order.make_sales_invoice": "avinashgroup_app.custom_code.SalesInvoice.so_latest_rate.make_sales_invoice",
    "frappe.model.workflow.get_transitions": "avinashgroup_app.custom_code.workflow_admin_bypass.get_transitions",
    "frappe.model.workflow.apply_workflow": "avinashgroup_app.custom_code.workflow_admin_bypass.apply_workflow",
    "frappe.client.get_list": "avinashgroup_app.custom_code.fiscal_year_filter.filtered_get_list",
    # Role Permission Manager: ticking Create/Write also gives the role Read on
    # the masters the doctype links to. See access/link_read.py.
    "frappe.core.page.permission_manager.permission_manager.update": "avinashgroup_app.access.link_read.update",
    # Report "Add Column": show a Link field's name instead of its id.
    "frappe.desk.query_report.get_data_for_custom_field": "avinashgroup_app.custom_code.Override.query_report.get_data_for_custom_field",
    # Adds this app's filters to stock ERPNext report scripts (Trial Balance for Party: Customer Group).
    "frappe.desk.query_report.get_script": "avinashgroup_app.custom_code.Override.query_report.get_script",
    "frappe.desk.reportview.export_query": "avinashgroup_app.custom_code.Override.reportview.export_query",
}

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
# Document Generator templates (Inputs / Data Sources / Companies child rows
# travel inside the parent record). Restrict to the balance-confirmation
# templates so unrelated, site-specific templates aren't exported.
fixtures = [
    {
        "dt": "Document Template",
        "filters": {
            "name": ["in", ["Customer Balance Confirmation", "Vendor Balance Confirmation", "Memo"]]
        },
    },
    # Company-wise link filtering rules. Exported so a new site gets the same
    # rules on install instead of needing them re-entered by hand.
    # "Company Filter Config",
    # Default Dynamic Approval notification templates. Scoped by name so the
    # fixture ONLY ever touches these four records — it never deletes or alters
    # any other Email Template. Admins who want custom wording per flow should
    # create their OWN Email Template and link it on the Dynamic Approval Setting
    # (those are not fixtures, so migrate never overwrites them).
    {
        "dt": "Email Template",
        "filters": {
            "name": [
                "in",
                [
                    "Dynamic Approval Request",
                    "Dynamic Approval Progress",
                    "Dynamic Approval Final",
                    "Dynamic Approval Rejected",
                ],
            ]
        },
    },
    # The Payment Entry "Cheque Bounce" field the cheque-bounce feature depends on.
    # Scoped by name so this fixture ONLY ever touches this one Custom Field — it
    # never exports or overwrites any other custom field on the site. Ships the
    # field with the code so every site (new installs, prod, demo) has it on migrate.
    # Asset Finance Book: yearly is the only Schedule-2 frequency, so the field
    # is hidden (always 12); WDV is the only method, so it shows but is locked.
    # Scoped by name: touches only these.
    # Enforced server-side as well by fixed_assets/nepal_wdv.enforce_yearly_*.
    {
        "dt": "Property Setter",
        "filters": {
            "name": [
                "in",
                [
                    "Asset Finance Book-frequency_of_depreciation-default",
                    "Asset Finance Book-frequency_of_depreciation-hidden",
                    "Asset Finance Book-depreciation_method-default",
                    "Asset Finance Book-depreciation_method-read_only",
                    # Nepali law has no "number of years"; the code fills it from
                    # the tax pool (tax_pools.fill_category_years,
                    # nepal_wdv.fill_from_tax_pool), so staff never see it.
                    "Asset Finance Book-total_number_of_depreciations-hidden",
                    "Asset Finance Book-total_number_of_depreciations-in_list_view",
                    "Asset Finance Book-total_number_of_depreciations-reqd",
                ],
            ]
        },
    },
    {
        "dt": "Custom Field",
        "filters": {
            "name": [
                "in",
                [
                    "Payment Entry-custom_cheque_bounce",
                    # Selling Settings toggle that lets Sales Invoices carry qty=0
                    # rows (ERPNext ships this checkbox for Quotation/Sales Order
                    # but not Sales Invoice). Read by
                    # salesinvoice_taxes.allow_zero_qty_rows.
                    "Selling Settings-custom_allow_zero_qty_in_sales_invoice",
                    # Days added to today for Expected Delivery on the portal's
                    # Place Order page. Read by place_order.get_context.
                    "Selling Settings-custom_order_delivery_days",
                    # Customer's note from the portal's Place Order page.
                    # Written by place_order.create_sales_order.
                    "Sales Order-custom_remarks",
                    # Last Hold / Close / Cancel reason ("Hold: ...").
                    # Written by sales_order_status_reason.record_status_reason.
                    "Sales Order-custom_hold_reason",
                    # Customer's own Mobile Number, independent of
                    # mobile_no (which only fills in via a Primary Contact).
                    # Read by the Nepal Gas Invoice Overlay print format.
                    "Customer-custom_mobile_number",
                    # Income Tax Act Schedule-2 pool (A-E / Not Depreciable).
                    # Set by fixed_assets/tax_pools.setup.
                    "Asset Category-custom_tax_pool",
                    # Pool shown on the Asset, and a Pool E asset's useful life.
                    # Read by fixed_assets/nepal_wdv.fill_from_tax_pool.
                    "Asset-custom_tax_pool",
                    "Asset-custom_useful_life_years",
                    # Which PDC Cheque posted this JE. Read by pdc/invoice_guard.py
                    # and the cheque's "Journal Entries" button.
                    "Journal Entry-pdc_cheque",
                    # Payment Entry cheque bounce / replacement, through the PDC
                    # module. Written by pdc/payment_entry_bounce.py.
                    "Payment Entry-pdc_cheque",
                    "Payment Entry-pdc_replacement_of",
                    # Bounce / re-present JE -> the Payment Entry it is about.
                    "Journal Entry-pdc_payment_entry",
                    # Which Letter of Credit posted this JE / Stock Entry, or
                    # made this Asset. Read by lc/guards.py, lc/accounting.py
                    # (transit_balance) and the LC's Connections.
                    "Journal Entry-letter_of_credit",
                    "Stock Entry-letter_of_credit",
                    "Asset-letter_of_credit",
                    # Which doctype(s) gave a role this Read rule automatically.
                    # Written by access/link_read.py.
                    "Custom DocPerm-custom_auto_read_from",
                ],
            ]
        },
    },
]

# Custom masters/config that must survive ERPNext's Transaction Deletion
# Record (Company > Delete Transactions), which otherwise wipes every
# doctype carrying a Company link field.
# Connections on a Payment Entry: the Journal Entries and cheque record of its
# cheque's bounce. Payment Entry ships no dashboard of its own. See pdc/payment_entry_bounce.py.
override_doctype_dashboards = {
    "Payment Entry": "avinashgroup_app.pdc.payment_entry_bounce.get_payment_entry_dashboard",
}

company_data_to_be_ignored = [
    "Biometric Device",
    "JV Type",
    "Numbering Configuration",
    "Payment - Receipt Type",
    "CBMS Config",
    "Company Print Template",
    "Sparrow SMS Settings",
    "Dynamic Approval Setting",
    "Nepal BS Period",
    "Sub-Ledger Category",
    "PDC Settings",
    "LC Settings",
]
