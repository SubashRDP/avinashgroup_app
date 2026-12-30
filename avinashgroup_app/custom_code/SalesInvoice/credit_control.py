



import frappe
from frappe.utils import getdate, nowdate, flt, cint, fmt_money



CREDIT_ACCOUNT_NAMES = (
    "Debtors A/c - Domestic",
    "Advance Received",
    "Advance From Customer",
)

# Below this, an uncovered balance is not worth ageing. The days clock reads 0
# and the customer is treated as settled.
#
# This exists because of GEPL-CUS-00713: an unallocated journal credit of
# 34,174.93 against bills of 34,175.00 leaves SEVEN PAISA uncovered, and without
# a floor that seven paisa refuses every sale to that customer for 124 days and
# counting. GEPL-CUS-00242 and GEPL-CUS-00339 are the same shape at 522.00 and
# 2,040.00 against advances of 5.4m and 2.5m.
#
# 100 is deliberately low: it clears rounding and paisa-level artifacts and
# nothing else. The two larger cases stay blocked because they genuinely ARE
# unpaid -- the fix for those is for accounts to allocate the journal credit,
# not to widen this number. Raising it to 5000 would swallow all three; the
# group-wide block count barely moves either way (130 / 126 / 123 / 121 / 116 at
# floors of 1 / 100 / 1000 / 5000 on nepalgas), so this is a fairness dial and
# not a volume dial.
DAYS_MATERIALITY_FLOOR = 100.0


def _money(value, currency=None):
    """Format for display. The books are NPR — never hardcode a symbol here."""
    return fmt_money(
        flt(value),
        currency=currency or frappe.db.get_default("currency") or "NPR",
    )


