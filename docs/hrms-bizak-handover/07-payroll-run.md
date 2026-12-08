## 07. Monthly payroll run

This section covers one month's salary run from start to finish. HR picks a BS month on a Payroll Entry. The month's attendance-driven pay (tea, meal, overtime, late fine), advance instalments and leave recovery are posted as Additional Salary. Then the salary slips are made by HRMS and finished by the Bikram Sambat (BS) salary slip class plus our own validate hooks. Last come payment days, income tax, the daily breakdown and net pay, then submission, the accrual journal posted by payroll section, and the bank entry.

Who owns what, used throughout this section:

| Marker | Meaning |
|---|---|
| **[HRMS]** | Standard HRMS 15.x behaviour that we rely on and did not change. HRMS 15.59.0 is installed on the bench; older notes mention 15.49.x. |
| **[RDP]** | Lives in `rdp_common_app`, our shared Nepal app: the BS salary slip class, Nepal HRMS Settings, Nepal BS Period. The group app never edits it. |
| **[OURS]** | Customisation in the group app (avinashgroup_app). |

Boundaries. These topics belong to other sections and are only cross-referenced here:
- Salary components, structures, assignments, allowance kinds and rates, tax slabs, accounts set-up, Payroll Settings and Nepal HRMS Settings field definitions: **06**.
- Attendance capture and the attendance fields this engine reads: **02**.
- Shift measurement (late minutes, early exit, half-day rule): **03**.
- Overtime Sheets, settlement of hours, special-holiday allowance rules: **04**.
- Leave balances, encashment pricing, settlement balance: **05**.
- Special payouts (Dashain Allowance and Leave Encashment payout entries), arrears and year-end: **08**.
- Reports (salary statement, tax and SSF deposit), payslip print format and email template: **09**.

Calendar note. Every "month" here is a **BS month**. The fiscal year runs Shrawan to Ashadh and is named like `83/84`, meaning Shrawan 2083 to Ashadh 2084. A BS month is 29 to 32 AD days long. AD dates are stored. BS labels ("Bhadra 2083") and mitis ("2083-05-12") are mirrors of them.

---

### 7.1 The run at a glance

```
HR: Payroll Entry → New → Company → click a month on the BS month calendar → Save
   validate: payout check → fill dates/accounts/employees from Fiscal Year + BS Month
             → HRMS validate → warnings (attendance missing, tax history missing)
             → BS period guard → BS miti mirrors
HR: Create Salary Slips  (this SUBMITS the Payroll Entry)
   before_submit: readiness check (assignment + payroll section for everyone) → warnings → HRMS checks
   on_submit [HRMS] → Create Salary Slips [OURS override]:
        readiness check → PREPARE PAYROLL INPUTS (tea/meal/OT/late fine, advances, leave recovery)
        → HRMS creates one draft Salary Slip per employee (queued above 30 employees)
            each slip: BS slip class (BS dates, payment days, 30-day proration, BS tax months)
                       → our validate hooks in fixed order (allowances, tax reliefs, tax override,
                         period guard, daily breakdown, BS mitis)
HR: review drafts (salary statement report, open slips, override tax if needed, re-save)
HR: Submit Salary Slip
   [OURS override]: readiness check → PREPARE PAYROLL INPUTS again → re-save every draft slip
                    → recovery cap (no slip below zero; shortfalls logged and shown)
   [HRMS]: submit each slip (net ≥ 0) → ONE accrual Journal Entry (expense split by section [OURS])
           → JV Type / Document No filled [OURS] → email slips
Accounts: set Payment Account → Update → Make Bank Entry [OURS guard → HRMS draft Bank Entry]
```

Inputs are posted at two points: when the slips are created, and again just before they are submitted. Attendance is often corrected between those two moments. The second posting replaces the first, so the slips always carry the latest attendance.

---

### 7.2 Settings this run reads

Full definitions are in section 06. These are the values the run depends on, and what each one changes here.

#### 7.2.1 Nepal HRMS Settings (single doctype) [RDP]

| Label | Fieldname | Type | Default | Value the group runs on | Effect in this section |
|---|---|---|---|---|---|
| Enable BS Month Payroll Engine | `process_payroll_in_nepali_month` | Check | 0 | 1 | Switches on the BS salary slip class (7.13) and the BS period guard (7.6.4). Off means standard AD months. |
| Restrict to Nepal Companies Only | `restrict_to_nepal_companies` | Check | 1 | 1 | With this ticked, the BS engine applies only to companies whose Country is Nepal. |
| Days per Month for Pay | `pay_days_per_month` | Int | 0 | 30 (set by a patch only when blank; a value HR already set is kept) | **30** means one day always costs the monthly amount ÷ 30. That covers the slip's absence cut, the hourly wage behind overtime and the late fine, leave recovery/encashment pricing, and arrears. **0** means divide by the BS month's own length (29 to 32). |

