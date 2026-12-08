## 01. Foundation

This section covers the master data and calendar machinery that everything else in HR and payroll stands on: the Bikram Sambat (BS) calendar and the Nepal BS Period doctype, the fiscal year, companies and departments (payroll sections), the Employee master and its custom fields, the retired Employee Category, holiday lists (with the bulk-update tool, the daily year switch and the past-date follow-up), the one-call yearly HR setup, onboarding a company's payroll from its Excel salary sheet, the fiscal-year access filter as it affects HR doctypes, roles, and the HR workspace.

Conventions used throughout:

- **AD** = Gregorian date (what Frappe stores). **BS** = Bikram Sambat date. A BS date shown on a form is called a **miti**.
- BS dates are written `YYYY-MM-DD` (BS), for example `2083-06-11` = 11 Ashwin 2083.
- "Stock" = standard Frappe / ERPNext v15 / HRMS 15.x behaviour that we rely on unchanged. "Ours" = avinashgroup_app customisation. "rdp" = our shared Nepal app `rdp_common_app` (module "Nepal HRMS Common"), which owns the BS salary slip class, Nepal HRMS Settings, Nepal BS Period and the low-level BS conversion utilities.
- Site examples use the seven group companies. Figures for people are invented.

---

### 1.1 Platform and who owns what

| Piece | Owner | Notes |
|---|---|---|
| Employee, Department, Designation, Branch, Company, Holiday List, Holiday, Fiscal Year doctypes | Stock ERPNext/HRMS | We add custom fields and doc-event hooks only. **No controller class is overridden** for Employee, Holiday List, Department or Fiscal Year. |
| BS ↔ AD conversion utilities (month start/end, month length, month names) | rdp | Wraps a Python BS calendar package. We patch the package at runtime for exactness (1.3.2). |
| Nepal BS Period (+ child Nepal BS Period Month) | rdp | Per fiscal year, per company or global, the AD start/end date of each of the 12 BS months. |
| Nepal HRMS Settings (Single) | rdp | `process_payroll_in_nepali_month`, `restrict_to_nepal_companies`. Detailed in section 06; yearly setup forces the first to 1 (1.10). |
| Bs Conversion (+ child AD BS Conversion Item) | rdp | Registry that binds a Nepali date picker on the desk to an AD/BS field pair on a form. |
| BS calendar service (month ↔ dates for forms and reports) | Ours | One shared answer for "which AD dates does BS month X cover". |
| BS miti mirror fields on Employee / Leave Application / Payroll Entry / Salary Slip | Ours | Server-filled on every validate. |
| Holiday Bulk Update (+ child Holiday Bulk Update List) | Ours | Add one holiday to many lists, then fix past attendance. |
| Holiday year switch (daily job) | Ours | Repoints company/employee holiday lists on the first day of a new fiscal year. |
| Yearly HR setup (`setup_year`) | Ours | Server-side callable run by an administrator once per fiscal year. |
| Payroll onboarding from Excel sheet | Ours | Server-side callable, one-off per company. |
| Fiscal Year Access Control (+ child User Fiscal Year Access) | Ours | Restricts which fiscal years' transactions a user can see, per doctype. |
| HR workspace dashboard + menu | Ours | Injected above the stock HRMS "HR" workspace. |

---

### 1.2 Companies, branches, departments

#### 1.2.1 Companies

Seven companies, all on one site. Every company-scoped master (Fiscal Year company rows, holiday lists, Shift Types, leave policies, payroll periods, income tax slabs, salary structures, accounts) is created per company.

| Company | Abbr | Runs payroll in the system | Pay model on its Excel sheet (1.11) |
|---|---|---|---|
| Nepal Gas Udhyog Pvt. Ltd. | NGI | Yes | Initial-basic |
| Nepal Gas Udhyog (Narayani) Pvt. Ltd. | NGN | Yes | Initial-basic |
| Nepal Gas Udhyog (Gandaki) Pvt. Ltd. | NGG | Yes | Grade-scale |
| Nepal Gas Udhyog (Karnali) Pvt. Ltd. | NGK | Yes | Grade-scale |
| Grihalaxmi Metal Industries Pvt. Ltd | GLMI | Not yet | (no profile) |
| Grishma Enterprises Pvt. Ltd. | GEPL | Not yet | (no profile) |
| Sambriddhi Gas Udhyog Pvt. Ltd. | SGU | Not yet | (no profile) |

The company **abbreviation is load-bearing**: it is part of every HR document name (1.4.3), of every holiday list title (`NGI 83/84`), leave policy title (`NGI Regular 83/84`), payroll period name (`83/84 - NGI`), tax slab name (`Nepal 83/84 - NGI`), salary structure name (`NGI Staff 83/84`) and employee ID (`NGI-EMP-00012`). Renaming an abbreviation breaks every title-based lookup described below.

Company fields we read (all stock):

| Company field | Who sets it | Who reads it |
|---|---|---|
| `abbr` | Admin | Naming, every title lookup |
| `default_holiday_list` | Yearly setup (only if blank), then the daily year switch | Holiday resolution for every employee whose own `holiday_list` is blank (1.9.3) |
| `default_payroll_payable_account` | Yearly setup (only if blank; found by account name "Salary Payable"), onboarding (falls back to account `347301 - Salary Payable - <ABBR>`) | Salary Structure, Salary Structure Assignment, Payroll Entry (section 07) |
| `default_employee_advance_account` | Yearly setup (only if blank; account named "Staff Advance") | Advances (section 08) |
| `default_currency` | Admin | Income tax slab currency (default NPR) |
| `cost_center` | Admin | Payroll Entry default (section 07) |

Company-matching guard (ours, cross-cutting, section 09): every audited doctype (Employee, Holiday List, Attendance, Leave Application, Leave Allocation, Payroll Entry, Salary Slip, Overtime Sheet, Salary Structure, Designation and many non-HR ones) has its **company field locked after the document is named** (because the name carries the abbreviation) and a "Company Mismatch" check that refuses links to another company's records (warn-only during Data Import).

#### 1.2.2 Branches

Branch is not used by HR or payroll logic. (Branch documents are named `<ABBR>-Branch-#####` by the naming engine; nothing in HR reads them.)

#### 1.2.3 Departments and the payroll section

Departments are stock and per company (named `<Department Name> - <ABBR>`, for example `Sales/ Marketing - NGI`). The group's salary books split every staff cost three ways, and the split is decided by the department.

**Custom field on Department (ours):**

| Label | Fieldname | Type | Options | Placed after | Other |
|---|---|---|---|---|---|
| Payroll Section | `custom_payroll_section` | Select | (blank), `Admin & Accounts`, `Marketing`, `Plant` | `payroll_cost_center` | In list view. Description: "Which account of each Salary Component this department's pay posts to: Admin & Accounts (O/O), Marketing (S/D) or Plant (F/P)." |

| Section value | Short code on sheets and in the chart of accounts | Meaning | Salary Component Account field used (section 06) |
|---|---|---|---|
| Admin & Accounts | O/O | Office: administration, accounts, IT, management | the row's own `account` (relabelled "Admin & Accounts (O/O)") |
| Marketing | S/D | Sales & Distribution, incl. drivers and vehicle helpers on delivery | `custom_account_marketing` |
| Plant | F/P | Filling plant, maintenance | `custom_account_plant` |

Behaviour:

