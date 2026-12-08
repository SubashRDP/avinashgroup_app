## 08. Special payouts & year-end

This section covers money that is **not the ordinary monthly salary**, and the once-a-year work that keeps pay correct across fiscal years:

- **Special Payout**: a Payroll Entry that pays only the Dashain (festival) allowance or only leave encashment. It has its own salary slips, which show only that amount and the income tax it causes, plus its own accrual journal and bank entry.
- **Festival / Dashain allowance**: the rule (one month's basic × a service factor), its settings on the Salary Component, and how it is computed and paid. Also the history of the removed **Dashain Bonus** doctype.
- **Arrears** of a late pay rise. This is the arrears side of Salary Revision. The master fields and the allowance-change mechanics belong to section 06.
- **Employee Advances**: how an advance is recorded, recovered and closed. Section 07 owns the monthly deduction run and the recovery cap; this section owns the advance's lifecycle and fields.
- **Year rollover**: carrying everyone's pay onto the new fiscal year's tax slab.
- **Cancel / amend rules** for everything above.

The whole app follows one rule, and this section applies it more than any other: **a salary is a dated fact, never an edit.** A raise is a new dated salary assignment. A past month that was under-paid is corrected by a new amount in a later month, never by editing a submitted slip. A one-off payment is a separate document, never a change to the month's slip.

Calendar: books and payroll run on **Bikram Sambat (BS)** months. A Nepali fiscal year runs from 1 Shrawan to the end of Ashadh (mid-July to mid-July AD) and is named like `83/84`. Dates stored in the database are AD. Wherever this section says "month", it means a BS month unless it says otherwise.

What comes from where:

| Piece | Origin |
|---|---|
| Payroll Entry, Salary Slip, Additional Salary, Employee Advance, Leave Encashment, Salary Structure Assignment, Income Tax Slab, Payroll Period | Standard HRMS 15 doctypes |
| HRMS's own annual tax projection, its slab calculation, "Deduct Full Tax on Selected Payroll Date" | Standard HRMS, relied on |
| HRMS keeping an advance's balance through Additional Salary that references it | Standard HRMS, relied on |
| The BS salary slip class (period from posting date, BS month days), Nepal HRMS Settings (30-day pay base, `paid_share` rule), BS↔AD conversion | `rdp_common_app` (our shared Nepal app) |
| Everything else in this section: Payout field and payout slips, festival rules, Payroll Adjustment, Salary Revision, advance instalments, year rollover | Our customisation (`avinashgroup_app`) |

---

### 8.1 Core concept: regular slips vs payout slips

Every Salary Slip is one of two kinds:

| Kind | `custom_payout_type` on the slip | What it pays |
|---|---|---|
| **Regular (monthly) slip** | blank | The month's salary: structure, allowances, attendance lines, overtime, fines, advance and leave recoveries, SSF, income tax |
| **Payout slip** | `Dashain Allowance` or `Leave Encashment` | Only the payout's earning rows plus one income-tax row. No basic, no SSF, no attendance, no recoveries |

The two kinds **share the same start and end dates** (the BS month). For one employee and one BS month you can therefore have:

- at most one regular slip,
- at most one Dashain payout slip,
- at most one Leave Encashment payout slip.

All three can exist side by side (see 8.3.6 for the duplicate checks).

**Rule every other module must follow:** any question of the form "is this month / this day already paid?" must look at **regular slips only**, because a payout slip pays no days. In our code, all of these ignore payout slips:

- attendance lock / override guard,
- punch correction,
- shift backdate guard,
- holiday backdate,
- shift early closure (+ sheet),
- field duty,
- leave from report,
- the attendance allowance engine's "already paid" check,
- the advance recovery "already paid" check,
- leave recovery,
- the tax-history-gap warning,
- Salary Revision's count of months already paid and its arrears.

A re-implementation must give every such check a "regular slips only" filter (payout field blank).

Reports: the salary statement report (section 09) has a **Payout** filter. It accepts "Salary", "Dashain Allowance" or "Leave Encashment" and shows one kind at a time, so a person never appears twice and the journal check compares the sheet with that payout's own journal.

---

### 8.2 Custom fields used in this area

#### 8.2.1 Payroll Entry: Payout (patch "setup special payout")

| Label | Fieldname | Type | Options | Placement | Flags | Description shown |
|---|---|---|---|---|---|---|
| Payout | `custom_payout_type` | Select | (blank) / `Dashain Allowance` / `Leave Encashment` | after `company` | In List View, In Standard Filter | "Blank: the month's salary. Dashain Allowance or Leave Encashment: pays only that, on slips of its own with the tax it causes, and its own journal and bank entry." |

#### 8.2.2 Payroll Entry: Yearly Payments section (patch "payroll entry yearly payments", then properties changed by "setup special payout")

| Label | Fieldname | Type | Options | Placement | Visibility / flags (current) |
|---|---|---|---|---|---|
| Yearly Payments | `custom_yearly_payments_section` | Section Break | | after `deduct_tax_for_unsubmitted_tax_exemption_proof` | not collapsible |
| Pay Dashain Allowance | `custom_pay_dashain` | Check | | after section | **Read-only**. Shown only when Payout = Dashain Allowance. Description: "Ticked on a Dashain Allowance payout. One month's basic, less for under a year's service." Set by the server, never by the user |
| Festival Component | `custom_festival_component` | Link | Salary Component | after `custom_pay_dashain` | Shown and **mandatory** when Payout = Dashain Allowance. Form filter: components with Festival Allowance ticked and not disabled |
| Count Service To (Cut-off) | `custom_festival_cutoff` | Date | | after Festival Component | Shown when Payout = Dashain Allowance. Description: "Ghatasthapana, or the payment date. Blank: the month's last day." |
| Settle Leave (originally "Pay Leave Encashment") | `custom_pay_leave_encashment` | Check | | after cut-off | **Hidden** when Payout = Dashain Allowance. **Read-only** when Payout = Leave Encashment (the server ticks it). Description: "Year end (Ashadh) and anyone relieved this month. On the month's salary: leave taken beyond what was earned is deducted. On a Leave Encashment payout: leave left is paid." |
| (column break) | `custom_yearly_payments_cb` | Column Break | | | |
| Dashain Payroll Adjustment | `custom_festival_adjustment` | Link | Payroll Adjustment | after column break | Read-only, Allow on Submit. Shown only when set. Filled by the server with the adjustment the run made |
| Payroll Inputs Log | `custom_payroll_inputs_log` | Small Text | | after Dashain Payroll Adjustment | Read-only, Allow on Submit, No Copy. One dated line per run (see 8.3.4) |

The section 07 fields `custom_fiscal_year` and `custom_bs_month` (the BS month chooser) are also used here. The festival rules compare against `custom_bs_month`, whose options look like `01 - Shrawan` … `12 - Ashadh`.

#### 8.2.3 Salary Slip

| Label | Fieldname | Type | Options | Placement | Flags |
|---|---|---|---|---|---|
| Payout | `custom_payout_type` | Select | (blank) / `Dashain Allowance` / `Leave Encashment` | after `status` | Read-only, In List View, In Standard Filter. "Blank: the month's salary slip. Otherwise a payout slip, from its Payroll Entry." |

#### 8.2.4 Additional Salary

| Label | Fieldname | Type | Options | Placement | Flags |
|---|---|---|---|---|---|
| Payout | `custom_payout_type` | Select | (blank) / `Dashain Allowance` / `Leave Encashment` | after `custom_source` | Read-only, In Standard Filter. "Paid on its own payout slip, never on the monthly salary slip." |

`custom_source` (Data, read-only) is defined by section 07. Values relevant here:

- `Advance Recovery` (advance instalments),
- `Leave Encashment` (an encashment's Additional Salary),
- blank (hand-made, Payroll Adjustment rows, Salary Revision arrears).

Our code also relies on the **standard HRMS `disabled` check** on Additional Salary (see 8.3.1).

#### 8.2.5 Salary Component: Festival Allowance section (patch "setup festival allowance")

The section is visible only when the component's Allowance Kind (`custom_allowance_kind`, section 06) is `Yearly`.

| Label | Fieldname | Type | Placement | Depends on | Description |
|---|---|---|---|---|---|
| Festival Allowance | `custom_festival_section` | Section Break | after `custom_allowance_kind` | kind = Yearly | |
| Festival Allowance | `custom_is_festival_allowance` | Check | first in section | | "Paid by the Payroll Entry's Dashain Allowance button: one month's basic × service factor (full year = 100 %)" |
| Pay Month | `custom_festival_pay_month` | Select, same BS month options as Payroll Entry's BS month | | festival ticked | "The BS month whose Payroll Entry pays it. Blank: any month" |
| Minimum Service Days | `custom_festival_min_service_days` | Int | | festival ticked | "Days from joining to the cut-off below which nothing is paid. 0: none" |
| (column break) | `custom_festival_cb` | Column Break | | | |
| Prorate for Under a Year | `custom_festival_prorate` | Check | | festival ticked | "On: under a year's service is paid service days ÷ days in the year. Off: any service pays one month" |
| Include Daily-Wage Staff | `custom_festival_include_daily_wage` | Check | | festival ticked | "A day's wage × the BS month's days counts as their month" |
| Include Staff Leaving Before the Cut-off | `custom_festival_include_leavers` | Check | | festival ticked | |

The same patch configures the component **Dashain Allowance** as follows:

- Earning,
- Is Tax Applicable = 1,
- Depends on Payment Days = 0 (never prorated),
- Is Allowance = 1, Allowance Kind = Yearly.

The festival defaults below are written **only if Festival Allowance is not yet ticked**, so HR's later edits survive a re-run:

| Setting | Default | Why (client decision 2026-10-13 / 2026-10-08) |
|---|---|---|
| Festival Allowance | ✓ | |
| Pay Month | `06 - Ashwin` | Dashain falls in Ashwin/Kartik; paid with Ashwin |
| Minimum Service Days | 0 | Anyone who joined before the cut-off |
| Prorate for Under a Year | ✓ | User rule: under a year → service ÷ year |
| Include Daily-Wage Staff | ✗ | Daily wage is paid in cash, outside payroll |
| Include Staff Leaving Before the Cut-off | ✗ | Someone leaving before the cut-off is not paid |

The patch also gives the components **Dashain Allowance** and **Leave Encashment** a Salary Component Account row for every company where **Basic** has one. Each row is copied from Basic's row: the account (Admin & Accounts / O/O), `custom_account_marketing` (S/D) and `custom_account_plant` (F/P). Existing rows are left alone. Without these rows the payout's accrual journal could not post.

A second festival (for example Tihar) would be a second Salary Component with the same tick. The festival is chosen per Payroll Entry.

#### 8.2.6 Employee Advance (patch "setup advance recovery")

| Label | Fieldname | Type | Placement | Depends on | Description |
|---|---|---|---|---|---|
| Recovery from Salary | `custom_recovery_section` | Section Break | after `repay_unclaimed_amount_from_salary` | `repay_unclaimed_amount_from_salary` | |
| Monthly Instalment | `custom_monthly_instalment` | Currency | | | "Taken from each month's salary until nothing is outstanding. Blank takes the whole balance in one month." |
| (column break) | `custom_recovery_cb` | Column Break | | | |
| Recover From | `custom_recover_from` | Date | | | "A date in the first BS month to deduct in. Blank starts with the next payroll run." |

Property change: Employee Advance `repay_unclaimed_amount_from_salary` **defaults to 1**, because every advance on the client's salary sheet is repaid from salary.

#### 8.2.7 Payroll Adjustment fields the festival run fills

Payroll Adjustment is our submittable bulk one-off screen (naming `PADJ-.YYYY.-`, roles HR Manager and System Manager). Its general use belongs to section 07. The fields below exist for the festival run:

| Field (header) | Fieldname | Type | Notes |
|---|---|---|---|
| Payroll Entry | `payroll_entry` | Link Payroll Entry, read-only | The Dashain payout entry that made it |
| Made By | `source` | Data, read-only | `Festival Allowance: <component name>` |
| Service Counted To | `cutoff_date` | Date, read-only, shown only when set | The cut-off used |

| Field (row "Payroll Adjustment Row") | Fieldname | Type | Notes |
|---|---|---|---|
| Employee / Name / Component / Amount / Note / Additional Salary | `employee`, `employee_name`, `salary_component`, `amount`, `note`, `additional_salary` | standard row fields | Note = "Full year" or "183 of 365 days" |
| How it was worked out | `computed_section` | Section Break, shown when `base_amount` set | |
| Date of Joining | `date_of_joining` | Date, read-only | |
| Basic | `base_amount` | Currency, read-only | The month's basic used |
| Service Days | `service_days` | Int, read-only | |
| Days in Year | `year_days` | Int, read-only | |
| Factor | `prorate_factor` | Float, read-only | Rounded to 6 decimals |

Payroll Adjustment validation relevant here: **if a row has a Basic (`base_amount`), its Amount may not exceed it.** The message is "Row n: X is more than Y's basic of Z; it is capped at 100 %". This keeps the 100 % cap after hand edits.

---

### 8.3 Special Payout engine

#### 8.3.1 Why and how it fits HRMS

**History.** Until 2026-10-26, Dashain and leave encashment rode the regular monthly slip. A tick on the Bhadra/Ashwin Payroll Entry posted the Additional Salary, and HRMS put it beside Basic, overtime and SSF. The user then asked for them to be "calculated separately with that only component … without binding with another month". The result is one payout, one slip, one journal, showing the allowance (or encashment) and the tax it causes, and nothing else.

**Mechanism:**

1. A Payroll Entry with Payout set is a **payout entry**. It covers the same BS month dates as the salary entry. It makes slips, an accrual journal and a bank entry the standard HRMS way.
2. Every Additional Salary that pays a payout is **tagged** with the payout type and **ticked `disabled = 1`**. Standard HRMS's slip builder only reads Additional Salary where `disabled = 0`, so **no monthly slip ever sees a payout row**. Our payout slip reads these rows explicitly.
3. HRMS's own per-slip duplicate check (`check_existing`) refuses a second slip for the same dates **only within the same Payroll Entry** when the slip has an entry. So a payout slip and a salary slip from different entries can coexist. Across entries, our overrides compare slips only with slips of their own kind.

> **Landmine (keep in the rebuild):** `disabled` is HRMS's field for a *stopped recurring* Additional Salary. Never untick it on a payout row. If you do, the monthly slip pays it a second time.

> **Landmine:** a Salary Slip made by hand (no Payroll Entry) for someone who already has a payout slip that month is refused by HRMS's `check_existing`, because without an entry it compares against every slip. Salary slips must be made from a Payroll Entry.

#### 8.3.2 Additional Salary: tagging the payout rows

**Trigger:** Additional Salary `validate`. This runs on save and again on submit. HRMS's Leave Encashment submits its Additional Salary without saving it first, so the submit pass is what catches it. Once a row is submitted, it is never re-tagged.

**Order of our hooks on Additional Salary `validate`:**

1. HRMS controller validate (standard).
2. Leave-encashment marker (section 05). If `ref_doctype` = Leave Encashment, it sets `deduct_full_tax_on_selected_payroll_date = 1` and `custom_source = "Leave Encashment"`.
3. **Payout tagger** (this section).
4. App-wide wildcard hooks (numbering, dynamic approval, BS miti), which are not relevant here.

**Payout tagger rule:**

- If the document is cancelled (docstatus 2): do nothing.
- Payout = the row's existing `custom_payout_type` if set. Otherwise derive it:
  - If `type` is set and is not `Earning`: no payout. Deductions are never tagged, so **Leave Recovery stays on the monthly / final slip**.
  - If `ref_doctype` = `Leave Encashment`: `Leave Encashment`.
  - Else, if the Salary Component has **Festival Allowance** ticked: `Dashain Allowance`. This applies whoever made the row: the festival run, a hand-typed Payroll Adjustment row, or a hand-made Additional Salary.
  - Else: no payout. Leave the row alone.
- If there is a payout and the row is **recurring**, block it: "{payout} is paid once, on its own payout; it cannot be recurring."
- Otherwise set `custom_payout_type` = payout and `disabled` = 1.

**On submit** (section 05 hook, listed for completeness): if `ref_doctype` = Leave Encashment, write the Additional Salary's name back onto the Leave Encashment's `additional_salary` field. HRMS v15.49 never does this itself, so without it, cancelling the encashment would leave the payment standing.

#### 8.3.3 Payroll Entry behaviour for a payout entry

The Payroll Entry controller is overridden (class override). The table lists, in order, what happens on each event. The "Monthly entry" column is for contrast; section 07 has the full story.

| Event | Payout entry (Payout set) | Monthly entry (Payout blank) |
|---|---|---|
| **validate** (every save), step 1: payout check | Force `validate_attendance` = 0 (the amount does not depend on attendance). Set `custom_pay_dashain` = 1 for a Dashain payout, else 0. Set `custom_pay_leave_encashment` = 1 for an encashment payout, else 0. For a Dashain payout: the Festival Component must be a festival component (enabled, ticked), else block with "{component or 'No component'} is not a festival allowance (tick Festival Allowance on the Salary Component)". If the component's Pay Month is set and the entry's BS month is set and they differ, block with "{component} is paid in {pay month}; this entry is for {month}. Change the month." | If `custom_pay_dashain` was ticked (left over from before 2026-10-26), untick it and show an orange notice: "Dashain is paid on its own slips now: make a Payroll Entry for this month with Payout = Dashain Allowance." (title "Dashain not paid on the salary") |
| validate, step 2 | Fill dates and company defaults from the fiscal year and BS month (section 07) | same |
| validate, step 3 | Standard HRMS validate | same |
| validate, step 4 (new entry or start date changed) | The missing-attendance warning is **skipped**. The tax-history warning still runs | both warnings |
| **Get Employees** (whitelisted, overrides HRMS) | HRMS's own employee query, then leave out only employees who already have a **submitted slip of the same kind** (same payout type) for these exact dates. HRMS would drop anyone with *any* submitted slip, so a payout entry made after the salary entry (or the reverse) would find nobody. If the result is empty, fall back to HRMS's own method so its detailed "No employees found" message shows | leaves out those with a submitted regular slip |
| **before_submit** | "Ready for slips" check (section 07: every employee has a submitted salary assignment starting on or before the slip start, and a Payroll Section on their Department if any component posts by section). Missing-attendance warning skipped. Tax-history warning runs. Then HRMS | same, plus attendance warning |
| **Create Salary Slips** (HRMS calls it on submit, also whitelisted) | 1) Ready-for-slips check. 2) Post the payout inputs (8.3.4). 3) **Drop employees not due** (8.3.5). 4) HRMS creates the slips | attendance lines, advance instalments, leave recovery, then slips |
| **Submit Salary Slips** (button) | 1) Ready check. 2) Post the payout inputs again: already-paid people are left alone, so nothing new is posted. 3) Re-save the entry's draft slips so they point at current Additional Salary. 4) **No recovery cap** (a payout slip has no recoveries). 5) HRMS submits the slips and posts the accrual journal | same, with recovery cap |
| **Make Bank Entry** | Payment Account must be saved and of type Bank or Cash (section 07). The payout gets its own bank entry | same |
| **Duplicate slip check** (HRMS `validate_existing_salary_slips`, overridden) | Blocks if any non-cancelled slip of **the same kind** exists for an employee on the entry with the same start and end dates. Message: "Salary Slip already exists for {employees} for the given dates", with references; title "Duplicate Entry" | same, regular kind |

