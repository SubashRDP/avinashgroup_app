## 04. Overtime & holiday work

This section covers everything that happens when someone works outside their normal hours: staying beyond the shift on a working day, or coming in on a holiday or weekly off (Saturday). It covers:

- the **Overtime Sheet**, the company's authorisation for extra work on one date (custom doctype + child table);
- the **rules engine** that decides, per employee and date, whether a row is allowed and what it earns (Overtime or Replacement Leave);
- **overtime measurement / settlement**: turning the authorisation into measured hours from attendance;
- **replacement leave**: turning an authorised holiday worked into a Compensatory Leave Request and a leave balance;
- the **Special Holiday Allowance**: a flat amount per Dashain / Tihar day worked;
- the **Work On Holiday BS** report;
- the **hand-off to payroll**: what payroll reads from the sheet. Section 07 owns the payroll engine itself, but the overtime price formula is stated here.

Stock HRMS v15 has no overtime model at all: no overtime request and no overtime pay. The Overtime Sheet, the rules, the measuring, the special holiday allowance and the pricing are all **our customisation**. The only standard HRMS pieces we rely on are:

- **Compensatory Leave Request** → Leave Allocation, used to credit replacement leave. Its class is subclassed by us.
- **Leave Period**, which must exist for a compensatory request to submit.
- **Attendance**, **Employee Checkin**, **Shift Assignment**, **Shift Type** and **Holiday List**, used as data sources.
- **Additional Salary**, the vehicle that puts overtime money on a salary slip.

Dates on the Overtime Sheet are **AD** dates, the same as every Frappe date field. Payroll groups them into **BS** months (see section 07). The Work On Holiday report buckets them by BS month.

---

### 4.1 Policy background (the client's "why")

These are the client's policy minutes of 2026-09-15 (corrected 2026-09-16) that drive this area:

| Minute | Rule | How it is implemented |
|---|---|---|
| 5.1 | "OT is tracked on a PER-DAY sheet, and that sheet decides eligibility." A punch outside normal hours proves presence, not that the company asked. | Overtime and overtime meals are paid **only** for a person named on a **submitted** Overtime Sheet for that date. Staying late on one's own, with no sheet, earns nothing. |
| 2.2 (corrected) | Officer and admin level get **replacement leave** for working a holiday. Staff below officer / admin level are paid **overtime** instead. Never both. | Two mutually exclusive ticks on the Employee: **Overtime Eligible** and **Replacement Leave for Holiday Work**. |
| 2.5 | Saturday work: (a) compensatory leave for staff who are not OT-eligible; (b) OT paid for OT-eligible staff. | The same two ticks. A weekly off is treated exactly like a holiday. |
| 2.3 | OT-eligible on a holiday: 1 meal at 6 hours, +1 meal at 8+ hours. Max 2 a day. | Meal rule (owned by section 07, restated in 4.9.3). |
| 1.3 / 5.2 | 1 meal for coming 1.5 h early, 1 for staying 1.5 h late. Max 2 meals a day. | Meal rule, gated by the Overtime Sheet. |

Further rules the client gave later, and which the code follows:

- **2026-10-14.** Overtime is paid at **1.5 × the hourly basic**, the Labour Act rate.
- **2026-10-15.** Overtime hours are **exact to the second, never rounded** ("we don't go up or down"). Before this, hours were rounded to the nearest half hour, and a patch re-measured everything.
- **2026-10-15.** On a holiday there is no shift. **Every hour from first IN to last OUT counts.** Nobody is late on a holiday.
- **2026-10-15.** Replacement leave is **1 full day for turning up at all**: one punch is enough. There are no hour thresholds, and a Half Day does not reduce it to ½.
- **2026-11-25.** A **Special Holiday Allowance** (200 per day) goes to everyone who works a day ticked Special Holiday (Dashain, Tihar). It comes on top of overtime or replacement leave.
- **2026-11-25.** Pay is priced on a **fixed 30-day month**: one day = monthly ÷ 30, one hour = day ÷ 8.

---

### 4.2 Employee master: the two holiday-work ticks (customisation)

These custom fields on **Employee** sit in the "Nepal HRMS" section. Section 01 owns the Employee master; they are listed here because this area is their main reader.

| Label | Fieldname | Type | Default | Placement | Description shown |
|---|---|---|---|---|---|
| Overtime Eligible | `custom_ot_eligibility` | Check | 0 | after `custom_nepal_hrms_section` (the "Nepal HRMS" section break); in standard filter | "Paid overtime (and overtime meals) for a holiday or Saturday worked, and for authorised overtime on a working day. Do not tick together with Replacement Leave." |
| Replacement Leave for Holiday Work | `custom_compensatory_leave` | Check | 0 | after `custom_ot_eligibility`; in standard filter | "A holiday or Saturday worked earns a replacement (compensatory) leave day instead of overtime pay — officer and admin level. Do not tick together with Overtime Eligible." |
| Late Fine Exempt | `custom_late_fine_exempt` | Check | 0 | after `custom_compensatory_leave` | Owned by sections 03 and 07 (late fine). Listed only because it sits beside the two ticks. |

**Behaviour: Employee validate.** If both `custom_ot_eligibility` and `custom_compensatory_leave` are ticked, saving is refused. The message is "Tick either Overtime Eligible or Replacement Leave for Holiday Work, not both" (title "Overtime or replacement leave").

**Neither ticked.** This is allowed on the Employee, but such a person can never be put on an Overtime Sheet for holiday work: the sheet refuses the row (see 4.4). The code deliberately does not default either way, because "a wrong default pays money or grants leave". The HR Dashboard's data-gaps panel lists active employees with neither tick, under "Overtime Eligible / Replacement Leave", with the consequence "Holiday work earns neither overtime nor leave". Clicking it opens the Employee report filtered to both ticks = 0 (see section 09).

**Readers of `custom_ot_eligibility`:**
- the rules engine (4.4);
- the overtime pay gate (4.9);
- the meal rule (4.9.3);
- the Work On Holiday BS report column and filter (4.8);
- the HR dashboard gap check.

**History.** Before 2026-10-13 the choice came from an "Employee Category" master (Operation → overtime, Officer & Admin → replacement leave). A patch copied each employee's answer from their category onto these two ticks. The category doctype, its bulk tool, the Employee link field and a hidden `employee_category` column on the Overtime Sheet row were then all deleted. **Do not rebuild Employee Category.** Section 01's list mentions it, but it no longer exists.

---

### 4.3 DocType: Overtime Sheet (customisation)

**Purpose.** This is the company's approved request for extra work on **one date**, for one company. HR lists who was asked in and for what (Work on Holiday or Overtime). **No times or hours are typed.** Hours are measured from attendance after submission, so nothing typed can disagree with the punches.

One sheet can mix people for whom the date is a holiday and people for whom it is a working day. Example: on Teej, a woman is on Work on Holiday and a man on Overtime. Backdated sheets are allowed on purpose, because extra work is often arranged by phone and written up afterwards.

