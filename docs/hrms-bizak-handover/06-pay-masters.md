## 06. Pay masters

This section covers the setup records that every salary slip reads: the global payroll settings, salary components and their rule fields, salary structures and their Allowance Rates list, the Salary Structure Assignment (the person's pay) and its Allowances table, the two bulk tools that make assignments (Salary Revision and Salary Assignment Upload), the 30-day pay base, income tax slabs, tax reliefs and exemptions, and the GL account setup for payroll.

What happens to these records during a monthly run (Prepare Payroll Inputs, the attendance engine, the slip's validate chain, the accrual journal) is in section 07. Festival allowance, leave encashment payouts, arrears payment timing and year rollover are in section 08. Employee master fields that are not pay-specific (Overtime Eligible, Replacement Leave tick, Department, shift) are in section 01.

Throughout, "standard HRMS" means behaviour of stock Frappe HRMS 15.x that we rely on unchanged. "Ours" means this app's customisation. "rdp_common_app" means our shared Nepal app (BS salary slip class, Nepal HRMS Settings).

---

### 6.1 The model in one paragraph

Standard HRMS calculates a slip from a **Salary Structure** (formula rows) applied to a **Salary Structure Assignment** (the employee's `base`), plus any submitted **Additional Salary**, and taxes it with the **Income Tax Slab** named on the assignment, projected over the **Payroll Period**. We keep that engine and change how allowances work:

1. **Salary Component** says what an allowance *is* and how it is counted (its **Allowance Kind**) and which three GL accounts it posts to per company (O/O, S/D, F/P). It holds **no rate**.
2. **Salary Structure → Allowance Rates** (child table **Structure Allowance Rate**) lists the **usual** rate of each allowance for people on that structure (for example tea 235 a day, gas 1,690 a month, HRA 25 %). It decides nobody's pay. It is used to (a) prefill a new assignment's Allowances table when the structure is picked, (b) fill a row's rate when an allowance is picked, (c) fill a blank rate on save, and (d) be raised by a Salary Revision ("Raise Rate"). **Payroll never reads it.**
3. **Salary Structure Assignment → Allowances** (child table **Assignment Allowance**) lists the allowances **this person** gets and at what rate. **No row means not paid.** Payroll reads only this table.

The structure's own Earnings and Deductions keep only formula lines: Basic, SSF Addition, SSF and Income Tax (and optionally an old Late Fine "tag" row, no longer needed). An allowance is refused in Earnings/Deductions.

A person's pay is one **dated** record. Any change (raise, new allowance, allowance stopped) is a **new** assignment from the first day of a BS month; the old assignment stays as the record of what was paid. Pay was deliberately moved off the Employee record because (client reason) a new allowance used to need a new Employee field plus a new structure, and "anyone who could edit an employee saw their pay".

Why the three layers (client reason): every company in the group pays its own mix of allowances, nearly every person has their own mix (27 different combinations across 195 people in October 2026), and the chart of accounts splits every staff cost three ways.

---

### 6.2 Global settings

#### 6.2.1 Payroll Settings (standard HRMS single doctype) — values we depend on

No custom fields are added to Payroll Settings. We set or rely on these standard fields:

| Field (label / fieldname) | HRMS default | Our value | Set by | What it changes / why |
|---|---|---|---|---|
| Payroll Based On / `payroll_based_on` | Leave | **Attendance** | Install patch (forced) | With "Leave", only an approved Leave Application cuts pay, so the "more than 2 h late = half day" rule and "absent is absent" cost nothing. Client example from the patch: one employee with 22 half days and 2 absences in one month was paid 31 of 31 days under "Leave"; under "Attendance" he is paid 18. Approved leave is still paid because HRMS marks those days On Leave, not Absent. Trade-off accepted: a missing punch is a pay cut until repaired (self-heal job / Attendance Fix, section 02). |
| Fraction of Daily Salary for Half Day / `daily_wages_fraction_for_half_day` | 0.5 | **0.5** | Same patch (pinned) | A half-absent day costs half a day. |
| Include Holidays in Total no. of Working Days / `include_holidays_in_total_working_days` | 0 | **1** on the live site | **Desk only — no code sets it** | Holidays are paid days. (The BS slip class replaces total working days with the BS month length anyway — section 07.) A re-implementation should set it to 1 explicitly. |
| Consider Unmarked Attendance As / `consider_unmarked_attendance_as` | blank | **Present** on the live site | **Desk only** | A day with no Attendance row is paid; only marked Absent / half-absent days cut pay. Our "missing attendance" warning on Payroll Entry (section 07) treats a blank as Absent. Changing it to Absent would cut most of a month where attendance rows are missing. |
| Consider Marked Attendance on Holidays / `consider_marked_attendance_on_holidays` | 0 | 0 | default | An Absent row on a holiday is not deducted. |
| Process Payroll Accounting Entry based on Employee / `process_payroll_accounting_entry_based_on_employee` | 0 | 0 | default | Payable side of the accrual journal is one line. |
| Email Template / `email_template` | blank | **"Salary Slip (BS)"** | Install patch, **only if blank** | The BS payslip email (subject "Salary Slip — {BS month} · {company}", body names the BS month and the BS start/end dates). Template itself is section 09. |

Gotcha to reproduce faithfully: two of the values that shape pay (`include_holidays_in_total_working_days`, `consider_unmarked_attendance_as`) exist only as site data. Rebuild them explicitly.

#### 6.2.2 Nepal HRMS Settings (rdp_common_app single doctype)

Lives in **rdp_common_app** (module "Nepal HRMS Common"). Single doctype; permission: System Manager (read, write, create, print, email, share). Section "Payroll Engine".

| Label | Fieldname | Type | Default | Description / effect |
|---|---|---|---|---|
| Enable BS Month Payroll Engine | `process_payroll_in_nepali_month` | Check | 0 | When on, salary slips use BS month boundaries for start/end date and total working days; proration denominator = BS month days (29–32); the income tax period factor = remaining BS months of the fiscal year. Off = stock AD-month HRMS. **Live value: 1.** Turned on automatically by the yearly HR setup (section 01) if found off. |
| Restrict to Nepal Companies Only | `restrict_to_nepal_companies` | Check | 1 | When on, the BS engine applies only to companies whose `country` = Nepal. All seven companies are Nepal. |
| Days per Month for Pay | `pay_days_per_month` | Int, non-negative | 0 | **The 30-day pay base** (see 6.3). 0 = divide by the BS month's own length (29–32). 30 = one day is always monthly ÷ 30. **Live value: 30** (set by install patch if blank). |
| (column break) | | | | |
| (note) | `payroll_section_note` | HTML | | Info box listing what the BS engine replaces: start/end date → BS boundaries; total_working_days → BS month days; proration denominator → BS month days; TDS period factor → remaining BS months. "Zero impact when off." |

Helper rules (rdp_common_app):

- **BS engine enabled for a company** = `process_payroll_in_nepali_month` is on AND (restrict is off OR the company's country is Nepal). If the doctype is not installed, defaults are engine off, restrict on, pay days 0.
- **Pay days per month** = integer value of `pay_days_per_month`, or 0.
- **Paid share of a month** (used to re-price already-paid slips, e.g. arrears): given a slip's total working days *T* and payment days *P*: if *T* is 0 → 1.0; if a fixed month *F* is set → max(1 − max(T − P, 0) ÷ F, 0); otherwise P ÷ T.

The Nepal BS Period doctype (rdp_common_app) is covered in section 01.

---

### 6.3 The 30-day pay base (our customisation, rdp_common_app + this app)

**Client rule (2026-11-25):** one day's pay is always the monthly amount ÷ 30, in every BS month, for an absent day, a half day, an overtime hour and a late minute alike — the way the client's Excel sheets priced it (Basic / 30 / 8). Previously the slip divided by the BS month length, so the same absent day cost 30,000 ÷ 29 = 1,034.48 in Poush and 30,000 ÷ 32 = 937.50 in Ashadh.

**Setting:** Nepal HRMS Settings → Days per Month for Pay = 30. Install patch sets 30 only if blank/0 (a value HR already set is left alone). Submitted slips are not touched; drafts follow on their next save.

**Every reader of the setting:**

| Reader | Rule |
|---|---|
| Salary slip proration (BS slip class in rdp_common_app, method that computes an amount "based on payment days") | Only when the BS engine is on for the company. First sets total working days to the BS month length. Then, if pay days per month *F* > 0 and total days > 0: unpaid = max(total working days − payment days, 0); it computes the row as if total working days = *F* and payment days = max(*F* − unpaid, 0), then calls the standard HRMS proration. Afterwards the slip's real total working days and payment days are restored (reports read them). So a month with nothing unpaid is paid in full even if it has 32 days; more unpaid days than 30 pays 0. |
| Hourly basic for overtime and late fine (section 07) | days = the component's "Rate: Days per Month" if set, else pay days per month (30), else the BS month's actual days. hours = component's "Rate: Hours per Day" or 8. Hourly basic = assignment `base` ÷ days ÷ hours. |
| Leave encashment per-day rate (section 08) | divisor = Leave Type "Encashment Days per Month" if set, else pay days per month (30), else BS month days. |
| Salary Revision arrears (6.9) | each paid month's share uses the "paid share" helper above. |

**Worked examples (Basic 30,000, F = 30, one day = 1,000):**

| BS month length | Unpaid days | Basic paid |
|---|---|---|
| 29, 30, 31 or 32 | 0 | 30,000.00 |
| any | 1 (absent) | 29,000.00 |
| any | 0.5 (half day) | 29,500.00 |
| any | 1.5 | 28,500.00 |
| any | 31 | 0.00 (never below zero) |

Overtime hour: 30,000 ÷ 30 ÷ 8 × 1.5 = **187.50** in a 29-day and a 32-day month alike. A component with its own "Rate: Days per Month" = 26 still wins: 30,000 ÷ 26 ÷ 8 = 144.23 per hour before multiplier.

Arrears share: 32-day month, 27 payment days → 1 − 5/30 = 25/30; 29-day month, 24 payment days → also 25/30.

Note on docs: the earlier "user decision 2026-10-12" put overtime on the BS month's actual days; that is superseded by the 30-day setting, which the hourly-basic rule reads before the BS month length.

---

### 6.4 Salary Component (standard doctype, heavily customised)

#### 6.4.1 Standard fields we rely on

`salary_component` (name = ID), `salary_component_abbr` (unique; HRMS auto-makes it from initials if blank and appends a number if taken), `type` (Earning/Deduction), `depends_on_payment_days` (HRMS default 1), `is_tax_applicable` (default 1), `exempted_from_income_tax`, `variable_based_on_taxable_salary`, `is_income_tax_component`, `round_to_the_nearest_integer` (default 0), `remove_if_zero_valued` (default 1), `statistical_component`, `do_not_include_in_total`, `disabled`, `accounts` (child Salary Component Account), and the stock condition/amount/formula fields (we leave these blank on the component; formulas live on the structure).

Operational rule from our docs (keep): do not use HRMS's "Update Salary Structures → Sync Condition / Sync Formula" buttons; they overwrite rows in every structure including submitted ones.

#### 6.4.2 Custom fields on Salary Component (final state)

All created by install patches (not fixtures). The whole block sits on the **first tab (Overview)**, after the standard `disabled` tick and before the Accounts table, **not collapsed** (moved there 2026-10-29 because HR could not find the fields at the bottom of the Condition & Formula tab). Every field below hangs off the Allowance section in a chain, so moving the section moves the block.

**Allowance section**

| Label | Fieldname | Type / options | Default | Display rules | Notes |
|---|---|---|---|---|---|
| Allowance | `custom_allowance_section` | Section Break | | after `disabled`, not collapsible | |
| Is Allowance | `custom_is_allowance` | Check | 0 | in standard filter | Paid from the assignment's Allowances table; refused in a structure's Earnings/Deductions. |
| Allowance Kind | `custom_allowance_kind` | Select: (blank), Monthly, % of Initial Basic, Per Day Present, Per Meal, Per Overtime Hour, Entered by Hand, Yearly | | depends on Is Allowance; mandatory when Is Allowance; in list view; in standard filter | Description: "How the allowance is counted. Monthly, % of Initial Basic: a fixed amount each month. Per Day Present, Per Meal, Per Overtime Hour: counted from attendance each month (Prepare Payroll Inputs). Entered by Hand: typed as Additional Salary. Yearly: its own button. The rate is on the salary structure (usual) and the assignment (the person's)." |

**Festival Allowance section** (shown only when Allowance Kind = Yearly; rules are read by the Dashain payout — full behaviour in section 08)

| Label | Fieldname | Type / options | Display | Description |
|---|---|---|---|---|
| Festival Allowance | `custom_festival_section` | Section Break | depends on kind = Yearly; not collapsible | |
| Festival Allowance | `custom_is_festival_allowance` | Check | | "Paid by the Payroll Entry's Dashain Allowance button: one month's basic × service factor (full year = 100 %)" |
| Pay Month | `custom_festival_pay_month` | Select: the 12 BS month options of Payroll Entry's BS month field ("01 - Shrawan" … "12 - Ashadh" style) | depends on Festival tick | "The BS month whose Payroll Entry pays it. Blank: any month" |
| Minimum Service Days | `custom_festival_min_service_days` | Int | depends on Festival tick | "Days from joining to the cut-off below which nothing is paid. 0: none" |
| (column break) | `custom_festival_cb` | Column Break | | |
| Prorate for Under a Year | `custom_festival_prorate` | Check | depends on Festival tick | "On: under a year's service is paid service days ÷ days in the year. Off: any service pays one month" |
| Include Daily-Wage Staff | `custom_festival_include_daily_wage` | Check | depends on Festival tick | "A day's wage × the BS month's days counts as their month" |
| Include Staff Leaving Before the Cut-off | `custom_festival_include_leavers` | Check | depends on Festival tick | |

**Attendance-Driven Rule section** (read by the attendance engine, section 07)

Abbreviations in the "Shown when" column: D = `custom_is_attendance_driven` is ticked; C = `custom_condition_type`; AO = "Authorised Overtime"; LT = "Late Time"; ME = "Meal Entitlement"; WSH = "Worked on Special Holiday"; HB = Rate Basis is "Hourly Basic × Multiplier".

| Label | Fieldname | Type / options | Default | Shown when | Description / meaning |
|---|---|---|---|---|---|
| Attendance-Driven Rule | `custom_attendance_rule_section` | Section Break (collapsible) | | always | sits after the allowance block |
| Is Attendance Driven | `custom_is_attendance_driven` | Check | 0 | always | "Set automatically for a Per Day / Per Meal / Per Hour allowance." Ticked by hand only for non-allowance attendance components (Late Fine, Special Holiday Allowance). Priced by Prepare Payroll Inputs, posted as Additional Salary. |
| Condition Type | `custom_condition_type` | Select: (blank), Status = Present, Status = Half Day, Worked on Holiday, Meal Entitlement, Early Entry Before, Late Stay After, Late Arrival After, Authorised Overtime, Late Time, Worked on Special Holiday | | D; mandatory when D | The daily rule that yields the quantity. Used by our components: Status = Present (tea), Meal Entitlement (meal), Authorised Overtime (OT), Late Time (late fine), Worked on Special Holiday. The others are older rules our components do not use. |
| Special Holiday Rate | `custom_special_holiday_rate` | Currency | | C = WSH; mandatory when C = WSH | "Paid per special holiday worked, to everyone who comes in, on top of overtime". The only allowance whose rate lives on the component (one group-wide amount; client 2026-11-25). |
| (column break) | `custom_attendance_rule_col_break` | Column Break | | | |
| Time Offset (Hours) | `custom_time_offset_hours` | Float | | C in Early Entry Before, Late Stay After, Late Arrival After, Meal Entitlement | "Meal: called this many hours early, or kept this many hours late, on an authorised overtime day earns one meal each. Early Entry / Late Stay / Late Arrival: the hours from shift start or end." Meal = 1.5. Blank/0 on Meal means no working-day meal is ever earned. |
| Unit | `custom_unit` | Select: Per Day, Per Hour, Flat per Period | Per Day | D and C not in AO, LT, ME, WSH | Per Day = 1 per matching day; Per Hour = hours that day; Flat per Period = 1 for the month if any day matched. |
| A Half Day Counts As | `custom_half_day_counts` | Select: Full Day, Half Day, Not At All | Full Day | D and C = Status = Present | "For per-day allowances: what someone who worked half a day earns." Client 2026-09-21: "if a person comes then they are eligible" — tea for a half day is a full day (the engine had paid 117.50 instead of 235). Patch backfilled every blank to Full Day. |
| Pay on Holiday | `custom_pay_on_holiday` | Select: Pay, Do Not Pay | Pay | C = Status = Present or Status = Half Day | "A holiday someone works is a Present day. NGI's sheet pays tea on working days only." Blank reads as Pay. Patch seeded Pay on existing components so no amount moved. |
| Attendance Month | `custom_attendance_month` | Select: Same as Salary, Previous Month | Same as Salary | D | "Which BS month's attendance this month's salary counts." |
| Only OT-Eligible Staff | `custom_ot_eligible_only` | Check | 0 | D and C not in AO, LT, WSH | "Pay only employees with OT Eligible ticked (policy 2.2: overtime and meals)." Overtime is always OT-eligible-only and the late fine and special holiday never are, regardless of this tick. |
| Rate Basis | `custom_rate_basis` | Select: Fixed Rate, Hourly Basic × Multiplier | Fixed Rate | D and C not in AO, LT, WSH | "Hourly Basic is the employee's basic over the days and hours set below". Fixed Rate = the Rate on the person's assignment row. Placed right after Only OT-Eligible Staff. |
| Multiplier | `custom_rate_multiplier` | Float | 1 | D and (C = LT, or (C ≠ AO and HB)) | "1.5 for overtime, 1 for the late fine". Hidden for overtime because overtime's 1.5 is fixed in code. |
| Rate: Days per Month | `custom_rate_days_per_month` | Float | blank | D and (C in AO, LT, or HB) | "Days a month's basic is spread over for the hourly wage. Blank: the actual days of the BS month (29–32) … Type 30 to use a flat 30-day month." (Description text is now stale: since the 30-day setting, blank means Days per Month for Pay = 30 first, then the BS month — see 6.3.) |
| Rate: Hours per Day | `custom_rate_hours_per_day` | Float | blank | same as above | "Hours in a working day. Blank: 8." |
| Max Meals per Day | `custom_max_per_day` | Int | | C = ME | "Cap on meals earned in one day. 0: no cap." Meal = 2. |
| Summary Group | `custom_summary_group` | Data | | D | "Components sharing this label are summed into a single column in Monthly Attendance Summary BS. Leave blank to give this component its own column." Report grouping only; no pay effect. |

Known layout quirk (reproduce or fix deliberately): Max Meals per Day and Summary Group were anchored after fields that were later deleted, so Frappe renders them at the very end of the form (on the last tab, after Flexible Benefits). They still work.

Each rule field is shown only for the conditions whose code reads it, and the code ignores a hidden field the same way, so a value left behind cannot change pay (client reason: HR saw settings that changed nothing and thought a hidden rule was a forgotten tick).

**Custom fields on the Accounts child (Salary Component Account)**

| Label | Fieldname | Type | Notes |
|---|---|---|---|
| Admin & Accounts (O/O) | `account` (standard) | Link Account | Relabelled by a property setter (label only). |
| Marketing (S/D) | `custom_account_marketing` | Link Account | after `account`; in list view |
| Plant (F/P) | `custom_account_plant` | Link Account | after S/D; in list view |

#### 6.4.3 Allowance kinds

| Kind | Rate lives on | Unit shown on rate rows | How it reaches the slip | Prorated | Tax treatment |
|---|---|---|---|---|---|
| **Monthly** | Assignment row (rupees/month) | "per month" | Added straight onto the slip from the assignment by a slip validate hook (section 07) | Yes, if the component has Depends on Payment Days | Projected over the remaining year like Basic |
| **% of Initial Basic** | Assignment row (a percent, e.g. 25) | "% of initial basic" | Same; amount = assignment's Initial Basic × Rate ÷ 100 | Yes | Projected |
| **Per Day Present** | Assignment row (rupees/day) | "per day present" | Counted from attendance by Prepare Payroll Inputs → Additional Salary | No (forced off) | Full tax in the month paid |
| **Per Meal** | Assignment row (rupees/meal) | "per meal" | Same | No | Full tax in the month paid |
| **Per Overtime Hour** | Nowhere (computed from basic) | "from basic × 1.5" | Same | No | Full tax in the month paid |
| **Entered by Hand** | Nowhere | — | Typed as Additional Salary or a Payroll Adjustment row | Only if Depends on Payment Days is on (should be off) | Full tax in month |
| **Yearly** | Nowhere | — | Own payout run (Dashain, Leave Encashment — section 08) | No | Special payout tax method (section 08) |

Constants: "fixed kinds" = Monthly, % of Initial Basic. "Attendance kinds" and the condition each sets: Per Day Present → Status = Present; Per Meal → Meal Entitlement; Per Overtime Hour → Authorised Overtime. "Not on assignment" kinds = Entered by Hand, Yearly (never on an assignment row nor in a structure's rate list; the pickers hide them).

**Unit text rule** (fills the read-only Unit column on every rate table): if the component's condition is Authorised Overtime, the multiplier is taken as 1.5; if the rate is "computed" (see next), unit = "from basic × {multiplier, blank = 1}"; otherwise the kind's unit text from the table above (blank for Entered by Hand / Yearly).

**"Rate is computed" rule:** a component's rate is computed from the person's basic (so rate rows carry 0) when its Rate Basis is "Hourly Basic × Multiplier" **or** its condition is Authorised Overtime or Late Time.

#### 6.4.4 Behaviour: Salary Component validate (ours)

Trigger: **Salary Component → validate** (after HRMS's own validate, which fixes the abbreviation). Steps in order:

1. **Accounts check.** For every Accounts row and each of its three account fields (O/O `account`, S/D, F/P) that is filled: the account's company must equal the row's company, else throw "Accounts row {n}: {account} is not an account of {company}" (or "(no company)"); the account must not be a group, else throw "Accounts row {n}: {account} is a group account; pick a ledger account".
2. **Kind drives the attendance flags.**
   - If Is Allowance is ticked: Allowance Kind must be set, else throw "Choose the Allowance Kind". If the kind is an attendance kind: force Is Attendance Driven = 1 and Condition Type = the kind's condition; for Per Overtime Hour also force Unit = Per Hour. Any other kind: force Is Attendance Driven = 0.
   - If Is Allowance is not ticked: clear Allowance Kind.
3. **Attendance-driven component normalisation.** If Is Attendance Driven: force Depends on Payment Days = 0 and Remove if Zero Valued = 1 (reason: counted on the days worked, so not cut again for absences; paid only through Additional Salary, so a 0 must not print on the slip).
4. **Type / tax check by condition** (only for attendance-driven components). Required Type: Authorised Overtime → Earning; Late Time → Deduction; Worked on Special Holiday → Earning. Wrong Type → throw (title "Wrong Type") "{component} is paid for {condition}, so its Type must be {expected}, not {actual}. As {actual} it would go on the wrong side of the slip." Reason: HRMS files a component's Additional Salary under the component's Type; an "Overtime" created by hand as a Deduction on a test site took every OT hour off the pay. For the same three conditions, Exempted from Income Tax ticked → throw (title "Not Tax-Exempt") "{component} is paid for {condition}, so it cannot be Exempted from Income Tax. Untick it." Reason: overtime is pay and a fine is pay withheld; on a deduction the tick lowers taxable pay, and the tax-relief code counts every exempt deduction as a retirement contribution. A data patch also unticked the exemption on existing Late Time and Authorised Overtime components.

Consequences HR sees: you cannot hand-set a Per Meal allowance to a non-meal condition (save resets it); changing a kind from Monthly to Per Day Present moves it from the slip hook to Prepare Payroll Inputs and switches proration off.

#### 6.4.5 Form script: Salary Component (ours)

On form setup, for each of the three account columns of the Accounts table, the link picker is filtered to: `company` = the row's company, `is_group` = 0, and for an Earning also `root_type` = Expense (deductions stay open: they post to liabilities, staff advance, or back to the expense). If the row has no company yet, picking an account throws "Select the Company on row {n} first". (HRMS filtered only the stock account column; the two section columns listed all seven companies' accounts.)

#### 6.4.6 Every salary component we create or configure

Legend: **Kind** = Allowance Kind (blank = not an allowance). **PD** = Depends on Payment Days. **Tax** = Is Tax Applicable (earnings) / Exempted from Income Tax (deductions). **RZ** = Remove if Zero Valued (HRMS default 1 unless stated). **Round** = Round to the Nearest Integer. "Onboarding" = the company-onboarding routine (6.12), which creates missing components and on every run resets **only** PD on existing ones to the value below.

| # | Component | Abbr | Type | Kind | PD | Tax flags | Other flags / rule fields | Structure formula / where the amount comes from | Created by |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **Basic** | **B** (must be B — SSF formulas read `B`) | Earning | — | 1 | taxable | Round 0 | Structure Earnings: `base` (amount based on formula, PD on) | Onboarding |
| 2 | **SSF Addition** | SSFA | Earning | — | **0** | taxable | | Structure Earnings: `B * 0.20 if custom_ssf_applicable else 0`, PD off (B is already prorated; HRMS refuses double proration). Employer's 20 % shown as an earning. | Onboarding |
| 3 | **Dearness Allowance** | DA | Earning | Monthly | 1 | taxable | Name is fixed (Salary Revision reads it by name) | Assignment row rate (per person; structure lists 0) | Onboarding |
| 4 | **Other Allowance** | OA | Earning | Monthly | 1 | taxable | | Assignment row (per person) | Onboarding |
| 5 | **Fixed Allowance** | FA | Earning | Monthly | 1 | taxable | | Assignment row (per person; NGG/NGK) | Onboarding |
| 6 | **Fuel Allowance** | FUEL | Earning | Monthly | 1 | taxable | | Assignment row (per person) | Onboarding |
| 7 | **Maintenance Allowance** | MNT | Earning | Monthly | 1 | taxable | | Assignment row (per person; NGK) | Onboarding |
| 8 | **House Rent Allowance** | HRA | Earning | % of Initial Basic | 1 | taxable | | Assignment row rate is a % (NGI 25, NGN 27) × assignment Initial Basic | Onboarding |
| 9 | **Gas Allowance** | GAS | Earning | Monthly | 1 | taxable | | Assignment row (usual NGI 1,690, NGN 1,690.27) | Onboarding |
| 10 | **Education Allowance** | EDU | Earning | Monthly | 1 | taxable | | Assignment row (usual NGI 2,780, NGN 1,250) | Onboarding |
| 11 | **Load/Unload Allowance** | LU | Earning | Entered by Hand | **1** (onboarding sets it; known issue — see below) | taxable | | Typed per month on a Payroll Adjustment row (section 07/08) | Onboarding |
| 12 | **Dashain Bonus** | DB | Earning | Yearly | 0 | taxable | Old component, not used by the Dashain payout; to be disabled | — | Onboarding |
| 13 | **Salary Arrears** | ARR | Earning | — | 0 | taxable | Round **1** when made by Salary Revision; Round 0 when made by onboarding (whichever runs first) | Additional Salary from Salary Revision (6.9) | Onboarding, or auto-created by the first Salary Revision with arrears (**without any Accounts rows**) |
| 14 | **Tea & Conveyance** | TEA | Earning | Per Day Present | 0 (forced) | taxable | Attendance driven; Condition Status = Present; Unit Per Day; A Half Day Counts As = Full Day; **Pay on Holiday = Do Not Pay** (as created by onboarding); Summary Group "Tea"; RZ forced 1 | Days counted × assignment row rate (NGI 235 old staff / 40 new staff; NGN 265) | Onboarding |
| 15 | **Meal** | MEAL | Earning | Per Meal | 0 (forced) | taxable | Attendance driven; Condition Meal Entitlement; Unit Per Day (ignored); Time Offset 1.5; Max Meals per Day 2; Only OT-Eligible Staff 1; Summary Group "Meal" | Meals counted × row rate (NGI/NGN 75, NGG 100) | Onboarding (an earlier patch also re-pointed an existing "Meal" to Meal Entitlement, offset 1.5, and later ticked OT-eligible only) |
| 16 | **Overtime** | OT | Earning (enforced) | Per Overtime Hour | 0 (forced) | taxable; never exempt (enforced) | Attendance driven; Authorised Overtime; Unit Per Hour (forced); Rate Basis Hourly Basic × Multiplier; Multiplier 1.5 (code uses fixed 1.5 regardless); Only OT-Eligible 1; Summary Group "Overtime"; Rate Days/Hours blank | Authorised hours × hourly basic × 1.5 (section 07). Paid to every OT-eligible employee; an assignment row is **not** required (rate always 0) | Onboarding; an earlier patch also configured an existing "Overtime" |
| 17 | **SSF** | SSF | Deduction | — | **0** | **Exempted from Income Tax = 1** | | Structure Deductions: `B * 0.31 if custom_ssf_applicable else 0`, PD off. 31 % = 20 % employer + 11 % employee, all deducted as one line | Onboarding (exempt flag also forced by the income tax install patch) |
| 18 | **Income Tax** | **TAX** (onboarding) — the live site has **IT** | Deduction | — | 0 | Variable Based On Taxable Salary = 1; Is Income Tax Component on site | Round 1; no formula/amount (forced by income tax patch) | Structure Deductions row with no formula; amount from the slab (6.10) | Onboarding creates it if missing; income tax install patch fixes flags on an existing "Income Tax" |
| 19 | **Late Fine** | LF | Deduction (enforced) | — (not an allowance) | 0 (forced) | never exempt (enforced) | Attendance driven (ticked by hand); Late Time; Unit Per Hour; Rate Basis Hourly Basic × Multiplier; Multiplier 1; Summary Group "Late Fine" | Late minutes × hourly basic ÷ 60 (section 07). Applies to every employee not ticked Late Fine Exempt; no structure row needed (an old row is allowed; its formula is blanked on save) | Onboarding; an earlier patch also configured an existing "Late Fine" |
| 20 | **Salary Advance** | ADV (if taken, ADV2, ADV3…) | Deduction | — | 0 | not exempt | RZ 1; attendance driven 0. Name fixed (advance recovery posts on it) | Instalment Additional Salary from advance recovery (section 08). Accounts: per company, the Company's Default Employee Advance Account, else "148003 - Staff Advance - {abbr}" (O/O only; S/D, F/P blank) | Install patch (also onboarding) |
| 21 | **Leave Recovery** | LR | Deduction | — | 0 | not exempt | RZ 1; description "Leave taken beyond what was earned, deducted when a year or employment ends." Name fixed | Leave recovery on a settlement slip (section 05/08). Accounts copied (all three columns) from Leave Encashment's rows | Install patch (created with validation skipped) |
| 22 | **Special Holiday Allowance** | SHA | Earning (enforced) | — (not an allowance) | 0 | taxable | RZ 1; attendance driven; Condition Worked on Special Holiday; Unit Per Day; Rate Basis Fixed Rate; **Special Holiday Rate = 200** (set only if blank); Summary Group "Special Holiday" | Special holiday days worked × 200, for everyone (on top of OT/replacement leave) — section 04/07. Accounts copied from Basic for each company lacking a row | Install patch |
| 23 | **Dashain Allowance** | not set by code (live site uses e.g. DSA; DA is taken by Dearness) | Earning | Yearly | 0 | taxable | Festival Allowance 1, Pay Month "06 - Ashwin", Minimum Service Days 0, Prorate 1, Include Daily-Wage 0, Include Leavers 0 — defaults written **only if the Festival tick was not already on** | Festival payout (section 08). Accounts copied from Basic | **Not created by code** — configured only if a component of this exact name exists |
| 24 | **Leave Encashment** | not set by code (site: LE) | Earning | Yearly (if it existed when kinds were seeded) | 0 | taxable | | Leave encashment payout (section 08); named as Earning Component on encashable Leave Types | **Not created by code**; configured if it exists; accounts copied from Basic |
| 25 | **Daily Wage** | DW | Earning | — | 0 | taxable | Attendance driven, Status = Present, Per Day, Half Day counts Half Day; **disabled** | None — daily-wage labour is paid in cash outside payroll (decided 2026-10-08) | Install patch, then disabled by a later patch. Do not rebuild except as a disabled stub, if at all |
| — | SST | — | — | — | — | — | Disabled if it exists | SST is the slab's first band, not a component (6.10) | — |

Rules applied to the whole set:

- The income tax install patch set **Is Tax Applicable = 1 on every Earning** that existed at that time (a genuinely non-taxable reimbursement must untick it itself).
- Names the code finds by name (never rename): Income Tax (TAX_COMPONENT), Salary Advance, Leave Recovery, Salary Arrears, Dearness Allowance, Dashain Allowance (install configuration only), Leave Encashment (install), Special Holiday Allowance (install), Meal/Overtime/Late Fine (install configuration only).
- A structure row keeps its own copy of Is Tax Applicable / Exempted from Income Tax / Variable Based On Taxable Salary taken when the row was added; the slip copies the row, not the component. The income tax install patch re-synced those three flags from each component onto every existing structure row. Changing a formula component's tax flags later does not update existing structure rows.
- Site-only components seen on the live site (no code creates them): Transport Allowance and Mobile Recharge (recognised by name as Monthly when the kinds were first seeded), Arrear and Grade Amount (disabled), HRMS-shipped Professional Tax and Provident Fund (on no structure).

Known issues to reproduce or fix deliberately (from code + our docs):
- Onboarding creates Tea with Pay on Holiday = Do Not Pay. Our components guide says the company rule since 15 Oct 2026 is **Pay**; the earlier system reference said the live site was Do Not Pay. Unclear from the code which is current on the live site — the code default for new components is Pay, onboarding writes Do Not Pay.
- Onboarding sets Load/Unload Depends on Payment Days = 1 and resets it to 1 every run. An Additional Salary that does not overwrite the structure amount is then prorated: a typed 3,500 with 1.5 unpaid days pays 3,325. Our guide says it should be off.
- Onboarding gives Income Tax the abbreviation TAX; the live site has IT (made earlier). Onboarding only creates missing components, so no conflict on the live site.

---

### 6.5 Department → payroll section (ours)

Custom field on **Department**: Payroll Section / `custom_payroll_section`, Select: (blank), Admin & Accounts, Marketing, Plant; after `payroll_cost_center`; in list view; description "Which account of each Salary Component this department's pay posts to: Admin & Accounts (O/O), Marketing (S/D) or Plant (F/P)."

Seeding at install (non-group departments with no section; one already set is left alone, each assignment printed for HR to check): name contains "plant" → Plant; contains "sales" or "marketing" → Marketing; otherwise Admin & Accounts.

Mapping section → account column: Admin & Accounts → `account`; Marketing → `custom_account_marketing`; Plant → `custom_account_plant`.

Read rules (used by the accrual journal in section 07):
- Employee's section = Department's Payroll Section (cached per request); None if no department or blank.
- Account for (company, component, section) = the component's Accounts row for that company → the section's column; a blank S/D or F/P falls back to O/O; no row for the company → none (HRMS then throws its own "Please set account in Salary Component …").
- A component "has section accounts" for a company if its row has S/D or F/P filled. When it does, every employee paid it must have a section, otherwise the payroll journal is refused listing the employees (section 07).
- "Sibling account" helper: the S/D or F/P twin of an O/O account is found by swapping "O/O" in the account name for "S/D"/"F/P" (exact name first, then a "like" match within the same company among ledger accounts). The chart numbers the three apart (e.g. 547130 / 547131 / 547132 Meal Allowance).

Client reason: the chart keeps every staff cost three ways — 547101 O/O office, 547102 S/D sales & distribution, 547103 F/P filling plant — as NGI's monthly salary sheet charges departments.

---

### 6.6 Salary Structure (standard doctype, customised)

#### 6.6.1 Custom fields

| Label | Fieldname | Type | Placement / flags | Description |
|---|---|---|---|---|
| Allowance Rates | `custom_allowance_rates_section` | Section Break | after `deductions`; allow on submit | |
| Allowance Rates | `custom_allowance_rates` | Table → Structure Allowance Rate | allow on submit | "The usual rate of each allowance for people on this structure. Picking the allowance on a Salary Structure Assignment fills in this rate; who gets which allowance is each person's assignment. To raise a rate, make a Salary Revision (Raise Rate): it moves the people on it too." |
| Daily Wage | `custom_daily_wage` | Check | after `payroll_frequency` | "The assignment's base is one day's pay, paid for each day present". Retired for payroll pay (labour is paid in cash); still read by the festival allowance to turn a daily base into a month (base × BS month days) — section 08. |

#### 6.6.2 Child doctype: Structure Allowance Rate (ours)

Child table (istable), editable grid, module Avinash Group App.

| Label | Fieldname | Type | Options | Reqd | Flags | Description |
|---|---|---|---|---|---|---|
| Allowance | `allowance` | Link | Salary Component | yes | in list view (4 cols); allow on submit | |
| Rate | `rate` | Float | | | in list view (2 cols); allow on submit | "The usual rate in this structure, copied onto an assignment when the allowance is picked there. Blank when it differs for every person (Dearness). Change an existing rate with a Salary Revision, so the people already paid it move too." |
| Unit | `unit` | Data | | | read only; in list view (3 cols) | "From the allowance's kind: per month, per day present, per meal, % of initial basic, or worked out from basic." |

A rate of 0 means "per person, no usual rate" (dearness, other, fixed…). Overtime is listed only so it can be picked; its rate is always computed (0).

#### 6.6.3 The structures we build

One per paying company, named **"{ABBR} Staff 83/84"** (NGI, NGN, NGG, NGK). Submitted, `is_active` = Yes, Monthly, currency NPR, `payment_account` = the company's Default Payroll Payable Account. GLMI, GEPL and SGU have no structure and no active payroll staff.

Earnings / Deductions (identical in all four):

| Table | Component | Amount based on formula | Formula | Depends on Payment Days |
|---|---|---|---|---|
| Earnings | Basic | yes | `base` | yes |
| Earnings | SSF Addition | yes | `B * 0.20 if custom_ssf_applicable else 0` | no |
| Deductions | SSF | yes | `B * 0.31 if custom_ssf_applicable else 0` | no |
| Deductions | Late Fine | (tag, blank) | — | no |
| Deductions | Income Tax | no | (none; Variable Based On Taxable Salary = 1) | no |

Each row also copies Is Tax Applicable and Exempted from Income Tax from its component. `custom_ssf_applicable` in the formula comes from the assignment (standard HRMS puts the assignment's fields in formula scope; with no same-named field on Employee, nothing shadows them).

Allowance Rates as built from each company's Falgun 2082 salary sheet (company-wide rates first, then per-person allowances the sheet has a column for at 0, then Overtime at 0):

| Structure | Allowance Rates |
|---|---|
| NGI Staff 83/84 | Tea & Conveyance 235 · Meal 75 · Gas Allowance 1,690 · Education Allowance 2,780 · House Rent Allowance 25 · Dearness 0 · Other 0 · Fuel 0 · Overtime 0 |
| NGN Staff 83/84 | Tea 265 · Meal 75 · Gas 1,690.27 · Education 1,250 · HRA 27 · Dearness 0 · Other 0 · Fuel 0 · Overtime 0 |
| NGG Staff 83/84 | Meal 100 · Dearness 0 · Other 0 · Fuel 0 · Fixed 0 · Overtime 0 |
| NGK Staff 83/84 | Dearness 0 · Other 0 · Fuel 0 · Fixed 0 · Maintenance 0 · Overtime 0 |

(Our earlier docs list the live site's rows in a slightly different set; the table above is what the onboarding code builds.)

A submitted structure of that name is never rebuilt (assignments hang off it; a changed rate is a Salary Revision or next year's structure).

#### 6.6.4 Behaviour

**Salary Structure → validate (ours):**
1. For each row of Earnings and Deductions: if its component is an allowance → throw "{Earnings|Deductions} row {n}: {component} is an allowance. List its rate under Allowance Rates; each person gets it from the Allowances on their salary assignment." (reason: it would be paid to everyone on the structure whatever their assignment says). If its component is attendance-driven (the Late Fine tag) → blank its amount, formula, condition and set amount-based-on-formula = 0 (its amount is posted by Prepare Payroll Inputs).
2. Allowance Rates: an allowance listed twice → throw "Allowance Rates: {allowance} is listed twice".
3. Each Allowance Rates row: the component must be an allowance ("Allowance Rates row {n}: {x} is not an allowance"); not Entered by Hand / Yearly ("… is a {kind} allowance and is paid when entered"); rate not negative ("… {x}'s rate cannot be negative"); if the rate is computed, force rate = 0; set Unit by the unit text rule.

**Salary Structure → before update after submit (ours)** (i.e. "Update" on a submitted structure):
1. Re-run the validate above.
2. If the Salary Revision flag is set (the revision is saving the structure), stop here.
3. Otherwise compare with the saved version: adding or removing an Allowance Rates row is allowed; changing the rate of an allowance that was already listed → throw (title "Use a Salary Revision") "Allowance Rates row {n}: to change {allowance} from {old} to {new}, make a Salary Revision (Raise Rate). It moves the people paid {old} on this structure to the new rate too." Reason: changing the list alone would leave everyone at the old rate, and a later raise would then find nobody at the structure's rate.

**Form script (ours):** the Allowance picker in Allowance Rates offers only components with Is Allowance = 1, not disabled, and kind not in (Entered by Hand, Yearly).

**What the Allowance Rates list feeds:** only the assignment form (prefill and per-row rate), the assignment validate (blank-rate fill), Salary Assignment Upload's template column order, and Salary Revision. Never payroll.

Standard HRMS behaviour kept: a structure's formula tables are editable only via cancel/amend; the "Preview Salary Slip" does not run our slip hooks, so it shows the structure's lines only.

---

### 6.7 Salary Structure Assignment (standard doctype, customised) — the person's pay

#### 6.7.1 Fields

Standard fields we use: `employee`, `company`, `salary_structure`, `from_date`, `base` (monthly basic), `variable`, `currency`, `income_tax_slab`, `payroll_payable_account`, `taxable_earnings_till_date` and `tax_deducted_till_date` (standard, editable after submit — openings for months paid outside the system; HRMS reads them only from an assignment starting inside the payroll period; the Payroll Entry warns "Tax history missing" when they are needed — section 07).

Custom fields (ours):

| Label | Fieldname | Type | Default | Placement | Description |
|---|---|---|---|---|---|
| Pay Details | `custom_pay_details_section` | Section Break | | after `variable` | |
| Initial Basic | `custom_initial_basic` | Currency | | | "NGI / NGN: the basic HRA is a percentage of." Separate figure from the sheet; cannot be derived from base. |
| (column break) | `custom_pay_details_cb` | Column Break | | | |
| SSF Applicable | `custom_ssf_applicable` | Check | **1** | | "Adds 20 % and deducts 31 % of Basic; without it the 1 % SST applies." Read by the SSF/SSFA formulas and by income tax slab row 1's condition. |
| Allowances | `custom_allowances_section` | Section Break | | | |
| Allowances | `custom_allowances` | Table → Assignment Allowance | | | Description text left over from an earlier design mentions "Amount" and "Untick Active"; those columns no longer exist. Use a description matching the current child (see below). |

#### 6.7.2 Child doctype: Assignment Allowance (ours)

Child table, editable grid.

| Label | Fieldname | Type | Options | Reqd | Flags | Description |
|---|---|---|---|---|---|---|
| Allowance | `allowance` | Link | Salary Component | yes | in list view (3 cols) | |
| Rate | `rate` | Float | | | in list view (2 cols) | "What this person is paid, in the unit shown. Filled from the salary structure's rate when the allowance is picked; change it for this person. No row means the allowance is not paid." |
| Unit | `unit` | Data | | | read only; in list view | "From the allowance's kind: per month, per day present, per meal, % of initial basic, or worked out from basic." |
| From Date | `effective_from` | Date | | | in list view | "Leave blank: it starts with the assignment." A row with a later date is not in force until that date. |

#### 6.7.3 Which assignment is "current"

The assignment in force on a date = the latest **submitted** assignment of the employee with `from_date` ≤ that date (ordered by `from_date` descending). It filters only employee, docstatus and from_date — **not** company or structure (an employee transferred between companies is read from whichever is latest). Cached per request. The slip passes its **end date**. Rows whose From Date is after the date are skipped.

Because standard HRMS also picks the assignment dated on or before the slip's end date, a raise dated mid-month pays the new rate for the whole month. House rule: revisions start on day 1 of a BS month (enforced by Salary Revision).

#### 6.7.4 How each row is turned into money

- Monthly → full-month amount = row Rate.
- % of Initial Basic → full-month amount = assignment Initial Basic × Rate ÷ 100 (Initial Basic blank → 0, no message).
- Full-month amounts are rounded to 2 decimals; zero amounts are dropped. They are put on the slip and prorated by payment days if the component has Depends on Payment Days (section 07).
- Per Day Present / Per Meal → row Rate × attendance count (section 07).
- Per Overtime Hour → rate computed from `base`; the row only documents that the person gets OT (OT is in fact paid to every OT-eligible employee, row or not).

Worked example (NGI style; 30-day base; 1.5 unpaid days in the month):

| Line | Rule | Amount |
|---|---|---|
| Basic | base 30,000 − 30,000 × 1.5 ÷ 30 | 28,500.00 |
| SSF Addition | 28,500 × 20 % | 5,700.00 |
| HRA | Initial Basic 24,000 × 25 % = 6,000; − 6,000 × 1.5 ÷ 30 | 5,700.00 |
| Gas Allowance | 1,690 − 1,690 × 1.5 ÷ 30 | 1,605.50 |
| Dearness | 2,000 − 2,000 × 1.5 ÷ 30 | 1,900.00 |
| Tea | 26 days × 235 | 6,110.00 |
| SSF (deduction) | 28,500 × 31 % | 8,835.00 |

#### 6.7.5 Behaviour

**Salary Structure Assignment → validate (ours)** (runs after HRMS's own validate):
1. Allowances listed twice → throw "Allowances: {allowance} is listed twice".
2. Each row: same checks as a structure rate row (must be an allowance; not Entered by Hand / Yearly; not negative; computed → rate forced 0; Unit set).
3. Each non-computed row: if Rate is 0/blank, fill it with the structure's listed rate for that allowance (so an import or script gets the same result as HR picking it on the form). If still 0 → throw "Allowances row {n}: type {allowance}'s rate for this person, or remove the row if they do not get it".

Standard HRMS checks we rely on: Income Tax Slab is mandatory when the structure has a tax component (every structure here does); from date cannot be before the joining date; the assignment must be submitted to be used. Payroll Entry finds employees by the assignment's payroll payable account, so an assignment without it is silently left out of every run (our creators always copy it).

**Form script (ours):**
- Allowance picker in the Allowances table: Is Allowance = 1, not disabled, kind not in (Entered by Hand, Yearly).
- On change of **Salary Structure**, only while the assignment is a draft and the structure is set: calls the server for the structure's starting allowances and **replaces** the whole Allowances table with one row per structure Allowance Rates row, in structure order, at the usual rate (0 for computed), with Unit; disabled allowances and Entered by Hand / Yearly ones are skipped. No confirmation and no message (our user guide claims a message lists the rows left at 0 — the code shows none). HR then deletes rows the person does not get and types the 0 rates.
- On change of a row's **Allowance**: if cleared, Unit is cleared. If no structure is picked yet, an orange alert "Pick the Salary Structure first: it holds the usual rates". Then the server returns {rate, unit} (rate = 0 if computed, else the structure's listed rate, else 0) and both are set on the row.
- Only the form fills the table; no server hook fills an empty table, because Salary Revision ("Stop"), imports and scripts legitimately save assignments whose table is empty or partial.

**Whitelisted endpoints (both require read permission on the Salary Structure):**
- "get rate for assignment" (structure, allowance) → {rate, unit}.
- "get structure allowances" (structure) → list of {allowance, rate, unit} as described above.

**Created by:** the form (HR), onboarding import (6.12), Salary Revision (6.9), Salary Assignment Upload (6.8), the yearly rollover (section 08: new assignment on the new fiscal year's first day copying structure, base, variable, currency, payable account, Initial Basic, SSF Applicable and every allowance row with From Date blank, pointing at the new year's slab).

---

### 6.8 Salary Assignment Upload (ours) — many assignments from one spreadsheet

**Why (client reason):** without it HR makes one assignment per person and fixes the Allowances table row by row (195 people, 27 mixes). Data Import does not help: a child table there is one spreadsheet row per allowance with the employee repeated, which nobody can read or check. The sheet here is one row per person, one column per allowance, the cell = that person's rate.

Deliberately narrow: no mid-year arrears, no structure rate change (that is Salary Revision, which also keeps the person's other allowances). Here the row **is** the whole assignment: an allowance not in the file is not on the new assignment.

#### 6.8.1 Doctype

Submittable; naming series `SAU-.YYYY.-` (AD year); track changes on. Permissions: HR Manager and System Manager — all rights (read, write, create, delete, submit, cancel, amend, print, email, export, report, share).

| Label | Fieldname | Type | Options | Reqd | Flags / default | Description |
|---|---|---|---|---|---|---|
| Series | `naming_series` | Select | SAU-.YYYY.- | yes | default SAU-.YYYY.- | |
| Company | `company` | Link | Company | yes | in list view, standard filter | |
| From Date | `from_date` | Date | | yes | in list view | "Every assignment in the file starts on this date" (AD date) |
| (column break) | `column_break_main` | | | | | |
| Default Salary Structure | `salary_structure` | Link | Salary Structure | | | "Used for a row whose Salary Structure cell is blank, and for new staff in the template" |
| Note | `note` | Small Text | | | | "New joiners of Mangsir, opening salaries, annual increment" |
| File | `file_section` | Section Break | | | shown only while draft | |
| How To | `how_to` | HTML | | | | Ordered list: 1) pick Company and From Date, then Download Template (one row per active employee, filled from their current salary, one column per allowance); 2) fill in or change only the people whose salary is new — rows left blank, or the same as now, are skipped; 3) an allowance cell is the person's rate; blank or 0 when they do not get it; for a column marked *from basic* (overtime), type Yes; 4) attach the file; each row is checked; fix any row marked Error in Excel and attach again; 5) Submit: one Salary Structure Assignment per row. |
| Download Template | `download_template` | Button | | | | |
| (column break) | `column_break_file` | | | | | |
| Filled Template | `upload_file` | Attach | | | | "The filled template (.xlsx or .csv). Attaching it replaces the rows below." |
| Employees | `employees_section` | Section Break | | | | |
| Employees | `employees` | Table | Salary Assignment Upload Row | | | |
| Total | `totals_section` | Section Break | | | | |
| Employees | `employee_count` | Int | | | read only, in list view | |
| (column break) | `column_break_totals` | | | | | |
| Rows With Errors | `error_count` | Int | | | read only | |
| Amended From | `amended_from` | Link | Salary Assignment Upload | | read only, no copy, print hide | |

Child **Salary Assignment Upload Row** (not an editable grid):

| Label | Fieldname | Type | Options | Flags | Description |
|---|---|---|---|---|---|
| Employee | `employee` | Link | Employee | reqd, in list view | |
| Employee Name | `employee_name` | Data | | fetch from employee.employee_name, read only, in list view | |
| Salary Structure | `salary_structure` | Link | Salary Structure | in list view | |
| Base | `base` | Currency | | in list view | |
| Initial Basic | `initial_basic` | Currency | | | |
| SSF Applicable | `ssf_applicable` | Check | | default 1 | |
| (column break) | `column_break_row` | | | | |
| Status | `status` | Select | (blank), Ready, Error, Created | read only, in list view | |
| Message | `message` | Small Text | | read only, in list view | |
| Allowances | `allowances` | Small Text | | read only | human-readable list of the row's allowances |
| Allowance Rates | `allowance_rates` | Code (JSON) | | hidden, read only | {allowance: rate} |
| File Error | `file_error` | Check | | hidden, read only, default 0 | "The file's own cells were wrong on this line, so there is nothing to check further" |
| Salary Structure Assignment | `salary_structure_assignment` | Link | Salary Structure Assignment | read only, no copy | |

#### 6.8.2 The template (Download Template button)

Button handler: if Company or From Date missing → message "Pick the Company and From Date first". Otherwise opens a download URL (whitelisted endpoint) with company, from date and the default structure if set. Server requires **create** permission on Salary Assignment Upload.

Sheet named "Assignments". Header: Employee, Employee Name, Salary Structure, Base, Initial Basic, SSF Applicable, then one column per allowance titled "{allowance} ({unit})" (or just the name if no unit). Allowance columns: first every allowance listed on the company's **submitted** structures' Allowance Rates (ordered by structure name then row order), then every other enabled allowance whose kind is not Entered by Hand / Yearly, alphabetically; duplicates removed.

One row per **Active** employee of the company (ordered by employee ID), prefilled from the assignment in force on From Date: structure, base, Initial Basic (blank if 0), SSF "Yes"/"No", and each allowance cell = the person's rate, "Yes" for a computed allowance they have, blank if they lack it. An employee without an assignment gets: ID, name, the default structure (or blank), blank base, blank initial basic, "Yes".

Formatting: header bold with light-blue fill (#DDEBF7), panes frozen at C2, column widths A 16, B 28, C 26, others max(14, header length + 2). File name "Salary Assignment Upload - {company abbr}.xlsx".

#### 6.8.3 Reading the file (on save when the attachment is new or changed; or "Read File Again")

1. Load the attached file: `.csv` via the standard CSV reader; `.xlsx` → sheet "Assignments" if present else the first sheet, values only, fully empty rows dropped; any other extension → throw "Attach the template as .xlsx or .csv". Empty → throw "The file is empty".
2. Header mapping (case-insensitive, trimmed): fixed columns by name; allowance columns by the allowance name or the "{name} ({unit})" title, among enabled allowances not Entered by Hand / Yearly. A second column for the same allowance → throw "Column {c} appears twice". Any unplaceable column → throw "These columns are not an allowance that goes on an assignment: {list}. Download the template again." No Employee or Base column → throw "The file has no {Employee|Base} column".
3. Replace the Employees table. For each data line (line numbers start at 2); a line with no Employee is skipped:
   - Computed allowance cell: yes / y / 1 / true → included at rate 0; no / n / 0 / false or blank → not included; anything else → problem "{allowance}: type Yes or No".
   - Other allowance cell: number (commas stripped; numeric cells accepted); blank = 0; not a number → problem "{allowance}: {text} is not a number"; non-zero → included at that rate.
   - Base, Initial Basic: same number parsing; problems "Base is not a number", "Initial Basic is not a number".
   - SSF Applicable: blank = Yes; a value outside the yes/no words → problem "SSF Applicable: type Yes or No"; a "no" word → 0, otherwise 1.
   - If no problems: a line with no base, no initial basic and no allowances is **left out** (blank); a line identical to the assignment in force on From Date is **left out** (unchanged). "Identical" = same structure (row's or default), base, initial basic and SSF (compared to 2 decimals), and the same set of allowances at the same rates (computed allowances compared as 0).
   - Rows with problems are kept with status Error, file_error = 1, message "Line {n}: {problems joined by '; '}".
4. If anything was left out: a toast "Left out {a} blank row(s) and {b} row(s) the same as the person's current salary."

#### 6.8.4 Checking each row (every save)

For each row not marked file_error: status Ready, message blank, then:
- employee must exist ("No employee {x}"); employee name filled;
- an employee appearing twice → Error "Also on row {n}";
- salary structure defaulted from the header if blank; Allowances text rebuilt ("{allowance}: {rate} {unit}" or "{allowance} ({unit})" for computed);
- build the assignment in memory and run its **real** validate (standard HRMS + our allowance validate), restoring the message log afterwards so HRMS's notices do not pile up. Before that, refuse with one combined message: employee not of this company ("{emp} is not an employee of {company}"); no structure ("No Salary Structure: fill the cell, or the Default Salary Structure above"); structure not submitted ("Salary Structure {x} is not submitted"); base ≤ 0 ("Base is missing").
- Any validation error → status Error with the error text (HTML stripped).

Built assignment: employee, company, structure, from date = header From Date, base, variable and payroll payable account copied from the assignment in force on From Date (if any), currency = company default, income tax slab = the company's submitted, enabled slab with the latest effective date ≤ From Date, Initial Basic, SSF Applicable, and one Allowances row per included allowance.

Then validate sets `employee_count` and `error_count`. With no rows → throw "Nothing to upload: attach the filled template, with at least one person whose salary is new".

#### 6.8.5 Submit / cancel

- before submit: error_count > 0 → throw "{n} row(s) are marked Error. Fix them in the file and attach it again."
- on submit: for each row, build, insert and submit the assignment (permissions bypassed); set row's assignment link, status Created, message blank.
- on cancel: cancel each linked submitted assignment; set row status Ready.

#### 6.8.6 Form UI

- Default Company = user default on a new form.
- Salary Structure pickers (header and rows) filtered to the company and submitted structures.
- Employees table: cannot add rows by hand.
- Button **Read File Again** (draft, saved, file attached): re-reads the same attachment (corrected file uploaded under the same name), saves, reloads. Server refuses "Attach the filled template first" if none.
- Red dashboard headline when error_count > 0: "{n} row(s) marked Error — see the Message column, fix them in the file and attach it again."
- Attaching a file saves the form immediately (which reads it).

---

### 6.9 Salary Revision (ours) — a dated raise, allowance changes and arrears

**Why (client reason):** a salary is a dated fact; you never edit someone's basic in place. Two consequences: (1) a slip is paid at one rate for its whole month (HRMS picks the latest assignment dated on or before the slip's end date), so a revision must start on day 1 of a BS month; (2) increments are agreed late (rise runs from Shrawan, decided in Mangsir, four months already paid) — the difference is **arrears**, a one-off amount in the month it is paid, never a backdated edit of submitted slips; each month's share follows the days that month actually paid.

The payment of arrears on the slip and their tax are section 07/08; the master behaviour is here.

#### 6.9.1 Doctype

Submittable; naming series `SREV-.YYYY.-` (AD year); track changes. Permissions: HR Manager and System Manager — all rights.

| Label | Fieldname | Type | Options | Reqd | Flags | Description |
|---|---|---|---|---|---|---|
| Series | `naming_series` | Select | SREV-.YYYY.- | yes | default | |
| Company | `company` | Link | Company | yes | in list view, standard filter | |
| Effective From | `effective_date` | Date | | yes | in list view | "Put the first day of a BS month here — a slip is paid at one rate for the whole month, so a date mid-month only takes effect the month after" (AD date that must be BS day 1) |
| (column break) | `column_break_main` | | | | | |
| BS Month | `bs_month` | Data | | | read only | e.g. "Shrawan 2083" |
| Reason | `reason` | Small Text | | | | "Annual increment, promotion, minimum wage revision" |
| Rule | `rule_section` | Section Break | | | | |
| Hike % for Everyone | `default_increment_percent` | Percent | | | | "Applied to every row when employees are fetched; any row can then be typed over" |
| (column break) | `column_break_rule` | | | | | |
| Pay Arrears | `pay_arrears` | Check | | | | "For a hike agreed late: pays the difference for the months already paid at the old rate" |
| Arrears Paid In | `arrears_payout_date` | Date | | when Pay Arrears | depends on Pay Arrears | "A date inside the BS month the arrears ride on" |
| Employees | `employees_section` | Section Break | | | | |
| Employees | `employees` | Table | Salary Revision Row | yes | | |
| Total | `totals_section` | Section Break | | | | |
| Employees | `employee_count` | Int | | | read only | |
| (column break) | `column_break_totals` | | | | | |
| Monthly Increase | `total_increase` | Currency | | | read only, in list view | |
| Arrears | `total_arrears` | Currency | | | read only | |
| Amended From | `amended_from` | Link | Salary Revision | | read only, no copy | |
| Allowance Changes | `allowance_changes_section` | Section Break | | | | "Raise, add, stop or change an allowance from the effective date. Every listed employee gets one new salary assignment carrying all the changes." |
| Allowance Changes | `allowance_changes` | Table | Salary Revision Allowance | | | |

Child **Salary Revision Row** (editable grid):

| Label | Fieldname | Type | Options | Flags | Description |
|---|---|---|---|---|---|
| Employee | `employee` | Link | Employee | reqd, in list view | |
| Name | `employee_name` | Data | | fetch employee.employee_name, read only | |
| Current Basic | `current_base` | Currency | | read only, in list view | |
| Hike % | `increment_percent` | Percent | | | |
| New Basic | `new_base` | Currency | | reqd, in list view | |
| Current Dearness Allowance | `current_dearness_allowance` | Currency | | read only | |
| New DA | `new_dearness_allowance` | Currency | | in list view | |
| Arrears Months | `arrears_months` | Float (precision 2) | | read only | |
| Arrears | `arrears_amount` | Currency | | read only, in list view | "Worked out on save: the rise on each month already paid, by the days it paid; tea and meal by the days or meals it counted." |
| Note | `note` | Data | | | (used as the arrears Additional Salary's notes) |
| Salary Structure | `salary_structure` | Link | Salary Structure | read only | |
| New Assignment | `salary_structure_assignment` | Link | Salary Structure Assignment | read only, no copy | |
| Arrears Additional Salary | `arrears_additional_salary` | Link | Additional Salary | read only, no copy | |
| Allowance Changes | `allowance_summary` | Small Text | | read only, in list view | "What this revision does to the person's allowances." |

Child **Salary Revision Allowance** (editable grid):

| Label | Fieldname | Type | Options | Flags | Description |
|---|---|---|---|---|---|
| Change | `change` | Select | Raise Rate, Add, Stop, Change Rate | reqd | "Raise Rate: everyone on the structure who is at its rate, and the structure's rate. Add / Stop / Change Rate: every employee listed below." |
| Allowance | `allowance` | Link | Salary Component | reqd | |
| Salary Structure | `salary_structure` | Link | Salary Structure | shown and mandatory only for Raise Rate | |
| Current Rate | `old_rate` | Float | | read only; shown for Raise Rate | "The structure's rate before this revision; only people at this rate are raised." |
| New Rate | `new_rate` | Float | | shown unless Stop | "Add: blank takes the rate from the person's salary structure." |
| Unit | `unit` | Data | | read only | unit text |

#### 6.9.2 Validate (in this order)

1. **BS month**: compute "{BS month name} {BS year}" of the effective date; if the BS calendar fails, leave blank (an increment must not be blocked; the AD date still rules).
2. **Effective date must be BS day 1**: otherwise throw (title "Effective date is mid-month") "A salary revision must start on the first day of a BS month. {date} is {day} {month} {year}; use {AD date of day 1} (1 {month}) or the first of the next month."
3. **Allowance changes**, per row:
   - allowance listed twice → "Allowance Changes: {x} is listed twice";
   - must be an allowance and not Entered by Hand / Yearly → "Allowance Changes row {n}: {x} is not an allowance paid from the salary assignment";
   - Unit set;
   - Raise Rate or Change Rate on a computed allowance → "… {x} is worked out from each person's basic; raise the basic instead";
   - Stop → New Rate forced 0; Raise/Change with New Rate ≤ 0 → "… type {x}'s new rate";
   - Raise Rate: structure must belong to the revision's company ("… {structure} is not a salary structure of {company}"); while draft, Current Rate = the structure's listed rate; Current Rate 0 → "… {structure} lists no rate for {x}, so nobody is on it. Use Change Rate for the people concerned."; New Rate equal to Current Rate → "… {x} is already {rate}";
   - other changes: structure and Current Rate cleared.
4. **Rows** (each employee):
   - listed twice → "Row {n}: {name} is listed twice";
   - employee's company must be the revision's ("Row {n}: {name} belongs to {company}");
   - must have an assignment in force on the effective date ("Row {n}: {name} has no salary structure assigned, so there is nothing to revise");
   - fill structure, current basic, current dearness (rate of the "Dearness Allowance" row on the current assignment);
   - New Basic blank → current basic (allowance-only revision);
   - plan the allowances (6.9.3); if any allowance change concerns Dearness Allowance, New DA = the planned dearness rate (0 if stopped); else a blank New DA = current DA (dearness is removed only with Stop);
   - New Basic ≤ 0 → "Row {n}: the new basic must be more than zero";
   - allowance summary = the plan's change lines;
   - Arrears Months = count of submitted **regular** (non-payout) slips with start date ≥ effective date;
   - Arrears = computed (6.9.4) if Pay Arrears, else 0;
   - a submitted assignment already dated exactly the effective date → "Row {n}: {name} already has a salary assigned from {date}".
5. **Totals**: employee count; Monthly Increase = sum of each row's monthly increase; Arrears total = sum of row arrears.

#### 6.9.3 Planning a person's allowances

Start from the current assignment's rows (allowance → rate, From Date cleared). For each change row:
- **Raise Rate**: only if the person's current structure = the change's structure and they have the allowance. If their rate ≠ Current Rate → not raised, recorded as "{x} {rate}: own rate, not raised" (e.g. new staff's tea at 40). Else rate := New Rate; line "{x} {old} → {new}".
- **Add**: skip if they already have it. Rate = 0 if computed, else New Rate, else the person's structure's listed rate; if still 0 (non-computed) → throw "Add {x}: {structure} lists no rate for it; type the New Rate". Line "+ {x} {rate}" (or "+ {x}" for computed).
- **Stop**: remove it if present; line "− {x}".
- **Change Rate**: only if they have it and the rate differs; line "{x} {old} → {new}".

#### 6.9.4 Formulas

**Monthly increase** for a row = (New Basic − Current Basic) + (New DA − Current DA) + (sum of planned monthly-kind allowances − sum of current monthly-kind allowances), where monthly-kind amounts are the Rate for Monthly and Initial Basic × Rate ÷ 100 for % of Initial Basic, and Dearness is excluded from the two sums (it is counted via the DA columns).

**Arrears** for a row (only if Pay Arrears):
- Monthly part = Σ over the person's submitted regular slips with start date ≥ effective date of (monthly increase × paid share(slip total working days, slip payment days)) — the paid-share rule of 6.2.2, so with the 30-day base a month with *u* unpaid days owes (1 − u/30).
- Attendance part: for every allowance in the old or new rows that is attendance-driven and not computed: (new rate − old rate) × the quantity the attendance engine counts again for those same paid months (respecting the component's eligibility rules and attendance-month setting). A newly added tea therefore owes the days it was not paid at all.
- Total rounded to 2 decimals.

**Worked example.** Revision effective 1 Shrawan 2083 (AD 2026-07-17), agreed in Mangsir; Shrawan–Kartik (4 months) already paid. Employee: basic 30,000 → 33,000 (Hike 10 %), DA 5,000 unchanged, tea raised 235 → 260 (Raise Rate, she is at the structure's rate). Monthly increase = 3,000. Months paid: three full, one with 2 unpaid days. Monthly part = 3 × 3,000 + 3,000 × (1 − 2/30) = 9,000 + 2,800 = 11,800. Tea days counted in those months: 26 + 25 + 27 + 24 = 102 → 102 × 25 = 2,550. Arrears = **14,350.00**. Total Monthly Increase for this row = 3,000 (tea is not a monthly kind).

Second example (from our tests): person A has Mobile 1,500 (via structure), DA 7,000, Initial Basic 20,000; changes Add HRA (structure 25 %), Stop DA, Change Rate Mobile → 1,800. Monthly increase = +5,000 (HRA 25 % × 20,000) − 7,000 + 300 = **−1,700**. New assignment rows: Mobile 1,800, HRA 25.

#### 6.9.5 "Get Employees" (button, draft only; also auto-run when Hike % is changed and rows exist)

Server method on the document: validates the allowance changes, clears the table, then for every **Active** employee of the company (ordered by name) with an assignment in force on the effective date and a non-zero base: plans the allowances; collects "own rate" pass-overs; includes the person if a Hike % is set or the plan changes something. Row: structure, current basic, Hike %, New Basic = round(current × (1 + %/100), 2) if % set else exactly the current basic, current and new DA = current DA. Then fills allowance summary, arrears months and arrears for every row, sets totals, shows an orange message (title "Not raised: on a rate of their own") listing "{employee name}: {pass-overs}" if any, and returns the count (form shows a green toast "{n} employees"; freeze message "Reading everyone's current salary…").

Form script also: Employee picker = company's Active employees; Allowance picker = allowances not disabled, kind not Entered by Hand / Yearly; Structure picker = company's submitted structures; default company = user default. Typing Hike % on a row sets New Basic = current × (1 + %/100) (no rounding in the form); typing New Basic recomputes Hike % when it differs by more than 0.01.

#### 6.9.6 Submit

For each row, in order:
1. **New assignment** from the effective date: structure (row's or current), base = New Basic, variable / currency / payroll payable account / Initial Basic / SSF Applicable copied from the current assignment (SSF defaults 1 if none), company, **income tax slab = the company's slab in force on the effective date** (not the old assignment's, which may be last year's), else the old one's. Allowances = the planned rows. Then dearness: unless an allowance change concerns Dearness, if New DA is non-zero set the Dearness row's rate to it (or add a Dearness row). Insert and submit (permissions bypassed; our assignment validate runs); store the link on the row.
2. **Arrears** (Pay Arrears and amount ≠ 0): ensure the "Salary Arrears" component exists (create it: abbr ARR, Earning, taxable, PD 0, round 1, no accounts); create and submit an Additional Salary: component Salary Arrears, amount, payroll date = Arrears Paid In, currency, **overwrite salary structure amount = 0**, **deduct full tax on selected payroll date = 1**, notes = the row's Note or "Arrears of the revision effective {date} ({revision name})"; store the link.

Then **structure rates**: for each Raise Rate change, on its structure's Allowance Rates row for that allowance, if the row's rate still equals Current Rate, set it to New Rate and save the structure with the Salary Revision flag set (bypasses the guard in 6.6.4).

#### 6.9.7 Cancel

For each row: cancel the arrears Additional Salary if submitted; cancel the new assignment if submitted (the old assignment is in force again, old allowances included). Then for each Raise Rate change: set the structure's rate back to Current Rate **only if** it still equals New Rate (so cancelling an earlier revision never undoes a later revision's rate).

---

### 6.10 Income tax masters

#### 6.10.1 Payroll Period (standard)

One per company per fiscal year, named "{FY} - {ABBR}" (e.g. "83/84 - NGI"), start/end = the Fiscal Year's dates (83/84: AD 2026-07-17 to 2027-07-16, i.e. 1 Shrawan 2083 to the end of Ashadh 2084). Created (if no period for that company starts on the year's first day) by the income tax install patch for 83/84 and by the yearly HR setup for later years (section 01). Without a period HRMS computes **no tax at all**, silently.

#### 6.10.2 Income Tax Slab (standard doctype + one custom field)

Custom field: Women's Rebate (%) / `custom_women_rebate_percent`, Percent, after `standard_tax_exemption_amount`, **allow on submit**, **no default** (an earlier default of 10 was removed), description "Rebate on the tax of a woman whose only income is salary (Income Tax Act Schedule 1). Applies only to employees ticked Women's Tax Rebate. Blank: no rebate."

Our slab per company per year: name "Nepal {FY} - {ABBR}", effective from the fiscal year's first day (AD), currency = company default or NPR, `allow_tax_exemption` = 1, `standard_tax_exemption_amount` = 0, Women's Rebate % from the per-year table, submitted.

**Rows for FY 83/84 (Finance Act 2083, one schedule for everyone):**

| # | From | To | % | Condition |
|---|---|---|---|---|
| 1 | 0 | 10,00,000 | 1 | `not custom_ssf_applicable` |
| 2 | 10,00,001 | 15,00,000 | 10 | |
| 3 | 15,00,001 | 25,00,000 | 20 | |
| 4 | 25,00,001 | 40,00,000 | 27 | |
| 5 | 40,00,001 | (0 = no ceiling) | 29 | |

Women's rebate for 83/84: **10 %**.

**Why the condition on row 1:** the first band is the 1 % Social Security Tax (the "SST" column on the client's sheet), waived for SSF contributors (the Falgun 2082 sheet shows SST on exactly the four NGI staff without SSF). So SST is not a component: standard HRMS skips a slab row whose condition is false, and the assignment's fields (including `custom_ssf_applicable`) are in the condition's scope. The single "Income Tax" component then yields either the 1 % SST or the progressive tax.

**Standard HRMS slab arithmetic we rely on** (annual taxable *A*, above the slab's tax relief limit): for each row whose condition passes: if no "to" amount and A ≥ from → (A − from + 1) × %; if from ≤ A < to → (A − from + 1) × %; if A ≥ to → (to − from + 1) × %. Then marginal relief and "other taxes and charges" (unused here).

Worked examples (annual taxable after SSF exemption):
- Non-SSF, A = 12,00,000: row 1 (10,00,000 − 0 + 1) × 1 % = 10,000.01; row 2 (12,00,000 − 10,00,001 + 1) × 10 % = 20,000 → **30,000.01** a year.
- SSF member, A = 12,00,000: row 1 skipped → **20,000**.
- SSF member, A = 18,00,000: row 2 5,00,000 × 10 % = 50,000; row 3 3,00,000 × 20 % = 60,000 → 1,10,000; with women's rebate 10 % → **99,000**.

**Seed tables in code:** a per-fiscal-year table of slab rows (only "83/84") and a per-year women's-rebate table (only "83/84": 10). Policy: next year's Finance Act is a data change — add the year to the table, or submit the slab in the desk by hand; **last year's rates are never copied**.

**Creation and guards** (yearly HR setup, section 01):
- Refuse to start a year if the year is in the slab table but not in the rebate table ("The {FY} tax rates are entered but not the women's rebate. Add … (0 if it was abolished)").
- Refuse if the year is not in the slab table and some company lacks a submitted, enabled slab effective on the year's first day ("No income tax rates for {FY}. Enter them first … Last year's rates are never copied.").
- Build "Nepal {FY} - {ABBR}" from the table unless a submitted slab effective on the year's first day already exists (a desk-entered slab wins).

**Which slab a slip uses** (standard HRMS): the one named on the **assignment** (not by date). HRMS only checks the slab took effect on or before the payroll period start. Hence every new year needs new assignments pointing at the new slab (year rollover, section 08). "Slab in force for a company on a date" (used by Salary Revision, Salary Assignment Upload and rollover) = submitted, enabled slab of the company with the latest effective-from ≤ the date.

The income tax install patch also: added the Income Tax deduction row to every submitted structure lacking it (written directly into the submitted structure), re-synced tax flags onto structure rows, and pointed every submitted assignment with a blank slab at its company's 83/84 slab.

#### 6.10.3 Exemptions and reliefs

Standard HRMS covers: SSF as a deduction component marked Exempted from Income Tax (leaves taxable income before the slab); insurance premiums and CIT paid outside payroll via Employee Tax Exemption Declaration / Proof Submission against categories HR creates in the desk (each capped at its own Max Amount).

**Policy: fields only, no figures in code.** No amount, percentage or category record is seeded; every figure is HR's to enter, confirmed with the accountant ("a number put in by code looks deliberate and is only found wrong in somebody's pay"; user, 2026-09-29: "no data comes as default"). A blank field means the relief is off, never "use the Act's number".

Custom fields:

| Doctype | Label | Fieldname | Type | Placement / flags | Description |
|---|---|---|---|---|---|
| Employee Tax Exemption Category | Retirement Contribution (s.63 cap) | `custom_is_retirement_contribution` | Check | after `max_amount` | "SSF, CIT and PF together are capped at the lower of this category's Max Amount and the % of assessable income below" |
| Employee Tax Exemption Category | Cap: % of Assessable Income | `custom_cap_percent_of_income` | Percent | after the above; depends on it | "Blank: only the Max Amount caps. Both blank: no cap." |
| Employee | Women's Tax Rebate | `custom_womens_tax_rebate` | Check (default unticked) | after `custom_late_fine_exempt`; shown only when gender = Female | "Tick only if salary is her only income (no rent, business or investment income). Her tax is then reduced by the Women's Rebate (%) on the company's Income Tax Slab." |
| Salary Slip | Retirement Contribution Over Cap (year) | `custom_retirement_excess` | Currency, read only | after Computed Income Tax (section 07) | "SSF + CIT + PF above the retirement cap, added back to taxable income." |
| Salary Slip | Women's Rebate Applied (%) | `custom_women_rebate` | Percent, read only | after the above | |

Site data seen on the live site (entered in the desk, not by code; rebuild only if the client confirms): category **Insurance Premium**, max 70,000 (= sum of sub-limits, so it never binds), sub-categories Life Insurance 40,000, Health Insurance 20,000, Private Building Insurance 10,000; category **Retirement Contribution**, max 5,00,000, retirement tick on, cap 33.333333 % (not exactly one third), sub-categories CIT paid directly 5,00,000 and Provident Fund paid directly 5,00,000.

**Employee → validate (ours):** Women's Tax Rebate ticked on a non-female employee → throw "Women's Tax Rebate is only for female employees. {name} is recorded as {gender or 'no gender'}."

**Salary Slip → validate: apply tax reliefs (ours).** Position in the slip's validate chain: after the monthly-allowances hook and before the manual income tax override (full order in section 07). A hook, not a class, because rdp_common_app already overrides the Salary Slip class.

1. Skip a payout slip (Dashain / encashment have their own tax method, section 08). Skip if the slip has no income tax row (a deduction row with Variable Based On Taxable Salary), no tax slab, or HRMS left no intermediate tax figures.
2. Retirement excess (s.63):
   - categories = active Employee Tax Exemption Categories ticked Retirement Contribution; none → excess 0;
   - contributions = previous (prior slips' taxable-before-exemption minus taxable) + current (this slip's exempt amount for payment days) + future (this slip's full-month exempt amount × (ceil(remaining sub-periods) − 1)) + declared (sum of the employee's submitted Declaration category amounts — or Proof Submission amounts when the slip deducts tax for unsubmitted proof — for this payroll period in the retirement categories);
   - none → 0;
   - assessable = HRMS total taxable earnings + total exemption amount + previous + current + future;
   - cap = the lowest of each category's Max Amount (if set) and assessable × cap % (if set); no figure entered → excess 0;
   - excess = max(contributions − cap, 0).
3. Rebate fraction = slab's Women's Rebate % ÷ 100 only if the % is set and the employee is Female **and** ticked Women's Tax Rebate; else 0.
4. If excess = 0 and rebate = 0 → leave the slip exactly as HRMS made it.
5. Otherwise recompute, exactly as HRMS spreads tax:
   - structured = slab tax(HRMS taxable earnings without full-tax additional components + excess) × (1 − rebate);
   - current = (structured − previous total paid taxes) ÷ remaining sub-periods (min 1);
   - if there are additional earnings with full tax: full = slab tax(total taxable earnings + excess) × (1 − rebate) − structured; else 0;
   - amount = max(current + full, 0), rounded to the row's precision → written to the row's amount and default amount;
   - slip fields: retirement excess, women's rebate % applied, annual taxable amount += excess, income tax deducted till date = previous paid + amount, current month income tax = amount, future income tax deductions = structured + full − deducted till date, total income tax = deducted till date + future; recompute net pay.

Worked example (retirement cap). Basic 50,000/month, SSF member; yearly: SSF deduction 1,86,000, other taxable pay so that assessable = 7,80,000. HR entered cap: Max 5,00,000 and 33.333333 %. Cap = min(5,00,000, 2,59,999.997) = 2,59,999.997. SSF alone 1,86,000 → excess 0. Add a declared CIT of 1,00,000 → contributions 2,86,000 → excess ≈ 26,000 added back to taxable income before the slab.

Live-site state per our docs: no Declarations or Proofs and nobody ticked Women's Tax Rebate, so today only the SSF exemption reduces taxable income.

The manual override (slip fields Computed Income Tax, Override Income Tax, Income Tax (manual)) and the "tax history missing" warning belong to the monthly run — section 07.

---

### 6.11 Accounts setup for payroll

#### 6.11.1 Company defaults

- **Default Payroll Payable Account** = "Salary Payable" ledger of the company (live: 347301 - Salary Payable - {abbr}). The yearly setup fills it (and **Default Employee Advance Account** = "Staff Advance") **by account name, not code**, because codes differ between companies (Grihalaxmi's Salary Payable is 347201; its 347301 is a payable to another group company). Missing accounts are reported. Onboarding also sets 347301 if the company has none and the account exists.
- The payroll payable account must have **no Account Type**: standard HRMS refuses a Payroll Entry otherwise ("Account type cannot be set for payroll payable account …"). An install patch cleared the type on each company's default payroll payable account (the chart came typed "Payable" at NGN, "Liability" at NGG/NGK).
- Every assignment's Payroll Payable Account must be the same account, or the employee is silently left out of the Payroll Entry.
- Our docs note HRMS requires the Employee Advance account to be Receivable (several companies had it Payable) — a chart fix for the accountant, not code.

#### 6.11.2 Component accounts (per company, three columns)

Every component that appears on a slip needs one Accounts row per company that pays it; otherwise the payroll journal stops with HRMS's "Please set account in Salary Component …". The accountant's agreed baseline (a mapping routine exists, run by IT per company only after agreement; it is not applied by onboarding):

| Component | O/O account | S/D, F/P |
|---|---|---|
| Every Earning | 547101 - Salary Expenses - O/O | twins found by name (547102 S/D, 547103 F/P) |
| SSF (and an "Additional SSF" if present) | 347302 - SSF Payable | twins only if the chart has them (normally blank) |
| Income Tax | 348102 - 11112 TDS-Remuneration Income Tax | — |
| Salary Advance | 148003 - Staff Advance | — |
| Late Fine | 547101 - Salary Expenses - O/O (no fines-income account exists; a fine reduces salary cost) | twins |

Mapping routine rules: for each enabled component, pick the account above (with " - {abbr}" appended); skip if the company's chart lacks it; leave a row that already has an account; otherwise add/fill the company's row with O/O plus the S/D and F/P siblings. It was proven inside a rolled-back transaction: 87 NGI slips submitted and the journal balanced, crediting Salary Payable with exactly net pay. Per-allowance accounts (547104 HRA, 547130 Meal, etc.) are set by hand if the accountant wants them.

Install patches that copy accounts: Special Holiday Allowance, Dashain Allowance and Leave Encashment get Basic's row (all three columns) for every company lacking one; Leave Recovery gets Leave Encashment's rows; Salary Advance gets the company's employee advance account (O/O only).

Blank-column behaviour: no row for the company → journal stops; row with O/O blank → HRMS warns "Accounts not set for Salary Component …" and the journal stops; S/D or F/P blank → that section posts to O/O silently (split lost); S/D or F/P filled but an employee's department has no section → journal refused (section 07).

The journal itself (debits per section account, credits to SSF Payable, TDS, Staff Advance, Salary Payable) is section 07.

---

### 6.12 Company onboarding from the salary sheet (ours; developer-run routine, no UI)

Run by IT per company (key NGI / NGN / NGG / NGK plus the path of that company's monthly Excel sheet). Steps: set up the company, import the sheet, commit. Safe to run again.

**Setup company:** ensure the payroll payable account (6.11.1); ensure every component of 6.4.6 rows 1–20 exists (create missing ones with the listed abbr, type, PD, taxable = 1 for earnings / 0 for deductions, round 0, plus the listed flags; on existing components only Depends on Payment Days is corrected); build and submit "{KEY} Staff 83/84" as in 6.6.3 unless already submitted.

**Two pay models** (from the four sheets):
- *Initial-basic* (NGI, NGN): Basic Salary; HRA as a % of a separate Initial Basic; flat gas and education for those flagged; dearness and other per person; tea at the company rate (OLD staff), 40 for NEW staff, or none; SSF 20 % added / 31 % deducted.
- *Grade-scale* (NGG, NGK): basic + increments + grade is the scale; SSF 20 % / 31 % of that; fixed allowance, dearness, other allowance, fuel (and maintenance at NGK) per person; no HRA, gas, education; no employee codes on the sheet, only names.

**Profiles** (sheet tab, first data row, matching, columns, company rates):

| Key | Company | Model | Tab | First row | Match by | Rates |
|---|---|---|---|---|---|---|
| NGI | Nepal Gas Udhyog Pvt. Ltd. | initial-basic | Falgun salary | 5 | code | HRA 25 %, gas 1,690, education 2,780, tea old 235, tea new 40, meal 75 |
| NGN | Nepal Gas Udhyog (Narayani) Pvt. Ltd. | initial-basic | Falgun salary | 5 | code | HRA 27 %, gas 1,690.27, education 1,250, tea old 265, tea new 40, meal 75 |
| NGG | Nepal Gas Udhyog (Gandaki) Pvt. Ltd. | grade-scale | Falgun salary | 6 | name | meal 100 (10 holiday OT hours earned 200 of meal: two meals) |
| NGK | Nepal Gas Udhyog (Karnali) Pvt. Ltd. | grade-scale | Falgun sal | 5 | name | none (the sheet's Wages tab, labour at 754/day, is not imported: labour is paid in cash) |

Column letters: NGI code B, name C, department D, designation F, attendance I, initial basic M, basic N, HRA U, dearness V, other W, fuel X, gas Y, education Z, tea AE, SSF AJ. NGN code B, name C, department D, designation E, attendance H, initial basic L, basic M, HRA T, dearness U, other V, fuel W, gas X, education Y, tea AD, SSF AH. NGG name B, designation F, basic total K, grade O, fixed R, dearness S+T, other V, fuel W, SSF AF. NGK name B, designation E, basic total J, grade M, fixed P, dearness Q+R, other S, fuel T, maintenance U, SSF Y.

**Import, per sheet row** (rows from the first data row; must have a text name; code-matched sheets need a code containing a digit; name-matched sheets need a number in column A):
1. Match to an Active employee of the company (matcher below); unmatched names are reported.
2. If the employee has no department, set the sheet's department when it matches one of the company's leaf departments by normalised name, or a close spelling (similarity ≥ 0.85) — the department decides the payroll section (NGI's sheet spells "Genaral Management").
3. Assignment values: SSF Applicable = 1 if the SSF cell is a non-zero number. Initial-basic model: base = basic column, Initial Basic = its column, tea per the tea rule. Grade-scale: base = basic total + grade (taken from parts because the sheet's scale column is prorated for mid-month joiners).
4. Allowances: per-person columns (dearness, other, fuel, fixed, maintenance) with a non-zero amount → row at that amount; "at company rate" columns (HRA, gas, education) with any amount → row with blank rate (the sheet shows the outcome, not the flag; the assignment validate fills the structure's rate); Meal row (blank rate) for everyone if the company pays meal; Overtime row for everyone.
5. Tea rule: company without tea → no row; no attendance figure → usual rate; tea cell 0 → no row; tea ÷ attendance within 1 of the new-staff rate (40) → 40; else usual rate.
6. No base → note "no basic on the sheet — not assigned a salary".
7. Assign: skip if the employee already has a submitted assignment from the 83/84 year start or later; else create and submit an assignment from the fiscal year's first day with structure, NPR, base, variable 0, payroll payable account = company default, income tax slab = the company's submitted enabled slab with the latest effective date, the values and allowance rows.

Returns company, structure, matched count, created count, unmatched names, notes.

**Employee matcher** (client reason: NGN sheet codes drift one place from the system IDs from about NGN0035, and trusting the code put fifteen people on a neighbour's pay in October 2026): normalise names (strip leading title Mr/Mrs/Ms/Miss/Dr, keep only letters, lowercase). If the sheet code has digits, candidate ID = "{KEY}-EMP-{number padded to 5}"; accept it only if that employee's normalised name equals the row's or is similar ≥ 0.88. Else an exact unique normalised name match. Else accept a single close candidate (≥ 0.88) that maps to one employee. Otherwise unmatched.

**Check against sheet** (read-only, developer-run): for every matched employee with an assignment, make a full-month slip at a given posting date (default fiscal year start) inside a savepoint with commits suppressed, compare gross earnings and the SSF deduction with the sheet's regular-salary and SSF columns (NGI AD/AJ, NGN AC/AH, NGG X/AF, NGK V/Y) within 1 rupee, then roll back. Prints matches, differences (with payment days / total days) and names not found.

---

### 6.13 Employee pay-related fields (cross-reference)

Owned by section 01; listed here because pay reads them:

| Label | Fieldname | Read by |
|---|---|---|
| Overtime Eligible | `custom_ot_eligibility` | OT and meal eligibility (section 07) |
| Replacement Leave for Holiday Work | `custom_compensatory_leave` | holiday work rule (section 04) |
| Late Fine Exempt | `custom_late_fine_exempt` | late fine (section 07) |
| Women's Tax Rebate | `custom_womens_tax_rebate` | tax relief (6.10.3) |
| Department | `department` | payroll section (6.5) |
| SSF ID No., PAN | `custom_ssf_id_no`, `custom_pan` | reports (section 09) |

**The Employee holds no pay.** Our test suite asserts Employee has no `custom_dearness_allowance`, `custom_initial_basic`, `custom_ssf_applicable` or `custom_allowances` field.

---

### 6.14 Removed / superseded pieces (do NOT build)

| Item | Status | Replaced by |
|---|---|---|
| Allowance Category + Allowance Category Rate doctypes, `Employee.custom_allowance_category` | Deleted (patch kept as no-op) | Assignment Allowance rows |
| Employee Attendance Allowance child table (Employee "Attendance Allowances" / "Allowance Exceptions") | Deleted; rows moved to assignments | Assignment Allowance |
| Company Allowance / Company Allowance Item (never released) | Deleted | Allowance kinds |
| Employee pay fields (dearness, other, fuel, fixed, maintenance, HRA/Gas/Education ticks, initial basic, SSF applicable, Payroll Inputs section) | Deleted | Assignment fields/rows |
| `Salary Component.custom_default_rate`, `Salary Component Account.custom_default_rate` | Deleted | Structure Allowance Rates |
| `Salary Component.custom_threshold_hours` and condition "Working Hours >= Threshold" | Deleted (never implemented; paid nothing) | — |
| Meal fields "Holiday: Hours for 1 Meal" / "for 2 Meals" | Deleted (holiday = 2 meals on an authorised OT day) | rule in code (section 07) |
| Kind names "Fixed per Person", "Fixed Company Rate", "Per Hour (Overtime)" | Renamed to Monthly, Monthly, Per Overtime Hour | — |
| Structure Earnings "tag rows" for tea/meal/overtime | Removed | assignment rows / OT eligibility |
| Rate basis option "Daily Wage" and the Daily Wage component | Option dropped; component disabled | daily labour paid in cash outside payroll |
| Dashain Bonus doctypes | Removed (component kept) | festival payout (section 08) |

---

### Re-implementation checklist for this area

1. **Settings.** Set Payroll Settings: Payroll Based On = Attendance; half-day fraction 0.5; Include Holidays in Total Working Days = 1; Consider Unmarked Attendance As = Present; email template "Salary Slip (BS)" if blank. Create Nepal HRMS Settings (single, rdp_common_app) with Enable BS Month Payroll Engine = 1, Restrict to Nepal Companies = 1, Days per Month for Pay = 30, and the helper rules (engine-enabled test, pay-days getter, paid-share function).
2. **30-day proration.** In the BS salary slip class, implement the fixed-month proration of 6.3 (unpaid days × monthly ÷ 30, restore real days afterwards). Make the hourly-basic and leave-encashment divisors read component/leave-type override → 30 → BS month days.
3. **Department section.** Add Department Payroll Section (Admin & Accounts / Marketing / Plant), seed by name.
4. **Salary Component fields.** Add the Allowance section, Festival section, Attendance-Driven Rule section with every field, option list and depends-on of 6.4.2, on the Overview tab after Disabled. Add S/D and F/P columns to the Accounts child and relabel `account` "Admin & Accounts (O/O)".
5. **Salary Component validate + form script** (6.4.4, 6.4.5).
6. **Components.** Create the components of 6.4.6 with the exact abbreviations and flags (Basic = B; Income Tax with Variable Based On Taxable Salary, round 1; SSF exempt; SSFA/SSF PD off; Late Fine, Overtime, Special Holiday type rules; Special Holiday Rate 200; Salary Advance, Leave Recovery). Configure Dashain Allowance and Leave Encashment if the client has them. Set Is Tax Applicable on every earning. Decide Tea's Pay on Holiday and Load/Unload's PD with the client (known discrepancies).
7. **Structure Allowance Rate child + Salary Structure fields** (Allowance Rates section/table allow-on-submit; Daily Wage check). Implement the structure validate and the before-update-after-submit rate guard with a "salary revision in progress" bypass flag; add the Allowance picker filter.
8. **Assignment Allowance child + Salary Structure Assignment fields** (Pay Details: Initial Basic, SSF Applicable default 1; Allowances table). Implement "current assignment", the full-month amount rule, the assignment validate (blank rate ← structure rate; 0 refused), the two whitelisted endpoints and the form script (prefill on structure change for drafts; per-row rate fill; alert when no structure).
9. **Structures.** Build "{ABBR} Staff 83/84" per paying company with the five formula rows and the Allowance Rates of 6.6.3; payment account = payroll payable.
10. **Income tax masters.** Create Payroll Periods "{FY} - {ABBR}"; add `custom_women_rebate_percent` (allow on submit, no default) to Income Tax Slab; build and submit "Nepal {FY} - {ABBR}" slabs from a per-year table (83/84 rows and 10 % rebate) with the `not custom_ssf_applicable` condition on row 1; implement the "slab in force on a date" lookup and the refuse-if-missing guards; point every assignment at its slab.
11. **Tax reliefs.** Add the exemption-category fields, Employee Women's Tax Rebate tick (+ female-only validate), slip read-only fields; implement the apply-tax-reliefs slip hook exactly as 6.10.3, placed after the monthly-allowance hook and before the manual override. Seed no figures.
12. **Accounts.** Set company default payroll payable and employee advance accounts by account name; clear the payable account's Account Type; fill component Accounts rows per company (baseline mapping or the accountant's per-allowance accounts), using the sibling-by-name rule for S/D and F/P; copy Basic's rows to Special Holiday / Dashain / Leave Encashment, Leave Encashment's to Leave Recovery.
13. **Salary Assignment Upload** doctype, child, template download endpoint, file reader, per-row in-memory validation, submit/cancel and form UI (6.8).
14. **Salary Revision** doctype, two children, validate order, allowance planning, monthly-increase and arrears formulas (paid share + attendance re-count), Get Employees, submit (new dated assignment with the effective-date slab, dearness handling, arrears Additional Salary with full tax, structure rate raise under the bypass flag) and cancel (conditional rate restore) — 6.9.
15. **Onboarding routine** (optional, for loading a company from its Excel sheet): profiles, matcher, import and the read-only check against the sheet (6.12).
16. **Tests to carry over as spec:** attendance kind sets its flags; allowance refused in structure earnings; rate-list checks; submitted rate changes only by revision; another company's section account refused; assignment table checks; blank row takes the structure's rate; Employee holds no pay; rate list alone pays nobody; Raise Rate moves only people at the structure's rate and cancel restores it; Add/Stop/Change Rate (−1,700 example); 30-day proration identical in 29–32-day months; OT hour 187.50 off a 30,000 basic; paid share 25/30 cases; women's rebate needs the tick, not just gender, and blank slab % gives none.