- **Seeding (one-off, at install):** every non-group department without a section is given one from its name: name contains "plant" → Plant; contains "sales" or "marketing" → Marketing; anything else → Admin & Accounts. A section already set is never overwritten. HR is expected to review the result (on the live site HR overrode it in places, e.g. a company's "Driver" and "Vehicle Helper" departments set to Marketing).
- **Reading:** the payroll journal looks up employee → current `department` → `custom_payroll_section` at journal time (cached per request). It is always the **current** department, not the department at the time of the month worked. Moving a person moves their future salary expense. Exact journal behaviour, including the error when the section is missing, is in section 07.
- Onboarding sets an employee's department from the salary sheet when the employee has none (1.11.4).

`Department.payroll_cost_center` (stock) is not used by our logic.

---

### 1.3 The Bikram Sambat calendar

#### 1.3.1 Month names, numbering and fiscal order

BS month numbers are calendar numbers (Baisakh = 1). The fiscal year runs Shrawan → Ashadh, so fiscal order starts at month 4.

| BS no. | Name (system spelling) | Fiscal position | Month option label used in our Select fields |
|---|---|---|---|
| 4 | Shrawan | 1 | `04 - Shrawan` |
| 5 | Bhadra | 2 | `05 - Bhadra` |
| 6 | Ashwin | 3 | `06 - Ashwin` |
| 7 | Kartik | 4 | `07 - Kartik` |
| 8 | Mangsir | 5 | `08 - Mangsir` |
| 9 | Poush | 6 | `09 - Poush` |
| 10 | Magh | 7 | `10 - Magh` |
| 11 | Falgun | 8 | `11 - Falgun` |
| 12 | Chaitra | 9 | `12 - Chaitra` |
| 1 | Baisakh | 10 | `01 - Baisakh` |
| 2 | Jestha | 11 | `02 - Jestha` |
| 3 | Ashadh | 12 | `03 - Ashadh` |

The month-option list is always offered in fiscal order (Shrawan first). Any input of the form `7`, `"7"`, `"07 - Kartik"` or `"Kartik"` (case-insensitive) is accepted and parsed to the number 7; a blank input raises "BS Month is required."; an unreadable one raises "Could not read BS Month: …".

BS months have 29 to 32 days and their lengths change every year; they are never computed by formula, always looked up from the calendar table.

**Worked example — FY 83/84 from the plain Nepali calendar (no Nepal BS Period overrides):**

| # | BS month | AD dates |
|---|---|---|
| 1 | Shrawan 2083 | 17 Jul – 16 Aug 2026 |
| 2 | Bhadra 2083 | 17 Aug – 16 Sep 2026 |
| 3 | Ashwin 2083 | 17 Sep – 17 Oct 2026 |
| 4 | Kartik 2083 | 18 Oct – 16 Nov 2026 |
| 5 | Mangsir 2083 | 17 Nov – 15 Dec 2026 |
| 6 | Poush 2083 | 16 Dec 2026 – 14 Jan 2027 |
| 7 | Magh 2083 | 15 Jan – 12 Feb 2027 |
| 8 | Falgun 2083 | 13 Feb – 14 Mar 2027 |
| 9 | Chaitra 2083 | 15 Mar – 13 Apr 2027 |
| 10 | Baisakh 2084 | 14 Apr – 14 May 2027 |
| 11 | Jestha 2084 | 15 May – 14 Jun 2027 |
| 12 | Ashadh 2084 | 15 Jun – 16 Jul 2027 |

Baisakh, Jestha and Ashadh belong to the **next** BS year (2084) but to the same fiscal year 83/84. The twelve months tile the fiscal year exactly: each starts the day after the previous ends, and Ashadh's end equals the Fiscal Year's end date (a test asserts this).

#### 1.3.2 The conversion engine and the exactness fix (ours)

rdp's utilities (the single source of truth for BS boundaries) provide:

| Utility | Input → output |
|---|---|
| AD → BS | AD date → (BS year, month, day). Raises an error outside the package's range (about 1913–2043 AD); it never silently falls back to AD. |
| BS → AD | (BS year, month, day) → AD date. Month must be 1–12. |
| Days in BS month | (BS year, month) → 29..32, found by trying day 32, 31, 30, 29, 28 until the date exists. |
| BS month start / end of an AD date | AD date → AD date of day 1 of its BS month / day before day 1 of the next BS month (Chaitra's next is Baisakh of year+1). |
| BS month range | (BS year, month) → (AD start, AD end). |
| Salary period of an AD date | AD date → that BS month's start, end, `total_working_days` = end − start + 1, BS year, month, month name. |
| Previous BS month / current BS month / is first of BS month | Based on today. |
| BS months between two AD dates | (bs_end.year − bs_start.year) × 12 + (bs_end.month − bs_start.month) + 1. |

**Our runtime patch ("exact AD↔BS conversion"):** the third-party converter package fixed "today" once at import: an English anchor from the server clock (UTC) and a Nepali anchor from Nepal time, then converted every date by its distance from those anchors. Between 18:15 and 24:00 UTC the two anchors are different days, so any worker process started in that window converted **every date one day wrong** for its whole life. Real incident: on 15 Oct 2026 the BS leave accrual credited "Ashwin month end" a day early because its worker read 15 Oct as Ashwin 30 (it is Ashwin 29). Fix: at the start of every web request (`before_request`) and every background job (`before_job`) the package's two conversion functions are replaced with anchor-free calendar lookups from a second BS library, keeping the same names and the same `YYYY-MM-DD` string outputs. The replacement is idempotent (it marks itself and does nothing if already applied).

Re-implementer's rule: **use an anchor-free BS calendar table**; never compute BS dates by offset from "today".

#### 1.3.3 Nepal BS Period (rdp doctype)

Purpose: let HR move a BS month's payroll cut-off (for example close Ashwin two days early) for one company or for all, without touching code. When no record exists for a month, the plain Nepali calendar is used. On the working site there are currently **no** records, so every month follows the calendar.

**Doctype `Nepal BS Period`** — not submittable, not single. Naming: by field `period_name` (unique). Sort: `bs_year` descending. Track changes on. Module "Nepal HRMS Common".

| Label | Fieldname | Type | Options / link | Mandatory | Notes |
|---|---|---|---|---|---|
| Period Name | `period_name` | Data | | No (auto-filled) | Unique. Description says "Auto-generated (e.g. 'BS 2082' or 'BS 2082 (Sarathi Logistics)')", but the code generates `FY <bs_year>-<bs_year+1>` plus ` (<Company>)` when a company is set, e.g. `FY 2083-2084 (Nepal Gas Udhyog Pvt. Ltd.)`. |
| (column break) | | | | | |
| Company | `company` | Link | Company | No | Blank = global (all companies). "Company-specific periods take priority over global ones." |
| *Section "BS Year"* | | | | | |
| BS Year | `bs_year` | Int | | **Yes** | The BS year in which the fiscal year **opens** (2083 for FY 83/84). |
| *Section "Monthly Date Ranges"* | | | | | |
| Months | `months` | Table | Nepal BS Period Month | No (auto-filled) | |
| *Section (no label)* | | | | | |
| note | `note` | HTML | | | Static help: enter BS Year and save → 12 months auto-filled; override any month's start/end; company-specific beats global; no match → Nepali calendar. |

**Child `Nepal BS Period Month`** (table):

| Label | Fieldname | Type | Mandatory | Read-only | In list view |
|---|---|---|---|---|---|
| BS Year | `bs_year` | Int | Yes | | Yes |
| Month # | `bs_month` | Int | Yes | | Yes |
| Month Name | `bs_month_name` | Data | | Yes | Yes |
| Start Date (AD) | `start_date` | Date | Yes | | Yes |
| (column break) | | | | | |
| End Date (AD) | `end_date` | Date | Yes | | Yes |

**Permissions:** System Manager full (create, read, write, delete, export, print, email, report, share). HR Manager the same **without delete**.

**Validate (server):**

1. If `period_name` is blank: set it to `FY {bs_year}-{bs_year+1}` + ` ({company})` if a company is set.
2. For each of the 12 fiscal months — (month 4..12, year = `bs_year`) then (month 1..3, year = `bs_year + 1`) — if no row with that (year, month) exists, append one with the calendar start/end and the month name. An existing row **keeps its typed dates**; only its month name is refreshed.
3. Sort the rows into fiscal order (Shrawan of `bs_year` first … Ashadh of `bs_year+1` last; any row not belonging to this fiscal year sorts last).
4. For every row, refuse `end_date < start_date`: "Month {n} ({name}): End Date cannot be before Start Date".

There is **no** check that months are contiguous or non-overlapping, and moving one month's border does **not** move the neighbouring month. HR must move both sides of a border themselves (see edge cases below).

**Form (desk) behaviour:**

- On `bs_year` change: if Period Name is blank, set it to `FY {y}-{y+1}` (+ company suffix). If the Months table is empty, fill it (server call returning the 12 calendar rows; freeze message "Loading BS calendar…"; green alert "Months auto-filled for FY {y}-{y+1}").
- On `company` change (when BS Year is set): set Period Name to `FY {y}-{y+1} ({company})` (or without suffix when company cleared), but only if Period Name is blank or still starts with "FY ".
- Button **Tools → Auto-fill Months** (always shown): if BS Year is blank, message "Please enter BS Year first."; otherwise confirm "This will replace all current month rows with BS calendar defaults. Continue?" then clear the table and refill it from the calendar.

**Whitelisted endpoints (rdp):**

- `get_fiscal_year_months(bs_year)` → the 12 calendar rows (fiscal order) with `bs_year, bs_month, bs_month_name, start_date, end_date`.
- `get_bs_period_for_date(posting_date, company)` → start/end/BS year/month/name of the period containing the date, or nothing if BS payroll is not enabled for the company (Nepal HRMS Settings). Used by the Payroll Entry form (section 07).

#### 1.3.4 Two lookups: "by date" and "by month"

There are two ways the system turns BS into AD, and both must agree.

**A. By date (rdp, used by the BS Salary Slip class):** "which period contains AD date D for company C?"

1. Company-specific: any Nepal BS Period Month row whose parent has `company = C` and `start_date ≤ D ≤ end_date` (first found; no ordering).
2. Else global: same, parent company blank.
3. Else the plain calendar BS month of D.

**B. By month (ours, the BS calendar service):** "what are the AD dates of BS month M of BS year Y for company C?"

1. Company-specific: the Nepal BS Period Month row with `bs_year = Y`, `bs_month = M`, parent `company = C`; if several parents match, the most recently modified parent wins.
2. Else global (parent company blank), same rule.
3. Else the calendar range of (Y, M). The result records its `source` ("Nepal BS Period" or "Nepali calendar").

Why B exists: screens used to compute a month's dates in different ways — a report took the calendar's start date and then searched Nepal BS Period by that date (so a month whose start HR had moved was missed), the deposit report guessed "BS months start around the 16th", a Payroll Entry trusted whatever posting date was typed. They disagreed, and a payroll posted on the wrong day silently became the next month's payroll. Lookup B goes **by the month itself**, so a moved border is honoured. Because both A and B consult company → global → calendar in the same order, a payroll and its slips cover the same days.

**Edge case (gap):** if a company's Shrawan 2083 is moved to start 20 Jul and nothing else is changed, then 17–19 Jul are covered by no company row. Lookup B for "Shrawan 2083" returns 20 Jul–16 Aug. Lookup A for 18 Jul finds no company row, no global row, and falls back to the **calendar** Shrawan (17 Jul–16 Aug). HR must also move Ashadh 2083's end (in the previous year's record) to 19 Jul. The system does not warn.

#### 1.3.5 BS calendar service (ours) — functions and endpoints

| Function | Rule | Example |
|---|---|---|
| BS year of (fiscal year, month) | Read the Fiscal Year's `year_start_date`, convert to BS → opening BS year. Months 4–12 → opening year; months 1–3 → opening year + 1. Unknown fiscal year → "Fiscal Year {0} not found." | FY 83/84 (starts 2026-07-17 = 1 Shrawan 2083): Shrawan → 2083, Chaitra → 2083, Baisakh → 2084, Ashadh → 2084. |
| Fiscal year of (AD date) | The non-disabled Fiscal Year with `year_start_date ≤ date ≤ year_end_date`, else none. | 2026-10-09 → `83/84`. |
| Month period (company, BS year, month) | Lookup B above. Returns BS year, month, label `"<Month> <Year>"`, AD start, AD end, source. | (NGI, 2083, 7) → Kartik 2083, 2026-10-18 – 2026-11-16, "Nepali calendar". |
| Month of date (company, AD date) | Lookup A above. | (NGI, 2026-08-16) → Shrawan 2083. |
| Last closed month (company, on date = today) | The running month of `on date` (by lookup A), then the month containing the day before its start. Reason: salary is paid after a month ends, taxes the month after. | On 2026-10-09 (Ashwin running) → Bhadra 2083. On 2026-07-20 (Shrawan 2083 running) → Ashadh 2083. |
| **Endpoint** `get_month(fiscal_year, bs_month, company)` | For forms and report filters. Returns the month period plus `start_date`/`end_date` as strings and `start_miti`/`end_miti` as BS strings. | (83/84, "06 - Ashwin", NGI) → 2026-09-17 / 2026-10-17, mitis 2083-06-01 / 2083-06-31. |
| **Endpoint** `get_default_month(company)` | The last closed month as `{fiscal_year, bs_year, bs_month (option label), label}`. Used as the default month of BS reports and the Payroll Entry. | On 2026-10-09 → `{83/84, 2083, "05 - Bhadra", "Bhadra 2083"}`. |

Who consumes it: Payroll Entry month selection (section 07), Monthly Attendance BS / salary statement / tax & SSF deposit reports (section 09), shift roster (section 03).

#### 1.3.6 BS (miti) dates on HR forms (ours)

Why: HR, staff and the salary sheet all speak BS ("leave from 12 Asoj", "Bhadra's salary"), but the stock forms showed only AD dates, so every reader converted in their head.

**Custom fields created (one Data field beside each AD date):**

| Doctype | AD field | Miti field | Label | Read-only | Picker bound |
|---|---|---|---|---|---|
| Employee | `date_of_birth` | `custom_birth_miti` | Date of Birth (BS) | No | Yes |
| Employee | `date_of_joining` | `custom_joining_miti` | Date of Joining (BS) | No | Yes |
| Employee | `relieving_date` | `custom_relieving_miti` | Relieving Date (BS) | No | Yes |
| Leave Application | `from_date` | `custom_from_miti` | From Date (BS) | No | Yes |
| Leave Application | `to_date` | `custom_to_miti` | To Date (BS) | No | Yes |
| Leave Application | `posting_date` | `custom_posting_miti` | Posting Date (BS) | No | Yes |
| Payroll Entry | `posting_date` | `custom_posting_miti` | Posting Date (BS) | No | Yes |
| Payroll Entry | `start_date` | `custom_start_miti` | Start Date (BS) | No | Yes |
| Payroll Entry | `end_date` | `custom_end_miti` | End Date (BS) | No | Yes |
| Salary Slip | `posting_date` | `custom_posting_miti` | Posting Date (BS) | **Yes** | No |
| Salary Slip | `start_date` | `custom_start_miti` | Start Date (BS) | **Yes** | No |
| Salary Slip | `end_date` | `custom_end_miti` | End Date (BS) | **Yes** | No |
| Salary Slip | — | `custom_bs_month` | Salary Month (BS) | **Yes** | No |

Every miti field: placed immediately after its AD field, `no_copy`, description "YYYY-MM-DD (BS). Kept in step with the AD date." `custom_bs_month` is placed after `custom_posting_miti`, shown in list view and as a standard filter.

**Desk picker (rdp mechanism):** a `Bs Conversion` record per doctype (Employee, Leave Application, Payroll Entry) lists rows of (AD field, BS field, BS label, enabled = 1). rdp's global desk script reads these and attaches a Nepali date picker to the BS field and keeps the pair in step both ways on the form (typing a BS date fills the AD date and vice versa) — the same mechanism Journal Entry and Payment Entry use. Salary Slip is excluded because its dates are derived, never typed.

**Server rule — `validate` on Employee, Leave Application, Payroll Entry, Salary Slip:**

1. For each (AD field, miti field) pair of the doctype: miti = BS of the AD date as `YYYY-MM-DD`, or blank if the AD date is blank **or outside the converter's range** (placeholder birth dates such as 1900-01-01 exist in real data; such a date simply has no miti and must not cost the document its other mitis).
2. For a Salary Slip with an `end_date`: `custom_bs_month` = `"<BS month name> <BS year>"` of the **end date** (the month a slip pays is the month its period ends in; BS periods may be moved per company but always end inside their month). Example: end date 2026-09-16 → "Bhadra 2083".
3. **AD is authoritative**: a typed miti that disagrees with the AD date is overwritten.
4. The hook **never blocks a save**: any error is logged ("BS date mirror failed: <doctype>", with the document name) and the save continues.

This means documents made by Payroll Entry, bulk tools, imports and the API also carry mitis, not only desk-typed ones.

Install-time extras done by the same setup (details in sections 07/09): existing documents are back-filled; "Salary Slip BS" becomes Salary Slip's default print format; an Email Template "Salary Slip (BS)" is created (subject "Salary Slip — {{ custom_bs_month }} · {{ company }}") and set on Payroll Settings only if Payroll Settings has none.

Nothing in pay reads the miti fields; they are for display, printing and email.

---

### 1.4 Fiscal year

#### 1.4.1 Shape

Stock ERPNext **Fiscal Year**, used with BS semantics:

| Property | Value |
|---|---|
| Name (`year`) | Short BS form `"YY/YY"`: `83/84` = Shrawan 2083 → Ashadh 2084 |
| `year_start_date` | AD date of 1 Shrawan (mid-July). 83/84 → 2026-07-17 |
| `year_end_date` | AD date of the last day of Ashadh. 83/84 → 2027-07-16 |
| Companies table | **All seven companies** on every year |
| Existing on the working site | 80/81, 81/82, 82/83 (2025-07-17 → 2026-07-16), 83/84 |
| Next needed | 84/85 = 2027-07-17 → 2028-07-16, before 17 Jul 2027 |

No custom fields are added to Fiscal Year.

#### 1.4.2 What reads the fiscal year in HR

| Reader | How | Consequence if the year is missing |
|---|---|---|
| Document naming (1.4.3) | Fiscal Year spanning the document date | **Every** Attendance, Leave Application, Leave Allocation, Payroll Entry, Salary Slip, Employee Advance insert throws "No fiscal year found for date …" |
| BS calendar service | `year_start_date` → opening BS year | Month lookups for that year fail ("Fiscal Year {0} not found.") |
| Holiday year switch (1.9.6) | Fiscal Year spanning today | Switch does nothing |
| Yearly HR setup (1.10) | Start/end dates for lists, periods, slab, assignments | Refuses: "Fiscal Year {0} does not exist — create it first." |
| Fiscal-year access filter (1.5) | Date ranges of the fiscal years granted to a user | — |

**Business rule:** the next Fiscal Year (with all seven company rows) must be created **before** 1 Shrawan, otherwise attendance auto-marking and every HR document dated in the new year stops on the first day.

#### 1.4.3 Fiscal-year-based naming of HR documents (ours, cross-cutting; full engine in section 09)

HR doctypes on the audited list get our autoname. Pattern with fiscal year: `<ABBR>-<PREFIX>-<FY>-<#####>`; without: `<ABBR>-<PREFIX>-<#####>`.

| Doctype | Prefix | Uses fiscal year | Example name |
|---|---|---|---|
| Employee | EMP | No | `NGI-EMP-00012` |
| Holiday List | Holiday | No | `NGI-Holiday-00003` |
| Shift Type | SHIFT | No | `NGK-SHIFT-00001` |
| Designation | DESIG | No | — |
| Salary Structure | SAL-STR | No | (onboarding sets its own name, 1.11) |
| Attendance | ATT | Yes | `NGI-ATT-83/84-00001` |
| Leave Application | LEAVE | Yes | `NGN-LEAVE-83/84-00007` |
| Leave Allocation | HR-LAL | Yes | |
| Payroll Entry | PAYR | Yes | |
| Salary Slip | SAL | Yes | |
| Employee Advance | EADV | Yes | |

Before insert, for these doctypes: if the document has no company abbreviation → "Company abbreviation is required for {doctype}…"; for fiscal-year doctypes the date is taken from the first non-empty of `posting_date`, `transaction_date`, `attendance_date`, `custom_created_on` (audit field) → if none, "Date field … is required"; if no Fiscal Year spans it → "No fiscal year found for date {date}…".

Audit fields stamped on audited doctypes (Employee and Holiday List included): `custom_created_by`, `custom_created_on` (on insert), `custom_modified_by` (every save). Stamped from the session user for desk/API saves; for background or bench runs only if `frappe.flags.audit_user` is set. (This is why yearly setup sets that flag — 1.10.)

---

### 1.5 Fiscal-year access control (as it affects HR)

Purpose: restrict a user to the transactions of chosen fiscal years, per doctype. Default is **allow everything**.

#### 1.5.1 Doctypes

**`Fiscal Year Access Control`** — not submittable; named by field `user` (one record per user); track changes on; permissions: System Manager only (full).

| Label | Fieldname | Type | Options | Mandatory | Default | Notes |
|---|---|---|---|---|---|---|
| User | `user` | Link | User | Yes | | Unique; in list view |
| Full Access (All Transaction Data) | `full_access` | Check | | | 0 | In list view. "When checked, this user can access all configured transaction doctypes across all fiscal years." |
| *Section "Fiscal Year Access"* | `access_section` | Section Break | | | | Shown only when `full_access` is unticked |
| Access Details | `access_details` | Table | User Fiscal Year Access | | | "Assign fiscal-year access per transaction doctype. If full access is checked in a row, the user can access all fiscal years for that doctype." |

**Child `User Fiscal Year Access`** (table):

| Label | Fieldname | Type | Options | Mandatory | Default | Notes |
|---|---|---|---|---|---|---|
| DocType | `doctype_name` | Link | DocType | Yes | | In list view |
| Fiscal Year | `fiscal_year` | Link | Fiscal Year | Mandatory and shown only when row `full_access` unticked | | In list view |
| Full Access (All Fiscal Years) | `full_access` | Check | | | 0 | In list view. "…grants access to all fiscal years for the selected DocType (Fiscal Year is then ignored)." |

On save or delete of an access record, a cache key for that user is cleared (harmless; the effective cache is per request, so changes take effect on the next request).

#### 1.5.2 Rule

For a doctype on the **filtered list** and a user who is neither Administrator nor holds System Manager:

1. No Fiscal Year Access Control record for the user → full access.
2. Record with `full_access` ticked → full access.
3. Otherwise build a map from the rows: a row with `full_access` → that doctype unrestricted (a later row cannot narrow it); a row with a fiscal year → that year's date range is added for the doctype.
4. Doctype absent from the map → **no access**: list views return nothing (condition `1=0`), opening a document is denied.
5. Doctype with ranges → list views show only documents whose **date field** falls in any granted range (ranges OR-ed); opening a document outside them is denied. A document with an empty date field is allowed.

Enforced three ways: `permission_query_conditions` (list/report SQL), `has_permission` (single document), and an override of the client `get_list` call (also used by the frappe-ui HR roster page and the HR mobile app; that override drops request keys `get_list` does not declare, e.g. `start`/`limit`, which previously caused HTTP 500s).

**HR doctypes on the filtered list and the date field that decides the year:**

| Doctype | Date field |
|---|---|
| Additional Salary | `from_date` |
| Appraisal | `start_date` |
| Attendance | `attendance_date` |
| Attendance Fix | `from_date` |
| Attendance Request | `from_date` |
| Employee Advance | `posting_date` |
| Employee Benefit Application | `date` |
| Employee Grievance, Employee Referral, Exit Interview | `date` |
| Expense Claim | `posting_date` |
| Full and Final Statement | `transaction_date` |
| Gratuity | `posting_date` |
| Leave Adjustment | `posting_date` |
| Leave Allocation | `from_date` |
| Leave Application | `posting_date` |
| Leave Encashment | `posting_date` |
| Leave Ledger Entry | `from_date` |
| Overtime Slip | `posting_date` |
| Payroll Entry | `posting_date` |
| Salary Slip | `posting_date` |
| Salary Structure Assignment | `from_date` |
| Salary Withholding | `posting_date` |
| Shift Assignment | `start_date` |
| Shift Request | `from_date` |
| Staffing Plan | `from_date` |
| Timesheet | `start_date` |

(Plus the accounting, stock, selling and buying transactions, out of scope here.) **Not filtered:** Employee, Holiday List, Holiday Bulk Update, Overtime Sheet, Shift Type, Salary Structure, all masters.

HR edge cases a re-implementer must reproduce or consciously fix:

- A user granted only 83/84 for Salary Structure Assignment cannot see an assignment dated 82/83 that is **still in force** in 83/84 (filtered by `from_date`). Same for Leave Allocation and Shift Assignment by their start dates.
- Leave Application is filtered by `posting_date`, not by the leave dates.

Unused code: a `validate` guard ("Document date (…) is outside your allowed fiscal year ranges.") and a list-filter helper exist but are **not registered** in hooks; only the three enforcement points above are live. An older per-User storage (custom fields on User) was migrated into Fiscal Year Access Control and its User fields deleted; a legacy fallback reader remains for sites not yet migrated.

---

### 1.6 Employee master

Stock Employee with our custom fields and validate hooks. **Pay is never on the Employee**: basic, initial basic, SSF flag and every allowance live on the Salary Structure Assignment (section 06). Someone who may edit employees does not see salaries unless they may open assignments.

Employee naming: `<ABBR>-EMP-#####` (e.g. `NGN-EMP-00044`); onboarding relies on this format (1.11.5).

#### 1.6.1 Custom fields on Employee (ours, current)

All created by install patches (none are fixtures). In form order:

| Label | Fieldname | Type | Placed after | Default | Visibility / other | Description shown | Read by |
|---|---|---|---|---|---|---|---|
| Nepal HRMS | `custom_nepal_hrms_section` | Section Break | `salary_mode` | | Collapsible | | Layout anchor |
| Overtime Eligible | `custom_ot_eligibility` | Check | `custom_nepal_hrms_section` | 0 | Editable (no fetch), standard filter | "Paid overtime (and overtime meals) for a holiday or Saturday worked, and for authorised overtime on a working day. Do not tick together with Replacement Leave." | Overtime Sheet rule (section 04), allowance engine "OT-eligible only" components (Meal, Overtime) (section 07), Work On Holiday and Yearly Leave reports, HR dashboard |
| Replacement Leave for Holiday Work | `custom_compensatory_leave` | Check | `custom_ot_eligibility` | 0 | Standard filter | "A holiday or Saturday worked earns a replacement (compensatory) leave day instead of overtime pay — officer and admin level. Do not tick together with Overtime Eligible." | Overtime Sheet rule and replacement leave grant (section 04), HR dashboard |
| Late Fine Exempt | `custom_late_fine_exempt` | Check | `custom_compensatory_leave` | 0 | | "Late time is still recorded, but not fined — NGI's managers" | Allowance engine: no Late Fine (and no "Late Arrival After" component) for this person (section 07) |
| Women's Tax Rebate | `custom_womens_tax_rebate` | Check | `custom_late_fine_exempt` | 0 | Shown only when `gender == 'Female'` | "Tick only if salary is her only income (no rent, business or investment income). Her tax is then reduced by the Women's Rebate (%) on the company's Income Tax Slab." | Income tax relief (section 06/07) |
| Date of Birth (BS) / Date of Joining (BS) / Relieving Date (BS) | `custom_birth_miti` / `custom_joining_miti` / `custom_relieving_miti` | Data | after each AD date | | `no_copy` | "YYYY-MM-DD (BS). Kept in step with the AD date." | Display only (1.3.6) |

Why the two holiday-work ticks: client policy 2.2 (as corrected 16 Sep 2026) and 2.5 — for a holiday or Saturday worked a person is **either** paid overtime (staff below officer level) **or** given a replacement-leave day (officer/admin level), never both. Until 13 Oct 2026 this was decided by an Employee Category (1.7) with `custom_ot_eligibility` fetched read-only from it; HR asked for the answer on the Employee itself. The answer is **current state, not dated**: each Overtime Sheet row stores the entitlement worked out when it was saved, so later tick changes do not alter past sheets.

Why Late Fine Exempt: NGI's sheet types the late rate as 0 for its managers (CEO, AGM, managers, assistant managers, company secretary). A decision about the person.

Why Women's Tax Rebate is a tick: Income Tax Act Schedule 1, 1(10) — a resident woman whose **only** income is salary gets a rebate. Gender alone does not decide it, only HR knows; unticked by default = no rebate. The percentage lives on the Income Tax Slab (`custom_women_rebate_percent`, section 06).

**Site-only fields (no install code creates them; a re-implementer must create them):**

| Label | Fieldname | Type | Read by |
|---|---|---|---|
| PAN | `custom_pan` | Data | BS payslip print ("PAN": `custom_pan`, else stock `pan_number`, else "—"); Salary Tax & SSF Deposit report (same fallback) |
| SSF ID No. | `custom_ssf_id_no` | Data | BS payslip print ("SSF No."); Salary Tax & SSF Deposit report |

Other custom fields present on the live Employee (citizenship fields, signature image, document user, cost-centre manager, abbreviation, audit fields) belong to other features (document generator, approvals, audit) and are not part of HR/payroll. Unclear from the code: their exact definitions (site data).

**Property change on a stock field:**

| Field | Change | Why |
|---|---|---|
| `attendance_device_id` | Property Setter `unique = 0`; the database unique index is dropped and replaced by a plain index | Each company runs its own biometric device and every device numbers users from 1, so the same number legitimately repeats across companies. Uniqueness is enforced **per company** by the validate hook below. |

**Removed Employee fields (do not build):** the per-person allowance fields (Dearness, Other, Fuel, Fixed, Maintenance amounts; HRA / Gas / Education ticks), Initial Basic, SSF Applicable, the "Payroll Inputs" section, the "Attendance Allowances" / "Allowance Exceptions" table (child doctype Employee Attendance Allowance) — all moved to the Salary Structure Assignment (section 06); `custom_allowance_category` (Allowance Category retired); `custom_employee_category` (1.7). Old database columns may remain, unread.

#### 1.6.2 Employee validate — order of rules

On every Employee save, after the stock controller's own validate, these run in this order:

1. **Audit / company guards (cross-cutting):** company field locked after naming; linked records must belong to the employee's company.
2. **Attendance Device ID unique within company.** Trim the ID; if blank or no company, skip. If another Employee (different name) in the **same company** has the same ID → block. Title "Duplicate Attendance Device ID"; message "Attendance Device ID **{id}** is already used by {employee_name} ({employee id}) in company **{company}**. It must be unique within a company so biometric punches map to the right person." Why: punches are matched by the pair (device ID, company); within one company an ambiguous ID would silently attribute punches (and pay) to whichever employee came first. Status (Active/Left) is not considered.
3. **Women's rebate only for women.** If `custom_womens_tax_rebate` is ticked and gender ≠ "Female" → block: "Women's Tax Rebate is only for female employees. {name} is recorded as {gender or 'no gender'}." (Changing a ticked woman's gender also blocks.)
4. **Overtime or replacement leave, not both.** If both ticks are set → block, title "Overtime or replacement leave", message "Tick either Overtime Eligible or Replacement Leave for Holiday Work, not both". **Neither** ticked is allowed by the form, but then holiday work for that person is refused on the Overtime Sheet (section 04) and the HR dashboard counts it as a setup gap.
5. **BS mitis** written from AD dates (1.3.6). Never blocks.
6. Wildcard numbering engine (cross-cutting, section 09).

#### 1.6.3 Stock Employee fields our logic depends on

| Field | How we use it | Read by |
|---|---|---|
| `company` | Scope of everything; part of device-ID uniqueness | All |
| `status` | Only Active employees are rolled into a new year, assigned leave policies, switched to new holiday lists, matched in onboarding, counted on the dashboard | 1.9.6, 1.10, 1.11, 09 |
| `holiday_list` | **Blank for most people** (they inherit the company default). Set only for women (their Women list) or someone on a different roster | 1.9.3 |
| `default_shift` | Fallback shift when no Shift Assignment covers the date | Section 03 |
| `department` | → payroll section → journal account | 1.2.3, section 07 |
| `employment_type` | Value starting with "probation" (case-insensitive) selects the Probation leave policy | 1.10 |
| `gender` | Maternity (female only) / Paternity (male only) gate (section 05); women's rebate gate | 05, 06 |
| `date_of_joining`, `relieving_date` | Payroll inclusion (stock), leave pro-rating, BS mitis | 05, 07 |
| `attendance_device_id` | The only link from a biometric punch to a person | Section 02 |
| `payroll_cost_center` | Stock HRMS cost centre on slip and journal | 07 |
| `leave_approver`, `shift_request_approver` | Stock approvals | 05, 03 |
| `date_of_birth` | BS miti; dashboard birthdays | 09 |

#### 1.6.4 Employee setup gaps (HR dashboard checklist)

The HR dashboard (section 09) counts **active** employees per selected company with:

| Gap | Condition | Consequence text shown |
|---|---|---|
| Attendance Device ID | blank | "No punch reaches this person" |
| Default Shift | blank | "Lateness cannot be measured" |
| Overtime Eligible / Replacement Leave | both unticked | "Holiday work earns neither overtime nor leave" |
| Payroll Cost Center | blank | "Journal cannot split by cost centre" |
| Joining date = birth date | `date_of_joining = date_of_birth` | "Service years and bonus come out wrong" (an import once copied the birth date into both) |
| Salary Structure Assignment | no submitted assignment with `from_date ≤ today` | "Left out of every payroll run" |

Only non-zero gaps are shown.

#### 1.6.5 New-joiner checklist (business procedure)

1. Create the Employee: company, name, gender, date of joining, department (of the person's own company), designation, PAN, SSF ID No., email.
2. Tick Overtime Eligible **or** Replacement Leave for Holiday Work; tick Late Fine Exempt if applicable; for a woman whose only income is salary, Women's Tax Rebate.
3. Default Shift, or a Shift Assignment from the joining date (section 03).
4. Attendance Device ID after enrolling on the device.
5. For a woman: Holiday List = her company's Women list for the current year.
6. Leave Approver and Shift Request Approver.
7. Create and submit the Salary Structure Assignment (section 06).
8. Leave is credited automatically at each BS month end (section 05); a leave policy assignment is needed (yearly setup gives one to every active employee at year start; a mid-year joiner needs one made by HR — section 05).

Bulk edits (e.g. ticking Overtime Eligible for a department) are done with the stock list-view **Edit** action; each save runs the validate rules above, so a person who already has the other tick fails individually.

---

### 1.7 Employee Category and Employee Category Tool — retired (do not build)

History, for completeness: an **Employee Category** doctype (two records: "Operation" → overtime eligible, "Officer & Admin" → compensatory leave, each with `ot_eligible` and `compensatory_leave` ticks), an Employee link `custom_employee_category` from which `custom_ot_eligibility` was fetched, a single doctype **Employee Category Tool** for bulk-assigning the category, and a hidden `employee_category` column on Overtime Sheet Employee.

On 13 Oct 2026:

1. Overtime vs replacement leave moved to the two Employee ticks (1.6.1). Each employee's answer was copied from their category (`custom_ot_eligibility = category.ot_eligible`, `custom_compensatory_leave = category.compensatory_leave`) so nobody's pay or leave changed.
2. HR asked for the category to go. The Employee field definition was deleted **first** (deleting a doctype while a Link points to it makes the Employee form fail to open with "referring to non-existing doctype"), then both doctypes and their tables. Old column values remain unread.

A re-implementation needs only the two ticks. Yearly setup does not ask for categories.

---

### 1.8 Roles and permissions in this area

No custom HR roles exist. Stock roles are used:

| Role | Rights in this area |
|---|---|
| System Manager | Everything; **bypasses the fiscal-year access filter**; sole editor of Fiscal Year Access Control; full on Nepal BS Period; full on Holiday Bulk Update |
| HR Manager | Holiday Bulk Update create/read/write/delete/print/email/share (and the Apply button); Nepal BS Period create/read/write (no delete); HR dashboard and menu; attendance correction and closure tools (sections 02/03) |
| HR User | Holiday Bulk Update read-only; HR dashboard and menu |
| Administrator | As System Manager |

Server endpoints for the HR dashboard and menu refuse anyone outside {HR Manager, HR User, System Manager}. The HR menu hides any entry the user lacks read (or, for "New …" entries, create) permission on, and any report that is disabled or not permitted. Approvals (Dynamic Approval) are section 09.

---

### 1.9 Holiday lists

#### 1.9.1 Model: two lists per company per fiscal year

| List title (`holiday_list_name`) | Contents | Who follows it | Where set |
|---|---|---|---|
| `<ABBR> <FY>` e.g. `NGI 83/84` | Every Saturday (weekly off) + the common festivals the company gives | Everyone | Company → Default Holiday List (Employee field left blank) |
| `<ABBR> Women <FY>` e.g. `NGI Women 83/84` | The common list **plus** women-only days (Haritalika Teej; International Women's Day) | Female employees | Employee → Holiday List |

Seven companies × two = fourteen lists per fiscal year. Each list's From/To dates = the fiscal year's start/end. Weekly off is **Saturday** for every company (not a policy dial).

Why two lists: client policy 2.4 — Teej is an extra holiday for women only, and there are no optional holidays. HRMS 15.x gives an employee exactly **one** holiday list (own, else company default; there is no Holiday List Assignment doctype in this version), and a Holiday row has no gender. A second list per company is therefore the only zero-patch way to give women an extra day. Policy 2.1: each company may keep a different calendar, so lists are per company, not shared. A new female employee must be given the Women list at joining; if forgotten she simply follows the common list (no error, no Teej).

Holiday List naming: `<ABBR>-Holiday-#####` (needs the company). The **title** `holiday_list_name` is what all our lookups use; renaming a list's title breaks the year switch and makes yearly setup create a duplicate.

**Rule for Shift Types:** leave the stock Shift Type → Holiday List **blank**. Stock auto-attendance uses the Shift Type's list *before* the employee's own, so a filled one would make a woman Absent on Teej while her salary slip calls it a holiday.

#### 1.9.2 Custom fields

**Holiday List (parent):**

| Label | Fieldname | Type | Options | Mandatory | Other | Read by |
|---|---|---|---|---|---|---|
| Company | `custom_company` | Link | Company | **Yes** | Standard filter. Only a label of ownership — choosing it does **not** make the list the company default. | Naming (abbr), Holiday Bulk Update ordering, yearly setup |

**Holiday (child row):**

| Label | Fieldname | Type | Placed after | Default | Other | Read by |
|---|---|---|---|---|---|---|
| Special Holiday | `custom_special_holiday` | Check | `weekly_off` | 0 | In list view (1 column). "Dashain, Tihar: everyone who works this day gets the Special Holiday Allowance" | Special Holiday Allowance (flat amount per special day worked, default 200, on top of overtime / replacement leave) — section 04 |

Stock Holiday List behaviour we rely on (unchanged): fields Holiday List Name, From Date, To Date, Total Holidays (read-only count), Weekly Off, Country/Subdivision, Holidays table (date, Weekly Off, description), Color; buttons "Add to Holidays" (weekly offs in range), "Get Local Holidays" (library list — do not trust: it lacks Teej and estimates Eid), "Clear Table". Save refuses To before From, a holiday outside From/To, and a duplicate date.

#### 1.9.3 Holiday resolution rule (one rule everywhere)

For an employee on a date: **effective list = Employee.holiday_list if set, else Company.default_holiday_list of the employee's company, else none (no holidays).** A date is a holiday if it is **any** row of that list (weekly offs included).

Stock HRMS resolves this way for salary-slip working days, leave day counting and auto-attendance absent marking. Our code must too. Gotcha that bit us: code that read `Employee.holiday_list` directly saw a blank for most people and concluded they had no holidays, turning every Saturday and festival into a working day in reports. So we have a roster-level resolver: given a list of employees (with `name`, `holiday_list`, `company`), fetch all needed company defaults in **one** query and return `{employee: effective list or none}`. All reports, the daily breakdown and the allowance engine use it (or the stock per-employee function).

#### 1.9.4 Editing a Holiday List directly: worked-on-holiday resync (ours)

**Trigger:** Holiday List `on_update`.

Why: `Attendance.custom_worked_on_holiday` (section 02) is written when the Attendance is saved and records whether the date was a holiday **then**. A festival added (or removed) on the list afterwards left every row on that date describing the wrong kind of day, so holiday tea/meal rules, holiday OT and the Work On Holiday report missed the people who came in.

Rule:

1. Compare the set of holiday dates before the save with after the save; take the dates that were **added or removed**, keeping only those ≤ today.
2. If none, stop.
3. Employees this list applies to: those whose own `holiday_list` is this list, plus employees of any company whose default is this list **and** whose own `holiday_list` is blank. (Any status.)
4. For their non-cancelled Attendance rows on the changed dates: set `custom_worked_on_holiday` = 1 if the date is now on the list, else 0 — only where it differs. Written directly, without bumping `modified`.

It only flips the flag: status, absences and paid slips are untouched (a submitted salary slip is what was paid).

#### 1.9.5 Holiday Bulk Update (ours)

Why: fourteen lists. A holiday the government announces mid-year, or a festival date the client corrects, otherwise has to be typed into every list by hand; the list that gets missed is discovered at payroll, when everyone on it is Absent on a day the rest of the group had off.

**Doctype `Holiday Bulk Update`** — not submittable; naming by series `HBU-.YYYY.-` (AD year, e.g. `HBU-2026-00004`); track changes on; module Avinash Group App.

| Label | Fieldname | Type | Options | Mandatory | Default | Read-only | Depends on | Description |
|---|---|---|---|---|---|---|---|---|
| Series | `naming_series` | Select | `HBU-.YYYY.-` | Yes | `HBU-.YYYY.-` | | | |
| Holiday Date | `holiday_date` | Date | | Yes | | | | |
| Holiday | `description` | Data | | Yes | | | | "Name shown on the holiday, e.g. Haritalika Teej" |
| Special Holiday | `special_holiday` | Check | | | 0 | | | "Dashain, Tihar: everyone who works this day gets the Special Holiday Allowance on top of overtime" |
| (column break) | | | | | | | | |
| All Holiday Lists | `all_holiday_lists` | Check | | | **1** | | | "Untick to choose the lists below" |
| Holiday Lists | `holiday_lists` | Table MultiSelect | Holiday Bulk Update List | when `all_holiday_lists` unticked | | | shown when `all_holiday_lists` unticked | |
| *Section "Last Run"* | | | | | | | | |
| Last Applied On | `last_applied_on` | Datetime | | | | Yes | | |
| Result | `result` | Small Text | | | | Yes | | |

**Child `Holiday Bulk Update List`** (table): one field — Holiday List `holiday_list`, Link → Holiday List, mandatory, in list view.

**Permissions:** HR Manager and System Manager: create, read, write, delete, print, email, share. HR User: read.

**Validate:** if All Holiday Lists is unticked and no list is chosen → "Choose the Holiday Lists, or tick All Holiday Lists".

**UI:** on a saved document (not on a new one) a primary button **Apply**. Click → confirm "Add {Holiday} ({date}) to {all holiday lists | N list(s)}?" → server call (freeze "Updating Holiday Lists...") → message box titled "Holiday Lists Updated", green if anything changed else orange, with sections:

- **Updated (n)** — one line per changed list, e.g. `NGI 83/84: now 69 holidays` or `NGI 83/84: marked Special Holiday`.
- **Skipped (n)** — one line per skipped list with the reason.
- **Marked worked on holiday (n)** — employee IDs.
- **Absent removed, it was a holiday (n)** — employee IDs.
- **Not changed: salary already submitted (n)** — employee IDs.
- **Overtime Sheets made as a working day, amend them** — Overtime Sheet names.
- "Nothing to do" if the message is empty.

The form then reloads. Apply may be pressed again; every step is idempotent.

**Server flow of Apply:**

1. **Lists to touch:** all Holiday Lists if All Holiday Lists is ticked, else the chosen ones; processed in order of company, then title.
2. For each list:
   - If the date is outside the list's From/To → skip: `"<title>: outside <from> — <to>"` (a list for another fiscal year).
   - If the date already has a row on the list:
     - If Special Holiday is ticked and any such row is not yet special → tick `custom_special_holiday` on them, save the list, report `"<title>: marked Special Holiday"`. (Dashain and Tihar are normally on the lists long before HR marks them special.)
     - Otherwise skip: `"<title>: already has this date"`.
   - Else append a row (date, description = Holiday, `custom_special_holiday` = Special Holiday), save the list (stock validation applies; the list's `on_update` resync 1.9.4 runs), report `"<title>: now <n> holidays"`.
3. **Lists now carrying the date:** among the chosen lists (or all lists), those that have a Holiday row on the date — whether added now or earlier.
4. **Past-date follow-up** (below) on those lists.
5. Write `last_applied_on` = now and `result` = `"Added <date>: <x> list(s) changed, <y> skipped"`, plus, if any attendance changed, `"; attendance: <a> marked worked on holiday, <b> Absent cleared, <c> skipped (paid)"`. Both written without bumping `modified`. Commit.

Deliberately narrow: it **only adds**. Removing a holiday is done on the Holiday List itself, where the row can be seen in context (and 1.9.4 then resyncs the flags; re-marking status for a removed holiday is Attendance Fix's job, section 02). It never creates or deletes a Holiday List and never touches weekly-off rows. (A server-side "Remove Holiday" path and a removal picker exist in code but nothing calls them — dead code.)

**Past-date follow-up ("holiday backdate"):**

Why: for a past date ("the government declared last Friday a holiday") the attendance already marked still describes a working day: people who came in lack the worked-on-holiday flag, people who stayed home are still Absent (payroll ignores an Absent on a holiday unless Payroll Settings' "consider marked attendance on holidays" is on, but it reads as an absence everywhere, and Attendance Fix will not touch it because it skips holidays).

Rule, given the date and the lists now carrying it:

1. If the date is after today, or there are no lists → nothing.
2. **Employees on the lists:** every employee (any status — a past date can carry attendance of someone who has left) whose effective list (own, else company default) is one of them.
3. **Paid:** employees with a **submitted regular** (non-payout) Salary Slip whose start ≤ date ≤ end. Reported as "paid_skipped" and not touched; HR decides whether to cancel and redo the slip. The holiday itself is still added (a company-wide list cannot wait on one person's payroll).
4. For each non-cancelled Attendance row on the date of an unpaid employee **not tied to a Leave Application** (leave rows are left alone; the sandwich rule already counts holidays inside leave):
   - Status Present, Half Day or Work From Home and flag unticked → set `custom_worked_on_holiday` = 1 (direct write, no `modified` bump). Half a day worked on a holiday is still holiday work.
   - Status Absent **and** the employee has **no** Employee Checkin on that date → cancel (if submitted) and delete the Attendance row: it was never an absence.
5. List submitted Overtime Sheets with that `work_date` — they were written as working-day overtime; they are **listed, not rewritten** (a submitted authorisation is HR's to amend).

**Worked example:** on 3 Dec 2026 HR adds "Special Government Holiday" for 28 Nov 2026 to all lists. NGI 83/84, NGI Women 83/84, … (all 83/84 lists) get the row; the 82/83 lists are skipped "outside 2025-07-17 — 2026-07-16". At NGI, employee A was Present on 28 Nov → flag ticked; employee B was Absent with no punches → row deleted; employee C was Absent but has a punch at 09:14 → left Absent (Attendance Fix will rebuild from the punch); employee D was On Leave via a Leave Application → untouched. Mangsir has not been paid yet, so nobody is "paid_skipped". Result: "Added 2026-11-28: 14 list(s) changed, 7 skipped; attendance: 1 marked worked on holiday, 1 Absent cleared, 0 skipped (paid)".

#### 1.9.6 Holiday year switch (daily job, ours)

Why: one list per person, not per year. On 1 Shrawan 2084 every company and every woman would still point at the 83/84 lists, which ended the day before — no Saturday and no festival would be a holiday for anyone, attendance would mark those days Absent, and nothing would say why. The switch cannot be made early: moving the pointer before the year ends takes away the rest of the old year's holidays.

**Trigger:** scheduler `daily_long` (the long queue, once a day).

Rule, for `on_date` = today:

1. Find the Fiscal Year spanning today; if none, do nothing.
2. **Companies:** for each company, if its `default_holiday_list` **covers today** (From ≤ today ≤ To), leave it. Otherwise (including blank) look up the list titled `"<ABBR> <FY>"`; if found, set it as the company default and record the abbreviation.
3. **Employees:** for each **Active** employee whose own `holiday_list` is set and does **not** cover today: if the current list's title contains "Women", target `"<ABBR> Women <FY>"`, else `"<ABBR> <FY>"`; if found, set it (no `modified` bump).
4. Any target title not found is collected; if any, log one error "Holiday lists missing for the new fiscal year": "No list titled … for <FY>. Everyone still on last year's list has no holidays until it exists — run the yearly setup for this fiscal year."
5. Commit. Returns `{companies: [...abbrs], employees: n, missing: [...]}`.

It **only repoints**: never creates a list, and leaves alone any list that still covers today, including one chosen by hand.

**Worked example:** on 16 Jul 2027 (31 Ashadh 2084, still FY 83/84) nothing switches. On 17 Jul 2027 (FY 84/85): NGI's default `NGI 83/84` no longer covers the day → set to `NGI 84/85`; a woman on `NGI Women 83/84` → `NGI Women 84/85`; a man has a blank own list → untouched (he follows the company default). If `NGK 84/85` was never built, NGK keeps the old default and the error is logged.

Edge cases: a company with a blank default is treated as "doesn't cover" and gets one if a matching title exists (or is logged missing every day — e.g. GLMI/GEPL/SGU while they have no lists). Left employees keep old lists.

---

### 1.10 Yearly HR setup (one call per fiscal year)

Why: a year cannot start until a holiday list, a leave period, a payroll period, an income tax slab and a leave policy assignment exist for every company; miss one and the failure comes much later, as a person silently missing from a payroll run or a leave balance stuck at zero. So one callable puts the year in place and is **safe to run again** — everything is created only if absent.

**Trigger:** run by an administrator from the server, with argument fiscal year (e.g. `83/84`), optional list of companies (default all), `assign_leave` (default yes), `roll_pay` (default yes). No desk button.

#### 1.10.1 Pre-checks (refuse before creating anything)

1. Fiscal Year must exist → else "Fiscal Year {0} does not exist — create it first."
2. **Tax table** must exist for the year: either the year is in the code table of tax slabs (section 06) — in which case the women's rebate percent for the year must also be in the code table, else "The {FY} tax rates are entered but not the women's rebate. Add … (0 if it was abolished)." — or every company has a submitted, enabled Income Tax Slab with `effective_from` = the year's start date. Otherwise: "No income tax rates for {FY}. Enter them first — … or submit an Income Tax Slab effective {start} for: {companies}. Last year's rates are never copied."
3. Set the audit-user flag to the current user (run from the server there is no request, so no `custom_created_on` would be stamped, and Leave Allocation would have no date for the fiscal-year naming rule → every allocation refused).
4. **Leave types** re-asserted (the group's leave types and their behaviour flags, re-created/overwritten — section 05).
5. **Standing setup** must exist — collected for all companies and raised **as one list** ("Enter these before setting up {FY}:" followed by bullets):
   - per company: at least one Shift Type with `custom_company` = the company → "{ABBR}: no Shift Type. Enter the hours this company works, with its punch windows."
   - per company: a **submitted** Leave Policy titled `"<ABBR> Regular <FY>"` and one titled `"<ABBR> Probation <FY>"` → "{ABBR}: no submitted Leave Policy titled "…" — it carries the year's entitlement".

   Why refuse rather than default: the code once held guessed shifts (four companies got a 9-to-5 nobody had confirmed), leave entitlements submitted from a table in code, and festival dates retyped into code each year. "A wrong shift or entitlement is worse than a missing one — it looks deliberate, and it surfaces in somebody's pay."

#### 1.10.2 What it creates

Group-wide: Nepal HRMS Settings → `process_payroll_in_nepali_month` = 1 if not already ("every salary run covers one BS month").

Per company, in this order:

| Step | Rule | Name / title |
|---|---|---|
| Common holiday list | If no Holiday List titled `"<ABBR> <FY>"` exists: create with From/To = FY start/end, weekly off Saturday, `custom_company`, and all Saturdays generated (stock weekly-off generator). | `<ABBR> <FY>` |
| Women's holiday list | Same, titled `"<ABBR> Women <FY>"`. | `<ABBR> Women <FY>` |
| Warning | If either list was newly created: "{ABBR}: holiday lists for {FY} have Saturdays only. Enter the year's festivals with Holiday Bulk Update before the first one falls — Teej on the Women list alone (policy 2.4)." Festivals are never seeded (four of five move with the moon). | |
| Company defaults | Only fields that are **blank**: `default_holiday_list` = the common list; `default_payroll_payable_account` = the company's non-group account **named** "Salary Payable"; `default_employee_advance_account` = account named "Staff Advance". Missing accounts reported, not created. Matched by **name, not code**: codes differ by company (e.g. one company's 347201 is Salary Payable while its 347301 is a payable to a group company). | |
| Leave Period | If none for the company starting on FY start: create (FY start → FY end, active). | stock naming |
| Leave policies | Read the two submitted policies (entitlements are the client's, e.g. Home Leave 33 days, Karnali 20; probation 12). Never written. | |
| Payroll Period | If none for the company starting on FY start: create (FY start → end). | `<FY> - <ABBR>` e.g. `83/84 - NGI` |
| Income Tax Slab | If a submitted slab for the company with `effective_from` = FY start exists, use it. Else create and **submit** one from the code tax table: currency = company currency or NPR, allow tax exemption = 1, standard exemption = 0, women's rebate % from the code table, slab rows (from, to, percent, condition). Next year's rates are always a new slab, never an edit. | `Nepal <FY> - <ABBR>` |
| Salary rollover | If `roll_pay`: every active employee gets a new Salary Structure Assignment from FY start pointing at the new year's slab (HRMS reads the slab from the assignment and would otherwise tax the new year at last year's rates). Refuses if the company has no slab effective on/after FY start. Detail in section 08. | |
| Leave policy assignment | If `assign_leave`: for each **Active** employee of the company (below). | |

**Leave policy assignment rule:**

- If the employee already has a submitted assignment for this leave period: if it shows **no leaves allocated** (its allocations were deleted, which resets it) → re-grant its allocation; else nothing. (Skipping such assignments once left 100 NGI staff with a policy and no leave, 5 Oct 2026.)
- Else: policy = Probation if `employment_type` starts with "probation" (case-insensitive), else Regular. Create and submit a Leave Policy Assignment: based on Leave Period, the period, the company. The allocation starts at zero and grows each BS month (section 05).
- Each employee runs inside its own savepoint; a failure is rolled back for that person only and reported (first 120 characters of the error).

Returns a per-company report (`holiday_list`, `womens_holiday_list`, `company_defaults` {set, missing_accounts}, `leave_period`, `leave_policies`, `payroll_period`, `income_tax_slab`, `salary_rolled` {created, already, no_salary}, `leave_assigned` {assigned, failed}) plus warnings, printed. Commits at the end.

**What it deliberately does not do:** invent shifts or entitlements; put festivals on holiday lists; build a first salary structure or anyone's first pay (that is onboarding, 1.11); change anyone's pay (a raise is a Salary Revision, section 06); switch people onto the new lists (the daily year switch does that on the first day, 1.9.6). Overtime vs replacement leave is not year setup (two ticks on the Employee, carried year to year).

**Worked example (84/85):** create Fiscal Year 84/85 (2027-07-17 → 2028-07-16) with all seven companies. Run setup → refused "No income tax rates for 84/85…" until the Finance Act 2084 rates are entered. Enter them, submit `NGI Regular 84/85` / `NGI Probation 84/85` (and the other companies'), ensure each company has a Shift Type, run again → per company: `NGI 84/85` and `NGI Women 84/85` (Saturdays only, warning printed), Leave Period 2027-07-17 → 2028-07-16, Payroll Period `84/85 - NGI`, slab `Nepal 84/85 - NGI`, new assignments from 2027-07-17, leave policy assignments. A second run creates nothing. On 17 Jul 2027 the daily switch moves everyone to the 84/85 lists. HR enters the festivals with Holiday Bulk Update.

---

### 1.11 Onboarding a company's payroll from its Excel salary sheet

Why: every company already runs payroll in Excel; the sheet is the only record of who gets which allowance, at what rate, and who is in SSF. Onboarding means reading the sheet, not retyping it. Run once per company by an administrator from the server (`onboard(key, path)` = set up company + import sheet + commit). Safe to run again. Hard-wired to fiscal year **83/84** and to the column layout of each company's **Falgun 2082** sheet.

#### 1.11.1 Company profiles

Two pay models:

- **Initial-basic (NGI, NGN):** Basic Salary; HRA as a % of a separate Initial Basic; flat Gas and Education allowances for those flagged; dearness and other allowances per person; tea at the company rate ("OLD" staff), 40/day for "NEW" staff, or none; SSF 20 % added and 31 % deducted.
- **Grade-scale (NGG, NGK):** government scale — Basic + increments + grade is the salary scale; SSF on that; fixed allowance, dearness, other allowance, fuel (and NGK maintenance) per person. No HRA, gas or education; no employee codes on the sheet (names only).

| Key | Model | Sheet tab | First data row | Match by | Columns (sheet field → column letter) | Company rates |
|---|---|---|---|---|---|---|
| NGI | Initial-basic | `Falgun salary` | 5 | code | code B, name C, department D, designation F, attendance I, initial_basic M, basic N, hra U, dearness V, other W, fuel X, gas Y, edu Z, tea AE, ssf AJ | HRA 25 %, gas 1,690, education 2,780, tea old 235/day, tea new 40/day, meal 75 |
| NGN | Initial-basic | `Falgun salary` | 5 | code | code B, name C, department D, designation E, attendance H, initial_basic L, basic M, hra T, dearness U, other V, fuel W, gas X, edu Y, tea AD, ssf AH | HRA 27 %, gas 1,690.27, education 1,250, tea old 265, tea new 40, meal 75 |
| NGG | Grade-scale | `Falgun salary` | 6 | name | name B, designation F, basic_total K, grade O, fixed R, dearness = S + T, other V, fuel W, ssf AF | meal 100 (10 holiday OT hours earned 200 of meal on the sheet: two meals) |
| NGK | Grade-scale | `Falgun sal` | 5 | name | name B, designation E, basic_total J, grade M, fixed P, dearness = Q + R, other S, fuel T, maintenance U, ssf Y | none. (The sheet's Wages tab — labour at 754/day — is **not** imported: labour is paid in cash outside payroll, decided 8 Oct 2026.) |

Sheet columns for the comparison check (regular salary total, SSF): NGI AD/AJ, NGN AC/AH, NGG X/AF, NGK V/Y.

#### 1.11.2 Company setup

1. **Payable account:** if the company has no `default_payroll_payable_account`, set it to `347301 - Salary Payable - <ABBR>` if that account exists.
2. **Component catalogue:** create any missing Salary Component (name, abbreviation, type, "depends on payment days", `is_tax_applicable` = 1 for earnings, no rounding, plus allowance flags). For an existing component, **only** "depends on payment days" is corrected; everything else HR tuned is left alone. (The payment-days flag matters: it is a fetch-from field on the structure row, so a row set to 0 is silently refilled from the component; the two SSF components must carry 0 themselves because they read Basic, already prorated, and HRMS refuses double proration.)

| Component | Abbr | Type | Payment days | Allowance kind / flags (meaning in section 06) |
|---|---|---|---|---|
| Basic | B | Earning | 1 | |
| Dearness Allowance | DA | Earning | 1 | allowance, Monthly |
| Other Allowance | OA | Earning | 1 | allowance, Monthly |
| Fixed Allowance | FA | Earning | 1 | allowance, Monthly |
| Fuel Allowance | FUEL | Earning | 1 | allowance, Monthly |
| Maintenance Allowance | MNT | Earning | 1 | allowance, Monthly |
| House Rent Allowance | HRA | Earning | 1 | allowance, % of Initial Basic |
| Gas Allowance | GAS | Earning | 1 | allowance, Monthly |
| Education Allowance | EDU | Earning | 1 | allowance, Monthly |
| SSF Addition | SSFA | Earning | 0 | |
| Load/Unload Allowance | LU | Earning | 1 | allowance, Entered by Hand (paid on Payroll Adjustment) |
| Dashain Bonus | DB | Earning | 0 | allowance, Yearly |
| Salary Arrears | ARR | Earning | 0 | |
| Tea & Conveyance | TEA | Earning | 0 | allowance, Per Day Present; attendance-driven, condition "Status = Present", unit Per Day, pay on holiday "Do Not Pay", half day counts Full Day, summary group Tea |
| Meal | MEAL | Earning | 0 | allowance, Per Meal; attendance-driven, condition "Meal Entitlement", unit Per Day, time offset 1.5 h, max 2/day, OT-eligible only, summary group Meal |
| Overtime | OT | Earning | 0 | allowance, Per Overtime Hour; OT-eligible only; attendance-driven, condition "Authorised Overtime", unit Per Hour, rate basis "Hourly Basic × Multiplier", multiplier 1.5, summary group Overtime |
| SSF | SSF | Deduction | 0 | exempted from income tax |
| Income Tax | TAX | Deduction | 0 | variable based on taxable salary |
| Late Fine | LF | Deduction | 0 | attendance-driven, condition "Late Time", unit Per Hour, rate basis "Hourly Basic × Multiplier", multiplier 1, summary group Late Fine |
| Salary Advance | ADV | Deduction | 0 | |

3. **Salary Structure** `"<KEY> Staff 83/84"` (e.g. `NGI Staff 83/84`). If a **submitted** one exists, stop (assignments hang off it; a changed rate is a new structure next year). Else create/refresh and submit with: company, currency NPR, frequency Monthly, active, payment account = company payable account, and rows:

| Section | Component | Formula (HRMS formula text) | Depends on payment days |
|---|---|---|---|
| Earnings | Basic | `base` | 1 |
| Earnings | SSF Addition | `B * 0.20 if custom_ssf_applicable else 0` | 0 |
| Deductions | SSF | `B * 0.31 if custom_ssf_applicable else 0` | 0 |
| Deductions | Late Fine | (blank — a tag the attendance engine prices) | 0 |
| Deductions | Income Tax | variable based on taxable salary | 0 |

Each row copies `is_tax_applicable` and `exempted_from_income_tax` from its component (the slip reads them off the row). `custom_ssf_applicable` is a field of the Salary Structure Assignment.

**Allowance Rates** (structure child table, section 06), from the profile: Tea & Conveyance = tea old; Meal = meal; Gas = gas; Education = edu; House Rent Allowance = hra × 100 (0.25 → 25 %) — each only if the company has the rate; then a 0-rate row for each per-person allowance the sheet has a column for (Dearness, Other, Fuel, Fixed, Maintenance); then Overtime at 0 (computed from basic).

Example NGI rates list: Tea & Conveyance 235, Meal 75, Gas 1,690, Education 2,780, HRA 25, Dearness 0, Other 0, Fuel 0, Overtime 0.

#### 1.11.3 Reading the sheet

Rows from the first data row to the last:

- Skip a row whose name cell is not non-blank text.
- Code-matched profiles: skip a row whose code is not text containing a digit.
- Name-matched profiles: skip a row whose column A is not a number (the serial number column).
- A tuple column (dearness = S + T) is the sum of the cells.

#### 1.11.4 Per-person values

For each row:

- `custom_ssf_applicable` (assignment field) = 1 if the SSF column has a non-zero number, else 0.
- **Initial-basic:** base = Basic column; `custom_initial_basic` = Initial Basic column; tea rate per the tea rule below — a non-zero result adds a Tea & Conveyance row.
- **Grade-scale:** base = basic_total + grade (taken from its parts, because the sheet's own scale column is prorated for mid-month joiners).
- Each per-person column with a non-zero number (dearness, other, fuel, fixed, maintenance) → an allowance row at **that amount**.
- Each "at company rate" column (hra, gas, edu) with a non-zero number → an allowance row with **no rate** (the structure's usual rate is filled in on save). The sheet shows the outcome, not the flag: an amount means YES.
- If the company has a meal rate → a Meal row (no rate) for everyone. An Overtime row (no rate) for everyone. (Both are earned only on authorised overtime and gated by OT eligibility.)
- No base → note "no basic on the sheet — not assigned a salary", and no assignment.

**Tea rule (initial-basic only):** company without a tea rate → 0 (no row). Attendance blank/zero → usual rate (row, no rate). Tea amount zero → 0 (no row: staff on no tea). Tea ÷ attendance within 1 of the NEW rate (40) → NEW rate 40. Otherwise → usual rate.

Worked example (NGI): attendance 26, tea column 1,040 → 1,040 ÷ 26 = 40 → |40 − 40| < 1 → row Tea & Conveyance at 40. Attendance 26, tea 6,110 → 235 → usual rate (row without rate, filled with 235). Tea 0 → no tea row.

**Department:** if the employee has no department and the sheet gives one, match it against the company's non-group departments by normalised name (department name without the ` - <ABBR>` suffix; lower-cased, letters only); exact first, else the single closest with similarity ≥ 0.85 (tolerates the sheet's "Genaral Management"). A department already set is kept. Written without `modified` bump. Why: the department decides the payroll section, without which the payroll journal stops.

**Assignment** (only if base > 0 and the employee has no submitted assignment with `from_date` ≥ FY 83/84 start): create and submit a Salary Structure Assignment — structure `"<KEY> Staff 83/84"`, from date = FY start, company, currency NPR, base, variable 0, `payroll_payable_account` = company default (without it the Payroll Entry silently leaves the person out), `income_tax_slab` = the company's latest submitted enabled slab by effective date, Initial Basic, SSF Applicable, and one `custom_allowances` row per allowance (rate = the figure or 0 meaning "structure's usual rate").

Result returned: company, structure, employees matched, assignments created, unmatched names, notes.

#### 1.11.5 Matching a sheet row to an Employee

Name decides; the sheet code is only a cross-check (on one sheet the codes drift one place from the system IDs from about the 35th employee, and trusting the code once put fifteen people on a neighbour's pay).

1. Normalise names: strip a leading title (Mr, Mrs, Ms, Miss, Dr, with or without a dot), lower-case, keep letters only. Candidate pool: **Active** employees of the company.
2. If the row's code has digits: candidate ID = `<KEY>-EMP-<digits zero-padded to 5>` (e.g. code "NGN0045" → `NGN-EMP-00045`). Accept it only if that employee's normalised name equals the row's or their similarity ratio ≥ 0.88.
3. Else, an exact normalised-name match held by exactly one employee.
4. Else, the closest names with ratio ≥ 0.88: accept only if there is exactly **one** close candidate name and exactly one employee holds it.
5. Else unmatched (reported).

#### 1.11.6 Check against the sheet (read-only)

For each matched employee with a submitted assignment, build (inside a savepoint, commits suppressed, then rolled back) a monthly Salary Slip for a posting date (default the FY's first day) and compare: sum of earnings vs the sheet's regular salary column, SSF deduction vs the sheet's SSF column; both within 1 rupee = match. Prints and returns matched count, the differing people (sheet figure, slip figure, payment days / working days) and names not found. Nothing is saved.

#### 1.11.7 Proposed component accounts (applied only on request)

A separate callable maps every enabled component to a GL account for one company, only after the accountant agrees: earnings → `547101 - Salary Expenses - O/O`; SSF and Additional SSF → `347302 - SSF Payable`; Income Tax → `348102 - 11112 TDS-Remuneration Income Tax`; Salary Advance → `148003 - Staff Advance`; Late Fine → `547101 - Salary Expenses - O/O` (no fines-income account; a fine reduces salary cost). Account name = base + ` - <ABBR>`; skipped if missing. A component row that already has an account is left; otherwise the row's account, Marketing (S/D) and Plant (F/P) siblings (same account name with "O/O" swapped) are set. Detail in section 06.

---

### 1.12 HR workspace

The stock HRMS "HR" workspace (`/app/hr`) belongs to HRMS; editing it on the desk would be undone by the next HRMS update (and in developer mode would write into the HRMS app). So our dashboard is **not** a workspace block:

- A globally loaded desk script wraps the workspace page renderer. After any workspace page renders, if the page is "HR" **and** the user has HR Manager, HR User or System Manager, a container is prepended above the workspace editor (where "Edit → Save" can never store it), the dashboard script and stylesheet are lazy-loaded, and the dashboard is mounted with the menu along the top. Returning to HR later refreshes the numbers instead of re-mounting. On any other workspace the container is hidden.
- While the dashboard is shown, HRMS's "Let's Set Up the Human Resource Module" onboarding widget is hidden on the HR page (the setup it walks through is done; the dashboard's "Employee data missing" list is the real checklist).
- The same dashboard is also a full-width desk page `/app/hr-dashboard` with the menu down the left.

**HR menu** (grouped the way HR works through a month; each entry opens a list, a blank form, a report or a page; entries the user may not open are hidden):

| Group | Entries |
|---|---|
| Employees | Employees; New Employee; Allowances & Pay Lines (Salary Component); Departments; Designations; Promotions; Transfers; Separations |
| Attendance | Monthly Attendance (BS) report; Attendance; Punches (Employee Checkin); Attendance Requests; Attendance Fix; Work on Holiday (BS) report; Biometric Devices |
| Shifts & Overtime | Shift Types; Shift Assignments; Shift Requests; Overtime Sheets |
| Leave | Apply Leave (new Leave Application); Leave Applications; Yearly Leave (BS) report; Leave Allocations; Policy Assignments; Compensatory Leave; Leave Encashment; Holiday Lists; Holiday Bulk Update |
| Payroll | Run Payroll (new Payroll Entry); Payroll Entries; Salary Slips; Salary Statement report; Payroll Adjustments; Additional Salary; Employee Advances; Salary Revisions; Structure Assignments |
| Reports | Monthly Attendance (BS); Work on Holiday (BS); Yearly Leave (BS); Salary Statement; Salary Tax & SSF Deposit; Attendance Correction Log; Leave Balance; Leave Balance Summary; Leave Ledger; Shift Attendance; Salary Register; Bank Remittance; Employee Advance Summary; Employee Birthdays; Employee Analytics |
| Setup | Salary Structures; Salary Components; Income Tax Slabs; Payroll Periods; Leave Types; Leave Policies; Leave Periods; HR Settings; Payroll Settings |

Dashboard contents (head count, month close steps, deposits due, approvals, setup gaps, upcoming birthdays/anniversaries/holidays, devices) are specified in section 09.

---

### 1.13 Scheduled jobs and hooks in this area

| Event | Handler purpose | Section |
|---|---|---|
| Every web request (`before_request`) and every background job (`before_job`) | Replace the BS converter with exact, anchor-free conversion | 1.3.2 |
| Employee `validate` | (after audit/company guards) device ID unique per company → women's rebate only for women → OT xor replacement leave → BS mitis → numbering engine | 1.6.2 |
| Leave Application / Payroll Entry / Salary Slip `validate` | BS mitis (and Salary Slip `custom_bs_month`) | 1.3.6 |
| Holiday List `on_update` | Resync worked-on-holiday flags for added/removed past dates | 1.9.4 |
| Holiday Bulk Update `validate` | Lists or All required | 1.9.5 |
| Holiday Bulk Update **Apply** button (whitelisted document method) | Add holiday to lists + past-date follow-up | 1.9.5 |
| Nepal BS Period `validate` | Auto-name, auto-fill 12 months, fiscal order, end ≥ start | 1.3.3 |
| Fiscal Year Access Control `on_update` / `on_trash`, User `on_update` | Clear cached access (no functional effect beyond next request) | 1.5 |
| Permission query / has-permission / get_list override on filtered doctypes | Fiscal-year access filter | 1.5 |
| Scheduler `daily_long` | Holiday year switch | 1.9.6 |
| Scheduler `daily_long` | BS earned-leave accrual (shares the BS boundary utilities) | Section 05 |
| Manual server call | Yearly HR setup | 1.10 |
| Manual server call | Payroll onboarding, sheet check, component accounts | 1.11 |
| Whitelisted | `get_month`, `get_default_month` (BS calendar); `get_fiscal_year_months`, `get_bs_period_for_date` (rdp) | 1.3 |

---

### 1.14 Known gaps and open points (as found in code and data)

- PAN and SSF ID No. fields exist only as site data; a fresh site needs them created (1.6.1).
- The Nepal BS Period name description ("BS 2082") disagrees with the generated name ("FY 2082-2083").
- No contiguity check on Nepal BS Period months; a moved border can leave a gap where "by date" and "by month" lookups disagree (1.3.4).
- The by-date company lookup has no ordering when two company periods overlap; the by-month lookup takes the most recently modified.
- Onboarding is hard-wired to FY 83/84 and to the Falgun 2082 column layouts; GLMI, GEPL, SGU have no profile.
- Yearly setup re-asserts leave-type flags on every run, overwriting desk changes (section 05).
- Holiday "Remove" path and the fiscal-year `validate` guard exist in code but are not wired.

---

### Re-implementation checklist for this area

1. **BS calendar library:** install an anchor-free BS↔AD calendar table (no "today" anchoring). Provide: AD→BS, BS→AD, days in BS month, month start/end of an AD date, month range of (year, month), salary period of a date, month names 1–12 as in 1.3.1. Apply it in every process (web and workers).
2. **Nepal BS Period** doctype + child table exactly as 1.3.3, with validate (auto name, 12-month auto-fill in fiscal order, keep typed dates, end ≥ start), the form's BS Year/Company handlers and the "Tools → Auto-fill Months" button, permissions (System Manager full, HR Manager no delete), and the two endpoints.
3. **BS calendar service:** month options in fiscal order, month parser, BS-year-of-fiscal-year, fiscal-year-of-date, by-month lookup (company → global → calendar, most recently modified parent), by-date lookup (company → global → calendar), last closed month, and the `get_month` / `get_default_month` endpoints (1.3.5).
4. **Fiscal Years** named `YY/YY` (BS), Shrawan 1 → Ashadh end, all seven companies on each; create 84/85 before 17 Jul 2027.
5. **Naming and audit** for HR doctypes as in 1.4.3 (company abbreviation + prefix + fiscal year; refuse without company or fiscal year); audit fields with a background-run user flag.
6. **Fiscal Year Access Control** + child (1.5.1) and the three enforcement points with the default-allow rule, System Manager bypass, the HR doctype → date-field map, and the `get_list` override that drops undeclared keys.
7. **Department** custom field `custom_payroll_section` (Admin & Accounts / Marketing / Plant) and the one-off name-based seeding.
8. **Employee** custom fields (1.6.1) in that order and placement, plus `custom_pan`, `custom_ssf_id_no`; property setter making `attendance_device_id` non-unique (drop the unique index, add a plain one).
9. **Employee validate** rules in order (1.6.2): device ID unique within company; women's rebate only for Female; not both holiday-work ticks; BS mitis (never blocking).
10. **BS miti fields** on Employee, Leave Application, Payroll Entry, Salary Slip (+ `custom_bs_month`) and their validate mirror; register Bs Conversion pickers for the three editable doctypes; back-fill existing records.
11. Do **not** build Employee Category / Employee Category Tool (1.7).
12. **Holiday List** custom field `custom_company` (mandatory) and **Holiday** custom field `custom_special_holiday`; enforce the one resolution rule (own list, else company default) everywhere, including a roster-level resolver; keep Shift Type holiday list blank.
13. **Holiday List `on_update` resync** of `Attendance.custom_worked_on_holiday` for changed past dates (1.9.4) — requires the Attendance field from section 02.
14. **Holiday Bulk Update** doctype + child (1.9.5), validate, Apply button with confirm and result dialog, add/mark-special logic with per-list skip reasons, then the past-date follow-up (flag worked rows, delete punch-less Absents, skip leave rows and paid employees, list Overtime Sheets).
15. **Holiday year switch** daily job (1.9.6) matching lists by title `"<ABBR> <FY>"` / `"<ABBR> Women <FY>"`, logging missing lists.
16. **Yearly HR setup** callable (1.10): pre-checks (fiscal year, tax table + women's rebate, leave types, standing setup collected into one refusal), then per company holiday lists (Saturdays only + warning), company defaults by account name, Leave Period, Payroll Period, Income Tax Slab, salary rollover (section 08), leave policy assignments with re-grant and per-employee savepoints.
17. **Onboarding** callable (1.11): profiles, component catalogue, `<KEY> Staff 83/84` structure with Allowance Rates, sheet reading, per-person values and tea rule, department fill, name-first employee matching, assignment creation, read-only sheet check, optional component-account mapping.
18. **Roles:** stock HR Manager / HR User / System Manager with the permissions in 1.8.
19. **HR workspace:** inject the dashboard above the stock HR workspace for HR roles, hide the HRMS onboarding widget there, and provide the grouped HR menu with permission filtering (1.12); dashboard content per section 09.