def _advance_pool(customer):
    """The customer's deposited-but-unapplied money, broken down by source.

    Returns a dict, not a single figure, because the banner has to SHOW where
    the money came from: a customer looking at "advance 79,232,897" needs to
    see which part is Payment Entries and which part is journal vouchers, or
    the number is unauditable from the form.

        pe_advance  unallocated Payment Entry receipts
        cn_credit   unsettled credit notes — goods returned but not yet set
                    against a bill; real credit the customer holds
        je_credit   journal net credit — deposits posted by voucher, folded
                    into the pool and retiring bills FIFO exactly like a PE
        je_debit    journal net debit — extra debt with no invoice behind it,
                    so it cannot age and cannot be counted as a bill; it only
                    ever lands in the amount check
        advance     pe_advance + je_credit, the figure the FIFO walk consumes

    je_credit and je_debit are mutually exclusive: a customer's journal rows
    net to one direction or the other, never both.
    """
    # Same account filter as the journal query below: only money that sits in
    # one of the CREDIT_ACCOUNT_NAMES accounts counts. On a Receive the party
    # account is paid_from; paid_to is checked too so an Internal Transfer into
    # one of these accounts is not dropped.
    advance = flt(frappe.db.sql("""
        SELECT IFNULL(SUM(unallocated_amount), 0)
        FROM `tabPayment Entry`
        WHERE party_type = 'Customer'
          AND party = %s
          AND docstatus = 1
          AND unallocated_amount > 0.001
          AND payment_type IN ('Receive', 'Internal Transfer')
          AND (
              paid_from IN (SELECT name FROM `tabAccount` WHERE account_name IN %s)
              OR paid_to IN (SELECT name FROM `tabAccount` WHERE account_name IN %s)
          )
    """, (customer, CREDIT_ACCOUNT_NAMES, CREDIT_ACCOUNT_NAMES))[0][0])

    # Credit notes the customer still holds. A return carries a NEGATIVE
    # outstanding_amount until it is set against a bill, so `< -0.01` picks up
    # exactly the unsettled ones — a fully applied credit note sits at 0 and is
    # ignored. These were previously invisible: the unpaid query filters
    # `is_return = 0`, so a customer who had returned goods was told they owed
    # more than they did. Verified against the Party Ledger for NGI-CUS-00739 —
    # advance pool + credit notes reproduces the closing balance to the paisa.
    cn_credit = flt(frappe.db.sql("""
        SELECT IFNULL(-SUM(outstanding_amount), 0)
        FROM `tabSales Invoice`
        WHERE customer = %s
          AND docstatus = 1
          AND is_return = 1
          AND is_internal_customer = 0
          AND outstanding_amount < -0.01
    """, customer)[0][0])

    # Unlinked Journal Entry rows only. A row referenced against an invoice has
    # already moved that invoice's outstanding_amount, so counting it again here
    # would double it.
    je_net = flt(frappe.db.sql("""
        SELECT IFNULL(SUM(jea.debit - jea.credit), 0)
        FROM `tabJournal Entry Account` jea
        INNER JOIN `tabJournal Entry` je ON je.name = jea.parent
        WHERE je.docstatus = 1
          AND jea.party_type = 'Customer'
          AND jea.party = %s
          AND IFNULL(jea.reference_name, '') = ''
          AND jea.account IN (
              SELECT name FROM `tabAccount` WHERE account_name IN %s
          )
    """, (customer, CREDIT_ACCOUNT_NAMES))[0][0])

    # Receipts reconciled against a journal, typically a bounced cheque matched
    # to its bounce entry. The allocation leaves the receipt with nothing
    # unallocated, so pe_advance above no longer sees it, while the journal's
    # full debit is still in je_net. Net the two here, as the ledger does.
    # Receipts allocated to invoices need no such step: they have already
    # reduced that invoice's outstanding_amount.
    je_net -= flt(frappe.db.sql("""
        SELECT IFNULL(SUM(per.allocated_amount), 0)
        FROM `tabPayment Entry` pe
        INNER JOIN `tabPayment Entry Reference` per ON per.parent = pe.name
        WHERE pe.party_type = 'Customer'
          AND pe.party = %s
          AND pe.docstatus = 1
          AND pe.payment_type = 'Receive'
          AND per.reference_doctype = 'Journal Entry'
          AND pe.paid_from IN (
              SELECT name FROM `tabAccount` WHERE account_name IN %s
          )
    """, (customer, CREDIT_ACCOUNT_NAMES))[0][0])

    # Receipts bounced through the earlier "Cheque Bounce" button
    # (custom_code/payment_entry/cheque_bounce.py). It posted the reversal under
    # the receipt's own voucher and left unallocated_amount untouched, so
    # pe_advance above still counts money the bank returned. Rows against an
    # invoice are left out: they re-opened that invoice's outstanding_amount.
    advance -= flt(frappe.db.sql("""
        SELECT IFNULL(SUM(debit - credit), 0)
        FROM `tabGL Entry`
        WHERE party_type = 'Customer'
          AND party = %s
          AND voucher_type = 'Payment Entry'
          AND is_cancelled = 0
          AND remarks LIKE %s
          AND IFNULL(against_voucher_type, '') != 'Sales Invoice'
          AND account IN (
              SELECT name FROM `tabAccount` WHERE account_name IN %s
          )
    """, (customer, "Cheque Bounce -%", CREDIT_ACCOUNT_NAMES))[0][0])
    if advance < 0:
        # The bounced receipt had since been allocated: what is left is debt.
        je_net -= advance
        advance = 0.0

    je_credit = -je_net if je_net < 0 else 0.0
    je_debit = je_net if je_net > 0 else 0.0

    return {
        "pe_advance": advance,
        "cn_credit": cn_credit,
        "je_net": je_net,
        "je_credit": je_credit,
        "je_debit": je_debit,
        # Credit notes join the pool rather than only offsetting the amount
        # check, so they retire bills FIFO like any other credit -- which means
        # they relieve the bill-count check too, not just the money.
        "advance": advance + cn_credit + je_credit,
    }