Accrual journal for a payout: the standard HRMS journal with our section routing (section 07). It debits the Dashain Allowance / Leave Encashment expense account per Payroll Section (O/O, S/D, F/P from the component's account row), credits the income tax (TDS) payable, and credits payroll payable.

#### 8.3.4 Posting the payout inputs

"Prepare payroll inputs" runs inside Create Salary Slips and again inside Submit Salary Slips, in the same transaction as HRMS's own work. If anything fails, all of it rolls back.

- **Dashain payout:** build (or rebuild) the festival Payroll Adjustment for this entry (8.4.5), then **submit it immediately** with permission checks off. Submitting creates one submitted Additional Salary per row, and the tagger marks each as a Dashain payout. Store the adjustment's name in `custom_festival_adjustment`. Log line: "Dashain {adjustment}: {n} people, total {amount}". If nothing new is due (everyone already paid, or nobody qualifies), the log says "Dashain: nothing new to pay ({k} left out)".
- **Leave Encashment payout:** if today (AD) is before the entry's start date, do nothing and log "Leave encashment: not before {start date}, the month's first day". Otherwise create the month's Leave Encashments for the entry's employees (rules in section 05: year end when an allocation ends in the month, separation when the relieving date falls in it) and submit each one. HRMS writes the Additional Salary, which our hooks mark and tag. Log: "Leave encashment: {n} people, total {t}; {m} left out".
- **Payroll Inputs Log line format:** `yyyy-MM-dd HH:mm {stage} by {user}: {text}`. Stage is "Slips created" or "Slips submitted". The line is appended to `custom_payroll_inputs_log` with no modified-timestamp change. On a site without the field, the line becomes a comment on the entry.

#### 8.3.5 Dropping employees with nothing due

Runs after the inputs are posted, before HRMS makes the slips.

- **Due** = the employee has at least one **submitted** Additional Salary with type Earning, Payout = this entry's payout type, and `payroll_date` between the entry's start and end dates.
- Everyone on the entry who is not due is deleted from the Employees table, and `number_of_employees` is updated. HRMS cannot make a slip with nothing on it, so this step is required.
- Log line (stage "Not due"): "{n} people taken off, nothing to pay: {names}".
- If **nobody** is due: block with "Nobody on this entry has {payout} to be paid between {start} and {end}. See the Payroll Inputs Log." (title "Nothing to pay").

#### 8.3.6 Building the payout slip

**Trigger:**

- Salary Slip `before_validate`: **set the payout type.** If the slip is a draft and has a Payroll Entry, copy the entry's Payout onto the slip. A blank Payout on the entry means a regular slip.
- Salary Slip `validate`: **build the payout slip.** This is the first of our validate hooks and runs after the HRMS/BS controller has built the slip as an ordinary monthly slip. It also runs on submit, because Frappe validates again as it submits and the controller has just rebuilt the slip as monthly. A slip with blank Payout, or a cancelled slip, is left alone.

**Order of our Salary Slip validate hooks, and how each treats a payout slip** (section 07 owns the full chain):

| # | Hook | On a payout slip |
|---|---|---|
| 1 | Build payout slip | Does the work below |
| 2 | Add employee fixed allowances | **Skipped** (step 3 below calls the same routine itself) |
| 3 | Tax reliefs (retirement cap add-back, women's rebate) | **Skipped**. The payout tax formula applies both itself |
| 4 | Manual income-tax override | **Runs.** It records the computed tax in `custom_income_tax_computed`, and a hand-typed override (`custom_override_income_tax` + `custom_income_tax_override`) replaces the payout tax. The code does not exclude payout slips; whether HR is meant to use this on a payout slip is not stated |
| 5 | BS period guard (slip month = entry month) | Runs |
| 6 | Daily breakdown | The breakdown table is **emptied**: a payout is one amount, not earned day by day |
| 7 | BS dates on the form | Runs |

**Build steps (exact):**

1. Find the **due rows**: submitted Additional Salary for this employee, type Earning, Payout = slip's payout, `payroll_date` between slip start and end, ordered by payroll date then name. If there are none, block with "{employee name} has no {payout} to be paid between {start} and {end}." (title "Nothing to pay").
2. Add each due row to the slip's earnings as an additional-salary row: the component, the amount, a link to the Additional Salary, overwrite = 0, and the row's own "deduct full tax" flag. At this moment the slip is exactly the **merged slip** the old flow would have made: the month's salary plus the payout.
3. Re-apply the employee's fixed allowances and recalculate the slip, as the monthly slip would be (if there were no allowances to apply, just recalculate net pay). HRMS's annual tax projection is now the merged month's projection.
4. **P** = the sum of the due rows' amounts on earning rows whose component is tax-applicable.
5. **Tax** = the payout tax formula (8.3.7), computed from the merged slip's figures.
6. Find the slip's income-tax row (the deduction with "variable based on taxable salary").
7. Reduce the slip:
   - earnings = only the payout rows, each with amount = additional amount = the Additional Salary amount (fixed, **never prorated** by payment days) and default amount = 0;
   - deductions = only the tax row (if one exists), with amount = default amount = Tax rounded to the row's precision, and additional amount = 0.
8. Recompute:
   - gross pay = sum of earnings not flagged "do not include in total";
   - base gross pay = gross × exchange rate;
   - net pay;
   - `current_month_income_tax` = the tax row;
   - year-to-date, month-to-date and component-wise year-to-date figures.

#### 8.3.7 The payout tax formula

```
A      = HRMS's total_taxable_earnings on the merged slip (the year's projected taxable income, payout included)
         + taxable earnings on this employee's OTHER submitted payout slips with the same start and end dates
         + the retirement-contribution excess for the merged slip (section 06/07 tax reliefs)
P      = the payout's taxable amount (step 4 above)
rebate = women's rebate fraction: the slab's Women's Rebate % ÷ 100, only for a female employee with the Women's Tax Rebate tick; else 0
Tax    = max(0, ( slab(A) − slab(A − P) ) × (1 − rebate))
```

`slab()` is HRMS's own slab calculator, run with the slip's own evaluation context, so slab-row conditions such as "not SSF applicable" work. If the slip has no tax slab, or P = 0, or HRMS computed no projection, Tax = 0.

What the formula means: the **whole** extra tax the payout adds to the year is deducted on the payout slip. This is what HRMS's "Deduct Full Tax on Selected Payroll Date" charged on the merged slip, with the retirement excess and the women's rebate applied the same way the monthly tax reliefs apply them.

Why other payout slips are added: HRMS counts a slip as "previous" only when it ends before this one starts, so a second payout in the same month (Dashain and encashment in Ashadh, say) would not see the first. Adding them taxes the two payouts as one.

How the year stays right whatever the order:

- The month's regular slip cannot see the payout (it shares the dates and the rows are disabled), so it charges the year's structured tax as before.
- The **next** month's regular slip counts both earlier slips (earnings and tax) as previous, so the remaining tax spreads correctly.
- A payout made before the month's overtime is posted projects the year without that overtime. The next month's slip re-spreads the year's tax and absorbs the difference.

**Worked example A (formula):** Rates are the FY 83/84 slabs. For SSF contributors the 1 % first band does not apply (slab condition "not SSF applicable"): 0–10,00,000 at 0 %, 10,00,001–15,00,000 at 10 %, 15,00,001–25,00,000 at 20 %, and so on. HRMS taxes a band from its "from" figure, hence the .90/.80 pennies.

| Figure | Value |
|---|---|
| Merged projected year A | 16,00,000 |
| Payout P (Dashain) | 50,000 |
| slab(16,00,000) | (15,00,000 − 10,00,001) × 10 % + (16,00,000 − 15,00,001) × 20 % = 49,999.90 + 19,999.80 = **69,999.70** |
| slab(15,50,000) | 49,999.90 + (15,50,000 − 15,00,001) × 20 % = 49,999.90 + 9,999.80 = **59,999.70** |
| Tax (man, no rebate) | 69,999.70 − 59,999.70 = **10,000.00** |
| Tax (woman with rebate tick, slab rebate 10 %) | 10,000 × 0.9 = **9,000.00** |
| Payout slip | Earnings: Dashain Allowance 50,000. Deductions: Income Tax 10,000. Net 40,000 |

**Worked example B (from our rolled-back integration test):** NGI employee, basic 2,00,000, SSF applicable, full year of service.

- The Dashain payout slip pays 2,00,000 and deducts 40,000 tax (the payout lands entirely in the 20 % band).
- The Ashwin regular slip is unaffected.
- The Kartik regular slip's "previous taxable earnings" = Ashwin regular taxable + 2,00,000, and its "previous taxes" = Ashwin tax + 40,000.
- Kartik's tax equals Ashwin's (within 1 rupee).

So the year is taxed once, exactly as if the allowance had been taxed in full on the Ashwin salary slip.

#### 8.3.8 What a payout slip does NOT do

- It has no attendance, payment days effect, SSF, allowances or recoveries.
- It does not lock attendance (8.1).
- It is not capped by the recovery cap.
- It does not count as a month paid for Salary Revision arrears or the tax-history check.

---

### 8.4 Festival (Dashain) allowance

#### 8.4.1 The rule (client decision 2026-10-13)

- **Base** = one month's **basic salary**: the `base` on the employee's Salary Structure Assignment in force on the **cut-off date**. This is what the structures' Basic row pays (formula `base`). No allowance, overtime or grade is added; no SSF, tax or advance is deducted.
- **Daily-wage structure** (the Salary Structure has `custom_daily_wage` ticked): `base` is one day's pay, so the month = base × the number of days in the **BS month containing the cut-off date**.
- Service factor:

```
counted_to   = cut-off date, or the relieving date if the person is an included leaver and it is earlier
year_ago     = counted_to minus one year (same calendar date, AD)
year_days    = counted_to − year_ago                 (365, or 366 when the span contains 29 February)
service_days = max(0, counted_to − date_of_joining)  (days elapsed; the joining day itself is day 0)
factor       = 1                                      if date_of_joining ≤ year_ago (a full year or more)
             = clamp(service_days ÷ year_days, 0, 1)  otherwise
             = 1 (with service = year days)           if the employee has no joining date
amount       = min(basic, basic × factor), rounded to 2 decimals
with Prorate off: any factor > 0 becomes 1 (any service pays the full basic)
```

- Nobody gets more than one month's basic. This cap also holds after hand edits on the Payroll Adjustment.
- Someone who joined **on or after** the cut-off gets nothing and is not listed.
- The cut-off is chosen by HR on the Payroll Entry (Ghatasthapana, or the payment date). Blank means the payroll month's last day.
- The allowance is taxable and is paid on its own payout slip with the whole tax it adds (8.3.7).

**Worked examples (cut-off 11 Oct 2026 AD = Ghatasthapana 2083 BS, basic 30,000):**

| Joined (AD) | Service days | Year days | Factor | Amount | Note on row |
|---|---|---|---|---|---|
| 2019-05-01 | — | 365 | 1 | **30,000.00** | Full year |
| 2025-10-11 (exactly one year before) | 365 | 365 | 1 | **30,000.00** | Full year |
| 2025-10-12 (a day short) | 364 | 365 | 0.997260 | **29,917.81** | 364 of 365 days |
| 2026-04-11 | 183 | 365 | 0.501370 | **15,041.10** | 183 of 365 days |
| 2026-10-11 or later | 0 | — | — | not listed ("joined on or after the cut-off") | |
| 2026-04-11, relieved 2026-10-01, leavers **included** | 173 (to the relieving date) | 365 | 0.473973 | **14,219.18** | 173 of 365 days |
| same, leavers **excluded** (default) | | | | not listed ("left on 2026-10-01, before the cut-off") | |
| Daily-wage person, base 800/day, cut-off month has 31 days, daily wage included | full year | | 1 | 800 × 31 = **24,800.00** | Full year |

Leap year: for a cut-off of 15 Mar 2028, year days = 366.

#### 8.4.2 Who is left out, in check order

For each employee on the Payroll Entry, in name order, the first matching reason wins and is reported:

1. Belongs to another company → "belongs to {company}".
2. Already has a **submitted** Additional Salary for this component with payroll date inside the **Payroll Period** that covers the entry's end date → "already paid {component} this year". This catches earlier runs and hand-typed ones. If no Payroll Period exists, this check finds nobody.
3. Joined on or after the cut-off → "joined on or after the cut-off".
4. Relieving date strictly **before** the cut-off and "Include Staff Leaving Before the Cut-off" off → "left on {date}, before the cut-off". A relieving date equal to the cut-off is not a leaver for this purpose.
5. Service days (to the counted-to date) below Minimum Service Days, when that setting is > 0 → "under {n} days of service".
6. Daily-wage structure and "Include Daily-Wage Staff" off → "daily-wage staff are not included".
7. No salary assignment on the cut-off (basic 0) → "no salary structure assignment on {cut-off}".
8. Computed amount ≤ 0 → "nothing due".

Note that employee status is not checked. The list is whoever is on the Payroll Entry.

#### 8.4.3 Settings summary (Salary Component → Festival Allowance)

See 8.2.5 for the fields. Flipping each one changes the following:

| Setting | Effect when changed |
|---|---|
| Festival Allowance tick | On: the component can be chosen on a Dashain payout entry, and **every** Additional Salary of this component (from any source) is tagged as a Dashain payout and kept off the monthly slip. Off: the component is an ordinary earning on the monthly slip |
| Pay Month | Only a Dashain payout entry for that BS month may pay it (blocked otherwise, both on entry save and in the run). Blank = any month |
| Minimum Service Days | Below it → left out |
| Prorate for Under a Year | Off → anyone with any service gets a full month's basic |
| Include Daily-Wage Staff | On → daily-wage structures included, with month = day rate × BS month days |
| Include Staff Leaving Before the Cut-off | On → leavers before the cut-off are included, with service counted to the relieving date |

The rule itself (basic × factor, 100 % cap) is **not** a setting.

#### 8.4.4 How HR pays it (UI flow)

1. Make a **new Payroll Entry** for the pay month (Ashwin), separate from the Ashwin salary entry. Choose the fiscal year and BS month, then set **Payout = Dashain Allowance**. Pick the **Festival Component** (the form only offers ticked, enabled components) and optionally **Count Service To (Cut-off)**. Save. Get Employees runs as usual and is kind-aware.
2. **Submit** the entry, or press Create Salary Slips. This builds and submits the Payroll Adjustment, writes the tagged Additional Salary, drops anyone not due, and makes one payout slip per person with just the allowance and its tax. The entry shows the **Dashain Payroll Adjustment** link and the **Payroll Inputs Log** line.
3. Open the Payroll Adjustment to review. Each row shows Basic, Date of Joining, Service Days, Days in Year, Factor and the Note.
4. **Submit Salary Slip**, then **Make Bank Entry**, as for salary.

The old "Pay Dashain Allowance" tick on the salary entry no longer pays anything. On save it is cleared with a notice (8.3.3).

#### 8.4.5 The festival adjustment builder (exact behaviour)

This step is called by the payout run. It is also a whitelisted endpoint taking (payroll entry, component, cut-off), from the time when it was a button. A companion endpoint returns the dialog defaults: the festival components with their pay months, the default cut-off (entry end date) and the entry's BS month.

1. **Permissions:** read on the Payroll Entry, and create on Payroll Adjustment.
2. **Blocks:**
   - entry cancelled → "This Payroll Entry is cancelled.";
   - component not an enabled festival component → "{component} is not a festival allowance (tick Festival Allowance on the Salary Component)";
   - pay month mismatch → "{component} is paid in {pay month} (Salary Component → Festival Allowance → Pay Month); this entry is for {month}.".
3. **Cut-off** = the given cut-off, else the entry's end date. **Payroll period** = the Payroll Period of the entry's company covering the entry's end date.
4. **Source** = `Festival Allowance: <component>`. Look for **draft** Payroll Adjustments of this company with this source:
   - Draft(s) made by **this** entry: the first one is rebuilt in place.
   - Draft(s) made by **another** entry with payroll date inside the payroll period (or any, if there is no period): block with "Draft {names} already holds {component} for this year. Delete it, or submit it, before making another." This means two drafts can never both be submitted.
5. If the entry has no employees: block with "The Payroll Entry has no employees yet: press Get Employees first."
6. Compute the rows (8.4.1/8.4.2). This step is pure: it writes nothing.
7. Fill the adjustment:
   - company;
   - payroll date = the entry's end date;
   - payroll entry;
   - source;
   - cut-off date;
   - reason = "{component} {fiscal year}, service counted to {cut-off}";
   - rows replaced with the computed rows (employee, name, component, date of joining, base amount, service days, year days, factor, amount, note).
8. If there are rows: save (permission checks off). If there are no rows and an old draft exists: **delete the old draft**, so a stale draft can never be submitted later.
9. Return the adjustment name (or none), the row count, the total (2 decimals) and the left-out list.

The payout run then submits the adjustment. Payroll Adjustment submit creates, for each row, a submitted Additional Salary with:

- the component and amount;
- payroll date = the adjustment's payroll date;
- currency = the company default;
- overwrite structure amount = 0;
- deduct full tax = 1 (because it is an earning);
- notes = the row note, or "From {adjustment}".

The row stores the Additional Salary link. Our tagger then marks the Additional Salary `Dashain Allowance` + disabled. After submitting, the employees' **draft** slips covering the payroll date are re-saved.

**Re-running is safe:**

- A draft for this entry is rebuilt.
- Anyone already paid this period is left out and named.
- The final slip uses only submitted, tagged Additional Salary.

**Boundary:** the run pays only people on this Payroll Entry. Someone who left in an earlier month is not on it and has no slip this month. Settle them in their Full and Final (standard HRMS, unused on our sites).

#### 8.4.6 Dashain reminder

The HR dashboard (section 09) warns from **45 days** before the earliest upcoming Dashain holiday on the companies' default holiday lists. It matches holiday descriptions containing, in English or Nepali: Ghatasthapana, Fulpati, Saptami, Ashtami, Nawami/Navami, Dashami. Different companies' lists start Dashain on different days, which is why several names are matched.

#### 8.4.7 Messages (festival)

| Message gist | When |
|---|---|
| "… is not a festival allowance (tick Festival Allowance on the Salary Component)" | Entry save / run with a non-festival component |
| "… is paid in 06 - Ashwin; this entry is for … Change the month." | Entry save, pay-month mismatch |
| "Draft … already holds … for this year. Delete it, or submit it, before making another." | Another entry's draft exists |
| "The Payroll Entry has no employees yet: press Get Employees first." | Empty entry |
| "Row …: … is more than …'s basic of …; it is capped at 100 %" | Hand edit above the basic on the adjustment |
| "… is paid once, on its own payout; it cannot be recurring." | A recurring Additional Salary of a festival component |
| "Nobody on this entry has Dashain Allowance to be paid between … and …" | Run where nobody qualifies |

---

### 8.5 The removed "Dashain Bonus" doctype, and the Dashain Bonus component

- A submittable **Dashain Bonus** doctype, with child table **Dashain Bonus Employee**, existed briefly (added 2026-09-21). On **2026-09-29 the user decided against a document of its own** for the festival payment, and the code was removed. Only empty compiled-cache folders remain in the repository. **Do not rebuild these doctypes.**
- A removal patch runs on every site:
  - If the doctype does not exist, it does nothing.
  - If any Dashain Bonus is **submitted or cancelled**, the site is left alone and the count is printed for someone to decide, because those records already paid people through Additional Salary and deleting them would orphan the payments.
  - Otherwise it deletes the draft rows of both tables by direct delete (there is no controller left to load them), deletes both DocTypes, and drops their leftover tables.
- The **Dashain Bonus** Salary Component (abbr `DB`, Earning, allowance kind Yearly) **still exists** as an ordinary pay line, usable on an Additional Salary. It is **not** a festival allowance and is not used by the Dashain flow. HR should pick **Dashain Allowance**. Unless someone ticks Festival Allowance on it, a Dashain Bonus Additional Salary rides on the monthly slip like any other one-off.
- The components Dashain Allowance, Dashain Bonus and Leave Encashment all have Allowance Kind **Yearly** (section 06). Yearly allowances are refused on a salary assignment's Allowances table and in Salary Revision, so they can never become a monthly line by mistake.

---

### 8.6 Leave encashment as a payout

Section 05 owns the encashment rules: which leave types, balance, days, rate per day, year-end vs separation, and the second-encashment block. This section owns only how it is **paid**:

- It is paid by a Payroll Entry with **Payout = Leave Encashment** for the month (Ashadh for year end, or the month of separation). On that entry Settle Leave is ticked and read-only.
- Encashments are made and submitted during Create Salary Slips (8.3.4), but not before the payroll month's first day (AD comparison of today vs the entry start).
- HRMS writes each encashment's Additional Salary. Our hooks set full tax + source, tag it `Leave Encashment` + disabled, and link it back to the encashment.
- Leave Encashment `on_submit` / `on_cancel` re-save the employee's draft slips covering the encashment date (unless the encashment is paid via Payment Entry).
- The payout slip shows only the encashment and its tax (8.3.6). When the slip is submitted, HRMS marks the encashments **Paid**.
- On the **monthly** salary entry, Settle Leave means the opposite direction: leave taken beyond what was earned is **deducted** as Leave Recovery on the regular slip (section 05/07). Leave Recovery is a deduction and is never tagged as a payout.

---

### 8.7 Arrears of a late pay rise (Salary Revision, arrears side)

Section 06 owns the Salary Revision master: Get Employees, increment %, the four Allowance Changes, new assignments, structure rate changes. This is the arrears part.

#### 8.7.1 Why

A slip is paid at one rate for its whole month. HRMS picks the latest assignment dated on or before the slip's **end** date, so the effective date of a rise must be day 1 of a BS month (validate blocks any other day). Increments are agreed late: the rise runs from Shrawan, the meeting happens in Mangsir, and four months have already been paid at the old rate. That difference is **arrears**: a one-off amount in the month it is finally paid, **never a backdated edit of submitted slips**. Each month's share follows the days that month actually paid, so a month with unpaid leave owes less.

#### 8.7.2 Fields (arrears-related)

| Doctype | Label | Fieldname | Type | Rules |
|---|---|---|---|---|
| Salary Revision | Pay Arrears | `pay_arrears` | Check | "For a hike agreed late: pays the difference for the months already paid at the old rate" |
| Salary Revision | Arrears Paid In | `arrears_payout_date` | Date | Shown when Pay Arrears is ticked, and **mandatory** then. "A date inside the BS month the arrears ride on" |
| Salary Revision | Arrears (total) | `total_arrears` | Currency, read-only | Sum of the rows |
| Salary Revision Row | Arrears Months | `arrears_months` | Float (2), read-only | Count of regular submitted slips with start date ≥ effective date |
| Salary Revision Row | Arrears | `arrears_amount` | Currency, read-only | Worked out on every save (and again on submit, since validate runs then) |
| Salary Revision Row | Note | `note` | Data | Used as the arrears Additional Salary's notes if filled |
| Salary Revision Row | Arrears Additional Salary | `arrears_additional_salary` | Link Additional Salary, read-only | Set on submit |

Salary Revision: submittable, naming `SREV-.YYYY.-`, amendable, roles HR Manager and System Manager only.

#### 8.7.3 Formula

On validate, per row, when Pay Arrears is ticked (otherwise 0):

```
monthly_increase = (new basic − current basic)
                 + (new dearness − current dearness)
                 + Σ full-month amount of the other "monthly" allowances after the revision
                 − Σ full-month amount of the same before the revision
   where a "% of Initial Basic" allowance's month = Initial Basic × rate ÷ 100,
   and Dearness Allowance is taken from the row's columns, not from the allowance table.

part 1 (monthly pay) = Σ over the employee's submitted REGULAR slips with start_date ≥ effective date:
                         monthly_increase × paid_share(total_working_days, payment_days)
   paid_share (rdp_common_app, the slip's own proration rule):
     if the 30-day pay base is set (Nepal HRMS Settings, section 06): 1 − max(total − paid, 0) ÷ 30, floor 0
     else: payment_days ÷ total_working_days    (1 when total is 0)

part 2 (attendance allowances with a fixed rate, e.g. Tea & Conveyance per day present, Meal per meal):
   for each such allowance in the old or new allowance set whose rate is not computed from basic:
     (new rate − old rate) × quantity counted again from attendance for every regular slip already paid
   (quantity is recomputed today with the attendance engine's own eligibility and period rules, so a
    newly added allowance is owed for the months it was not paid at all)

arrears_amount = round(part 1 + part 2, 2)
```

Not included in arrears:

- **Overtime and Late Fine.** Their rate is computed from basic, so a backdated basic raise pays no overtime difference for months already paid.
- **SSF Addition / SSF.** These are structure formulas on basic, and arrears are a separate earning, so the back months' 20 % / 31 % is never paid or deducted. Whether the SSF Fund expects contributions on arrears is unresolved with the client.

**Worked example:**

- The rise is effective 1 Shrawan 2083 and agreed in Ashwin.
- Two regular slips are paid: Shrawan (31 of 31 days paid) and Bhadra (29.5 of 31 days paid).
- The change is basic +2,000 and Dearness +500, so the monthly increase is 2,500.
- Tea & Conveyance goes from 235 to 250 per day present; the person was present 26 + 24 days.

| | Without 30-day base (payment ÷ total) | With 30-day base |
|---|---|---|
| Shrawan share | 2,500 × 31/31 = 2,500.00 | 2,500 × (1 − 0/30) = 2,500.00 |
| Bhadra share | 2,500 × 29.5/31 = 2,379.03 | 2,500 × (1 − 1.5/30) = 2,375.00 |
| Tea arrears | 15 × 50 = 750.00 | 750.00 |
| **Arrears** | **5,629.03** (slip shows 5,629: component rounds to the nearest integer) | **5,625.00** |

#### 8.7.4 Payment

On Salary Revision **submit**, for each row (after its new salary assignment is made), if Pay Arrears is ticked and the row's arrears ≠ 0:

- Ensure the component **Salary Arrears** exists. If missing, create it with: abbr `ARR`, Earning, Is Tax Applicable 1, Depends on Payment Days 0, Round to the Nearest Integer 1. The install patch also creates it.
- Create and submit an **Additional Salary**:
  - component Salary Arrears;
  - amount = the row's arrears;
  - payroll date = Arrears Paid In;
  - currency = the company default;
  - overwrite structure amount = 0;
  - **deduct full tax on selected payroll date = 1** (the whole marginal tax in that month);
  - notes = the row's Note, or "Arrears of the revision effective {date} ({revision})".
- Store its name on the row.

Arrears are **not** a special payout. They are paid on the **regular** slip of the month containing Arrears Paid In, beside that month's salary. There is no `custom_source` tag, so the payroll inputs run never replaces them.

#### 8.7.5 Cancel

Salary Revision `on_cancel`, per row:

1. Cancel the arrears Additional Salary if it exists and is submitted.
2. Cancel the new Salary Structure Assignment if it exists and is submitted.

Then put back any structure allowance rate this revision raised, but only if the rate still equals what this revision set, so a later revision's rate is never undone. The old assignments are in force again.

If the arrears were already paid on a submitted slip, Frappe's linked-document check is expected to block cancelling that Additional Salary. The code has no special handling. Cancel the slip first (see 8.10).

---

### 8.8 Employee Advances (lifecycle)

#### 8.8.1 Why

An advance is a loan, so the one question that matters is "how much is still owed?". When advances were typed month by month on the salary sheet, nothing could answer it, and a forgotten month was simply lost. So an advance is recorded **once**, as a standard HRMS **Employee Advance**, when the money is handed over, together with the instalment to take each month.

#### 8.8.2 What is standard HRMS and what is ours

| Piece | Standard HRMS | Ours |
|---|---|---|
| Employee Advance document, its submit, its "Payment" button (journal / payment entry), `paid_amount`, `claimed_amount` (expense claims against it), `return_amount`, status | ✓ | |
| An Additional Salary that references an Employee Advance (`ref_doctype` / `ref_docname`) adds its amount to the advance's `return_amount` on submit, subtracts it on cancel, and re-sets the advance's status (e.g. Returned when fully repaid) | ✓ (relied on) | |
| In the payroll accrual journal, an advance-referencing deduction credits the advance account with the employee as party | ✓ (relied on) | |
| Monthly Instalment and Recover From fields; default "repay from salary" = 1 | | ✓ |
| Posting the instalment each month as an Additional Salary | | ✓ (section 07 runs it) |
| JV Type and Document No. filled on HRMS-written journals that reference an Employee Advance | | ✓ |
| Salary Advance component and its account per company | | ✓ |

#### 8.8.3 Set-up data

Component **Salary Advance** (patch, idempotent):

- Deduction, Depends on Payment Days 0, Remove if Zero Valued 1.
- **Not** exempt from income tax: repaying a loan does not lower taxable pay.
- Not attendance-driven.
- Abbr `ADV`, or `ADV2`, `ADV3`… if taken.
- One account row per company: the Company's **Default Employee Advance Account** if set, else `148003 - Staff Advance - <ABBR>`. A company is skipped if that account does not exist as a ledger.
- The section columns stay blank, because an advance is not a section's cost.

Because HRMS credits a slip deduction to the component's account, the recovery credits the advance (receivable) account and clears it.

HRMS refuses an advance whose advance account is not of type **Receivable**. The user guide notes that on 2026-10-09 the 148003 Staff Advance account was typed Payable at four companies (NGN, NGG, NGK, GLMI) and untyped at three (NGI, GEPL, SGU). This is an accounts set-up task.

#### 8.8.4 Lifecycle

1. **Record.** HR creates an Employee Advance: employee, purpose, amount, advance account (staff advance, Receivable), Repay Unclaimed Amount from Salary ✓ (default), Monthly Instalment, Recover From. Then Submit.
2. **Pay out.** The accountant uses HRMS's Payment button. Our journal hook fills the JV Type and, for a hand-numbered series, the next Document No. on that HRMS-written journal before numbering (`before_insert`, first in the chain). Without this, the system journal failed our numbering rules.
3. **Recover monthly** (section 07, during the monthly entry's Create / Submit Salary Slips). The rules:
   - Eligible advances: submitted, repay from salary = 1, paid amount > 0, status not Claimed / Returned / Cancelled, employee on the entry and **without a submitted regular slip** covering the entry end date. Processed oldest first (posting date, then creation).
   - First, the month's earlier recoveries (source `Advance Recovery`, payroll date = entry end date, submitted) are **cancelled**, which hands their amounts back to the balance. Before each cancel, its line is deleted from any draft slip still linking it, so the draft can still be saved. The engine then posts again. Re-running is safe.
   - Skip the advance if Recover From is set and is after the entry's end date. This does not apply to a leaver.
   - **Outstanding** = paid − claimed − returned, re-read after the clearing step. Skip if ≤ 0.
   - **Amount**: for an employee whose **relieving date falls inside the payroll month**, the whole outstanding amount (there is no later salary). Otherwise min(Monthly Instalment, outstanding), and a blank instalment means the whole outstanding amount.
   - Post a submitted Additional Salary:
     - component Salary Advance, type Deduction;
     - amount rounded to 2 decimals;
     - payroll date = entry end date;
     - overwrite = 0;
     - ref = the advance;
     - source `Advance Recovery`;
     - notes "Instalment on {advance}: {amount} of {outstanding} outstanding" or "Leaving this month: the whole {outstanding} outstanding on {advance}".
   - The Payroll Inputs Log counts "{n} advance instalments".
4. **Recovery cap** (section 07). Before slips are submitted, a draft slip with negative net pay has its recoveries cut, leave recovery first and then the advance, until net pay is 0. The advance's Additional Salary is cancelled and re-posted smaller, so the uncut remainder **stays owed on the advance**. The shortfall is shown and logged as "collect outside payroll".
5. **Close.** When `return_amount` reaches what is owed, HRMS sets the status (Returned). Later runs skip it.

**Worked example:**

- Advance 50,000, of which 20,000 has been returned → outstanding 30,000.
- With an instalment of 5,000: the month posts 5,000 and 25,000 remains outstanding.
- If the person's relieving date is in this month: 30,000 is posted.
- If their net pay before the advance is 12,000, the cap cuts the recovery to 12,000. The warning names 18,000 to collect outside payroll, and the advance still shows 18,000 outstanding.

#### 8.8.5 Advances and payout entries

A payout entry (Dashain / encashment) **never** posts advance instalments or applies the recovery cap. Advances are only recovered on regular slips.

---

### 8.9 Year rollover (new fiscal year)

#### 8.9.1 Why

HRMS does not look up the income tax slab by date. Every salary slip reads the slab from the employee's **Salary Structure Assignment**, and its only check is that the slab took effect on or before the payroll period began. All assignments on the working site were written on 1 Shrawan 2083 pointing at `Nepal 83/84 - <ABBR>`. On 1 Shrawan 2084, with an 84/85 slab created and the 84/85 payroll period in place, every slip would **still be taxed at 83/84 rates**: the old slab passes the check, and nothing complains.

The fix follows the dated-fact rule. On the new year's first day, each employee gets a **new assignment** with the same structure, same basic and same payable account, pointing at the new year's slab. The old assignment stays as the record of what the old year paid.

#### 8.9.2 Trigger

This is part of the yearly HR setup (section 01), run by IT by hand once a year, before 1 Shrawan, for a given fiscal year. Its pay-roll-over step is on by default and runs per company after the payroll period and income tax slab for the year have been ensured. It is not scheduled, and it is safe to run again.

#### 8.9.3 Rules (per company)

1. **Slab check.** Find the submitted, enabled Income Tax Slab of the company with the latest effective-from date ≤ the year's first day (AD). If none exists, or its effective-from date is **earlier** than the year's first day, block with "{company} has no Income Tax Slab effective from {date}. Create this year's slab first — the pay can only be rolled onto the new year's rates." In practice the slab must be effective **exactly on** the year's first day: a slab effective later is not found by the lookup. **It never reuses last year's rates**, because guessing is exactly the silent failure this step exists to prevent.
2. For every **Active** employee of the company:
   - If the employee already has a **submitted** assignment with from-date ≥ year start (an early revision, or a joiner): count them as "already" and leave them alone.
   - Find their latest submitted assignment with from-date < year start. If there is none: count them as "no salary" and skip.
   - Otherwise create and submit (permission checks off) a new Salary Structure Assignment with:
     - employee, company;
     - **from date = year start**;
     - salary structure, base, variable, currency and payroll payable account copied;
     - **income tax slab = the new slab**;
     - **Initial Basic** (`custom_initial_basic`) and **SSF Applicable** (`custom_ssf_applicable`) copied;
     - every **Assignment Allowance** row copied (allowance + rate) with the row's From Date **left blank**, so it runs with the new assignment.

     The assignment's own validation (section 06) applies.
3. The step returns {slab, created, already, no_salary}.

**Deliberately narrow:**

- It never changes anyone's pay. A rise is a Salary Revision.
- It does not roll Inactive / Left employees.

**History:** before 2026-10-09 the new assignments copied only Basic. The new year's slips then lost HRA (% of Initial Basic), SSF and every allowance. That is why Initial Basic, SSF Applicable and the Allowances table are copied now.

**The same slab lookup is reused** by Salary Revision. A revision's new assignment gets the slab in force on its effective date, falling back to the old assignment's slab. Salary Assignment Upload and the salary tax & SSF deposit report use the same lookup too.

**Worked example:** fiscal year 84/85 starts 2027-07-17 AD (1 Shrawan 2084 BS).

1. NGI has `Nepal 84/85 - NGI` effective 2027-07-17, so the slab check passes.
2. 90 active employees:
   - 85 have an 83/84 assignment from 2026-07-17 → 85 created, from 2027-07-17, slab 84/85, same base and allowances;
   - 3 got a Salary Revision effective 2027-07-17 already → "already";
   - 2 have no assignment → "no salary".
3. A Shrawan 2084 slip for any of the 85 is now taxed on the 84/85 slab.
4. If the 84/85 slab had not been entered, the run would stop at the slab check for NGI.

#### 8.9.4 Year-end calendar (what must happen around the year change)

| # | What | Who | When | Section |
|---|---|---|---|---|
| 1 | Fiscal Year record for the new year with all seven companies (document numbering throws without it) | Accounts / IT | Before 1 Shrawan | 01 |
| 2 | Income Tax Slab per company, effective 1 Shrawan, with the Women's Rebate % (from the Finance Act, budget 15 Jestha) | Accounts | Jestha–Ashadh | 06 |
| 3 | New year's Leave Policies per company (Regular, Probation), submitted | HR | Ashadh | 05 |
| 4 | Yearly HR setup: holiday lists (Saturdays), leave period, payroll period, slab check, **pay rollover**, leave policy assignments | IT | Ashadh | 01 + this section |
| 5 | Festivals entered on the new holiday lists | HR | Right after step 4 | 01 |
| 6 | **Leave encashment** for the closing year: Ashadh Payroll Entry with Payout = Leave Encashment, on or after the year's last leave credit | HR | Ashadh | 05 + 8.6 |
| 7 | Leave recovery for anyone below zero: Settle Leave on the Ashadh **salary** entry | HR | Ashadh | 05 / 07 |
| 8 | Holiday-list switch to the new year | Automatic daily job, on 1 Shrawan | 1 Shrawan | 01 |
| 9 | Check two or three new assignments against the old ones before the first new-year payroll | HR | After step 4 | |

---

### 8.10 Cancel / amend rules

#### 8.10.1 Standard HRMS behaviour we rely on

| Action | Standard effect |
|---|---|
| Cancel a **Payroll Entry** | Cancels **and deletes** every linked salary slip (queued above 50 slips), cancels every submitted Journal Entry that references the entry (accrual and a submitted bank entry), and resets the created / submitted flags. A **draft** bank entry is not touched. We add nothing to Payroll Entry cancel |
| Cancel a **Salary Slip** | Status update; a linked Leave Encashment goes back to Unpaid. The journal is not touched (it belongs to the entry) |
| Cancel an **Additional Salary** that references an Employee Advance | Its amount is handed back to the advance's balance and status |
| Cancel a document that a submitted document still links | Frappe refuses (linked-document check) |
| Amend | Standard Frappe amend (`-1` suffix). Our numbering keeps the amendment suffix |

#### 8.10.2 Our rules, per document

| Document / action | Rule |
|---|---|
| Additional Salary tagged as a payout | Once submitted it is never re-tagged. Never untick `disabled`. A recurring payout row is refused |
| **Dashain payout: undo** | Order: cancel the bank entry → cancel the payout Payroll Entry (slips and journal go) → cancel the **Payroll Adjustment**, whose cancel cancels each row's Additional Salary and re-saves the draft slips covering its date. The adjustment cannot be cancelled while a submitted payout slip still links its Additional Salary |
| **Dashain payout: re-make after cancelling only the entry** | The adjustment and its tagged Additional Salary stay submitted. A new Dashain payout entry for the month makes **no new** adjustment (everyone is "already paid", logged as "nothing new to pay"). However, those employees are still "due" (their tagged Additional Salary is submitted and dated in the month), so the new entry builds their payout slips **from the existing Additional Salary**. Nobody is paid twice: the duplicate check stops a second live payout slip of the same kind |
| **Leave encashment payout: undo** | Cancel the payout slip (the encashment goes back to Unpaid), then cancel the Leave Encashment. HRMS cancels its Additional Salary through the link our hook wrote. The encashment cancel re-saves draft slips. A second encashment of the same allocation is refused while one is live (section 05) |
| **Salary Revision** | Cancel: arrears Additional Salary cancelled, new assignments cancelled, raised structure rates restored if unchanged since (8.7.5). Amend: standard. To redo a revision for the same person and date, the first must be cancelled ("already has a salary assigned from …" otherwise) |
| **Advance recoveries** | Never deleted by our code, only cancelled (re-run, or cap). Cancelling a Payroll Entry leaves the month's recoveries **submitted**, so the advance still shows them as returned until the month is run again (the re-run cancels and re-posts them) |
| **Payroll Adjustment** (any) | Submit creates and submits the Additional Salary; cancel cancels them. Both re-save the listed employees' draft slips covering the payroll date |
| **Amended / re-made payout slip** | Its Payout is re-derived from its Payroll Entry on every draft validate. The BS period guard (section 07) refuses a slip whose start date differs from its entry's |
| **Year rollover** | Not undoable as a batch. Cancel individual new assignments by hand |

What a cancelled Payroll Entry **leaves behind** (no code of ours cleans it):

- attendance Additional Salary,
- advance recoveries,
- Leave Recovery rows,
- the Dashain Payroll Adjustment and its Additional Salary,
- submitted Leave Encashments,
- a draft bank entry,
- the Payroll Inputs Log.

---

### 8.11 Messages summary (this area)

| Message gist | Raised by | Trigger |
|---|---|---|
| "{payout} is paid once, on its own payout; it cannot be recurring." | Additional Salary validate | Recurring festival / encashment earning |
| "{employee} has no {payout} to be paid between {start} and {end}." (Nothing to pay) | Salary Slip validate | Payout slip with no due rows |
| "Nobody on this entry has {payout} to be paid between … See the Payroll Inputs Log." (Nothing to pay) | Payroll Entry slip creation | Nobody due |
| "Salary Slip already exists for … for the given dates" (Duplicate Entry) | Payroll Entry | Second slip of the same kind |
| "Dashain is paid on its own slips now: make a Payroll Entry … with Payout = Dashain Allowance." (orange notice) | Payroll Entry validate | Old tick on a salary entry |
| Festival messages | | See 8.4.7 |
| "… has no Income Tax Slab effective from … Create this year's slab first …" | Year rollover | No slab for the new year |
| "A salary revision must start on the first day of a BS month …" (title "Effective date is mid-month") | Salary Revision validate | Section 06 |
| Payroll Inputs Log lines: "Dashain …: n people, total …", "Dashain: nothing new to pay (k left out)", "Leave encashment: …", "Not due: n people taken off …", "{n} advance instalments" | Payroll Entry runs | Informational |
| "These recoveries were more than the slip could pay … Collect the rest outside payroll" (Collect Outside Payroll) | Submit Salary Slips | Section 07 recovery cap |

---

### 8.12 Tests that act as specification

These are rolled-back integration tests. A re-implementation should pass equivalent scenarios.

**Special payout:**

- A Dashain payout slip pays only the festival component at the full basic (full year of service), plus income-tax rows only. Its Additional Salary carries Payout = Dashain Allowance and disabled = 1.
- The payout tax equals slab(year + basic) − slab(year) computed on the month's regular slip. Net = basic − tax.
- The payout slip has its own journal, whose debits are all Dashain expense accounts.
- A payout slip does not count as the month being paid for attendance.
- Salary and payout slips side by side tax the year once: the next month's previous taxable = regular taxable + payout, previous tax = both taxes, and the next month's tax equals the first month's (within 1).
- The salary statement shows one kind per filter value.
- Order does not matter. Making the payout after the salary gives the same payout tax, and Get Employees on the payout entry still finds a person already paid the month's salary.
- A second slip of the same kind (salary or payout) for the same person and month is refused.
- A salary entry with the old Dashain tick: the tick is cleared, no festival component appears on the slip, and no Payroll Adjustment is made.
- An encashment payout entry where nobody has anything to encash is refused on submit.
- A leaver's encashment is paid on its own slip with only the Leave Encashment component. Gross = the sum of the encashments, they turn Paid, and their Additional Salary is tagged. The final salary slip then pays the month without the encashment.

**Festival allowance:**

- Factor: joined long ago → 1; joined exactly one year before → (365, 365, 1); a day short → 364/365; half-year → 183/365; on or after the cut-off → 0; leap year → 366 days.
- Amount: a factor above 1 is clamped to the basic; a negative factor gives 0; 0.5 gives half; proration off with factor 0.25 gives the full basic.
- Rows: full year = basic, with factor 1. A half-year joiner gets 183 days. A joiner after the cut-off is left out. A leaver before the cut-off is excluded by default; included, they are prorated to the relieving date (173 days). Minimum service 90 excludes a joiner of 40 days.
- Run: re-running returns the same adjustment and count, and only one adjustment exists per entry. A hand edit above the basic is refused. After submit, each row has one submitted Additional Salary. A third run makes nothing and lists everyone as "already paid".
- A wrong month (Kartik entry vs Ashwin pay month) is refused.
- The Dashain Additional Salary has full tax = 1 and Payout = Dashain Allowance, and stays off the salary slip, leaving that slip's tax unchanged.

**Advances** (from the recoveries test):

- A month already paid is left alone.
- A leaver repays the whole advance.
- A staying employee repays one instalment.
- The recovery is cut to what the slip can bear.
- Leave recovery gives way before the advance.

---

### Re-implementation checklist for this area

1. **Components first.** Create or configure:
   - Dashain Allowance (Earning, taxable, not prorated, allowance kind Yearly);
   - Leave Encashment (same flags);
   - Salary Arrears (Earning, taxable, not prorated, round to integer, abbr ARR);
   - Salary Advance (Deduction, not prorated, remove if zero, not tax-exempt, account = company's employee advance account or 148003 Staff Advance);
   - optionally Dashain Bonus as a plain Yearly earning.

   Copy Basic's per-company account rows (O/O, S/D, F/P) onto Dashain Allowance and Leave Encashment.
2. **Festival fields on Salary Component** (8.2.5), with the Dashain Allowance defaults written only if not yet ticked.
3. **Payout Select field** on Payroll Entry, Salary Slip (read-only) and Additional Salary (read-only), with the same options (8.2.1–8.2.4).
4. **Yearly Payments section on Payroll Entry** (8.2.2), with the visibility, read-only and mandatory expressions tied to Payout, the festival-component filter, and the read-only Dashain Payroll Adjustment link and Payroll Inputs Log.
5. **Additional Salary validate hook** (after the encashment marker): tag festival-component earnings and encashment earnings with their payout, set `disabled = 1`, refuse recurring. Add the encashment back-link on submit (section 05).
6. **Payroll Entry overrides:**
   - payout check on validate (force attendance off, set the ticks, validate component and pay month; clear the old Dashain tick on salary entries with a notice);
   - kind-aware Get Employees;
   - kind-aware duplicate-slip check;
   - Create Salary Slips = ready check → payout inputs → drop not-due → HRMS;
   - Submit Salary Slips = ready check → inputs again → refresh drafts → (no cap for payouts) → HRMS.
7. **Payroll Inputs Log** appender with the line format of 8.3.4.
8. **Salary Slip hooks:** `before_validate` copies Payout from the Payroll Entry (drafts only). The first `validate` hook builds the payout slip exactly as 8.3.6 describes, with the tax of 8.3.7 including other same-month payout slips, the retirement excess and the women's rebate. Make the fixed-allowance hook, the tax-relief hook and the daily breakdown skip (or empty for) payout slips.
9. **"Regular slips only" filter** in every paid-month check across attendance, shifts, holidays, leave, tax history and arrears (8.1). Add the Payout filter to the salary statement report.
10. **Festival engine:** service factor, amount, monthly basic (daily-wage × BS month days), the row computation with the eight left-out reasons in order, the already-paid lookup by Payroll Period, and the adjustment builder (rebuild own draft, refuse another entry's draft in the year, delete an emptied draft). The payout run submits the adjustment and stores the link.
11. **Payroll Adjustment** support for festival rows: the source, cut-off and Payroll Entry header fields; the computed row fields; the 100 % cap validation; full tax for earnings; draft-slip refresh on submit and cancel.
12. **Do not build the Dashain Bonus doctype.** Include the clean-up rule only if migrating a site that has it.
13. **Salary Revision arrears:** the monthly increase, `paid_share` (30-day base aware), the attendance-allowance part, the Salary Arrears Additional Salary with full tax on Arrears Paid In, and cancel undoing arrears, assignments and structure rates (8.7).
14. **Employee Advance:** the two fields and the default; the instalment posting rules (8.8.4) inside the monthly payroll inputs (section 07); relying on HRMS for the balance and status; the JV Type / Document No. filler for HRMS-written journals referencing advances; Receivable-type advance accounts.
15. **Year rollover:** the slab lookup (latest effective ≤ date), the refusal when the new slab is not effective from the year start, and per-employee copy of the latest pre-year assignment with Initial Basic, SSF Applicable and allowance rows (blank From Date) onto the new slab. Skip people already assigned from the year start. Call it from the yearly setup (section 01). Reuse the slab lookup in Salary Revision.
16. **Verify with the scenarios in 8.12**, especially "salary and payout side by side tax the year once" and "order does not change the payout tax".
