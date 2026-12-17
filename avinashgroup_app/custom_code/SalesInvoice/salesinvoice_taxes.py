import json

import frappe
from frappe import _
from frappe.utils import flt
import frappe
from frappe.utils import getdate, nowdate, flt

def before_save_salesinvoice(doc, method=None):
    """
    Main hook that runs before saving Sales Invoice
    
    Calculation Rules:
    1. Excise Value: ALWAYS MANUAL (never recalculated)
    2. custom_total: net_amount + custom_excise_value
    3. VAT:
        - Percentage (%): ALWAYS recalculated from custom_total * custom_vat_rate / 100
        - Amount: NEVER recalculated (manual entry)
    4. NO TDS in Sales Invoice
    5. Taxes table: Updated with Excise and VAT
    """
    # 0. Ensure VAT Apply On defaults are set
    ensure_vat_apply_on_defaults(doc)

    # 1. Returns: restore manual VAT/excise from the original invoice rows
    #    (they are no_copy fields, so the return mapper delivers them as 0)
    #    and force return signs. Must happen BEFORE any totals or the taxes
    #    table are computed — a late sign flip leaves the taxes table and
    #    grand total built from the wrong values.
    restore_return_item_taxes(doc)
    apply_return_excise_sign(doc)

    # 2. Calculate item-level totals (respects manual excise)
    calculate_custom_total(doc)

    # 3. Calculate total amount including excise (sum of custom_total from all items)
    calculate_total_amount_including_excise(doc)

    # 4. VAT calculation (strict rules), then return sign before aggregation
    calculate_item_vat_amounts(doc)
    apply_return_vat_sign(doc)
    calculate_total_vat_amount(doc)

    # 5. Excise totals (aggregation only, no calculation)
    calculate_total_excise_amount(doc)

    # 6. Update taxes table
    update_taxes_table(doc)

    # 7. Calculate custom_total_amount
    calculate_custom_total_amount(doc)

    # 8. Let ERPNext calculate standard totals
    doc.calculate_taxes_and_totals()

    # 9. Re-word the total. ERPNext sets in_words inside AccountsController.validate(),
    #    which runs BEFORE this doc_events `validate` hook — at that point the taxes
    #    table is still empty on a new invoice, so it words the pre-VAT total. Now that
    #    step 6/8 have built the taxes table and the real grand total, word it again.
    #    (Two-request Save→Submit used to mask this: the submit pass saw the taxes rows
    #    from the first save. The atomic save+submit makes only one pass.)
    doc.set_total_in_words()

    # 10. Same story for the payment schedule: core builds it in
    #     validate_invoice_documents_schedule(), also before this hook, so its
    #     payment_amount/outstanding were the pre-VAT total. Core only refreshes
    #     existing rows from grand_total on a LATER validate — which a submitted
    #     invoice never gets — so without this the stored schedule stays pre-VAT
    #     for good, and Payment Entry allocation and AR-by-payment-term read it.
    #     Returns are excluded deliberately: core empties the schedule for them,
    #     and rebuilding here would hand a credit note a payment schedule it is
    #     not supposed to have. set_payment_schedule() itself skips POS/opening.
    if not doc.is_return:
        doc.set_payment_schedule()
        doc.set_due_date()


def before_validate_salesinvoice(doc, method=None):
    """
    Before-validate hook for Sales Invoice
    """
    apply_return_qty_sign(doc)
    allow_zero_qty_rows(doc)


def ensure_vat_apply_on_defaults(doc):
    """
    Ensure all items have custom_vat_apply_on set to default 'VAT 13%'
    This runs before any other calculation
    """
    for item in doc.items:
        if not hasattr(item, 'custom_vat_apply_on') or not item.custom_vat_apply_on:
            item.custom_vat_apply_on = 'VAT 13%'
            frappe.logger().debug(
                f"Set default VAT Apply On to 'VAT 13%' for {item.item_code}"
            )