def _unpaid_after_advance(customer, advance, exclude_invoice=None):
    """Apply `advance` to the customer's unpaid bills oldest-first, in SQL.

    The running total `cum` is the FIFO cursor: a bill whose cumulative total
    stays within the advance is fully covered and drops out via `cum > advance`;
    the first bill past the advance is partially covered and contributes
    `cum - advance`; every bill after it contributes in full.

    This is the same walk validate_sales_invoice used to do in Python, moved
    into SQL so no invoice rows cross the wire — a customer with thousands of
    open bills costs the same as one with three.

    What each bill still owes is summed from the Payment Ledger, not read from
    Sales Invoice.outstanding_amount. That field is a stored copy and can go
    stale: 100 GEPL bills read Paid while the ledger still has them open, after
    GEPL-JE-83/84-00047 was cancelled and unreconciled at the same moment.

    `gross_outstanding` is the pre-advance total over every unpaid bill. It is
    what lets the caller work out how much advance is LEFT once the bills are
    covered — the headroom a prepaid customer can still bill against.

    `unpaid_count` and `total_unpaid` count the part-paid bill at the FIFO
    cursor; `oldest_date`/`oldest_invoice` deliberately do not. Money owed is
    money owed and belongs in the amount check — but a bill the advance is
    part-way through paying is not ageing, so it must not start the days clock.

    Returns oldest_date = None when every uncovered rupee sits inside a
    part-paid bill. That is NOT "nothing unpaid": total_unpaid can be positive
    while the clock is legitimately silent, which is why the caller reports it
    as `days_partial_only` instead of letting the banner claim the account is
    square.
    """
    row = frappe.db.sql("""
        SELECT
            -- `cum > advance` is applied per-aggregate rather than as an outer
            -- WHERE, so the same pass also yields gross_outstanding over ALL
            -- unpaid rows. That gross figure is what tells us how much advance
            -- is left over once the bills are covered.
            IFNULL(SUM(CASE WHEN cum > %(advance)s THEN 1 ELSE 0 END), 0)
                AS unpaid_count,
            IFNULL(SUM(CASE WHEN cum > %(advance)s
                            THEN CASE WHEN cum - outstanding_amount >= %(advance)s
                                      THEN outstanding_amount
                                      ELSE cum - %(advance)s END
                            ELSE 0 END), 0) AS total_unpaid,
            -- The ageing clock starts at the first bill the advance did not
            -- reach AT ALL (`cum - outstanding_amount >= advance`), not the
            -- first it could not fully cover (`cum > advance`).
            --
            -- Those differ on exactly one bill: the one the FIFO cursor lands
            -- inside. That bill is part-paid, and a bill the customer's money
            -- is actively paying must not age. Using `cum > advance` here put
            -- the clock on it and produced this, on GEPL-CUS-00339:
            --
            --     51 unpaid bills, gross 2,495,190
            --     advance pool           2,493,150
            --     residual                   2,040  -> lands on the 51st bill
            --
            -- ...whose date is 2026-04-01 — the customer's NEWEST invoice. The
            -- clock read 152 days and refused every sale to a customer holding
            -- 2.49m in advance who had simply not bought anything since April.
            -- Worse, it was self-sustaining: blocked, so no newer bill ever
            -- arrived to move the clock forward.
            --
            -- DAYS_MATERIALITY_FLOOR cannot catch that: it is an absolute
            -- amount, and 2,040 is trivial only relative to the advance. 68 of
            -- the 130 customers blocked on days on 2026-08-31 had their clock
            -- set this way, 12 by a residual under one ten-thousandth of the
            -- bill it sat on.
            --
            -- Keep this comment free of literal percent signs. pymysql
            -- interpolates the whole query with Python string formatting, so a
            -- stray percent even inside an SQL comment is read as a conversion
            -- spec and the query dies with "not enough arguments for format
            -- string". Only the named placeholders below may use one.
            --
            -- Unchanged when the customer holds no advance: `cum - amount >= 0`
            -- is true on the first bill, so the clock still starts there.
            MIN(CASE WHEN cum - outstanding_amount >= %(advance)s
                     THEN posting_date END) AS oldest_date,
            -- Cheapest way to carry the oldest row's NAME out of an aggregate:
            -- posting_date renders fixed-width YYYY-MM-DD, so MIN over the
            -- concatenation orders by date then name, exactly like the window's
            -- ORDER BY. Constant memory, no second round trip.
            MIN(CASE WHEN cum - outstanding_amount >= %(advance)s
                     THEN CONCAT(posting_date, '|', name) END) AS oldest_key,
            IFNULL(SUM(outstanding_amount), 0) AS gross_outstanding
        FROM (
            SELECT si.name, si.posting_date, ple.outstanding_amount,
                   SUM(ple.outstanding_amount)
                       OVER (ORDER BY si.posting_date, si.name) AS cum
            FROM (
                SELECT against_voucher_no,
                       SUM(amount_in_account_currency) AS outstanding_amount
                FROM `tabPayment Ledger Entry`
                WHERE party_type = 'Customer'
                  AND party = %(customer)s
                  AND against_voucher_type = 'Sales Invoice'
                  AND delinked = 0
                GROUP BY against_voucher_no
                HAVING SUM(amount_in_account_currency) > 0.01
            ) ple
            INNER JOIN `tabSales Invoice` si ON si.name = ple.against_voucher_no
            WHERE si.customer = %(customer)s
              AND si.docstatus = 1
              AND si.is_return = 0
              AND si.is_internal_customer = 0
              AND si.name != %(exclude)s
        ) unpaid
    """, {
        "customer": customer,
        "advance": advance,
        "exclude": exclude_invoice or "",
    }, as_dict=True)[0]

    oldest_invoice = None
    if row.oldest_key:
        oldest_invoice = row.oldest_key.split("|", 1)[1]

    return {
        "unpaid_count": int(row.unpaid_count or 0),
        "total_unpaid": flt(row.total_unpaid),
        "gross_outstanding": flt(row.gross_outstanding),
        "oldest_date": row.oldest_date,
        "oldest_invoice": oldest_invoice,
    }