| Property | Value |
|---|---|
| Module | Avinash Group App |
| Submittable | **Yes**. Only a **submitted** sheet authorises anything. A draft is only a request. |
| Naming | `naming_series:` with the single option `OTS-.YYYY.-` (AD year). Example: OTS-2026-00012. The group's generic numbering engine may apply (sections 01 and 09). |
| Title field | `day_summary` |
| Sort field | `work_date` (descending) |
| Track changes | Yes |
| Editable grid | Yes |
| Amendable | Yes (`amended_from`) |
| Replaces | An earlier holiday-only "Holiday Duty Sheet" (and child), which the install patch deletes. |

**Permissions:**

| Role | Read | Write | Create | Delete | Submit | Cancel | Amend | Print / Email / Report / Export / Share |
|---|---|---|---|---|---|---|---|---|
| HR Manager | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | all |
| System Manager | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | all |
| HR User | ✓ | ✓ | ✓ | – | – | – | – | print, email, report |

**Approval.** The docstring says approval runs through the group's generic **Dynamic Approval** engine (section 09). For an approval rule to be able to match an Overtime Sheet, the install patch adds the group's standard **audit fields** to the doctype (see the table below). Whether an approval rule actually exists on the live site cannot be told from the code: the older docs say none existed on 2026-10-12, so a plain submit by an HR Manager authorises. Either way, the rule is the same: **only `docstatus = 1` counts.**

#### 4.3.1 Overtime Sheet fields

| # | Label | Fieldname | Type | Options / target | Mandatory | Default | Read-only / flags | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | Series | `naming_series` | Select | `OTS-.YYYY.-` | ✓ | `OTS-.YYYY.-` | | |
| 2 | Company | `company` | Link | Company | ✓ | form sets the user's default company on a new doc | in list view, standard filter | Every row's employee must belong to it. |
| 3 | Date | `work_date` | Date | | ✓ | | in list view, standard filter | Description: "A holiday, a Saturday or a working day. Past dates are fine — hours are taken from attendance, not typed here". |
| 4 | Day | `day_summary` | Data | | | | **read-only**, in list view; title field | Computed on validate (see 4.3.4). Example: "Dashain" or "Saturday / Working Day". |
| – | (Column Break) | `column_break_main` | | | | | | |
| 5 | Department | `department` | Link | Department | | | standard filter | Informational only. No code reads it. |
| 6 | Why Extra Work Was Needed | `reason` | Small Text | | ✓ | | | |
| – | Employees (Section Break) | `employees_section` | | | | | | Description: "Pick who was asked in. Work Type is chosen from each person's day; Day, Earns and Category are worked out for you". The word "Category" is a stale leftover. |
| 7 | Employees | `employees` | Table | Overtime Sheet Employee | ✓ | | | Child table, see 4.3.2. |
| – | Totals (Section Break) | `totals_section` | | | | | | |
| 8 | Employees | `total_employees` | Int | | | | read-only | The number of rows. |
| – | (Column Break) | `column_break_totals` | | | | | | |
| 9 | Overtime | `overtime_count` | Int | | | | read-only, in list view | Rows whose entitlement is Overtime. |
| 10 | Replacement Leave Days | `replacement_leave_days` | Int | | | | read-only | Rows whose entitlement is Replacement Leave. This counts rows, not grants actually made. |
| 11 | Worked Hours (measured) | `total_worked_hours` | Float, precision 2 | | | | read-only, in list view | The sum of the rows' measured hours. Written by settlement after submit. |
| 12 | Amended From | `amended_from` | Link | Overtime Sheet | | | read-only, no-copy, print-hide | |

**Audit fields added by patch** (the group-wide audit mechanism; section 09). They sit in an "Audit" section break at the end of the form:

| Label | Fieldname | Type | Flags |
|---|---|---|---|
| Created By | `custom_created_by` | Link → User | read-only, no-copy, print-hide |
| Created On | `custom_created_on` | Datetime | read-only, no-copy, print-hide |
| Modified By | `custom_modified_by` | Link → User | read-only, no-copy, print-hide |

The doctype already has `company`, so no `custom_company` is added. Dynamic Approval rules on this site are written against `custom_created_by`.

#### 4.3.2 Child DocType: Overtime Sheet Employee (customisation)

This is a child table (`istable`) with an editable grid. "Columns" is the grid width.

| # | Label | Fieldname | Type | Options / target | Mandatory | Read-only | No-copy | In grid (cols) | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Employee | `employee` | Link | Employee | ✓ | | | ✓ (2) | The picker is filtered to the sheet's company and status Active. |
| 2 | Name | `employee_name` | Data | fetch from `employee.employee_name` | | ✓ | | ✓ (2) | |
| 3 | Work Type | `work_type` | Select | blank / `Work on Holiday` / `Overtime` | ✓ | | | ✓ (2) | Description: "Chosen for you from the person's day; hours come from attendance". |
| – | (Column Break) | `column_break_row` | | | | | | | |
| 4 | Day | `day_type` | Select | blank / `Holiday` / `Weekly Off` / `Working Day` | | ✓ | | ✓ (1) | Written by the rules. |
| 5 | Earns | `entitlement` | Select | blank / `Overtime` / `Replacement Leave` | | ✓ | | ✓ (2) | Written by the rules. **HR never chooses it.** |
| 6 | Shift | `shift` | Link | Shift Type | | ✓ | | | A snapshot of the rostered shift when validated. Display only. |
| – | Measured from Attendance (Section Break) | `measured_section` | | | | | | | |
| 7 | Worked Hours | `worked_hours` | Float, **precision 4** | | | ✓ | ✓ | ✓ (1) | Description: "Holiday: every hour worked. Working day: the hours outside the shift. Exact to the second, never rounded". **This is the quantity payroll pays.** |
| 8 | Attendance | `attendance` | Link | Attendance | | ✓ | ✓ | | The attendance the hours were measured from. |
| 9 | Note | `settlement_note` | Small Text | | | ✓ | ✓ | | Written by settlement (Overtime rows) or by replacement leave (Replacement Leave rows). |
| 10 | Replacement Leave Granted | `compensatory_leave_request` | Link | Compensatory Leave Request | | ✓ | ✓ | | Description: "Credited automatically once attendance shows the day was worked". |
| 11 | Remarks | `remarks` | Data | | | | | | Free text. |

**Why the four measured fields are no-copy.** Duplicating a sheet once copied each row's hours, attendance and note. The automatic measuring then skipped those rows as "already measured", and one employee was paid 9 hours for each of five copied sheets: 54 hours in one month for days he worked between 0 and 8.6 hours. The fields are now no-copy, and the "unmeasured" test also catches a row whose linked attendance is not this employee's on this date (4.5.3).

**Read-only hours.** `worked_hours` is read-only and not allow-on-submit, so HR cannot type hours. To change them, correct the attendance and re-measure. An old docstring elsewhere claims authorised hours "can be typed over" on the sheet. That is false. Do not build hour entry.

#### 4.3.3 Form behaviour (client side)

| Trigger | Behaviour |
|---|---|
| `setup` | The Employee picker in the rows is filtered to `company = sheet.company` and `status = Active`. |
| `onload` of a new doc with no company | Company is set to the user's default Company. |
| Row `employee` changed | The row's Work Type is **cleared**, then the row is previewed (below). A new person gets the work type their day implies. |
| Row `work_type` changed | The row is previewed. |
| Header `work_date` changed | Every row is previewed again. |
| `refresh` of a **submitted** sheet | Adds the button **"Measure from Attendance"** (4.5.4). |

