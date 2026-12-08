## 09. Reports, dashboards, prints, notifications, scheduler, cross-cutting

This section covers everything that reads HR and payroll data without being one step of the monthly pipeline: the HR reports, the HR Dashboard page and HR menu, the payslip print format and the e-mails, the scheduled jobs, the order in which document hooks fire, the class overrides, permissions and roles, the Dynamic Approval engine as used on HR documents, the read replica, the automated tests (read as a specification), and a glossary of Nepali and BS terms.

Conventions used throughout:

- **BS** = Bikram Sambat (Nepali calendar). **AD** = Gregorian. Every stored date is AD. BS is computed for display, filtering and grouping.
- BS month numbers are calendar numbers: 1 = Baisakh … 12 = Chaitra. The fiscal year runs **Shrawan (4) → Ashadh (3 of the next BS year)**. "83/84" = Shrawan 2083 to Ashadh 2084 = 17 July 2026 to 16 July 2027 (AD).
- The BS-month **select option** used on our forms and reports is the string `"NN - Name"`, for example `05 - Bhadra`. Parsing takes the leading number.
- "**Month period**" means the AD start and end dates of a BS month as payroll uses them. The month-period helper (section 01) first looks for a **Nepal BS Period** record for the company, then a global one, and otherwise uses the plain Nepali calendar. It returns start date, end date, a label such as "Bhadra 2083", and a "source" text (for example "Nepali calendar").
- "**Last finished month**" (also called the default month) is the BS month before the one running today. It is computed by the same helper, so it honours Nepal BS Period. It returns fiscal year, BS year, the `"NN - Name"` option and a label.
- **Standard** means stock Frappe/ERPNext/HRMS behaviour that we rely on. **Ours** means our customisation. **rdp_common_app** means our shared Nepal app, which provides the BS calendar conversion, the BS Salary Slip class, Nepal HRMS Settings and Nepal BS Period.

Cross-references: 01 Foundation, 02 Attendance capture, 03 Shifts & time measurement, 04 Overtime & holiday work, 05 Leave, 06 Pay masters, 07 Monthly payroll run, 08 Special payouts & year-end.

---

### 9.1 Conventions shared by every HR report

#### 9.1.1 Report type, access and where they run

All HR reports are **Script Reports** (server code plus a client script) in our app module "Avinash Group App", standard = Yes.

| Report | Ref doctype | Roles allowed | Frappe "Add Total Row" |
|---|---|---|---|
| Monthly Attendance BS | Attendance | HR Manager, HR User, System Manager | Yes |
| Work On Holiday BS | Attendance | HR Manager, HR User, System Manager | Yes |
| Yearly Leave Details BS | Leave Application | HR Manager, HR User, System Manager | Yes |
| Avinas Salary Statement | Salary Slip | HR Manager, HR User, System Manager | No (it builds its own subtotals) |
| Salary Tax and SSF Deposit | Salary Slip | HR Manager, HR User, System Manager | Yes |
| Loan Summary | GL Entry | Accounts Manager, Accounts User | No (it is an accounts report, see 9.8) |

There is **no** separate "Monthly Attendance Summary BS" report any more. It became the **Summary** view of Monthly Attendance BS. Two patches delete the old Report record (and its Prepared Reports) if a site still has it. The reason given in the code: its client script set a `bs_year` filter while its server required `fiscal_year`, so it always failed on open with "Select Fiscal Year + BS Month or From Date + To Date to run the report." Do not rebuild it as a separate report.

#### 9.1.2 Company scoping of the employee list (ours, deliberate)

The attendance and leave reports fetch employees with Frappe's **permission-aware list call**, with no page limit, not with the call that ignores permissions. The point is that **User Permissions** apply: a user restricted to one Company, or to a Department or Branch, sees only those employees. The code comment says the other call "returns every company's staff to anyone who can open the report". Re-implement it the same way. Attendance, leave and holiday rows are then read for those employees only.

The salary reports select slips by the **Company** filter, which is mandatory.

#### 9.1.3 Employee cell (ours, shared client helper)

A global desk script (loaded on every desk page) defines one shared cell renderer. **Name over ID in one clickable cell**: the employee name (bold-ish, ellipsised) on line 1 and the employee ID (11px, grey, tabular digits) on line 2. The whole cell is a link to `/app/employee/<id>`, with the tooltip "Name — ID". Hover tints the cell #F5F2EE and turns the name the primary colour.

- Used by **Monthly Attendance BS** (both views) and **Yearly Leave Details BS**. The column is declared as **Data**, not Link. A Link column draws its own anchor around the ID alone, which fights the wrapping anchor.
- The row must carry both `employee` and `employee_name`. If a row has no employee (total rows, blank rows), the cell falls back to the default formatter.
- The helper's comment says Work On Holiday BS uses it too, but that report shows a plain "Name Of Staff" text column and has no formatter. **Code wins: Work On Holiday BS does not use it.**

#### 9.1.4 Full-width layout

Monthly Attendance BS and Avinas Salary Statement stretch the desk page to 100% width (12px side padding) because their grids are very wide. The salary statement scopes the CSS to its own route so it cannot leak to other pages. Monthly Attendance BS injects a global style once per page load.

#### 9.1.5 Printing and export

Standard Frappe report menu: **⋯ → Print / PDF / Export** works on every report. A global helper (ours) shows a side-by-side **Portrait / Landscape** dialog, with neither button pre-selected, for any report that registers a "Download PDF" inner button, and appends the chosen orientation to the download URL. It also injects a portrait print stylesheet into the blank pop-up window Frappe uses for report printing. Loan Summary has its own server-rendered PDF (9.8). The HR attendance and salary reports use the standard report print.

#### 9.1.6 Read replica

When the site flag "read from replica" is on, every Script Report run and every list view reads from a MariaDB replica. The HR Dashboard's endpoints and document forms always read the master. See 9.18.

---

### 9.2 Monthly Attendance BS — Detail view (one row per employee per day)

**Purpose.** Day-by-day attendance before payroll, and "what happened on this day?". It is the main HR control screen: several correction actions start from it (punch correction, shift correction, late excuse, give leave, early closure, punch import). Those actions are specified in sections 02, 03 and 05. Here they appear only as buttons and cells.

#### 9.2.1 Filters

| # | Label | Fieldname | Type | Options / default | Mandatory | Notes |
|---|---|---|---|---|---|---|
| 1 | View | view | Select | Detail, Summary; default **Detail** | yes | Summary switches to 9.3 |
| 2 | Company | company | Link Company | user default Company | yes | |
| 3 | Fiscal Year | fiscal_year | Link Fiscal Year | set on load to the cached default fiscal year | no | Description: "BS fiscal year, e.g. 82/83 covering Shrawan 2082 to Ashad 2083." |
| 4 | BS Month | bs_month | Select | blank, then `04 - Shrawan` … `12 - Chaitra`, `01 - Baisakh`, `02 - Jestha`, `03 - Ashadh` (fiscal-year order); default = **current BS month** computed in the browser from today | no | Description: "Listed in fiscal-year order: Shrawan → Ashadh." |
| 5 | From Date (AD) | from_date | Date | filled automatically from FY + BS Month | no | Description: "Filled from the BS Month. Edit to use an AD range instead." |
| 6 | To Date (AD) | to_date | Date | filled automatically | no | |
| 7 | Shift | shift | Link Shift Type | picker filtered to Shift Types whose `custom_company` = Company | no | |
| 8 | Department | department | Link Department | picker filtered to the Company | no | |
| 9 | Branch | branch | Link Branch | — | no | |
| 10 | Designation | designation | Link Designation | — | no | |
| 11 | Employee | employee | Link Employee | picker filtered to Company and status Active | no | |
| 12 | Status | status | Select | Active, Inactive, Suspended, Left; default **Active** | no | Employee status |

**Filter autofill (client).** When Fiscal Year, BS Month or Company changes, the client asks the server for the AD range of that FY + month, using the report's own period resolver so a Nepal BS Period override is respected. It then writes From/To Date in one update, so the report runs once. If the user types an AD date by hand, the client clears Fiscal Year and BS Month, so an explicit AD range wins. It detects its own write-backs by remembering the values it wrote, because filter changes arrive through a 100 ms debounce. Whichever pair the user touched last wins, and both stay visible.

#### 9.2.2 Period resolution (server) — never refuses, always explains

Priority, most specific first:

1. **Fiscal Year + BS Month** → that month's period (Nepal BS Period aware). The BS year is derived from the fiscal year and the month: Shrawan to Chaitra take the first year, Baisakh to Ashadh the second. This pair is checked **before** the dates because Frappe date widgets keep stale values between runs.
2. **From Date + To Date** → that AD range (swapped if reversed). Label: "Bhadra 2083" if both dates are in one BS month, else "1 Bhadra → 15 Ashwin 2083".
3. **Only one date** → that date's whole BS month. Note: "Only From Date was set, so the whole of Bhadra 2083 is shown."
4. **Fiscal Year only** → the running BS month if today falls in that FY ("No BS Month was set, so the current month (Bhadra 2083) is shown."), otherwise the FY's last month ("No BS Month was set, so the last month of 82/83 (Ashadh 2083) is shown.").
5. **BS Month only** → that month in the fiscal year covering today, or today's BS year if there is none ("No Fiscal Year was set, so Bhadra 2083 is shown.").
6. **Nothing** → the running BS month ("No period was set, so the current month (…) is shown.").

The note, if any, is shown above the grid in a banner: pale gold background #FAF6EC, 3px left border #C9A227, text #6B5A1E, 13px. If the period's end is before its start: error "To Date cannot be before From Date".

#### 9.2.3 Buttons on the report page

| Button | Who sees it | Does |
|---|---|---|
| Correction Log | everyone who can open the report | Opens the **Attendance Correction Log** list filtered to the Employee filter (if set) and `attendance_date` between From and To (section 02) |
| Give Leave | HR Manager, System Manager | Dialog that files approved Leave Applications for chosen days, at most **62 days** per run (section 05 "leave from report") |
| Close Shift Early | HR Manager, System Manager | Opens the Shift Early Closure month sheet for the Company and From Date, then refreshes (section 03) |
| Early Closures | HR Manager, System Manager | Goes to the Shift Early Closure list |
| Import Punches | HR Manager, System Manager | Dialog: Company, **Download Template**, **Upload Sheet**, Reason (default "Manual attendance sheet (no device punch)"); preview table; **Import**; result "N day(s) entered" plus the refused rows (section 02) |
| Field Duty | HR Manager, System Manager | Goes to the Field Duty list (section 02) |

The server re-checks every role on every action. The client only hides the controls.

#### 9.2.4 Who is listed

Employees matching: status = Status filter (default Active); Company; Department / Branch / Designation / Employee if set; **joined on or before the period end**; relieving date blank **or after the period start**. Ordered by employee name.

The **Shift** filter does not read a field on the Employee, because `default_shift` is blank for nearly everyone. It lists employees with a **submitted Shift Assignment** of that shift overlapping the period (an assignment with no end date counts if it started by the period end), plus employees whose default shift is that shift. An empty result still filters, so nobody is shown. It does not fall back to "everyone".

#### 9.2.5 Data read per run (bulk, then per day)

| Data | Source | Rule |
|---|---|---|
| Attendance | Attendance rows, docstatus draft or submitted (not cancelled), in the period, for the listed employees, company = filter | One per (employee, date) |
| Punches | Employee Checkin, grouped by employee and **calendar day** | First punch and last punch. If the day has one punch, there is no last. **Every punch counts**: no shift window, no log type, no skip flag |
| Holiday list per employee | Employee's own list, else the Company default list (resolved once; section 01) | |
| Holidays | Holiday rows of those lists in the period | date → description, weekly_off |
| Leave | **Approved, submitted** Leave Applications overlapping the period (company = filter), unrolled day by day | A half-day leave is 0.5 on its half-day date. If that date is blank on a one-day leave, the only day is the half day |
| Shift of the day | Attendance's own shift, else the shift **rostered on that date** (Shift Assignment roster, section 03) | A mid-month shift change shows on the day it happened |
| Overtime hours | Hours that a **submitted Overtime Sheet** measured for that employee on that day (section 04) | The same hours pay reads |
| Overtime rate | The rate pay uses: basic ÷ days in the BS month ÷ 8 × 1.5, with the Overtime component's own rate overrides (sections 04, 06). Computed once per person per BS month | 0 if the person has no salary assignment (an error is logged and the hours still show) |
| Edited punches / shift corrections | Correction stamps (section 02) | Drive highlights and tooltips |
| Leave given from the report | Notes on the Leave Application (section 05) | "✎ given" marker |
| Shift Early Closures | Submitted closures in the period for the company (section 03) | Remarks and banner |
| Field Duty | Submitted Field Duty notes per (employee, date) (section 02) | Appended to Remarks |
| Attendance-driven components | Every enabled Salary Component with "Is Attendance Driven" ticked (section 06) | One dynamic column each |

#### 9.2.6 Row logic for one (employee, day)