def calculate_custom_total(doc):
    """
    Calculate custom_total for each item
    custom_total = base_net_amount + custom_excise_value
    
    Note: custom_excise_value is ALWAYS manual (never calculated)
    """
    for item in doc.items:
        base_net_amount = flt(item.base_net_amount) or 0
        excise_value = flt(item.custom_excise_value) or 0

        # Money is paisa (2 dp). Only *rate* fields keep more decimals; every
        # amount and every total on the invoice must be 2 dp so the columns foot.
        item.custom_total = flt(base_net_amount + excise_value, 2)

        frappe.logger().debug(
            f"Custom Total for {item.item_code}: "
            f"base_net_amount={base_net_amount} + excise={excise_value} = {item.custom_total}"
        )


def calculate_total_amount_including_excise(doc):
    """Sum all custom_total from items"""
    total_including_excise = sum(flt(item.custom_total) or 0 for item in doc.items)
    doc.custom_total_amount_including_excise = flt(total_including_excise, 2)

    frappe.logger().debug(f"Total Amount Including Excise: {total_including_excise}")


def calculate_total_excise_amount(doc):
    """
    Sum all custom_excise_value from items
    No calculation, just aggregation
    """
    total_excise = sum(flt(item.custom_excise_value) or 0 for item in doc.items)

    doc.custom_total_excise_amount = flt(total_excise, 2)
    doc.custom_excise = flt(total_excise, 2)
    
    frappe.logger().debug(f"Total Excise: {total_excise}")


def calculate_item_vat_amounts(doc):
    """
    Calculate VAT amount for each item based on custom_vat_apply_on

    RULES:
    - VAT 13%: rate hardcoded to 13, always recalculate amount
    - VAT 0%:  rate hardcoded to 0, amount always 0
    - Amount:  rate forced to 0, keep manual amount as-is
    """
    for item in doc.items:
        vat_apply_on = getattr(item, 'custom_vat_apply_on', 'VAT 13%')

        if not vat_apply_on:
            item.custom_vat_apply_on = 'VAT 13%'
            vat_apply_on = 'VAT 13%'

        if vat_apply_on == 'VAT 13%':
            item.custom_vat_rate = 13
            custom_total = flt(item.custom_total) or 0
            # Round each line's VAT to paisa (2 dp). The header VAT, the taxes-table
            # row and the grand total are all built by summing these lines, so the
            # rounding must happen HERE, once per line — not at precision 5 with a
            # single round at the end, which makes the VAT column (2 dp per row)
            # foot to one paisa less than the header. Per-line is the figure the
            # invoice must report.
            item.custom_vat_amount = flt((custom_total * 13) / 100, 2)
            frappe.logger().debug(
                f"[VAT 13%] {item.item_code}: total={custom_total}, vat={item.custom_vat_amount}"
            )

        elif vat_apply_on == 'VAT 0%':
            item.custom_vat_rate = 0
            item.custom_vat_amount = 0
            frappe.logger().debug(f"[VAT 0%] {item.item_code}: amount=0")

        elif vat_apply_on == 'Amount':
            item.custom_vat_rate = 0
            frappe.logger().debug(
                f"[VAT Amount - MANUAL] {item.item_code}: {item.custom_vat_amount} (rate forced to 0)"
            )


def calculate_total_vat_amount(doc):
    """
    Sum all custom_vat_amount from items
    """
    total_vat = sum(flt(item.custom_vat_amount) or 0 for item in doc.items)

    # Sum of the per-line paisa-rounded VAT amounts (see calculate_item_vat_amounts).
    # flt(..., 2) only clears float dust here — the inputs are already 2 dp.
    doc.custom_total_vat_amount = flt(total_vat, 2)
    
    frappe.logger().debug(f"Total VAT: {total_vat}")


