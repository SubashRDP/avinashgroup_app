## 03. Shifts & time measurement

This section covers how a shift is attached to an employee for each date, how punches are matched to a shift, how lateness, early leaving and overtime minutes are measured against that shift, the half-day rules that come from time (more than 2 hours late, coming in while on leave), and every tool that changes shifts: Shift Request, backdated Shift Assignment, bulk rotation, the Shift Roster page, the one-day shift correction, and Shift Early Closure (one doctype plus a month sheet).

Boundaries with other sections:

- Punch capture, Employee Checkin IN/OUT labelling, auto attendance, self-heal, Attendance Fix and its per-day primitive ("reconcile employee day"), punch correction, Late Excused, Field Duty: **section 02**. This section names those primitives where it calls them but does not specify them.
- Overtime Sheet, overtime settlement ("measure row"), replacement leave, holiday work: **section 04**.
- Leave applications and half-day leave: **section 05**.
- Late Fine / attendance-allowance engine, Salary Slip payment days, half-absent days: **sections 06 and 07**.
- Monthly Attendance BS report and HR Dashboard: **section 09**. This section only says which numbers they take from here.

Throughout, "standard HRMS" means behaviour HRMS 15.x already has and we rely on. "Ours" means a customisation in the group app. Nothing in this section is in `rdp_common_app` except the BS date helpers it calls (BS month range, BS month name, AD↔BS conversion; see section 01).

---

### 3.1 The group's shift model (why everything here exists)

1. **Every employee holds one open-ended Shift Assignment, starting on the first day of the fiscal year** (1 Shrawan, BS). That is how attendance marked weeks later still finds the right shift. (Standard HRMS also falls back to `Employee.default_shift` when no assignment covers a date. We rely on that fallback, but the model is assignment-first.)
2. Standard HRMS refuses a second active Shift Assignment that overlaps an existing one ("already has an active Shift Assignment … for some/all of these dates", `MultipleShiftError`). Because everyone already holds an open-ended assignment, **every** stock way of changing a shift fails: Shift Assignment, Shift Assignment Tool, Shift Schedule, and Shift Request from the second month onward. The tools in 3.9–3.14 exist to get around this. They all do the same thing: they **cut the standing assignment around the new dates** (end it the day before, resume it the day after) rather than add an overlapping one.
3. **The shift for a date is decided by the date, not by punch times.** One resolver (3.4) answers "which shift was this person on, on this date", and attendance, deviations, reports, overtime, rotation and the roster page all use it.
4. **Lateness, early leaving and overtime are always measured against the rostered shift's own start and end**, never against the punch-acceptance window (3.5). Presence is decided by the day; pay follows the shift.
5. **Punches are grouped by calendar day (AD) everywhere.** Overnight shifts are only partly supported: HRMS's own window logic handles them, the deviation code handles an end that falls the next day, but the shift correction tool refuses them outright (3.14).
6. **Shift changes may be backdated.** Any change that reaches into days already lived re-marks those days' attendance on the new shift. Any change that reaches into a period with a submitted regular Salary Slip is refused (3.10).
7. **Seconds are dropped.** All four deviation figures are whole minutes, floored (1 min 45 s late = 1 minute). Overtime hours are exact to the second and never rounded.
8. **There is no grace period.** 09:08 on a 09:00 shift is 8 minutes late.

The shifts that exist on the client's sites (examples, not hard-coded except where noted): NGI 6 AM – 2 PM and 12 PM – 8 PM (the two rotational shifts), day shifts such as 9:00 AM – 5:00 PM for NGI and NGK. Every shift takes a 30-minute break at its midpoint (3.6.3). The year-setup routine refuses to start a fiscal year for a company that has no Shift Type (section 01).

---

### 3.2 Shift Type (standard doctype, our fields and behaviour)

#### 3.2.1 Standard Shift Type fields we rely on

These are standard HRMS fields. Their **values** are client configuration, but the code depends on them as described:

| Field (label / fieldname) | How our code uses it |
|---|---|
| Start Time `start_time`, End Time `end_time` | The base for every deviation, the half-day cutoff, the break, the early-closure check, roster labels. If end ≤ start the shift is treated as overnight (end on the next day). |
| Begin check-in before shift start time `begin_check_in_before_shift_start_time` (minutes) | HRMS punch window. **Ours: 0 means "from 00:00 of the day"** on a day shift (3.5). |
| Allow check-out after shift end time `allow_check_out_after_shift_end_time` (minutes) | HRMS punch window. **Ours: 0 means "until 23:59:59 of the day"** on a day shift (3.5). |
| Enable Auto Attendance, Process Attendance After, Last Sync of Checkin, Determine Check-in and Check-out, Working Hours Calculation Based On | Standard HRMS auto attendance (section 02). |
| Working Hours Threshold for Half Day `working_hours_threshold_for_half_day` | Standard HRMS status by hours. Ours reads it once: undoing a late half day on an excused day is blocked if worked hours are below this threshold (3.8.2). Per code comments, both hour thresholds are **0 on every Shift Type** at the client, so in practice early leaving never demotes a day. |
| Working Hours Threshold for Absent | Standard; 0 at the client (per code comment). |
| Enable Late Entry Marking / Late Entry Grace Period / Enable Early Exit Marking / Early Exit Grace Period | Standard HRMS `late_entry` / `early_exit` checkboxes on Attendance. **Off at the client; our code ignores those checkboxes** and uses the four deviation fields instead (3.3.2). |
| Color | Not used by us (both rotational shifts are "Blue"; the roster page uses its own palette). |

#### 3.2.2 Custom fields on Shift Type (ours)