**Preview** calls the whitelisted server method `preview(employee, work_date, work_type)`, which runs the same rules as the save (4.4) without saving.

- The method returns either `{ok: true, work_type, day_type, day_name, shift, entitlement}` or `{ok: false, message}`. It returns `ok: false` with an empty message when the employee or date is missing.
- **On ok.** The form sets Day, Earns and Shift. It sets Work Type **only if the row's Work Type is blank**, so it never overwrites a choice HR made.
- **On refusal.** The form clears Day and Earns, so a refused row never shows a stale entitlement. It shows the refusal as an orange toast for 7 seconds.

The button's result dialog formats hours as `h:mm:ss`: seconds = round(hours × 3600).

#### 4.3.4 Server validation on save (in this order)

1. **Rows are unique and belong to the company.** For each row:
   - If the employee already appeared on an earlier row → "Row {n}: {name} is listed twice".
   - If the employee's company ≠ the sheet's company → "Row {n}: {name} belongs to {their company}, not {sheet company}".
   - Validation stops at the first such problem.
2. **Apply the rules to every row.** Run the rules engine (4.4) for each row with (employee, work_date, row work_type).
   - On success, write back `work_type` (filled with the day's default if blank), `day_type`, `entitlement` and `shift`. Also remember the day's name (the holiday description) for the summary.
   - Refusals are **collected for all rows**, then thrown together as one message: each line "Row {n}: {reason}", joined by line breaks, with title **"Rows the policy does not allow"**.
   - Why all at once: stopping at the first problem would make HR fix a 30-row sheet one save at a time.
3. **Not already authorised.** No employee on this sheet may appear on **another non-cancelled** sheet (draft or submitted, `docstatus < 2`) for the **same work date**. Otherwise → "Already on another Overtime Sheet for this date: {employee} ({sheet}), …", title **"Authorised Twice"**.
   - Reason: the work would be paid twice.
   - The check spans companies, because it is keyed only on employee + date.
4. **Totals.**
   - `total_employees` = the number of rows.
   - `overtime_count` = the number of rows with entitlement Overtime.
   - `replacement_leave_days` = the number of rows with entitlement Replacement Leave.
   - `day_summary` = the distinct values of each row's day name (the holiday description, e.g. "Dashain"; the weekly-off description; or the day type "Working Day"), sorted alphabetically and joined by " / ".

**There is no paid-period guard.** The sheet does not check whether the month is already paid. Payroll simply will not re-post overtime for an employee whose regular slip for the period is submitted (section 07).

---

### 4.4 The rules engine: who may be on a row and what it earns (customisation)

A single module holds all the rules. The form, the save, settlement and replacement leave all use it, and nothing re-derives them. It deliberately contains **no attendance and no money**.

#### 4.4.1 Day type: resolved per employee, never per company

**Day type of (employee, date):**
- Find the employee's holiday list: the Employee's own Holiday List if set, else the Company's default Holiday List. This is HRMS's standard resolution, using the list currently on the Employee, not a dated one. Lists differ per employee: Teej is a holiday only on the "(Women)" lists.
- Look for a Holiday row on that date:
  - no row → **Working Day** (day name blank);
  - row with `weekly_off` = 1 → **Weekly Off**; day name = the row's description with HTML stripped, or "Weekly Off";
  - any other row → **Holiday**; day name = description, or "Holiday".

This is the same order salary slips and attendance use, so the three never disagree about what a day is.

#### 4.4.2 Rostered shift window

**Shift window of (employee, date):**
- The latest **submitted, Active** Shift Assignment with `start_date ≤ date` and (`end_date` empty or ≥ date), ordered by start_date descending. Otherwise the Employee's `default_shift`. Otherwise **none**.
- start = date + Shift Type `start_time`; end = date + Shift Type `end_time`. If end ≤ start (an overnight shift), end += 1 day.
- This is resolved from assignment dates, not from punches, so a shift is found even on a day with no punches.

#### 4.4.3 Default work type

If the row's Work Type is blank: a day type of Holiday or Weekly Off → **Work on Holiday**; a Working Day → **Overtime**.

#### 4.4.4 Decision table

`OT` = Employee `custom_ot_eligibility`, `RL` = Employee `custom_compensatory_leave`. "Holiday" below means Holiday **or** Weekly Off for this employee.

| Work type | Day for this employee | OT | RL | Shift exists | Result |
|---|---|---|---|---|---|
| Work on Holiday | Holiday | 1 | – | any | entitlement **Overtime** |
| Work on Holiday | Holiday | 0 | 1 | any | entitlement **Replacement Leave** |
| Work on Holiday | Holiday | 0 | 0 | any | refused: "{name} has neither Overtime Eligible nor Replacement Leave for Holiday Work ticked on their Employee record, so holiday work earns nothing" |
| Work on Holiday | Working Day | any | any | any | refused: "{name}: {date} is a working day for them — choose Overtime, not Work on Holiday" |
| Overtime | Holiday | any | any | any | refused: "{name}: {date} is {day name or day type} for them — choose Work on Holiday, not Overtime" |
| Overtime | Working Day | 0 | any | any | refused: "{name} is not ticked Overtime Eligible, so cannot be given overtime on a working day" |
| Overtime | Working Day | 1 | – | **no** | refused: "{name} has no shift on {date}, so overtime beyond it cannot be measured" |
| Overtime | Working Day | 1 | – | yes | entitlement **Overtime** |
| any other value | | | | | refused: "Unknown work type {x}" |

`{name}` is the employee's name, falling back to the ID. `{date}` is the formatted AD date.

Consequences:
- An officer or admin (RL ticked) can **never** get working-day overtime.
- OT ticked wins over RL on holidays, but both cannot be ticked anyway (4.2).
- Holiday work does not need a shift.

The result carries `work_type`, `day_type`, `day_name`, `shift` (the shift name, or empty) and `entitlement`.

#### 4.4.5 Working-day overtime measure: "hours outside the shift"

Given the actual in and out datetimes and the shift start and end datetimes:

- If in or out is missing, or out ≤ in → 0.
- worked = out − in (seconds).
- overlap = max(0, min(out, shift_end) − max(in, shift_start)) (seconds).
- **OT hours = (worked − overlap) / 3600**: exact to the second, never rounded.
- A punch window that does not overlap the shift at all counts in full.

**Worked example (06:00–14:00 shift):**

| IN | OUT | Worked | Overlap | OT hours |
|---|---|---|---|---|
| 06:00 | 18:00 | 12:00:00 | 8:00:00 | 4.0000 |
| 05:00 | 14:00 | 9:00:00 | 8:00:00 | 1.0000 |
| 06:05 | 13:50 | 7:45:00 | 7:45:00 | 0.0000 (late arrival / early leaving never reduce OT below 0; no OT either) |
| 05:12:30 | 17:45:40 | 12:33:10 | 8:00:00 | 4:33:10 = **4.5528** |

---

### 4.5 Overtime settlement: measuring hours from attendance (customisation)

The sheet says the company asked; attendance says how long. Neither alone pays anybody:
- a sheet without punches is work not done;
- punches without a sheet are hours nobody asked for.

Settlement writes the hours onto each sheet row, where payroll reads them. **Nothing is paid here.**

#### 4.5.1 Measuring one row

**Inputs:** employee, sheet work date, row work type, row entitlement.

1. **Entitlement is not Overtime** → hours 0, attendance none, note "Earns replacement leave, not overtime". In practice the callers skip such rows entirely and never write this note (4.5.4).
2. **Find the employee's submitted Attendance** (`docstatus = 1`) for the date. If there is none → hours 0, note **"No attendance — called in but did not come"**. Settlement never invents attendance; HR needs to see this rather than have it smoothed over.
3. **Field Duty widening.** If the employee has a submitted Field Duty covering that day (section 02):
   - in = earlier of (punch in, duty start), or the duty start if there is no punch in;
   - out = later of (punch out, duty end), or the duty end if there is no punch out.
   - Hours away on field duty are time at work.
4. **Is it a holiday?** It is a holiday when the row's work type is Work on Holiday **or** the employee's own day type for the date is Holiday or Weekly Off (4.4.1). So a row typed Overtime on what is, by now, a holiday for this person is still measured as holiday work. This covers a holiday added after the sheet was approved.
5. **Absent on a working day.** If the attendance status is **Absent** and it is **not** a holiday → hours 0, note **"Marked absent"**. On a holiday an Absent status is ignored, because a short holiday visit can be called Absent by HRMS's hour thresholds but still has real hours.
6. **One punch.** If in or out is missing → hours 0, note **"Only one punch — the hours cannot be measured"**.
7. **Holiday** → hours = **first IN to last OUT**: (out − in) in seconds / 3600, floored at 0. The attendance's in and out are the day's first and last punches. If either is missing, HRMS's `working_hours` is used instead (unreachable after step 6 in this path). Note **"Hours worked on a holiday"**. No shift is involved, and **the status is ignored**.
8. **Working day.**
   - Resolve the shift window (4.4.2). If there is no shift → hours 0, note "No shift on this date".
   - Otherwise hours = **hours outside the shift** (4.4.5), note "Hours outside the {shift} shift".

Hours are always exact to the second. A **Half Day** status is measured in full; only Absent on a working day is zeroed.

The result is `{hours, attendance (name or none), note}`.

#### 4.5.2 Writing the result

For each measured row:
- write `worked_hours`, `attendance` and `settlement_note` straight to the database on the submitted row, without changing `modified`;
- then write the sheet's `total_worked_hours` = Σ `worked_hours` over all rows.

These writes leave no version history.

#### 4.5.3 "Unmeasured" rows

A row counts as **unmeasured** if either of these is true:
- (a) it links an `attendance` that is **not** this employee's attendance on the sheet's date. This catches rows copied by Duplicate before the fields became no-copy;
- (b) it has **no** note, **no** (zero) hours and **no** attendance link.

The note is the real marker. Every measurement writes one, including those that legitimately land on zero ("called in but did not come"). So a row measured as zero is not mistaken for an untouched one and quietly redone.

#### 4.5.4 When settlement runs

| Trigger | Scope | Overwrites earlier measurements? |
|---|---|---|
| **Overtime Sheet on_submit** | Only if work date < today (a sheet for today or later has no punches yet). Measures this sheet's **unmeasured Overtime** rows. | No |
| **Daily job** (scheduler `daily_long`, around midnight server time) | Every submitted sheet with work date between **today − 62 days** and **yesterday**. Measures **unmeasured Overtime** rows only, committing after each sheet. The 62 days are two BS months: long enough for a late attendance fix, short enough that an old dead row stops being read. | No |
| **"Measure from Attendance" button** (submitted sheet) | Calls the whitelisted method `measure(sheet_name)`. The server checks write permission on Overtime Sheet and refuses a sheet that is not submitted: "{sheet} is not approved yet, so there is nothing to settle". Re-measures **every Overtime row** (Replacement Leave rows are skipped) and **overwrites**, then commits. Returns one line per row, `{employee, employee_name, hours, attendance, note}`, shown as "Name: h:mm:ss — note" in a green "Measured" dialog. The form then reloads. | **Yes** |
| **Backdated shift change** (Shift Request / Shift Assignment submit or cancel that reaches past days; section 03) | Every submitted Overtime row of that employee for the affected dates is re-measured and overwritten, and the sheet total is recomputed. Reason: "hours outside the shift" moved with the shift. | Yes |
| **Punch correction** (a past day's punch added, moved or deleted from the Monthly Attendance BS report or the Employee Checkin form; section 02) | After the day's attendance is rebuilt, the day's Overtime rows are re-measured exactly as above. The old attendance is cancelled with link checks ignored, because the sheet row links it; the row then links the new attendance. | Yes |

The ordering is deliberate. The automatic passes touch only rows **never measured**, so a row HR has re-measured by button is left as HR left it. The corrective passes (shift backdate, punch correction) always re-measure, because the inputs changed.

**Timing gotcha to reproduce or improve.** Suppose a sheet is submitted for a past date while that date has no attendance yet. On submit the row is measured as 0 with the note "No attendance — called in but did not come". The daily job then treats it as measured and never retries. If the attendance arrives later through a path other than punch correction or shift backdate (for example HRMS auto-attendance or self-heal), HR must press **Measure from Attendance**. The retry window only helps sheets submitted **ahead** of the day, which are not measured on submit.

**Hook order on Overtime Sheet on_submit:** (1) the replacement leave grant (4.6), then (2) settlement. They are independent, because each handles only its own entitlement.

---

### 4.6 Replacement leave for holiday work (customisation on top of standard HRMS)

Holiday work by officer and admin staff (row entitlement **Replacement Leave**) earns **one full day of Replacement Leave**. The day is credited through HRMS's own **Compensatory Leave Request** (CLR), submitted automatically on the employee's behalf. This keeps the standard audit trail: the request links the Leave Allocation it created or topped up, and cancelling it takes the day back. It also keeps HRMS's check that the date is a holiday on the employee's list.

#### 4.6.1 Leave Type "Replacement Leave"

Created or updated by a setup patch. The leave-types setup is in section 05; the settings that matter here:

| Leave Type field | Value |
|---|---|
| Name | **Replacement Leave** |
| `is_compensatory` | 1 |
| `is_earned_leave` | 0 |
| `include_holiday` (sandwich rule) | 1 |
| `allow_encashment` | 0 |
| `is_carry_forward` | 0 |

It is **never** allocated by a Leave Policy, only per day by this mechanism.

#### 4.6.2 "Shown up" test

An employee has shown up on a day when:
- **any Employee Checkin** exists for them between 00:00:00 and 23:59:59.999 that day — one punch is enough; **or**
- a **submitted Attendance** exists for them on that date with `in_time` set. This covers a day keyed in by hand, which has no punches.

Hours, status, Half Day and lateness are all irrelevant.

#### 4.6.3 Granting one row

This applies only to rows with entitlement Replacement Leave and no `compensatory_leave_request` yet.

1. If the employee has **not** shown up → write the note **"Replacement leave waits: no punch on this day yet"** and stop. A later run retries.
2. Build a Compensatory Leave Request with:

   | Field | Value |
   |---|---|
   | employee | the row's employee |
   | leave_type | Replacement Leave |
   | work_from_date | the sheet date |
   | work_end_date | the sheet date |
   | half_day | 0 |
   | reason | "Worked {day type or 'a holiday'} on {date}, authorised by {sheet name}" |

   It is flagged `ignore_permissions` and **`shown_up_on_holiday`** (see 4.6.5).
3. Set a database savepoint. Also set an "audit user" context flag (the current user when none is set). Without it, the Leave Allocation that HRMS creates gets no `custom_created_on` audit date. The group's numbering engine needs that date to pick the fiscal year for the allocation's name, and nightly grants otherwise failed with "Date field … is required for Leave Allocation".
4. Insert and submit the request. Standard HRMS then:
   - validates that the employee is active, the dates are valid, and no other CLR overlaps;
   - **validates that the date is a holiday** on the employee's holiday list. Otherwise: "{date} is not a holiday.";
   - **on submit:** needs an **active Leave Period** covering work date + 1 for the employee's company. Otherwise it throws "No Leave Period Found" ("Please create a new Leave Period …"). If an existing submitted Replacement Leave allocation covers work date + 1, it is topped up by 1 day with an additional leave ledger entry. Otherwise a new Leave Allocation is created from work date + 1 to the Leave Period's end, with 1 day. The new leave is therefore usable **from the day after** the holiday worked.
5. **On a validation error:**
   - roll back to the savepoint and clear the message;
   - write the note **"Replacement leave not granted: {reason without HTML}"**;
   - log an Error Log titled "Replacement leave not granted: {sheet} {employee}";
   - return nothing.

   The daily job will retry while the row is within the window.
6. **On success:** write the row's `compensatory_leave_request` = the request name, and the note **"1 day of replacement leave granted"**.
7. Restore the previous audit-user flag.

#### 4.6.4 When granting runs

| Trigger | Behaviour |
|---|---|
| **Overtime Sheet on_submit** | If work date < today: try to grant every row. A sheet for today or the future is left for the daily job. |
| **Daily job** (`daily_long`) | Every submitted sheet with work date from **today − 62 days** to **yesterday**. For each Replacement Leave row: if there is no request yet → grant (4.6.3); if it links a **½-day** request (made before the full-day rule) → resync (4.6.6), which replaces it with a full day. Commits after each sheet. |
| **Overtime Sheet on_cancel** | Take back (4.6.7). |
| **Punch correction of a past day** (section 02) | `recheck_day(employee, day)` → resync (4.6.6) every submitted Replacement Leave row for that employee and date. Each outcome is written to the Attendance Correction Log with type "Replacement Leave" and reason "Follows the corrected punches". A "⚠" outcome is shown to the user as an orange message, and the correction itself never fails because of it. |

#### 4.6.5 Override of the standard Compensatory Leave Request class

The **Compensatory Leave Request** doctype class is replaced, through the class-override hook, with a subclass that changes only one method: **attendance validation**.

- Standard HRMS refuses a full-day CLR unless every day has Attendance that is Present, Work From Home or Half Day. A Half Day forces a ½-day request. Its messages are "You were only present for Half Day on …" and "You are not present all day(s) …".
- The subclass **skips that check when the request carries the flag `shown_up_on_holiday`**. Our grant sets that flag after its own "shown up" test.
- Every request HR files by hand keeps the standard check unchanged.

The holiday check and the Leave Period / allocation logic stay standard.

#### 4.6.6 Resync of one row (grant, top up, take back)

Let **present** = the "shown up" test for the row's employee and date, and **request** = the row's linked CLR.

| present | request | request is ½ day | Action | Message line returned |
|---|---|---|---|---|
| yes | none | – | Grant (4.6.3) | "{date}: 1 day of replacement leave granted ({request})", or nothing if the grant failed |
| yes | yes | no | nothing | – |
| no | none | – | nothing | – |
| yes | yes | **yes** | Cancel the old request (link checks ignored), unlink it, grant a new full day | "{date}: ½ day replaced by 1 day of replacement leave ({new})" |
| no | yes | any | If **used** (below): keep it, note "Kept {request}: already used, so it was not taken back". Otherwise cancel it, unlink it, note "Replacement leave taken back: no punch on this day" | used: "⚠ {date}: replacement leave {request} kept — it has already been taken"; else "{date}: replacement leave {request} taken back — no punch on this day any more" |

If cancelling raises a validation error (for example an allocation that would go negative):
- roll back to the savepoint;
- note "Kept {request}: could not be taken back ({reason})";
- return "⚠ {date}: replacement leave {request} kept — {reason}".

**"Used" test.** days = 0.5 if the request is half-day, else (work_end − work_from) + 1. A request counts as used if the employee's **Replacement Leave balance as of today**, counting all leaves in the allocation period, is **less than** those days. In that case the day, or part of it, has already been taken or approved. Taking it back would leave a negative balance, which HRMS lets through here, so the grant is kept.

#### 4.6.7 Cancelling the Overtime Sheet

For each row with a linked request:

- **Request submitted and used** → keep it. Write the note "Kept {request}: already used, so it was not taken back" and collect "{employee name} ({request})".
- **Otherwise** → if the request is submitted, cancel it (HRMS reverses the allocation: it reduces `new_leaves_allocated`, floored at 0, and writes a negative ledger entry). Then clear the row's link and write the note **"Replacement leave taken back: sheet cancelled"**.

If anything was kept, an orange message titled "Leave already used" says: "Replacement leave kept because it has already been taken: {list}. Cancel or change that leave first if the day should not count."

Cancelling the sheet does **not** change measured hours, and does not touch Additional Salary already posted. Payroll removes it on its next "prepare inputs" run (section 07).

#### 4.6.8 Amending a sheet

Cancel, then Amend. The amended copy has fresh rows: hours, attendance, note and request link are no-copy. Submitting it measures and grants again. A submitted sheet cannot be edited in place.

---

### 4.7 Special Holiday Allowance: Dashain / Tihar day worked (customisation)

**Rule.** Everyone who comes in on a Holiday List date ticked **Special Holiday** is paid a flat amount per such day (200 at setup), **on top of** whatever the holiday already earns them: overtime for OT-eligible staff, replacement leave for officers. OT eligibility does not matter. Saturdays and ordinary public holidays do not earn it. That is why the generic "Worked on Holiday" condition, which counts every date on the Holiday List, could not carry it.

#### 4.7.1 Fields

| Doctype | Label | Fieldname | Type | Placement | Flags | Description |
|---|---|---|---|---|---|---|
| Holiday (child of Holiday List) | Special Holiday | `custom_special_holiday` | Check | after `weekly_off` | default 0, in grid (1 column) | "Dashain, Tihar: everyone who works this day gets the Special Holiday Allowance" |
| Salary Component | Special Holiday Rate | `custom_special_holiday_rate` | Currency | after `custom_condition_type` | shown **and mandatory** only when Condition Type = "Worked on Special Holiday" | "Paid per special holiday worked, to everyone who comes in, on top of overtime" |
| Salary Component | Condition Type (`custom_condition_type`, existing Select; section 06) | – | – | – | option **"Worked on Special Holiday"** appended | – |

When the condition is "Worked on Special Holiday", the Salary Component form **hides** these fields (Unit, Only OT-Eligible Staff, Rate Basis), because this condition is always a flat rate per day for everyone:
- `custom_unit` is hidden for Authorised Overtime, Late Time, Meal Entitlement and Worked on Special Holiday;
- `custom_ot_eligible_only` is hidden for Authorised Overtime, Late Time and Worked on Special Holiday;
- `custom_rate_basis` is hidden for Authorised Overtime, Late Time and Worked on Special Holiday.

**Marking days special.** HR ticks the box on the Holiday row of each list. Alternatively, **Holiday Bulk Update** (section 01) has a **Special Holiday** check ("Dashain, Tihar: everyone who works this day gets the Special Holiday Allowance on top of overtime"):
- On **Add Holiday** with that box ticked, a new holiday row is added with the tick.
- If the date is **already** on a list, its existing row is ticked rather than skipped ("{list}: marked Special Holiday"), because Dashain and Tihar are normally on the lists long before HR marks them special.

Nothing copies the tick into next year's lists, so HR marks it each year.

#### 4.7.2 Salary Component "Special Holiday Allowance" (seeded by patch)

| Field | Value |
|---|---|
| Name / abbr | Special Holiday Allowance / SHA |
| Type | Earning |
| Is tax applicable | 1 |
| Depends on payment days | 0 |
| Remove if zero valued | 1 |
| Is attendance driven (`custom_is_attendance_driven`) | 1 |
| Condition Type | Worked on Special Holiday |
| Unit / Rate Basis | Per Day / Fixed Rate (both ignored) |
| Special Holiday Rate | **200**. Seeded only if blank; a rate HR has set is never reset. |
| Summary group (`custom_summary_group`) | "Special Holiday" (a report column; section 09) |
| Accounts | One row per company, copied from the Basic component's account rows. |

The component validation (section 06) forces Type = Earning for this condition and refuses "Exempted from Income Tax".

#### 4.7.3 Counting and pricing (inside the payroll attendance engine, section 07)

For each **submitted** Attendance row of the employee in the payroll period, the day counts **1** when **all** of these hold:
1. Attendance `custom_worked_on_holiday` = 1. This is set on Attendance validate when the date is on the employee's holiday list (own list, else company default), and re-synced when a list is edited (section 02);
2. status is a "present" status (any Attendance status except Absent, On Leave and Half Day; normally Present or Work From Home) **or** Half Day. A half day on Dashain is still Dashain worked;
3. the date is ticked Special Holiday on the employee's **current** holiday list (own, else company default).

The day never counts by the hour, whatever Unit says.

- **Quantity** = the number of such days.
- **Rate** = the employee's own allowance-row rate if they have one on their salary assignment (rare), else the component's **Special Holiday Rate**.
- **Amount** = round(qty × rate, 2).
- **No eligibility gate:** everyone is paid. No salary-assignment row is needed, and "Only OT-Eligible Staff" is ignored even if left ticked.

**Example.** An office officer (Replacement Leave ticked) works 8:00–12:00 on Dashain Tika, which is ticked special. That earns 1 day of Replacement Leave (4.6) **plus** 1 × 200 = **200** Special Holiday Allowance. An OT-eligible plant worker who works 9 hours that day gets 9 h of overtime (4.9), 2 meals, **and** 200.

**Edge case.** The special dates are read from the employee's holiday list **at payroll time**. Employees are moved onto the new fiscal year's list on 1 Shrawan (section 01), so a special day is only found if payroll for its month runs while the list holding it is still current. This is harmless for Dashain and Tihar (Ashwin / Kartik), but a re-implementer should resolve the list by date.

---

### 4.8 Report: Work On Holiday BS (customisation)

A Script Report on reference doctype Attendance, standard. Roles: HR Manager, HR User, System Manager. It has a total row, and it mirrors the client's Excel "Work On Holiday" sheet.

**What it counts.** For each employee, the number of **Attendance rows with `custom_worked_on_holiday` = 1** in the fiscal year, bucketed by BS month.

Note what is counted:
- rows of **any status**, including Absent;
- **draft and submitted** attendance (`docstatus ≠ 2`);
- regardless of whether an Overtime Sheet exists.

It is a "came in on a holiday" count based on the attendance flag, not a paid-OT count.

**Filters:**

| Label | Fieldname | Type | Default | Notes |
|---|---|---|---|---|
| Fiscal Year | `fiscal_year` | Link Fiscal Year | user default fiscal year | **Required**; server error "Fiscal Year is required." Description: "BS fiscal year, e.g. 82/83 covering Shrawan 2082 to Ashad 2083." The window is the Fiscal Year record's start and end dates (AD). |
| OT Eligibility | `ot_eligibility` | Select All / No / Yes | All | No → only `custom_ot_eligibility` = 0; Yes → only = 1. "All" mirrors the Excel sheet, which lists everyone. |
| Company | `company` | Link Company | user default company | Filters both the employees and the attendance rows. |
| Department | `department` | Link | | Employee filter. |
| Branch | `branch` | Link | | Employee filter. |
| Employee | `employee` | Link | | |
| Employee Status | `status` | Select blank / Active / Inactive / Left | Active | Blank is treated as Active. |

Employees are fetched **with user permissions applied** (Company, and Department / Branch where set), ordered by employee name, with no row limit.

**Columns:**
- S.N.
- Name Of Staff
- OT Eligibility ("Yes" / "No")
- one Int column per BS month **in fiscal-year order**: Shrawan, Bhadra, Ashwin, Kartik, Mangsir, Poush, Magh, Falgun, Chaitra, Baisakh, Jestha, Ashad (BS months 4…12, then 1…3; names from the shared BS calendar in `rdp_common_app`)
- Total

Each attendance date is converted AD → BS and counted under its BS month number.

**Report summary cards:**
- Fiscal Year (blue)
- Employees (grey)
- Total Holiday Work Days (green): the sum of the totals.

Other places where overtime shows (owned by section 09): the **Monthly Attendance BS** report has per-day O.T. (hrs), O.T. Rate and O.T. Amount columns and an O.T. card, and its Summary view has O.T. hours and amount per person. These show the **sheet's measured hours** (Σ `worked_hours` of submitted Overtime rows for that employee and date), not a re-measurement of the attendance. They are priced with the same hourly-rate function payroll uses (4.9.2). Days with no authorised sheet show blank, even when the punches went past the shift.

---

### 4.9 Hand-off to payroll (summary; section 07 owns the engine)

Overtime money reaches the salary slip as **one submitted Additional Salary per employee per component per payroll month**. It is created by the payroll attendance engine ("Prepare Payroll Inputs"). That engine runs automatically when the Payroll Entry **creates** salary slips and again when it **submits** them. Each run replaces the previous run's lines, and an employee whose regular slip for the period is already submitted is skipped (section 07).

Three attendance-driven components read this area's data:

| Component (Condition Type) | Reads from this area | Eligibility gate | Quantity | Rate |
|---|---|---|---|---|
| **Overtime** (`Authorised Overtime`) | Σ `worked_hours` of rows with entitlement **Overtime** on **submitted** sheets, per date | Employee `custom_ot_eligibility` = 1. No salary-assignment row needed. | hours (Per Hour), exact | hourly basic × **1.5** (4.9.2) |
| **Meal** (`Meal Entitlement`) | Whether a submitted sheet row with entitlement **Overtime** exists for the date | `custom_ot_eligibility` = 1, plus the person's meal allowance row (section 07) | meals per day (4.9.3) | the person's meal rate |
| **Special Holiday Allowance** (`Worked on Special Holiday`) | Holiday `custom_special_holiday` + Attendance `custom_worked_on_holiday` | none: everyone | days (4.7.3) | the component's Special Holiday Rate |

#### 4.9.1 Overtime quantity

For each **submitted Attendance row** of the employee in the payroll's BS month (the period is the Payroll Entry's start to end date), take Σ `worked_hours` over submitted Overtime Sheet rows for that employee and date with entitlement **Overtime**. Sum over the month.

- Replacement Leave rows contribute nothing.
- A date with no submitted Attendance contributes nothing. Settlement would have measured it as 0 anyway.
- A component Unit setting such as "Flat per Period" is ignored for overtime: it always counts hours.

#### 4.9.2 Overtime hourly rate: the formula

> **One day = monthly basic ÷ 30. One hour = one day ÷ 8. One overtime hour = one hour × 1.5.**
> **OT rate per hour = Basic ÷ 30 ÷ 8 × 1.5**

Verified in code:
- **Basic** = `base` of the employee's latest **submitted** Salary Structure Assignment with `from_date ≤` the payroll period's end date. If there is none, there is no rate and nothing is paid.
- **Days divisor**, first non-zero wins:
  1. the Overtime component's own field **"Rate: Days per Month"** (`custom_rate_days_per_month`). This is blank on the live setup: it was seeded with 30, then cleared;
  2. **Nepal HRMS Settings → Days per Month for Pay** (`pay_days_per_month`, a single doctype in `rdp_common_app`). Set to **30** by patch (2026-11-25). A value already set is kept;
  3. the BS month's own length (29–32), used only when both are 0.
- **Hours divisor:** the component's **"Rate: Hours per Day"** (`custom_rate_hours_per_day`) if set, else **8**.
- **Multiplier:** **1.5, fixed in code** for Authorised Overtime. The component's "Multiplier" field is hidden for overtime and ignored.
- The rate is kept **unrounded**. Amount = round(Σ hours × rate, 2), computed **once on the month's total hours**, not per day.
- The same rate function feeds the Monthly Attendance BS report's O.T. Rate column. The report prices each day with the assignment in force on that date, while pay uses the one in force at period end. These differ only for a pay change dated inside the month.

**Worked example.** Basic 27,000, one BS month (Bhadra). Shift 06:00–14:00.

| Date | Sheet row | Punches | Measured hours |
|---|---|---|---|
| Working day | Overtime → Overtime | 05:12:30 – 17:45:40 | 4:33:10 = 16,390 s = 4.552778 h |
| Saturday | Work on Holiday → Overtime | 08:55:00 – 16:20:30 | 7:25:30 = 26,730 s = 7.425000 h |

- Hourly basic = 27,000 ÷ 30 ÷ 8 = 112.50. OT rate = 112.50 × 1.5 = **168.75 per hour**.
- Month's hours = 43,120 s = 11.977778 h.
- **Amount** = 11.977778 × 168.75 = **2,021.25**.
- This goes on an Additional Salary for component Overtime, with `custom_quantity` = 11.977778 and `custom_rate` = 168.75 (used by the salary statement, section 09). It is taxed in the month paid (`deduct_full_tax_on_selected_payroll_date` = 1).

The **Overtime** salary component is configured by patch (section 06 owns component setup):

| Field | Value |
|---|---|
| Type | Earning (validation forces this for Authorised Overtime) |
| Is attendance driven | 1 |
| Condition Type | Authorised Overtime |
| Unit | Per Hour |
| Rate Basis | Hourly Basic × Multiplier |
| Multiplier | 1.5 (ignored) |
| Default rate | 0 |
| Depends on payment days | 0 |
| Remove if zero valued | 1 |
| Exempted from income tax | **must be 0**. The validation refuses the tick: overtime is pay. |

If the component is also flagged as an allowance, its kind is "Per Overtime Hour". Its rows carry no rate, and the unit shows as "from basic × 1.5".

#### 4.9.3 Overtime meals (rule owned by section 07; restated because it reads the sheet)

For each attendance row in the period:
- **0** unless the status is present or Half Day, the Employee is OT-eligible, **and** a submitted sheet names them on that date with entitlement **Overtime**. Only the row's existence counts, not its hours, so a holiday authorisation earns meals before its hours are settled.
- **Holiday worked** (Attendance `custom_worked_on_holiday` = 1): meals by the exact first-IN-to-last-OUT hours. ≥ 8 h → 2; ≥ 6 h → 1; less → 0. So 7.99 h → 1 and 5.5 h → 0. These thresholds are fixed in code.
- **Working day:** +1 if the early entry before the shift is ≥ the component's **Time Offset (Hours)** (1.5). +1 if the late exit after the shift is ≥ the same offset. (These are the Attendance deviation fields from section 02.)
- Capped at the component's **Max per Day** (2).

From the tests:
- early 100 min + late 105 min → 2; early 100 + late 30 → 1; 60 + 60 → 0;
- a holiday with 11 h → 2;
- the same punches without a sheet → 0;
- not OT-eligible → 0;
- a Replacement Leave row → 0.

In the worked example above, the working day earns 2 meals (≥ 1.5 h early and ≥ 1.5 h late) and the Saturday earns 1 meal (7.425 h).

#### 4.9.4 HR dashboard touchpoints (section 09)

- **Pending queue:** "Overtime sheets" = draft Overtime Sheets in the user's companies.
- **Monthly close tracker, step "Overtime":**
  - "draft" (showing "{n} draft") if any sheet dated in the month is still draft;
  - "done" if at least one is submitted and none are draft;
  - "none" otherwise.
- **Launcher:** the "Shifts & Overtime" group links to Overtime Sheets. The "Leave" group links to Compensatory Leave.

---

### 4.10 Interactions with other areas

| Event elsewhere | Effect here |
|---|---|
| **Holiday added for a past date** through Holiday Bulk Update (section 01) | Attendance on that date gets Worked on Holiday ticked. The result lists submitted Overtime Sheets for the date under "Overtime Sheets made as a working day, amend them". The sheets are **not** rewritten, because a submitted authorisation is HR's to amend. Settlement already measures such rows as holiday work (4.5.1 step 4). The row still says Work Type Overtime, and saving an amendment requires switching it to Work on Holiday. |
| **Holiday List edited directly** | Attendance `custom_worked_on_holiday` is re-synced for changed dates up to today (section 02). This affects holiday meals, special holiday and the Work On Holiday report. |
| **Backdated shift change** (section 03) | Re-measures that employee's Overtime rows on the affected dates (4.5.4). It is refused if the period is paid. |
| **Punch correction** (section 02) | Re-measures the day's Overtime rows and resyncs the day's Replacement Leave rows (4.5.4, 4.6.4). Both are logged in the Attendance Correction Log. |
| **Field Duty** (section 02) | Widens the in/out window used for measuring (4.5.1 step 3). |
| **Attendance on a holiday** (section 02/03) | There is no late marking and no late-arrival half day on a day with Worked on Holiday ticked. This is consistent with "a holiday has no shift". |

---

### 4.11 Install and patch history relevant to rebuilding

These are the patches in run order, with the end state each one leaves:

1. **Install Overtime Sheet.** Deletes the old Holiday Duty Sheet doctypes. Installs Overtime Sheet and its child. Adds the audit fields.
2. **Leave types (re-run #2).** Creates the **Replacement Leave** type (4.6.1).
3. **Overtime and late fine.** Adds the Rate Basis and Multiplier fields to Salary Component and the condition types "Authorised Overtime" and "Late Time". Configures the existing component "Overtime" (4.9.2).
4. **OT rate fields.** Adds "Rate: Days per Month" and "Rate: Hours per Day" to Salary Component, seeded with 30 and 8.
5. **Meal on authorised overtime.** Marks Meal as OT-eligible only and removes the old holiday-meal hour fields (the thresholds moved into code).
6. **Rate on actual month days.** Clears the seeded 30 from "Rate: Days per Month". The field description now says "Blank: the actual days of the BS month (29–32) … Type 30 to use a flat 30-day month". That description is **stale** since step 12: blank now falls through to Nepal HRMS Settings, which is 30.
7. **Holiday-work rule on Employee.** Creates the two ticks (4.2) and copies the values from Employee Category.
8. **Drop Employee Category.** Removes the category, its tool, the Employee link and the hidden child column.
9. **Re-measure copied overtime rows.** Runs the "unmeasured only" pass over every submitted sheet.
10. **Overtime exact to the second.** Re-measures every submitted Overtime row, except those on a date inside a submitted salary slip of that employee, and recomputes the sheet totals.
11. **Late fine and overtime not tax-exempt.** Unticks "Exempted from Income Tax" on those components.
12. **Special holiday allowance** (4.7). Then **Pay on a 30-day month**: Nepal HRMS Settings `pay_days_per_month` = 30, unless already set.

---

### 4.12 Unused code (do not rebuild)

The rules module exposes a "read API" that nothing calls any more:
- "authorised on date";
- "was authorised";
- "overtime days over a period";
- settlement's "measured hours between two dates".

Payroll and the reports query the sheet rows directly, as described in 4.9 and 4.8. An older doc says the attendance report uses "overtime days". It now uses the per-day measured hours.

---

### Re-implementation checklist for this area

1. **Employee fields.** Add Check `custom_ot_eligibility` ("Overtime Eligible") and Check `custom_compensatory_leave` ("Replacement Leave for Holiday Work") in the Nepal HRMS section, both as standard filters. Add the Employee validate rule that refuses both ticked at once.
2. **Leave Type.** Create "Replacement Leave": compensatory 1, earned 0, include holidays 1, encashment 0, carry forward 0. Ensure an **active Leave Period** exists per company for every fiscal year (section 01/05), or replacement-leave grants will fail with "No Leave Period Found".
3. **DocTypes.** Create the **Overtime Sheet Employee** child and the submittable **Overtime Sheet** exactly as in 4.3.1 and 4.3.2. That includes the no-copy flags on worked hours, attendance, note and request link, read-only Day / Earns / Shift / hours, precision 4 on row hours, naming `OTS-.YYYY.-`, the title field `day_summary`, and the permissions table. Add the audit fields (Created By / Created On / Modified By) so Dynamic Approval can match.
4. **Rules module.**
   - Day type per employee from the current holiday list (own, else company default).
   - Shift window from the latest active, submitted Shift Assignment, else the default shift, with overnight handling.
   - Default work type.
   - The decision table 4.4.4 with its exact messages.
   - "Hours outside shift", exact to the second.
   - A whitelisted `preview` returning `{ok, …}`.
5. **Overtime Sheet validate**, in order: unique and same-company rows → evaluate all rows and throw every refusal together ("Rows the policy does not allow") → "Authorised Twice" check across non-cancelled sheets on the same date → totals and day summary.
6. **Form script.** Employee picker filtered to company and Active. Default company. Live preview on employee, work type and date change: fill Work Type only when blank, clear Day / Earns on refusal, show an orange toast. A "Measure from Attendance" button on submitted sheets, with a result dialog in h:mm:ss.
7. **Settlement.**
   - Measure one row per 4.5.1: field-duty widening; holiday told by work type **or** the employee's list; Absent zero only on working days; one punch → 0; holiday = first IN to last OUT ignoring status; working day = outside shift; the exact notes.
   - Write hours, attendance and note without touching `modified`, and update the sheet total.
   - Implement the "unmeasured" test (4.5.3).
8. **Settlement triggers.**
   - on_submit (past dates only, unmeasured rows only);
   - a daily job over the last 62 days to yesterday (unmeasured rows only);
   - the button (all Overtime rows, overwrite, write permission required, refuse unsubmitted);
   - re-measure from backdated shift changes and punch corrections.
9. **Compensatory Leave Request subclass.** Skip HRMS's attendance check only when the flag `shown_up_on_holiday` is set. Register it as the doctype class override.
10. **Replacement leave.**
    - "Shown up" test (any punch, or attendance with in-time).
    - Grant per 4.6.3: savepoint, audit-user flag so the allocation gets its created-on date, the notes, the Error Log on failure.
    - on_submit grant for past dates.
    - A daily job over the last 62 days: grant missing rows, convert ½-day grants to full days.
    - on_cancel take-back with the "used" balance test and the orange warning.
    - The resync table 4.6.6, called from punch correction, with results written to the Attendance Correction Log.
11. **Hook order on Overtime Sheet on_submit.** Replacement-leave grant first, then settlement. Register both daily jobs in the long daily queue. They may run in any order relative to attendance self-heal, because each rescans its window nightly.
12. **Special holiday.**
    - Add Holiday `custom_special_holiday` (Check, after weekly_off, in grid).
    - Add Salary Component `custom_special_holiday_rate` (Currency, shown and required for the new condition).
    - Append the condition "Worked on Special Holiday".
    - Hide Unit / OT-only / Rate Basis for it.
    - Seed the component "Special Holiday Allowance" (SHA, Earning, taxable, rate 200, accounts copied from Basic).
    - Add the Special Holiday check to Holiday Bulk Update (it ticks existing rows too).
    - In the payroll engine: count days with holiday flag + present/half-day + special date; pay everyone at the row rate, else the component rate.
13. **Payroll hand-off (with section 07).**
    - Overtime component (Authorised Overtime, Earning, Per Hour, not tax-exempt).
    - Quantity = Σ submitted-sheet Overtime-row hours on dates with submitted attendance.
    - Gate = OT eligible.
    - Rate = basic ÷ (component days, else Nepal HRMS Settings days = 30, else BS month length) ÷ (component hours, else 8) × 1.5 (fixed).
    - Amount = round(total hours × rate, 2).
    - Post as a submitted Additional Salary carrying quantity and rate.
    - The meal rule is gated by an Overtime-entitlement row on the date.
14. **Work On Holiday BS report** per 4.8: Fiscal Year required; OT eligibility filter; employees via a permission-aware query; BS-month buckets in Shrawan→Ashad order; counts of attendance rows with the holiday flag (any status, non-cancelled); total row; summary cards.
15. **Reports and dashboard wiring (section 09).**
    - Monthly Attendance BS O.T. columns read the sheet hours and the shared rate function.
    - HR dashboard: draft-sheet queue, monthly "Overtime" step, the neither-tick data gap, launcher links.
16. **Data migration, if moving history.** Measured hours must be exact to the second (no half-hour rounding), and duplicated rows must not carry another day's measurements.
