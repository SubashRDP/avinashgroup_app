## 05. Leave

This section covers everything about leave: the leave types and how they behave, Leave Policies and Leave Periods, the monthly earned-leave credit on Bikram Sambat (BS) months, the mid-year policy back-fill, the annual ceiling on allocations, leave taken before it is credited (with the year cap), the maternity/paternity gender gate, backdated leave over days already marked Present, the "came in while on leave = Half Day" rule as it touches leave, HR giving leave from the Monthly Attendance BS report, leave encashment, leave recovery from a leaver, and the Yearly Leave Details BS report.

Boundaries (cross-references):
- Replacement Leave for holiday work (Compensatory Leave Request, the Overtime Sheet link) is in **Section 04**. Here it only appears as a leave type.
- How a half-day leave day is *measured* against the shift (which half is owed, the 30-minute break) is in **Section 03**. The Attendance side of "came in while on leave" (punch sync, self-heal, Attendance Fix) is in **Section 02**. Here we give the leave rule and the hooks on the leave documents.
- The Payroll Entry custom fields (Payout type, Settle Leave, Payroll Inputs Log), the payout-slip mechanism and the recovery cap are in **Sections 07 and 08**. Here we give the leave parts of them.
- Year setup as a whole (fiscal year, holiday lists, payroll period, tax slab) is in **Section 01**. Here we give only its leave steps: Leave Period, policy lookup, policy assignment.
- The Monthly Attendance BS report as a whole is in **Sections 02 and 09**. Here we give only its "Give Leave" button and the "given" marker.
- Dynamic Approval (the approval workflow on Leave Application) is in **Section 09**.

Throughout, "standard HRMS" means HRMS 15.x behaviour we rely on without changing it. "Ours" means our customisation. Dates are AD unless marked BS. The leave year is the BS fiscal year, 1 Shrawan to the last day of Ashadh (FY 83/84 = 2026-07-17 to 2027-07-16 AD).

---

### 5.1 The model we build on (standard HRMS)

Nobody's leave balance is stored in a field. HRMS derives the balance every time by adding up signed rows in **Leave Ledger Entry**. Every leave document exists to write rows there.

| Document | What it is | Ledger effect |
|---|---|---|
| Leave Type | The rules of one kind of leave. No days, no employee, no company. | none |
| Leave Policy | A list of (Leave Type, annual days). Submittable. | none |
| Leave Period | A date range per company (the leave year). | none |
| Leave Policy Assignment | Employee + policy + period. On submit it creates one Leave Allocation per policy row. | through the allocations |
| Leave Allocation | One employee's grant of one type for a date window. | + on submit (and + per monthly credit) |
| Leave Application | The employee takes leave. | − total leave days on submit |
| Leave Encashment | Unused days paid out. | − encashed days on submit |
| Compensatory Leave Request | Days earned by holiday work (Section 04). | + on the allocation |
| Expiry (stock daily job `process_expired_allocation`) | At an allocation's `to_date`, leftover non-carry-forward days are expired. | − (marked expired) |

Standard HRMS rules we rely on and do not change:
- A **draft** allocation grants nothing. Only submit writes the ledger.
- An allocation's `to_date` is its expiry date.
- Leave Application `validate` checks: balance (unless the type allows a negative balance), overlap with other leave, that an allocation covers the dates (skipped for LWP types and allow-negative types), Leave Period, maximum consecutive days, "applicable after" days, optional-holiday rules.
- `total_leave_days` drops holidays inside the leave **unless** the type has "Include holidays within leaves as leaves" (`include_holiday`). Half day counts 0.5.
- On submit of an **Approved** Leave Application, HRMS writes Attendance for each day: **On Leave** (or Half Day on the half-day date), with `leave_type` and `leave_application` set. It creates the row if none exists, and **updates an existing row directly in the database** (no validate hooks) if one exists. Holidays are skipped unless the type includes holidays.
- On cancel of a Leave Application, HRMS cancels the On Leave and Half Day attendance rows in the leave's dates and marks nothing in their place.
- An LWP type (`is_lwp`) needs no allocation.
- Leave Encashment (standard) takes the allocation's balance, applies Non-Encashable Leaves and Maximum Encashable Leaves, and on submit writes an Additional Salary on the type's Earning Component. Expired-leave ledger rows are ignored by its balance.

---

### 5.2 Leave types

#### 5.2.1 The operating set (what the client uses today)

Decided by the client 2026-09-15, refined 2026-09-17, and replaced on **2026-11-03**: there is **one paid leave type, Home Leave**. There is no Casual Leave or Sick Leave any more.

| Leave Type | How the days arrive | Key settings | Who |
|---|---|---|---|
| **Home Leave** | Credited automatically on the **last day of every BS month** from the person's Leave Policy | Is Earned Leave = 1; Earned Leave Frequency = Monthly; Rounding = 0.25; Allocate on Day = Last Day; Include holidays = 1 (sandwich rule); Allow Encashment = 1; Earning Component = Leave Encashment; Encash at Year End = 1; Encash at Separation = 1; Is Carry Forward = 0; **Allow Negative = 1**; Maximum Leave Allocation Allowed = 33 (the largest company figure) | Everyone |
| **Maternity Leave** | Allocated by HR by hand when the case arises | Not earned; Include holidays = 1; Allow Encashment = 0; Carry Forward = 0; Maximum Consecutive Leaves Allowed = 98 | Female only (gender gate) |
| **Paternity Leave** | Allocated by HR by hand | Not earned; Include holidays = 1; Allow Encashment = 0; Carry Forward = 0; Maximum Consecutive Leaves Allowed = 15 | Male only (gender gate) |
| **Replacement Leave** | One day per holiday worked, by Compensatory Leave Request (Section 04). Never by the Leave Policy | Is Compensatory = 1; not earned; Include holidays = 1; Allow Encashment = 0; Carry Forward = 0 | Officer / admin staff (not overtime-eligible) |
| **Leave Without Pay** | Not allocated | Is Leave Without Pay = 1; not earned; Allow Encashment = 0; Carry Forward = 0 | Everyone |

Policy figures (they live in the Leave Policy, not the Leave Type):
- **Regular**: Home Leave **33 days a year**, credited 2.75 a month. **Karnali (NGK): 20 days a year.**
- **Probation** (six months): Home Leave **12 days a year** (1 a month).

Why each setting:
- **Earned monthly, rounding 0.25.** 33 ÷ 12 = 2.75 exactly. The 0.25 rounding keeps a mid-month joiner's pro-rated fraction tidy (minute 3.2).
- **Sandwich rule** (minute 3.5): a holiday between two leave days counts as leave, so `include_holiday` = 1 on every type except LWP.
- **Encash, don't carry** (minute 3.7): leave left at fiscal year end is paid out, so carry forward is off.
- **Allow negative** (user decision 2026-10-15): staff may take leave before it has been credited. What must not happen is the year's leave passing the year's figure (5.6). The excess of someone who leaves is deducted from the last slip (5.11).
- **Maximum Leave Allocation = 33**: HRMS refuses a Leave Policy row above the type's maximum. 33 is the largest figure any company grants. Each company's own figure (Karnali 20) is enforced from its Leave Policy (5.5), not from the type.
- **Maternity 98 / Paternity 15** consecutive days: Labour Act 2074 figures. Of maternity's 98 days, 60 are paid. The unpaid remainder is taken as Leave Without Pay. These limits are HR guidance plus the standard consecutive-days check. Nothing else is enforced.
- **Allow Encashment is HR's switch** (minute 7.2): the admin must be able to turn encashment on and off on the desk.

#### 5.2.2 What the code's seeding routine does (and how it differs)

Our code has an idempotent leave-type seeding routine. It runs as a migration patch (listed twice: the second run added Replacement Leave) and again at the start of **every** year setup (Section 01). Code is the truth, so note what the routine does today:

- It seeds **Casual Leave** and **Sick Leave**, not Home Leave. Each gets: earned, Monthly, Rounding 0.25, Last Day, include holidays 1, encashment 1, carry forward 0, **allow negative 0**. It also seeds Maternity, Paternity, Replacement Leave and Leave Without Pay with the settings in the table above.
- Rename rule: if a type called "Home Leave" exists and "Casual Leave" does not, it **renames Home Leave to Casual Leave** (so allocations follow the rename).
- An existing type is updated in place. `allow_encashment` is applied only when the routine *creates* the type. On later runs the routine never resets it, because it is HR's switch.
- It sets no day counts. Those live in each company's Leave Policy.

A separate patch (the leave recovery setup, 5.11) sets `allow_negative = 1` on "Casual Leave" and "Sick Leave".