def restore_return_item_taxes(doc):
    """
    Return invoices arrive from the Create > Return mapper with
    custom_vat_amount, custom_excise_value and custom_total zeroed — those
    fields are no_copy on Sales Invoice Item. 'VAT 13%' rows self-heal
    because their VAT is recalculated from the (negative) net amount.
    A row whose original was manual 'Amount' VAT is switched to 'VAT 13%',
    so its VAT becomes 13% of the returned amount. Excise is never
    recalculated, so it is restored from the original invoice row, scaled
    to the returned qty (partial returns), with the return sign.
    """
    if not (getattr(doc, "is_return", 0) and getattr(doc, "doctype", None) == "Sales Invoice"):
        return

    for item in doc.items:
        source_row = getattr(item, "sales_invoice_item", None)
        if not source_row:
            continue
        src = frappe.db.get_value(
            "Sales Invoice Item",
            source_row,
            ["qty", "custom_vat_amount", "custom_excise_value", "custom_vat_apply_on"],
            as_dict=True,
        )
        if not src or not flt(src.qty):
            continue
        ratio = abs(flt(item.qty)) / abs(flt(src.qty))
        # Original row was manual 'Amount' VAT: the return row uses 'VAT 13%',
        # so calculate_item_vat_amounts works out 13% of the returned amount.
        if src.custom_vat_apply_on == "Amount":
            item.custom_vat_apply_on = "VAT 13%"
        if not flt(item.custom_excise_value):
            item.custom_excise_value = flt(-abs(flt(src.custom_excise_value) * ratio), 2)


def apply_return_excise_sign(doc):
    """
    For return Sales Invoices, force custom_excise_value negative on each
    item (covers manually entered excise on a return; a positive excise on
    negative items would understate the return and charge excise back).
    """
    if not (getattr(doc, "is_return", 0) and getattr(doc, "doctype", None) == "Sales Invoice"):
        return

    for item in doc.items:
        item.custom_excise_value = -abs(flt(getattr(item, "custom_excise_value", 0)) or 0)


def apply_return_vat_sign(doc):
    """
    For return Sales Invoices, force custom_vat_amount negative on each item.
    Runs after calculate_item_vat_amounts and BEFORE the totals/taxes table
    are built (only manual 'Amount' rows can carry a wrong positive sign;
    'VAT 13%' rows are already negative via the negative net amount).
    """
    if not (getattr(doc, "is_return", 0) and getattr(doc, "doctype", None) == "Sales Invoice"):
        return

    for item in doc.items:
        item.custom_vat_amount = -abs(flt(getattr(item, "custom_vat_amount", 0)) or 0)


def apply_return_qty_sign(doc):
    """
    For return Sales Invoices, force item qty negative before core validation.
    This prevents ERPNext validate_qty from throwing errors on positive qty.
    """
    if not (getattr(doc, "is_return", 0) and getattr(doc, "doctype", None) == "Sales Invoice"):
        return

    for item in doc.items:
        item.qty = -abs(flt(getattr(item, "qty", 0)) or 0)


def allow_zero_qty_rows(doc):
    """
    Let a Sales Invoice carry qty=0 item rows when the setting permits it.

    ERPNext throws InvalidQtyError from validate_qty_is_not_zero (accounts_controller)
    on any zero-qty row, unless doc.flags.allow_zero_qty is set. Core only exempts
    returns (is_return) and rate adjustments (is_debit_note); a debit note is the
    wrong shape for a plain zero row, because with qty=0 it bills item.amount = rate,
    inventing revenue on a row that is meant to carry none.

    Gate: Selling Settings -> "Allow Sales Invoice with Zero Quantity"
    (custom_allow_zero_qty_in_sales_invoice), the missing sibling of ERPNext's own
    allow_zero_qty_in_quotation / _sales_order. Off by default: on the desk a qty-0
    row is nearly always a typo, and a zero-value invoice that gets submitted is
    reported to IRD like any other.

    frappe.flags.allow_zero_qty_si stays as a per-session override so a one-off bulk
    load can run without flipping a site-wide setting (and without leaving it on).

    Read through get_cached_value, not db.get_single_value — this runs on every save
    of every invoice, including six-figure bulk imports.

    Runs on before_validate, so the flag is re-set on every save AND every submit —
    core re-runs validate on the submit path too.
    """
    if getattr(doc, "doctype", None) != "Sales Invoice":
        return

    if frappe.flags.get("allow_zero_qty_si"):
        doc.flags.allow_zero_qty = True
        return

    if frappe.get_cached_value(
        "Selling Settings", "Selling Settings", "custom_allow_zero_qty_in_sales_invoice"
    ):
        doc.flags.allow_zero_qty = True


