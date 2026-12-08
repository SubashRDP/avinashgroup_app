# HRMS verification plan

The HR customisation in this app is roughly 19,000 lines of Python in `hr/`,
`payroll/` and `biometric/`, plus about 20 doctypes, 6 reports, 10 form scripts,
2 pages, around 50 patches and 6 scheduled jobs. It also depends on
`rdp_common_app` (the BS Salary Slip) and the `attendance_sync` and
`biometric_integration` apps. This plan splits all of that into 16 portions so
each one can be checked fully and signed off.

Portions are listed in dependency order. Payroll can only be trusted once
attendance, leave and overtime are trusted, so work top to bottom.

## How each portion is checked

Each portion goes through the same four passes. Findings are written into the
portion's **Findings** line, and the portion is marked done only when all four
passes are clean or every finding is fixed or accepted.

1. **Code read:** go through every file in scope against the business rule it
   claims to implement. Look for wrong rules, missed edge cases (BS month length
   29–32 days, mid-month joiners and leavers, cancel/amend, documents already
   under a submitted slip), hook ordering, and conflicts with stock HRMS or
   `rdp_common_app`.
2. **Tests:** run the existing test module(s) and note any gaps.
3. **Scenario on the test site:** walk through the real desk flow with a few
   employees and compare the numbers by hand.