1. **Holiday label.** If the date is in the person's holiday list: label = holiday description with HTML stripped, upper-cased. A blank description becomes the weekday upper-cased. For a **weekly off** both "Holidays" and "Remarks" get the label (the NGK sheet layout). For a festival or one-off holiday only "Remarks" gets it (or "HOLIDAY").
2. **Leave.** If the day is in approved leave: On Leave = 1, or 0.5 on the half-day date. If Remarks is still blank: "LEAVE — <LEAVE TYPE>" in capitals.
3. **If an Attendance row exists:**
   - Status = the Attendance status.
   - Hours Worked = working hours shown as HH:MM. The minutes are **truncated, never rounded up**, after first rounding the hours to 6 decimals to absorb float noise (8.0 h must not show 07:59). Shown only if hours > 0 or the day has punches.
   - If the day has no punches, First IN / Last OUT come from the Attendance in/out times (attendance keyed in by hand).
   - Worked on Holiday = 1 if it is a holiday **and** the status is Present, Half Day or Work From Home. This is decided from the **holiday list**, not the stored Attendance flag, because the flag is a copy taken at save time and goes stale when the list is edited. Payroll's flag is re-synced on every Holiday List save (section 04).
   - Late In and Before ofc. Time are measured against the shift of that day by the shared day-measure (section 03). A holiday is measured as a holiday.
   - On a holiday the status is rewritten: Present or Half Day → "Worked on Holiday (DASHAIN)"; Absent → "Holiday (DASHAIN)".