def update_taxes_table(doc):
    """
    Update or create tax rows in the taxes table
    1. Excise Duty (account starting with 348204) - position 0
    2. VAT (account starting with VAT) - position 1
    NO TDS in Sales Invoice
    """
    total_excise = flt(doc.custom_total_excise_amount) or 0
    total_vat = flt(doc.custom_total_vat_amount) or 0
    
    # Find accounts
    excise_account = find_account_by_prefix(doc.company, "348204")
    vat_account = find_account_by_prefix(doc.company, "VAT")
    
    if not excise_account:
        frappe.logger().warning(
            f"No excise account found starting with 348204 for {doc.company}"
        )
    
    if not vat_account:
        frappe.logger().warning(
            f"No VAT account found starting with VAT for {doc.company}"
        )
    
    position = 0


    if excise_account and (total_excise != 0 or has_tax_row(doc, excise_account)):
        # total 0 with an existing row: zero the stale row instead of leaving the old
        # amount charged (e.g. all excise values cleared on an edited draft)
        update_or_create_tax_row(
            doc,
            account_head=excise_account,
            tax_amount=total_excise,
            position=position,
            description=f"Excise Duty - {doc.company}",
            charge_type="Actual",
            add_deduct="Add"
        )
        pin_item_wise_tax_detail(doc, excise_account, "custom_excise_value")
        position += 1


    if vat_account and (total_vat != 0 or has_tax_row(doc, vat_account)):
        update_or_create_tax_row(
            doc,
            account_head=vat_account,
            tax_amount=total_vat,
            position=position,
            description=f"VAT - {doc.company}",
            charge_type="Actual",
            add_deduct="Add"
        )
        pin_item_wise_tax_detail(doc, vat_account, "custom_vat_amount", "custom_vat_rate")
        position += 1


def pin_item_wise_tax_detail(doc, account_head, amount_attr, rate_attr=None, flat_rate=0):
    """Freeze an Actual tax row's per-item breakup to our own figures.

    The VAT / Excise rows are charge_type "Actual". ERPNext's
    calculate_taxes_and_totals redistributes the row total across items
    proportionally by net amount and rounds each share on its own; that split
    is what feeds the printed "Taxable Amount / VAT" table
    (other_charges_calculation), and it does NOT match our per-line
    custom_vat_amount — NGK-SB-83/84-00527 printed VAT 237.00 for a line whose
    VAT is 236.99.

    Write item_wise_tax_detail ourselves, as the JSON string ERPNext expects
    ({"<item>": [rate, amount], ...}), and set dont_recompute_tax so
    initialize_taxes / set_item_wise_tax / _cleanup all leave it untouched.
    set_item_wise_tax_breakup then json.loads our string and the breakup table
    shows exactly the item VAT column. Amounts carry their sign (returns are
    negative), so they always sum to the row's tax_amount.
    """
    row = next(
        (t for t in (doc.taxes or [])
         if t.account_head == account_head and t.charge_type == "Actual"),
        None,
    )
    if not row:
        return

    detail = {}
    for item in doc.items:
        key = item.item_code or item.item_name
        amount = flt(getattr(item, amount_attr, 0) or 0, 2)
        rate = flt(getattr(item, rate_attr, 0)) if rate_attr else flat_rate
        if key in detail:
            detail[key][1] = flt(detail[key][1] + amount, 2)
        else:
            detail[key] = [rate, amount]

    row.item_wise_tax_detail = json.dumps(detail, separators=(",", ":"))
    row.dont_recompute_tax = 1


def has_tax_row(doc, account_head, charge_type="Actual"):
    return any(
        row.account_head == account_head and row.charge_type == charge_type
        for row in (doc.taxes or [])
    )


def find_account_by_prefix(company, prefix):
    """
    Find account that starts with the given prefix for the company
    """
    accounts = frappe.get_all(
        "Account",
        filters={
            "company": company,
            "name": ["like", f"{prefix}%"]
        },
        fields=["name"],
        limit=1
    )
    
    return accounts[0].name if accounts else None