4. **Data check:** run read-only queries on the site's real data for records the
   rules say cannot exist (for example attendance with no shift, or a slip whose
   BS month differs from its entry's).

Status: ☐ not started · ◐ in progress · ☑ verified

---

## P0 · Calendar and cross-cutting plumbing ☐

The base everything else builds on.

- **Scope:** `hr/bs_calendar.py`, `hr/bs_dates.py`, Nepal BS Period; HR rows
  in `custom_code/Override/naming_series.py`; Leave Application in
  `custom_code/dynamic_approval.py`; HR entries in
  `custom_code/fiscal_year_filter.py`.
- **Verify:** every BS month maps to the right AD range, across fiscal-year
  boundaries too; `custom_*_miti` fields match their AD dates; HR documents get
  numbers in every company; the Leave Application approval chain works.
- **Tests:** `hr/test_bs_calendar.py`.
- **Findings:**

## P1 · Employee master ☐

- **Scope:** Employee hooks (`biometric/employee.py` unique device ID,
  `payroll/tax_relief.validate_womens_tax_rebate`,
  `hr/overtime.validate_employee_holiday_rule`); employee custom fields;
  the "missing employee data" checks in `hr/hr_dashboard.py`.
- **Verify:** each validation fires and gives a clear message; the OT and
  replacement-leave ticks are mutually exclusive; data quality (joining dates,
  duplicates across companies, active placeholder employees, the 69
  employees with no assignment from the 2026-10-08 handoff).
- **Tests:** none dedicated.
- **Findings:**

## P2 · Holidays ☐

- **Scope:** `hr/holiday_lists.py`, Holiday Bulk Update doctype,
  `hr/holiday_backdate.py`, `hr/holiday_year_switch.py` (daily_long),
  Holiday List on_update → `attendance_allowance.resync_holiday_flags`.
- **Verify:** two lists per company per year (normal + Women) with the right
  days; women employees are on the Women list; a backdated holiday fixes
  attendance and skips paid months; the year switch repoints Company defaults
  and employees on Shrawan 1.
- **Tests:** none dedicated.
- **Findings:**

## P3 · Biometric ingest ☐

From the device to an Employee Checkin.

- **Scope:** `biometric/api.py`, `iclock.py`, `bridge_commands.py`,
  `heartbeat.py`, `daily_digest.py`, `utils.py`; doctypes Biometric Device
  (+ alert recipient, allowed employee, command); the `attendance_sync` and
  `biometric_integration` apps; the K40 bridge contract.
- **Verify:** de-duplication; device-to-employee mapping; IN/OUT logic;
  time zone; the heartbeat alert fires; the digest contents; which ingest
  path is live and which is an unused open door (see
  `docs/hrms-attendance-handoff.md`).
- **Tests:** part of `biometric/test_attendance_pipeline.py`.
- **Findings:**

## P4 · Attendance marking ☐

From checkins to an Attendance status.

- **Scope:** `biometric/attendance_sync.py` (day reconcile, Checkin hooks),
  `attendance_override.py` (shift deviation, late → half day, working on
  leave → half day, late excuse change, leave submit/cancel),
  `attendance_self_heal.py` (daily), `hr/late_excuse.py`,
  `hr/shift_window.py`, `hr/shift_day.py`; Attendance Fix doctype;
  `public/js/attendance.js`.
- **Verify:** Present / Half Day / Absent / On Leave for every punch pattern;
  late and early minutes (seconds dropped); night and overlapping shifts;
  validate-vs-before_save on auto-submitted attendance (hooks.py note);
  self-heal does not overwrite a manual fix.
- **Tests:** `biometric/test_attendance_pipeline.py`.
- **Findings:**

## P5 · Shifts ☐

- **Scope:** `hr/shift_change.py`, `shift_backdate.py`, `shift_rotation.py`,
  `shift_roster.py` + Shift Roster page, `shift_early_closure.py` +
  `shift_early_closure_sheet.py` (+ JS), `public/js/shift_type.js`.
- **Verify:** a Shift Request splits and re-joins the standing assignment;
  backdated shifts re-mark attendance and re-measure OT; rotation stays within a
  company and between rotational shifts only; early closure is not counted as
  early leaving; every path is refused once the day is under a submitted slip.
- **Tests:** `hr/test_shift_rotation.py`.
- **Findings:**

## P6 · Corrections and manual inputs ☐

- **Scope:** `hr/punch_correction.py` (991 lines), Attendance Correction Log,
  `hr/field_duty.py` + Field Duty doctype, `hr/sheet_import.py`.
- **Verify:** punches are moved or added, never deleted, with the original
  time stamped; every correction is logged; field duty hours count as time at
  work; Excel import reads before it saves; refusals (paid days, leave days,
  today).
- **Tests:** `hr/test_punch_correction.py`.
- **Findings:**

## P7 · Leave ☐

- **Scope:** `hr/utils.py` (BS earned-leave accrual, which replaces the stock
  job), `leave_policy_assignment_bs.py`, `backdated_leave.py`,
  `leave_from_report.py`, `leave_ceiling.py`, `statutory_leave.py`,
  `replacement_leave.py` (daily `grant_pending`); Leave Application hooks;
  report Yearly Leave Details BS; `docs/leave-management.md`,
  `docs/hr-decisions/01-leave-type.txt`.
- **Verify:** accrual per BS month with no over-credit; Home Leave 33 days
  (Karnali 20), no Casual or Sick; ceilings and carry-forward; half-day
  leave; leave over a Present day; cancel re-marks attendance; replacement
  leave granted only once the day is actually worked.
- **Tests:** `hr/test_leave_from_report.py`, `hr/test_replacement_leave.py`.
- **Findings:**

## P8 · Overtime ☐

- **Scope:** `hr/overtime.py`, `overtime_settlement.py` (daily
  `measure_pending`), Overtime Sheet doctype, report Work On Holiday BS.
- **Verify:** OT counts only when authorised on a submitted sheet; OT hour =
  day ÷ 8 × 1.5 on the 30-day base; a worked holiday earns OT or a replacement
  day, never both; meal entitlement rules (handoff §4.4); re-measuring after a
  punch or shift change.
- **Tests:** OT parts of `payroll/test_payroll_checks.py`, `test_special_holiday.py`.
- **Findings:**

## P9 · Pay setup ☐

Who earns what, before any month is run.

- **Scope:** `payroll/allowance.py`; Salary Component / Structure /
  Assignment JS; doctypes Structure Allowance Rate, Assignment Allowance,
  Salary Revision (+ rows), Salary Assignment Upload; `payroll/onboarding.py`;
  `docs/salary-components-guide.md`.
- **Verify:** component accounts per company; allowance rates come only from
  the structure and change only through Salary Revision; Initial Basic and SSF
  Applicable live on the assignment, not the Employee; an upload validates every
  row before saving; the revision carries the allowances forward.
- **Tests:** `payroll/test_allowance.py`.
- **Findings:**

## P10 · Monthly payroll run ☐

- **Scope:** `payroll/payroll_month.py`, `payroll_entry.py`,
  `bs_period_guard.py`, `attendance_allowance.py` (Prepare Payroll Inputs: tea,
  meal, OT, late fine, daily wage), `salary_slip.py`, `daily_breakdown.py` +
  Salary Slip Day, Payroll Adjustment doctype, `advance_recovery.py`,
  `recovery_cap.py`; `rdp_common_app/.../salary_slip_bs.py`;
  `docs/payroll-calculation-algorithm.md`.
- **Verify:** payment days and proration on the 30-day base for every BS month
  length; joiners and leavers; allowances prorated for unpaid absence (open
  decision, handoff §4.1); draft slips refreshed after inputs; advance recovery
  within its cap; the daily breakdown adds up to net pay; one entry per BS month.
- **Tests:** `test_pay_30_day_month.py`, `test_payroll_checks.py`,
  `test_payroll_recoveries.py`, `test_leave_recovery.py`,
  `rdp_common_app/.../tests/test_bs_salary_slip.py`.
- **Findings:**

## P11 · Tax and statutory deductions ☐

- **Scope:** `payroll/income_tax.py` (`TAX_SLABS_BY_YEAR`),
  `tax_relief.py` (retirement cap, women's rebate, exemption declarations),
  SSF components; report Salary Tax and SSF Deposit.
- **Verify:** slabs for the current year against the Finance Act; the 1% SST on
  the first slab; SSF 31% split (11% employee, 20% employer); retirement
  cap = lower of ⅓ of income or 5,00,000; the rebate; annual projection across
  the year, including payout slips; deposit deadlines (TDS 25th, SSF 15th).
- **Tests:** `payroll/test_tax_relief.py`.
- **Findings:**

## P12 · Special payouts ☐

- **Scope:** `payroll/festival_allowance.py` (Dashain),
  `leave_encashment.py`, `special_payout.py`.
- **Verify:** Dashain = basic × service factor, never above basic, with the
  cut-off date; encashment priced at basic ÷ 30 and allowed only at year end or
  separation; payout slips separate from the monthly slip; tax on a payout
  slip; "is this month paid?" checks ignore payout slips.
- **Tests:** `test_festival_allowance.py`, `test_leave_encashment.py`,
  `test_special_payout.py`.
- **Findings:**

## P13 · Payroll accounting ☐

- **Scope:** journal-by-section in `payroll/payroll_entry.py`,
  `payroll/hr_journal.py` (JV Type / Document No), bank payment entries, the
  employee advance journals.
- **Verify:** the accrual journal hits each section's own account per company;
  payable and statutory liabilities match the slip totals; payout entries post
  only the payout; journals reconcile with the General Ledger.
- **Tests:** parts of `test_allowance.py`.
- **Findings:**

## P14 · Reports, print and dashboard ☐

- **Scope:** Monthly Attendance BS (1,600 lines: grid, edit dialog, Give Leave,
  Close Shift Early), Avinas Salary Statement, Salary Slip BS print format,
  `hr/hr_dashboard.py` + HR Dashboard page + `hr_workspace.js`,
  `hr_report_common.js`.
- **Verify:** report totals match the underlying documents; each report reads
  the replica correctly; buttons respect permissions; the dashboard's
  month-close steps and deposit deadlines are right; the print matches the slip.
  Click test: `scripts/hr_dashboard_clicktest.mjs`.
- **Tests:** none for reports.
- **Findings:**

## P15 · Year-end, rollover, patches and scheduler ☐

- **Scope:** `hr/year_setup.py`, `payroll/year_rollover.py`,
  `hr/holiday_year_switch.py`; the ~50 HR patches in `patches.txt`; scheduled
  jobs (`check_bridge_heartbeats`, `heal_unlinked_checkins`,
  `allocate_earned_leaves_bs`, `switch_to_current_year_lists`,
  `grant_pending`, `measure_pending`).
- **Verify:** a dry-run `setup_year("83/84")` creates everything for all seven
  companies; pay moves onto the new tax slab; every patch is idempotent and
  recorded in Patch Log; the stock accrual job really is stopped; the
  scheduler jobs run without errors (Scheduled Job Log / Error Log).
- **Tests:** none dedicated.
- **Findings:**

---

## Sign-off

| Portion | Verified by | Date | Open findings |
|---|---|---|---|
| P0 | | | |
| P1 | | | |
| P2 | | | |
| P3 | | | |
| P4 | | | |
| P5 | | | |
| P6 | | | |
| P7 | | | |
| P8 | | | |
| P9 | | | |
| P10 | | | |
| P11 | | | |
| P12 | | | |
| P13 | | | |
| P14 | | | |
| P15 | | | |