The 2026-11-03 switch to a single Home Leave type was configured **by hand on the desk** (commit message: "Home Leave was set up by hand, not by a patch"). The patches were restored to their Casual/Sick form. **A re-implementer should configure the operating set in 5.2.1 as data** and should not run a seeding step that renames Home Leave. Warning: as written, re-running our seeding step at year setup on a site with Home Leave and no Casual Leave would rename Home Leave back to Casual Leave and set its `allow_negative` to 0. See 5.16.

A stray Leave Type spelled **"Causal Leave"** exists on the client site (a typo, not earned, no rounding, no holiday rule). The user guide says not to use it. Nothing in code creates or removes it.

A short-lived "Late Half Day" leave type was removed. A late half day is not leave: it is HRMS Half Day with Half Day Status = Absent and no leave type (Section 03).

#### 5.2.3 Custom fields on Leave Type (ours)

All three sit in HRMS's Encashment section, after `non_encashable_leaves`. Each shows only when Allow Encashment is ticked (`depends_on: eval:doc.allow_encashment`).

| Label | Fieldname | Type | Default | Description shown | Read by |
|---|---|---|---|---|---|
| Encash at Year End | `custom_encash_at_year_end` | Check | 0 (set to 1 on first install for every type that already had Allow Encashment) | "The balance left on the allocation's last day is paid on that month's slip (Payroll Entry → Leave Encashment)" | encashment validate (5.10.3) and the list of what is due (5.10.5) |
| Encash at Separation | `custom_encash_at_separation` | Check | same as above | "The balance on the relieving date is paid on the last slip" | same |
| Encashment Days per Month | `custom_encashment_days_per_month` | Float | blank | "Rate per day = monthly basic ÷ this. Blank: the actual days of the BS month the encashment is dated in" | per-day rate (5.10.2) |

On first install, every type with Allow Encashment and no Earning Component gets Earning Component = **Leave Encashment**, provided that Salary Component exists. Later runs do not touch HR's choices.

#### 5.2.4 Standard Leave Type fields as they matter here

| Field | Our use |
|---|---|
| `max_leaves_allowed` | Home Leave 33. HRMS refuses a Leave Policy row above it. Our monthly credit also never takes an allocation past it. |
| `max_continuous_days_allowed` | Maternity 98, Paternity 15. |
| `is_earned_leave`, `earned_leave_frequency`, `rounding`, `allocate_on_day` | Read by our BS accrual. Only Monthly with First Day or Last Day is handled. |
| `include_holiday` | 1 on every type except LWP (sandwich rule). |
| `allow_negative` | Home Leave 1. It switches on our year cap on applications (5.6). |
| `allow_encashment`, `earning_component`, `max_encashable_leaves`, `non_encashable_leaves` | Standard encashment inputs (5.10). |
| `is_lwp` | Leave Without Pay. The Give Leave dialog always offers every LWP type. |
| `is_compensatory` | Replacement Leave (Section 04). |
| `is_carry_forward` | 0 everywhere. |

HR Settings → **Auto Leave Encashment stays off**. If it were on, HRMS would draft encashments on allocation expiry for every type, without our occasion and pricing checks.

---

### 5.3 Leave Periods, Leave Policies and policy assignment

#### 5.3.1 Leave Period (standard doctype, created by year setup)

- One per company per fiscal year: `from_date` = the fiscal year's start, `to_date` = its end, `is_active` = 1.
- Year setup creates it only if no Leave Period exists for that company with that start date.
- Needed by: Leave Policy Assignment (based on Leave Period), Leave Encashment (HRMS requires one), and Compensatory Leave Request (Section 04).

#### 5.3.2 Leave Policy (standard doctype, entered by HR)

- HR enters and **submits** two policies per company per fiscal year, with exact titles:
  - `<ABBR> Regular <FY>`, for example "NGI Regular 83/84": Home Leave 33 (NGK 20).
  - `<ABBR> Probation <FY>`, for example "NGI Probation 83/84": Home Leave 12.
- Year setup **refuses to run** while either title is missing for any company. It lists every missing item at once: `<ABBR>: no submitted Leave Policy titled "<title>" — it carries the year's entitlement`. Why: entitlements are the client's answer. An earlier version submitted policies from a table in code, and a wrong entitlement looks deliberate and surfaces only in someone's pay.
- The policy's `annual_allocation` per type is the single number everything divides. It is used by the monthly credit, the back-fill, the allocation ceiling, and the application year cap.

#### 5.3.3 Policy assignment by year setup (ours, wrapping standard HRMS)

For each company, for every **Active** employee:

1. If a submitted Leave Policy Assignment already exists for this employee and this Leave Period:
   - If its `leaves_allocated` flag is 0 (its allocations were deleted or cancelled, which resets the flag), call HRMS's "grant leave allocation" on it again. Why: skipping such employees once left 100 NGI staff with a policy and no leave (5 Oct 2026).
   - Otherwise skip the employee.
2. Otherwise create and submit a new assignment: `assignment_based_on` = "Leave Period", the company's Leave Period, the company. The policy is **Probation** if the employee's `employment_type` starts with "probation" (case-insensitive), else **Regular**.
3. Each employee runs inside its own savepoint. A failure is rolled back and reported as (employee, first 120 characters of the error). The rest continue.

On submit, HRMS creates one Leave Allocation per policy row. For an earned-leave type, the allocation starts at whatever the back-fill gives (5.4.6). At the year's first day that is 0, and it then grows each BS month.

**Not automated:** moving someone from the Probation policy to the Regular policy when probation ends. HR does that by hand: a new assignment, and the BS back-fill (5.4.6) credits the months already ended. The HR dashboard (Section 09) only flags "probation ends" 60 days ahead.

---

### 5.4 Monthly earned-leave credit on BS months (scheduler, ours, replaces standard)

#### 5.4.1 Why

Stock HRMS credits earned leave on Gregorian month boundaries ("Last Day" means 31 August, not the end of Shrawan). On a Shrawan→Ashadh leave year that is wrong twice over:
- **W1:** every credit lands 14–17 days late, so a balance never matches the payroll month it belongs to.
- **W2:** the final instalment never happens. HRMS only credits into an allocation while today ≤ the allocation's `to_date`. A leave year ending 16 July is already expired when the stock job looks for the Ashadh credit on 31 July, so **every employee silently gets 11 of 12 instalments, every year**.

#### 5.4.2 Installation

- Our job **replaces** the stock `allocate_earned_leaves`. If both run, every credit lands twice.
- A migration patch sets `stopped = 1` on the stock Scheduled Job Type (method `hrms.hr.utils.allocate_earned_leaves`). It is idempotent and does nothing where HRMS is absent.
- Our job is registered under the **`daily_long`** scheduler event (long queue). It runs once a day and does nothing on all but one day of each BS month. Frappe shuffles the order of daily_long jobs, so it is not ordered against self-heal etc.

#### 5.4.3 Which leave types and allocations

- Leave types: every type with `is_earned_leave` = 1 (standard HRMS list).
- Today must be that type's **credit day**:
  - `earned_leave_frequency` must be **Monthly**. Quarterly, Half-Yearly and Yearly are never credited by our job. Why: in HRMS 15.49.2 the stock frequency check for those reads inverted, and fixing it is a separate decision.
  - `allocate_on_day` must be **First Day** (today = first day of the current BS month) or **Last Day** (today = last day of the current BS month). "Date of Joining" is never credited, because a BS day 31 or 32 does not exist in every BS month, so an anniversary credit would skip months silently. Staff on that setting should be moved to Last Day.
- Allocations: standard HRMS selection. Submitted allocations of that type covering today, whose employee is not "Left".
- For each allocation, find the annual figure: the allocation's `leave_policy`, else the policy on its `leave_policy_assignment`, then that policy's `annual_allocation` row for the type. **No policy or no row means no credit.** A hand-made allocation accrues nothing, because there is no annual figure to divide.
- Date of joining = the Employee's `date_of_joining`.

#### 5.4.4 The credit formula (per allocation)

All numbers in days.

1. **Instalment** = annual ÷ 12, pro-rated and rounded by HRMS's own monthly function, but measured against the **BS month** (period start = first day of today's BS month, period end = last day):
   - If date of joining ≤ the BS month's first day, there is no pro-rating.
   - Otherwise instalment × (days from joining to month end, inclusive) ÷ (days in the BS month).
   - Then rounding per the type: 0.25 → round(x × 4) ÷ 4; 0.5 → round(x × 2) ÷ 2; 1.0 → round(x); blank → unrounded. This is round-to-nearest.