"Is BS payroll enabled for company X" means the engine checkbox is on AND (restrict is off OR the company's country is Nepal).

#### 7.2.2 Payroll Settings (HRMS single) — values relied on [HRMS settings, values chosen by us]

| Setting | Value | Why it matters here |
|---|---|---|
| Payroll Based On (`payroll_based_on`) | Attendance (set by a patch) | Absences and half days come from Attendance rows. The "attendance missing" warning runs only under this value. |
| Fraction of Daily Salary for Half Day (`daily_wages_fraction_for_half_day`) | 0.5 (set by a patch) | A Half Day whose `half_day_status` is Absent costs 0.5 day. |
| Include Holidays in Total no. of Working Days | 1 (site config) | Holidays are paid days. |
| Consider Unmarked Attendance As | Present (site config) | A day with no Attendance at all is **paid**. A month with no attendance pays in full and carries no tea, meal, overtime or late fine, which is why the warning in 7.6.1 exists. |
| Consider Marked Attendance on Holidays | 0 | An Absent or Half Day row on a holiday costs nothing. |
| Email Salary Slip to Employee / Email Template | 1 / "Salary Slip (BS)" | Slips are emailed when submitted (section 09). |
| Process payroll accounting entry based on employee | 0 | One payable line per journal. |

#### 7.2.3 Per-component settings the engine reads (defined in 06)

These custom fields on Salary Component steer the attendance engine. Option lists are given here so the rules below can be read on their own.

| Label | Fieldname | Options / type | Used for |
|---|---|---|---|
| Is Attendance Driven | `custom_is_attendance_driven` | Check | Puts the component in the engine. |
| Condition Type | `custom_condition_type` | Select: Status = Present, Status = Half Day, Worked on Holiday, Worked on Special Holiday, Meal Entitlement, Authorised Overtime, Late Time, Early Entry Before, Late Stay After, Late Arrival After | The day rule (7.7.5). |
| Unit | `custom_unit` | Per Day / Per Hour / Flat per Period | How a matching day counts. Ignored for overtime, late fine, meal and special holiday. |
| Attendance Month | `custom_attendance_month` | Same as Salary (default) / Previous Month | Which BS month's attendance is counted. |
| Pay on Holiday | `custom_pay_on_holiday` | Pay (default) / Do Not Pay | Whether a Status = Present or Status = Half Day component pays on a holiday worked. |
| A Half Day Counts As | `custom_half_day_counts` | Full Day (default) / Half Day / Not At All | Status = Present components only. |
| Rate Basis | `custom_rate_basis` | Fixed Rate (default) / Hourly Basic × Multiplier | Hourly Basic × Multiplier prices the component off the person's basic. |
| Multiplier | `custom_rate_multiplier` | Float, default 1 | Used with the hourly basic. Overtime ignores it and always uses 1.5. |
| Rate: Days per Month | `custom_rate_days_per_month` | Float | Overrides the days used for the hourly wage, for this component only. |
| Rate: Hours per Day | `custom_rate_hours_per_day` | Float | Overrides the 8 hours, for this component only. |
| Time Offset (Hours) | `custom_time_offset_hours` | Float | Meal threshold (1.5 h); threshold for the Early/Late conditions. |
| Max Meals per Day | `custom_max_per_day` | Int | Meal cap (2). |
| Only OT-Eligible Staff | `custom_ot_eligible_only` | Check | Restricts the component to employees ticked OT Eligible. |
| Special Holiday Rate | `custom_special_holiday_rate` | Currency | Flat per-day rate for Worked on Special Holiday (200 at setup). |
| Is Allowance / Allowance Kind | `custom_is_allowance` / `custom_allowance_kind` | Check / Select | An allowance is paid only to people with a row for it on their assignment. |

Typical live configuration (data, not code):

| Component | Type | Condition | Rate | Notes |
|---|---|---|---|---|
| Tea & Conveyance | Earning | Status = Present | person's row (NGI 235, NGN 265; new staff 40) | Pay on Holiday is set per site (one site Do Not Pay, the user guide says Pay). Half day counts Full Day. |
| Meal | Earning | Meal Entitlement | person's row (75; NGG 100) | Offset 1.5 h, max 2, OT-eligible only. |
| Overtime | Earning | Authorised Overtime | hourly basic × 1.5 | Rate Basis Hourly Basic × Multiplier. No row needed on the assignment. |
| Late Fine (named "late comers deduction" at NGI) | Deduction | Late Time | hourly basic × 1 per hour, i.e. per minute basic ÷ 30 ÷ 8 ÷ 60 | Applies to everyone except Late Fine Exempt staff. |
| Daily Wage | Earning | Status = Present | — | **Disabled.** Daily labour is paid in cash outside payroll (decided 2026-10-08). |

---

### 7.3 Payroll Entry: custom fields [OURS]

All fields are added by patches. Standard HRMS fields (company, posting date, start/end, payroll frequency, payable account, cost centre, employees table, payment account, validate attendance and so on) keep their HRMS behaviour except where this section says otherwise.

| Label | Fieldname | Type | Options / default | Placement | Properties | Read by |
|---|---|---|---|---|---|---|
| Month | `custom_month_calendar` | HTML | — | after `select_payroll_period` | — | The form draws the clickable month calendar here (7.4.1). |
| Fiscal Year | `custom_fiscal_year` | Link → Fiscal Year | — | after Month | in list view, standard filter; **hidden on the form** (the calendar sets it); description "e.g. 83/84: Shrawan 2083 to Ashadh 2084." | Date filling, calendar, reports |
| Month (BS) | `custom_bs_month` | Select | blank + `04 - Shrawan`, `05 - Bhadra`, `06 - Ashwin`, `07 - Kartik`, `08 - Mangsir`, `09 - Poush`, `10 - Magh`, `11 - Falgun`, `12 - Chaitra`, `01 - Baisakh`, `02 - Jestha`, `03 - Ashadh` (fiscal order, two-digit BS month number + name) | after Fiscal Year | in list view, standard filter; hidden on the form | Date filling, payout month check |
| Posting Date (BS) / Start Date (BS) / End Date (BS) | `custom_posting_miti` / `custom_start_miti` / `custom_end_miti` | Data | — | beside the AD fields | Bound to the Nepali date picker on the desk; rewritten from AD on every validate | Display |
| Payout | `custom_payout_type` | Select | blank / Dashain Allowance / Leave Encashment | after `company` | in list view, standard filter. Description: "Blank: the month's salary. Dashain Allowance or Leave Encashment: pays only that, on slips of its own with the tax it causes, and its own journal and bank entry." | Section 08. A **blank Payout is the monthly salary run described here.** |
| Yearly Payments | `custom_yearly_payments_section` | Section Break | — | after `deduct_tax_for_unsubmitted_tax_exemption_proof` | — | — |
| Pay Dashain Allowance | `custom_pay_dashain` | Check | — | in Yearly Payments | read-only; shown only when Payout = Dashain Allowance | 08. A monthly entry clears it (7.6.5). |
| Festival Component | `custom_festival_component` | Link → Salary Component | picker limited to components ticked Festival Allowance and not disabled | | depends on / mandatory when Payout = Dashain Allowance | 08 |
| Count Service To (Cut-off) | `custom_festival_cutoff` | Date | — | | shown when Payout = Dashain Allowance; "Ghatasthapana, or the payment date. Blank: the month's last day." | 08 |
| Settle Leave | `custom_pay_leave_encashment` | Check | — | | Hidden when Payout = Dashain Allowance; read-only (auto-ticked) when Payout = Leave Encashment. Description: "Year end (Ashadh) and anyone relieved this month. On the month's salary: leave taken beyond what was earned is deducted. On a Leave Encashment payout: leave left is paid." | On a monthly entry it triggers **leave recovery** (7.9). |
| (column break) | `custom_yearly_payments_cb` | Column Break | | | | |
| Dashain Payroll Adjustment | `custom_festival_adjustment` | Link → Payroll Adjustment | — | | read-only, allow on submit, shown only when set | 08 |
| Payroll Inputs Log | `custom_payroll_inputs_log` | Small Text | — | | read-only, allow on submit, no copy. "What each run posted: tea, meals, overtime, late fines, advances, leave recovery; on a payout, the Dashain or the encashment." | Audit trail of every input posting (7.7.2). |

Patch order note. An earlier patch labelled the Settle Leave field "Settle Leave (encash or recover)". The special-payout patch runs later and relabels it "Settle Leave" with the description above. The final state is "Settle Leave".

---

### 7.4 Choosing the month [OURS]

#### 7.4.1 The form (Payroll Entry client script)

Why. HR runs "Bhadra's salary", not "17 August to 16 September". Asking for an AD posting date and deriving the month from it caused the "Bhadra paid on 2 Ashwin became an Ashwin payroll" error (see 7.6.4). So the entry is made by choosing **Fiscal Year + Month (BS)**, and everything else is derived.

Behaviour:

1. **Setup / onload.** The plain Fiscal Year and Month (BS) fields are hidden at once. The Festival Component picker is filtered to festival allowances that are not disabled.
2. **New entry, no month yet (onload).** The form calls a whitelisted server method that returns the **default month** (7.4.3), sets Fiscal Year + Month (BS), shows the dates and draws the calendar.
3. **The month calendar** (in the Month HTML field, redrawn on refresh and on changes to company, fiscal year or month):
   - Header: "‹ previous FY" button, the title "Fiscal Year 83/84" with the subtitle "Choose the month to pay", and a "next FY ›" button. A button is disabled when no such fiscal year exists (only fiscal years that are not disabled count, in start-date order).
   - Twelve tiles in fiscal order, Shrawan first. Each tile shows the English month name (Shrawan, Bhadra, …), the Nepali name in Devanagari (साउन, भदौ, असोज, कात्तिक, मंसिर, पुस, माघ, फागुन, चैत, बैशाख, जेठ, असार) with the BS year, and the AD range ("17 Aug – 16 Sep").
   - Badge: **Paid** (green) if a submitted Payroll Entry exists for that company and month; else **Draft** (orange) if a draft exists; else **Running** (blue) if the month is the one running today. Cancelled entries are ignored, and so is the entry being edited.
   - Links to each existing entry for the month.
   - The chosen tile has a highlighted border. **Future months** (start after the running month) are faded and cannot be clicked. On a submitted or cancelled entry no tile can be clicked.
   - Tooltip: "Not started yet", or "Dates from Nepal BS Period", or "Dates from the Nepali calendar".
   - Clicking a month that already has entries asks: "{Month} {year} already has payroll entry {names}. Make another one for it?". Only Yes proceeds. Clicking sets Fiscal Year + Month (BS) and marks the form dirty.
   - Without a company, the calendar says "Choose the company first."
4. **Showing the month.** After a pick, the form asks the server for the month's dates: Nepal BS Period first (company row, then global row), else the Nepali calendar. It writes start date, end date, posting date (= end date), payroll frequency = Monthly and the three mitis **straight onto the document without firing change events**, so HRMS's own date handlers cannot recompute AD-month dates. A reply that arrives after the user has picked another month is discarded.
5. **Locking.** Once Fiscal Year and Month (BS) are both set, `posting_date`, `start_date`, `end_date` and `payroll_frequency` are read-only.
6. **Company defaults on the client.** HRMS fills the payable account, cost centre and currency only when the company is *changed*. A new entry opened with the default company would have them blank, and the form would refuse Save on the mandatory account. So the form fills any of the three that are blank from the Company (Default Payroll Payable Account, Cost Center, Default Currency) and keeps a value already chosen.

Co-existing script [RDP]. `rdp_common_app` also registers a Payroll Entry script. 300 to 600 ms after a change to posting date, payroll frequency or company, it sets start/end to the BS period of the posting date and shows a blue alert "BS Period: …". With the group script, posting date and frequency are locked once a month is picked. Both scripts resolve the same month on a company change, and the server recomputes all dates on save anyway. The RDP script therefore only matters on an old-style entry with no BS month.

#### 7.4.2 Server fill on save (Payroll Entry validate, first step after the payout check)

Trigger. Payroll Entry validate, **drafts only**, with a company and with both Fiscal Year and Month (BS) set.

Rule → effect:
1. The month text is normalised to the canonical option (`"6"`, `"06 - Ashwin"` and `"Ashwin"` all become `06 - Ashwin`).
2. BS year: a fiscal year opens on Shrawan 1. Shrawan to Chaitra take the fiscal year's opening BS year, and Baisakh to Ashadh take the next one (83/84 Baisakh = 2084). The opening BS year is the BS year of the Fiscal Year's start date. An unknown fiscal year throws "Fiscal Year {0} not found."
3. Period lookup **by month**: a Nepal BS Period Month row for (company, BS year, BS month), the most recently modified first; else a global row (blank company); else the Nepali calendar.
4. Set `start_date`, `end_date`, `posting_date = end_date` (the BS month's last day), `payroll_frequency = Monthly`, `currency` = company default currency, `exchange_rate = 1`. Set `payroll_payable_account` and `cost_center` from the Company only when blank.
5. If there is still no payable account → **blocker**: "Set Default Payroll Payable Account on Company {company}, or choose one on this entry."
6. The employee list is refilled (Get Employees, 7.5.5) when it is empty, or when the entry is not new and its `start_date` changed (joiners and leavers depend on the month).

Why posting date = month end. The salary slip derives its month from the posting date (7.13), and the accrual journal then sits in the month it belongs to.

#### 7.4.3 Default month for a new entry

Rule. Take the end date of the company's latest non-cancelled Payroll Entry and use the BS month of the day after it. That month is never later than the month running today. A company with no payroll yet gets the **last finished month** (the month before the running one).
Why. Using "last finished month" alone opened a new entry on Bhadra after Bhadra had been paid (October 2026 audit).
Returns fiscal year, BS year, month option and label.
Test spec. With the clock moved far ahead, the default is the month after the last payroll. On the last payroll's own end date, the default is that same month: never past the running month.

#### 7.4.4 BS miti mirrors

Trigger: validate on Payroll Entry (and on Salary Slip, Leave Application, Employee). Each `custom_*_miti` is written from its AD field as `YYYY-MM-DD` in BS. A date outside the converter's range leaves that one miti blank. Any failure is logged and never blocks the save. On Salary Slip it also writes `custom_bs_month` = "{BS month name} {BS year}" of the slip's **end date** ("Bhadra 2083").

---

### 7.5 The Payroll Entry class override [OURS over HRMS]

The group app replaces the Payroll Entry controller class with a subclass of HRMS's. Only the methods below change. Everything else is HRMS.

#### 7.5.1 validate (order)

1. **Payout check** (7.6.5).
2. **Fill from BS month** (7.4.2).
3. **HRMS validate**: `number_of_employees` = rows in the employees table; status Draft / Submitted / Cancelled.
4. Only on a new entry or a changed `start_date`: **missing attendance warning** (7.6.1; skipped when Payout is set), then **tax history warning** (7.6.2).
5. doc_events on validate, in registration order: audit fields, **BS period guard** (7.6.4), **BS mitis** (7.4.4), then the global "*" hooks (document numbering, dynamic approval; see sections 01 and 09).

#### 7.5.2 before_submit (Create Salary Slips submits the entry)

1. **Readiness check** (7.6.3). This blocks, and it runs before anything is posted.
2. Missing attendance warning (monthly entries only), then tax history warning.
3. HRMS before_submit:
   - the duplicate-slip check (our version, 7.5.6);
   - the payroll payable account must have **no Account Type** ("Account type cannot be set for payroll payable account {0}, please remove and try again"; a patch blanked it on each company's default);
   - if **Validate Attendance** is ticked and any employee has unmarked days → "Cannot submit. Attendance is not marked for some employees."

#### 7.5.3 on_submit → Create Salary Slips [HRMS calls our override]

HRMS on_submit sets the status to Submitted and calls Create Salary Slips. The same method is also the whitelisted retry button after a failure. Our override:
1. Runs the readiness check again.
2. **Prepare Payroll Inputs** with stage label "Slips created" (7.7).
3. On a payout entry only: drop employees with nothing due (section 08).
4. HRMS slip creation: it builds the slip arguments (dates, **posting date**, payroll entry, currency, exchange rate, tax-proof flags). **More than 30 employees** sets status "Queued" and runs the creation as a background job ("Salary Slip creation is queued. It may take a few minutes"). Otherwise it runs inline. Employees who already have a non-cancelled slip for this entry and these dates are skipped. Any exception rolls back **all** slips of the batch and writes the error on the entry (status Failed, "Salary Slip creation failed. You can resolve the issue and retry creation.").

Why inputs are posted here. Late fine, tea, meals, overtime, advances and leave recovery reach a slip only as Additional Salary. When they were left to a separate button they were forgotten: one slip went out without its late fine and tea. Posting them while making the slips means every slip is created with them.

#### 7.5.4 Submit Salary Slip [OURS override, then HRMS]

1. Readiness check.
2. **Prepare Payroll Inputs** again, stage "Slips submitted". This picks up attendance corrected since creation.
3. **Refresh draft slips**: re-save every draft slip of this entry with permissions ignored. Posting replaces Additional Salary, and a draft still pointing at a replaced row could not be submitted.
4. Monthly entries only: **recovery cap** (7.10). Shortfalls are written to the log and shown in an orange "Collect Outside Payroll" dialog. A payout slip carries no recoveries.
5. HRMS submission: draft slips of the entry with no journal yet. More than 30 are queued. For each slip, net pay < 0 means it is left unsubmitted; otherwise it is submitted, and a ValidationError leaves it unsubmitted. If at least one slip was submitted: make **one accrual Journal Entry** for the submitted slips (7.17), email them, then set `salary_slips_submitted = 1` and status Submitted. **Any other exception rolls back everything, every slip submission included**, and logs the failure on the entry.

#### 7.5.5 Get Employees (fill employee details) [OURS replaces HRMS's filter]

Same query as HRMS: employees on submitted salary structures matching company, currency, timesheet flag and frequency, filtered by the optional branch / department / designation, with match conditions ignored. The difference is that only people already holding a **submitted slip of the same kind** (monthly vs a given payout) for exactly these dates are left out. HRMS drops anyone with *any* slip for the dates, so a payout entry made after the month's salary, or the salary made after a payout, found nobody. Duplicates are removed, and withheld salaries are flagged as in HRMS. If nobody is found, HRMS's own method runs and throws its detailed "No employees found" message.

Slip kind filter. A monthly run compares only with slips whose `custom_payout_type` is not set. A payout run compares only with slips of the same payout type.

#### 7.5.6 Duplicate slip check (validate existing salary slips)

Refuses if any employee on the entry has a non-cancelled slip **of the same kind** with exactly the same start and end date. Message (HRMS wording): "Salary Slip already exists for {employees} for the given dates" + "Reference: {links}", title "Duplicate Entry". So a second monthly run for the same month works only for people not yet slipped (user guide: second run for someone left out).

#### 7.5.7 Make Bank Entry [OURS guard, then HRMS]

Payment Account is allow-on-submit. The button sent only the form's unsaved value, so ERPNext crashed with a TypeError, and nothing stopped a non-bank account (one entry held the gas stock account). Blockers, checked on the **saved** value:
- No Payment Account → "Choose the Payment Account and press Update to save it, then make the bank entry."
- Account Type not Bank or Cash → "Payment Account {0} is a {type} account. Salary is paid from a Bank or Cash account." ("untyped" when blank).

Then HRMS builds a **draft** Journal Entry, voucher type Bank Entry: credit the payment account with the total of the submitted slips' net (earnings − deductions, paisa included, not `rounded_total`), debit the payroll payable account referencing the Payroll Entry. Accounts reviews and submits it. Its JV Type is filled by 7.17.3.

#### 7.5.8 Accrual journal grouping

See 7.17.

---

### 7.6 Warnings and blockers before slips are made [OURS]

#### 7.6.1 Missing attendance (warning)

Trigger: validate (new entry or changed start date) and before_submit, drafts only, with dates and employees. Monthly entries only (no Payout). Active only when Payroll Settings `payroll_based_on` = Attendance.
Rule. Count the employees on the entry with **no submitted Attendance at all** between start and end.
Effect. An orange message titled "Attendance missing": "{n} of {m} employees have no submitted attendance between {start} and {end}. Their unmarked days count as **{Present}**, and they get no tea, meal, overtime or late fine. Mark the attendance first unless this is intended."
Why a warning and not a refusal: until devices are live there may be no attendance anywhere, and HR may knowingly pay a full month. Both Bhadra 2083 payrolls ran with no attendance, paying everyone in full with no attendance pay, and nothing said so.
Limitation: one marked day for a person silences the warning for that person.

#### 7.6.2 Tax history missing (warning)

Trigger: same moments as 7.6.1, all entry types.
Rule. Find the company's Payroll Period containing the entry's start date. If the start date is the period's first day, or there is no period, there is nothing to check. For each employee:
- start counting at the later of the period start and the joining date;
- add up the days covered by the employee's **submitted monthly slips** (no payout type) in the period that end before this start date;
- the employee is fine if covered days ≥ days from that starting point to this start date;
- the employee is also fine if their submitted assignment in force on the start date **begins inside the period** and has a non-zero **Taxable Earnings Till Date** or **Tax Deducted Till Date** (HRMS reads these openings only from an assignment starting inside the year).

Effect: an orange "Tax history missing" message naming the employees (up to 10, then "and N more"). It asks HR to enter, on each person's assignment for this year, **Taxable Earnings Till Date** (taxable pay after SSF) and **Tax Deducted Till Date**, both editable after submit.
Why. HRMS taxes the year as submitted slips + assignment opening + this month projected. A month paid outside the system (Shrawan 2083 was paid from Excel) is in none of those, so every later slip under-deducts (an audit found 1,730 a month instead of about 2,487).

#### 7.6.3 Readiness check (blocker)

Trigger: before_submit, Create Salary Slips, Submit Salary Slip.
Rule, for every employee row:
1. Slip start = the month's first day, or the joining date if the person joins inside the month. There must be a **submitted Salary Structure Assignment with From Date ≤ slip start**. If one exists but starts later: "{name}: salary assignment starts {date}; it must start on or before {slip start}". If none exists: "{name}: no submitted salary assignment".
2. If **any** non-disabled Salary Component has a Marketing or Plant account for this company (that is, the company posts by section), the employee's Department must have a **Payroll Section**: "{name}: Department {dept} has no Payroll Section", or "{name}: no Department".

Effect. One refusal listing everyone: "Nothing was posted. Fix these, or remove the people from the Employees table, then try again:" followed by a bulleted list, titled "Payroll cannot run yet".
Why. HRMS finds these one at a time and deep in the run. Slip creation stops at the first person with no assignment, and submission stops at the journal for the first person with no section. By then the month's tea, overtime and fines are posted and the entry reads Failed with one name. Checking first keeps the run all-or-nothing.

#### 7.6.4 BS period guard (blocker) [OURS, active only when BS payroll is enabled for the company]

Payroll Entry side (validate, after the class validate). The entry's start and end must equal the BS month **containing its posting date**, found **by date**: Nepal BS Period for that date (company first, then global), else the calendar. Otherwise it throws, titled "Posting date is in another BS month": "This entry pays {Bhadra 2083} ({start} – {end}) but is posted on {date}, which is in {Ashwin 2083}. Every salary slip takes its month from the posting date, so the slips would be {Ashwin 2083} slips. Post it inside {Bhadra 2083} — for example on its last day, {end}."

Salary Slip side (validate). A slip made by a Payroll Entry must have the **same start date** as its entry. Otherwise it throws, titled "Slip and payroll entry disagree on the month": "Salary slip covers {month} but its payroll entry {name} pays {month}. Fix the entry's posting date." A slip without a Payroll Entry is not checked.

Why. The BS slip class always recomputes a slip's dates from its posting date (7.13). Paying Bhadra on 2 Ashwin used to produce Ashwin slips (Ashwin's days, attendance and allowance rows) under an entry that still said Bhadra. The guard only refuses; it never moves dates.

Edge case. The date fill (7.4.2) looks a month up **by month**, while the guard looks it up **by date**. If a Nepal BS Period record moves a border so that the two disagree, the guard refuses the entry the calendar just filled. This cannot happen while no BS Period records exist.

#### 7.6.5 Payout check (first step of validate)

- Payout set: untick Validate Attendance; tick Pay Dashain only for Dashain Allowance; tick Settle Leave only for Leave Encashment. The rest is section 08.
- Monthly entry (blank Payout) with Pay Dashain ticked (left over from the old flow): it is cleared, and an orange message titled "Dashain not paid on the salary" says: "Dashain is paid on its own slips now: make a Payroll Entry for this month with Payout = Dashain Allowance."
- With Pay Dashain ticked: the Festival Component must be ticked Festival Allowance ("{0} is not a festival allowance (tick Festival Allowance on the Salary Component)"), and the component's pay month must match the entry's month ("{0} is paid in {month}; this entry is for {month}. Change the month.").

---

### 7.7 Prepare Payroll Inputs [OURS]

#### 7.7.1 What it posts

Everything a slip reads that is not on the structure or assignment. All of it is posted as **submitted Additional Salary** dated inside the month, so HRMS picks it up when it builds or re-saves the slip. Nothing is committed separately: it runs inside HRMS's submit or slip call, which commits or rolls back everything together.

Monthly entry (blank Payout), in this order:
1. The **attendance engine** (7.8): tea, meal, overtime, late fine, special holiday allowance.
2. **Advance recovery** (7.9).
3. **Leave recovery**, only if Settle Leave is ticked (7.9.4).

Payout entry: only the payout (Dashain adjustment or leave encashments), see section 08.

There is **no separate button** in the current form. The inputs are posted by Create Salary Slips and Submit Salary Slip. A whitelisted server method still exists for posting them on demand: it checks the caller can read the entry and create Additional Salary, refuses a cancelled entry ("Cannot calculate allowances for a cancelled Payroll Entry."), runs the engine and advance recovery, refreshes draft slips, commits, and returns counts. A Guest call is refused (test spec). Some messages elsewhere (punch correction, leave from report) still tell the user to "Run Prepare Payroll Inputs on its Payroll Entry". In practice that now means pressing Submit Salary Slip, which re-posts.

#### 7.7.2 Payroll Inputs Log

Every posting appends one line to `custom_payroll_inputs_log` without changing the entry's modified time:

`{yyyy-MM-dd HH:mm} {stage} by {user}: {text}`

Stages: "Slips created", "Slips submitted", "Not due" (payout entries), "Recoveries cut to the pay".

Monthly text, parts joined by "; ":
- "{n} attendance lines: tea / meal / overtime {sum of earnings}, late fines {sum of deductions}"
- "{n} advance instalments"
- "{n} skipped (Error Log)", if any
- "{n} already paid, left as they are", if any
- with Settle Leave: "Leave recovery: {people} people, total {amount}", or "Leave recovery: not before {start}, the month's first day" when run before the month has begun.

Example: "2026-10-15 12:26 Slips created by hr@…: 212 attendance lines: tea / meal / overtime 1,04,960.00, late fines 5,375.40; 3 advance instalments".

On a site without the log field, the line is added as an Info comment on the entry instead, so posting never fails.

---

### 7.8 The attendance engine [OURS]

#### 7.8.1 Inputs

- The entry's start date, end date and company. The **payroll date** of everything posted = the entry's **end date** (the BS month's last day).
- Components: every Salary Component with Is Attendance Driven = 1 and not disabled.
- Employees: the entry's employee rows. With none, it falls back to the stored child rows.
- **Already paid**: employees with a **submitted monthly slip** (no payout type) covering the payroll date are removed from the run and reported as "already paid". The lines on a submitted slip cannot be replaced, and trying only filled the Error Log.

#### 7.8.2 For each employee × component: gates

1. **Does the person get it at all?**
   - Late Time, Authorised Overtime and Worked on Special Holiday: always yes at this gate.
   - A component ticked Is Allowance: yes only if the person's **submitted assignment in force on the end date** has an Allowances row for it, and that row's Effective From is blank or ≤ the end date. **No row, not paid.**
   - Any other attendance component: yes only if it appears in the Earnings or Deductions of the person's salary structure. The structure row is a tag; its amount and formula are blanked on structure save.
2. **Eligibility.**
   - OT-only: Authorised Overtime always, and any other component ticked Only OT-Eligible Staff except Late Time and Worked on Special Holiday. Skip anyone whose Employee **OT Eligible** (`custom_ot_eligibility`) is unticked (policy 2.2: admin and officers take replacement leave instead).
   - Late Time and Late Arrival After: skip anyone ticked **Late Fine Exempt** (`custom_late_fine_exempt`), the managers NGI's sheet rated 0.
3. **Attendance period.** The entry's own dates, or for Attendance Month = Previous Month, the whole previous BS month (Bhadra's payroll counts Shrawan's attendance).
4. **Rate** (7.8.4). No rate means nothing is paid.
5. **Quantity**: the sum of the day rule (7.8.5) over the person's **submitted** Attendance rows in the period. With Unit = Flat per Period (not overtime, late fine, special holiday or meal), the quantity is 1 if any day matched, else 0.
6. **Amount** = quantity × rate, rounded to 2 decimals, never negative. A quantity ≤ 0 gives amount 0.

#### 7.8.3 The hourly wage

```
hourly basic = assignment base ÷ D ÷ H
  D = component's "Rate: Days per Month", else Nepal HRMS Settings "Days per Month for Pay" (30),
      else the attendance period's own length in days (29–32)
  H = component's "Rate: Hours per Day", else 8
assignment base = "base" of the latest submitted Salary Structure Assignment with From Date ≤ period end
```

If D is 0 it throws "Cannot work out the hourly wage for {employee}: no month length given". Every assignment base is a **monthly** basic; daily-wage labour is outside payroll.

Why 30. Since 2026-11-25 the group pays on a fixed 30-day month, as the client's Excel sheets did (Basic / 30 / 8), so an absent day, a half day and an overtime hour are priced off one day's value. Before that the hourly wage used the BS month's real length (from 2026-10-12), and before that 30 again.

#### 7.8.4 Rate rules

| Component | Rate |
|---|---|
| Authorised Overtime | hourly basic × **1.5** (hard-coded, the Labour Act's rate; the component's Multiplier and Rate Basis are ignored). With no assignment, no rate. |
| Late Time (always), or any component with Rate Basis = Hourly Basic × Multiplier | hourly basic × Multiplier (blank = 1), **unrounded** (rounding the rate first drifts the amount by a paisa). A late minute therefore costs basic ÷ 30 ÷ 8 ÷ 60. |
| Otherwise, when the person's assignment row has a non-zero Rate | that Rate (tea 235/day, meal 75/meal). |
| Worked on Special Holiday, no row rate | the component's Special Holiday Rate (one group-wide amount, 200 at setup). |
| Anything else | none, so not paid. |

The same overtime rate function feeds the Monthly Attendance BS report's O.T. Rate and O.T. Amount, so the report and pay never disagree.

#### 7.8.5 The day rule, by Condition Type

"Present statuses" = every Attendance status option except Absent, On Leave and Half Day (in practice Present and Work From Home). A status added later is picked up automatically.

Holiday gate (first): for Status = Present and Status = Half Day components, on a row flagged **Worked on Holiday** (`custom_worked_on_holiday`), if Pay on Holiday = Do Not Pay → 0. A blank value reads as Pay.

| Condition | Day quantity |
|---|---|
| Status = Present | Present status → 1 day (or `working_hours` if Unit = Per Hour; 1 if Flat). Half Day → per "A Half Day Counts As": Full Day → 1 (client policy 2026-09-21: whoever comes gets the day), Half Day → 0.5, Not At All → 0. Otherwise 0. |
| Status = Half Day | 1 if the status is Half Day. |
| Worked on Holiday | Holiday flag set and status present or Half Day → 1 day / hours. |
| Worked on Special Holiday | Holiday flag set, status present or Half Day, **and** the date is a Holiday row ticked **Special Holiday** on the employee's holiday list (own list, else the company default) → **1** (a half day on Dashain still counts; never by the hour). Paid on top of overtime. Rules in section 04. |
| Meal Entitlement | See below. |
| Authorised Overtime | The sum of `worked_hours` over **submitted Overtime Sheet** rows for this employee and date with entitlement **Overtime**. The hours are settled exactly, to the second, with no rounding (section 04). |
| Late Time | 0 if the day is **Late Excused** (`custom_late_excused`; the minutes stay visible in reports but are not charged). Otherwise (late-arrival minutes + early-exit minutes) ÷ 60, where each is the whole minutes of `custom_late_entry` / `custom_early_exit` in seconds (floor of seconds ÷ 60). **Zero on a holiday and on a Half Day.** Only full working days are fined: more than two hours late already makes a Half Day (policy 1.2), and fining the same minutes again would charge twice. Always in hours, whatever Unit says. Measurement: section 03. |
| Early Entry Before / Late Stay After / Late Arrival After | Seconds of `custom_early_entry` / `custom_late_exit` / `custom_late_entry`; 0 if ≤ 0 or below Time Offset. Late Arrival After is also 0 if excused, on a holiday, or on a Half Day. Gives 1 day, or hours if Per Hour. Not used in live data. |

Meal Entitlement, per day. A meal is part of overtime the company asked for, not of coming early or staying late on one's own (user rule 2026-10-09):
- the status must be present or Half Day;
- the employee must be OT Eligible;
- a **submitted Overtime Sheet** must name them **on that date** with entitlement **Overtime** (a row is enough, even before its hours are settled);
- on a **holiday** (row flagged Worked on Holiday): meals by hours worked from first IN to last OUT, exact (7:53 is under 8): **8 h or more → 2; 6 h or more → 1; less → 0**;
- on a **working day**: 1 meal if `custom_early_entry` ≥ Time Offset (1.5 h), plus 1 if `custom_late_exit` ≥ Time Offset. A blank offset gives 0;
- the total is capped at Max Meals per Day (2) when set.

Test spec, with offset 1.5 h on an authorised working day: early 100 min + late 105 min → 2; early 100 + late 30 → 1; 60 + 60 → 0. Holiday: 11 h → 2, 7.99 h → 1, 8 h → 2, 6 h → 1, 5.5 h → 0. Same punches without a sheet → 0. Not OT eligible → 0. Sheet entitlement Replacement Leave → 0.

#### 7.8.6 What it writes: one Additional Salary per employee × component × month

| Field | Value | Why |
|---|---|---|
| employee, company, salary_component | — | |
| type | the component's Type (Earning if blank) | |
| amount | quantity × rate, 2 dp | |
| payroll_date | entry end date | inside the slip's period |
| is_recurring | 0 | |
| overwrite_salary_structure_amount | 0 | |
| deduct_full_tax_on_selected_payroll_date | **1 for earnings**, 0 for deductions | A one-off is taxed in the month it is paid. Left to HRMS's default, a labourer's 7,068.75 month drew 6 of tax instead of the sheet's 1% (70.69). |
| `custom_source` | "Nepal HRMS Attendance Allowance" | Marks the engine's own rows so a re-run can replace them without touching hand-made rows. |
| `custom_quantity`, `custom_rate` | quantity and rate | OT hours, meals and late hours for the salary sheet. |
| docstatus | **submitted** | A draft Additional Salary is invisible to the slip: the first full run produced slips with no tea at all. |

Permissions are ignored on insert and submit (the caller's rights are checked at the entry points).

#### 7.8.7 Re-running (idempotency)

For each employee × component, **before** pricing the new amount:
1. Find this engine's earlier non-cancelled rows (same employee, component and payroll date, tag = engine tag).
2. Delete any **draft** slip line that links them. A draft slip still linking a deleted row could never be saved again ("Could not find Additional Salary"); the slip's next save adds the new line.
3. Cancel a submitted row, then delete it.
4. If the new amount is 0, record the removal as "cleared" and post nothing. A corrected attendance, a stopped allowance or a lost eligibility must not leave the old figure paid.
5. Otherwise post the new row.

Hand-typed Additional Salary (any other tag) is never touched.

Error handling. Each employee × component runs inside its own database **savepoint**. The savepoint name is the employee and component with every non-alphanumeric character replaced by "_", cut to 60 characters ("Tea & Conveyance" once broke the SQL). On any error it rolls back to the savepoint, records the pair as **skipped** with its reason, writes an Error Log titled "Nepal HRMS Attendance Allowance: {employee}/{component}", and continues. If anything was skipped, an orange alert says "{n} record(s) skipped (see Error Log for details)."

Test spec. Two Present days post one Tea row. After both days are changed to Absent, a re-run leaves **zero** live Tea rows and reports Tea as cleared. A person already paid is reported in `already_paid`, with nothing created or skipped.

#### 7.8.8 Draft slip refresh helpers

- Refresh an entry's draft slips: re-save every draft slip of the Payroll Entry (permissions ignored). Submitted slips are never touched.
- Refresh slips covering a date for a set of employees: re-save their draft slips whose period contains the date. Used by Payroll Adjustment and Leave Encashment, which post one Additional Salary after the slips exist.

#### 7.8.9 Holiday flag on Attendance (input the engine depends on)

`custom_worked_on_holiday` is set on Attendance validate: 1 if the date is a Holiday row on the employee's holiday list (own, else company default). Editing a Holiday List re-flags Attendance on the changed past dates. There is also a whitelisted bulk recompute for a date range, which needs Attendance write permission. A submitted slip is never recalculated by these. Details: sections 01 and 02.

---

### 7.9 Advance and leave recovery [OURS]

#### 7.9.1 Employee Advance custom fields

| Label | Fieldname | Type | Placement | Description |
|---|---|---|---|---|
| Recovery from Salary | `custom_recovery_section` | Section Break | after `repay_unclaimed_amount_from_salary` | shown only when Repay Unclaimed Amount from Salary is ticked |
| Monthly Instalment | `custom_monthly_instalment` | Currency | | "Taken from each month's salary until nothing is outstanding. Blank takes the whole balance in one month." |
| (column break) | `custom_recovery_cb` | Column Break | | |
| Recover From | `custom_recover_from` | Date | | "A date in the first BS month to deduct in. Blank starts with the next payroll run." |

Property setter: Repay Unclaimed Amount from Salary defaults to **1**.

Component "Salary Advance" (created by a patch if missing): Type Deduction, no Depends on Payment Days, Remove if Zero Valued, **not** exempt from income tax (repaying a loan does not lower taxable pay), not attendance driven. Its Accounts row per company is the company's Default Employee Advance Account, else "148003 - Staff Advance - {abbr}". Section columns stay blank.

#### 7.9.2 The rule

Trigger: Prepare Payroll Inputs on a monthly entry, after the attendance engine.

1. Skip employees whose monthly slip for the month is already submitted.
2. **Leaving** = relieving date inside the payroll month.
3. **Clear the month**: for the remaining employees, cancel every submitted Additional Salary with this payroll date tagged "Advance Recovery", first deleting draft slip lines that link it. Cancelling hands the amount back to the advance's balance (HRMS). Without the line deletion, a draft slip would hit "Cannot link cancelled document".
4. **Open advances**, oldest first (posting date, then creation): submitted, Repay from Salary ticked, paid amount > 0, status not Claimed / Returned / Cancelled.
5. For each advance:
   - not leaving and Recover From later than the payroll date → skip;
   - re-read `return_amount` (step 3 changed it); **outstanding = paid − claimed − returned**; skip if ≤ 0;
   - **amount = outstanding if leaving**, else min(instalment, outstanding). A blank instalment means outstanding;
   - post a submitted Additional Salary: component Salary Advance, Deduction, amount (2 dp), payroll date = month end, `ref_doctype` Employee Advance, `ref_docname` the advance, tag "Advance Recovery", notes "Instalment on {advance}: {amount} of {outstanding} outstanding" or "Leaving this month: the whole {outstanding} outstanding on {advance}".
6. HRMS adds the Additional Salary to the advance's `return_amount` on submit and takes it back on cancel. The advance's status follows. **[HRMS]**

There is no savepoint per advance, so one failure aborts the call.

Test spec. An advance of 50,000 with instalment 5,000 posts 5,000 for a staying employee and 50,000 for a leaver.

#### 7.9.3 In the journal

A deduction whose Additional Salary references an Employee Advance is posted by HRMS against the advance account, with the employee as party and the advance as reference. It is not re-keyed by section.

#### 7.9.4 Leave recovery (Settle Leave on a monthly entry)

Runs only if Settle Leave is ticked, and only once the month has begun ("not before {start}…" otherwise). For each settlement falling in the month (a relieving date in the month, or a leave allocation ending in it) whose settlement balance is below zero:
- days short × per-day rate;
- per-day rate = assignment base ÷ (the Leave Type's encashment days per month, else Days per Month for Pay = 30, else the BS month's days);
- posted as a submitted "Leave Recovery" deduction tagged "Leave Recovery", with `ref_doctype` Leave Allocation, quantity and rate stored;
- people with a submitted slip are left out, and a re-run replaces its own rows.

Example: −3 days at base 30,000 ÷ 30 = 1,000/day → 3,000 deducted. Balance rules: section 05.

---

### 7.10 Recovery cap [OURS]

Why. In the month someone leaves, the whole advance, and leave taken beyond what was earned, can exceed the month's pay. HRMS will not submit a slip whose net pay is negative, so one such person used to stop the whole entry.

Trigger: Submit Salary Slip on a monthly entry, after inputs are re-posted and drafts refreshed, before HRMS submits.

Rule, for each draft slip of the entry with net pay < 0:
1. over = −net pay (2 dp).
2. Candidate rows: deduction rows with an Additional Salary and amount > 0 whose tag is **"Leave Recovery"** or **"Advance Recovery"**, cut in that order: leave recovery first, then advance. A cut advance stays owed on the advance; a cut leave recovery is lost unless HR collects it.
3. For each row: cut = min(over, row amount). Replace the Additional Salary: delete draft slip lines linking it, cancel it, and if the new amount (old − cut) is > 0, copy it as a new submitted row with the new amount. The quantity is recomputed as new amount ÷ rate when a rate is stored, and the note gets "Cut from {old} to {new}: the last slip could not bear more. Collect the rest outside payroll." Record a shortfall {employee, name, component, cut}. Stop when over reaches 0.
4. Reload and re-save the slip.

The cut is made on the Additional Salary, not on the slip row, because the advance balance is kept from the Additional Salary. **Only these two sources are ever cut.** Tea, fines, tax and SSF are what the month owes.

Effect: a log line "Recoveries cut to the pay: collect outside payroll: {name} ({id}): {amount} of {component}; …" and an orange dialog titled "Collect Outside Payroll": "These recoveries were more than the slip could pay, so the slip takes what it can. Collect the rest outside payroll:" followed by the lines.

Test spec:
- A leaver with a 90,000 advance and a negative slip: after the cap, net pay = 0, the shortfall is on Salary Advance only, taken + shortfall = 90,000, and the advance's `return_amount` = taken.
- With a 10,000 advance and a 60,000 leave recovery, where the overage is below 60,000: only Leave Recovery is cut (by exactly the overage), net = 0, and the 10,000 advance line stays whole.

Worked example: an advance of 50,000 with 20,000 returned leaves 30,000 owed, and the person leaves this month, so 30,000 is posted. If the slip nets 12,000 before the advance, it would go to −18,000. The cap cuts the recovery to 12,000, net = 0, "collect 18,000 outside payroll" is shown, and the advance still shows 18,000 outstanding.

---

### 7.11 Additional Salary: custom fields and hooks

| Label | Fieldname | Type | Placement | Properties | Meaning |
|---|---|---|---|---|---|
| Source | `custom_source` | Data | after `amended_from` | read-only | The automation tag: "Nepal HRMS Attendance Allowance", "Advance Recovery", "Leave Recovery". Blank for hand entries and Payroll Adjustment rows. |
| Payout | `custom_payout_type` | Select (blank / Dashain Allowance / Leave Encashment) | after Source | read-only, standard filter | Section 08. |
| Quantity | `custom_quantity` | Float | after `amount` | read-only | "Days, meals or hours counted from attendance". |
| Rate | `custom_rate` | Currency (options currency) | after Quantity | read-only | |

Hooks (validate): the leave-encashment marker (section 05/08), then the payout tag. An **earning** whose component is ticked Festival Allowance, or which comes from a Leave Encashment, is tagged with its payout and set **disabled = 1**, because HRMS's slip reads only enabled Additional Salary. That keeps it off the monthly slip, and a recurring payout row is refused. on_submit: the encashment back-link (section 05).

How HRMS puts them on the slip [HRMS]. Every submitted, enabled Additional Salary for the employee whose payroll date falls in the slip's period (or recurring rows covering it) becomes a slip row with `additional_salary` set, `default_amount` 0, `additional_amount` = amount, **not prorated**. The full-tax flag decides its tax treatment (7.15).

---

### 7.12 Payroll Adjustment (custom doctype) [OURS]

Purpose. The month's one-off amounts entered the way the salary sheet does them: one document per company and month, one row per employee and component (SST, extra income tax, an advance, a load/unload allowance, a bonus). Submitting creates and submits the Additional Salary records; cancelling takes them back. Nothing is calculated, except on a draft made by the Dashain payout (section 08), whose rows carry their working.

Doctype: **Payroll Adjustment**. Submittable, track changes, naming by series `PADJ-.YYYY.-`. Permissions: HR Manager and System Manager (create, write, submit).

| Label | Fieldname | Type | Options | Mandatory | Properties / description |
|---|---|---|---|---|---|
| Series | `naming_series` | Select | `PADJ-.YYYY.-` | yes | default `PADJ-.YYYY.-` |
| Company | `company` | Link | Company | yes | in list; defaults to the user's default company on a new form |
| Payroll Date | `payroll_date` | Date | | yes | in list; "A date inside the BS month being paid — the slip for that month picks these up" |
| (column break) | `column_break_main` | Column Break | | | |
| BS Month | `bs_month` | Data | | | read-only, in list; set on validate to "{BS month name} {BS year}" of the payroll date, blank if conversion fails (never blocks) |
| Payroll Entry | `payroll_entry` | Link | Payroll Entry | | read-only; "Set when a Payroll Entry button made this draft; its draft slips are refreshed on submit" |
| Made By | `source` | Data | | | read-only |
| Service Counted To | `cutoff_date` | Date | | | read-only, shown only when set |
| Reason | `reason` | Small Text | | | |
| Adjustments | `rows_section` | Section Break | | | "One row per employee and component: SST, income tax, an advance recovery, a bonus" |
| Adjustments | `adjustments` | Table | Payroll Adjustment Row | yes | |
| Totals | `totals_section` | Section Break | | | |
| Earnings | `total_earnings` | Currency | | | read-only |
| (column break) | `column_break_totals` | Column Break | | | |
| Deductions | `total_deductions` | Currency | | | read-only, in list |
| Amended From | `amended_from` | Link | Payroll Adjustment | | read-only |

Child table **Payroll Adjustment Row** (istable):

| Label | Fieldname | Type | Options | Mandatory | Properties |
|---|---|---|---|---|---|
| Employee | `employee` | Link | Employee | yes | in list; picker: this company, status Active |
| Name | `employee_name` | Data | | | read-only, in list, fetched from employee |
| Component | `salary_component` | Link | Salary Component | yes | in list; picker: **not attendance driven**, not disabled (an attendance component typed here would sit beside what the engine paid) |
| Amount | `amount` | Currency | | yes | in list |
| Note | `note` | Data | | | |
| Additional Salary | `additional_salary` | Link | Additional Salary | | read-only; set on submit |
| How it was worked out | `computed_section` | Section Break | | | shown only when Basic is set; "Filled by a computing button (Dashain Allowance). Amount = Basic × Factor, never more than Basic." |
| Date of Joining | `date_of_joining` | Date | | | read-only |
| Basic | `base_amount` | Currency | | | read-only, in list; "One month's basic on the cut-off date (salary assignment base)" |
| (column break) | `column_break_computed` | Column Break | | | |
| Service Days | `service_days` | Int | | | read-only, in list; "Days from joining to the cut-off" |
| Days in Year | `year_days` | Int | | | read-only |
| Factor | `prorate_factor` | Float | | | read-only, in list; "1 for a full year; otherwise service days ÷ days in year" |

Validate:
- (employee, component) appears once: "Row {n}: {name} already has a {component} row — put the whole amount on one line".
- The employee's company equals the document's: "Row {n}: {name} belongs to {company}".
- Amount > 0: "Row {n}: amount must be more than zero".
- If Basic is set, amount ≤ Basic: "Row {n}: {amount} is more than {name}'s basic of {basic}; it is capped at 100 %".
- BS Month is set, and totals are computed by component Type (Earning goes to Earnings, everything else to Deductions).

on_submit: for each row, insert and submit an Additional Salary with employee, company, component, amount, payroll date, currency = the company's default, overwrite structure amount 0, **full tax in its own month for earnings**, notes = row note or "From {name}". Write its name back on the row. Then re-save the listed employees' **draft slips covering the payroll date**.

on_cancel: cancel each linked submitted Additional Salary, then refresh the same draft slips.

A festival-allowance row is automatically tagged as a Dashain payout and kept off the monthly slip (7.11).

---

### 7.13 Slip creation and the BS salary slip class [RDP over HRMS]

A slip created by a Payroll Entry receives employee, posting date (= the entry's posting date = month end), start/end, payroll entry, company, currency and exchange rate. Override precedence: the Salary Slip class is replaced by `rdp_common_app`'s BS class. Only one app's class override can win, which is why every group-app slip customisation is a **doc_event hook, not a class**.

#### 7.13.1 Methods the BS class replaces (each falls back to HRMS when BS payroll is disabled for the company)

| HRMS step | BS behaviour |
|---|---|
| Date details | Company resolved (from the Employee if blank). Start and end = the BS month containing the **posting date**: a Nepal BS Period record covering the date (company first, then global), else the auto-calculated Nepali calendar month. Runs on **every** validate, so the slip's period always follows its posting date. |
| Working days | HRMS runs first (LWP, absences, half-absent days). Then **total working days = days in the BS month of the start date (29 to 32)**, and **payment days = days employed in this BS month − leave without pay − absent days**, where employed = from max(start, joining) to min(end, relieving) inclusive, never below 0. Holidays count as paid. |
| Amount based on payment days (proration) | The total is temporarily set to the BS month length. If **Days per Month for Pay** is set (30): unpaid = max(total − payment days, 0); proration uses total = 30 and payment days = max(30 − unpaid, 0). So **amount = monthly × (30 − unpaid) ÷ 30**. Otherwise payment days ÷ BS month days. The slip keeps its true total and payment days for reports. |
| Taxable earnings projection | `remaining_sub_periods` = the number of BS months from the slip's start to the Payroll Period end, **counting both ends**: Shrawan 12, Bhadra 11, Ashwin 10 … Ashadh 1. Set before HRMS projects the future and the CTC. The relieving date is ignored. |
| validate | HRMS validate, then a log line only. |

Why the fixed 30. The same absent day cost Basic 30,000 ÷ 29 = 1,034.48 in Poush and ÷ 32 = 937.50 in Ashadh, and overtime moved with it. The client wants one day's value in every month (user, 2026-11-25). Dividing payment days by 30 directly would have paid one absence in full in a 32-day month, so the rule is "cut unpaid days at monthly ÷ 30".

Test spec, base 30,000 with Days per Month for Pay = 30, for month lengths 29, 30, 31 and 32:
- 0 unpaid days pays 30,000, even in a 32-day month;
- 1 unpaid day pays 29,000;
- 0.5 unpaid pays 29,500;
- 31 unpaid pays 0;
- the slip still shows the true (total, payment) days;
- the overtime rate is 30,000/30/8 × 1.5 in both a 29- and a 32-day month;
- a component's own Rate: Days per Month (26) still wins.

The paid share used to re-price a paid slip is 1 − unpaid ÷ 30: (32, 32) → 1, (32, 27) → 25/30, (29, 24) → 25/30.

#### 7.13.2 What HRMS does on the slip that we rely on [HRMS]

- Withholding, active employee, date and duplicate-slip checks.
- On a new slip: the latest submitted assignment on an active structure; its rows are copied. The assignment for formulas is the one with From Date ≤ the actual start date (joining date if later); none → throw.
- Structure rows are evaluated twice, with prorated data (`amount`) and with full-month data (`default_amount`). Formula scope: assignment fields, slip fields, Employee fields (later ones win on a name clash) and component abbreviations. A Depends on Payment Days row is prorated.
- Additional Salary rows are added (7.11).
- Gross, deductions, income tax (7.15), loans (none installed), net pay, year-to-date, month-to-date and leave balances.

Live structures (data): Basic = `base`, prorated. **SSF Addition = `B * 0.20 if custom_ssf_applicable else 0`**. **SSF = `B * 0.31 if custom_ssf_applicable else 0`**. Late Fine (tag, no formula). **Income Tax** (variable based on taxable salary, round to the nearest integer). `B` is the **prorated** Basic, so SSF follows absences. SSF Addition and SSF are not themselves Depends on Payment Days (that would prorate twice). `custom_ssf_applicable` comes from the **assignment**. SSF meaning: employer 20% + employee 11% = 31% deposited. The 20% is shown as an earning and taxed, and the 31% is taken as one exempt deduction, so the net effect on take-home is −11% of B.

Tax flags: every earning taxable; SSF exempted from income tax; Late Fine and Salary Advance neither (they do not lower taxable pay); overtime and late-fine components are **refused** the exempt tick on component save.

---

### 7.14 Salary Slip validate chain, in exact order

A slip save (insert, re-save, refresh, or the re-validate during submit) runs:

| # | Event | Owner | What |
|---|---|---|---|
| 0 | before_validate | OURS | **Slip payout type**: a draft slip with a Payroll Entry copies the entry's Payout into `custom_payout_type` (blank for monthly). |
| 1 | controller validate | RDP → HRMS | 7.13: BS dates, working/payment days, structure rows, Additional Salary, 30-day proration, BS tax months, tax, net pay. |
| 2 | validate hook | OURS | Audit fields (created/modified by). |
| 3 | validate hook | OURS | **Payout slip builder**: only for a payout slip (section 08). It cuts the slip to the payout and its tax, and throws "{name} has no {payout} to be paid between {start} and {end}." titled "Nothing to pay" when nothing is due. A monthly slip is left alone. |
| 4 | validate hook | OURS | **Fixed allowances** (7.14.1). Skips payout slips and non-drafts. |
| 5 | validate hook | OURS | **Tax reliefs** (7.15.3). Skips payout slips. |
| 6 | validate hook | OURS | **Income tax override** (7.15.4). |
| 7 | validate hook | OURS | **BS period guard**, slip side (7.6.4). |
| 8 | validate hook | OURS | **Daily breakdown** (7.16). |
| 9 | validate hook | OURS | **BS mitis** + Salary Month (BS) (7.4.4). |
| 10 | "*" validate | ERPNext / OURS | Global hooks (numbering, dynamic approval: none configured for Salary Slip). |

HRMS and RDP register no Salary Slip doc_events. Why the order matters: 5 and 6 read the tax row produced by 1 and by 4's recalculation, and 8 needs the final net pay. **Any new hook that changes amounts must run before the tax reliefs**, or tax and the breakdown are computed on stale figures. The code comment calls the daily breakdown "last"; in fact the miti mirror (9) is registered after it, which is harmless because it changes no amount.

#### 7.14.1 Fixed allowances from the assignment [OURS]

Why. Every person has their own mix of allowances (27 combinations across 195 people, October 2026), so allowances are rows on the person's assignment, not structure formulas. They go on the slip as ordinary (non-additional) rows, so that HRMS **projects them over the rest of the year for tax** and prorates them by payment days. A monthly Additional Salary would be taxed as a one-off and under-tax.

Rule (draft slips with a structure and an employee only):
1. Wanted amounts, from the submitted assignment in force on the slip's **end date** (latest From Date ≤ end), rows whose Effective From is blank or ≤ end:
   - **Monthly** kind → the row's Rate;
   - **% of Initial Basic** kind → assignment `custom_initial_basic` × Rate ÷ 100;
   - each rounded to 2 dp; zero amounts dropped.
2. Managed set = wanted allowances ∪ earning rows already on the slip (without `additional_salary`) whose component kind is Monthly or % of Initial Basic.
3. Drop managed earning rows no longer wanted (an allowance removed from the assignment leaves the draft on its next save).
4. For each wanted allowance, add or update the earning row with `default_amount` = full-month amount. HRMS's row update **prorates** it if the component has Depends on Payment Days.
5. Rerun HRMS's full net-pay calculation, so gross, tax and net include the rows.

The rows are rebuilt on **every** save. Earlier code skipped the rebuild when the amounts were unchanged, which left these rows at the old proration after an absence was marked (13,635 instead of 12,755.32). Test spec: after two Absent days are marked and the slip is re-validated, each Monthly allowance amount ≈ default × payment ÷ total (on a 30-day base, × (30 − unpaid) ÷ 30), and gross = sum of rows.

Test spec: own rate on the slip (DA 7,380), structure rate copied onto the row when the assignment rate was blank (1,500), HRA 25% of 20,000 = 5,000, all prorated with Basic's ratio, none flagged additional, a monthly allowance raises annual taxable by at least rate × 11, and the structure's rate list alone pays nobody.

A structure's Preview Salary Slip does not run validate, so it shows structure lines only.

---

### 7.15 Income tax

#### 7.15.1 Pieces (set-up in 06)

- Payroll Period per company, `{FY} - {abbr}`, matching the fiscal year (2026-07-17 → 2027-07-16). No period → no tax.
- Income Tax Slab per company, `Nepal 83/84 - {abbr}`, read **from the assignment**. Allow tax exemption = 1, standard exemption 0, Women Rebate Percent (`custom_women_rebate_percent`) = 10.
- One deduction component "Income Tax", variable based on taxable salary, round to the nearest integer, on every structure.

FY 83/84 slab (Finance Act 2083: one schedule for everyone):

| From | To | % | Condition |
|---|---|---|---|
| 0 | 10,00,000 | 1 | `not custom_ssf_applicable` |
| 10,00,001 | 15,00,000 | 10 | |
| 15,00,001 | 25,00,000 | 20 | |
| 25,00,001 | 40,00,000 | 27 | |
| 40,00,001 | (none) | 29 | |

The first band is the 1% **Social Security Tax (SST)**, waived for SSF contributors. HRMS skips a band whose condition is false, so one Income Tax component yields either SST or the progressive tax. "SST" is not a component (an old SST component is disabled).

#### 7.15.2 What HRMS computes [HRMS, with RDP's month count]

```
previous taxable  = taxable earnings − exempt deductions on submitted slips of this payroll period
                    that lie wholly before this slip's start, + assignment opening (Taxable Earnings Till Date,
                    only from an assignment starting inside the period)
current structured = this slip's taxable non-additional earnings (prorated) − this slip's exempt deductions
future structured  = the same at FULL month (default amounts) × (remaining_sub_periods − 1)
current additional = this slip's Additional Salary earnings
total_taxable      = previous + current + future + current additional + other income − declared exemptions
without_full_tax   = total_taxable − additional earnings flagged "full tax"
slab(x)            = for each band whose condition holds: (min(x, to) − from + 1) × % (open top band: x − from + 1)
structured tax     = slab(without_full_tax)
this month         = (structured tax − tax already deducted this period incl. opening) ÷ remaining_sub_periods
                     + [slab(total_taxable) − structured tax]   (only if any full-tax additional)
row                = max(0, this month), rounded to the rupee by the component
```

The "+1" in each band is HRMS's own arithmetic: 1% of 4,00,000 comes out as 4,000.01.

#### 7.15.3 Tax reliefs [OURS] (validate step 5)

Skipped on payout slips, on slips with no tax row or slab, and when neither relief applies. A slip neither rule touches is left exactly as HRMS made it. **No figure lives in code**: a blank field means the relief is off (user, 2026-09-29).

1. **Retirement cap** (Income Tax Act s.63). Categories = active Employee Tax Exemption Categories ticked `custom_is_retirement_contribution`. None means no cap.
   - Contributions = previous exempt deductions (previous taxable before exemption − previous taxable) + this slip's exempt deductions (at payment days) + the full-month exempt figure × (⌈remaining⌉ − 1) + **declared** CIT/PF paid directly (the submitted Declaration for the period, or the Proof when HRMS uses proofs, rows in the retirement categories).
   - Assessable = total_taxable + declared exemptions + the three exempt parts.
   - Cap = the lowest of each category's Max Amount and assessable × `custom_cap_percent_of_income` ÷ 100. No figure entered means no cap.
   - **Excess** = max(contributions − cap, 0).
   - Every exempt deduction counts as a contribution, which is why overtime and late fine may never be exempt.
2. **Women's rebate** (Schedule 1, 1(10)): fraction = slab percent ÷ 100, only for an Employee with gender Female **and** Women's Tax Rebate (`custom_womens_tax_rebate`) ticked. HR ticks it because gender cannot tell whether she has other income. Ticking it on a non-female Employee is refused: "Women's Tax Rebate is only for female employees. {name} is recorded as {gender}."
3. Recompute:
```
structured = slab(without_full_tax + excess) × (1 − rebate)
current    = (structured − previous tax paid) ÷ remaining_sub_periods   (remaining 0 is treated as 1)
full_addl  = slab(total_taxable + excess) × (1 − rebate) − structured     (only if full-tax additional earnings exist)
row        = max(current + full_addl, 0) at the field's precision (NOT re-rounded to the rupee)
```
4. Write `custom_retirement_excess` = excess and `custom_women_rebate` = rebate %. Add the excess to `annual_taxable_amount`. Set tax deducted till date = previous + row, current month tax = row, future deductions = structured + full_addl − till date, total income tax = till date + future. Recompute net pay.

Defaults on the live site: cap 5,00,000 or 33.333333% of assessable income; rebate 10%.

Worked relief example (from the reference). Female SSF member with the rebate, Ashwin, remaining 10, monthly earnings 2,15,000 with SSF 46,500, arrears 10,000 (full tax), declaration 68,000. Then total_taxable 19,64,000, and HRMS alone gives 13,794. Retirement contributions 5,58,000 against a cap of 5,00,000 give excess 58,000. With the rebate: structured = slab(20,12,000) = 1,52,400 × 0.9 = 1,37,160; current = (1,37,160 − 22,860) ÷ 10 = 11,430; full_addl = 1,54,400 × 0.9 − 1,37,160 = 1,800; **row 13,230**.

#### 7.15.4 Manual override [OURS] (validate step 6)

- If the slip has a tax row (a deduction with variable based on taxable salary), `custom_income_tax_computed` = its amount, which includes the reliefs.
- If **Override Income Tax** is ticked: the row amount and default amount = **Income Tax (manual)** (zero allowed, meaning no tax this month), additional amount 0, net pay recomputed. With no tax row and a non-zero manual amount, a row is appended from the first deduction component with variable based on taxable salary. With no such component: "No income tax Salary Component is set up, so it cannot be overridden."
- Next month HRMS subtracts tax actually deducted, so the year corrects itself.
- The breakup fields are not updated by the override. The payslip prints a note that accounts set the tax.

Why. The computed figure is a projection. Accounts often knows better: a previous employer's income, a late declaration, an auditor's figure.

---

### 7.16 Daily Breakdown and Salary Slip Day [OURS]

Why. A slip shows monthly totals. An employee asking "why is my tea 2,115 and not 2,350?" had no answer on the slip. The table reconciles to the slip **by construction**, never by a second calculation.

Child doctype **Salary Slip Day** (istable, every field read-only):

| Label | Fieldname | Type | Options | In list |
|---|---|---|---|---|
| Line | `line_type` | Select | Day / Month End | |
| Miti | `miti` | Data | | yes |
| Date | `date` | Date | | |
| Day | `weekday` | Data | | |
| Attendance | `attendance` | Data | | yes |
| Paid Day | `paid_day` | Float | | |
| Fixed Pay | `fixed_pay` | Currency | currency | yes |
| Earned | `earned` | Currency | currency | yes |
| Deducted | `deducted` | Currency | currency | yes |
| Detail | `detail` | Small Text | | yes |
| Day Total | `day_total` | Currency | currency | |
| Balance | `balance` | Currency | currency | yes |
| Currency | `currency` | Link | Currency | hidden |

On Salary Slip: Section Break "Daily Breakdown" (`custom_daily_breakdown_section`, collapsible, after `base_total_in_words`), then Table "Daily Breakdown" (`custom_daily_breakdown`, Salary Slip Day, read-only). Description: "Each day of the month: attendance, that day's share of fixed pay, tea, meals, overtime and late fine, and the running balance; then SSF, tax and other monthly lines, ending at the net pay. Filled automatically on save."

Trigger: Salary Slip validate (step 8). It skips cancelled slips and slips without employee or dates. A payout slip gets an empty table. It is rebuilt on every save and frozen at submit. **Any error is logged** ("Daily breakdown failed for {slip}") **and never blocks the save.**

Algorithm:
1. Days = every AD date from start to end. Attendance = the employee's submitted rows in the period. Holidays = the employee's resolved holiday list (own, else company default) with descriptions.
2. **Paid weight** per day, by the slip's payment-day rules:
   - before joining or after relieving → 0;
   - holiday → 1;
   - no attendance → 1 if Payroll Settings unmarked = Present, else 0;
   - Absent → 0;
   - On Leave → 0 if the leave type is LWP, else 1;
   - Half Day → 1 if it has a non-LWP leave type (the other half is paid leave), else 0.5;
   - otherwise 1.
3. **Fixed pay**: fixed total = sum of earning `amount`s with no Additional Salary and not statistical (Basic, SSF Addition, fixed allowances, all prorated). Daily rate = fixed total ÷ the slip's payment days (or the sum of weights if payment days is 0). Day fixed pay = daily rate × weight.
4. **Lines**, for each earning (+) and deduction (−) row with an amount, not statistical, not "do not include in total"; non-additional earnings are already in fixed pay:
   - if the row's Additional Salary carries the **engine tag** and the component counts the **same** BS month: quantity per day = the engine's own day rule on that day's attendance; unit = row amount ÷ total quantity; each day with quantity q gets q × unit, plus a detail text. If the total quantity is 0, it falls through to a month-end line;
   - everything else (SSF, tax, advances, leave recovery, adjustments, arrears, previous-month lines) becomes a **Month End** row.
   - Loan repayment, if any, becomes a month-end row too.
5. Day rows: day total = round2(fixed) + round2(earned) − round2(deducted); running balance.
6. Month-end rows after the days, each moving the balance.
7. Difference = net pay − balance (2 dp). If |difference| ≥ 0.01, add a final row labelled **"Rounding"** when |difference| < 1, otherwise **"Adjustment: attendance differs from the slip's payment days"**. So the last balance always equals net pay.

Labels:
- Attendance column: "Holiday: {description}" (or "Holiday") on a holiday not worked (Present / Half Day / Work From Home count as worked); "Not yet joined"; "Not marked"; "Leave: {type}"; "{status} HH:mm–HH:mm" with "?" for a missing punch; a holiday worked gets " (holiday)".
- Miti: "DD {BS month name}" ("03 Shrawan").
- Weekday: a three-letter English day.
- Detail texts joined by " · ":
  - late fine: "{name} {minutes} min −{amount}";
  - overtime (or a Per Hour component other than meal): "{name} {hours} h = {amount}";
  - quantity 1: "{name} {amount}";
  - otherwise "{name} {qty} × {unit} = {amount}".
  - ".00" is dropped and thousands are separated.

If attendance changed after the Additional Salary was posted, the daily spread follows the new attendance but is scaled to the posted amount. Re-saving a draft removes an Adjustment row caused by changed payment days.

Test spec:
- 31 day rows;
- the sum of fixed pay ≈ the slip's non-additional earnings (±0.5);
- a tea day shows earned 235 and detail "{Tea} 235";
- a late day (0.5 h) shows deducted 60 and "30 min";
- a worked Saturday holiday reads "Present 09:00–17:00 (holiday)";
- the last balance = net pay;
- a re-save rebuilds the table rather than appending to it;
- weights: Absent 0, Half Day 0.5, Present 1, holiday unmarked 1, a day before joining 0.

---

### 7.17 Accrual journal, section accounts and JV fields

#### 7.17.1 Section routing [OURS replaces two HRMS methods]

Why. The chart keeps staff cost three ways (O/O Admin & Accounts, S/D Marketing, F/P Plant), and the client's sheet charges each person by department. HRMS takes ONE account per component and company, so everything landed on O/O.

Data (defined in 06):
- Department `custom_payroll_section`: Select of Admin & Accounts / Marketing / Plant ("Which account of each Salary Component this department's pay posts to").
- Each Salary Component Account row (per company) has the row's own `account` (O/O), `custom_account_marketing` (S/D) and `custom_account_plant` (F/P).

Rule (component totals for the accrual journal):
- HRMS's own loop over the submitted slips' detail rows (using `amount`), with HRMS's checks on which rows belong in the journal, HRMS's payroll cost-centre split (assignment cost-centre rows → Employee payroll cost centre → Department payroll cost centre → the entry's cost centre), and HRMS's advance-deduction handling;
- grouped by **(component, cost centre, section)** instead of (component, cost centre);
- section = the employee's Department → Payroll Section, but **only if** the component's row for this company has a Marketing or Plant account; otherwise no section;
- an employee whose component posts by section but who has no section is collected, and the run throws: "Set Payroll Section on the Department of these employees, so their pay posts to the right account: {ids}".

Account per key: the section's column on the company row (Admin & Accounts → `account`, Marketing → Marketing column, Plant → Plant column). A blank S/D or F/P falls back to the row's own account, which is exactly what HRMS would have posted. No row for the company → HRMS's account lookup, which throws "Please set account in Salary Component …". Amounts are then summed per (account, cost centre).

Test spec. One component, rows of 1,000 for an Admin employee, a Marketing employee and two Plant employees, give {O/O: 1,000, S/D: 1,000, F/P: 2,000}, all on one cost centre. A department without a section is refused with "Payroll Section".

#### 7.17.2 The journal itself [HRMS]

One submitted Journal Entry, voucher type Journal Entry, posting date = the entry's posting date (month end):
- Dr earnings by (account, cost centre);
- Cr deductions by (account, cost centre): SSF → SSF Payable, Income Tax → TDS-Remuneration, the late fine → its account (on live data the section's salary-expense account, a credit back to expense, since there is no fines-income account), advance recoveries → the advance account with party and reference;
- Cr net → payroll payable, referencing the Payroll Entry.

The journal's name is written into each slip's `journal_entry`. It is written in the same transaction as the slip submissions, so a journal failure un-submits every slip.

#### 7.17.3 JV Type and Document No on system journals [OURS]

Every Journal Entry here requires a JV Type (`custom_p_type`) and a Document No (`custom_document_no`). HRMS writes the payroll accrual and the Employee Advance payout with nobody at the form. A run once reached 87 submitted slips, failed on the journal and rolled the whole month back.

Trigger: Journal Entry before_insert, **first** in the chain (before the naming hooks that read the JV Type), only when any account row references a **Payroll Entry** or an **Employee Advance**.
- If there is no JV Type: use the voucher type (Journal Entry / Bank Entry / Cash Entry) if a JV Type of that name exists, else "Journal Entry". If even that does not exist, do nothing.
- If there is no Document No: an auto-numbered series (Bank Entry here) is left to draw its own number on save. For a hand-numbered series (Journal Entry, Cash Entry), draw the next number in the same company + JV Type + fiscal year series and tick "Document No Manual", so the duplicate check still guards it. Numbering rules: section 01/09.
- Anything an accountant typed is kept.

The bank entry from Make Bank Entry also references the Payroll Entry, so it gets JV Type Bank Entry and its auto number.

---

### 7.18 Submit, cancel, re-run [HRMS unless noted]

- **Slip submit** re-runs the whole validate chain with docstatus 1, so the fixed-allowance hook skips. HRMS refuses negative net pay. The submitted slip, with its daily breakdown, is final. Attendance-input re-runs skip anyone with a submitted slip.
- **Cancelling the Payroll Entry** cancels **and deletes** its slips and cancels its journals (more than 50 slips are queued), then resets the flags. Additional Salary posted by the inputs **stays submitted**. A new entry for the same month re-posts, replacing the engine's own rows; recoveries are cleared and re-posted.
- **Undo order** taught to users: bank entry → payroll journal → salary slips → Payroll Entry. Then fix the cause and run again.
- **Second run for the same month**: a new entry for the same month (answer Yes on the calendar), keeping only the missing people. The duplicate check refuses anyone already slipped.
- **Re-saving a draft slip** after fixing an assignment or adding a Payroll Adjustment picks the change up. Attendance fixes are picked up by Submit Salary Slip (inputs re-posted).

---

### 7.19 Salary Slip custom fields used by this section

| Label | Fieldname | Type | Placement | Properties | Written by / read by |
|---|---|---|---|---|---|
| Payout | `custom_payout_type` | Select (blank / Dashain Allowance / Leave Encashment) | after `status` | read-only, in list, standard filter | from the Payroll Entry (step 0); "Blank: the month's salary slip." |
| Posting / Start / End Date (BS) | `custom_posting_miti` / `custom_start_miti` / `custom_end_miti` | Data | beside the AD dates | read-only on Salary Slip | miti mirror |
| Salary Month (BS) | `custom_bs_month` | Data | after Posting Date (BS) | read-only, no copy, in list, standard filter | from the end date; email subject and payslip |
| Income Tax | `custom_income_tax_section` | Section Break | after `total_loan_repayment` | collapsible | |
| Computed Income Tax | `custom_income_tax_computed` | Currency | | read-only; "What the slab works out for this month, before any override." | override hook |
| Retirement Contribution Over Cap (year) | `custom_retirement_excess` | Currency | after Computed Income Tax | read-only; "SSF + CIT + PF above the retirement cap, added back to taxable income." | relief hook |
| Women's Rebate Applied (%) | `custom_women_rebate` | Percent | after the above | read-only | relief hook |
| (column break) | `custom_income_tax_cb` | Column Break | | | |
| Override Income Tax | `custom_override_income_tax` | Check | | "Deduct the amount below instead of the computed one." Not allow-on-submit. | HR / accounts |
| Income Tax (manual) | `custom_income_tax_override` | Currency | | shown when Override is ticked | HR / accounts |
| Daily Breakdown | `custom_daily_breakdown_section` / `custom_daily_breakdown` | Section / Table (Salary Slip Day) | after `base_total_in_words` | read-only | 7.16 |

The default print format for Salary Slip is "Salary Slip BS" (section 09).

---

### 7.20 Full worked example: one monthly slip

Inputs (made-up person).
- Employee EMP-0001, Nepal Gas Udhyog Pvt. Ltd. (NGI). Department "Plant/ Maintenance", so Payroll Section **Plant (F/P)**. OT Eligible ticked, Late Fine Exempt unticked, male (no rebate).
- Submitted assignment from 1 Shrawan 2083: **base 30,000**, Initial Basic 24,000, SSF Applicable ticked, slab Nepal 83/84 - NGI.
- Allowances table:

| Allowance | Kind | Rate |
|---|---|---|
| House Rent Allowance | % of Initial Basic | 25 |
| Dearness Allowance | Monthly | 2,000 |
| Gas Allowance | Monthly | 1,690 |
| Tea & Conveyance | Per Day Present | 235 |
| Meal | Per Meal | 75 |
| Overtime | Per Overtime Hour | (computed) |

- Settings: BS payroll on, **Days per Month for Pay = 30**. Payroll based on Attendance, holidays included, unmarked = Present, half day 0.5.
- Components: Tea has Pay on Holiday = Do Not Pay and Half Day counts Full Day. Meal has offset 1.5 h and max 2.
- Month: **Ashwin 2083** = 2026-09-17 → 2026-10-17 (AD), **31 days**. Payroll Entry posting date 2026-10-17.
- Shrawan and Bhadra 2083 were paid in the system on the same pay, as full months with no attendance pay and no tax deducted.

Attendance in Ashwin (31 days):

| Days | What |
|---|---|
| 5 | Holidays (4 not worked, no attendance; 1 Saturday worked, see below) |
| 24 | Present on working days. On three of them late 10 min, late 15 min, and left 12 min early. None excused. |
| 1 | Working day on a submitted Overtime Sheet (entitlement Overtime): left 2 h after shift end. Settled hours **2.0**. Counted among the 24 Present days. |
| 1 | Absent |
| 1 | Half Day (arrived more than 2 h late; `half_day_status` Absent) |
| 1 | The worked Saturday holiday, on a submitted Overtime Sheet (entitlement Overtime): first IN 07:00, last OUT 16:00, so **9.0 h**, status Present |

**Step 1: payment days [RDP/HRMS].** Absent days = 1 + 0.5 (half absent) = 1.5. Total working days = 31 (BS month). Payment days = 31 − 0 LWP − 1.5 = **29.5**. Proration on the 30-day base: unpaid = 31 − 29.5 = 1.5, so **factor = (30 − 1.5) ÷ 30 = 0.95**. On a plain BS divisor it would have been 29.5 ÷ 31.

**Step 2: attendance inputs [OURS], posted as Additional Salary dated 2026-10-17.**
- Hourly basic = 30,000 ÷ 30 ÷ 8 = **125.00**.

| Line | Quantity | Rate | Amount |
|---|---|---|---|
| Tea & Conveyance | 24 Present + 1 Half Day (counts Full Day) = **25**. The worked holiday does not count: Do Not Pay. | 235 | **5,875.00** |
| Meal | working OT day: late exit 2 h ≥ 1.5 → 1; holiday 9 h ≥ 8 → 2; total **3** | 75 | **225.00** |
| Overtime | 2.0 + 9.0 = **11 h** | 125 × 1.5 = 187.50 | **2,062.50** |
| Late Fine (deduction) | (10 + 15 + 12) = 37 min = **0.616667 h**. The Half Day minutes are not fined. | 125.00 per hour | 0.616667 × 125 = 77.0833 → **77.08** |

Tea, Meal and Overtime carry "full tax in this month" = 1. The late fine carries 0. Quantity and rate are stored on each row.

**Step 3: the slip.**

| Line | Rule | Calculation | Amount |
|---|---|---|---|
| Basic | structure `base`, prorated | 30,000 × 0.95 | 28,500.00 |
| SSF Addition | B × 0.20 | 28,500 × 0.20 | 5,700.00 |
| House Rent Allowance | 25% × 24,000 = 6,000, prorated | 6,000 × 0.95 | 5,700.00 |
| Dearness Allowance | Monthly, prorated | 2,000 × 0.95 | 1,900.00 |
| Gas Allowance | Monthly, prorated | 1,690 × 0.95 | 1,605.50 |
| Tea & Conveyance | Additional Salary | 25 × 235 | 5,875.00 |
| Meal | Additional Salary | 3 × 75 | 225.00 |
| Overtime | Additional Salary | 11 × 187.50 | 2,062.50 |
| **Gross pay** | | | **51,568.00** |
| SSF | B × 0.31 | 28,500 × 0.31 | 8,835.00 |
| Late Fine | Additional Salary | | 77.08 |
| Income Tax | slab (Step 4) | | 0.00 |
| **Total deduction** | | | **8,912.08** |
| **Net pay** | | 51,568.00 − 8,912.08 | **42,655.92** |
| Rounded total | to the rupee | | 42,656 |

**Step 4: income tax (SSF member).** remaining_sub_periods for Ashwin = **10**.
- Previous taxable (Shrawan + Bhadra) = 2 × (45,690 − 9,300) = 72,780. A full month is 30,000 + 6,000 + 6,000 + 2,000 + 1,690 = 45,690, less SSF 9,300.
- Current structured = (28,500 + 5,700 + 5,700 + 1,900 + 1,605.50) − 8,835 = 34,570.50.
- Future = 36,390 × 9 = 3,27,510.
- Current additional = 5,875 + 225 + 2,062.50 = 8,162.50 (all full-tax).
- **Total taxable = 4,43,023.00.** SSF member, so the 1% band is skipped, and 4,43,023 is below 10,00,001, so the slab tax is **0**. Row 0.
- Retirement cap check: contributions = 18,600 + 8,835 + 9,300 × 9 = 1,11,135. Assessable = 4,43,023 + 1,11,135 = 5,54,158. Cap = min(5,00,000, 33.333333% = 1,84,719.33) = 1,84,719.33. Excess 0. No rebate, so the slip is unchanged. Computed Income Tax = 0.

**Variant: the same person NOT in SSF** (assignment SSF Applicable unticked). SSF Addition = 0 and SSF = 0, so gross = 45,868.00. Shrawan and Bhadra each deducted 397 (12-month projection 39,690 × 12 = 4,76,280; slab = 4,762.81; ÷ 12 = 396.90, rounded 397; Bhadra (4,762.81 − 397) ÷ 11 = 396.89, rounded 397). So the previous tax paid is 794.
- Previous taxable 79,380. Current structured 37,705.50. Future 39,690 × 9 = 3,57,210. Additional 8,162.50. **Total 4,82,458.00**, and without full-tax additions 4,74,295.50.
- Structured tax = (4,74,295.50 + 1) × 1% = 4,742.965. Current = (4,742.965 − 794) ÷ 10 = 394.8965.
- Full tax on additions = (4,82,458 + 1) × 1% − 4,742.965 = 4,824.59 − 4,742.965 = 81.625.
- Month = 476.5215, so the **Income Tax row is 477** (rounded to the rupee). This 1% is the SST that the deposit report splits out (section 09).
- Net = 45,868.00 − 77.08 − 477 = **45,313.92** (rounded 45,314).

**Step 5: daily breakdown (SSF case).**
- Fixed total = 28,500 + 5,700 + 5,700 + 1,900 + 1,605.50 = 43,405.50. Daily rate = 43,405.50 ÷ 29.5 = 1,471.37 per paid day.
- Weights: 5 holidays × 1, 24 Present × 1, Half Day 0.5, Absent 0. Sum 29.5.

| Miti | Attendance | Paid Day | Fixed Pay | Earned | Deducted | Detail |
|---|---|---|---|---|---|---|
| (a working day) | Present 08:58–17:02 | 1 | 1,471.37 | 235.00 | | Tea & Conveyance 235 |
| (late day) | Present 09:15–17:00 | 1 | 1,471.37 | 235.00 | 31.25 | Tea & Conveyance 235 · Late Fine 15 min −31.25 |
| (OT day) | Present 09:00–19:00 | 1 | 1,471.37 | 685.00 | | Tea & Conveyance 235 · Meal 75 · Overtime 2 h = 375 |
| (worked Saturday) | Present 07:00–16:00 (holiday) | 1 | 1,471.37 | 1,837.50 | | Meal 2 × 75 = 150 · Overtime 9 h = 1,687.50 |
| (holiday not worked) | Holiday: Saturday | 1 | 1,471.37 | | | |
| (absent) | Absent | 0 | 0.00 | | | |
| (half day) | Half Day 11:20–17:00 | 0.5 | 735.69 | 235.00 | | Tea & Conveyance 235 |
| Month End | SSF | | | | 8,835.00 | |
| Month End | Rounding | | | 0.08 | | (rounding each day's fixed pay to paisa) |

The other late days show −20.83 (10 min) and −25.00 (12 min), so the three add to 77.08. The final balance is 42,655.92 = net pay.

**Step 6: journal (this slip's share; company posts by section).**
- Dr each earning to its **F/P** account (Basic, HRA, DA, Gas, Tea, Meal, Overtime to their Plant columns; SSF Addition to whatever its row holds), total 51,568.00.
- Cr SSF Payable 8,835.00.
- Cr Late Fine 77.08 to its F/P account.
- Cr payroll payable 42,655.92.
- Balanced. The bank entry later pays 42,655.92 (not the rounded 42,656).

---

### 7.21 Edge cases and the reasons behind them

| Case | Behaviour | Why |
|---|---|---|
| Month with no attendance | Paid in full (unmarked = Present), no tea, meal, OT or fine; orange warning | HR may knowingly pay; the warning exists because Bhadra 2083 ran this way unnoticed |
| Bhadra paid on 2 Ashwin | Impossible with the calendar; the guard refuses a mismatched posting date | Slips derive their month from the posting date |
| Attendance fixed after slips were made | Submit Salary Slip re-posts inputs and re-saves drafts | Corrections between making and submitting are common |
| Re-run after an allowance was removed or eligibility lost | The old engine row is deleted, nothing new posted ("cleared") | An old figure must not stay paid |
| Person already holds a submitted slip | Skipped by the engine, advances and leave recovery; reported as already paid | Submitted lines cannot be replaced |
| Recovery larger than pay | Cut to net 0, leave recovery first; shortfall named | HRMS refuses negative slips; the advance balance stays honest |
| Leaver with an advance | Whole outstanding taken, ignoring instalment and start date | No later salary to recover from |
| Joiner mid-month | Assignment must start on or before the joining day; payment days count from joining | HRMS needs an assignment on the slip's actual start |
| Missing Department or Payroll Section | Whole run refused up front with a list | The journal would fail after everything was posted |
| Holiday worked | Tea per Pay on Holiday; meal by hours (6/8 h); overtime by first IN to last OUT; special holiday allowance on Special Holiday dates; no late fine | Policy: holiday work is OT or replacement leave; a holiday has no start time to be late for |
| Half Day | Costs 0.5 day of fixed pay; tea counts per component (Full Day live); no late fine | Policy 1.2: no double charge |
| Late Excused day | Minutes stay on the record but are not charged | HR waiver |
| Late Fine Exempt staff | Never fined | Managers rated 0 on NGI's sheet |
| Overtime without an assignment row | Paid to anyone OT eligible on a submitted sheet | Rate comes from basic, so no row is needed |
| Mid-month pay rise | Allowance rows and OT/late rates use the assignment in force on the **end date**; Basic uses HRMS's assignment on the start date | Salary Revision always starts on the 1st of a BS month, so the two coincide in normal use |
| One-off earnings | Taxed in full in their month | HRMS's default under-taxed (6 instead of 70.69) |
| Months paid outside the system | Warning; HR enters openings on the assignment | Otherwise every slip under-deducts |
| Payment Account not saved or not a bank account | Bank entry refused | A TypeError crash and a stock-account payout were seen in live data |

---

### 7.22 Tests that define this section (behaviour to reproduce)

| Area | Assertions |
|---|---|
| Default month | The default is the month after the last payroll; never past the running month |
| Bank entry guard | No payment account → message containing "press Update"; a Stock account → "Bank or Cash" |
| Missing attendance | One employee, a future month → exactly one warning containing "1 of 1 employees" |
| Engine re-run | 2 Present days → 1 Tea row; after the days are set Absent → 0 rows, Tea listed as cleared |
| Endpoint rights | A Guest posting inputs → PermissionError |
| Allowance proration | A re-validate after 2 absences re-prorates Monthly allowances; gross = sum of rows |
| Tax history | An assignment starting at period start with no slip and zero openings → named; with an opening 1,00,000 → not named; the first month of the year → nobody |
| New-year slab | Slab rates without a women's-rebate figure are refused; with 10 → slab carries 10 (section 06/08) |
| Recoveries | Already paid → only `already_paid`; leaver 50,000 whole; stayer 5,000; cap to net 0 with balance kept; leave recovery cut before the advance; overtime and late fine cannot be tax-exempt |
| 30-day month | See 7.13.1 |
| Women's rebate | Needs the tick, not just gender; blank slab percent → 0; a man cannot be ticked, and a tick in the database still gives 0; the slip shows 10 and lower tax |
| Insurance caps | A declaration 5,000 over each sub-category limit totals exactly the limits [HRMS] |
| Allowances | Kind sets attendance flags; allowance refused in structure earnings; attendance allowance needs a row (tea 10 × 235 = 2,350, new staff 10 × 40 = 400, no row → nothing); meal only for OT eligible (4 × 75 = 300); overtime needs eligibility not a row (9 h × 30,000/31/8 × 1.5 in a test fixed to month length); previous attendance month (Bhadra pays Shrawan); section accounts; daily breakdown reconciles; paid-day weights |

Note. Several allowance tests price overtime as base ÷ 31 because they patch the month length and assume no Days per Month for Pay. With the setting at 30, the live rule is base ÷ 30 (the 30-day test covers this).

---

### Re-implementation checklist for this area

1. Make sure the BS calendar helpers exist (month by fiscal year + month, month by date, Nepal BS Period override first) and Nepal HRMS Settings has the BS switch, the Nepal-only restriction and **Days per Month for Pay = 30** (section 01/06).
2. Set Payroll Settings: based on Attendance, half day 0.5, holidays included, unmarked = Present, marked attendance on holidays ignored, slip email on with the BS template.
3. Install the BS salary slip class (dates from posting date, total = BS month days, payment days = employed − LWP − absent, 30-day proration rule, remaining BS months for tax), as the **only** Salary Slip class override.
4. Add the Payroll Entry custom fields (7.3), the Salary Slip fields (7.19), the Additional Salary fields (7.11) and the Employee Advance fields + default (7.9.1). Create the Salary Advance and Leave Recovery components.
5. Build the Payroll Entry form: month calendar, default month, BS date display written without change events, locked AD fields, client company defaults, festival component filter.
6. Subclass the Payroll Entry controller:
   - validate order (payout check → BS fill → HRMS → warnings);
   - before_submit (readiness → warnings → HRMS);
   - Create Salary Slips (readiness → inputs → payout drop → HRMS);
   - Submit Salary Slip (readiness → inputs → refresh drafts → recovery cap → HRMS);
   - kind-aware Get Employees and duplicate check;
   - bank entry guard;
   - section-keyed accrual totals and section account lookup.
7. Implement the warnings (missing attendance, tax history) and blockers (readiness list, BS period guard on entry and slip).
8. Implement Prepare Payroll Inputs with the Payroll Inputs Log (comment fallback), then:
   - the **attendance engine** (component list, already-paid filter, gates, attendance period, hourly wage, rate rules, every condition's day rule incl. the meal rule, savepointed replace-then-post of submitted, tagged, full-tax Additional Salary with quantity/rate, skipped/cleared reporting);
   - advance recovery (clear month, instalment/leaver rule);
   - leave recovery when Settle Leave is ticked.
9. Implement the draft-slip refresh helpers and the recovery cap (leave recovery then advance, re-issue the smaller Additional Salary, shortfall log + dialog).
10. Build the Payroll Adjustment doctype + row (validation, submit/cancel to Additional Salary with full tax, refresh drafts, pickers).
11. Register Salary Slip hooks **in this order**: before_validate payout type; validate: payout slip builder (section 08), fixed allowances from the assignment (rebuild every save, then full recalc), tax reliefs (retirement cap + women's rebate, recompute from HRMS's intermediates), income-tax override (computed figure kept), slip-side period guard, daily breakdown (never blocks), BS mitis.
12. Create the Salary Slip Day child doctype and the daily breakdown builder (paid weights, fixed daily rate, spread of engine lines by the same day rule, month-end lines, Rounding/Adjustment row, labels).
13. Set up the income-tax data (Payroll Period, slab with the SST condition band and rebate percent, Income Tax component rounding to the rupee, SSF exempt, overtime/late fine never exempt) per section 06.
14. Add the Journal Entry before_insert hook (first in chain) for JV Type and Document No on journals referencing a Payroll Entry or Employee Advance.
15. Verify with the worked example (7.20): SSF member net 42,655.92 with tax 0; the non-SSF variant tax 477 and net 45,313.92; the daily breakdown ends at net pay; the journal balances by section.
16. Port the test assertions in 7.22 as acceptance tests.