def update_or_create_tax_row(doc, account_head, tax_amount, position, 
                             description, charge_type="Actual", add_deduct="Add"):
    """
    Update existing tax row or create new one at specified position
    """
    # Find existing row
    existing_row = None
    existing_index = -1
    
    for idx, tax_row in enumerate(doc.taxes or []):
        if (tax_row.account_head == account_head and 
            tax_row.charge_type == charge_type):
            existing_row = tax_row
            existing_index = idx
            break
    
    if existing_row:
        # Update existing row
        existing_row.tax_amount = tax_amount
        existing_row.base_tax_amount = tax_amount
        existing_row.add_deduct_tax = add_deduct
        existing_row.category = "Total"
        existing_row.included_in_print_rate = 0
        
        frappe.logger().debug(
            f"Updated tax row: {account_head} = {tax_amount} ({add_deduct})"
        )
        
        # Move to correct position if needed
        if existing_index != position:
            move_tax_row_to_position(doc, existing_index, position)
    else:
        # Create new row
        doc.append("taxes", {
            "charge_type": charge_type,
            "account_head": account_head,
            "description": description,
            "tax_amount": tax_amount,
            "base_tax_amount": tax_amount,
            "add_deduct_tax": add_deduct,
            "category": "Total",
            "included_in_print_rate": 0
        })
        
        frappe.logger().debug(
            f"Created tax row: {account_head} = {tax_amount} ({add_deduct})"
        )
        
        # Move to correct position
        new_index = len(doc.taxes) - 1
        if new_index != position and position < len(doc.taxes):
            move_tax_row_to_position(doc, new_index, position)


def move_tax_row_to_position(doc, from_index, to_index):
    """
    Move a tax row from one position to another
    """
    if not doc.taxes or from_index == to_index:
        return
    
    if from_index >= len(doc.taxes) or to_index >= len(doc.taxes):
        return
    
    # Remove from current position
    row = doc.taxes.pop(from_index)
    
    # Insert at new position
    doc.taxes.insert(to_index, row)
    
    # Update idx for all rows
    for idx, tax_row in enumerate(doc.taxes):
        tax_row.idx = idx + 1
    
    frappe.logger().debug(f"Moved tax row from {from_index} to {to_index}")


def calculate_custom_total_amount(doc):
    """
    Calculate custom_total_amount (total excluding excise)
    This is the sum of all item net_amounts (qty * net_rate)
    """
    custom_total_amount = 0

    for item in doc.items:
        base_net_amount = flt(item.base_net_amount) or 0
        custom_total_amount += base_net_amount

    doc.custom_total_amount = flt(custom_total_amount, 2)
    
    frappe.logger().debug(f"Custom Total Amount (excluding excise): {custom_total_amount}")


def validate_salesinvoice(doc, method=None):
    """
    Hook that runs during validation
    """
    # validate_sales_invoice(doc, method)
    validate_custom_fields(doc)
    force_selling_warehouse(doc)
    assert_taxes_table_built(doc)
    validate_return_reason(doc)


def validate_return_reason(doc):
    """Returns must state why. The form enforces this via mandatory_depends_on
    on custom_reason_for_return; this is the server-side guarantee for
    documents created through the API or scripts."""
    if getattr(doc, "is_return", 0) and not (doc.get("custom_reason_for_return") or "").strip():
        frappe.throw(_("Reason for Return is mandatory for a return Sales Invoice."))


def assert_taxes_table_built(doc):
    """Last line of defense: never let an invoice reach the database with
    VAT/excise computed on its items but no matching row in the taxes table
    (that combination posts a VAT-free grand total to the GL). Runs on both
    save and submit-on-create, so inside the atomic save-and-submit it aborts
    the whole transaction instead of leaving a wrong submitted invoice."""
    checks = [
        (flt(doc.custom_total_vat_amount), "VAT", "VAT"),
        (flt(doc.custom_total_excise_amount), "348204", "Excise Duty"),
    ]
    for total, account_prefix, label in checks:
        if not total:
            continue
        account = find_account_by_prefix(doc.company, account_prefix)
        if not account:
            frappe.throw(_(
                "{0} of {1} is calculated on this invoice but no {0} account "
                "starting with '{2}' exists for company {3}."
            ).format(label, total, account_prefix, doc.company))
        if not has_tax_row(doc, account):
            frappe.throw(_(
                "{0} of {1} is calculated on this invoice but the Sales Taxes "
                "and Charges table has no {0} row. The tax pipeline did not "
                "run — this invoice must not be saved or submitted as is."
            ).format(label, total))