2. **Credited so far** = sum of this allocation's non-carry-forward Leave Allocation ledger rows (HRMS's "existing leave count"). Leave carried in from last year is ignored.
3. **Room in the year** = annual − credited so far.
4. **Due to date** (only when the allocation has a Leave Policy Assignment) = the BS back-fill (5.4.6) from the assignment's `effective_from` (or the date of joining, if set) to today. This is what the BS months credited up to and including today are worth. Room = min(room, due to date − credited so far).
5. **Amount** = min(instalment, room).
6. If the type has `max_leaves_allowed`: amount = min(amount, max_leaves_allowed − credited so far).
7. Round the amount to the allocation's `total_leaves_allocated` precision. If amount ≤ 0, credit nothing.
8. Otherwise:
   - add the amount to the allocation's `total_leaves_allocated` (direct write, modified date unchanged);
   - write an additional positive Leave Ledger Entry for the amount, dated today (standard HRMS helper);
   - add an Info comment on the allocation: "Allocated **{amount}** leave(s) for {BS month name} {BS year} (BS month end **{AD date}**)".

Why "min(instalment, room)" and not all-or-nothing: HRMS refuses an instalment that would pass the annual figure. After HR has advanced leave with the **Allocate Leaves** button, that silently cost the employee their last credit (21 a year, 20 already given, and the final 1.75 dropped instead of paying 1). Ours credits the 1. The annual figure is still never exceeded.

Why "due to date": a second run on the same day, or a back-fill that already counted this month, must credit nothing more. Ashwin 2083 was once credited a day early, on 15 Oct, and would have been credited again on the real month end, 16 Oct.

Error handling: each allocation is credited in its own transaction (commit after each). An exception rolls back that allocation only and writes an Error Log titled "BS earned leave: accrual failed" (allocation, leave type, date, traceback). The other allocations continue.

Idempotent: a second run on the same day credits nothing.

#### 5.4.5 Worked examples

**A. Regular staff, joined years ago, policy 33.** On the last day of Shrawan 2083 (2026-08-16): instalment = 33 ÷ 12 = 2.75, no pro-rating, rounds to 2.75. Credited so far 0, room 33, due to date 2.75. Credit **2.75**. On the last day of Bhadra: due to date 5.5, credited 2.75. Credit **2.75**. After the Ashadh credit on 2027-07-16, the year totals **33**.

**B. Karnali staff, policy 20.** 20 ÷ 12 = 1.6667, rounded to 0.25 → **1.75** a month. Eleven credits make 19.25. The twelfth would be 1.75, but the room is 0.75, so **0.75** is credited and the year lands on exactly 20.

**C. Mid-month joiner.** Joins 20 Bhadra 2083 = 2026-09-05. Bhadra 2083 runs 2026-08-17 to 2026-09-16 (31 days). Instalment = 2.75 × (12 ÷ 31) = 1.0645 → rounds to **1.00**, credited on the last day of Bhadra. Full 2.75 from Ashwin on.

**D. Admin advanced leave.** Policy 21; the Allocate Leaves button has already given 20 by Ashwin. The Ashwin instalment of 1.75 is capped to **1.00**.

**E. Probation.** Policy 12: **1.00** a month.

#### 5.4.6 The BS back-fill calculation (shared helper)

The same calculation serves the monthly credit's "due to date" and the mid-year policy assignment (5.4.7). Inputs: annual figure, leave type settings, date of joining, effective_from, effective_to, today.

1. start = the later of effective_from and date of joining.
2. Walk BS months from the BS month containing start, while the month's first day ≤ min(today, effective_to):
   - credit day = the month's last day (Last Day types) or first day (First Day types);
   - if credit day > today, stop;
   - count the month if its credit day ≥ start, or if the type is Last Day. A First Day credit that fell before the person was on the policy was never theirs.
   - the counted month's value is HRMS's monthly earned leave for that BS month (pro-rated against the BS month for the joining month, rounded per the type).
3. Return the sum.

#### 5.4.7 Mid-year Leave Policy Assignment (class override on Leave Policy Assignment, ours)

When a policy is assigned after the leave year has started (a joiner, a probationer confirmed in Kartik, a late correction), HRMS immediately credits the months already gone. Stock HRMS counts them in **AD** months, and the BS job then adds the current BS month on top, so the person holds one month too many for the whole year. Example: assigned 10 Oct 2026 (24 Ashwin 2083) for a year starting 1 Shrawan. BS has completed Shrawan and Bhadra, which is two instalments. HRMS counts July, August and September, which is three.

Our override replaces HRMS's "leaves for passed period" method (and its older name "leaves for passed months"; both names must be overridden, because HRMS renamed the hook within v15 and only the new name was being called):
- If the type is Monthly with First Day or Last Day: return the BS back-fill (5.4.6) with effective_from and effective_to from the assignment and today = the system date.
- Otherwise: stock behaviour.
- Everything else (annual cap, rounding, allocation creation, ledger) stays standard HRMS.

**Worked example:** policy 33, assignment dated 10 Oct 2026 (24 Ashwin), effective from 2026-07-17, employee joined years ago. Shrawan's credit day (2026-08-16) ≤ today: 2.75. Bhadra's (2026-09-16): 2.75. Ashwin's (2026-10-16) > today: stop. The allocation is created with **5.5**. On 2026-10-16 the monthly job adds Ashwin's 2.75, so "due to date" = 8.25 and nothing is over-credited.

Before this fix (until 2026-10-15), assignments made on 5 Oct got three months (5.25 at the old 21-day casual rate) where BS had completed two (3.5).

#### 5.4.8 Read-only helpers

- **Dry run** of the monthly job: returns, for each allocation, {allocation, employee, leave_type, instalment, credited, year_total_after, annual_allocation, date} and writes nothing. The system date can be faked to check a future month.
- **Preview credit dates** (whitelisted, read-only): given AD from/to dates and First Day / Last Day, it lists every credit date as {BS month name, BS date "YYYY-MM-DD", AD date}. Use it to show HR when each instalment will appear.

---

### 5.5 Annual ceiling on allocations (Leave Allocation validate, ours)

Client rule (2026-09-22): the monthly credit is a convenience, not the policy. An admin may give three days one month and four the next. What must never happen is a year totalling more than the company grants.

**Trigger:** Leave Allocation → validate (save and submit).

**Rule:**
1. annual = the `annual_allocation` for this leave type on the employee's **own** Leave Policy. That policy is found from the most recent submitted Leave Policy Assignment of the employee whose effective window overlaps the allocation's from/to dates. No assignment, or no row for the type, means **no check**.
2. granted = this allocation's `new_leaves_allocated` + the sum of `new_leaves_allocated` of every other submitted allocation of the same employee and type whose window overlaps this one.
3. If granted > annual + 0.001, refuse.

**Message** (title "Over the year's leave"): "**{employee name}** is allowed **{annual}** days of **{leave type}** this year, and this would make **{granted}**. The month's amount can be anything — three days one month, four the next — but the year's total cannot pass {annual}."

Why the employee's own policy and not a Leave Type limit: a Leave Type number is one figure for the whole group, while Karnali's 20 must be enforced as 20. Carried-forward leave is excluded because it was earned under last year's ceiling. Counting it would quietly shrink this year's.

Notes for the re-implementer:
- The check counts `new_leaves_allocated` only. The monthly credit (5.4) and HRMS's **Allocate Leaves** button add to `total_leaves_allocated` and to the ledger without changing `new_leaves_allocated`, and they write without running validate. On those paths the ceiling is held by the monthly credit's own room check (5.4.4) and by HRMS's button check (existing ledger credit + new ≤ policy annual). See 5.16.

---

### 5.6 Leave taken ahead of the credit, capped at the year (Leave Application validate, ours)

User rule (2026-10-15): "they can take leave but what is calculated is in the end of the year it does not pass the allocated days other wise deduction".

Because Home Leave has Allow Negative = 1, HRMS's balance check only warns. Someone with 5.25 credited may take 10. Our hook refuses only an application that would take the **year** past its figure.

**Trigger:** Leave Application → validate.

**Rule:**
1. Skip if the status is Rejected or Cancelled, or there is no from_date.
2. Skip unless the leave type has **Allow Negative**. For other types, HRMS's own balance check already stops at what has been credited.
3. Find the submitted Leave Allocation of this employee and type covering the application's **from_date**. If there is none, skip (HRMS refuses leave outside an allocation itself).
4. annual = the employee's own Leave Policy figure for the type over that allocation's window (5.5, step 1). If there is no policy, use the sum of `new_leaves_allocated` of the submitted allocations overlapping that window. If the result is 0, skip.
5. taken = sum of `total_leave_days` of this employee's Leave Applications of this type with docstatus draft or submitted, status not Rejected or Cancelled, excluding this application, and **from_date inside the allocation's window**. Drafts and Open applications count.
6. If taken + this application's `total_leave_days` > annual + 0.001, refuse.