| Label | Fieldname | Type | Options / default | Placement & flags | Read by |
|---|---|---|---|---|---|
| Company | `custom_company` | Link | Company | Mandatory; after `color`; in list view; standard filter | Naming (company abbreviation), rotation (shift belongs to a company), roster, year setup ("no Shift Type" check), shift correction (another company's shift refused) |
| Takes Part in Rotation | `custom_in_rotation` | Check | default 0 | After `custom_company`; in list view; standard filter. Description: "Staff can be moved between the rotational shifts of one company, many at a time, with Move Staff to This Shift. A shift left unticked is fixed: nobody is rotated onto it or off it." | Rotation (3.11–3.12), roster page (3.13), the form button (3.2.4) |
| Half Day If Late By (Hours) | `custom_half_day_if_late_by_hours` | Float, precision 2 | default **2** | After `late_entry_grace_period`. Description: "Hours after this shift starts. Someone who punches in later than that has worked a half day, whatever their hours add up to. 0 turns it off." | The late half-day rule (3.8.1) |

Setup data behaviour when these fields are installed:

- When `custom_half_day_if_late_by_hours` is created, every existing Shift Type with 0 or blank gets **2**.
- When `custom_in_rotation` is created, if no Shift Type of company "Nepal Gas Udhyog Pvt. Ltd." is ticked yet, the installer ticks that company's Shift Types whose hours are exactly **06:00:00–14:00:00** and **12:00:00–20:00:00**. They are found by company and hours, not by name, because the name differs between sites. It only ever ticks, never unticks, and does nothing if anything in that company is already ticked. A site without those hours ends up with nothing ticked, and HR ticks shifts by hand.

**Removed fields (do not rebuild):**
- `custom_late_arrival_cutoff_time` (an absolute clock-time late cutoff). Removed 2026-10-13. The desk Time control filled a blank value with the time of the save, and on the first test run that made 2,423 of 2,808 days half days. Only the field definition was deleted; the column is left and nothing reads it.
- `custom_late_half_day_leave_type` (a leave type for late half days). Removed when late half days became "half-absent" (3.8.1).

#### 3.2.3 Naming

Shift Type is in the group's naming configuration: prefix `SHIFT`, no fiscal year, 5-digit sequence. The pattern is `<Company Abbr>-SHIFT-#####`, built from `custom_company`. On insert, the naming guard **refuses a Shift Type that has no company** ("Company abbreviation is required for Shift Type…"). That refusal is why `custom_company` was added: before it existed, no Shift Type could be created at all. Unclear from the code: shift names seen on the sites are descriptive ("NGI 9:00 AM to 5:00 PM", "NGI 6 AM - 2 PM"), so either they predate the override or the override does not rename them on every site. Section 01 owns the naming engine.

#### 3.2.4 Shift Type form: "Move Staff to This Shift" button (ours)

- **Shown when:** the form is saved (not new) **and** Takes Part in Rotation is ticked.
- **On click:** if the Shift Type has no Company, the message is "Set the Company on this Shift Type first — staff rotate within one company." Otherwise the rotation dialog opens (3.11.2).

---

### 3.3 Fields on Shift Assignment and Attendance (ours)

#### 3.3.1 Shift Assignment: shift-correction stamp

These fields are written only by the one-day shift correction (3.14) and are never typed. All are read-only.

| Label | Fieldname | Type | Placement & flags |
|---|---|---|---|
| Shift Correction | `custom_correction_section` | Section Break | After `amended_from`; collapsible; shown only when `custom_shift_corrected` is ticked |
| Corrected from Monthly Attendance | `custom_shift_corrected` | Check | Read-only; standard filter |
| Shift Before | `custom_corrected_from_shift` | Data | Read-only. Description: "The shift (or shifts) these days were on before the correction" |
| Reason | `custom_shift_correction_reason` | Small Text | Read-only |
| (column break) | `custom_shift_correction_column` | Column Break | |
| Corrected By | `custom_shift_corrected_by` | Link → User | Read-only |
| Corrected On | `custom_shift_corrected_on` | Datetime | Read-only |

The stamp lives on the assignment, not on the Attendance, because the assignment is what decides the shift and it survives any later rebuild of the attendance. Monthly Attendance BS highlights the Shift cell (amber) for every day a stamped, submitted assignment covers. The tooltip reads "Shift {before} → {new}. Changed by {full name} on {yyyy-MM-dd HH:mm}. Reason: {reason}".

#### 3.3.2 Attendance: shift deviation fields

| Label | Fieldname | Type | Placement & flags | Meaning |
|---|---|---|---|---|
| Shift Deviation | `custom_shift_deviation_section` | Section Break | After `modify_half_day_status` | |
| Late Entry | `custom_late_entry` | Duration (stored as integer seconds) | Read-only | Punched in after the owed start. Description: "How late the employee punched in after shift start" |
| Early Entry | `custom_early_entry` | Duration | Read-only | Punched in before the owed start |
| (column break) | `custom_col_break_deviation` | Column Break | | |
| Early Exit | `custom_early_exit` | Duration | Read-only | Punched out before the owed end (or before the early-closure time) |
| Late Exit | `custom_late_exit` | Duration | Read-only | Punched out after the shift's normal end |

Rules: values are seconds, always a whole number of minutes (seconds dropped). In each pair (late/early entry, early/late exit) at most one is non-zero.

Other Attendance fields this section reads but which other sections define: `shift` (standard), `in_time`, `out_time`, `working_hours`, `status`, `half_day_status`, `leave_type`, `leave_application` (standard); `custom_worked_on_holiday` (Check, read-only, after `status`; set on every validate when the date is a Holiday row in the employee's holiday list, else the company's default list; section 04); `custom_late_excused` and `custom_late_excuse_reason` (section 02).

---

### 3.4 Which shift on which date (the resolver)

There are two forms with identical precedence:

**One day: "get shift window" (employee, date) → (shift, start datetime, end datetime).**
1. Look for **submitted (docstatus 1), status Active** Shift Assignments of the employee with start ≤ date and (no end date or end ≥ date). Take the one with the **latest start date**.
2. If there is none, take `Employee.default_shift`.
3. If still none, return nothing ("unrostered").
4. Start = date + start_time. End = date + end_time; if end ≤ start, end moves to the next day (overnight).

**A period: "Shift Roster" object (employees, from, to).** It loads, in one query, every submitted Active assignment of those employees overlapping the period plus each employee's default shift. "Shift on (employee, day)" scans the assignments in start-date order and keeps the **last** one covering the day, falling back to the default shift. Why a per-day object: a shift change splits an assignment, so one BS month can hold two shifts. The reports used to resolve once per employee and showed whichever assignment sorted last for the whole month.

Both ignore punch times. Standard HRMS's own checkin "fetch shift" resolves from the punch time with the check-in window. For day shifts with the whole-day window (3.5) the two agree.

**Who calls it:** the Attendance validate hook that fills a blank shift (3.6.1), backdated rebuild (3.10), rotation (3.11), roster (3.13), punch/shift correction (3.14), overtime settlement (section 04), Monthly Attendance BS (section 09).

---

### 3.5 Punch acceptance window: "0 means the whole day" (ours, patching HRMS)

**Problem (client reason):** HRMS attaches a punch to a shift only inside [start − "begin check-in before", end + "allow check-out after"]. With both left at 0 on NGI's 9:00–17:00 shift, a tap at 08:58 or 17:30 belonged to no shift. 461 punches since Shrawan sat unlinked as "offshift", and days the person worked showed Absent, or Half Day from one stray punch. The company's rule (2026-10-15): coming in that day is legitimate whenever it happens. Presence is decided by the day. Pay and overtime still follow the shift.

**Rule (the window function):**
- **Day shift** (start < end):
  - "Begin check-in before" = 0 → replaced by (start time in minutes since midnight), so the window opens at 00:00.
  - "Allow check-out after" = 0 → replaced by ((86,399 s − end time in seconds) ÷ 60), so the window closes at 23:59:59.
  - A non-zero value on either side is kept as HRMS has it.
- **Overnight shift** (start ≥ end): both values are left exactly as HRMS has them.

**Where it applies:** we replace HRMS's internal "get shift type" lookup in the Shift Assignment module (used by both "get shift details" and the window maths in "get shift timings"). Every HRMS path then agrees: checkin shift fetch, auto attendance, and our own window helpers. The replacement is installed at the start of **every web request and every background job**, is idempotent (marked so it is never wrapped twice), and returns a copy with the two values replaced.

**Worked example:** shift 09:00–17:00, both values 0. Before = 540 min. After = (86,399 − 61,200) ÷ 60 = 419.98 min. Window = 00:00:00 to 23:59:59 the same day. A 17:30 punch is attached to the shift. Late exit and overtime are still measured from 17:00.

**Side effect (expected):** a whole-day window ends at midnight, so HRMS auto attendance marks such a day only once the shift's Last Sync of Checkin has passed midnight, not at 17:00. The nightly self-heal (section 02) runs after midnight for the same reason.

---

### 3.6 Measuring the deviations (stored on Attendance)

#### 3.6.1 Trigger: Attendance validate (order of our hooks)

On **Attendance validate**, which runs both on a desk save and when HRMS auto attendance inserts a row already submitted, our hooks run after HRMS's own validate, in this order:

1. Set the holiday flag `custom_worked_on_holiday` (section 04).
2. Field duty: a day on submitted Field Duty is not Absent (section 02).
3. **Set shift deviation fields** (this subsection).
4. **Late-arrival half day** (3.8.1).
5. **Half day when working on leave** (3.8.3).

All five are on `validate`, not `before_save`. Auto attendance inserts rows with docstatus 1, and Frappe skips `before_save` on that path, so `before_save` hooks would never fire for device-marked attendance.

**Set shift deviation fields:**
1. Zero all four deviation fields.
2. If the row has no `shift` (hand-keyed, or made by anything other than HRMS auto attendance), **set `shift` to the shift rostered for that date** (3.4). Reason: with no shift every deviation stays 0, so late time, meals and the half-day rule all silently read nothing.
3. If there is still no shift, stop (all four stay 0).
4. Take effective in/out times: the punches **widened by any submitted Field Duty window** that day (in = earlier of punch-in and duty start; out = later of punch-out and duty end; a missing side takes the duty edge). Section 02 defines Field Duty.
5. Compute the four values (3.6.2) with the row's company (so early closures apply) and the "half-day leave" flag (3.6.3).
6. Any error is written to the Error Log ("Error calculating shift deviation for Attendance …") and **does not block the save**. The fields stay 0.

Other paths that recompute the same four values:
- When late punches change the in/out times of an existing row ("refresh attendance values", section 02). It writes directly to the database so submitted rows are updated. It recomputes deviations only when in or out actually changed.
- After a status is written directly to a half-day-on-leave (3.8.3, "re-measure half day").
- When a Shift Early Closure is submitted or cancelled (3.15).
- Backdated rebuild and shift correction (rows are re-created, so validate runs again).

Changing a Shift Type's start or end **does not** recompute existing rows. They change only when re-validated or refreshed.

#### 3.6.2 The deviation formula

Inputs: the shift (start, end), the attendance date, effective in-time, effective out-time, company, and the half-day-leave flag.

1. Shift start = date + start_time. Shift end = date + end_time. **If end_time < start_time** (strictly), end moves to the next day. (The resolver in 3.4 uses ≤. A shift with start = end is overnight there but zero-length here. Edge case only.)
2. "Owed" period = [owed start, owed end]. On a full day the owed start is the shift start and the owed end is the shift end (half days: 3.6.3).
3. **Entry** (only if there is an in-time): diff = in − owed start.
   - diff > 0 → Late Entry = floor-to-minute(diff).
   - diff < 0 → Early Entry = floor-to-minute(|diff|).
4. **Exit** (only if there is an out-time):
   - "Closed at" = the early-closure time for this company/shift/date if one exists (3.15), else the shift end. If an owed end is given (first half of a half day), closed at = the earlier of the two.
   - If out > **shift end** (always the normal end, never the closure time) → Late Exit = floor-to-minute(out − shift end).
   - Else if out < closed at → Early Exit = floor-to-minute(closed at − out).
   - Otherwise both are 0. This covers leaving between the closure time and the normal end.
5. Floor to minute: seconds ÷ 60, whole part, × 60. So 30 min 59 s → 1,800 s, and 59 s → 0. (Client, 2026-11-02: "if 1.45 min late then we have to take 1 min". An earlier version rounded to the nearest minute and showed 35 where the paper sheet showed 34.)

A row with no in-time gets no entry figures. A row with no out-time gets no exit figures.

**Worked example (full day):** shift 09:00–17:00. In 09:08:45, out 16:41:20.
- Late Entry = 8 min 45 s → **480 s (8 min)**. Early Entry 0.
- Early Exit = 17:00:00 − 16:41:20 = 18 min 40 s → **1,080 s (18 min)**. Late Exit 0.

**Worked example (overtime both sides):** shift 09:00–17:00. In 07:30:00, out 18:15:30.
- Early Entry 5,400 s (90 min). Late Exit 4,500 s (75 min; the 30 s are dropped).

#### 3.6.3 Half-day leave: only one half of the shift is owed (ours, HR 2026-11-05)

**"Half-day leave" flag:** status = Half Day **and** the row carries a leave type or a Leave Application. A Half Day made by the late rule (3.8.1) carries no leave and is **not** one of these.

**Break:** every shift has a 30-minute break starting exactly at its midpoint. Break start = shift start + (shift end − shift start) ÷ 2, and break end = break start + 30 min. Examples: 9–5 breaks 13:00–13:30, 6–2 breaks 10:00–10:30, 12–8 breaks 16:00–16:30.

**Rule:** when the flag is set and there is at least one of in/out:
- First half: owed start = shift start, owed end = break start.
- Second half: owed start = break end, owed end = shift end.
- Compute 3.6.2 both ways. Cost = Late Entry + Early Exit. Keep the half with the **lower cost; a tie goes to the first half**.
- Late Exit is always measured from the shift's normal end.

**Worked example:** shift 12:00–20:00, half-day leave, punches 15:03 → 18:28.
- First half (12:00–16:00): late 3 h 03 m = 10,980 s. Out 18:28 is after the owed end of 16:00, so early exit is 0. Cost 10,980.
- Second half (16:30–20:00): in 15:03 is before 16:30, so Early Entry = 87 min (5,220 s) and late is 0. Out 18:28 < 20:00, so Early Exit = 92 min (5,520 s). Cost 5,520.
- The second half wins: Late 0, Early Entry 5,220 s, Early Exit 5,520 s, Late Exit 0.

Note: the counting rule in 3.7 never charges late or early minutes on **any** Half Day row. So these half-day figures reach only the consumers that read the raw seconds: meals, the "Early Entry Before / Late Stay After / Late Arrival After" component conditions (sections 04 and 07), and report overtime, which uses early entry + late exit. Unclear from the code whether that was intended. As written, Late Time is never fined on half-day-leave days.

---

### 3.7 Which deviations count on which day ("measure day", computed on read)

Nothing here is stored. Every consumer calls one function, so the attendance sheet, the monthly summary and the Late Time fine answer the same question the same way.

**Input:** an Attendance row (status, working hours, in/out, the four deviation fields, holiday flag), plus "is holiday" and "OT eligible" flags from the caller.
**Output:** late minutes, early-exit minutes, OT hours.

Rules:
1. If the status is not one of the **worked statuses: Present, Work From Home, Half Day**, all three outputs are 0.
2. Holiday = the caller's "is holiday" **or** the row's `custom_worked_on_holiday`.
3. **Late minutes** = whole minutes of Late Entry, and **early-exit minutes** = whole minutes of Early Exit, **only if not a holiday and the status is not Half Day**. Reasons: "A holiday has no start time to be late for, and a half day is already its own penalty."
4. **OT hours**, only if the caller passes "OT eligible":
   - Holiday → **holiday hours worked**: (last OUT − first IN) in hours from the row's in/out, exact. If either is missing, fall back to HRMS `working_hours`. This is read whatever the status, because a short holiday visit that HRMS marks Absent still has real hours.
   - Working day → (Early Entry + Late Exit) seconds ÷ 3,600, exact to the second, never rounded (client 2026-10-15: "we don't go up or down"; the old half-hour rounding of the paper sheets was dropped).

**Display format for hours ("as clock"):** h:mm:ss, rounding the total to whole seconds. 2.75 h → "2:45:00"; 7.9107 h → "7:54:38".

**Worked examples:**
- Present, working day, Late Entry 480 s, Early Exit 1,080 s → late 8, early 18. The paper "Late Time" = 26 min. Late Time component quantity = 26 ÷ 60 = **0.4333 h** (pricing in section 07).
- Present, working day, OT eligible, Early Entry 5,400 + Late Exit 4,500 → 9,900 ÷ 3,600 = **2.75 h**.
- Holiday, OT eligible, in 10:02:11, out 17:56:49 → 7 h 54 m 38 s = **7.9106 h** ("7:54:38").
- Half Day for lateness → late 0, early 0 (the half day is the penalty).
- Absent / On Leave → everything 0.

**Who calls it and with what flags:**

| Consumer | "is holiday" passed | "OT eligible" passed | Uses |
|---|---|---|---|
| Late Time condition of the attendance-allowance engine (Late Fine) — section 07 | row's holiday flag | not passed (OT 0) | (late + early) ÷ 60 hours, minute for minute, whatever the component's Unit says (client 2026-10-14). **0 if the row is Late Excused.** |
| Monthly Attendance BS, detail view | date is in the employee's holiday list | — | Late (min), "Before ofc. Time" (early exit) |
| Monthly Attendance BS, summary view | date is in the employee's holiday list | — | Late Time = late + early; Late Excused minutes = the same total on excused days |

Paid overtime does **not** come from this function. It comes from the Overtime Sheet, measured by "hours outside shift" in section 04: worked window minus its overlap with the shift, exact to the second. For an ordinary day the two agree. Holiday overtime and meals use "holiday hours worked" from this section (shared with section 04 so all three count the same hours).

A helper "overtime eligibility" (each employee's Overtime Eligible tick `custom_ot_eligibility`; unticked = no overtime) also lives here. **No current caller uses it.** The rebuild may omit it.

The other time conditions ("Early Entry Before", "Late Stay After", "Late Arrival After") read the raw seconds directly against a per-component hour offset. "Late Arrival After" returns 0 on Late Excused, holiday and Half Day rows (section 07).

---

### 3.8 Half-day rules that come from time

#### 3.8.1 More than N hours late = Half Day ("half-absent") — policy 1.2

**Trigger:** Attendance validate, hook 4 (after deviations).
**Client reason:** policy 1.2 (client meeting 2026-09-15): more than 2 hours late is a half day, with no grace period. The limit is held in hours after **each shift's own start**, so it keeps its meaning if shift times change and does not need re-typing per shift.

Steps, in order:
1. If the row has no shift or no in-time → do nothing.
2. If `custom_worked_on_holiday` is ticked → do nothing. Holiday work has no start to be late for (client 2026-10-15).
3. If `custom_late_excused` is ticked → run "undo excused late half day" (3.8.2) and stop.
4. If the status is On Leave, Absent or Half Day → do nothing.
5. Limit = Shift Type `custom_half_day_if_late_by_hours`. If it is ≤ 0 (or the start time is missing) → rule off.
6. Cutoff = attendance date 00:00 + shift start + limit hours.
7. If in-time is **strictly later** than the cutoff: status = **Half Day**, `half_day_status` = **Absent**, `leave_type` = empty.
8. Errors go to the Error Log ("Error enforcing late-arrival Half Day …") without blocking the save.

Pay meaning: in standard HRMS, Half Day with half-day status Absent and no leave type counts as **half a day absent** on the salary slip ("half-absent days"), and the BS slip subtracts it the same way (section 07). Nothing reads as leave. The client's point was that nobody took leave. The late fine is not charged on top, because rule 3 of 3.7 zeroes late minutes on Half Day rows.

**Worked example:** shift 09:00, limit 2 h, cutoff 11:00:00.
- In 11:00:00 → not a half day ("exactly that late is not"). Late Entry 7,200 s.
- In 11:00:30 → Half Day / Absent. Seconds count here: the comparison is on the raw time, not the floored minutes.
- In 10:59 → Present, 119 late minutes, charged as Late Time.

Data migration done once (only for history): old late half days that carried a "Leave Without Pay" leave type with no Leave Application, and were late beyond the limit, were switched to half-day status Absent with no leave type.

#### 3.8.2 Late Excused interaction (rule owned by section 02)

- **On validate with the box ticked ("undo"):** only this rule's own signature is undone: status Half Day + half-day status Absent + no leave type. Then, if the shift's Working Hours Threshold for Half Day is set **and** worked hours are below it, the Half Day stays, because short hours demote the day on their own. Otherwise status becomes **Present** and half-day status is cleared.
- **Ticking or unticking on a submitted Attendance** (the two fields are Allow on Submit):
  - Before update after submit: if either field changed, the reason is required when ticked ("Give the reason for excusing the late arrival."). The change is refused if a submitted regular Salary Slip covers the day ("Salary Slip {0} for this day is already submitted, so excusing the lateness would not change the pay. Cancel the slip first, or settle it as a Payroll Adjustment.").
  - On update after submit: if the tick changed, the late rule above is re-run on the document, and any change to status / half-day status / leave type is written straight to the database.
- Excusing never changes the stored minutes. Reports keep showing them. The Late Time fine returns 0 for the day.

#### 3.8.3 Came to work while on leave = Half Day — policy 3.4

Policy 3.4 (client meeting 2026-09-15): "Reporting to office while on leave counts as a half day."

- **On validate (hook 5):** if status is On Leave (HRMS has already set it from the Leave Application) **and** the row has a Leave Application **and** (the row has an in-time **or** any Employee Checkin exists for the employee that calendar day) **and** no submitted regular Salary Slip covers the day → status = **Half Day**, half-day status = **Present**. The leave type is kept, so payroll still deducts the leave half.
- **On Leave Application submit** (Approved only): for each date in the leave, the same test runs against already-saved rows (HRMS updates those directly, without hooks). On a match the row gets status Half Day and half-day status Present written directly, its deviations are re-measured as half-day leave (3.6.3), and it gets the comment "Came in while on leave: Half Day, leave kept (policy 3.4)." The same function is called by day sync, Attendance Fix and self-heal (section 02).
- **On Leave Application cancel:** HRMS cancels the On Leave / Half Day rows and marks nothing. For every past day up to yesterday that has punches and no attendance left, the day is re-marked from the punches through the punch-correction re-marking routine (section 02). Refused and failing days are skipped (failures are logged).

#### 3.8.4 Summary table: what a day costs

| Day | Late / early minutes (Late Time) | Status effect |
|---|---|---|
| Working day, Present, in ≤ start + limit | counted, minute for minute | full day |
| Working day, in > start + limit | 0 | Half Day, half-absent (−0.5 day) |
| Half Day with leave (half-day leave or policy 3.4) | 0 | half leave per leave type |
| Holiday worked | 0 | holiday paid; OT or replacement leave per section 04 |
| Absent / On Leave | 0 | per status / leave |
| Late Excused | shown, not charged | back to Present if lateness was the only cause |
| Early-closure day, left after the closing time | early 0 | full day |

---

### 3.9 Shift Request: making a change possible (ours, on top of standard)

**Standard HRMS behaviour we rely on:** a Shift Request (employee, shift type, from date, optional to date, status Draft/Approved/Rejected, approver) can be submitted only as Approved or Rejected. On submit with status Approved, HRMS creates and submits a Shift Assignment for [from, to] (open-ended if there is no to date), linked by `shift_request`. On cancel, HRMS cancels the assignments linked to the request. HRMS also refuses overlapping Shift Requests ("Overlapping Shift Requests") and a request for the employee's Default Shift ("You can not request for your Default Shift").

**Ours:**

**A. Validate: refuse a request for the shift already held.** For each submitted, Active assignment of the employee overlapping [from date, to date, or from date when to date is empty], if its shift equals the requested shift → throw "{employee name} is already on **{shift}** for these dates". Reason: HRMS only compares the request against the Default Shift, which is empty for everyone here. Without this check, "9–6 instead of 9–6" would be approved and split the standing assignment into three pointless pieces. (A permanent request checks only its from date.)

**B. Validate: paid-period guard** (3.10.1).

**C. Before submit (only if status = Approved), in this order:**
1. **Prepare** (3.10.2): set the "processing a shift request" flag so the Shift Assignment hooks stand aside, then detach the covered lived days (from date to min(to date, today)).
2. **Make room:**
   - Permanent = no to date. End = from date when permanent, otherwise to date.
   - Assignments considered: submitted, Active, of the employee. Permanent: every one still running on or after the from date. Temporary: every one overlapping [from, to].
   - For each: if it starts **before** the from date → set its end date to the day before the from date (direct write). Otherwise (it lies inside the requested dates, or starts later in the permanent case) → **cancel it and delete it**.
   - Temporary only: if the original end was empty or later than the request's to date → create and submit a new assignment on the **same shift** (same company and shift location), Active, from (to date + 1) to the original end (empty = open-ended). This is the "resume".
3. HRMS's own on-submit then inserts the requested assignment, which now has room.

```
before          6 AM - 2 PM  Shrawan 1 ─────────────────────────▶ open
approved temp.  6 AM - 2 PM  Shrawan 1 ──▶ Oct 4
                12 PM - 8 PM              Oct 5 ─ Oct 7          (the request)
                6 AM - 2 PM                        Oct 8 ──────▶ open  (resumed)
approved perm.  6 AM - 2 PM  Shrawan 1 ──▶ Oct 4
                12 PM - 8 PM              Oct 5 ─────────────────▶ open
```

**D. On submit:** rebuild the lived days (3.10.3), then re-fetch today's punches.

**E. Before cancel:** prepare (set the flag; run the paid-period guard because cancel does not run validate; detach from the from date to today, the whole tail regardless of to date).

**F. On cancel**, after HRMS has cancelled the request's own assignment (controller first, then our hooks in this order):
1. **Close the gap:**
   - Permanent request undone: find the submitted assignment ending the day before the from date and clear its end date (it runs on, open-ended).
   - Temporary request: "before" = the submitted assignment ending the day before the from date. "After" = the submitted assignment starting the day after the to date.
     - Both exist on the **same shift** → stretch "before" to "after"'s end date, then cancel and delete "after" (one shift joined back into one).
     - Only "before" (or "after" is on a different shift) → stretch "before"'s end to the request's to date. If there is no "after" at all, also create a new open-ended assignment of "before"'s shift from (to date + 1).
     - If "after" exists on a different shift (a second request starting the next day), nothing more is done. Resuming open-ended would overlap that request and HRMS would refuse, leaving the cancel half-done.
2. **Rebuild** (3.10.3) from the from date to yesterday (whole tail), then re-fetch today's punches.

**Not restricted:** one person can still be moved onto a fixed (non-rotational) shift by an approved Shift Request. That is the "plain case".

---

### 3.10 Backdated shift changes: re-mark attendance, refuse paid periods (ours)

**Client reason:** "Ram worked 12–8 all of last week, not 6–2." The assignment dates change, but every Attendance row already marked for those days was computed against the OLD shift. Example: punched 11:58 → 20:03. On 6–2 that day is a Half Day (6 h late), half a day LWP, and 6 h of "OT". On 12–8 it is Present, on time, no OT. Nothing in HRMS revisits a marked day, and the check-ins still carry the old shift. Pay (late fine, half-day cut, tea, meals, OT) reads those rows, so a backdated change that is not followed through means a wrong salary.

#### 3.10.1 Paid-period guard (validate of Shift Request and of Shift Assignment; also on their cancel)

- Covered lived range = from (request from date / assignment start date) to the earlier of (to date / end date) and **today**. If there is no to/end date, it runs to today. If the start is after today → no check.
- If any **submitted regular Salary Slip** of the employee overlaps that range (slip start ≤ range end and slip end ≥ range start; payout slips such as Dashain/encashment are excluded) → throw, title "Payroll Already Submitted": "{employee} has already been paid for {slip start} to {slip end} on **{slip}**. Changing the shift for those days would change attendance under a paid salary. Cancel the salary slip first, or start the change after {slip end}."

#### 3.10.2 Detach before an assignment is cancelled or split

Standard HRMS refuses to cancel a Shift Assignment while any Attendance or Employee Checkin in its range still names its shift, so a backdated change could never be undone. Before an assignment is cancelled or split, the covered days are detached:
- Every Attendance of the employee on those dates (any docstatus, since HRMS counts cancelled rows too) has its `shift` cleared. Status and check-in links are kept.
- Every Employee Checkin of the employee in those days (00:00:00 to 23:59:59.999999) has `shift`, `shift_start`, `shift_end`, `shift_actual_start` and `shift_actual_end` cleared.

Hook points:
- Shift Request before submit (Approved only) and before cancel: set the "processing a shift request" flag, then detach (before cancel also runs the paid guard and detaches the whole tail from the from date to today).
- Shift Assignment before cancel (skipped while the flag is set): run the paid guard, then detach the covered lived days (start to min(end, today)).

#### 3.10.3 Rebuild after the change

Hook points:
- Shift Request on submit (Approved only) and on cancel: clear the flag, then rebuild the range. On cancel the range is the whole tail from the from date to yesterday, because cancelling a temporary request also cancels the resumed assignment after it.
- Shift Assignment on submit and on cancel: skipped while the flag is set (the request rebuilds once at the end). Otherwise rebuild the range.
- After either: re-fetch today's punches (3.10.4).

Range for rebuilding = from start to the earlier of (end date) and **yesterday**. Today is left to the normal flow because today's shift may still be running. If the start is after yesterday, nothing happens.

**Inline or background:** if the range is longer than **45 days**, the rebuild is queued on the long queue (timeout 3,600 s, after commit) with the alert "Attendance from {start} to {end} is being re-marked on the new shift in the background." Otherwise it runs inline and, if anything changed, shows a dialog titled "Attendance re-marked on the new shift" (blue) listing one line per day.

**Per day, from start to end:**
1. Resolve the rostered shift for the day (3.4). No shift → skip the day.
2. Look up the day's live attendance (docstatus 0 or 1) and the day's check-ins.
3. **Leave rows and rows without punches keep their status.** If the attendance status is On Leave or Work From Home, **or** it has a Leave Application, **or** there are no check-ins → only correct its `shift` if different. Log line: "{date}: {status} kept, shift set to {shift}".
4. No attendance and no check-ins → nothing (not ours to invent).
5. Otherwise, inside a savepoint:
   - Cancel and delete the existing attendance (Attendance Fix helper, section 02).
   - On the day's check-ins: clear `attendance`, set `skip_auto_attendance` = 0, and clear the five shift fields.
   - Run "reconcile employee day" (section 02) on the new shift with an empty holiday set (a holiday punch still needs marking), including skipped check-ins, and **without** marking Absent when there are no check-ins.
   - Any exception → roll back to the savepoint and log "Backdated shift rebuild failed: {employee} {date}". Line: "{date}: could not be re-marked, old attendance kept (see Error Log)".
6. **The day must not silently become "never came".** If afterwards there is no attendance, **or** the old status was Present / Half Day and the new one is Absent → roll back, keep the old row, and set only its shift to the new one. Line: "{date}: punches do not fit {shift}; kept {old status}, please check".
7. Success line: "{date}: {old status} on {old shift} → {new status} on {new shift}".

**Then re-measure overtime:** for every row of a **submitted** Overtime Sheet for this employee with work date in the range and entitlement "Overtime", recompute the hours with section 04's "measure row" and write `worked_hours`, `attendance` and `settlement_note`. Then recompute the sheet's `total_worked_hours` as the sum of its rows. Line: "{date}: {sheet} re-measured, h:mm:ss". Replacement Leave rows are not touched here; they are re-checked by section 04.

#### 3.10.4 Re-fetch today's punches

For today's check-ins of the employee with no shift (the detached ones), run standard HRMS "fetch shift" on each and save it, so the normal hourly auto attendance marks today on the new roster.

---

### 3.11 Shift rotation: "Move Staff to This Shift" (ours)

**Client reason:** some NGI staff change shift every month (a month on 6 AM – 2 PM, the next on 12 PM – 8 PM, and back). **Only those two shifts rotate**; the day shift and every other company's shifts are fixed. HR does it by hand when it is due. **Nothing is scheduled and nothing alternates by itself** (developer's decision, 2026-10-01). The stock screens all refuse (3.1). Shift Schedule repeats by weekday every 1–4 weeks, not by month. A second Shift Request is refused as overlapping the first (open-ended), or as "your Default Shift". None of them knows which shifts rotate.

#### 3.11.1 The rule

- Rotational shifts of a company = Shift Types with `custom_company` = company and `custom_in_rotation` = 1, ordered by start time. If the field is not installed: "Shift rotation is not set up on this site yet. Run bench migrate." (title "Not Set Up").
- **Target check** (destination shift):
  - Not one of the company's rotational shifts and does not exist → "Shift {X} does not exist."
  - Belongs to another company → "{X} is a shift of {owner}. Staff of {company} can only rotate between its own shifts."
  - Same company but not ticked → "{X} does not take part in rotation, so nobody can be rotated onto it. Rotational shifts of {company}: {list or 'none'}. To make it one, tick Takes Part in Rotation on the Shift Type; to move one person onto a fixed shift, use a Shift Request."
- All rotation refusals use title "Shift Rotation". The dialog only filters; the server enforces.

#### 3.11.2 The dialog (Shift Type form button)

Dialog "Move Staff to Another Shift", extra large:

| Field | Type | Behaviour |
|---|---|---|
| Company | Link Company, read-only | The Shift Type's company (kept on the dialog itself, because a Link default is set asynchronously) |
| New Shift | Select, mandatory | Defaults to this shift. Options are replaced by the company's rotational shifts from the server. Description "Only shifts ticked Takes Part in Rotation, of this company". Change → reload the list. |
| From Date | Date (AD), mandatory | "The first day on the new shift. It runs on until the person is moved again". Defaults to the **first day of the next BS month**. Change → fill the BS field and reload the list. |
| From Date (BS) | Data, YYYY-MM-DD | Nepali date picker; each date field fills the other. An impossible BS date (e.g. 2083-13-40) is detected by converting back and comparing, with the red alert "{x} is not a Nepali date". The description shows the date in words, e.g. "1 Mangsir 2083". If the BS library is missing, the field is read-only and shows the server's reading. |
| Tick who moves | Table (no add/delete; rows selectable) | Columns: Employee, Name, Department, Shift on That Date |

Primary button **Move**:
- No row ticked → "Tick at least one employee to move."
- Otherwise call "rotate" with freeze "Moving {n} employee(s)".
- The result dialog "Shift Rotation" shows "{n} moved to {shift} from {date}" and "{n} not moved" with each reason. The indicator is green if nobody was refused, otherwise orange.
- If anyone was refused, the dialog stays open and the list reloads (the moved people drop out). If nobody was refused, it closes.

#### 3.11.3 Preview (whitelisted, read-only)

Inputs: company, target shift, from date (optional; default = day after the end of the current BS month). Requires **read** permission on Shift Assignment.
1. Run the target check.
2. For every **Active** employee of the company (ordered by ID), resolve their shift on the from date (3.4). List those whose shift is one of the company's rotational shifts **and** is not the target.
3. Return the from date, its BS reading ("{day} {BS month name} {BS year}"), the rotational shifts, and the rows (employee, name, department, from shift).

#### 3.11.4 Rotate (whitelisted)

Inputs: company, target shift, from date, list of employees. Requires **create and submit** on Shift Assignment.
- Empty list → "Tick at least one employee to move." (title "Nobody Selected"). No date → "Enter the date the new shift starts." (title "No Date").
- Run the target check once for the whole batch (a bad target refuses everything).
- Each distinct employee (a name sent twice moves once) is processed in **its own savepoint**. A validation error (ours, HRMS's overlap check, the paid guard) rolls back only that person and adds {employee, employee name, reason as plain text} to "refused", clearing any pending popup message. Any other error aborts the whole call. Returns {moved, refused}.

**Moving one person:**
1. Employee missing → "Employee {x} does not exist." Wrong company → "{name} ({id}) belongs to {their company}, not {company}."
2. Current shift on the from date (3.4). Equal to the target → "{label} is already on **{target}** on {date}." Not rotational (or none) → "{label} is on **{shift or 'no shift'}** on {date}, which does not take part in rotation. Only staff on {list} rotate; for a one-off change use a Shift Request."
3. "Standing" = submitted Active assignments still running on or after the from date, earliest first. If any of them starts **after** the from date or **has an end date**, or there is more than one → refuse: "{label} has a dated shift change on or after {date} ({assignment names}). Cancel it first, or start the rotation after it ends." Whose dates win is HR's call.
4. Lived days (as for a backdated assignment, open-ended from the from date): paid guard, then detach from the from date to today.
5. Set the "processing a shift request" flag (so the Shift Assignment hooks stand aside), then **swap**:
   - If there is a standing assignment: if it started before the from date, set its end to the day before. Otherwise (it starts on that very date) **cancel it** and keep it cancelled as the record of the move.
   - If a submitted Active assignment **of the target shift ending exactly the day before the from date** exists, this is the last move being undone: clear its end date so it runs on, and use it.
   - Otherwise create and submit a new open-ended Active assignment of the target from the from date (standard "create shift assignment" helper of the Shift Assignment Tool).
6. Clear the flag, then rebuild the lived days (3.10.3, from the from date to yesterday).
7. Return {employee, employee name, from shift, to shift, assignment}.

```
before          6 AM - 2 PM   Shrawan 1 ─────────────────────────▶ open
1 Kartik        6 AM - 2 PM   Shrawan 1 ──▶ 30 Asoj
                12 PM - 8 PM                1 Kartik ─────────────▶ open
1 Mangsir       6 AM - 2 PM   Shrawan 1 ──▶ 30 Asoj
                12 PM - 8 PM                1 Kartik ──▶ 30 Kartik
                6 AM - 2 PM                              1 Mangsir ▶ open
```

**Undo:** moving the person back **from the same date** cancels the rotated assignment and lets the earlier one run on again ("as if nothing had happened"), leaving one live assignment and one cancelled one. The person can be rotated again afterwards.

**Backdated From Date:** allowed ("they have been on evenings since the 1st"). Lived days are re-marked. A date inside a paid month is refused per person.

---

### 3.12 A bounded period: "set period" / "set periods" (ours, used by the Shift Roster)

**Why separate from rotate:** rotate moves people from a date onwards and refuses anybody with a dated change ahead. A roster painted month by month needs "evenings for Kartik only", whatever is booked afterwards.

#### 3.12.1 Set periods (whitelisted; the roster page's Apply)

Input: company and a list of changes {employee, shift, start (YYYY-MM-DD), end (inclusive)}. Requires **create, submit and cancel** on Shift Assignment. An empty list → "Nothing to apply." (title "No Changes"). Changes are processed **sorted by (start, employee)**, each in its own savepoint with the same isolation as rotate. Returns {moved: [result of set period], refused: [the change as sent + employee name + reason]}.

#### 3.12.2 Set period (one change)

1. Missing start or end → "Enter both the first and the last day of the period." End before start → "The period ends ({end}) before it starts ({start})."
2. Target check (3.11.1).
3. Employee missing / wrong company, with the same messages as rotate.
4. "Held" = the range split into runs of consecutive days on one shift (3.4, per day).
   - The whole range is already on the target → "{label} is already on **{shift}** for {start} – {end}."
   - **Any** run on a non-rotational shift or no shift → "{label} is on **{shift or 'no shift'}** from {first} to {last}, which does not take part in rotation. Only staff on {list} rotate; for a one-off change use a Shift Request." One fixed day inside the range refuses the whole range.
5. Lived days: paid guard and detach for [start, end] (to today).
6. With the flag set: **make room** for [start, end], then **cover** it (below).
7. Clear the flag. Rebuild the lived days of [start, end] only (to yesterday).
8. Return {employee, employee name, shift, start, end, from shifts (distinct, in date order), the assignment now covering the range}.

**Make room for [start, end]** (also used by the shift correction in 3.14). For each submitted Active assignment overlapping the range, earliest first:

| The assignment… | Effect |
|---|---|
| starts before the range and runs past it (or is open-ended) | end ← start − 1, plus a **new** assignment of the same shift from end + 1 to its original end (empty = open) |
| starts before, ends inside | end ← start − 1 |
| starts inside, runs past | start ← end + 1 |
| lies wholly inside | **cancelled** (kept as the record that it was replaced) |

Dates are moved by direct writes, not cancel and recreate, so no assignment outside the range is cancelled and HRMS never checks attendance outside it.

**Cover [start, end] with the shift**, joining a neighbour on the same shift so painting a month back leaves one assignment, not three pieces:
- "Before" = submitted Active assignment of that shift ending exactly start − 1. "After" = one of that shift starting exactly end + 1.
- If "before" exists: if "after" also exists **and starts after today** (no lived day yet), stretch "before" to "after"'s end and cancel "after". Otherwise stretch "before" to end. Use "before".
- Else if "after" exists: pull its start back to start. Use "after".
- Else create and submit a new Active assignment of the shift for exactly [start, end].

**Worked examples** (morning = 6–2, evening = 12–8, everyone on mornings from 1 Shrawan, open):
- Kartik → evening: mornings 1 Shrawan–30 Asoj; evenings 1–30 Kartik; mornings 1 Mangsir → open.
- Then Kartik → morning again: back to one morning assignment 1 Shrawan → open (the evening piece is cancelled).
- With a move to evenings already booked from Magh: Kartik → evening gives mornings to 30 Asoj, evenings in Kartik, mornings 1 Mangsir to the day before Magh, evenings from Magh → open.
- Across an existing change (evenings from Mangsir), period 1 Kartik – 10 Mangsir → morning: mornings 1 Shrawan – 10 Mangsir; evenings 11 Mangsir → open.
- Two runs for one person sent out of order (Mangsir, then Kartik) are processed in date order and join into one evening assignment for 1 Kartik – 30 Mangsir.

---

### 3.13 Shift Roster page (ours)

**Page:** "Shift Roster" (route `shift-roster`, icon calendar). Roles: HR Manager, HR User, System Manager. Painting is open to anyone who can open the page; Apply needs Shift Assignment create/submit/cancel on the server.

#### 3.13.1 Server: roster (whitelisted, read-only)

Inputs: company (mandatory: "Choose a company."), fiscal year (optional; default = the Fiscal Year covering today, else "No Fiscal Year covers today. Choose one."). Requires **read** on Shift Assignment.
- **Months:** the BS months of the fiscal year in order. Starting at the year's first AD date, take the BS month containing it, record {key "YYYY-MM", label = BS month name, BS year, AD start, AD end}, and jump to the day after its end. Stop past the year end.
- **Shifts:** the company's rotational shifts (start-time order), each with a short label (hours on a 12-hour clock, start–end: 06:00–14:00 → "6–2", 12:00–20:00 → "12–8", 09:00–17:00 → "9–5") and a colour by position from the fixed palette **#2f80ed, #f2994a, #27ae60, #9b51e0** (cycling).
- **Rows:** Active employees of the company, ordered by name. For each BS month, runs ("spans") of consecutive days on one shift {shift, from, to} from the per-day resolver. **An employee is included only if at least one span in the year is on a rotational shift.**
- Returns fiscal year, today, months, shifts, rows.

#### 3.13.2 The page (client behaviour)

Filters: Company (Link; default = the user's default company), Fiscal Year (Link; filled from the server's answer when blank), Search (name / ID / department; live filter with a 150 ms debounce). Secondary action "Reload". Changing company or year with unsaved changes asks "Discard {n} unsaved change(s)?".

Grid: one sticky name column (name and department), then one column per BS month (month name and BS year). The header of the current month is highlighted. Months that have **ended** (month end < today) are locked: shown faded with a lock icon, and they cannot be painted. A backdated change belongs to a Shift Request with HR's eyes on it. The server itself does not forbid past dates; it only forbids paid months.

Cell content:
- A coloured chip with the short label for a rotational shift.
- "fixed" (grey) for a non-rotational shift.
- "—" for no shift.
- A month with a mid-month change is drawn **split**, each part as wide as its days (a label shown only if the part is wider than 30%).
- Tooltip: "{month} {year}: {shift}" plus "(not saved)" if staged, or each span "{shift}: {from} → {to}".

Palette bar "Paint with" with one button per rotational shift; keys 1–9 pick a brush. Help text: "Click or drag down a column to paint · right-click: alternate to year end · ⇄ swap a month · Ctrl+Z undo".

Staging model: a staged change at (employee, month i) means "on this shift **from the first day of month i**", carried forward to the next staged month or the year end. Effective shift for month i:
- If month i has no change of its own **and** the server's shift on its first day is not rotational → the server value (people off rotation are never carried into).
- Otherwise the latest staged change at or before i.
- Otherwise the server value.

Staging rules (one cell):
- Ignored if the month is locked, or the server shift on the month's first day is not rotational, or the baseline (latest earlier change, else the server value) is not rotational.
- Painting what the baseline already is removes the change. Any earlier refusal mark on the cell is cleared.

Gestures:
- **Click / drag down** (left mouse) paints cells with the brush. Each mousedown takes an undo snapshot.
- **Right-click a cell** = alternate: from that month to the year end, set shifts alternately starting with the brush (6–2, 12–8, 6–2, …), then drop changes equal to their baseline. Blocked on locked months or a non-rotational baseline. Needs at least 2 rotational shifts.
- **⇄ on a month header** = swap: every row whose effective shift that month is rotational is staged onto the **next** rotational shift in order (cyclic).
- **Undo / Redo:** Ctrl/Cmd+Z, Ctrl/Cmd+Y or Ctrl/Cmd+Shift+Z. 100 snapshots kept.

Visual states: "changed" cells get a dashed outline; "carried" cells (inherited from an earlier change) are faded and striped; "refused" cells (from the last Apply) get a red outline with the reason as tooltip.

Coverage rows at the bottom, one per rotational shift: per month, the head-count of rows (after the search filter) whose effective shift is that shift, with a proportional bar. Red ("empty") if anyone is on a rotational shift that month but nobody is on this one. Orange ("heavy") if this shift holds more than 85% of them and there is more than one rotational shift.

Pending bar (fixed at the bottom): "{n} change(s) for {m} employee(s), not saved", with buttons **Review**, **Discard** and **Apply**.

**Planned periods** (what Review shows and Apply sends): per row, one period per run of consecutive months whose effective shift is staged (own or carried) and differs from the server. A month already wholly on that shift (a single span equal to it) is not sent. Each period runs from the first month's AD start to the last month's AD end. Periods are sorted by start. Review dialog "Changes to apply": "{name}: {month year[ – month year]} ({start} → {end}) → {shift}", or "Nothing would change."

**Apply:** freeze "Applying {n} change(s)…", then call set periods (3.12.1). The result dialog "Shift Roster" shows "{n} change(s) saved" and "{n} not saved" with "{name} ({period}): {reason}" (green, or orange when anything was refused). Refused cells are marked, and the grid reloads without the discard prompt.

Empty states: "Choose a company.", "No shift of {company} is ticked Takes Part in Rotation. Tick it on the Shift Type first.", "Nobody matches."

---

### 3.14 Shift correction from Monthly Attendance BS (ours; summary)

The edit dialog on a Monthly Attendance BS cell (section 02 specifies the whole punch-correction flow) can also put an employee on another shift for **one day or up to 31 days** from that day. This subsection gives only the roster part.

Refused (each with a title for the user):
- Today or later.
- A day inside a submitted regular Salary Slip.
- A leave day (On Leave, Work From Home, or anything with a Leave Application): "a leave decision is not a shift correction".
- No rostered shift ("{employee} has no shift on {day}. Assign one first, so there are rules to mark the day against.").
- An overnight shift as the day's shift or as the new one ("… runs overnight. Punches are grouped by calendar day, so a day cannot be corrected onto it here.").
- A shift of another company ("{shift} is a shift of {company}; {employee} works for {company}.").
- A shift that does not exist.
- More than 31 days (a roster change belongs on the Shift Roster page).
- No reason given.

Roles: HR Manager, System Manager.

Effect:
1. If the range is already entirely on the shift, nothing changes.
2. Otherwise detach the days (3.10.2).
3. With the flag set: make room (3.12.2) and create **one new submitted assignment covering exactly the range**. It is deliberately **not** merged into a neighbour, so the stamp marks only the corrected days.
4. Stamp it (3.3.1): corrected = 1, shift before = the distinct shifts held before (comma-separated, "no shift" where none), reason, user, now.
5. Each day is then re-marked on the new shift. A day without punches keeps its row with only the shift corrected.
6. An Attendance Correction Log entry of type "Shift Changed" is written (section 02).

Unlike rotation, the correction does **not** require the shifts to be rotational.

---

### 3.15 Shift Early Closure (custom doctype, ours)

**Client reason:** when the company sends people home early (a 9–5 shift sent home at 2 PM), every row would record 180 minutes of Early Exit. Those minutes show as "Before ofc. Time" in Monthly Attendance BS and are fined through Late Time: three hours' pay docked from everyone for leaving when they were told to. Late Excused could hide it, but it is per person, also waives any real lateness that morning, and says "excused" where the truth is "the office closed".

#### 3.15.1 DocType "Shift Early Closure"

- Module Avinash Group App. **Submittable**. Track changes on.
- Naming: expression `SEC-{closure_date}-{###}`, e.g. SEC-2026-11-05-001.
- Title field: Reason. Default sort: Date descending.
- Description: "The company ended the shift early on one day. Leaving at or after the closing time costs nothing; the day is a full day."

| Label | Fieldname | Type | Options | Mandatory | Other |
|---|---|---|---|---|---|
| Company | `company` | Link | Company | Yes | In list view, standard filter |
| Date | `closure_date` | Date (AD) | | Yes | In list view, standard filter |
| (column break) | `column_break_1` | Column Break | | | |
| Closed At | `close_at` | Time | | Yes | In list view. Description: "The time the company let everyone go. Leaving before this still counts as leaving early." |
| Reason | `reason` | Small Text | | Yes | |
| Shifts | `section_shifts` | Section Break | | | |
| Shifts | `shifts` | Table MultiSelect | Shift Early Closure Shift | No | Description: "Leave blank for every shift of the company that is still running at the closing time." |
| Result | `section_result` | Section Break | | | Collapsible; shown when docstatus > 0 |
| Attendance Rows Recomputed | `attendance_updated` | Int | | | Read-only, no copy |
| Amended From | `amended_from` | Link | Shift Early Closure | | Read-only, no copy, print hide |

Child table **"Shift Early Closure Shift"** (is table): one field, Shift `shift_type`, Link → Shift Type, mandatory, in list view.

Permissions:

| Role | Rights |
|---|---|
| HR Manager | read, write, create, delete, submit, cancel, amend, report, export, print, email, share |
| System Manager | same as HR Manager |
| HR User | read, report, export, print, email, share (no create or submit) |

#### 3.15.2 Rules

**"Is the shift running at the closing time":** the shift span on the date = [date + start, date + end], with end + 1 day if end ≤ start. Closing = date + close_at. If closing ≤ start, closing moves to the next day (an overnight shift closed after midnight). The closure applies only if start < closing < end (strict on both sides).

**Validate** (on every save):
1. Reason blank → "Give the reason the shift was closed early." (title "Reason Needed").
2. For each named shift, if it is not running at the closing time → "**{shift}** is not running at {HH:MM}, so closing it then changes nothing. The closing time must fall between its start and end." (title "Not Within the Shift").
3. For every **other submitted** closure of the same company and date: if that closure names no shifts (all shifts), **or** this one names none, **or** they share any shift → "{link} already closes the same shift early on this day. Cancel it first, or amend it." (title "Already Closed").

**Closing time for a measurement** (used by 3.6.2): for the company, shift and date, look at every submitted closure. Skip a closure that names shifts not including this one. Skip a closure whose time is not inside the shift's span. Of the rest, the **earliest** closing wins (it is the one that let people go). With no company or no shift → none. If the doctype table does not exist yet (code deployed before migrate), there is no closure. This guard matters because every Attendance save asks this question, and a missing table would otherwise silently zero everyone's minutes.

**Effect on measurement** (see 3.6.2):

| Out-punch | Result |
|---|---|
| At or after the closing time, up to the normal end | no early leaving, a full day |
| Before the closing time | Early Exit = closing time − out |
| After the normal shift end | Late Exit from the normal end (unchanged) |

What it deliberately does not do:
- Morning lateness is untouched, and so is the late half-day rule.
- Absent stays Absent; the closure pays those who came.
- Status is never changed.
- A shift not running at the closing time (6–2 when the closure is at 14:00) is unaffected, even when the closure names every shift.
- If HR ever sets the HRMS hour thresholds, HRMS's own marking will need to learn about closures too.

**Worked example:** NGI 9–5, closure at 14:00, no shifts named.
- Out 14:05 → Early Exit 0.
- Out 13:40 → Early Exit 20 min (not 200).
- Out 15:30 → 0.
- Out 17:30 → Late Exit 30 min.
- The 6–2 shift that day: unaffected (14:00 is not strictly inside 06:00–14:00).

**On submit / on cancel ("apply closure"):**
1. Affected Attendance rows: same company and date, docstatus 0 or 1, and shift in the named shifts (if any), otherwise shift set.
2. If any submitted regular Salary Slip of those employees covers the date → refuse, listing up to 5 slips: "Salary is already submitted for this day ({slips}), so the early-leaving fine has been paid. Cancel those slips first, or settle it as a Payroll Adjustment." (title "Already Paid"). Submit or cancel is rolled back.
3. For each row: take effective in/out (Field Duty widened), recompute the four deviations (3.6.2 with company and the half-day-leave flag). By this point the closure's own docstatus is saved, so a submit sees it and a cancel does not; one code path covers both. Write only the fields that changed (direct write, so submitted rows are updated without cancel/amend), and add an Info comment on the Attendance:
   - submit: "Shift closed early ({name}): early leaving measured against the closing time."
   - cancel: "Shift Early Closure {name} cancelled: early leaving measured against the normal shift end again."
4. Store the number of rows changed in `attendance_updated`. If more than 0, show the alert "{n} attendance row(s) re-measured."

Draft salary slips pick up the change on their own when the month's inputs are re-prepared (the Late Time fine is posted then; section 07).

**Report remark:** for Monthly Attendance BS, each day row whose shift a closure covers gets the remark "Closed early at HH:MM — {reason}" (the reason is HTML-escaped).

**API (whitelisted) "close shift early"** (company, date, time, reason, shifts): restricted to HR Manager / System Manager. Inserts and submits one closure. Returns {name, attendance updated}.

#### 3.15.3 List view

On the Shift Early Closure list, users with HR Manager or System Manager get the button **Close Many Days**, which opens the month sheet (3.16) and refreshes the list when done.

---

### 3.16 Shift Early Closure month sheet (ours)

**Client reason:** closing early is rarely a one-off (a festival week, a strike, load-shedding days). One dialog per day meant typing the company, the date and the reason over and over.

**Opened from:** Monthly Attendance BS → **Close Shift Early** (HR Manager / System Manager; prefilled with the report's company and From Date; the report refreshes when done), and the Shift Early Closure list → **Close Many Days**. Monthly Attendance BS also has an **Early Closures** button that opens the list.

#### 3.16.1 Dialog "Close Shift Early" (extra large)

- Yellow note: "Type the closing time only on the days the company closed early. Everyone who came that day gets a full day: leaving at or after that time is not counted as early or fined. Late arrival still counts; absent stays absent."
- **Company** (Link, mandatory). Default = the passed company, else the user's default, else the global default, else the first company the user can read (by name). Change → reload the month.
- **Reason** (Data). "Used for every day without its own reason."
- **Shift** (Link Shift Type, mandatory). "The shift that closed early." **One shift at a time.** Change → redraw, keeping typed values.
- Month bar: ‹ (previous BS month), the month label (e.g. "Mangsir 2083"), › (next), **Download Template**, **Import File**.
- Table columns: Miti (BS), Day, Date (AD), Note, Closed At (time input), Reason (if different) (placeholder "same as above"), result.

Row states:
- **Locked** (grey, no inputs) if a closure already covers the picked shift that day (a closure with no shifts covers all) **or** the day is inside a submitted regular salary slip of the company. The note shows the closure link with "HH:MM — reason", or "🔒 Salary paid".
- Holiday days show the holiday description in purple.
- Other shifts' closures appear as a muted note "{shifts} closed at HH:MM".
- Rows with a time are highlighted blue.
- Enter in a time box jumps to the next unlocked day.

Primary button: "Close {n} Day(s)" (or "Close Days").
- No time typed → alert "Type a closing time on at least one day."
- No shift → "Pick the shift that closed early."
- A filled row with no reason and no top reason → red border, and "Give a reason at the top, or on each day marked in red."
- Otherwise send the rows {date, close_at "HH:MM:00", reason}, the top reason and [shift] with freeze "Closing {n} day(s) ...".
- Per result: success → the row locks, ✓, the note becomes the new closure link "· {n} re-measured". Failure → "✕ {error}" in red.
- Alert: "{n} day(s) closed early" (green) or "{ok} day(s) closed, {failed} not — see the red rows" (orange).

#### 3.16.2 Server

- **Month sheet** (HR Manager / System Manager only). Input: company, date (default today). Finds the BS month containing the date using the BS salary-slip period rule: the company's user-defined Nepal BS Period first, else the computed BS month (section 01). Returns label, AD from/to and one row per AD day with:
  - miti (BS);
  - weekday (3 letters);
  - holiday description (from the company's Holiday List for those dates: the company default if it overlaps them, else the newest Holiday List with `custom_company` = company overlapping them; description stripped of HTML, else "Holiday");
  - paid flag (inside any submitted regular salary slip of the company);
  - the submitted closures that day (name, HH:MM, reason, sorted shift list).
- **Close days** (HR Manager / System Manager). For each row that has a time: reason = the row's reason or the top reason (trimmed); shifts = the row's shifts or the top shifts. Insert and submit a closure through the normal doctype rules, each in its own savepoint. Any error is rolled back and reported on the row (plain text, or "Could not be saved"). Per-day popups are muted. Returns [{date, name, updated}] or [{date, error}].
- **Download template** (opened in a new window; month sheet's role check applies). Builds an .xlsx with sheet "Early Closures" and columns Miti, Date (AD), Day, Note, Closed At, Reason, Shift.
  - One row per day. Note = "Already closed early ({name})" when a closure covers the picked shift (or any closure if no shift was picked), else "Salary paid", else the holiday. Closed At and Reason are prefilled from that closure.
  - Shift column = the picked shift. Bold header with fill DDEBF7, date format yyyy-mm-dd, column widths 12/12/6/28/10/40/26, frozen header.
  - File name "Early Closures - {abbr} - {month label}[ - {shift}].xlsx".
- **Read file** (HR Manager / System Manager). Reads an uploaded .xlsx or .csv (private attachment). The header row must contain a date column (any of "date (ad)", "date", "ad date", "closure date") **or** a miti column ("miti", "date (bs)", "bs date", "nepali date"), **and** a time column ("closed at", "close at", "closing time", "time"). Matching is case-insensitive. Otherwise: "The first row must name a Date (or Miti) column and a Closed At column." An empty file gives "The file is empty."
  - Optional columns: "reason" and "shift"/"shifts" (comma-separated).
  - Only lines with a time are read. Date = the AD column, else the Miti column.
  - Date parsing: a real date cell, or text "YYYY-MM-DD" (also "/" or "." separators). A year ≥ **2050 is read as BS** and converted to AD.
  - Time parsing: a time cell, an Excel day fraction (0–1, rounded to the minute), or text like "14:00", "14.00", "2 PM", "2:30 pm", "14:00:00". A bare number without am/pm (e.g. "14") is rejected. Hour ≤ 23, minute ≤ 59.
  - Errors per line: "Row {n}: no date it could read" and "Row {n}: '{x}' is not a time". Returns {rows, errors}. **Nothing is saved.**
- **Import (client):**
  - If the file names a shift and none is picked, that shift is picked.
  - If no row falls in the open month, the month of the first row is opened.
  - Rows fill the times and reasons. Rows not filled are listed: "{date}: not in {month}"; "{date}: for {shift}, not {picked} — import it with that shift picked"; "{date}: already closed or salary paid".
  - Alert "{n} day(s) filled from the file — check, then Close".

---

### 3.17 Hook and event map for this area (order matters)

| Doctype | Event | Handlers, in order | Notes |
|---|---|---|---|
| Attendance | validate | HRMS validate → holiday flag → field duty present → **set shift deviation fields** → **late-arrival half day** → **half day when working on leave** | Runs on save and on insert-as-submitted |
| Attendance | before update after submit | check late-excuse change | Section 02 |
| Attendance | on update after submit | apply late-excuse change (re-runs the late half-day rule) | |
| Leave Application | on submit / on cancel | policy 3.4 half day / re-mark after cancel | 3.8.3 |
| Shift Request | validate | HRMS validate → refuse same shift → **paid-period guard** | |
| Shift Request | before submit | **prepare** (flag + detach) → **make room** | Approved only |
| Shift Request | on submit | HRMS creates the assignment → **rebuild lived days** + re-fetch today | Approved only |
| Shift Request | before cancel | **prepare** (flag + paid guard + detach whole tail) | |
| Shift Request | on cancel | HRMS cancels its assignment → **close the gap** → **rebuild** whole tail + re-fetch today | |
| Shift Assignment | validate | HRMS validate (overlap) → **paid-period guard** | Also fires for assignments our tools create |
| Shift Assignment | before cancel | **detach** (+ paid guard) | Skipped while the flag is set |
| Shift Assignment | on submit / on cancel | **rebuild lived days** + re-fetch today | Skipped while the flag is set |
| Shift Early Closure | validate / on submit / on cancel | validate closure / apply / apply (cancelling) | |
| (every request, every job) | before_request / before_job | install the whole-day window patch | 3.5 |
| Shift Type | form refresh | "Move Staff to This Shift" button | |
| Shift Early Closure | list onload | "Close Many Days" button | |

The "processing a shift request" flag is a per-request global. It is set by prepare (Shift Request), by rotation, set period and shift correction while they carve assignments, and cleared by the request's rebuild or in a finally block by the tools. While it is set, Shift Assignment before-cancel / on-submit / on-cancel hooks do nothing, so the same days are not rebuilt three times on a half-finished roster.

Nothing in this area runs on a schedule. The nightly self-heal and the replacement-leave / overtime pending jobs (sections 02 and 04) re-read the shifts but do not change them.

---

### 3.18 Permissions summary

| Action | Who |
|---|---|
| Shift Roster page | HR Manager, HR User, System Manager (page roles); data needs Shift Assignment read |
| Rotation preview | Shift Assignment read |
| Rotate | Shift Assignment create + submit |
| Roster Apply (set periods) | Shift Assignment create + submit + cancel |
| Shift Early Closure create/submit/cancel | HR Manager, System Manager |
| Month sheet, close days, read file, close-shift-early API | HR Manager, System Manager (hard role check) |
| Shift correction from Monthly Attendance BS | HR Manager, System Manager |
| Shift Request / Shift Assignment | standard HRMS permissions |

---

### 3.19 Edge cases and decisions worth keeping

- **A permanent Shift Request cancels and deletes** every later assignment it overlaps. Rotation and set period keep replaced assignments **cancelled** (not deleted) as the record of the move. Close-the-gap also deletes the joined piece.
- **Shift Request close-the-gap with only "before"** stretches "before" to the request's end and, if nothing follows, also starts a fresh open-ended assignment of the same shift the day after. That leaves two consecutive pieces of the same shift. This is what the code does.
- **Rotation refuses a dated change ahead**; set period does not (it leaves later bookings alone).
- **The roster page locks ended months, but the server allows any unpaid past date** (rotate with a past From Date, or a direct set period call).
- **Today is detached but not rebuilt.** Today's punches are re-fetched so hourly auto attendance marks them on the new shift.
- **A rebuilt day that would turn from worked to Absent keeps its old status** on the new shift and is reported "please check".
- **Holiday punches are marked during a rebuild** (empty holiday set passed).
- **Deviations swallow errors.** If the shift lookup or maths fails, the row saves with zero minutes and an Error Log entry.
- **Shift Type time edits** do not recompute existing rows.
- **The early-closure check is strict.** A closure at exactly a shift's start or end does not apply to that shift, and validate refuses to name such a shift.
- **Overnight shifts:** deviations handle an end on the next day and closures handle closing after midnight. But punches are grouped by calendar day, so the shift correction refuses overnight shifts, and the whole-day window is not applied to them.
- **Half-day-leave minutes are measured but never fined** (3.6.3 note).
- **Excluded slips:** "paid" always means a submitted **regular** salary slip. Special payout slips (Dashain, encashment, …; section 08) never block shift changes, closures or excuses.

---

### Re-implementation checklist for this area

1. Add the Shift Type custom fields: Company (mandatory link), Takes Part in Rotation (check), Half Day If Late By (Hours) (float, default 2). Back-fill 2 on existing shifts, and seed the rotation tick on NGI's 06:00–14:00 and 12:00–20:00 shifts. Make the group naming require the Shift Type's company.
2. Add the Attendance deviation section and the four read-only Duration fields (seconds). Make sure `custom_worked_on_holiday` exists (section 04).
3. Add the Shift Assignment correction-stamp fields (section, check, Shift Before, Reason, Corrected By, Corrected On; all read-only).
4. Build the shift resolver: one-day and period forms, assignment (latest start, submitted, Active) before Default Shift.
5. Patch HRMS's shift-type lookup so a 0 punch window on a day shift stretches to the day's edge. Install it on every request and every background job.
6. Implement the deviation formula: floor to minute; early-closure end; half-day-leave halves around a 30-minute midpoint break; late exit always from the normal end.
7. Register the Attendance validate chain in order: holiday flag → field duty → deviations (fill blank shift, field-duty-widened times) → late half day → working-on-leave half day. Add the update-after-submit late-excuse hooks.
8. Implement "measure day" (worked statuses, holiday and Half Day exclusions, OT and holiday hours exact) and the h:mm:ss display. Wire it into the Late Time condition (zero when excused) and both views of Monthly Attendance BS.
9. Implement the late half-day rule (strictly later than start + N hours → Half Day / half-day status Absent / no leave type), the excuse undo, and policy 3.4 (validate, leave submit, leave cancel re-mark).
10. Implement the paid-period guard (regular slips only) on Shift Request and Shift Assignment validate and cancel.
11. Implement detach (clear shift on attendance and checkin shift fields) and the per-day rebuild: keep leave and no-punch rows, rebuild punched rows through the day primitive, never turn worked into Absent, re-measure approved overtime rows, run in the background above 45 days, re-fetch today's punches.
12. Implement the Shift Request hooks in this order: validate (same shift, paid guard), before submit (prepare, make room with resume or permanent), on submit (rebuild), before cancel (prepare), on cancel (close gap, rebuild). Use the "processing a shift request" flag to silence the Shift Assignment hooks.
13. Implement rotation: rotational-shift list, target check, preview (default = first day of next BS month), rotate with per-person savepoints, swap/undo semantics, and the dated-change-ahead refusal.
14. Implement set period / set periods: make room (four cases, date moves not cancel), cover with neighbour joining, whole-range rotational check, sorted batch with savepoints.
15. Build the Shift Type form button and dialog (AD/BS date pair, candidate table, result dialog).
16. Build the Shift Roster page: server roster by BS months and spans, palette colours, short labels; client painting, carry-forward model, locks, alternate, swap, undo/redo, coverage rows, review and apply.
17. Build the shift correction's roster part (≤ 31 days, exact stamped assignment, refusals) together with section 02's punch correction.
18. Create the Shift Early Closure doctype and its child table, with permissions and naming. Implement validate, the closing-time lookup (earliest wins; safe when the table is absent), apply on submit/cancel (paid refusal, re-measure, comment, count), the report remark, and the API.
19. Build the early-closure month sheet: the dialog, the server month sheet (BS month by the slip period rule, holidays, paid days, existing closures), close days, the .xlsx template, file import parsing (AD/BS dates, flexible times), and the buttons on Monthly Attendance BS and the closure list.
20. Test against the rotation test scenarios: month-after-month rotation; batch with one refusal; fixed or other-company targets; unrostered or already-there people; dated change ahead; undo from the same date; backdated re-mark (11:58 → 20:03 goes from 6 h late on 6–2 to on time on 12–8); paid-month refusal; period in the middle; painting back to one assignment; working around a later booking; moving an edge; one fixed day refusing a range; bad input; period re-marking only its own days; batch date order; preview contents and default date; the permission check.