4. **If no Attendance row:** holiday → "Holiday (LABEL)" (or "Holiday"); leave → "On Leave"; otherwise **"Not Marked"**.
5. **Punches override the displayed times.** First IN = first punch of the calendar day. Last OUT = last punch (blank if only one). This applies on every kind of day: no attendance yet, Absent, holiday. Times are shown HH:MM:SS.
6. **Stale-mark warning.** If the attendance was marked from times other than the day's first and last punch, Remarks gets: "Marked from 13:05 – 18:09, not the first and last punch: re-mark the day", shown in warning red. The rule: the first punch is more than **1 minute** before the attendance in-time, or a later punch exists and the attendance has no out-time, or the last punch is more than 1 minute after the out-time. Skipped on a day that carries a Leave Application. Why: days bulk-marked while a shift's check-in window was 0 dropped the early punch, so a 05:59 First IN sat beside a Half Day "4 h late". Re-marking the day (the pencil on First IN) fixes it.
7. **Early closure.** If the company closed the shift early that day (and the row has a shift), Remarks gets "Closed early at 14:00 — reason". Leaving at the closing time shows no "Before ofc. Time" (section 03).
8. **Field duty.** Its note is appended to Remarks.
9. **Allowance columns.** For each attendance-driven component: the per-day quantity from the **same rule evaluator** the payroll allowance engine uses (section 07). Days for per-day components, hours for overtime, count for meals. An error in a rule gives 0. Only on days with an Attendance row.
10. **Overtime.** O.T. (hrs) = the sheet-measured hours. O.T. Rate = rate to 2 decimals, only when hours > 0. O.T. Amount = hours × rate, rounded to 2 decimals. Not re-measured from the attendance row, because its stored deviations can lag a shift changed after the punches (the code cites 0 shown against a sheet's 4.5).

#### 9.2.7 Columns (Detail), in order

The first two columns are **frozen** (they stay on screen while the grid scrolls sideways), together with the datatable's own row-number column. They must be contiguous and leading, which is why AD Date is third.

| # | Label | Fieldname | Type | Width | Content |
|---|---|---|---|---|---|
| 1 | BS Date | bs_date | Data | 110 | "DD Monthname", for example "03 Bhadra" |
| 2 | Employee | employee | Data | 190 | Employee cell (9.1.3) |
| 3 | AD Date | ad_date | Date | 100 | |
| 4 | Day | day | Data | 60 | Mon…Sun |
| 5 | Shift | shift | Link Shift Type | 120 | Shift of that day |
| 6 | Department | department | Link Department | 130 | |
| 7 | First IN | in_time | Data | 95 | First punch |
| 8 | Last OUT | out_time | Data | 95 | Last punch |
| 9 | Hours Worked | working_hours | Data (right) | 80 | HH:MM |
| 10 | Status | status | Data | 95 | Chip (9.2.8) |
| 11 | Late In (min) | late_minutes | Int | 80 | |
| 12 | Before ofc. Time (min) | before_office_minutes | Int | 130 | Minutes left before the shift ended |
| 13 | Late Excused | late_excused | Check | 100 | The Attendance's Late Excused tick, reason as tooltip |
| 14 | O.T. (hrs) | ot_hours | Float (2) | 80 | |
| 15 | O.T. Rate | ot_rate | Currency | 90 | |
| 16 | O.T. Amount | ot_amount | Currency | 100 | |
| 17 | On Leave | leave_count | Float (1) | 65 | 1, 0.5 or blank |
| 18 | Worked on Holiday | work_in_holiday | Check | 110 | |
| 19… | one per attendance-driven Salary Component (label = component name) | `sc_` + component name lower-cased with non-alphanumerics as underscores | Float (2) | 95 | Per-day quantity |
| last-1 | Remarks | remarks | Data | 160 | |
| last | Holidays | holidays_col | Data | 110 | Weekly-off label only |

Hidden row values (not columns) used by the formatter and the totals: attendance name, raw attendance status, edit notes for IN/OUT, shift edit note, leave note, late excuse reason, the "marked from other times" flag, is-holiday flag.

#### 9.2.8 Colours and cell formatting (Detail)

- **Status chip** (rounded pill, 0.85em, bold). Colours are deliberately soft:

| Status | Text | Background |
|---|---|---|
| Present, Work From Home, any "Worked on Holiday (…)" | #3F6F52 | #E8F1EA |
| Half Day | #96662A | #FAF0DE |
| On Leave | #456A9E | #E8EFF8 |
| Absent | #A64E5B | #FAEAEC |
| Holiday (…) | #70569C | #F0EAF8 |
| Not Marked | muted text, italic | light grey |

- **Leave given from the report**: the chip sits in an amber "edited" box (background #FCF3DC, inset 3px left bar #C9A227) with "✎ given" in #A07A1C. Tooltip: who, when and why.
- **Late In / Before ofc. Time**: 0 shows a muted "—". 1–15 minutes are bold amber #96662A. More than 15 are bold red #A64E5B. The code comment calls 15 minutes a "grace period", but it is used **only for colour**. Late minutes are counted from the shift start with no grace (section 03).
- **Hours Worked**: blank or 00:00 shows "—", else bold.
- **First IN / Last OUT**: for HR Manager or System Manager, on **past days only** (not today), the cell shows a pencil ✎ with the tooltip "Click to correct First IN / Last OUT". A missing punch shows "— —" with "No punch recorded. Click to add it." A corrected time sits in the amber edited box with "✎ edited" and a tooltip giving the device reading, who, when and why.
- **Shift**: editable the same way ("Click to correct this day's shift"). A corrected shift shows amber "✎ changed" with the old shift, who, when and why in the tooltip.
- **Late Excused**: excused → "✓ Excused" with the reason as tooltip. Otherwise "Excuse ✎" for correctors on a day with late minutes. Clicking opens the Late Excuse dialog (section 03).
- **Worked on Holiday** = 1 shows the word "Holiday" in bold purple #70569C.
- **Remarks**: muted, 0.9em, full text as tooltip. Red #A64E5B when the stale-mark warning is present.
- Theme scoped to this report: body text 15px at line-height 1.45 with 8×12px padding, colour #2F3437; even rows #FBFAF9; hover #F3F1EE; headers 12px uppercase, letter-spacing .045em, colour #6B6560 on #F5F3F0; cell borders #EDE9E4; summary values 22px; row height 42px; the datatable's checkbox column is off.
- **Frozen columns** are implemented by hand, because the datatable has no freeze option. Body cells are position-sticky. Header and total-row cells are counter-translated by the scroll offset. Arrow keys scroll the grid. The freeze reads the rendered columns (bs_date or sn, plus employee), not the View filter, so switching views stays stable.

#### 9.2.9 Summary cards (Detail)

Totals are accumulated over every row:

- **Present credit** per working day (holidays give 0 credit): Present, Work From Home and every other "present" status = 1. Half Day **with leave on the same day** = 1: the person came in and took the other half as leave, which is counted under Leave (policy 3.4; on NGI's sheet Tea is 1 for that day). Half Day **without** leave (more than 2 hours late) = 0.5. Everything else = 0. A credit of exactly 0.5 also adds 1 to Half Days.
- The "present" statuses are the Attendance status options **minus** Absent, On Leave and Half Day. A status added later counts as present automatically.
- Absent = days with raw status Absent that are not holidays.
- Worked on Holiday = count of rows with that flag.
- Leave = sum of On Leave (0.5 for a half-day leave). Why: counting each leave date as 1 put NGI's Shrawan 2083 at 129 leave days where the sheet had 114.
- Not Marked = "Not Marked" rows **on employed dates before today**.
- Late Time = late minutes + before-office minutes. Late Time Excused = the same on days with Late Excused, which also counts excused days.
- O.T. Hours = sum of hours. O.T. Amount = Σ(hours × rate), **unrounded per day and rounded once at the end**, as pay does. Summing rounded daily amounts drifted a paisa from the slip.
- Working days per employee = employed dates in the period minus that person's holidays.

Cards, in order. With **N employees ≠ 1**, every summed label gets the suffix " — all N employees":

1. BS Period (label of the period, for example "Bhadra 2083").
2. Employees (only when N ≠ 1). If N = 0, stop here.
3. Working Days in Month: one person → "Working Days in Month"; everyone equal → "Working Days in Month (each)"; different values → shown as a range "25–26". Why: women have their own holiday list (Teej), and joiners or leavers have fewer days.
4. Present Days = present credit + worked-on-holiday days (every day the person came).
5. Working Days Present = present credit.
6. Worked on Holiday.
7. Present Days per Employee (avg) = Present Days ÷ N, 1 decimal (only when N > 1).
8. Half Days (counted ½) (only if any).
9. Absent Days. 10. Leave Days (1 decimal).
11. Not Marked Days (only if any).
12. Late Time (min). 13. Late Time Excused (min) (only if any excused day).
14. O.T. Hours (2 decimals). 15. O.T. Amount (currency).

**Worked example (one employee, Bhadra 2083, 31 days, 5 Saturdays plus 1 festival on the list = 25 working days).** The person was Present on 22 working days, Half Day for lateness on 1, Half Day with a half-day leave on 1, Absent on 1, and came in on 2 Saturdays. Working Days Present = 22 + 0.5 + 1 = 23.5. Half Days = 1. Present Days = 23.5 + 2 = 25.5. Leave Days = 0.5. Absent Days = 1.

#### 9.2.10 Chart (Detail)

- **One employee**: bar chart of hours worked per BS day. Labels are the BS day number only. Colour #2b8a5e. Height 260. Hidden if all values are 0.
- **Several employees**: stacked bar per BS day with buckets Present #2b8a5e, Half Day #c98a12, On Leave #4b7bb5, Absent #c0453a, Holiday #c9c4bd. The bucket is the display status with any "(…)" suffix dropped. Work From Home counts as Present. "Worked on Holiday (…)" falls in no bucket. Buckets that got nothing are dropped from the legend. Holiday is drawn as a bucket so a Saturday does not read as missing data.

#### 9.2.11 Banner of early closures

If any Shift Early Closure falls in the period, the banner (9.2.2) adds: "Shift closed early: 3 Bhadra (2026-08-19): Morning, Day closed at 14:00 — reason; …". If no shifts are listed on the closure, it says "all shifts".

---

### 9.3 Monthly Attendance BS — Summary view (one row per employee)

Reached with **View = Summary**. It uses the same filters, the same period resolution, the same employee list and the same banner. It mirrors the Nepal Gas Udhyog paper attendance sheet.

#### 9.3.1 Per-employee row logic

Loop over every day of the period:

- Overtime hours and amount come **from the sheets**, so they count even on a day with no or a stale Attendance row. Amount += day hours × that day's rate (rate as in 9.2.5).
- Days without Attendance are otherwise skipped.
- **Working Days Present** += credit (as in 9.2.9) on non-holiday days only. Here "Half Day with leave" is detected from the Attendance's own leave_application link.
- **Worked on Holiday** += 1 if it is a holiday on the person's list and the status is Present, Half Day or Work From Home (holiday-list rule, as in Detail).
- **Late Time** += late + early-exit minutes measured against the day's shift. **Late Excused (min)** += the same on excused days.
- Each attendance-driven component's per-day quantity is summed.

Then:

- **Grouped columns**: components that share the same text in the Salary Component field **Summary Group** (custom field `custom_summary_group`, Data, shown only on attendance-driven components; section 06) are summed into one column labelled with that text, in order of first appearance. Examples from the setup: "Meal" for Food + Late Food, "Tea & Conveyance" for Tea + Commute, "Daily Wage", "Special Holiday".
- **Standalone columns**: components with a blank Summary Group get one column each.
- **Leave windows** (approved, submitted Leave Applications, unrolled per day, half-day = 0.5, counted only for dates inside each window):
  - Leave (Current) = the selected period.
  - Leave (Prev Month) = the BS month before the month containing the period start. This uses the **plain calendar** month range, not Nepal BS Period.
  - Leave (Upto Month) = from **1 Shrawan** of the fiscal year containing the period start (plain calendar) to the period end.

#### 9.3.2 Columns (Summary)

| # | Label | Fieldname | Type | Notes |
|---|---|---|---|---|
| 1 | S.N. | sn | Int | Frozen |
| 2 | Employee | employee | Data | Employee cell, frozen |
| 3 | Department | department | Link | |
| 4… | each Summary Group label | `grp_` + slug | Float (2) | width 110 |
| … | each standalone attendance-driven component | `sc_` + slug | Float (2) | width 90 |
| | O.T. (hrs) | ot_hours | Float (**4**) | Exact to the second |
| | O.T. Amount | ot_amount | Currency | 2 decimals |
| | Late Time (min) | late_minutes | Int | Late + left early |
| | Late Excused (min) | excused_minutes | Int | |
| | Present Days | present_days | Float (1) | Working Days Present + Worked on Holiday |
| | Working Days Present | working_present | Float (1) | |
| | Worked on Holiday | worked_on_holiday | Int | |
| | Leave (Current) | leave_current | Float (1) | |
| | Leave (Prev Month) | leave_previous | Float (1) | |
| | Leave (Upto Month) | leave_upto | Float (1) | |

The slug is lower-case, with non-alphanumeric characters turned into single underscores and trimmed.

**Formatting:** O.T. (hrs) shows 4 decimals in bold blue #3E7290 (0 → "—"). Present Days has a pale green proportional bar (#DCEAE0) behind the number, width = value ÷ 31. Worked on Holiday is bold purple #70569C (0 → "—"). Leave columns show "—" for 0.

#### 9.3.3 Cards and chart (Summary)

Cards: BS Period; Employees (if N ≠ 1); Working Days in Month (as Detail); Present Days; Working Days Present; Worked on Holiday; Present Days per Employee (avg) if N > 1; O.T. Hours (4 decimals); O.T. Amount; Late Time (min); Late Time Excused (min). The " — all N employees" suffix applies as in Detail.

Chart: a **histogram**, not a ranking. One bar for each whole number of Present Days (rounded) that somebody reached, ascending. Bar height = number of employees. Colour #2b8a5e, height 260. Why: an earlier chart named the twelve latest people. The code says that answered a question nobody had asked, showed 12 of 107, and made a forwardable league table of lateness.

---

### 9.4 Work On Holiday BS

**Purpose.** How many holidays and Saturdays each person worked, per BS month, over a fiscal year. It mirrors the Excel "Work On Holiday" sheet.

**Filters**

| Label | Fieldname | Type | Default | Mandatory |
|---|---|---|---|---|
| Fiscal Year | fiscal_year | Link Fiscal Year | user default fiscal year | yes ("Fiscal Year is required.") |
| OT Eligibility | ot_eligibility | Select All / No / Yes | All | no. Description: All mirrors the Excel sheet. "No" limits the list to staff whose holiday work earns compensatory (replacement) leave |
| Company | company | Link | user default Company | no |
| Department | department | Link | | no |
| Branch | branch | Link | | no |
| Employee | employee | Link | | no |
| Employee Status | status | Select blank / Active / Inactive / Left | Active (a blank value is treated as Active) | no |

**Logic.** Period = the Fiscal Year record's start and end dates. Employees are filtered by status, the other filters and Employee **Overtime Eligible** (`custom_ot_eligibility`): Yes = 1, No = 0, All = no filter. The count = **Attendance rows not cancelled with the stored flag "Worked on Holiday" = 1** in the FY (company = filter if set), bucketed by the BS month of the attendance date.

- Note the difference from Monthly Attendance BS: this report reads the **stored flag**, not the holiday list (see 9.2.6). It relies on the flag being re-synced when a Holiday List is saved (section 04).
- Note also: drafts count (docstatus not 2), as in Monthly Attendance.

**Columns:** S.N. (Int), Name Of Staff (employee name, Data, 220), OT Eligibility ("Yes"/"No"), then twelve Int columns labelled with the BS month names in fiscal-year order Shrawan … Ashadh (fieldnames `bs_04` … `bs_12`, `bs_01` … `bs_03`), then Total (Int). Frappe's total row sums the numbers.

**Cards:** Fiscal Year (Blue), Employees (Grey), Total Holiday Work Days (Green).

---

### 9.5 Yearly Leave Details BS

**Purpose.** The yearly leave register, in the layout of the Excel "Yearly Leave Details F/Y 2082/083".

**Filters:** Fiscal Year (mandatory, default the user's fiscal year), Company (default user Company), Department, Branch, Employee, Employee Status (blank/Active/Inactive/Left, default Active). Same employee rules as 9.4.

**Logic per employee (FY window = Fiscal Year start to end):**

- **Monthly leave days**: approved, submitted Leave Applications overlapping the FY, walked day by day and bucketed by BS month. Days outside the FY are dropped. Weight per day: if the application is half-day **and** its half-day date lies inside it, 0.5 on that date and 1 on every other day. Otherwise **total_leave_days ÷ calendar span** on each day (a fallback for legacy data). That fallback means holidays excluded by HRMS from total_leave_days are spread across all days of the span.
- **Total Leave Days** = sum of the 12 months (2 decimals).
- **Total Yearly Leave** = sum of **New Leaves Allocated** over all submitted Leave Allocations overlapping the FY, **all leave types together**. Carry-forward (in total allocated) is not used.
- **Total Worked on Holiday** = count of Attendance rows with the stored Worked on Holiday flag in the FY (company-filtered), **but 0 for Overtime Eligible staff**. They are paid for holiday work instead, so it is not counted twice. The sheet's tab is "by OT Eligibility NO staff".
- **Leave Remaining** = min(Total Yearly Leave, Total Yearly Leave − Total Leave Days + Total Worked on Holiday). This is the sheet's formula `IF(R−Q+S < R, R−Q+S, R)`: holiday work offsets leave taken but never lifts the balance above the year's entitlement.
- Remarks: always blank (a free column for print).

**Worked example.** Allocated 33 (21 casual + 12 sick). Took 10. Worked 2 holidays, not OT-eligible: remaining = min(33, 33 − 10 + 2) = **25**. If they took 0 and worked 3: min(33, 36) = **33**.

**Columns:** S.No.; Name Of Staff (fieldname `employee`, Employee cell); Department; twelve Float(2) month columns Shrawan…Ashadh; Total Leave Days; Total Yearly Leave; Total Worked on Holiday (Int); Leave Remaining; Remarks. (Employee number is still on the row but no longer a column.)

**Cards:** Fiscal Year (Blue), Employees (Grey), Total Leave Days (Orange), Total Holiday Work Days (Green).

---

### 9.6 Avinas Salary Statement (the salary sheet)

**Purpose.** Prints each company's monthly salary sheet in the exact layout of the client's old Excel sheet (the Falgun 2082 sheets), **from the slips**. It never recomputes pay. It also checks the payroll journal against the slips.

#### 9.6.1 Filters

| Label | Fieldname | Type | Default | Notes |
|---|---|---|---|---|
| Company | company | Link | user default | mandatory |
| Fiscal Year | fiscal_year | Link | on load: last finished month's FY, if blank | |
| BS Month | bs_month | Select `04 - Shrawan` … `03 - Ashadh` | on load: last finished month | |
| Payroll Entry | payroll_entry | Link Payroll Entry (company = filter, not cancelled) | blank | Restricts the report to one entry's slips |
| Payout | payout_type | Select Salary / Dashain Allowance / Leave Encashment | Salary | mandatory |
| Slips | docstatus | Select "1 - Submitted" / "0 - Draft" | 1 - Submitted | mandatory |

If FY or month is still blank at run time, the server uses the last finished month. Period = month period (Nepal BS Period aware).

**Which slips.** Company = filter, docstatus as chosen, `start_date ≥ period start` **and** `end_date ≤ period end`, the payroll entry if chosen, and the **payout filter**:

- Salary → slips whose Payout Type (`custom_payout_type`) is blank (regular slips).
- Dashain Allowance / Leave Encashment → slips with that payout type (section 08).

Rows are ordered by employee ID. The **department and section are today's**, read from the Employee, not the department copied onto the slip, because the payroll journal also follows today's department. **Section** = the Employee's Department → Payroll Section (`custom_payroll_section`, section 06), mapped Admin & Accounts → **O/O**, Marketing → **S/D**, Plant → **F/P**. No department or no section → "**No Section**".

If there are no slips: empty grid, message "No salary slips for Bhadra 2083." (or "No Dashain Allowance slips for …").

#### 9.6.2 Amounts and quantities

- Amounts come from the slip's Salary Detail rows. Rows marked **statistical** or **do not include in total** are skipped. A component is "on the sheet" if any slip has a non-zero amount for it.
- **Basic Salary** = Basic's **default amount** (the full month). **Net Basic** = Basic's amount (paid). **Deduction** = Basic Salary − Net Basic. **Unpaid Leave** = total working days − payment days.
- **SSF Addition** = the employer 20% earning, as on the slip.
- **Attendance** = days at work in the slip period, counted from submitted Attendance: Half Day = 0.5, any present status = 1. (Unlike the attendance report, a Half Day with leave counts 0.5 here.)
- **Initial Basic** = `custom_initial_basic` on the latest submitted Salary Structure Assignment with from-date ≤ slip end date.
- **OT Hr., Meal Qty., Late Hr.** = the **quantities** recorded on the Additional Salary each slip line came from (custom fields Quantity and Rate on Additional Salary, written by Prepare Payroll Inputs; section 07). The component's **Condition Type** identifies the line: "Authorised Overtime" → OT Hr. and OT Rate; "Meal Entitlement" → Meal Qty.; "Late Time" → Late Hr. and Late Deduction Rate.
- **OT Time** = OT hours as h:mm:ss, to the second. OT Hr. and the rates show 4 decimals, so OT Hr. × OT Rate reproduces the OT column to the paisa.
- **Last Month Net** = net pay of the employee's **submitted regular** slip of the previous BS month. It is always salary, even when Payout ≠ Salary, and always submitted even when Slips = Draft.

#### 9.6.3 Column layout (sheet order)

Fixed columns:

| # | Label | Type | Precision / width |
|---|---|---|---|
| 1 | S. No. | Data | continuous across sections |
| 2 | Employee | Link Employee | |
| 3 | Employee Name | Data | |
| 4 | Section | Data | O/O, S/D, F/P, No Section |
| 5 | Department | Link | |
| 6 | Designation | Link | |
| 7 | Attendance | Float | 1 |
| 8 | OT Hr. | Float | 4 |
| 9 | OT Time | Data | h:mm:ss |
| 10 | Meal Qty. | Float | 0 |
| 11 | Late Hr. | Float | 4 |
| 12 | Initial Basic | Currency | |
| 13 | Basic Salary | Currency | |
| 14 | OT Rate/ Hr. | Currency | 4 |
| 15 | Late Deduction Rate | Currency | 4 |
| 16 | Unpaid Leave | Float | 1 |
| 17 | Deduction | Currency | |
| 18 | Net Basic | Currency | |
| 19 | SSF Addition | Currency | |

Then the component groups, each followed by any component on the slips that the layout does not name, so the columns always add up to Gross and Net:

1. **Fixed allowances**, matched by name (case-insensitive), in this order with these labels: House Rent Allowance → "HRA"; Dearness Allowance; Other Allowance; Fixed Allowance; Fuel Allowance; Maintenance Allowance; Gas Allowance → "Gas"; Education Allowance → "Edu". Then any other earning ticked **Is Allowance** (`custom_is_allowance`), labelled by its name, alphabetical.
2. **Total Allowance** = sum of group 1. **Regular Salary** = Net Basic + SSF Addition + Total Allowance.
3. **Attendance pay**: earnings that are attendance-driven, ordered by Condition Type: "Status = Present" → "**Tea Conveyance**", "Authorised Overtime" → "**OT**", "Meal Entitlement" → "**Meal**", then any other attendance-driven earning by name. They are matched by **condition type, never by name**, because sites name them differently ("Tea & Convience"). Attendance pay is never a fixed allowance, whatever its Is Allowance tick.
4. **Other earnings** not named above, alphabetical.
5. **Gross Salary** = the slip's gross pay.
6. **Deductions**: "SSF" → "SSF"; "Income Tax" → "Tax"; the deduction(s) with Condition Type "Late Time" → "**Late Fine**" (whatever they are called, for example "late comers deduction"); "Salary Advance" → "Regular Advance"; "Dashain Advance"; then other deductions, alphabetical.
7. **Total Deduction**, **Net Payable** (slip totals), **Last Month Net**.

Component column fieldnames are `c_` + the component name scrubbed (lower case, spaces → underscores).

#### 9.6.4 Rows, grouping and totals

- Sections in this order: **O/O, S/D, F/P, No Section**. Empty sections are skipped.
- Each section lists its people, then a bold row "**Sub Total O/O**" (labelled in Employee Name).
- If more than one section has people: a blank row, then each section's subtotal repeated (same values, labelled "Sub Total S/D" …), then **Grand Total** (bold).
- Every numeric column is summed **except** OT Rate/ Hr., Late Deduction Rate and S. No. A sum of rates means nothing. OT Time is recomputed from the summed OT hours.
- The client formatter makes rows flagged bold appear bold.

A message line under the filters reads: "Bhadra 2083: 2026-08-17 to 2026-09-16 (Nepali calendar)." For a payout it starts "Dashain Allowance payout. …".

#### 9.6.5 Summary cards and the journal check

Always: **Employees** (count of slip rows), **Gross Salary**, **Total Deduction**, **Net Payable** (Blue).

Only when **Slips = 1 - Submitted**, the journal check runs:

1. Collect the Payroll Entries of the slips. None → orange card "Payroll Journal: No payroll entry".
2. Find the submitted Journal Entries with **voucher type "Journal Entry"** (so Bank Entries are excluded) that have any account row referencing one of those Payroll Entries. HRMS tags only the payable lines with the Payroll Entry, so the journal is found through them and then read whole. None → orange "Payroll Journal: Not posted".
3. **Section of each expense account.** For each Salary Component Account row of the company, three columns name a section: the row's main account = O/O, `custom_account_marketing` = S/D, `custom_account_plant` = F/P (section 06). Rows whose three columns hold one account (not split by section, for example SSF, tax, late fine) are skipped. The columns are read column by column, O/O first. An account already mapped to a different section is a **clash**, reported as a red card "Education Allowance: S/D column" → "holds the O/O account 547101" (the account number is the part before " - ").
4. **Journal side.** For every line on an account with root type Expense: add its **debit** to the account's section, or "?" if unmapped. Credits are ignored: a late fine booked back to an expense account is a credit line and stays under deductions. Journal net = Σ(credit − debit) on the Payroll Entries' payroll payable account(s).
5. **Sheet side.** Per section: Σ(gross − amounts of earnings whose account is **not an Expense** for this company). On NGI, SSF Addition is booked to SSF Payable, so it can never appear as an expense debit. Each such earning that has an amount gets an orange card "SSF Addition: not an expense" → "posts to 212345; left out of the gross check".
6. **Differences**: a section where |journal − sheet| ≥ 0.5, and net if |journal net − sheet net| ≥ 0.5.
7. **All match** → green card "**Matches Journal**" with the voucher name(s), plus any clash and off-expense cards.
8. **Mismatch** → in this order: the clash and off-expense cards; a red "**Cancelled after posting: <slip>**" → "<name>, net <amount>, still in the journal" for every **cancelled** slip of those Payroll Entries (the usual cause); for each difference a red card "S/D expense: journal 4,57,000.00" → "-11,250.00 vs sheet" (journal minus sheet); then a red "**Journal**" card with the voucher names.

**Worked example of a red pair (from the user guide, NGN Bhadra 2083).** Education Allowance's S/D column held the O/O salary account. So 11,250 that belonged to S/D was debited to the O/O account. The cards read "O/O expense: journal …" → "+11,250.00 vs sheet" and "S/D expense: journal …" → "-11,250.00 vs sheet", together with the clash card naming Education Allowance. Fix: the accountant corrects the account column on the Salary Component, then the journal is corrected. People in "No Section" can never match a section's account; set the Payroll Section on their Department.

**Tests that fix this behaviour** (NGI, Shrawan 83/84, submitted slips; skipped if absent): for every person, Regular Salary + the earning columns after it = Gross; deduction columns = Total Deduction; Gross − Total Deduction = Net; Basic Salary − Deduction = Net Basic. The last row is "Grand Total" and equals Σ slips. Section subtotals add up to the Grand Total. The summary contains "Matches Journal".

---

### 9.7 Salary Tax and SSF Deposit

**Purpose.** The three amounts accounts must deposit each month from salary, each on its own voucher and deadline. Read-only: it posts nothing.

| Deposit | What | To | Deadline |
|---|---|---|---|
| SSF contribution | 31% of basic (20% employer + 11% employee) | Social Security Fund | **15th** of the next BS month |
| SST | The 1% first income-tax band, charged only to staff **outside** SSF | IRD | **25th** of the next BS month |
| Remuneration tax | The rest of the income tax | IRD | 25th of the next BS month |

The deadlines (component, BS day) come from the HR Dashboard's statutory table (9.9.4): "Income Tax" → day 25, "SSF" → day 15. Both reports say they await the accountant's confirmation.

**Filters**

| Label | Fieldname | Type | Default |
|---|---|---|---|
| Company | company | Link, mandatory | user default |
| BS Year | bs_year | Int, mandatory | on load: the BS **calendar** year of the last finished month (for example 2083 for Bhadra 2083, 2084 for Baisakh 2084). It is not "83/84" |
| Salary Month | bs_month | Select `01 - Baisakh` … `12 - Chaitra` (calendar order), mandatory | on load: last finished month |
| Slips | docstatus | Select 1 - Submitted / 0 - Draft, mandatory | 1 - Submitted |

**Which slips.** Company = filter, docstatus as chosen, and **end date between the month period's start and end** (Nepal BS Period aware): a slip belongs to the month in which its pay period ends. This call is permission-aware. **All** slips qualify, including Dashain / encashment payout slips that end in the month. There is no payout filter here, unlike 9.6.

**Per slip:**

- Tax = the slip's "**Income Tax**" component amount, **rounded to 2 decimals first**, because slips store amounts at 5 decimals and deposits are made in paisa. SSF = "**SSF**" deduction (the full 31%). Employer = "**SSF Addition**" earning. CIT = a deduction component named exactly "**CIT**" (0 if HR has not created it).
- SSF Employee 11% = max(SSF − SSF Addition, 0). SSF Deposit 31% = SSF.
- **SSF Applicable** comes from the employee's salary assignment current at the slip end date (`custom_ssf_applicable`, section 06).
- **SST share** = 0 if there is no tax, no slab, or the employee is SSF Applicable (SSF members are waived the 1% band, so all their tax is remuneration tax), or if annual taxable ≤ 0. Otherwise:
  - slab = the company's Income Tax Slab for the month start (section 06), first slab row = the row with the lowest from-amount;
  - band tax = (min(annual taxable, band top) − band from + 1) × band % ÷ 100, the same "+1" arithmetic HRMS uses;
  - total tax = HRMS's slab tax on the annual taxable amount, with SSF Applicable forced to 0 so the 1% band is in;
  - SST = round(month tax × min(band tax ÷ total tax, 1), 2). Remuneration tax = round(tax − SST, 2).
  - Why: the slip holds one Income Tax row (SST is the slab's first band, waived for SSF members by a slab condition; section 06). Each month's deduction spreads the year's tax over the remaining months, so the month's SST share is the deduction × (first-band tax ÷ total annual tax). Over a year the shares add up to exactly the SST charged.

**Worked example (illustrative slab).** Slab rows: 0 – 500,000 at 1%, 500,001 – 700,000 at 10%. Annual taxable = 700,000. Not SSF. Band tax = (500,000 − 0 + 1) × 1% = 5,000.01. Total = 5,000.01 + (700,000 − 500,001 + 1) × 10% = 25,000.01. Month tax on the slip = 2,083.33. SST = 2,083.33 × 5,000.01 ÷ 25,000.01 = **416.67**. Remuneration tax = **1,666.66**.

**Columns:** Employee (Link); Name; **PAN** (only if the site's Employee has `custom_pan` or else `pan_number`); **SSF No.** (only if Employee has `custom_ssf_id_no`); Gross Pay; SSF Employer 20%; SSF Employee 11%; SSF Deposit 31%; CIT; SST (1%); Remuneration Tax; Total Tax Withheld (= tax); Salary Slip (Link). Frappe's total row is on.

**Cards:** "SSF to deposit · by 15 Ashwin 2083" (Blue, Σ SSF 31%); "SST to IRD · by 25 Ashwin 2083" (Orange); "Remuneration tax to IRD · by 25 Ashwin 2083" (Orange); "CIT" (Grey). The deadline is day N of the next BS month: after Chaitra (12) comes Baisakh (1) of BS year + 1. **Message:** "Salary for Bhadra 2083. SST is the 1% band paid by staff outside SSF; it is deposited to IRD separately from remuneration tax. Deadlines await the accountant's confirmation."

---

### 9.8 Loan Summary (accounts report, listed for completeness)

**Not an HR report.** It is about **company borrowings** in the chart of accounts, not employee loans or advances. Its roles are Accounts Manager and Accounts User.

- **Filters:** Company (multi-select; empty = all companies, re-runs on change); From Date (default start of the year; **not used** by the figures, only printed in the PDF header); To Date (mandatory, default today); Show Details (check, re-runs on change).
- **Logic:** for each selected company, find the child accounts directly under the groups named "**Short Term Borrowings**" and "**Long Term Borrowings**" (each child = a "loan type"), and every posting account beneath each child. Cell value = closing balance (Σ credit − debit, not cancelled, posting date ≤ To Date). Loan-type names are normalised across companies by removing "(STL)" and collapsing spaces, so "Short Term Loan (STL)" and "Short Term Loan" share a row. Loan types are ordered by tree position.
- **Rows:** short-term loan types → **Total Short-term Loan** (bold) → blank → long-term types → **Total Long Term Loan** (bold) → blank → **Total Loan Amount** (bold) → **Ratio** (bold; each company's share of the grand total, as "12.34%"). With Show Details, a loan type that has real sub-accounts in some company becomes a heading with blank amounts, followed by its sub-accounts indented in grey (#6b7280, 18px indent).
- **Columns:** Loan Type (260), one column per company labelled with its abbreviation, Total. Amounts are text: "1,234,567.00 Cr" for a net credit, "… Dr" for a net debit, "-" for zero.
- **Print/PDF:** a **Download PDF** button and the report's Print are replaced by a server-rendered A4 PDF (default Landscape; margins 10/8/12/8 mm). Header: company (the single selected company, a comma list, or "**Nepal Gas Group**" when none is selected), title "Loan Summary", "From … To … | Amount in Nepalese Rupee ( NPR )". Pages are filled by line units (Portrait 40, Landscape 30; a loan-type name wraps every 26 characters), with "Page X of Y" in the body. The filter block printed with the report shows "Nepal Gas Group" for an empty Company and leaves out Show Details.

(The user guide also lists **Advance Tax TDS Details**, an accounts report in which salary TDS from the payroll journal appears under the TDS-Remuneration head as "No Subledger". It was not re-read for this section; treat it as accounting scope.)

---

### 9.9 HR Dashboard page, HR menu and HR workspace

#### 9.9.1 Where it appears

- A desk **Page** "HR Dashboard" (route `hr-dashboard`, icon "users"). Roles: HR Manager, HR User, System Manager. Full width, with the HR menu **down the left side**. It refreshes every time the page is shown.
- The same dashboard is **injected at the top of the stock HRMS "HR" workspace**, for users with any of those three roles, with the menu as a **top bar**. Mechanism: a global desk script wraps the workspace page's "show page" so that, after each render of the workspace named "HR", a container is prepended above the workspace body and the dashboard is mounted in it. Coming back to HR refreshes the numbers; leaving hides it. Why: editing the HRMS workspace JSON would be undone by HRMS updates, and in developer mode would write into the HRMS app. Because the box sits outside the workspace editor, "Edit → Save" can never store it. The same script hides HRMS's "Let's Set Up the Human Resource Module" onboarding widget on that page.
- Both mount points call two whitelisted server methods: "get dashboard" and "get menu". Both throw a permission error for users outside the three roles.

#### 9.9.2 Header and controls

Greeting "Namaste, <first name>". Controls: **Company** select ("All companies" plus every company the user may list; remembered in browser storage under the key "hr-dashboard"); a **BS month** stepper (◀ label "Bhadra 2083", the AD range and the day count ▶); **Refresh**. **Next** is disabled beyond the running BS month.

**Month chosen when none is given:** the running BS month, unless it has no data. The server steps back up to **3** months to the latest month that has submitted Attendance in it, or non-cancelled Salary Slips starting on its first day. Why: an empty dashboard on day 1 of every month teaches clerks to ignore it. Month boundaries here are the **plain BS calendar**, not Nepal BS Period (unlike the reports).

**Company check:** a company the user cannot list → "Not permitted for company X" (PermissionError).

#### 9.9.3 KPI tiles (clickable)

| Tile | Colour | Value | Sub-line | Click goes to |
|---|---|---|---|---|
| Employees | blue #2a78d6 | Active employees in scope | "N women · +N joined" / "no joiners" (joined = date of joining in the month) | Employee list, status Active (and company) |
| Attendance rate | green #0f8f4c | (Present + WFH + 0.5 × Half Day) ÷ all marked statuses × 100, 1 decimal; "—" if nothing marked | "N days marked" | Monthly Attendance BS |
| Late arrivals | amber #c47a00 | Σ of HRMS's **late_entry** flag on submitted Attendance in the month | "N% of marked days" | Attendance list: late_entry = 1, submitted, dates in the month |
| Today | violet #6d5bd0 | Distinct employees with a punch today | "punched in · N on leave" (approved, submitted leave covering today) | Employee Checkin list |
| Net payroll (only if the user can read Salary Slip) | rose #d0455e | Σ net pay of submitted slips starting on the month's first day, "Rs 1,23,456" | "N slips · N draft" / "N draft slips" / "Not run for this month" | Salary Slip list, start date = month start |

Note: the code elsewhere states that nothing on this site sets HRMS's `late_entry` flag (lateness is measured by our own fields, section 03), so the Late arrivals tile likely reads 0. Unclear from the code whether this is intended.

#### 9.9.4 Cards (left column, then right column)

**Left column**

1. **Month close** (only if the user can read Salary Slip; one row per **paying** company, that is a company with at least one submitted Salary Structure Assignment from on or before the month end). Six steps, each with a state:

| Step | Done when | Draft when | Note shown |
|---|---|---|---|
| Attendance | any submitted Attendance in the month | — | "N days" |
| Overtime | submitted Overtime Sheets with work date in the month | any draft sheet | "N draft"; "—" (state none, "nothing this month") when no sheet at all |
| Payroll entry | a submitted entry starting on the month's first day | only drafts | |
| Slips | submitted slips starting on the month's first day | any draft slip | count of submitted |
| Journal | any submitted JE (voucher type not Bank Entry) referencing a submitted Payroll Entry of the month | — | |
| Paid | any submitted **Bank Entry** JE referencing it | — | |

Each row shows "done/total" (done includes "none"). States are styled: done green tint with a check; draft amber tint with a clock; to do plain; none faded. Link "Payroll entries →".

2. **Daily attendance**: a stacked SVG bar per BS day (Present + WFH, Half Day, Absent, On Leave) with a legend of totals. **Saturdays** have a shaded band. Hover shows a tooltip with that day's counts. Link "Open report →". Empty: "No attendance marked for Bhadra 2083 yet."
3. **Payroll** (Salary Slip readers): Gross, Deductions, Net pay of submitted slips, plus "Gross by cost centre" (the employee's **payroll cost center**, "No cost centre" if blank), largest first. Link "View slips →". Empty: "N salary slips are still in draft." or "Payroll has not been run for …" with "Run payroll →".
4. **Headcount by company**: horizontal bars of active employees per company abbreviation. Hidden when only one company is in scope.

**Right column**

5. **Due soon** (Salary Slip readers): for each statutory deposit with a non-zero amount on this month's **submitted** slips. "TDS on salary" = Σ "Income Tax" deductions, due on BS day 25 of the next month. "SSF contribution" = Σ "SSF" deductions, the full 31%, due day 15. Each shows "<month> salary, deposit by 25 Ashwin" and a badge: "N days" (amber if ≤ 7), "today" (amber), or "N days late" (red). Legal basis noted in the code: Income Tax Act 2058 s.90 (25 days); Social Security Act 2075 (15 days). Plus a **Dashain allowance** line, "Pay before <BS date>", when the earliest upcoming non-weekly holiday on the companies' default holiday lists whose description contains any of Ghatasthapana / घटस्थापना / Fulpati / फूलपाती / Saptami / सप्तमी / Ashtami / अष्टमी / Nawami / Navami / नवमी / Dashami / दशमी is **≤ 45 days** away. Legal basis: Labour Act 2074, festival allowance paid before the main festival. Dashain's first holiday differs per company list.
6. **Quick actions**: Apply leave (new Leave Application), Attendance (Monthly Attendance BS), Run payroll (new Payroll Entry), New employee.
7. **Needs attention**: "Waiting for approval" queues, counted within the companies, each shown only if the user can read the doctype and the count > 0. Clicking opens the list with those filters:

| Queue | Doctype | Filter |
|---|---|---|
| Leave requests | Leave Application | status Open, draft |
| Attendance requests | Attendance Request | draft |
| Shift requests | Shift Request | status Draft, draft |
| Advances | Employee Advance | draft |
| Overtime sheets | Overtime Sheet | draft |
| Payroll runs | Payroll Entry | draft |

Then "**Employee data missing**" (setup gaps among Active employees in scope), each with its consequence. Clicking opens the Employee report view filtered to the gap:

| Gap | Condition | Consequence shown |
|---|---|---|
| Attendance Device ID | blank | No punch reaches this person |
| Default Shift | blank | Lateness cannot be measured |
| Overtime Eligible / Replacement Leave | both ticks 0 | Holiday work earns neither overtime nor leave |
| Payroll Cost Center | blank | Journal cannot split by cost centre |
| Joining date = birth date | equal | Service years and bonus come out wrong (an import copied birth date into joining date for 71 people) |
| Salary Structure Assignment | no submitted assignment from on or before today | Left out of every payroll run |

If there are no queues and no gaps: "Nothing waiting, no setup gaps."

8. **Decisions due**: Active employees whose Final Confirmation Date (probation) falls within 60 days, Contract End Date within 60 days, or Date of Retirement within 180 days. Sorted by days left, first 6 shown, then "+N more".
9. **On leave this week**: approved, submitted leave overlapping today to today + 6 (at most 20 fetched; first 6 shown), with BS from/to dates and an "Away now" badge.
10. **Next 30 days**: festival holidays (non-weekly) on the companies' default lists, and birthdays and work anniversaries of Active employees (anniversaries under 1 year, or where joining date = birth date, are left out; 29 Feb falls on 1 Mar in other years). Server sends the first 8 people; the card shows 5 plus "+N more in the next 30 days".
11. **Biometric devices** (Biometric Device readers): each device in scope with "last seen <relative time>". State: **Disabled** (grey) if not enabled; **Silent** (red) if never seen or last contact older than its alert threshold (default 120 min); else **Online** (green). Clicking opens the device.

Read-only: nothing on the page writes, and every figure is plain counts and sums of standard rows.

#### 9.9.5 The HR menu

Seven groups, in this order. Each item is shown only if the doctype or report exists, the report is not disabled and is permitted, and the user has read permission (create permission for "new" items):

| Group | Items (label → target) |
|---|---|
| Employees | Employees; New Employee; Allowances & Pay Lines (Salary Component); Departments; Designations; Promotions; Transfers; Separations |
| Attendance | Monthly Attendance (BS) report; Attendance; Punches (Checkins); Attendance Requests; Attendance Fix; Work on Holiday (BS) report; Biometric Devices |
| Shifts & Overtime | Shift Types; Shift Assignments; Shift Requests; Overtime Sheets |
| Leave | Apply Leave (new); Leave Applications; Yearly Leave (BS) report; Leave Allocations; Policy Assignments; Compensatory Leave; Leave Encashment; Holiday Lists; Holiday Bulk Update |
| Payroll | Run Payroll (new Payroll Entry); Payroll Entries; Salary Slips; Salary Statement report; Payroll Adjustments; Additional Salary; Employee Advances; Salary Revisions; Structure Assignments |
| Reports | Ours first: Monthly Attendance (BS), Work on Holiday (BS), Yearly Leave (BS), Salary Statement, Salary Tax & SSF Deposit, Attendance Correction Log. Then **standard HRMS** reports: Leave Balance, Leave Balance Summary, Leave Ledger, Shift Attendance, Salary Register, Bank Remittance, Employee Advance Summary, Employee Birthdays, Employee Analytics |
| Setup | Salary Structures; Salary Components; Income Tax Slabs; Payroll Periods; Leave Types; Leave Policies; Leave Periods; HR Settings; Payroll Settings |

The side menu has a "Search HR…" box ("Nothing matches" when empty) and collapsible groups whose open state is remembered in browser storage. The top-bar version has dropdowns and a search box with a results list.

---

### 9.10 Payslip print format "Salary Slip BS"

- Print Format "**Salary Slip BS**" for Salary Slip: Jinja, standard, custom format, font size 12, margins 12 mm on all sides, page number hidden.
- A patch makes it the Salary Slip **default print format** (a doctype-level property). That is also what HRMS attaches when it e-mails slips (standard HRMS behaviour: it attaches the default format).

**Page 1 layout:**

1. Centred header with a 2px bottom rule: company name (17px); "तलब भुक्तानी विवरण · Salary Slip"; the slip's BS month label (`custom_bs_month`, for example "Bhadra 2083"); "start miti – end miti (AD start – AD end)".
2. Info grid, two pairs per line: Employee (**name** (ID)) | Slip No.; Designation | Department; **PAN** (Employee `custom_pan`, else `pan_number`, else "—") | **SSF No.** (`custom_ssf_id_no`); Joined (Employee `custom_joining_miti`) | Bank (slip bank name or Employee bank name, plus account number).
3. Day strip: Working Days | Payment Days | Leave Without Pay | Absent | Posting (BS) (`custom_posting_miti`). Numbers to 1 decimal.
4. Two-column pay table: Earnings | Amount | Deductions | Amount. Rows are the slip's earnings and deductions **excluding statistical components**, side by side, padded to the longer list. Total row: Gross Pay | Total Deduction.
5. Boxed **Net Pay · खुद भुक्तानी**: rounded total if set, else net pay. Below it, the amount in words (italic).
6. A small note, only when relevant: "Women's tax rebate of N% applied." (`custom_women_rebate`); "Retirement contribution above the yearly cap (amount) is taxed." (`custom_retirement_excess`); "Income tax set by accounts." (`custom_override_income_tax`). See sections 06 and 07.
7. Signature line: Prepared by | Approved by | Received by.

**Page 2 (page break), only if the slip has Daily Breakdown rows** (`custom_daily_breakdown`, child doctype Salary Slip Day, section 07): heading "दैनिक विवरण · Daily Breakdown — <name>, <BS month>". Table columns: Miti | Day | Attendance | Fixed | Earned | Deducted | Detail | Balance. Rows of line type "**Month End**" span the first three columns with their text and show Earned / Deducted / Balance on a grey background. Day rows that are not paid days are greyed. Zero amounts print blank. Final bold row: "Net Pay · खुद भुक्तानी" with the slip's net pay. Rows never split across pages. Font 9.5px.

**Payslip e-mail template (ours, created by patch; HRMS renders the `response` body):**

- Name: "**Salary Slip (BS)**". Subject: "Salary Slip — {{ custom_bs_month }} · {{ company }}".
- Body: "Dear {{ employee_name }}, Your salary slip for **{{ custom_bs_month }}** ({{ custom_start_miti }} to {{ custom_end_miti }}) is attached. {{ company }}".
- Set as Payroll Settings → Email Template **only if Payroll Settings has none**.

There are no other HR print formats in our app or in rdp_common_app.

---

### 9.11 E-mail templates and notifications

#### 9.11.1 Fixture e-mail templates (Dynamic Approval)

Four Email Templates ship as fixtures. The fixture filter is by name, so migrate touches only these four. Admins who want other wording create their own template and link it on the Dynamic Approval Setting.

| Name | Subject | Body (HTML) |
|---|---|---|
| Dynamic Approval Request | `{{ doctype_label }} {{ docname }} — Your Approval Required (Level {{ current_level }})` | Dear {{ approver_name }}, {{ doctype_label }} **{{ docname }}** is awaiting your approval at Level {{ current_level }}. [Click here to approve or reject]({{ doc_link }}) |
| Dynamic Approval Progress | `{{ doctype_label }} {{ docname }} — Approved at Level {{ approved_level }}` | Hello, **{{ approver_name }}** has approved {{ doctype_label }} **{{ docname }}** at Level {{ approved_level }} of {{ total_levels }}. [Click here to open] |
| Dynamic Approval Final | `{{ doctype_label }} {{ docname }} — Fully Approved` | Hello, {{ doctype_label }} **{{ docname }}** has been fully approved (all {{ total_levels }} levels). The final approval was made by **{{ approver_name }}**. [Click here to open] |
| Dynamic Approval Rejected | `{{ doctype_label }} {{ docname }} — Rejected` | Hello, {{ doctype_label }} **{{ docname }}** was **rejected** by **{{ approver_name }}** at Level {{ current_level }}. [Click here to open] |

Render context: doc, docname, doctype_label, doc_link (full URL to the form), approver_name, current_level, approved_level, total_levels, is_final. Every mail also gets an approval-status table appended: one row per level with the approver and their state, Approved rows carrying a timestamp from the history. If the table fails to render, the error is logged and a plain mail is sent.

#### 9.11.2 Other HR notifications

| Notification | Trigger | Recipients | Content |
|---|---|---|---|
| Payslip e-mail | Standard HRMS (Payroll Settings "email salary slip to employee"), on slip submit | Employee | Template "Salary Slip (BS)", PDF of "Salary Slip BS" |
| Bridge down | Hourly heartbeat job, on the **transition** Connected → Disconnected | The device's Alert Recipients | Subject "[Biometric] Bridge for '<device>' has stopped syncing" |
| Bridge recovered | Same job, Disconnected → Connected | Same | "[Biometric] Bridge for '<device>' is syncing again" |
| Daily attendance digest | Cron 13:10 daily | Every e-mail on the company's devices (Digest Recipients and Alert Recipients pooled), one mail per company; a company with no e-mails is skipped | Subject "Attendance digest — <company> — <summary>". Sections: A missed punches (odd punch counts over the last 3 days, excluding today), B not seen today, C device status. Inline tables are trimmed to 15 rows, with the full lists in an attached workbook. Not sent on a company holiday (section 02) |
| Dynamic Approval mails | Workflow actions (9.15) | Next approver / previous approvers / maker | 9.11.1 |
| Missing next-year holiday list | Holiday switch job (9.12) | None; an Error Log entry is written | |
| SMS | Any event, through **SMS Notification Rule** records (Sparrow SMS), wildcard hooks with a cached gate | per rule | Data-driven; no HR rules are shipped |

No HR-specific Notification documents, Client Scripts or Server Scripts are part of the build.

---

### 9.12 Scheduler jobs

All our jobs are registered in our app's hooks. Frequencies: **hourly** = top of every hour; **daily_long** = once a day around midnight, on the long queue (Frappe shuffles the order inside daily_long); **cron** in the site time zone (Asia/Kathmandu).

| Job | Frequency | Ours / std | Purpose and rules |
|---|---|---|---|
| Bridge heartbeat check | hourly | ours | For each **enabled** Biometric Device that has at least one Alert Recipient: connected = last contact time (or, for legacy rows, last sync time) within the device's alert threshold (default 120 min). Mails only on a state change, stored in the device's Connection Status (Connected/Disconnected), so a permanently dead device mails once. Section 02 |
| Attendance self-heal | daily_long | ours | Re-reconciles every (employee, day) in the **last 45 days** that still has unlinked punches, on shifts with auto attendance: links orphan punches to an existing Present/Half Day/On Leave/WFH day; replaces an Absent day with attendance computed from the punches; creates a missing day; re-fetches a missing shift on the punch first. Never marks Absent, never touches a day whose shift may still be running, skips days before the shift's go-live date, at most 3,000 groups per run, rolls back per day. Midnight is after both shifts' checkout buffer (17:00 + up to 4 h). Section 02 |
| BS earned-leave accrual | daily_long | ours | Credits one BS-monthly instalment to every eligible earned-leave allocation. It acts on one day per BS month (allocate-on "First Day" or "Last Day", frequency Monthly) and is safe to run twice. It **replaces** HRMS's stock earned-leave job, which must be **stopped** per site (a patch does it), or every credit lands twice. Why: the stock job uses Gregorian months, is 14–17 days late, and never runs the Ashadh instalment. Has a dry-run mode. Section 05 |
| Holiday list year switch | daily_long | ours | Acts only when a holiday list in use (Company default list, or a woman's own list) no longer covers today. It repoints to the same kind of list (common or "<ABBR> Women <FY>") for the fiscal year that does. It never creates lists (a missing one is written to the Error Log) and never touches a list that still covers today. It cannot be done in advance, because moving early takes away the rest of the old year's holidays. Its own docstring says "daily", but it is registered in daily_long. Section 01 |
| Replacement leave grant | daily_long | ours | For submitted Overtime Sheets with a work date in the **last 62 days up to yesterday**: each row whose entitlement is replacement leave and has no compensatory request yet gets one once the attendance shows the day was worked. Older half-day grants are re-synced to a full day. Section 04 |
| Overtime measure pending | daily_long | ours | For submitted Overtime Sheets in the **last 62 days up to yesterday**: measures the rows never measured (their attendance arrived after submission). Section 04 |
| Daily attendance digest | cron `10 13 * * *` (13:10) | ours | See 9.11.2. Midday so the day is still correctable. At :10 rather than :00 so it does not race HRMS's hourly auto attendance, which fires at :00. Section 02 |
| Auto attendance | hourly_long | std HRMS | Marks attendance from punches on shifts with "Enable Auto Attendance" |
| Last sync of checkin | hourly_long | std HRMS | Moves each shift's Last Sync, which gates auto attendance |
| Auto shift creation | hourly_long | std HRMS | Shift Schedule Assignment → Shift Assignments (we rotate with Shift Assignments directly; section 03) |
| Stock earned-leave accrual | daily_long | std HRMS | **Must be stopped** (see above) |
| Expire allocations | daily_long | std HRMS | Expires leave allocations at their end date |
| Auto leave encashment | daily_long | std HRMS | No-op while HR Settings "auto leave encashment" is off |
| Birthday / anniversary reminders, interviews, etc. | various | std HRMS | No pay effect |
| Nepali deferred revenue | daily | rdp_common_app | Not HR |

Not scheduled on purpose: **Prepare Payroll Inputs** (tea, meal, overtime, late fine, advance instalments) runs only when HR presses the button (section 07). Non-HR jobs in the same hooks (CBMS retry every 5 min, PDC 08:25, LC 08:35, CEO credit snapshot every 4 h at :20, bulk reconciliation hourly at :25) are out of scope.

---

### 9.13 Document events on HR doctypes, in run order

**How Frappe orders hooks (standard).** Within one event: first the doctype's controller method, then each app's doctype-specific hooks in **app install order**, then the wildcard ("*") hooks of each app in install order. Within our app, handlers run in the order they are registered. Our audit handlers are registered first on every audited doctype. On our site the install order is frappe, erpnext, avinashgroup_app, rdp_common_app, hrms, so our handlers run before HRMS's on the same event.

**Our wildcard hooks** (they run after the doctype-specific ones, in this order). On **validate**: Numbering Configuration engine (exits through a cached gate when no rule targets the doctype; no HR doctype has a rule) → Dynamic Approval validate (9.15) → miti filler (fills BS date fields mapped by a "Bs Conversion" record, so documents made by code or import also get BS dates). Also: before_save (numbering, Dynamic Approval), on_update (Dynamic Approval, SMS), before_workflow_action (Dynamic Approval), on_submit / on_cancel / after_insert (SMS), after_delete (series revert), on_update_after_submit (miti filler).

**Audit handlers** on audited HR doctypes (Attendance, Employee, Employee Advance, Expense Claim, Overtime Sheet, Holiday List, Leave Application, Leave Allocation, Payroll Entry, Salary Slip, Salary Structure, Shift Type, Designation, Branch, and the recruitment doctypes): before_insert stamps created-by/on and runs the Fiscal Year check used by naming; before_save stamps modified-by; validate enforces the company lock and company-link matching; autoname applies the "<ABBR>-<PREFIX>-<FY>-#####" names; after_delete steps the series back. Details are in section 01.

Per doctype ("audit" = the audit handler for that event):

| Doctype | Event | Handlers in order (purpose) | Spec in |
|---|---|---|---|
| Attendance | validate | audit → set Worked-on-Holiday flag from the holiday list → Field Duty: a day on submitted duty is not Absent → shift deviation fields (fill a missing shift from the roster; late/early entry/exit minutes) → more than N hours late = Half Day → came in while on approved leave = Half Day, other half Present → wildcards. All on **validate**, not before_save, because HRMS auto attendance inserts already-submitted rows and that path skips before_save | 02, 03 |
| Attendance | before_update_after_submit; on_update_after_submit | Late Excused may change on a submitted day: check, then apply the late rule | 03 |
| Employee Checkin | before_validate, after_insert, on_update, after_delete | Keep the day's IN/OUT alternation; on a past day a manual change re-marks the attendance, re-measures overtime and stamps the punch. before_validate drops a moved punch's attendance link. Device ingest is exempt | 02 |
| Employee | validate | audit → one Attendance Device ID per company → Women's Tax Rebate only for women → Overtime Eligible and Replacement Leave never both ticked → BS dates → (HRMS onboarding check) | 01, 06 |
| Holiday List | on_update | (audit on save) → re-tick Worked on Holiday on attendance for dates that changed | 04 |
| Leave Application | validate | audit → BS dates → maternity/paternity gender check → a year's applications cannot pass its figure | 05 |
| Leave Application | on_submit / on_cancel | leave over a punched day → Half Day / a cancelled leave's past punched days are re-marked | 02, 05 |
| Leave Allocation | validate | audit → gender check → a year cannot grant more than the policy (21 + 12; Karnali 8 + 12) | 05 |
| Leave Encashment | validate; on_submit, on_cancel | price at basic per day, year end / separation only; refresh the draft slip | 08 |
| Shift Request | validate | make room for the request → refuse backdating into a paid period | 03 |
| Shift Request | before_submit | record the past days touched → split the standing assignment | 03 |
| Shift Request | on_submit | re-mark past days on the new shift | 03 |
| Shift Request | before_cancel; on_cancel | record days; re-join the split assignment → re-mark | 03 |
| Shift Assignment | validate; on_submit; before_cancel; on_cancel | paid-period guard; re-mark; record; re-mark | 03 |
| Overtime Sheet | (controller validate applies its rules) on_submit | audit → replacement leave for holiday work → measure never-measured rows | 04 |
| Overtime Sheet | on_cancel | take back replacement leave | 04 |
| Salary Component | validate | allowance kind sets the attendance rule; section accounts must belong to the row's company | 06 |
| Salary Structure | validate; before_update_after_submit | allowances only in Allowance Rates; on a submitted structure a rate changes only through a Salary Revision | 06 |
| Salary Structure Assignment | validate | Allowances table: allowances only, once each, a blank rate takes the structure's, a rate still 0 is refused | 06 |
| Additional Salary | validate | mark leave-encashment rows → tag festival/encashment rows with their payout | 07, 08 |
| Additional Salary | on_submit | link the leave-encashment row back | 08 |
| Payroll Entry | validate | class validate (fill period from the BS month, HRMS validate, missing-attendance warning) → audit → BS period guard → BS dates | 07 |
| Salary Slip | before_validate | set the slip's payout type from its Payroll Entry | 08 |
| Salary Slip | validate | class validate (BS Salary Slip, rdp_common_app) → audit → build the payout slip (first; the others skip payout slips) → add the employee's fixed allowances and recalculate → tax reliefs (retirement cap, women's rebate) → manual income-tax override → BS period guard (slip month = entry month) → Daily Breakdown (last; needs the final net; never blocks) → BS dates and BS month → wildcards | 07, 08 |
| Journal Entry | before_insert | **first in the chain**: give journals HRMS writes (payroll accrual, advance payout) a JV Type before numbering reads it | 07 |

---

### 9.14 Class overrides on HR doctypes

Only one class can be active per doctype; the last app wins. Nobody competes for these.

| Doctype | Class | Owner | What it changes |
|---|---|---|---|
| Salary Slip | BS Salary Slip | rdp_common_app | BS month period, working days = BS month length, proration, tax months left (switched on through Nepal HRMS Settings). **This is why our slip logic is hooks, not a class**: a second override would silently replace it |
| Payroll Entry | Avinash Payroll Entry | ours | Period from the BS month, missing-attendance warning, accrual journal split by section accounts, bank entry requires a Bank/Cash account (07) |
| Leave Policy Assignment | BS Leave Policy Assignment | ours | A mid-year assignment back-fills earned leave in BS months (05) |
| Leave Encashment | Settlement Leave Encashment | ours | The settlement-day balance counts the month's credit still due (08) |
| Compensatory Leave Request | Replacement Leave Request | ours | Requests our replacement-leave code files skip HRMS's Present / half-day check; a full day for turning up at all (04) |
| Leave Application | Backdated Leave Application | ours | Leave over a day already marked Present is allowed; the punched day becomes Half Day under policy 3.4 (05) |
| Employee | Employee Master | std HRMS | Stock |

---

### 9.15 Dynamic Approval as used by HR

A generic, data-driven, multi-level approval engine (ours). It works on any doctype once switched on. For HR it **replaces HRMS's native leave approver on Leave Application**.

#### 9.15.1 Doctypes

**Dynamic Approval Setting** (not submittable; track changes on). Name = "<Document Type>-<Company Abbr>-<6-char random hash>". Permissions: System Manager full; nobody else.

| Label | Fieldname | Type | Options | Mandatory | Default | Notes |
|---|---|---|---|---|---|---|
| Document Type | document_type | Link | DocType | yes | | for HR: Leave Application |
| Company | company | Link | Company | yes | | one setting per company (several allowed) |
| Company Abbr | company_abbr | Data | | | | read-only |
| Is Active | is_active | Check | | | 1 | |
| Approver Table Fieldname | approver_table_fieldname | Data | | yes | custom_approval_approvers | Table field on the target holding the hierarchy |
| Current Level Fieldname | current_level_fieldname | Data | | yes | custom_current_approval_level | Int field on the target |
| Approver Field Name | approver_fieldname | Data | | | | Described as "where the requester selects their approver… auto-populate the hierarchy table". **Not read by any code**; do not implement behaviour for it |
| Approval Rules | dept_config_html | HTML | | | | Client-drawn editor of "sections" |
| Match Criteria | match_criteria | Table | Dynamic Approval Match Criteria | | | hidden; edited through the HTML editor |
| Approvers | approvers | Table | Dynamic Approval Fixed Approver | | | hidden; edited through the HTML editor |
| Send Approval Request Email | enable_approval_notification | Check | | | 1 | |
| Approval Request Template | email_template | Link | Email Template | | | shown if the above is ticked; blank = "Dynamic Approval Request" |
| Send Progress Email | enable_progress_notification | Check | | | 0 | |
| Progress Template | progress_email_template | Link | Email Template | | | blank = "Dynamic Approval Progress" |
| Send Final Approval Email | enable_final_notification | Check | | | 0 | |
| Final Approval Template | final_email_template | Link | Email Template | | | blank = "Dynamic Approval Final" |
| Send Rejection Email | enable_reject_notification | Check | | | 0 | |
| Rejection Template | reject_email_template | Link | Email Template | | | blank = "Dynamic Approval Rejected" |
| Setup Workflow | setup_workflow_html | HTML | | | | help text: use the Setup Workflow button |

Validation: every Match Criteria row needs Field Name and Field Value ("Match Criteria row N: Field Name and Field Value are required.").

Child tables:

| Doctype | Fields |
|---|---|
| Dynamic Approval Match Criteria | Section (Data, reqd), Field Name (Autocomplete, reqd), Field Value (Autocomplete, reqd) |
| Dynamic Approval Fixed Approver | Section (Data, reqd), Approver (Link User, reqd), Approver Name (Data, read-only) |
| Dynamic Approval Approver (the hierarchy row on the target document) | Level (Int, reqd), Approver (Link User, reqd), Approver Name (Data, read-only) |
| Dynamic Approval History (created by Setup Workflow if missing; custom child doctype) | Action (Data), User (Link User), User Name (Data, fetched from the user's full name), Date and Time (Datetime) |

**Setting form UI.** Button **Setup Workflow** (confirm "This will create/update the workflow and custom fields on <doctype>. Continue?", then "Workflow setup complete for <doctype>."). A section editor: **Add Section / Edit Section** dialog with Section Name (unique; "A section named X already exists."), a Criteria grid (Field Name, Field Value) and an "Approvers (in order)" grid (Approver, Full Name). Deleting asks "Delete section X and all its criteria + approvers?".

#### 9.15.2 Setup Workflow (System Manager only, idempotent)

It runs five steps:

1. Creates the history child doctype if it is missing.
2. Creates the four e-mail templates if they are missing.
3. Creates these custom fields on the target doctype if missing (all hidden, no-copy and print-hidden unless stated):
   - "Approval Setting" (`custom_approval_setting`, Link to Dynamic Approval Setting, after amended_from);
   - "Approval Section" (`custom_approval_section`, Data);
   - "Current Approval Level" (the level field, Int);
   - "Current Approver" (`custom_current_approver`, Data, **the gate field**);
   - "Total Approval Levels" (`custom_total_approval_levels`, Int);
   - a visible section "Approval Hierarchy" with the visible, editable table "Approval Hierarchy" (`custom_approval_approvers`, rows Dynamic Approval Approver, allowed on submit);
   - a visible section "Approval History" with the table `custom_approval_history` (Dynamic Approval History, allowed on submit).
4. Creates or updates the active Workflow named "**<Doctype> Approval Workflow**" with Frappe's own workflow e-mail **off**:

| State | Doc status | Notes |
|---|---|---|
| Draft | 0 | |
| Pending Approval | 0 | |
| Approved | 1 | on Leave Application also sets **status = Approved** |
| Rejected | 0 | on Leave Application also sets **status = Rejected**; then flipped to cancelled (below) |

The status bridge applies whenever the target has a Select `status` with both Approved and Rejected. HRMS refuses to submit a Leave Application unless status is Approved or Rejected.

| From | Action | To | Condition (the transition is allowed for role "All") |
|---|---|---|---|
| Draft | Submit for Approval | Pending Approval | none |
| Pending Approval | Approve | Pending Approval | (current approver = me and level > 0 and total > 0 and level < total) or (Administrator and total > 0 and level < total) |
| Pending Approval | Approve | Approved | (current approver = me and level > 0 and total > 0 and level = total) or (Administrator and (total = 0 or level = total)) |
| Pending Approval | Reject | Rejected | current approver = me or Administrator |

Every state's permission rows are the roles that have any DocPerm on the target, except All and Guest (System Manager if none). Missing Workflow State and Workflow Action Master records are created on the fly.

5. A memo-specific layout restore, not HR.

**The gate.** Every wildcard hook does nothing unless the document's doctype **has the field `custom_current_approver`**. So a setting alone does nothing until Setup Workflow has run.

#### 9.15.3 Runtime behaviour

- **Config lookup** (first time): among the active settings for (doctype, company), take each "section". A section matches when **all** its criteria equal the document's field values (string compare, trimmed). A section with no criteria matches nothing. The section with the **most** criteria wins. The setting name and section are then **pinned** on the document, so later lookups skip the scan. No match → no config.
- **Submit for Approval**: total levels = rows in the document's hierarchy table + the section's fixed approvers. Level 1's approver = the table row with level 1 (or by position), and after the table run out, the fixed approvers in order. If total = 0: total 1 and approver **Administrator**. Sets level = 1, total and current approver, and logs "Submitted for Approval".
- **Approve**: total is recomputed from the table, never trusted from the client. If level < total: level + 1, the next approver, state forced to Pending Approval and docstatus 0, log "Approved (Level N)". If it is the last level: state Approved, docstatus 1, log "Approved (Final)".
- **Reject**: logs "Rejected". After the save, **docstatus is written straight to 2 (Cancelled)** on the parent and its child rows. The transition itself cannot go 0 → 2 ("Illegal Document Status"). The maker can then Amend. On amend, the new document restarts at Draft with an empty history and zeroed level fields, keeping the hierarchy table.
- **No config for the company**: Submit for Approval → auto-approved (state Approved, docstatus 1, log "Auto-approved (no matching approval rule)"). Reject → cancelled as above.
- **Validate**: while Pending Approval, only the current approver (or Administrator) may save ("This document is pending approval. Only <name> (the current approver) may make changes."). Rows at levels already approved cannot be deleted or changed ("Cannot delete approver at Level N — this level has already been approved." / "Cannot change approver at Level N — …"). A Rejected document is read-only ("This document has been rejected and is now read-only. No changes are allowed.").
- **On update while Pending**: renumbers the hierarchy rows' levels to 1..N, clamps the level to the total, and rewrites the current approver and total in the database.
- **Notifications** (on update): approval request → the new current approver, on submit and on each intermediate approve, if enabled. Progress → approvers of earlier levels, on intermediate approves, if enabled; the maker is not mailed per step. Final → the **maker always** (unless the maker was the final approver), plus earlier approvers if enabled. Reject → the **maker always** (unless the maker rejected), plus earlier-level approvers if enabled.
- **Administrator bypass**: for workflows whose name ends in "Approval Workflow", the Administrator sees and applies transitions without the role check (the conditions still apply). This is done by overriding Frappe's get-transitions and apply-workflow methods.
- **Client (global scripts)**: a level-progress banner (✔ Lvl1 → ⏳ Lvl2 → ◯ Lvl3); Approve/Reject hidden for anyone who is not the current approver; a rejection-reason dialog; approval fields shown only when an active setting exists for (doctype, company).

#### 9.15.4 What it means for HR

- A patch hides Leave Application's native **Leave Approver** and **Leave Approver Name** fields and sets HR Settings "Leave Approver Mandatory In Leave Application" = 0. Leave approval is meant to go through Dynamic Approval.
- A Leave Application under approval stays draft/Open until the last level. Attendance turns On Leave only from a **submitted, Approved** leave. A leave stuck in approval at payroll time is simply not on the slip.
- **Give Leave from the report** (section 05) does **not** walk the workflow: HR giving the leave is the approval. The application is inserted at the workflow's first state, moved straight to the approved state, and HR is recorded as approver.
- None of our own HR doctypes (Salary Revision, Payroll Adjustment, Overtime Sheet, Attendance Fix, Field Duty, Shift Early Closure, Salary Assignment Upload) uses Dynamic Approval. Their approval is the **Submit** permission (9.16).
- The legacy docs recorded that, on the working site in October 2026, a Leave Application setting existed for NGI only and Setup Workflow had never been run, so Dynamic Approval was inactive there. That is site data, not behaviour. A re-implementer should build the engine and decide per company whether to switch it on.

---

### 9.16 Roles and permissions

**No custom HR roles are created.** Everything uses the standard roles: **System Manager, HR Manager, HR User, Leave Approver, Employee, Employee Self Service**, plus Accounts Manager / Accounts User for Loan Summary.

#### 9.16.1 Permissions on our HR doctypes (as shipped)

| Doctype | Submittable | HR Manager | HR User | System Manager |
|---|---|---|---|---|
| Attendance Correction Log | no | read | read | read, **delete** (nobody can edit an entry) |
| Attendance Fix | yes | all incl. submit/cancel/amend | read | all |
| Biometric Device | no | read/write/create/delete | read | all |
| Biometric Device Command | no | read/write/create/delete | read | all |
| Field Duty | yes | all | read | all |
| Holiday Bulk Update | no | read/write/create/delete | read | all |
| Overtime Sheet | yes | all | read/write/create, **no submit** | all |
| Payroll Adjustment | yes | all | — | all |
| Salary Assignment Upload | yes | all | — | all |
| Salary Revision | yes | all | — | all |
| Shift Early Closure | yes | all | read | all |
| Dynamic Approval Setting | no | — | — | all |

Pages: HR Dashboard and Shift Roster pages for HR Manager, HR User and System Manager. Reports: as in 9.1.1.

#### 9.16.2 Role checks inside actions (server-side)

| Action | Allowed |
|---|---|
| Punch / shift correction from the report, Late Excuse, Give Leave, Import Punches, Field Duty actions, Shift Early Closure sheet | HR Manager, System Manager |
| Repair attendance day / Attendance Fix helpers | HR Manager, System Manager |
| Daily digest preview | System Manager, HR Manager |
| HR Dashboard data and menu | HR Manager, HR User, System Manager; pay blocks additionally need Salary Slip read; queues and devices need read on their doctype |
| Prepare Payroll Inputs | read on the Payroll Entry **and** create on Additional Salary |
| Recompute holiday flags | write on Attendance |
| Overtime "Measure from Attendance" | write on Overtime Sheet |
| Shift rotation move / set periods | Shift Assignment create + submit (+ cancel) |
| Dashain allowance / leave encashment from Payroll Entry | read on the entry + create on Payroll Adjustment / Leave Encashment |
| Setup Workflow | System Manager |

#### 9.16.3 Permission hooks

- **Fiscal Year Access Control** (section 01): `permission_query_conditions` and `has_permission` on a fixed list of transactional doctypes, plus an override of the generic list API, restrict a user to chosen fiscal years per doctype. HR doctypes covered, with the date field used: Additional Salary (from_date), Attendance (attendance_date), Attendance Fix (from_date), Attendance Request, Employee Advance, Expense Claim, Leave Allocation (from_date), Leave Application (posting_date), Leave Encashment, Leave Ledger Entry, Payroll Entry, Salary Slip (posting_date), Salary Structure Assignment (from_date), Shift Assignment (start_date), Shift Request, Gratuity, Full and Final Statement, and others. Administrator and System Managers are exempt, and a user with no access record is unrestricted. Gotchas: Additional Salary is filtered on from_date, which is blank on one-off rows; assignments still in force from an earlier year would be hidden. Employee, Overtime Sheet, Salary Structure, Salary Revision and Payroll Adjustment are not filtered.
- **Company Filter Config** (section 01): Link pickers limited to the document's company, and on audited doctypes a saved cross-company link is refused. This is why every company has its own Shift Types, structures and slabs.
- Our reports use permission-aware employee lists (9.1.2), so User Permissions on Company, Department or Branch narrow every HR report.

---

### 9.17 Naming, audit and Fiscal Year dependency (summary; full spec in section 01)

- HR documents in the audit list are named "<ABBR>-<PREFIX>-<FY>-#####": Attendance ATT, Salary Slip SAL, Payroll Entry PAYR, Leave Application LEAVE, Leave Allocation HR-LAL, Employee Advance EADV, Expense Claim EC.Type (with FY); Employee EMP, Salary Structure SAL-STR, Holiday List, Designation DESIG, Shift Type SHIFT (no FY). Example: NGI-PAYR-83/84-00001.
- **Year-end trap:** naming throws "Missing Fiscal Year" when no Fiscal Year row spans the date. On 1 Shrawan without the new Fiscal Year (with all seven company rows), every Attendance insert fails (device, self-heal, Attendance Fix), the first Payroll Entry and slip of the year cannot be saved, and Leave Allocations made by the year setup fail unless an audit user is set (background jobs set one).
- Track changes (Version history) is on for the audited HR doctypes and our HR doctypes. It is **off for Salary Component**, so changes to component rules leave no Version.

---

### 9.18 Read replica

- Site config: when "read from replica" is set, Frappe sends every function marked read-only to a MariaDB replica (on our server, localhost port 3307). That covers Script and Query Report runs and list views. Writes always go to the master (port 3306).
- HR effect: all the reports in this section and every HR list view read the replica. The HR Dashboard endpoints and document forms read the master.
- Consequences: right after a burst of writes (Prepare Payroll Inputs, Payroll Entry submit), the Salary Statement and Deposit reports may show old figures until the replica catches up; re-run them. A stuck replica is silent: lists show stale rows, and a column added since it stopped shows "unknown column" in list views while forms work. Troubleshooting text for users: "The list views read from a copy of the database that may be behind. Tell IT ('the read replica may be stuck')."
- The legacy docs recorded the flag as switched off on the working site from 2026-10-08 because the replica was stuck. A re-implementer can build without a replica; nothing in the HR code depends on it.

---

### 9.19 Automated tests as specification

These suites run against site data. They skip a case if its data is missing, and most roll back. Each line below is a rule the code is required to keep.

| Area | Asserted rules |
|---|---|
| Attendance pipeline (14) | A punch maps to the employee by **company + device ID** and stamps the company; IN/OUT alternate and re-ingest is idempotent; duplicate punches within the threshold collapse; a manual checkin gets its company by fetch and re-labels the day; a late punch refreshes an existing attendance; editing or deleting a checkin re-syncs the day; a duplicate device ID in one company is refused; shift deviation fields are written; auto attendance marks Present from punches; **more than 2 h late = Half Day, exactly 2 h is not, rule off when the hours setting is 0** |
| Punch correction (13) | A missing OUT is added and the day re-marked; a second correction keeps the original device reading; a single late punch is taken as OUT; refusals (today, paid day, punch outside the new range); a time outside the shift window counts; the report reads the stamps; form add/move/delete re-mark; device ingest is not a correction; a shift correction covers only the chosen day; a reason is required; every correction is logged |
| Leave from report (4) | One application per run of consecutive days; LWP given for two runs; reason required; giving leave on a day that already has a **submitted Present Attendance with no punches** raises a validation error (the user guide instead says such a day "becomes On Leave" with a warning; the test is the stricter rule) |
| BS calendar (6) | FY months map to the right dates; the 12 months tile the fiscal year with no gaps; Nepal BS Period moves a month border; the default month is the last finished month; a Payroll Entry is filled from company + FY + month; month calendar |
| Shift rotation (23) | Rotational moves, bounded periods, refusals on paid months and fixed days, lived days re-marked; fully rolled back |
| Replacement leave (6) | One punch counts as showing up; the attendance check is skipped only for our grants; holiday meal thresholds; "used" reads the balance against the days granted; a sheet cancel keeps a used day and takes back the rest; a used day stays when its punch goes |
| Allowance (26) | Allowance kinds, structure rates and the revision-only rule, assignment rows, fixed allowances on the slip (rate, % of Initial Basic, proration, tax projection), attendance allowances (row required, OT-eligible only, meal rule, previous month), journal by section |
| 30-day pay base (3) | The same daily cut in every month; the overtime hour is off the same day; the arrears share matches the slip |
| Leave encashment (8) / leave recovery (5) | Remaining balance encashed at basic per day; fixed divisor; non-encashable type ignored; days cap; a re-run does not double; a mid-year date or separation-off is refused; the amount waits for the encashment payout. Leave ahead of the credit allowed, past the year refused; a leaver's excess recovered, a leaver with leave left encashed not recovered; a re-run replaces, not doubles |
| Festival allowance (17) / special payout (7) | Service factor (≥ 1 year full, prorated below, nothing after the cutoff, leap year 366, clamp at 1, proration off = full month); minimum service; leaver handling; a re-run does not double; wrong month refused; Dashain stays off the salary slip; the payout slip pays only Dashain and its tax; salary and payout side by side tax the year once; order does not change the payout tax; a second slip of the same kind is refused; leaver encashment on its own slip |
| Payroll recoveries (6) | A month already paid is left alone; a leaver repays the whole advance; a staying employee repays one instalment; recovery is cut to what the slip can bear; late fine and overtime cannot be tax-exempt; leave recovery gives way before the advance |
| Tax relief (5) | The women's rebate needs the tick, not just gender; a blank slab percent = no rebate; a man cannot be ticked; slip tax is cut by the rebate; insurance is cut to each limit |
| Payroll checks (16) | Sheet import matches code only together with name; default month = month after the last payroll, never past the running month; bank entry guard (no payment account / not a bank account); missing-attendance warning with count; an account in two sections is named; a second Prepare Inputs press removes what is no longer due; the button checks the caller's rights; a re-save prorates allowances with the new payment days; a month with no slip and no opening is named in tax history; a new-year slab without the women's rebate is refused; Overtime Eligible + Replacement Leave both ticked is refused; entitlement follows the ticks; Employee Category is gone |
| Special holiday (2) | Only a special day worked counts; everyone at the component's rate |
| Salary statement (2) | See 9.6.5 |
| rdp_common_app BS Salary Slip (5) | The BS slip class (shared app) |

---

### 9.20 Report-related troubleshooting (user-facing answers)

| Symptom | Cause / action |
|---|---|
| Salary sheet shows people under "No Section" | Their Department has no Payroll Section, or they have no Department (section 06) |
| Red card instead of "Matches Journal" | Read the card: a clash card names the component and column to fix on the Salary Component's Accounts row; a "Cancelled after posting" card names a slip still paid by the journal; a Net payable difference means a different payable account or a hand-edited journal |
| Monthly Attendance: red "Marked from … re-mark the day" | Click First IN ✎ and save unchanged; refused inside a submitted slip until it is cancelled |
| OUT − IN ≠ Hours Worked | Expected: First IN / Last OUT are raw punches; Hours come from the attendance, which pay uses |
| List view errors with "unknown column" but forms open | Read replica behind (9.18) |
| Any screen looks wrong after an update | Hard reload (Ctrl+Shift+R) |

---

### 9.21 Glossary of Nepali / BS and local terms

#### 9.21.1 BS months (fiscal-year order)

AD dates shift by a day or two from year to year. The ranges below are typical; FY 83/84 values come from the code and tests.

| No. (calendar) | Month | Devanagari | Approx. AD | Example |
|---|---|---|---|---|
| 4 | Shrawan (also spelled Saun) | साउन / श्रावण | mid-Jul → mid-Aug | Shrawan 2083 = 2026-07-17 → 2026-08-16 |
| 5 | Bhadra (Bhadau) | भदौ | mid-Aug → mid-Sep | Bhadra 2083 = 2026-08-17 → 2026-09-16 |
| 6 | Ashwin (Asoj, Aswin) | असोज | mid-Sep → mid-Oct | Dashain usually falls here or in Kartik |
| 7 | Kartik | कात्तिक | mid-Oct → mid-Nov | Tihar usually here |
| 8 | Mangsir (Mansir) | मंसिर | mid-Nov → mid-Dec | |
| 9 | Poush (Push) | पुस | mid-Dec → mid-Jan | |
| 10 | Magh | माघ | mid-Jan → mid-Feb | |
| 11 | Falgun (Fagun) | फागुन | mid-Feb → mid-Mar | |
| 12 | Chaitra (Chait) | चैत | mid-Mar → mid-Apr | Last month of the BS calendar year |
| 1 | Baisakh | वैशाख | mid-Apr → mid-May | BS **calendar** year changes here (New Year) |
| 2 | Jestha (Jeth) | जेठ | mid-May → mid-Jun | |
| 3 | Ashadh (Asar, Ashad) | असार | mid-Jun → mid-Jul | Last month of the **fiscal** year |

A BS month has 29 to 32 days, varying by year. Month lengths come from the BS conversion table, not a formula.

#### 9.21.2 Terms

| Term | Meaning |
|---|---|
| AD | Gregorian calendar; ERPNext stores dates in AD |
| BS (Bikram Sambat, Vikram Samvat) | The Nepali calendar, about 56 years 8½ months ahead of AD. Books and payroll run on BS months |
| Miti (मिति) | A BS date, shown as "2083-05-03" or "03 Bhadra". Fields named `custom_*_miti` |
| Fiscal year (आर्थिक वर्ष) | 1 Shrawan → end of Ashadh. Written "83/84" (= 2083/084) |
| Nepal BS Period | Optional record (rdp_common_app) that moves a month's first or last day for payroll, per company or globally |
| Dashain (दशैं, Bada Dashain) | The main national festival (Ashwin/Kartik), about 10–15 days. Festival holidays: **Ghatasthapana** (day 1), **Fulpati** (day 7), **Maha Ashtami** (8), **Maha Nawami** (9), **Vijaya Dashami** (10). The **festival allowance** (one month's basic, prorated by service) is paid before it under the Labour Act 2074 (section 08) |
| Tihar (तिहार, Deepawali) | The festival of lights, after Dashain (Kartik). A "Tihar" component may appear on the attendance summary as a Summary Group |
| Teej (तीज) | Women's festival (Bhadra). Women get it as a holiday, so they carry their own holiday list "<ABBR> Women <FY>" |
| Janai Purnima, Krishna Janmashtami, Chhath, Maghe Sankranti, etc. | Other public holidays that appear on holiday lists |
| Saturday (शनिबार) | The weekly off in Nepal (weekly_off holidays) |
| SSF (सामाजिक सुरक्षा कोष) | Social Security Fund. Contribution 31% of basic: 20% employer (paid as the earning "SSF Addition") + 11% employee; the deduction "SSF" holds the full 31%. Deposit by the 15th of the next BS month (Social Security Act 2075) |
| SSF Applicable | Tick on the salary assignment. Unticked = not in SSF, so the person pays the 1% SST band |
| SST (सामाजिक सुरक्षा कर) | Social Security Tax: the 1% first band of income tax, charged only to staff outside SSF; deposited to IRD |
| Remuneration tax (पारिश्रमिक कर) | Income tax on salary above the first band; deposited to IRD by the 25th |
| TDS (अग्रिम कर कट्टी) | Tax deducted at source; salary TDS is booked to TDS-Remuneration |
| अग्रिम कर | "Advance tax", the Nepali heading used for TDS |
| IRD (आन्तरिक राजस्व विभाग) | Inland Revenue Department |
| PAN (स्थायी लेखा नम्बर) | Permanent Account Number, the taxpayer ID, on Employee (`custom_pan` or `pan_number`) |
| CIT (नागरिक लगानी कोष) | Citizen Investment Trust, a retirement contribution that reduces taxable income (retirement cap, section 06); a deduction component named "CIT" |
| Income Tax Act 2058 | Salary TDS deposited within 25 days of month end (s.90) |
| Labour Act 2074 | Festival allowance before the main festival; leave rules |
| Social Security Act 2075 | SSF contributions within 15 days |
| Karnali, Gandaki, Narayani | Regions / provinces in company names (NGK, NGG, NGN). Karnali has a different leave policy (8 casual + 12 sick instead of 21 + 12) |
| O/O, S/D, F/P | Payroll sections: Office (Admin & Accounts), Sales & Distribution (Marketing), Filling Plant (Plant); each has its own salary expense account |
| NPR, Rs | Nepalese Rupee; amounts use South-Asian grouping (1,23,456.00) |
| Namaste (नमस्ते) | The greeting on the HR Dashboard |
| तलब भुक्तानी विवरण | "Salary payment statement", the payslip heading |
| खुद भुक्तानी | "Net payment" |
| दैनिक विवरण | "Daily details", the Daily Breakdown page of the payslip |
| Half Day | Half the day worked: more than 2 hours late, or coming in while on leave (other half Present) |
| Replacement Leave | Compensatory leave day earned for working a holiday, by staff who are not Overtime Eligible |
| Overtime Eligible | Employee tick; only these staff get overtime and meals for holiday work |
| Initial Basic | A person's starting basic on the assignment; HRA is a percentage of it |
| Late Fine | Deduction per late or early minute: basic ÷ BS-month days ÷ 8 ÷ 60 (section 06) |
| Tea & Conveyance (Tea Conveyance) | Per-day-present allowance (condition type "Status = Present") |
| Leave Without Pay (LWP) | Unpaid leave |

---

### Re-implementation checklist for this area

1. Build the shared helpers first (they come from sections 01, 03, 04, 06 and 07): BS month period (Nepal BS Period aware), last finished month, fiscal-year ↔ BS-year mapping, holiday-list resolution (employee then company), the shift-of-the-day roster, the day measure (late and early minutes), sheet-measured overtime hours, the overtime rate, the attendance-driven component rule evaluator, the present-status list (Attendance options minus Absent, On Leave, Half Day), and the payroll-section lookup.
2. Create the global desk script for the stacked **employee cell**, and the report-print orientation helper.
3. Build **Monthly Attendance BS** with the View filter. Implement Detail (9.2): filters, client autofill, the 6-step period resolution with banner notes, the employee rules incl. the Shift filter via Shift Assignments, bulk fetches, the per-day row rules incl. punches-override and the stale-mark remark, the columns with frozen leading columns, colours and chips, cards with the "— all N employees" wording, the two charts, the early-closure banner, the role-gated buttons. Then add Summary (9.3): Summary Group columns, the three leave windows, the histogram chart.
4. Build **Work On Holiday BS** (stored flag, OT Eligibility filter) and **Yearly Leave Details BS** (day-weighted monthly leave, New Leaves Allocated total, holiday credit only for non-OT staff, the capped remaining formula).
5. Build **Avinas Salary Statement**: slip selection with the payout filter, today's department and section, amounts versus default amounts, quantities from Additional Salary, the exact column order and labels, condition-type matching, section grouping with repeated subtotals and grand total, and the journal check with clash and off-expense detection and the cancelled-slip card.
6. Build **Salary Tax and SSF Deposit**: end-date selection, SST share arithmetic identical to HRMS's slab arithmetic, optional PAN and SSF No. columns, cards with BS deadlines (15 / 25 of the next month).
7. (Accounts scope, optional) Build **Loan Summary** with its server-rendered PDF.
8. Build the **HR Dashboard** endpoints (get dashboard with every block in 9.9.4, permission gates on pay, queues and devices; get menu with existence and permission filtering), the shared dashboard client (KPI tiles, cards, SVG chart, company and month controls, storage), the desk Page, and the injection into the stock HR workspace (also hiding the HRMS onboarding widget).
9. Create the **Salary Slip BS** print format (pages 1 and 2) and make it the Salary Slip default print format. Create the "Salary Slip (BS)" e-mail template and set it in Payroll Settings if that is blank.
10. Ship the four **Dynamic Approval** e-mail templates as fixtures. Build the four Dynamic Approval doctypes, the Setup Workflow routine (custom fields, history child doctype, workflow with the status bridge), the wildcard hooks (validate, before_save, on_update, before_workflow_action) behind the `custom_current_approver` gate, the reject-to-cancel flip, notifications, the Administrator bypass and the client banner. Run the Leave Application patch (hide native approver fields, approver not mandatory).
11. Register the **scheduler jobs** of 9.12 with the exact frequencies (hourly heartbeat; daily_long self-heal, BS accrual, holiday switch, replacement-leave grant, overtime measure; cron 13:10 digest). **Stop** HRMS's stock earned-leave job.
12. Register the **document events** in the order of 9.13. Put the slip logic in hooks, not a class, because the shared app owns the Salary Slip class. Register the class overrides of 9.14.
13. Apply **permissions**: the DocPerms of 9.16.1, the server-side role checks of 9.16.2, permission-aware employee lists in every report, and the fiscal-year and company filter hooks from section 01.
14. Make sure a Fiscal Year (with all seven company rows) exists before each 1 Shrawan (9.17).
15. Port the tests in 9.19 as acceptance tests. At minimum: the salary statement sums and journal match, the 2-hour half-day boundary, the BS calendar tiling, and the punch-correction refusals.