**Message** (title "Over the year's leave"): "**{name}** is allowed **{annual}** days of **{type}** this year and has {taken} already, so {this} more would make **{total}**. Leave may be taken before it is credited, but never past the year's figure. Give the rest as Leave Without Pay."

**Worked example:** Home Leave 33. Someone took 30 days in Shrawan and Bhadra and applies for 5 in Mangsir. 30 + 5 = 35 > 33, so it is refused. HR files 3 days of Home Leave and 2 days of Leave Without Pay.

What happens to leave taken beyond what was *earned* (balance below zero) when the person leaves, or at year end, is in 5.11.

---

### 5.7 Maternity / paternity gender gate (ours)

**Trigger:** validate on **Leave Allocation** and on **Leave Application**, so the mistake is caught at allocation as well as at application.

**Rule:** "Maternity Leave" requires Employee `gender` = "Female". "Paternity Leave" requires "Male". The type names are matched exactly. Other types are not checked, and nothing is checked without an employee.

**Message** (title "Not Eligible"): "**{leave type}** is only for employees whose gender is {required}. {employee name} is recorded as {gender or 'not set'}."

Deliberately narrow: no day limits, no window around the birth, no grant document. The Labour Act figures (maternity 98 days, 60 paid; paternity 15) are guidance for HR, apart from the standard consecutive-days limit on the type. Why the gate at all: the days are long and paid, so a mistake is quiet and expensive.

---

### 5.8 Leave Application behaviour

#### 5.8.1 Approval

- Leave Application is governed by our **Dynamic Approval** workflow (Section 09). For a company with an approval chain set up (NGI has one), the application goes to the approver. Once approved, it is submitted.
- A patch hides the native `leave_approver` and `leave_approver_name` fields (Property Setter hidden = 1), and sets HR Settings "Leave Approver Mandatory in Leave Application" to 0.
- Leave given by HR from the report (5.9) bypasses the workflow on purpose.

#### 5.8.2 BS (miti) date fields on Leave Application (ours)

Data fields, each inserted after its AD field. Description: "YYYY-MM-DD (BS). Kept in step with the AD date." No-copy, editable. They are bound to rdp_common_app's Nepali date picker through a Bs Conversion record, which works in both directions on the desk.

| Label | Fieldname | Inserted after |
|---|---|---|
| From Date (BS) | `custom_from_miti` | `from_date` |
| To Date (BS) | `custom_to_miti` | `to_date` |
| Posting Date (BS) | `custom_posting_miti` | `posting_date` |

**Trigger:** Leave Application validate. Each miti is rewritten from its AD date, because AD is authoritative. A date outside the converter's range gets a blank miti. A conversion error is logged and never blocks the save. Existing documents were back-filled by the patch.

#### 5.8.3 Backdated leave over a Present day (class override on Leave Application, ours)

Stock HRMS refuses any leave whose dates hold a submitted Present / Work From Home attendance: "Attendance for employee … is already marked for the following dates". That blocks the ordinary backdated case: the device marked the day Present from the punches, and the leave is filed afterwards. HR used to have to cancel the attendance by hand first.

Our override replaces HRMS's attendance check on Leave Application:
- It finds the same days HRMS would refuse: submitted Attendance in from–to with status Present or Work From Home and `half_day_status` ≠ Absent.
- It refuses **only** those days that fall inside a **submitted regular (monthly) salary slip** of the employee. A Dashain or encashment payout slip does not count, because it does not pay days. Error class: HRMS's own "attendance already marked" error. Message: "Attendance for employee {emp} is already marked Present on {dates}, inside a submitted salary slip. Cancel the slip first, or leave those days out." Why: the day was paid as worked, and HRMS's direct write would change it behind payroll's back.
- Every other HRMS validation (balance, overlap, allocation, Leave Period, workflow) runs unchanged.

On approval, HRMS's own attendance update takes the existing row and sets it to On Leave with the leave type and application linked. Then the "came in" rule (5.8.4) applies: a day the person punched on becomes Half Day. A Present day with no punch (hand-marked) simply becomes On Leave. The balance still drops by the full day.

#### 5.8.4 Came in while on leave = Half Day, leave kept (policy 3.4)

Client minute 3.4 (2026-09-15): "Reporting to office while on leave counts as a half day."

**Rule (wherever it runs):** an Attendance that is **On Leave** with a `leave_application` set, where the employee has **any Employee Checkin on that calendar day** (or the row has an in_time), becomes:
- `status` = **Half Day**
- `half_day_status` = **Present** (the half worked)
- `leave_type` kept, so payroll treats the other half as that leave (paid for Home Leave, deducted for LWP).

The leave balance still counts the full day. HR should give a half-day leave if only half was taken. **A day inside a submitted regular salary slip is never changed**, because it was paid as leave.

Where it runs, in order:
1. **Attendance validate** (fifth and last of our Attendance validate hooks; Section 02 has the full list): for an attendance saved through the normal path, after HRMS has already set On Leave.
2. **Leave Application on_submit** (ours, after HRMS has written the days): only if status = Approved. For each day from from_date to to_date, apply the rule to the existing submitted On Leave row. This is needed because HRMS updates an existing row with a direct write, so the validate hook never sees it. When it changes a row, it also re-measures the day's late and early minutes against **one half of the shift** (Section 03), and adds the comment "Came in while on leave: Half Day, leave kept (policy 3.4)."
3. Punch sync, the self-heal job and Attendance Fix call the same per-day rule (Section 02), so a punch arriving after the leave also turns the day.
4. A one-off migration applied it to existing On Leave rows with punches. Example of the bug it fixed: a leave over 11–13 Sep with punches every day stayed On Leave.

#### 5.8.5 Cancelling a leave (Leave Application on_cancel, ours)

HRMS cancels every On Leave and Half Day attendance in the leave's dates and marks nothing in their place. A day the person came in (a Half Day under 3.4, or a late half day caught in the range) would be left with no attendance at all.

**Rule:** after HRMS's cancel, for each day from from_date to min(to_date, yesterday) that has punches and no attendance row left, re-mark the day from the punches through the standard punch-correction re-mark (Section 02). The note reads "Marked again from the punches after leave {name} was cancelled."
- Each day runs in its own savepoint. A refusal (paid day etc.) is silently rolled back. Any other error is rolled back and logged ("Re-marking after leave cancel failed: {employee} {day}").
- Days with no punch stay unmarked, because absence is HRMS's call. Today and later are left to the day's own marking.

#### 5.8.6 Hook order on Leave Application

| Event | Order |
|---|---|
| validate | 1. HRMS controller validate, with our backdated-leave override replacing the attendance check → 2. BS miti fields → 3. gender gate → 4. year cap for allow-negative types → 5. wildcard hooks: numbering engine, Dynamic Approval validate, generic miti mirror |
| on_submit | 1. HRMS: ledger −days, attendance On Leave → 2. came-in-while-on-leave → 3. wildcard SMS dispatch |
| on_cancel | 1. HRMS: ledger reversal, cancel attendance → 2. re-mark punched past days → 3. wildcard SMS dispatch |

#### 5.8.7 Leave Allocation hook order

| Event | Order |
|---|---|
| validate | 1. HRMS controller → 2. gender gate → 3. annual ceiling (5.5) → 4. wildcard hooks |

Leave Allocation numbering takes its fiscal year from the audit field `custom_created_on` (the numbering engine, Section 01). Code that creates allocations sets it, or the save fails with "Date field … is required for Leave Allocation".

---

### 5.9 Giving leave from the Monthly Attendance BS report (ours)

#### 5.9.1 Why

Leave normally arrives as an application the employee files and Dynamic Approval approves. Not all of it does. Someone phones in sick, or a supervisor agrees a day off verbally, and HR only meets it at month end as an Absent in the attendance grid. Without this tool, HR had to leave the report, file an application per run of days on the employee's behalf, walk it through every approval level, and come back. This files it from the grid, for the days HR ticks, done the HRMS way, because balances, payroll and the ledger all read it.

#### 5.9.2 Who

Roles **HR Manager** and **System Manager** (the same set as punch and shift corrections). The button appears only for those roles, and every endpoint re-checks the role.

#### 5.9.3 The button and dialog

Button **Give Leave** on the Monthly Attendance BS report toolbar. Dialog "Give Leave", large:

| Field | Type | Notes |
|---|---|---|
| Employee | Link Employee, required | Defaults to the report's Employee filter. Query limited to the report's Company and status Active. Changing it reloads the leave types. |
| Leave Type | Select, required | Options from "leave types for" (below), called with the employee and the From date. |
| From / To | Date, required | Builds the day checklist. At most **62 days** at a time ("Choose at most 62 days at a time."). |
| Days | MultiCheck, 4 columns | One option per calendar day in the range, labelled "YYYY-MM-DD Ddd", all ticked by default. HR unticks days that were worked. |
| Half Day | Check | |
| Half Day Date | Date, shown when Half Day is ticked | |
| (preview) | HTML | Live preview (below), refreshed on every change |
| Reason | Small Text, required | "Required. Kept on the leave and in the Attendance Correction Log." |

Primary action **Give Leave**. If no day is ticked: "Choose at least one day." On success it shows a green message "Leave Given" with one line per application made: link, from → to, days, "(was {previous statuses})", followed by the warnings in amber. Then the report refreshes.

#### 5.9.4 Endpoint: leave types for (employee, date)

Returns:
- every leave type with a submitted allocation of this employee covering the date, with the HRMS balance on that date (2 decimals), `is_lwp` = 0;
- plus every leave type with `is_lwp` = 1 that is not already in the list, with no balance.

#### 5.9.5 Endpoint: preview (employee, leave type, dates, half-day date)

Writes nothing. Returns:
- **runs**: the chosen days grouped into runs of consecutive calendar days. Example: 1, 2, 6, 7, 9 Oct give (1–2), (6–7), (9).
- **deduct**: the sum over runs of HRMS's own leave-day count for (employee, type, start, end, half day if the half-day date is in the run). This respects include_holiday.
- **balance**: the HRMS balance on the first chosen day. None for LWP.
- `is_lwp`, `include_holiday`.
- **notes** (warnings), in this order:
  1. Year cap (for allow-negative types, 5.6): "{type} allows {annual} days a year; {taken} already taken or applied for, so these {deduct} would make {total}. Saving will be refused: give the days beyond {max(annual − taken, 0)} as Leave Without Pay."
  2. "Marked Present on {dates} with no punch: those days become On Leave." These are submitted Present / WFH days (half_day_status ≠ Absent) with no punch.
  3. Per overlapping non-rejected application: "Already on leave {name} ({type}, {from} – {to}): HRMS will refuse the overlap."
  4. "Punched on {dates}: those days become Half Day with the leave kept (policy 3.4)." This covers chosen days up to today with at least one punch.

The dialog renders: "Balance: X · this uses: Y day(s) · after: X−Y". For LWP it shows "no balance needed (Leave Without Pay)". It adds "holidays inside the days count as leave" or "…are not counted", and "One Leave Application per run: …". If deduct ≤ 0 it adds "Every chosen day is a holiday for this type, so HRMS will refuse it."

#### 5.9.6 Endpoint: give leave (POST: employee, leave type, dates, reason, half-day date)

One transaction:
1. Role check. If the Attendance Correction Log doctype does not exist: "Giving leave from the report is not set up on this site yet. Run bench migrate."
2. Reason: HTML stripped and trimmed. If empty, refuse (title "Reason Required"): "Give a reason. It is kept on the leave and in the Attendance Correction Log."
3. If no days: "Choose at least one day." If a half-day date is given and is not one of the chosen days: "The half day ({date}) must be one of the chosen days."
4. **Paid period:** if any chosen day falls inside a submitted **regular** salary slip of the employee, refuse (title "Payroll Already Submitted"): "{start} to {end} is inside submitted salary slip **{slip}**. Leave there would disagree with what was paid. Cancel the slip first." This applies to every leave type, not only LWP as HRMS checks.
5. For each run:
   - record each day's current attendance status (or "not marked");
   - **create one Leave Application**: employee, type, from = run start, to = run end, half_day = 1 only if the half-day date falls in this run, description = reason, status = **Approved**, leave_approver = the current user, posting_date = today, follow_via_email = 0, ignore permissions;
   - if a workflow exists on Leave Application: set the workflow state field to the workflow's **first** state, insert, then write the state field directly to the first state whose doc_status is 1 ("Approved"), without update_modified, and reload. No approver is asked and no "pending" notification is sent. Without a workflow it is simply inserted;
   - **submit**. HRMS's full validate runs on insert and submit, and its refusal text reaches HR unchanged. On submit HRMS writes attendance and the ledger, and the came-in rule (5.8.4) turns punched days into Half Day;
   - add an Info comment: "Given from Monthly Attendance BS by {full name}. Reason: {reason}";
   - write one **Attendance Correction Log** row per day of the run (Section 02): correction type "**Leave Given**", source "Monthly Attendance BS", old value = the previous status or "not marked", new value = "{leave type} ({application})", reason, done by / name / on, and `leave_application` linked;
   - if any day of the run ended as Half Day because the person came in (other than the requested half-day date), add the warning: "{application}: came in on {dates}, so marked Half Day with the leave kept (policy 3.4). The balance still counts the full day."
6. If a **draft** regular salary slip covers any chosen day, add the warning: "Draft salary slip {slip} covers these days. Run Prepare Payroll Inputs on its Payroll Entry before submitting, so it picks this up."
7. Return {made: [{leave_application, from, to, days, was}], warnings}.

Future days are allowed, because leave is often given ahead.

#### 5.9.7 How the report shows given leave

For each attendance linked to a Leave Application, the report looks up "Leave Given" correction-log rows for that application. Those days show the leave with a small amber "✎ given" marker. The tooltip reads: "Leave given from the report: {type (application)}. By {name} on {yyyy-MM-dd HH:mm}. Reason: {reason}". This tells leave given by HR apart from leave the employee applied for.

#### 5.9.8 Tests that pin this behaviour

- Days are grouped into runs (example above).
- Giving LWP for two runs makes two Approved, submitted applications. Every day becomes On Leave, and every day has a "Leave Given" log row.
- A blank reason is refused.
- In the test, a hand-made, submitted Present day is refused. That test predates the backdated-leave override: under the current code a Present day outside a submitted slip is allowed. See 5.16.

---

### 5.10 Leave encashment (ours, on standard HRMS Leave Encashment)

#### 5.10.1 The rule

Policy minute 3.7 (2026-09-15), confirmed 2026-10-13: in the fiscal year's last month (**Ashadh**), the leave remaining on every encashable type is encashed. Carry forward is off, so nothing crosses into the new year. Also at **separation**: someone relieved during the year is paid their balance on the relieving date. Only types with Allow Encashment are touched.

Stock HRMS Leave Encashment is reused, with three changes:
1. **Rate**: stock uses one figure per Salary Structure (`leave_encashment_amount_per_day`). Here a structure is shared by a whole company and pay is on each person's assignment, so one figure would pay a driver and a manager the same. Ours prices at the person's own basic.
2. **Occasion**: stock encashes on any date. Ours allows exactly two moments, each switched per Leave Type, and refuses anything else, so a mid-year encashment cannot be paid by mistake.
3. **Additional Salary**: stock's is a plain one-off with no full tax in its month, and in v15.49 the encashment never recorded it, so cancelling the encashment left the payment standing. Ours taxes it in its own month and links it back.

#### 5.10.2 Per-day rate