def _credit_state(customer, as_of=None, new_amount=0, exclude_invoice=None, currency=None):
    """Full credit position of `customer`, plus the verdict on an invoice of
    `new_amount` dated `as_of`.

    `blocked_by` is None, "count", "days" or "amount" — evaluated in that order,
    because that is the order validate_sales_invoice throws in and only the
    first one to trip is ever seen by the user.

    The amount limit is headroom ON TOP of whatever advance the customer has
    left after their bills are covered:

        leftover_advance = max(0, advance - gross_outstanding)
        exposure         = total_unpaid + je_debit - leftover_advance
        available_credit = amount_limit - exposure
        blocked when       exposure + new_amount > amount_limit

    leftover_advance and total_unpaid are never both non-zero — if any bill is
    uncovered then FIFO consumed the whole advance — so this collapses to plain
    "outstanding + new invoice" whenever the customer actually owes money, and
    only changes the prepaid case.
    """
    state = {
        "has_limits": 0,
        "checks_active": 0,
        "blocked_by": None,
        "message": None,
        "title": None,
        "advance": 0.0,
        "pe_advance": 0.0,
        "cn_credit": 0.0,
        "je_credit": 0.0,
        "je_net": 0.0,
        "je_debit": 0.0,
        "unpaid_count": 0,
        "total_unpaid": 0.0,
        "gross_outstanding": 0.0,
        "leftover_advance": 0.0,
        "outstanding": 0.0,
        "exposure": 0.0,
        "available_credit": 0.0,
        "oldest_date": None,
        "oldest_invoice": None,
        "days_used": 0,
        "days_used_raw": 0,
        "days_immaterial": 0,
        "days_partial_only": 0,
        "count_exceeded": 0,
        "days_exceeded": 0,
        "amount_exceeded": 0,
    }

    if not customer:
        return state

    limits = frappe.db.get_value(
        "Customer",
        customer,
        ["custom_bill_count", "custom_days_limit", "custom_amount_limit"],
        as_dict=True,
    )
    if not limits:
        return state

    bill_limit = flt(limits.get("custom_bill_count"))
    days_limit = flt(limits.get("custom_days_limit"))
    amount_limit = flt(limits.get("custom_amount_limit"))

    state.update({
        "bill_limit": int(bill_limit),
        "days_limit": int(days_limit),
        "amount_limit": amount_limit,
    })

    if not (bill_limit or days_limit or amount_limit):
        return state
    state["has_limits"] = 1

    today = getdate(as_of or nowdate())
    new_amount = flt(new_amount)

    pool = _advance_pool(customer)
    advance = pool["advance"]
    je_debit = pool["je_debit"]
    unpaid = _unpaid_after_advance(customer, advance, exclude_invoice)

    # The clock runs from the oldest bill the CREDITS COULD NOT REACH, which is
    # newer than the customer's oldest bill whenever an advance covered some of
    # them. That is the intended reading: a bill the advance already paid is not
    # ageing, so it must not set the clock.
    days_used_raw = 0
    if unpaid["oldest_date"]:
        days_used_raw = (today - getdate(unpaid["oldest_date"])).days

    # An uncovered balance under the floor is noise, not debt -- see
    # DAYS_MATERIALITY_FLOOR. Report the clock as 0 so the banner, the throw and
    # the audit all tell the same story; days_used_raw keeps the true age for
    # anyone reconciling.
    days_immaterial = 0 < unpaid["total_unpaid"] < DAYS_MATERIALITY_FLOOR
    days_used = 0 if days_immaterial else days_used_raw

    # Money is owed, but all of it sits inside the one bill the advance is
    # part-way through paying, so nothing is ageing and the clock is silent.
    # Distinct from "nothing unpaid" -- the banner must not call the account
    # square while the Outstanding tile beside it shows a figure.
    days_partial_only = bool(unpaid["unpaid_count"] and not unpaid["oldest_date"])

    # Advance the bills did not consume. FIFO leaves this at 0 whenever any
    # bill is still uncovered, so it is only ever positive for a prepaid
    # customer -- which is exactly the case the old early exit skipped.
    leftover_advance = max(0.0, advance - unpaid["gross_outstanding"])

    outstanding = unpaid["total_unpaid"] + je_debit
    exposure = outstanding - leftover_advance
    available_credit = (amount_limit - exposure) if amount_limit else 0

    state.update({
        "advance": advance,
        "pe_advance": pool["pe_advance"],
        "cn_credit": pool["cn_credit"],
        "je_credit": pool["je_credit"],
        "je_net": pool["je_net"],
        "je_debit": je_debit,
        "unpaid_count": unpaid["unpaid_count"],
        "total_unpaid": unpaid["total_unpaid"],
        "gross_outstanding": unpaid["gross_outstanding"],
        "leftover_advance": leftover_advance,
        "outstanding": outstanding,
        "exposure": exposure,
        "available_credit": available_credit,
        "oldest_date": str(unpaid["oldest_date"]) if unpaid["oldest_date"] else None,
        "oldest_invoice": unpaid["oldest_invoice"],
        "days_used": days_used,
        "days_used_raw": days_used_raw,
        "days_immaterial": int(days_immaterial),
        "days_partial_only": int(days_partial_only),
        "remaining_amount": available_credit,
    })

    # The amount check now runs even with nothing uncovered -- a prepaid
    # customer has finite headroom (their leftover advance plus the limit) and
    # used to be able to bill any figure at all. The count and days checks stay
    # quiet on their own at zero unpaid: 0 >= bill_limit is false, and
    # days_used is 0 with no oldest bill.
    state["checks_active"] = 1

    # ------------------------------------------------------------------
    # Evaluate all three limits INDEPENDENTLY. The server throws on only the
    # first one by precedence, but the banner has to be able to mark every
    # limit that is actually breached — returning early here left
    # days_exceeded at 0 for a customer who was 2,000 days overdue simply
    # because the bill count tripped first, so the banner drew the days
    # segment unmarked, as though it were fine.
    # ------------------------------------------------------------------
    # Count and days use `>=`: a limit of 5 blocks the 5th unpaid bill.
    count_exceeded = bool(bill_limit and unpaid["unpaid_count"] >= bill_limit)
    # days_used is already floored to 0 for an immaterial residual, so the floor
    # does not need repeating here.
    days_exceeded = bool(days_limit and days_used >= days_limit)
    # Amount uses `>`: landing exactly on the limit is allowed.
    final_exposure = exposure + new_amount
    amount_exceeded = bool(amount_limit and final_exposure > amount_limit)

    state["count_exceeded"] = int(count_exceeded)
    state["days_exceeded"] = int(days_exceeded)
    state["amount_exceeded"] = int(amount_exceeded)

    # Precedence — count, then days, then amount. This is the order
    # validate_sales_invoice throws in, so only the first is ever seen.
    if count_exceeded:
        state["blocked_by"] = "count"
        state["title"] = "Credit Limit Exceeded"
        state["message"] = (
            f"<b>Credit Limit: Bill Count Exceeded</b><br><br>"
            f"Customer: <b>{customer}</b><br>"
            f"Unpaid Bills: <b>{unpaid['unpaid_count']}</b> "
            f"(after applying {_money(advance, currency)} advance)<br>"
            f"Maximum Allowed: <b>{int(bill_limit)}</b><br><br>"
            f"<i>Please clear existing invoices before creating new ones.</i>"
        )
    # Restored 2026-08-23 after being parked on 2026-08-20. The open question
    # that got it parked -- a customer whose credits fall a little short still
    # ages -- is answered by DAYS_MATERIALITY_FLOOR above.
    #
    # The invoice named here is the oldest bill the customer's credits could NOT
    # pay, which for anyone holding an advance is NEWER than their oldest bill.
    # The message says so outright, because an operator who looks up the
    # customer's ledger will see older bills than the one quoted and otherwise
    # has no way to know that is correct.
    elif days_exceeded:
        state["blocked_by"] = "days"
        state["title"] = "Credit Days Exceeded"
        state["message"] = (
            f"<b>Credit Limit: Bill Too Old</b><br><br>"
            f"Customer: <b>{customer}</b><br>"
            f"Oldest Unpaid Bill: <b>{unpaid['oldest_invoice']}</b><br>"
            f"Bill Date: <b>{unpaid['oldest_date']}</b> "
            f"— <b>{days_used} days</b> ago<br>"
            f"Days Allowed: <b>{int(days_limit)}</b><br>"
            f"Still Unpaid: <b>{_money(unpaid['total_unpaid'], currency)}</b><br><br>"
            f"<i>This is the oldest bill the customer's payments, returns and "
            f"advances could not cover — {_money(advance, currency)} of credit "
            f"was already applied to older bills. Please collect payment before "
            f"making a new sale.</i>"
        )
    elif amount_exceeded:
        state["blocked_by"] = "amount"
        state["title"] = "Credit Amount Exceeded"
        state["message"] = (
            f"<b>Credit Limit: Amount Exceeded</b><br><br>"
            f"Customer: <b>{customer}</b><br>"
            f"Current Outstanding: <b>{_money(unpaid['total_unpaid'], currency)}</b><br>"
            f"Journal Debit Adjustment: <b>{_money(je_debit, currency)}</b><br>"
            f"Advance Left Over: <b>{_money(leftover_advance, currency)}</b><br>"
            f"Amount Limit: <b>{_money(amount_limit, currency)}</b><br>"
            f"Available Credit: <b>{_money(available_credit, currency)}</b><br>"
            f"New Invoice Amount: <b>{_money(new_amount, currency)}</b><br><br>"
            f"<i>This invoice needs {_money(new_amount - available_credit, currency)} "
            f"more credit than the customer has. Advance applied: "
            f"{_money(advance, currency)}.</i>"
        )

    return state