def validate_quotation(doc, method=None):
    """Wrapper for Quotation"""
    force_selling_warehouse(doc)


def validate_sales_order(doc, method=None):
    """Wrapper for Sales Order"""
    force_selling_warehouse(doc)


def validate_delivery_note(doc, method=None):
    """Wrapper for Delivery Note"""
    force_selling_warehouse(doc)


def force_selling_warehouse(doc):
    """Force warehouse on each item row from Item's custom_selling_warehouse.
    Runs after ERPNext's own validate so it always wins."""
    custom_branch = getattr(doc, "custom_branch", None)
    warehouse_cache = {}
    for item in doc.items:
        if not item.item_code:
            item.warehouse = ""
            continue
        if item.item_code in warehouse_cache:
            if warehouse_cache[item.item_code]:
                item.warehouse = warehouse_cache[item.item_code]
            continue

        warehouse = ""
        try:
            item_doc = frappe.get_doc("Item", item.item_code)
            if custom_branch:
                branch_rows = item_doc.get("custom_branch_wise_warehouse") or []
                branch_row = next(
                    (r for r in branch_rows if r.custom_branch == custom_branch and r.custom_selling_warehouse),
                    None,
                )
                if branch_row:
                    warehouse = branch_row.custom_selling_warehouse
            if not warehouse:
                warehouse = item_doc.get("custom_selling_warehouse") or ""
        except Exception:
            warehouse = frappe.db.get_value("Item", item.item_code, "custom_selling_warehouse") or ""

        warehouse_cache[item.item_code] = warehouse
        # Only override if custom_selling_warehouse is set — otherwise leave ERPNext's default
        if warehouse:
            item.warehouse = warehouse