per-day rate = monthly basic ÷ divisor
- **monthly basic** = `base` on the employee's submitted Salary Structure Assignment in force on the encashment date (the latest from_date ≤ the date).
- **divisor**, first non-zero of:
  1. the Leave Type's **Encashment Days per Month**;
  2. Nepal HRMS Settings **pay days per month** (rdp_common_app; the group's fixed 30-day pay month when set; Section 06);
  3. the actual number of days in the **BS month** the encashment date falls in (29–32).

The stored rate is rounded to 2 decimals. The **amount** = round(encashment days × unrounded rate, 2).

#### 5.10.3 Leave Encashment validate (ours, after HRMS's validate)

HRMS's validate has already: refused an employee who is not Active, set the balance (with our class override, 5.10.4), applied non-encashable and maximum encashable days, set the encashment days, and required a salary structure on the date (unless Pay via Payment Entry is ticked). Then ours:

1. Skip if cancelled.
2. **Second encashment of the same allocation**: if another submitted Leave Encashment exists for this `leave_allocation`, refuse: "{other} already encashes this allocation ({allocation})." Why: HRMS's balance would pay the same days twice.
3. **Occasion**:
   - **Year End** if the encashment date = the allocation's `to_date`;
   - else **Separation** if the encashment date = the employee's `relieving_date`;
   - else refuse: "Leave is encashed at year end (date it {allocation to_date}, the allocation's last day) or at separation (date it the employee's relieving date)."
4. The occasion must be switched on for the type (Encash at Year End / Encash at Separation). Otherwise refuse: "{type} is not encashed at {year end | separation} (Leave Type setting)."
5. Compute the rate (5.10.2). If basic = 0: "{employee} has no salary assignment on {date}, so there is no basic to price the days at."
6. Write: Occasion, Monthly Basic, Days per Month, Rate per Day (2 dp), and `encashment_amount` = round(encashment_days × rate, 2). This replaces HRMS's structure-rate amount.

Custom fields on Leave Encashment (all read-only, so the reviewer sees the arithmetic):

| Label | Fieldname | Type | Inserted after |
|---|---|---|---|
| Occasion | `custom_occasion` | Data ("Year End" / "Separation") | `encashment_amount` |
| Monthly Basic | `custom_monthly_basic` | Currency (options `currency`) | `custom_occasion` |
| Days per Month | `custom_days_per_month` | Float | `custom_monthly_basic` |
| Rate per Day | `custom_rate_per_day` | Currency (options `currency`) | `custom_days_per_month` |

#### 5.10.4 Settlement-day balance (class override on Leave Encashment, ours)

Settlement is dated the allocation's last day or the relieving date. That is often the BS month end, the very day the month's instalment is credited at midnight. A payroll run that afternoon saw the balance without that instalment. HRMS's balance method is therefore extended:

balance = HRMS balance + **credit still due**

**Credit still due** (for the allocation, type and date) = the instalment the BS job would credit that night, when all of these hold:
- the type is earned leave, and the date is that type's BS credit day (5.4.3);
- there is no submitted positive Leave Allocation ledger row for this allocation dated between max(BS month start, allocation from_date + 1 day) and the date. The allocation's own opening row, dated its first day, does not count;
- the allocation has a policy figure.

The value is the monthly job's own dry-run figure for that allocation and date. Otherwise it is 0.

This runs on every validate, so the encashable days and HRMS's submit-time check agree.

#### 5.10.5 Which encashments are due in a month

For a list of employees and a payroll month (start..end), for each leave type with Allow Encashment, for each submitted allocation of those employees of that type overlapping the month:
- **Separation** if the type has Encash at Separation, the employee's relieving date is inside the month, and the relieving date is inside the allocation window. Dated the relieving date.
- **else Year End** if the type has Encash at Year End, the allocation's `to_date` is inside the month, and the person was not relieved before the to_date. Dated the to_date.

In practice Year End falls only in Ashadh, because allocations end on the fiscal year's last day. Separation can fall in any month.

#### 5.10.6 Making the encashments (per month)

For each due (employee, type, allocation, date, occasion):
1. If a **submitted** Leave Encashment already exists for that employee, type and allocation, leave it out with reason "already encashed".
2. Delete any **draft** ones for the same key, so they are rebuilt.
3. In a savepoint:
   - find the Leave Period: the allocation's own, else the company's period covering the date. If none: "No Leave Period for {company} covers {date} (year setup makes one per year)";
   - insert a Leave Encashment: leave_period, employee, leave_type, leave_allocation, encashment_date, company, currency = the company's default currency. HRMS and our validate price it;
   - if encashment days ≤ 0 or amount ≤ 0, delete it and leave it out with reason "no balance to encash";
   - otherwise add a review row: name, employee, employee name, type, occasion, balance, days, rate, amount.
4. On any error: roll back the savepoint, leave it out with the error text, and write an Error Log "Leave encashment for {employee}/{type}".

Result: {created, left_out, total (2 dp)}.

#### 5.10.7 How it is paid (Payroll Entry with Payout = Leave Encashment)

Full mechanics are in Section 08. Leave-specific points:
- HR makes a **separate Payroll Entry** for the month with **Payout = Leave Encashment**. This is apart from the month's salary entry, like the Dashain allowance. **Settle Leave** ticks itself and is read-only on such an entry. Attendance is not validated.
- When its slips are made (the app's Prepare Payroll Inputs step on that entry), the encashments due in the month are made as in 5.10.6 and **each one is submitted**. Before the month's first day: log "Leave encashment: not before {start}, the month's first day". The entry's Payroll Inputs Log gets "Leave encashment: {n} people, total {amount}; {k} left out".
- On submit, HRMS writes the Additional Salary on the type's Earning Component, dated the encashment date. Our Additional Salary hooks run in this order:
  1. validate: for any Additional Salary whose ref_doctype is Leave Encashment, set **Deduct Full Tax on Selected Payroll Date** = 1 and `custom_source` = "Leave Encashment";
  2. validate: the payout tagger sets `custom_payout_type` = "Leave Encashment" and `disabled` = 1, which keeps it off the monthly salary slip. A recurring payout row is refused;
  3. on_submit: write the Additional Salary's name into the encashment's `additional_salary`, so cancelling the encashment cancels the payment (HRMS's own cancel reads that field).
- Leave Encashment on_submit and on_cancel (ours, after HRMS): unless Pay via Payment Entry is ticked, re-save every **draft** salary slip of the employee whose period covers the encashment date (the payout slip among them). Submitted slips are never touched.
- The payout slip carries only the encashment and the tax it adds to the year (Section 08). Employees with nothing due are dropped from the payout entry.
- A one-off separation can be made on the stock form (New, dated the relieving date). It is priced and checked the same way and paid by that month's Leave Encashment payout entry.
- HRMS refuses an encashment for an employee who is not Active. A leaver's encashment must be made **before** their status is set to Left. Setting the relieving date is enough for the occasion test.

The **Leave Encashment** salary component (set by a patch): type Earning, taxable, **not** dependent on payment days (it used to be, so an absence in the paying month would have cut the encashment). It gets the same account rows per company as Basic, including the Marketing and Plant section accounts (Section 06). Its allowance kind is "Yearly".

There is also a whitelisted function, **encash for Payroll Entry** (Payroll Entry name). It checks read permission on the entry and create permission on Leave Encashment, and refuses a cancelled entry ("This Payroll Entry is cancelled."), a date before the month's first day ("Leave encashment for this month opens on {start}, its first day."), and an entry with no employees ("The Payroll Entry has no employees yet: press Get Employees first."). Otherwise it **drafts** (does not submit) the month's encashments, for a look before the month is run, and returns {created, left_out, total, period}. Its description calls it the "Leave Encashment" button on the Payroll Entry, but no client script calls it today (5.16).

#### 5.10.8 Worked example (year end)

Home Leave allocation 2026-07-17 to 2027-07-16. Policy 33, 21 days taken in the year. The last instalment is credited on 2027-07-16 (or counted as "credit still due" if the run happens that afternoon). Balance = 33 − 21 = **12**. Non-encashable 0, maximum encashable 0 (no limit), so **12 days**.
- Basic 30,000. Nepal HRMS Settings pay days per month = 30. Leave Type divisor blank. Rate = 1,000.00, amount = **12,000.00**.
- If pay days per month were 0 and Ashadh 2084 had 32 days: rate = 937.50, amount = 11,250.00.
- Fixed divisor on the type of 30: always 1,000.00 per day.
- Maximum Encashable Leaves = 10: 10 days, 10,000.00.

#### 5.10.9 Tests that pin encashment

- Remaining balance (21) encashed at basic ÷ the BS month's days. Occasion Year End, dated the year's last day.
- A fixed divisor of 30 is used when set on the type.
- A type with Allow Encashment off is ignored.
- Maximum Encashable Leaves caps the days.
- Re-running rebuilds drafts. After submit, a re-run makes none ("already encashed"), and a hand-made second encashment is refused.
- A mid-year date is refused. Separation is refused when switched off and accepted (Occasion = Separation) when on.
- The submitted encashment's Additional Salary has full tax on its date, payout type Leave Encashment, disabled = 1, and is **not** on the monthly slip. Cancelling the encashment cancels the Additional Salary.

---

### 5.11 Leave recovery (leave taken beyond what was earned)

#### 5.11.1 The rule

User rule (2026-10-15). Home Leave allows a negative balance, capped at the year's figure by 5.6. At the same two moments as encashment (relieving date in the month, or the allocation's last day in the month), a balance **below zero** means days paid as leave but never earned. They are **deducted** at the same per-day rate as encashment, on that month's **salary** slip. A recovery is a deduction from pay, so it is never moved to the encashment payout.

#### 5.11.2 Setup (patch)

- Allow Negative = 1 on the paid earned types. The patch names "Casual Leave" and "Sick Leave". On the operating site, Home Leave is set by hand.
- Salary Component **Leave Recovery**: abbreviation "LR", type Deduction, not dependent on payment days, remove if zero valued. Description: "Leave taken beyond what was earned, deducted when a year or employment ends." It gets the same account rows as Leave Encashment, including the Marketing and Plant accounts, so the two net off on the same expense.
- The Payroll Entry tick `custom_pay_leave_encashment` is relabelled **Settle Leave** (Sections 07/08). It is shown unless the payout is Dashain Allowance, and read-only on a Leave Encashment payout. Description: "Year end (Ashadh) and anyone relieved this month. On the month's salary: leave taken beyond what was earned is deducted. On a Leave Encashment payout: leave left is paid."

#### 5.11.3 When it runs

During the month's **salary** Payroll Entry's Prepare Payroll Inputs (Section 07), when Settle Leave is ticked. Before the month's first day it logs "Leave recovery: not before {start}, the month's first day". Otherwise it logs "Leave recovery: {people} people, total {amount}". If the Leave Recovery component does not exist, it does nothing.

#### 5.11.4 Algorithm

For each due settlement (same list as 5.10.5, both occasions):
1. If the employee's **regular** salary slip covering the date is already submitted, leave it out with reason "salary slip already submitted".
2. Clear this settlement's earlier recovery. For every Additional Salary of the employee with ref_doctype = Leave Allocation, ref_docname = the allocation, payroll_date = the date, custom_source = "Leave Recovery", not cancelled:
   - delete its line from any **draft** salary slip;
   - cancel it if submitted;
   - delete it.

   This makes a re-run replace the recovery, not double it.
3. short = −(settlement balance), where settlement balance = HRMS balance on the date + credit still due (5.10.4). If short ≤ 0, nothing is recovered.
4. Rate = per-day rate (5.10.2). If 0, leave it out with reason "no salary assignment to price the days".
5. Insert and **submit** an Additional Salary: employee, company, component **Leave Recovery**, type Deduction, amount = round(short × rate, 2), payroll_date = the date, overwrite salary structure amount = 0, ref_doctype = Leave Allocation, ref_docname = the allocation, `custom_source` = "Leave Recovery", `custom_quantity` = short (days), `custom_rate` = rate.
6. Result: {made: [name, employee, type, occasion, days, rate (2 dp), amount], left_out, total}.

The recovery cap (Section 07) then trims a recovery that would take a draft slip below zero net pay. Leave recovery is cut first, then advances. What was cut is reported for HR to collect outside payroll.

#### 5.11.5 Worked example

Basic 20,000. Pay month divisor 30 (or Ashwin 2083 has 30 days, 2026-09-17 to 2026-10-16). Policy 33, joined at the year's start. Takes all 33 days of Home Leave in Shrawan (allowed: 0 + 33 ≤ 33). Relieved on 2026-10-16, the last day of Ashwin. Earned by then: Shrawan, Bhadra and Ashwin, 3 × 2.75 = 8.25. Ashwin's credit is counted even if the month-end job has not run yet. Balance = 8.25 − 33 = −24.75. Recovery = 24.75 × 666.666… = **16,500.00** on the Ashwin salary slip, with HR having ticked Settle Leave on the Ashwin salary entry.

At year end, a balance below zero can only occur for someone who joined mid-year and took more than the months they worked.

#### 5.11.6 Tests that pin recovery

- 21 days taken in Shrawan (the whole year's figure under the old casual rate) is allowed. Any further day in the year is refused.
- A leaver with an excess gets exactly one submitted Leave Recovery deduction, of (days short × rate).
- A leaver with leave left gets an encashment and no recovery.
- Re-running recovery gives the same total and the same number of submitted rows.

---

### 5.12 Sheet import (relationship to leave)

The app's two Excel imports (Field Duty rows; punches for staff with no device) are attendance tools and are specified in **Section 02**. Their only leave touchpoint: a punch-import row for a day that is on leave is refused by the per-day punch correction it goes through. The row is reported ("a leave day") and the other rows still go in. No leave is imported from a sheet. Leave from paper is entered through Give Leave (5.9) or Leave Applications.

---

### 5.13 Yearly Leave Details BS report (Script Report, ours)

**Purpose:** mirrors the client's Excel template "Yearly Leave Details F/Y 2082/083". One row per employee for a BS fiscal year, with leave taken per BS month.

**Reference doctype:** Leave Application. **Roles:** HR Manager, HR User, System Manager. **Total row:** yes.

**Filters:**

| Filter | Type | Default | Notes |
|---|---|---|---|
| Fiscal Year | Link Fiscal Year, required | the user's default fiscal year | "BS fiscal year, e.g. 82/83 covering Shrawan 2082 to Ashad 2083." Without it: "Fiscal Year is required." |
| Company | Link Company | the user's default company | |
| Department | Link Department | | |
| Branch | Link Branch | | |
| Employee | Link Employee | | |
| Employee Status | Select (blank / Active / Inactive / Left) | Active | |

**Employees:** filtered by status (default Active), company, department, branch and employee. User Permissions are applied (Company, Department, Branch), so a user sees only their companies' staff. No row limit. Sorted by employee name.

**Columns:**

| Label | Type | Content |
|---|---|---|
| S.No. | Int | 1, 2, … |
| Name Of Staff | Data | Employee; shown as the name over the ID in one clickable cell (shared employee-cell renderer) |
| Department | Link | |
| Shrawan, Bhadra, Aswin, Kartik, Mansir, Poush, Magh, Falgun, Chaitra, Baisakh, Jestha, Ashad | Float (2 dp) each | Leave days in that BS month |
| Total Leave Days | Float | Sum of the 12 months |
| Total Yearly Leave | Float | Allocation total (below) |
| Total Worked on Holiday | Int | Holiday work count (below) |
| Leave Remaining | Float | Formula below |
| Remarks | Data | Always blank |

**Calculations:**
- **Monthly cells:** every Leave Application with status **Approved**, docstatus submitted, overlapping the fiscal year (all leave types, LWP included). Each is split day by day into BS months:
  - with half_day = 1 and a half-day date inside the range: 0.5 on the half-day date, 1.0 on every other day;
  - otherwise each day gets total_leave_days ÷ calendar days in the range. Holidays excluded from total_leave_days are therefore spread evenly across the range.
  - Days outside the fiscal year window are dropped.
- **Total Yearly Leave** = sum of `new_leaves_allocated` of every submitted Leave Allocation of the employee (all types) overlapping the fiscal year. Carry-forward is not included.
- **Total Worked on Holiday** = number of non-cancelled Attendance rows in the year with `custom_worked_on_holiday` = 1 (restricted to the Company filter if set). It is **forced to 0 for overtime-eligible staff** (`custom_ot_eligibility` = 1), who are paid overtime for holiday work instead (the client sheet's "by OT Eligibility NO staff" tab).
- **Leave Remaining** = min(Total Yearly Leave, Total Yearly Leave − Total Leave Days + Total Worked on Holiday). This is the client sheet's formula `IF(R−Q+S < R, R−Q+S, R)`: holiday work offsets leave taken but never lifts the balance above the year's entitlement.

**Summary cards:** Fiscal Year (blue), Employees (grey), Total Leave Days (orange), Total Holiday Work Days (green).

Worked example: allocation 33. Leave taken 4 in Bhadra, 2.5 in Kartik, 3 in Poush, so total 9.5. Not overtime-eligible, worked 2 holidays. Remaining = min(33, 33 − 9.5 + 2) = **25.5**. With 1 day taken and 2 holidays worked: min(33, 34) = **33**.

See 5.16 for a caveat on Total Yearly Leave with monthly-credited leave.

---

### 5.14 Pay effect of leave (summary; detail in Section 07)

- Payroll Settings **Payroll Based On = Attendance** and half-day fraction 0.5 (set by a patch). Pay follows the Attendance rows that HRMS writes from leave.
- On Leave with a paid type: a full day paid. On Leave with LWP: unpaid.
- Half Day from "came in while on leave" (half Present, leave type kept): the leave half follows the type. With Home Leave the whole day is paid. With LWP half a day is deducted.
- Encashment is paid on its own payout slip (5.10.7). Recovery is deducted on the monthly slip (5.11).

---

### 5.15 Settings and switches (summary)

| Where | Setting | Effect |
|---|---|---|
| Leave Type | Is Earned Leave + Monthly + First/Last Day | Credited by our BS job. Any other combination is never credited by it. |
| Leave Type | Rounding | Instalment rounding (0.25 for Home Leave). |
| Leave Type | Maximum Leave Allocation Allowed | Policy rows cannot exceed it. The monthly credit never passes it. |
| Leave Type | Include holidays within leaves | Sandwich rule (on). |
| Leave Type | Allow Negative | Allows leave before credit and switches on the year cap on applications (5.6) and, in effect, recovery. |
| Leave Type | Allow Encashment | Type included in encashment and recovery lists. HR's switch: setup never resets it. |
| Leave Type | Earning Component | Component of the encashment payment (Leave Encashment). |
| Leave Type | Maximum Encashable / Non-Encashable Leaves | Standard caps on days encashed (0 = none). |
| Leave Type | Encash at Year End / Encash at Separation (ours) | Which of the two occasions is allowed. |
| Leave Type | Encashment Days per Month (ours) | Divisor of the per-day rate. Blank falls through to the Nepal HRMS Settings pay month, then to the BS month's days. |
| Leave Policy | annual_allocation | The year's figure for credit, back-fill, ceiling and year cap. |
| Nepal HRMS Settings (rdp_common_app) | pay days per month | Second choice of encashment/recovery divisor (Section 06). |
| HR Settings | Auto Leave Encashment | Must stay **off**. |
| HR Settings | Leave Approver Mandatory | Set **off**. Dynamic Approval owns approval. |
| Scheduled Job Type | stock `allocate_earned_leaves` | Must be **stopped**. |
| Payroll Entry | Settle Leave (ours) | Monthly entry: run leave recovery. Encashment payout entry: ticked automatically. |
| Payroll Entry | Payout = Leave Encashment (ours) | Makes the entry an encashment payout (Section 08). |

---

### 5.16 Discrepancies, edge cases and open points

1. **Leave type set in code vs live.** The seeding step seeds Casual + Sick (allow_negative 0) and renames Home Leave → Casual Leave. The client's operating set since 2026-11-03 is Home Leave (allow_negative 1, max 33), configured by hand. Year setup re-runs the seeding step every year, so on a site with Home Leave and no Casual Leave it would rename Home Leave to Casual Leave and reset allow_negative to 0. A re-implementer should hold leave-type behaviour as data and not reproduce the rename.
2. **The Total Yearly Leave column** sums `new_leaves_allocated`. For monthly-credited leave, the monthly job (and stock HRMS) add credits to `total_leaves_allocated` and the ledger, not to `new_leaves_allocated`. So an allocation created at the year's start (initially 0) may show only its opening value. Unclear from the code whether this is intended. The report's description says "sum of new_leaves_allocated".
3. **The allocation ceiling** (5.5) also counts only `new_leaves_allocated`, so credits made by the monthly job or the Allocate Leaves button are not part of its "granted" figure. Those paths have their own caps.
4. **The year cap on applications** finds "the year" from the allocation covering the application's **from_date**, and counts applications whose from_date is in that window. An application crossing the year boundary is counted wholly in the year it starts.
5. **Year End vs Separation on the same date.** If the relieving date equals the allocation's last day, the due list labels the encashment Separation (if that is switched on), but the encashment's own validate labels it Year End (it checks the allocation date first). If the type had Year End off and Separation on, such an encashment would be refused.
6. **The "Leave Encashment" button** is described in code as on the Payroll Entry form, but no client script calls the drafting endpoint today. Encashment is made by the Payout = Leave Encashment entry's Prepare Payroll Inputs.
7. **The divisor:** the user guide says blank = the BS month's days. The code first uses Nepal HRMS Settings pay days per month (30 when the group's 30-day base is on), then the BS month's days. One encashment test still asserts the divisor is in 29–32, which holds only when the pay month setting is 0.
8. **The user guide says** a recovery larger than the month's pay stops the slip. The code now caps leave recovery first (Section 07), and HR collects the rest outside payroll.
9. **The leave-from-report test** expects a Present day to be refused. Since the backdated-leave override, a Present day outside a submitted slip is allowed (it becomes On Leave, or Half Day if punched). That test is stale.
10. **The older leave-management doc's** table of FY 83/84 credit dates lists Ashwin's end as 2026-10-17. The code comments and tests use 2026-10-16 (since the "exact BS dates" fix). Use the BS calendar of rdp_common_app (Section 01), not that table.
11. **Probation → Regular** policy change is not automated (5.3.3).
12. **The gender gate** matches the type names "Maternity Leave" and "Paternity Leave" exactly. Renaming those types disables it silently.
13. **Monthly credit** skips employees whose status is Left (standard selection), even if their allocation is still running.
14. **The "Causal Leave"** typo type exists on the client site and is ignored by all code.

---

### Re-implementation checklist for this area

1. Configure the leave types as data (5.2.1): Home Leave (earned, Monthly, 0.25, Last Day, include holidays, allow negative, encashable, max 33), Maternity (Female only, 98 consecutive), Paternity (Male only, 15 consecutive), Replacement Leave (compensatory), Leave Without Pay. No carry forward anywhere.
2. Add the three Leave Type custom fields (Encash at Year End, Encash at Separation, Encashment Days per Month) under Encashment, shown when Allow Encashment is ticked. Tick both occasions on Home Leave. Set Earning Component = Leave Encashment.
3. Create the Salary Components **Leave Encashment** (Earning, taxable, not payment-days dependent, accounts as Basic) and **Leave Recovery** (Deduction, abbreviation LR, not payment-days dependent, remove if zero, accounts as Leave Encashment).
4. Add the four read-only Leave Encashment fields (Occasion, Monthly Basic, Days per Month, Rate per Day).
5. Add the BS miti fields on Leave Application (From, To, Posting) and a validate hook that rewrites them from the AD dates. Bind the Nepali date picker.
6. Hide the native leave approver fields, turn off "leave approver mandatory", and put Leave Application under the Dynamic Approval workflow (Section 09).
7. Year setup leave steps: one Leave Period per company per fiscal year. Require submitted Leave Policies "<ABBR> Regular <FY>" (Home Leave 33, NGK 20) and "<ABBR> Probation <FY>" (12). Assign them to every Active employee (probation by employment type), and re-grant assignments that lost their allocations.
8. Stop the stock earned-leave scheduled job. Add a daily (long-queue) BS accrual job implementing 5.4.3–5.4.4: BS credit-day test, BS-month pro-rating, min(instalment, room, due-to-date, type max), direct add to total allocated, positive ledger row, Info comment, per-allocation commit and Error Log. Include a dry run.
9. Implement the shared BS back-fill (5.4.6) and override Leave Policy Assignment's passed-period calculation (both method names) to use it for Monthly First/Last Day types.
10. Leave Allocation validate: gender gate, then the annual ceiling from the employee's own policy (5.5).
11. Leave Application validate: gender gate, then the year cap for allow-negative types (5.6).
12. Override Leave Application's attendance check: refuse only Present/WFH days inside a submitted regular salary slip (5.8.3).
13. Leave Application on_submit (Approved): for each day, turn On Leave + punched into Half Day (half Present, leave type kept), skip paid days, re-measure half-shift lateness, comment (5.8.4). Apply the same rule in Attendance validate and in punch sync.
14. Leave Application on_cancel: re-mark punched past days that were left with no attendance (5.8.5).
15. Build the Give Leave dialog on Monthly Attendance BS (HR Manager / System Manager): leave-types endpoint, preview endpoint with the four notes, and a give-leave endpoint (paid-slip refusal, one approved and submitted application per run bypassing the workflow, comment, Attendance Correction Log "Leave Given" per day, half-day and draft-slip warnings). Add the "✎ given" marker with tooltip in the grid (5.9).
16. Leave Encashment: class override adding "credit still due" to the balance (5.10.4). Validate hook: no second encashment per allocation, occasion test, occasion switch, per-day rate from the assignment basic and the divisor chain, amount (5.10.2–5.10.3).
17. Additional Salary hooks: for an encashment's row, full tax on its date + source tag; payout tag + disabled (Section 08); on submit, link back to the encashment. Leave Encashment on_submit/on_cancel: re-save covering draft slips.
18. The due-settlements list and the month encashment maker (5.10.5–5.10.6). Wire them into the Payout = Leave Encashment Payroll Entry (make and submit, log line) (Section 08).
19. Leave recovery (5.11.4) wired into the monthly salary entry when Settle Leave is ticked, with replace-on-rerun, skip-if-slip-submitted, and the recovery cap (Section 07).
20. Yearly Leave Details BS report with the filters, columns, BS-month day split, holiday-work offset (non-overtime staff only) and capped remaining formula (5.13).
21. Write tests mirroring 5.9.8, 5.10.9 and 5.11.6, plus accrual examples A–E in 5.4.5 and the back-fill example in 5.4.7.