# ══════════════════════════════════════════════════════════════════════════════
# ENFORCEMENT — hooks.py doc_events["Sales Invoice"]["validate"]
# ══════════════════════════════════════════════════════════════════════════════

def _pos_paid_in_full(doc):
    """True when the POS payment rows (less change given back) cover the bill.

    Bill = rounded_total when rounding is on, else grand_total. Write-off and
    advances are not counted as payment here.
    """
    if cint(doc.disable_rounded_total) or not flt(doc.rounded_total):
        bill_total = flt(doc.grand_total)
    else:
        bill_total = flt(doc.rounded_total)

    paid = sum(flt(row.amount) for row in (doc.payments or []))
    paid -= flt(doc.change_amount)

    return paid >= bill_total - 0.01


def validate_sales_invoice(doc, method):
    """Block the invoice if the customer has breached a credit limit.

    Runs last on the `validate` chain: the amount check reads doc.grand_total,
    which is only final once the tax pipeline ahead of it has built the taxes
    table. Moving this earlier would test a pre-VAT figure.

    Skipped during a Data Import (frappe.flags.in_import, also on for
    fast_import): uploaded invoices are historical records that already
    happened, so a credit block would only fail the upload row.
    """
    if frappe.flags.in_import:
        return

    # Cancelled documents enforce nothing, and a credit note reduces exposure
    # rather than consuming it.
    if doc.docstatus == 2 or doc.is_return:
        return

    # A zero-value invoice consumes no credit.
    new_invoice_amount = flt(doc.grand_total)
    if new_invoice_amount <= 0:
        return

    # A POS invoice paid in full at the counter gives no credit. The tick alone
    # is not enough: the payment rows must cover the whole bill, otherwise the
    # unpaid part is credit and goes through the normal checks below.
    if doc.is_pos and _pos_paid_in_full(doc):
        return

    state = _credit_state(
        doc.customer,
        as_of=doc.posting_date,
        new_amount=new_invoice_amount,
        exclude_invoice=doc.name,
        currency=doc.currency,
    )

    if state["blocked_by"]:
        frappe.throw(state["message"], title=state["title"])


# ══════════════════════════════════════════════════════════════════════════════
# BANNER FEED — public/js/sales_invoice.js
# ══════════════════════════════════════════════════════════════════════════════

@frappe.whitelist()
def get_credit_position(customer, posting_date=None, invoice=None):
    """Read-only credit position for the Sales Invoice form banner.

    Same core, same rules, same verdict as validate_sales_invoice — call it with
    the form's posting_date so the days check is measured from the same day the
    save will measure it from.

    `new_amount` is deliberately 0 here: the banner recomputes the amount verdict
    client-side as the user types, so the grand_total keystrokes do not each cost
    a server round trip. Everything the client needs for that is in the payload —
    `checks_active` gates it, exactly as it gates the server's own amount check.
    """
    if not customer:
        return {}

    state = _credit_state(
        customer,
        as_of=posting_date,
        new_amount=0,
        exclude_invoice=invoice,
    )

    if not state["has_limits"]:
        return {"has_limits": 0}

    return state