def validate_sales_invoice(doc, method):
    """
    Validates Sales Invoice against customer credit limits with advance payment consideration.
    Optimized for performance with early exits and minimal DB hits.
    """
    
    # Early exit: Skip draft amendments or cancelled docs
    if doc.docstatus == 2 or doc.is_return:
        return
    
    customer = doc.customer
    today = getdate(doc.posting_date or nowdate())
    new_invoice_amount = flt(doc.grand_total)
    
    # Early exit: Zero-value invoices don't affect credit
    if new_invoice_amount <= 0:
        return

    # ============================================================
    # 1. LOAD CUSTOMER LIMITS (Single DB Hit)
    # ============================================================
    limits = frappe.db.get_value(
        "Customer",
        customer,
        ["custom_bill_count", "custom_days_limit", "custom_amount_limit"],
        as_dict=True
    )
    
    if not limits:
        return
    
    bill_limit = flt(limits.get("custom_bill_count"))
    days_limit = flt(limits.get("custom_days_limit"))
    amount_limit = flt(limits.get("custom_amount_limit"))
    
    # Early exit: No limits configured
    if not (bill_limit or days_limit or amount_limit):
        return

    # ============================================================
    # 2. GET UNALLOCATED ADVANCE (Indexed Query)
    # ============================================================
    advance = flt(frappe.db.sql("""
        SELECT IFNULL(SUM(unallocated_amount), 0)
        FROM `tabPayment Entry`
        WHERE party_type = 'Customer'
          AND party = %s
          AND docstatus = 1
          AND unallocated_amount > 0.01
          AND payment_type IN ('Receive', 'Internal Transfer')
    """, customer)[0][0])

    # ============================================================
    # 3. FETCH UNPAID INVOICES (FIFO Order, Optimized)
    # ============================================================
    # Use indexed columns only, avoid SELECT *
    invoices = frappe.db.sql("""
        SELECT 
            name,
            posting_date,
            outstanding_amount
        FROM `tabSales Invoice`
        WHERE customer = %s
          AND docstatus = 1
          AND outstanding_amount > 0.01
          AND is_return = 0
          AND is_internal_customer = 0
          AND name != %s
        ORDER BY posting_date ASC, name ASC
    """, (customer, doc.name or ""), as_dict=True)
    
    # Early exit: No unpaid invoices
    if not invoices:
        return

    # ============================================================
    # 4. APPLY ADVANCE FIFO (Ultra-Fast Loop with Early Exits)
    # ============================================================
    remaining_advance = advance
    unpaid_list = []
    total_unpaid = 0.0
    
    for inv in invoices:
        outstanding = flt(inv.outstanding_amount)
        
        # Fully covered by advance
        if remaining_advance >= outstanding:
            remaining_advance -= outstanding
            continue
        
        # Partially covered or not covered
        actual_unpaid = outstanding - remaining_advance
        remaining_advance = 0
        
        unpaid_list.append({
            "name": inv.name,
            "date": inv.posting_date,
            "amount": actual_unpaid
        })
        total_unpaid += actual_unpaid
        
        # Early exit: If amount limit check can already fail
        if amount_limit and (total_unpaid + new_invoice_amount) > amount_limit:
            break

    # Early exit: All invoices covered by advance
    if not unpaid_list:
        return

    # ============================================================
    # 5. VALIDATION CHECKS (Ordered by Performance)
    # ============================================================
    
    # CHECK 1: Bill Count (Fastest - Simple Comparison)
    if bill_limit:
        unpaid_count = len(unpaid_list)
        if unpaid_count >= bill_limit:
            frappe.throw(
                f"<b>Credit Limit: Bill Count Exceeded</b><br><br>"
                f"Customer: <b>{customer}</b><br>"
                f"Unpaid Bills: <b>{unpaid_count}</b> (after applying ₹{advance:,.2f} advance)<br>"
                f"Maximum Allowed: <b>{int(bill_limit)}</b><br><br>"
                f"<i>Please clear existing invoices before creating new ones.</i>",
                title="Credit Limit Exceeded"
            )
    
    # CHECK 2: Days Limit (Fast - Date Comparison)
    if days_limit:
        oldest = unpaid_list[0]  # Already sorted FIFO
        days_overdue = (today - getdate(oldest["date"])).days
        
        if days_overdue >= days_limit:
            frappe.throw(
                f"<b>Credit Limit: Days Exceeded</b><br><br>"
                f"Customer: <b>{customer}</b><br>"
                f"Oldest Unpaid Invoice: <b>{oldest['name']}</b><br>"
                f"Date: <b>{oldest['date']}</b> ({days_overdue} days ago)<br>"
                f"Maximum Days Allowed: <b>{int(days_limit)}</b><br><br>"
                f"<i>Payment is overdue. Please collect payment before new sales.</i>",
                title="Credit Days Exceeded"
            )
    
    # CHECK 3: Amount Limit (Requires Calculation)
    if amount_limit:
        final_exposure = total_unpaid + new_invoice_amount
        
        if final_exposure > amount_limit:
            available_credit = amount_limit - total_unpaid
            frappe.throw(
                f"<b>Credit Limit: Amount Exceeded</b><br><br>"
                f"Customer: <b>{customer}</b><br>"
                f"Current Outstanding: <b>₹{total_unpaid:,.2f}</b><br>"
                f"New Invoice Amount: <b>₹{new_invoice_amount:,.2f}</b><br>"
                f"Total Exposure: <b>₹{final_exposure:,.2f}</b><br>"
                f"Maximum Credit Limit: <b>₹{amount_limit:,.2f}</b><br>"
                f"Available Credit: <b>₹{available_credit:,.2f}</b><br><br>"
                f"<i>Advance applied: ₹{advance:,.2f}</i>",
                title="Credit Amount Exceeded"
            )


def validate_custom_fields(doc):
    """
    Validate and set default values for custom fields
    """
    for item in doc.items:
        if not hasattr(item, 'custom_vat_apply_on') or not item.custom_vat_apply_on:
            item.custom_vat_apply_on = 'VAT 13%'
        
        if not hasattr(item, 'custom_vat_rate'):
            item.custom_vat_rate = 0


@frappe.whitelist()
def populate_item_custom_fields(item_code):
    """VAT rate is now determined by custom_vat_apply_on selection (VAT 13% / VAT 0% / Amount).
    No longer fetched from Item Master."""
    return {}
