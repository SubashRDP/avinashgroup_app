# Avinash Group HRMS — functional specification for re-implementation

**For:** the Bizak implementation team and the Claude instance that will rebuild this system.
**From:** the Avinash Group ERP team (Nepal Gas Udhyog and sister companies).
**State described:** the `develop` code as of 3 December 2026 (BS 17 Mangsir 2083), on Frappe / ERPNext v15 with HRMS 15.x.

---

## 00. Read this first

### 0.1 What this document is

This is a complete **functional specification** of how our HR and payroll system behaves: every custom doctype and field, every change to a standard doctype, every rule, formula, button, report, scheduled job and the order things run in. It is written so that someone with **no access to our code** can rebuild a system that behaves the same.

It deliberately contains **no source code**. Where a formula, a flow or a hook order matters, it is written out as a rule, a table or a small diagram. Field names (`custom_...`) are given because re-using them keeps reports, prints and data imports interchangeable between our sites and yours.

### 0.2 How to use it (instructions for the Claude reading this)

1. Read section 00 completely before anything else. It holds the vocabulary, the architecture, the shared numbers and the decisions that every other section assumes.
2. Build in the order of the sections (01 → 09). Each section ends with a **"Re-implementation checklist for this area"**: ordered build steps. Follow them in order; later sections depend on earlier ones.
3. Every behaviour is labelled by who owns it:
   - **[HRMS]**: standard Frappe HRMS behaviour we rely on. Do not rebuild it; configure it as described.
   - **[RDP]**: our shared Nepal app (`rdp_common_app`): the Bikram Sambat salary-slip class, Nepal HRMS Settings, Nepal BS Period. If you do not have this app, you must build the equivalent (section 01 and 07 describe it fully).
   - **[OURS]**: our customisation in `avinashgroup_app`. This is what you are rebuilding.
4. When a section says **"Unclear from the code"**, it means our own behaviour is ambiguous there. Ask the Bizak team lead, do not guess.
5. Items marked **"do not build"** / **"removed"** are history. They are written down so you don't recreate them from an old note or screenshot.
6. Values marked **site data** (rates, holiday dates, tax slab figures, account names) are configuration, not behaviour. Enter them as data so each company or year can differ.

### 0.3 The sections

| # | Section | What it covers |
|---|---|---|
| 00 | Read this first (this file) | Architecture, end-to-end flow, shared numbers, decisions, do-not-build list |
| 01 | Foundation | BS calendar, Nepal BS Period, fiscal year, companies/departments/payroll sections, Employee fields, holiday lists (two-list model, bulk update, year switch, past-date cleanup), yearly HR setup, payroll onboarding from Excel, roles, HR workspace |
| 02 | Attendance capture | Biometric devices, K40 bridge and ZKTeco ADMS intake, punches → Employee Checkin (IN/OUT), check-in → Attendance, the Attendance validate chain, self-heal, Attendance Fix, Repair, First IN / Last OUT correction, Import Punches, Late Excuse, Field Duty, Correction Log, heartbeat and digest emails |
| 03 | Shifts & time measurement | Shift Type fields, the date → shift resolver, late/early measurement, half-day rules, Shift Request flow, backdated shift changes, shift rotation, Shift Roster page, Shift Early Closure and its month sheet |
| 04 | Overtime & holiday work | Overtime Eligible vs Replacement Leave ticks, Overtime Sheet and its rules engine, hour measurement, replacement leave via Compensatory Leave Request, Special Holiday Allowance, Work On Holiday BS report |
| 05 | Leave | Leave types (Home Leave), policies, monthly BS earned-leave credit, ceilings, gender gate, giving leave from the attendance report, leave encashment, leave recovery, Yearly Leave Details BS |
| 06 | Pay masters | Payroll Settings, Nepal HRMS Settings, the 30-day pay base, Salary Component custom rules (all components listed), Salary Structure and Assignment with allowance tables, Salary Assignment Upload, Salary Revision, tax slabs and reliefs, accounts |
| 07 | Monthly payroll run | BS payroll month, Payroll Entry override, Prepare Payroll Inputs (attendance engine: tea, meals, OT, late fine, daily wage), advance and leave recovery with cap, Payroll Adjustment, BS salary slip class, Salary Slip validate chain, income tax, daily breakdown, accrual journal by section, bank entry, full worked slip |
| 08 | Special payouts & year-end | Regular vs payout slips, Special Payout engine and payout tax, Dashain (festival) allowance, leave encashment as payout, arrears, Employee Advance lifecycle, year rollover, cancel/amend rules |
| 09 | Reports, dashboards, prints, cross-cutting | Monthly Attendance BS (detail + summary, with its correction dialogs), Work On Holiday BS, Yearly Leave Details BS, Salary Statement, Salary Tax & SSF Deposit, HR Dashboard page, payslip print format and email, scheduler table, every HR doc event in run order, class overrides, Dynamic Approval, roles/permissions, tests as spec, glossary |

### 0.4 The business in one paragraph

Seven companies of one group, each with its own books, holiday lists, rates and payroll: Nepal Gas Udhyog Pvt. Ltd. (NGI), its Gandaki (NGG), Karnali (NGK) and Narayani (NGN) units, Grihalaxmi Metal Industries (GLMI), Grishma Enterprises (GEPL) and Sambriddhi Gas Udhyog (SGU). The main ones are LPG bottling plants with shift-working plant staff, drivers, officers and admin staff. Attendance comes from biometric devices on factory LANs. Everything (payroll months, fiscal year, leave credit, holidays, statutory deposits) runs on the **Nepali Bikram Sambat (BS) calendar**: fiscal years such as **83/84** run from **1 Shrawan to the end of Ashadh** (mid-July to mid-July in AD). Months are 29–32 days long and are not fixed in advance by a formula. Salary is monthly, paid per BS month, under Nepal's Income Tax Act, Labour Act 2074 and the Social Security Fund (SSF).

### 0.5 Architecture: who owns what

| Layer | Owns | Rebuild? |
|---|---|---|
| Frappe / ERPNext v15 | Company, Fiscal Year, accounts, Journal Entry, workflow, scheduler, naming | No: standard |
| HRMS 15.x **[HRMS]** | Employee, Employee Checkin, auto attendance, Attendance, Shift Type / Assignment / Request, Leave Type / Policy / Allocation / Application / Encashment, Compensatory Leave Request, Payroll Entry, Salary Component / Structure / Assignment, Salary Slip engine (formulas, payment days, slab tax), Additional Salary, Employee Advance, accrual JV and bank entry | No: configure |
| `rdp_common_app` **[RDP]** | Nepal BS Period (company-specific BS month borders), Nepal HRMS Settings (incl. **Days per Month for Pay = 30**), the BS Salary Slip class (BS month dates, payment days, 30-day proration, BS tax months) | Build the equivalent if you don't have it |
| `avinashgroup_app` **[OURS]** | Everything else in this document | Yes |

**Install order matters:** `avinashgroup_app` → `rdp_common_app` → `hrms`. Frappe runs `doc_events` of apps in install order, so **our hooks run before HRMS's hooks on the same event**. The Salary Slip *class* belongs to `rdp_common_app`; therefore every change we make to the slip is a **validate hook in a fixed order** (section 07.14), never a second class override.

**No HR fixtures:** all HR custom fields and settings are created by **patches** (idempotent migration scripts) so that a fresh site gets them on `migrate`. We recommend you do the same, or ship them as fixtures. Either way, the field definitions in this document are complete.

### 0.6 End-to-end flow (one month in the life)

```
MASTERS (01, 06)  Company · Department (payroll section O/O, S/D, F/P) · Employee (device ID, holiday
                  list, default shift, Overtime Eligible / Replacement Leave, Late Fine Exempt, women's rebate)
                  · Fiscal Year (BS) · Nepal BS Period · two Holiday Lists per company per year
                  · Shift Types · Leave Policy (Home Leave) · Salary Components / Structure / Assignment

DAILY
 biometric device ─► K40 bridge (or ZKTeco ADMS push) ─► Employee Checkin (IN, OUT, IN, … by time)   (02)
                 ─► Attendance created / refreshed (Attendance Fix, Repair, self-heal, corrections)     (02)
 Attendance validate (ours, in order): worked-on-holiday flag → Field Duty present →
   shift + late-in / early-in / early-out / late-out minutes → >2 h late = Half Day (half absent) →
   came in while on leave = Half Day                                                                    (02, 03)
 Leave Application (Home Leave, credit by BS month) · Shift Request / rotation / roster · Early closure (03, 05)
 Overtime Sheet for holidays & extra hours ─► measured from attendance ─► OT hours or replacement leave  (04)
 13:10 digest email of who has not punched · hourly bridge heartbeat alert                                (02)

MONTH END (07)
 Payroll Entry: pick BS month on a calendar → dates from Nepal BS Period / BS calendar
 Create Salary Slips  ─► Prepare Payroll Inputs: Additional Salary for Tea & Conveyance, Meal,
                         Overtime, Late Fine, Daily Wage, Special Holiday, Salary Advance, Leave recovery
                      ─► one draft slip per employee (BS class: payment days, 30-day proration)
                      ─► slip validate chain: payout builder → fixed allowances → tax reliefs →
                         manual tax override → BS period guard → daily breakdown → BS dates
 HR reviews (Salary Statement report, Monthly Attendance BS)
 Submit Salary Slip   ─► inputs re-prepared, drafts re-saved, recovery cap (no negative net)
                      ─► submit slips ─► one accrual Journal Entry split by payroll section
                      ─► Make Bank Entry
 Statutory: Salary Tax & SSF Deposit report (SSF by 15th, TDS/SST by 25th of next BS month)        (09)

OCCASIONAL (08)  Dashain festival payout · leave encashment payout · Salary Revision (raise + arrears)
                 · Employee Advance · year rollover on 1 Shrawan (new holiday lists, policies, slabs, assignments)
```

### 0.7 Numbers that must be identical everywhere

These come up in several sections. If you find two sections disagreeing on one of these, this table wins.

| Rule | Value |
|---|---|
| One day's pay | monthly amount ÷ **30**, every BS month (29–32 days). Setting: Nepal HRMS Settings → Days per Month for Pay = 30. A component's own "Rate: Days per Month" overrides it; only if both are blank is the real BS month length used |
| Absent | cuts 1 day's pay; **Half Day (half absent)** cuts 0.5 |
| Payment-days proration | fixed pay × (30 − unpaid days) ÷ 30. Example: 1 absent + 1 half day → × 28.5/30 = 0.95 |
| Overtime hour | (Basic ÷ 30 ÷ 8) × **1.5** (1.5 is fixed). Basic 30,000 → 187.50 / hour |
| Late fine | per minute = Basic ÷ 30 ÷ 8 ÷ 60, on (late-in + early-out) minutes; seconds are **dropped** (floor to the minute), no grace; 0 if Late Excused or Late Fine Exempt |
| Late half day | more than **2 hours** late (Shift Type field, default 2) → Half Day, half absent, no leave type |
| SSF | for SSF members: earning "SSF Addition" = 20 % of prorated Basic (employer); deduction "SSF" = **31 %** of prorated Basic (20 % employer + 11 % employee). Net effect on take-home −11 % |
| Income tax | HRMS slab tax on projected annual taxable pay; first band **1 %** (SST) waived for SSF members; then 10 / 20 / 27 / 29 % (83/84 slab, site data); then our retirement-contribution cap and **women's rebate** (slab field, usually 10 %); then optional manual override |
| Special Holiday Allowance | flat **200** per Dashain/Tihar special holiday worked (component rate, site data) |
| Home Leave | **33** days a year (NGK **20**), probation 12; credited monthly by BS month; allow negative up to the year |
| Statutory deposit dates | SSF by day **15**, TDS/SST/remuneration tax by day **25** of the next BS month |
| Dashain reminder | HR dashboard warns when the first Dashain holiday is ≤ **45** days away |
| Typical rates (site data) | NGI tea 235/day, meal 75, gas 1,690, education 2,780, HRA 25 % of Initial Basic; NGN tea 265, gas 1,690.27, education 1,250, HRA 27 %; NGG meal 100 |

Flat per-day allowances (tea, meal, special holiday) are **not** divided by 30. They are counted per qualifying day.

### 0.8 Key client decisions (the "why" behind the design)

- **Unmarked day = Present.** Payroll Settings "consider unmarked attendance as" = Present. Only Absent, half-absent and Leave Without Pay reduce payment days. Holidays count in working days.
- **HRMS auto attendance is normally off** on our shift types; attendance is made by our own pipeline (Attendance Fix, Repair, self-heal), which applies our rules consistently.
- **Holiday work is either overtime or replacement leave, never both**, decided per employee by two ticks (Overtime Eligible for operations staff; Replacement Leave for officers/admin).
- **Two holiday lists per company per year:** a general list and a Women's list (extra days such as Teej), switched automatically on 1 Shrawan.
- **A paid month is closed.** Once a regular (non-payout) slip is submitted for a period, backdated shift changes, attendance corrections, early closures and leave changes that would alter it are refused.
- **Payout slips (Dashain, leave encashment) are separate slips** in the same month and never block or count as "paid" for the rules above.
- **Leave balances can go negative within the year**; what is taken beyond what was earned is recovered from pay at settlement.
- **Everything visible to HR is in BS**: reports, dates on forms (BS mirror fields), the payroll month picker, the payslip.

### 0.9 Open points to settle with the Avinash team before building

1. **Leave types.** The client's actual set since 2026-11-03 is a single paid type, **Home Leave** (33/yr, NGK 20, allow negative). Our yearly-setup code still seeds *Casual + Sick Leave* and would rename Home Leave → Casual Leave on a site that only has Home Leave. **Build Home Leave as data; do not copy the rename** (section 05.2).
2. **Site values we could not re-read for this document**: whether Tea is paid on holidays at each company; Payroll Settings "include holidays" / "unmarked = Present" (described as above); exact exemption category figures; abbreviations of some hand-made components. Treat them as configuration.
3. **The separate apps `attendance_sync` and `biometric_integration`** are not used by our customisation. If installed together with ours, `biometric_integration` has its own "Biometric Device" doctype and Attendance hooks that conflict. Do not install it alongside this design (section 02.17).
4. Items listed in each section's "edge cases / open points" subsection. They describe current behaviour honestly, including a few we may change.

### 0.10 Do not build (removed or superseded)

| Item | Status | Replaced by |
|---|---|---|
| Employee Category + Employee Category Tool | Deleted 2026-10-13 | Two ticks on Employee (01.7, 04.2) |
| Allowance Category (+ Rate), Employee Attendance Allowance | Deleted | Allowance Rates on Salary Structure + Allowances table on Assignment (06) |
| Per-person allowance fields on Employee (DA, fuel, HRA ticks, Initial Basic, SSF Applicable on Employee) | Removed | Salary Structure Assignment fields (06.7) |
| Dashain Bonus doctype (+ employee child) | Deleted 2026-09-29 | Festival allowance payout (08.4); component "Dashain Bonus" kept |
| Shift Type "late arrival cutoff time" and "late half day leave type" | Removed | Hours-late threshold; half-absent Half Day (03.2) |
| "Late Half Day" leave type | Removed | Half Day with status Absent (05.2) |
| "Prepare Payroll Inputs" button on Payroll Entry | Removed from the form | Runs inside Create Salary Slips and Submit Salary Slip (07.7) |
| Structure "tag rows" for tea / meal / overtime | Removed | Assignment allowance rows / OT eligibility (06.14) |

### 0.11 Conventions in this document

- **BS / AD:** every date or month says which calendar it is in. BS month names: Baisakh, Jestha, Ashadh, Shrawan, Bhadra, Ashwin, Kartik, Mangsir, Poush, Magh, Falgun, Chaitra (glossary in 09.21).
- **Field tables** give Label, fieldname, type, options/link, mandatory, default, and visibility. "Allow on Submit" is stated when set.
- **Trigger → rule → effect** format for behaviour; the event name (validate, before_submit, on_submit, on_cancel, scheduler `daily_long`, button, whitelisted call) is always given.
- **Message gists** are the meaning of the error/warning shown to users. Exact wording may be adapted.
- Example names, amounts and employees are invented.

### 0.12 Size, and how to feed this to Claude

The full pack is roughly 135,000 words. Either:
- **Claude Project:** upload all ten files (or the single combined file) as project knowledge, then work section by section; or
- **Paste in sequence:** paste section 00 first, then one section per session/turn in order, asking Claude to build that section's checklist before moving on. Re-paste 00 at the start of any new session.


---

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


---

## 02. Attendance capture

This section covers everything from a finger on a biometric device to a submitted **Attendance** row carrying the values payroll reads: the device registry, the ingest endpoints (bridge push, ZKTeco ADMS push, heartbeat, command tunnel), how punches become **Employee Checkin** rows (employee matching, de-duplication, IN/OUT labelling), how check-ins become **Attendance** (stock HRMS auto attendance plus our repair layer: day sync, self-heal, Attendance Fix, Repair from Check-ins), the Attendance and Leave Application hooks that decide status and the four shift-deviation fields, HR's correction tools (First IN / Last OUT and shift correction, Employee Checkin form edits, Import Punches, Late Excuse, Field Duty), the Attendance Correction Log, the heartbeat alert and the midday digest.

Boundaries. Shift Type fields, the check-in window rule, shift assignment, rotation, backdated shift changes, Shift Early Closure and how late/early minutes are *priced* belong to **03**. Overtime Sheet measurement and replacement leave for holiday work belong to **04** (this section only says when they are re-measured). Leave types, the Leave Application override and the "Give Leave" dialog belong to **05**. The Monthly Attendance BS report itself (its grid, filters and colours) belongs to **09**; this section describes only the correction dialogs it opens and the data it reads back.

All dates in this section are **AD** (Gregorian) unless marked BS. Punches, attendance dates and shift times are stored and compared in AD, in the site's time zone (Asia/Kathmandu); there is no time-zone conversion anywhere in the pipeline — a device timestamp is stored exactly as the device sent it. The only BS inputs are the Attendance Fix "Month" period (a BS year and BS month) and the "Miti" column accepted by the two Excel imports.

Notation: **[HRMS]** = standard HRMS behaviour we rely on and do not change; **[OURS]** = our customisation. Nothing in this area lives in `rdp_common_app` except the BS month calendar helpers used by Attendance Fix (BS month name list, BS→AD month range, AD→BS conversion) — see **01**.

---

### 2.1 The pipeline at a glance

```
ZKTeco / Hikvision devices, HTMS-86 (HAMS .mdb files)
        │  (on a factory LAN the ERP server cannot reach)
        ▼
K40 Bridge — Windows tray app on a site PC  ──────────────► (alternative, normally unused)
        │ HTTPS, Frappe API key of a bridge user               ZKTeco device in "ADMS" server mode
        │                                                      pushes directly to  /iclock/*
        ├─ POST receive_attendance  (batches of ≤100 punches)           │
        ├─ POST heartbeat ping      (every sync cycle)                  │
        └─ GET/POST poll_commands / report_command_result (every 30 s)  │
        ▼                                                              ▼
 assert_known_device (serial must be registered + enabled; else 403 / silently ignored)
        ▼
 process_attendance_records
   group by (device user ID, calendar date) → resolve employee (device company first,
   then the device's cross-company allow-list) → merge with the day's existing check-ins →
   drop near-duplicates → label IN, OUT, IN, … by time → insert Employee Checkin rows →
   sync_day (refresh an existing past Present/Half Day row; policy 3.4)
        ▼
 Employee Checkin  ──(HRMS hourly auto attendance, if enabled on the Shift Type)──► Attendance
        │                                                                          ▲
        ├─ nightly self-heal (days with unlinked punches, last 45 days) ───────────┤
        ├─ Attendance Fix (HR, bulk, background) ───────────────────────────────────┤
        ├─ Repair from Check-ins (HR, one day, Attendance form) ─────────────────────┤
        ├─ First IN / Last OUT / shift correction (Monthly Attendance BS), Import ──┤
        │  Punches, Employee Checkin form edits (rebuild the day) ──────────────────┤
        └─ Field Duty submit (creates Present for a day with no punch) ─────────────┘
 Attendance validate (every creator): HRMS checks + leave → holiday flag → field-duty Present →
   shift + four deviation fields → >2 h late = half day → came in on leave = half day
```

Design principles the client insisted on, which a re-implementation must keep:

1. **A device push never changes an attendance status.** It may add punches, link them, and refresh the numbers (hours, in/out, deviations) of a past Present/Half Day day. Status decisions are made only by attendance creation (HRMS auto attendance or our `reconcile_employee_day` primitive) and by the validate hooks. The single exception is policy 3.4 (came in while on leave → Half Day).
2. **A human edit of a past day's punches rebuilds the whole day** (status included), stamps the punch, and writes an audit log row.
3. **Punches are grouped by calendar day** everywhere. All shifts in use are day shifts (06–14, 09–17, 12–20). Overnight shifts are refused by the correction tools.
4. **Attendance inside a submitted salary slip is never changed** by any correction tool (the slip would silently disagree with what was paid). Payout slips (Dashain allowance, leave encashment — slips whose `custom_payout_type` is set, see **08**) do not count as "paid days"; only regular monthly slips do.
5. **Ingest never retry-storms and never half-commits**: each (employee, day) group is processed under its own savepoint.

---

### 2.2 Data model

#### 2.2.1 Biometric Device (custom doctype) [OURS]

Registry of devices allowed to send punches. A punch carries only a device user number; the device's company is what makes that number mean one person (each company's device / HTMS install numbers its users from 1).

- Not submittable. Naming: by field `device_name` (rename allowed). Title field `device_name`. Track changes on. Sort by modified desc.
- Permissions: HR Manager and System Manager — read, write, create, delete, report, export. HR User — read, report, export.
- Listed in the app's "company data to be ignored" list, so it survives "Delete Company Transactions".

| Section | Label | Fieldname | Type | Options / default | Notes |
|---|---|---|---|---|---|
| Device Information | Device Name | `device_name` | Data | — | Mandatory, unique, in list view. "Unique name for this device (e.g., Main Office Device)". |
| | Device Serial | `device_serial` | Data | — | Mandatory, unique, in list view. Hardware serial; must equal the `device_identifier` the bridge sends or the `SN` the ADMS push sends. Every endpoint matches on this. |
| | Company | `company` | Link → Company | — | Mandatory, in list view. Punches map to employees of this company first. |
| | Device IP | `device_ip` | Data | — | Optional, informational only (shown in alert mails). Blank for software sources like HTMS-86. |
| (column) | Enabled | `enabled` | Check | default 1 | Unticked → every endpoint rejects this serial. |
| | Connection Status | `connection_status` | Select | `Connected` / `Disconnected` | Written only by the hourly heartbeat job. |
| Cross-Company Attendance | Allowed Employees from Other Companies | `allowed_employees` | Table → Biometric Device Allowed Employee | — | Section help: employees from OTHER companies allowed to punch on this device; own company matched first, this list only on a miss. Empty = own company only. |
| Sync Information | Last Contact Time | `last_contact_time` | Datetime | — | Read-only. Stamped by the bridge's heartbeat ping every cycle, even with no punches. Heartbeat alerting reads this. |
| | Last Sync Time | `last_sync_time` | Datetime | — | Read-only. Stamped whenever an ingest call for this serial finishes (even if 0 punches were stored — see 2.4.1 step 5). |
| | Total Synced | `total_synced` | Int | default 0 | Read-only. Running total of punches reported as synced. |
| Punch Handling | Duplicate Threshold (seconds) | `duplicate_threshold_seconds` | Int | default 60 | De-duplication window; 0 = exact-timestamp de-duplication only. |
| Heartbeat Alerting | Alert Threshold (minutes) | `alert_threshold_minutes` | Int | default 120 | Device counts as disconnected after this many minutes without contact. 0/blank is treated as 120. |
| | Alert Recipients | `alert_recipients` | Table → Biometric Device Alert Recipient | — | Down/recovered emails. Empty = no heartbeat alerting for this device (and its Connection Status is never updated). Also receive the daily digest. |
| Daily Attendance Digest | Digest Recipients | `digest_recipients` | Table → Biometric Device Alert Recipient (same child doctype) | — | Receive the 13:10 digest together with the Alert Recipients; pooled per company. Both lists empty for all of a company's devices = no digest for that company. |
| Notes | Notes | `notes` | Text Editor | — | Free text. |

**Child: Biometric Device Alert Recipient** (table, used by both recipient lists; distinguished by parent field `alert_recipients` / `digest_recipients`)

| Label | Fieldname | Type | Notes |
|---|---|---|---|
| Email | `email` | Data (options Email) | Mandatory, in list view |
| Name (optional) | `recipient_name` | Data | In list view; not used by code |

**Child: Biometric Device Allowed Employee**

| Label | Fieldname | Type | Notes |
|---|---|---|---|
| Employee | `employee` | Link → Employee | Mandatory |
| Employee Name | `employee_name` | Data | Read-only, fetched from employee |
| Company | `company` | Link → Company | Read-only, fetched from employee |
| Device User ID | `device_user_id` | Data | The user ID this visitor is enrolled under ON THIS DEVICE. Blank = use the employee's own Attendance Device ID. Set it only when that ID is already taken by an employee of the device's own company. |

**Validation on save (Biometric Device `validate`)** — keeps the allow-list unambiguous. For each row in order (rows whose employee does not exist are skipped):

1. Same employee twice → "Row N: {employee} is listed more than once." (title *Duplicate Employee*).
2. Employee belongs to the device's own company → refused: they already match without the list; "Set their Attendance Device ID on the Employee record instead." (title *Same Company*).
3. Effective ID = row's Device User ID, else the employee's Attendance Device ID (trimmed). None → refused: a punch could never match them (title *No Device User ID*).
4. Shadowing: if an employee of the device's own company already has that Attendance Device ID → refused, naming that employee: their punches would win the first lookup and the visitor would never be recognised; "Enrol {visitor} under a different ID on this device and enter it as Device User ID." (title *Device User ID Shadowed*).
5. Two rows claiming the same effective ID → refused (title *Duplicate Device User ID*).

**Form button** [OURS]: on a saved device, a primary button **Force Bridge Sync**. If Device Serial is empty it says bridges identify themselves by serial and stops. Otherwise it confirms ("Queue a Force-Sync command for the bridge serving '{device}'? The bridge will pick it up on its next poll (~30 seconds)."), calls the desk endpoint `enqueue_command(device, "force_sync")`, shows an alert "Queued BDC-00012 — waiting for bridge…", then polls the command row every 3 seconds up to 30 times (~90 s). On Done/Failed it shows a dialog with command name, status, bridge poll count, completed-at and the result text (green for Done, red for Failed). After 90 s still pending: orange message "the bridge may be offline; open the Biometric Device Command record".

#### 2.2.2 Biometric Device Command (custom doctype) [OURS]

A queue the ERP uses to ask the bridge to do something, because the server cannot reach the devices.

- Not submittable. Naming `BDC-.#####` (BDC-00001…). Sort by `requested_at` desc. Track changes.
- Permissions: HR Manager, System Manager — read/write/create/delete/report/export; HR User — read/report/export.

| Section | Label | Fieldname | Type | Options / default | Notes |
|---|---|---|---|---|---|
| | Device | `device` | Link → Biometric Device | — | Mandatory, in list view |
| | Command Type | `command_type` | Select | `force_sync` / `test_connection` | Mandatory |
| (column) | Status | `status` | Select | `Pending` / `Running` / `Done` / `Failed`, default Pending | Read-only |
| | Requested By | `requested_by` | Link → User | — | Read-only; set on insert to the session user if empty |
| | Requested At | `requested_at` | Datetime | — | Read-only; set on insert to now if empty |
| Execution | Started At | `started_at` | Datetime | — | Read-only; set when a bridge claims it |
| | Completed At | `completed_at` | Datetime | — | Read-only |
| (column) | Bridge Poll Count | `attempts` | Int | default 0 | Read-only; +1 each time a bridge claims it |
| Payload | Payload (JSON) | `payload` | Long Text | — | Optional JSON arguments |
| Result | Result | `result` | Long Text | — | Read-only; text the bridge reports |

Validate: status must be one of the four values. There is **no timeout or reaper**: a command a bridge claimed (Running) and never reported stays Running forever. Only `force_sync` has a desk button; `test_connection` can only be queued through the endpoint.

#### 2.2.3 Employee Checkin — standard fields we rely on, plus our custom fields

Standard [HRMS] fields used: `employee`, `employee_name`, `time` (Datetime), `log_type` (IN/OUT), `device_id` (we store the device **serial** here), `shift`, `shift_start`, `shift_end`, `shift_actual_start`, `shift_actual_end` (filled by HRMS's shift fetch), `attendance` (link to the Attendance the punch was used for), `skip_auto_attendance` (HRMS's "do not process" flag — HRMS sets it permanently when attendance creation fails; our repair paths clear it).

Custom fields [OURS]:

| Label | Fieldname | Type | Placement | Properties | Written by / read by |
|---|---|---|---|---|---|
| Company | `custom_company` | Link → Company | after `employee_name` | read-only, fetch from `employee.company`, in list view, in standard filter | Set explicitly by ingest and by fetch on any other creation path. Existing rows were back-filled from the employee's current company. Used for company filtering in lists. |
| HR Correction | `custom_correction_section` | Section Break | after `shift_actual_end` | collapsible, shown only when `custom_time_edited` is ticked | — |
| Corrected by HR | `custom_time_edited` | Check | in that section | read-only, in standard filter. "Time set by hand from Monthly Attendance BS, not read from the device" | Stamped by every hand correction (2.11). Read by the report highlight. |
| Device Time | `custom_original_time` | Datetime | | read-only. "What the device recorded. Blank when the punch was added by hand" | Kept from the FIRST correction; never overwritten by later ones. |
| Reason | `custom_edit_reason` | Small Text | | read-only | |
| (column break) | `custom_correction_column` | Column Break | | | |
| Corrected By | `custom_edited_by` | Link → User | | read-only | |
| Corrected On | `custom_edited_on` | Datetime | | read-only | |

Why the stamps live on the punch and not on the Attendance: a corrected day's attendance is deleted and rebuilt, and may be rebuilt again by self-heal or a backdated shift change; the punches survive.

#### 2.2.4 Employee — Attendance Device ID made company-scoped [OURS]

- Property change: `Employee.attendance_device_id` **unique = 0** (stock ERPNext has it globally unique). The unique DB index is replaced by a plain index. Reason: one device per company and every device numbers users from 1, so the same work number legitimately repeats across companies.
- Employee `validate` hook (runs alongside other Employee validate hooks): if `attendance_device_id` (trimmed) and `company` are both set and another Employee **in the same company** has the same ID → error *Duplicate Attendance Device ID*: "Attendance Device ID {id} is already used by {name} ({employee}) in company {company}. It must be unique within a company so biometric punches map to the right person."
- Note: stock HRMS's own field-based check-in API (matching on device ID alone, company-blind) is not used; all ingest goes through our company-aware code.

#### 2.2.5 Attendance — custom fields used in this area

| Label | Fieldname | Type | Placement | Properties | Meaning |
|---|---|---|---|---|---|
| Worked on Holiday | `custom_worked_on_holiday` | Check | after `status` | read-only | Ticked by the validate hook when the date is a holiday on the employee's holiday list (else the company default list). Owned by **04** (holiday work); listed here because it gates the late rule. |
| Shift Deviation | `custom_shift_deviation_section` | Section Break | after `modify_half_day_status` | | |
| Late Entry | `custom_late_entry` | Duration (seconds) | | read-only. "How late the employee punched in after shift start" | Whole minutes, seconds dropped, stored as seconds |
| Early Entry | `custom_early_entry` | Duration | | read-only | |
| (column) | `custom_col_break_deviation` | Column Break | | | |
| Early Exit | `custom_early_exit` | Duration | | read-only | |
| Late Exit | `custom_late_exit` | Duration | | read-only | Basis for overtime outside the shift (**04**) |
| Late Excused | `custom_late_excused` | Check | after `custom_late_exit` | **Allow on Submit**. "Lateness stays recorded, but is not fined and does not make a half day" | HR waiver for one day |
| Reason for Excusing | `custom_late_excuse_reason` | Small Text | after `custom_late_excused` | depends on and mandatory when Late Excused; **Allow on Submit** | |

Other Attendance custom fields (`custom_ot_eligibility`, `custom_attendance_allowances`, `custom_source`, a `posting_date` where present) belong to **07**. If an Attendance `posting_date` field exists on the site, our creators fill it with the attendance date when empty.

#### 2.2.6 Shift Assignment — correction stamps [OURS]

Created for the shift-correction path of 2.11. Section "Shift Correction" (collapsible) with, all read-only: **Corrected from Monthly Attendance** `custom_shift_corrected` (Check), **Shift Before** `custom_corrected_from_shift` (Data — the shift name(s) the days held before, comma-separated), **Reason** `custom_shift_correction_reason` (Small Text), column break, **Corrected By** `custom_shift_corrected_by` (Link User), **Corrected On** `custom_shift_corrected_on` (Datetime). The report's amber Shift cell reads these.

#### 2.2.7 Attendance Fix (custom doctype) [OURS]

Bulk repair tool for a company and a period, run in a background worker on submit.

- **Submittable.** Naming series field `naming_series`, single option `AF-.YYYY.-` (AF-2026-00001). Track changes.
- Permissions: HR Manager, System Manager — full incl. submit/cancel/amend; HR User — read/report/export.

| Section | Label | Fieldname | Type | Options / default | Notes |
|---|---|---|---|---|---|
| | Series | `naming_series` | Select | `AF-.YYYY.-` | Mandatory |
| | Shift Type | `shift_type` | Link → Shift Type | — | Optional. Blank = everyone in the company, each day computed against the shift that day's punches carry, else their Default Shift. Set = only people assigned to this shift, all days computed against it. |
| | Company | `company` | Link → Company | — | Mandatory |
| | Repair Scope | `repair_scope` | Select | `All Employees` / `Selected Employees`, default All Employees | Mandatory. A legacy value `All Employees in Shift` is silently converted to `All Employees` on save. |
| (column) | Period | `period` | Select | `Month` / `Date Range`, default Month | Mandatory |
| | BS Year | `bs_year` | Int | — | Shown and mandatory when Period = Month; non-negative |
| | BS Month | `bs_month` | Select | blank, Baisakh, Jestha, Ashadh, Shrawan, Bhadra, Ashwin, Kartik, Mangsir, Poush, Magh, Falgun, Chaitra | Shown and mandatory when Period = Month |
| | From Date | `from_date` | Date (AD) | — | Mandatory when Date Range; read-only when Month (computed); in list view |
| | To Date | `to_date` | Date (AD) | — | Same |
| Who to Repair | Employees | `employees` | Table → Attendance Fix Employee | — | Shown and mandatory when scope = Selected Employees |
| | Devices (optional) | `devices` | Table MultiSelect → Attendance Fix Device | — | Limit to employees who have punches from these devices in the period. Picker shows enabled devices only. |
| Status | Status | `status` | Select | `Pending` / `Queued` / `Running` / `Fixed` / `Failed`, default Pending | Read-only, in list view |
| | Progress % | `progress_percentage` | Int | 0 | Read-only |
| | Current Step | `progress_message` | Data | — | Read-only |
| Summary | Employees Processed | `employees_processed` | Int | 0 | Read-only |
| | Stale Absent Rows Deleted | `absent_rows_deleted` | Int | 0 | Read-only |
| (column) | Attendance Created/Updated | `attendance_created_or_updated` | Int | 0 | Read-only |
| | Checkins Relinked | `checkins_relinked` | Int | 0 | Read-only |
| Log | Per-Day Log | `log` | Long Text | — | Read-only; last 500 lines kept |
| | Amended From | `amended_from` | Link → Attendance Fix | — | Standard |

**Child: Attendance Fix Employee** — Employee (Link, mandatory), Name `employee_name` (fetched, read-only), Department `department` (fetched, read-only), Company `company` (fetched, read-only). Employee picker: Active employees of the chosen company.

**Child: Attendance Fix Device** — Device `device` (Link → Biometric Device, mandatory).

Behaviour in 2.7.4.

#### 2.2.8 Attendance Correction Log (custom doctype) [OURS]

One immutable row per hand correction of a day's attendance, written in the same transaction as the correction.

- Not submittable. Naming `ACL-.#####`. Title field `employee_name`. Sort by `done_on` desc. **No "New"** (in_create: entries are only created by code). Track changes off.
- Permissions: System Manager — read, report, export, **delete**; HR Manager and HR User — read, report, export. Nobody has write.
- Validate: any save of an existing entry is refused ("A correction log entry cannot be changed.") except during a patch.

| Section | Label | Fieldname | Type | Options | Notes |
|---|---|---|---|---|---|
| | Employee | `employee` | Link → Employee | | read-only, list view, standard filter, indexed |
| | Employee Name | `employee_name` | Data | | read-only, list view |
| | Company | `company` | Link → Company | | read-only, standard filter |
| (column) | Attendance Date | `attendance_date` | Date | | read-only, list view, standard filter, indexed |
| | Correction | `correction_type` | Select | `Punch Time Edited`, `Punch Added`, `Punch Deleted`, `Shift Changed`, `Re-marked`, `Replacement Leave`, `Leave Given` | read-only, list view, standard filter |
| | Made From | `source` | Select | `Monthly Attendance BS`, `Employee Checkin Form` | read-only, standard filter |
| Change | Before | `old_value` | Data | | read-only, list view |
| (column) | After | `new_value` | Data | | read-only, list view |
| | Reason | `reason` | Small Text | | read-only |
| Done By | User | `done_by` | Link → User | | read-only, standard filter |
| | Name | `done_by_name` | Data | | read-only (user's full name) |
| (column) | On | `done_on` | Datetime | | read-only, list view |
| Records | Attendance | `attendance` | **Data** | | Names as they were at the time — a correction rebuilds attendance, so an old entry may name a row that no longer exists (hence Data, not Link) |
| | Employee Checkin | `employee_checkin` | Data | | |
| (column) | Shift Assignment | `shift_assignment` | Data | | |
| | Leave Application | `leave_application` | Data | | |

List view indicator colour by Correction: Punch Time Edited orange, Punch Added blue, Punch Deleted red, Shift Changed purple, Re-marked gray, Replacement Leave green, Leave Given cyan; clicking the indicator filters by that type.

`Replacement Leave` entries are written when a correction grants/tops up/takes back replacement leave (**04**); `Leave Given` by the Give Leave dialog (**05**). A one-off back-fill created one entry per already-stamped punch (Punch Time Edited if it had a device time, else Punch Added) and per stamped Shift Assignment, skipping any already logged.

#### 2.2.9 Field Duty (custom doctype) [OURS]

Who was away from the office on official work, which day, from when to when, where. Those hours count as time at work.

- **Submittable.** Naming `FD-#####` (format expression `FD-{#####}`). Title field `reason`. Track changes.
- Permissions: HR Manager, System Manager — full incl. submit/cancel/amend; HR User — read/report/export.

| Section | Label | Fieldname | Type | Notes |
|---|---|---|---|---|
| | Company | `company` | Link → Company | Mandatory, list view, standard filter |
| (column) | Reason | `reason` | Small Text | Mandatory. "What the work was, for the whole sheet. A row's own Purpose says more." |
| Who, When | Rows | `rows` | Table → Field Duty Row | Mandatory |
| Result (shown once submitted/cancelled) | Attendance Rows Updated | `attendance_updated` | Int | Read-only, no copy |
| | Amended From | `amended_from` | Link → Field Duty | Standard |

**Child: Field Duty Row**

| Label | Fieldname | Type | Notes |
|---|---|---|---|
| Employee | `employee` | Link → Employee | Mandatory |
| Name | `employee_name` | Data | Fetched, read-only |
| Date | `duty_date` | Date (AD) | Mandatory |
| From | `from_time` | Time | Mandatory. "When they left for the work (or started it, if they went straight there)." |
| To | `to_time` | Time | Mandatory. "When the work ended. Counted as time at work even with no punch." |
| Place | `place` | Data | |
| Purpose | `purpose` | Data | |
| Attendance | `attendance` | Link → Attendance | Read-only, no copy. The Attendance this duty created for a day with no punch. |

Behaviour in 2.12.

---

### 2.3 Ingest endpoints

All four bridge-facing endpoints and the ADMS handler gate on the same check.

#### 2.3.1 Device gate — `assert_known_device(serial)` [OURS]

- Trim the serial. Empty → write an Error Log titled "Biometric Device Rejected" ("Empty device serial in request.") and raise a permission error (HTTP 403) "Device serial is required."
- Look up a Biometric Device with `device_serial` = serial **and** `enabled` = 1. None → Error Log "Biometric Device Rejected" ("Unregistered or disabled device serial: '…'") and 403 "Device serial {serial} is not registered or is disabled."
- Returns the device record name.

Consequence: disabling a device or changing its serial makes its punches 403; the bridge keeps them queued (they are not lost). Changing a device's company re-targets which employees its numbers resolve to (future punches only).

#### 2.3.2 Bridge push — `receive_attendance(attendance_data, device_identifier)` [OURS]

Whitelisted, POST only, requires an authenticated user (the bridge uses an API key/secret of a dedicated user; the bridge's setup notes ask for Employee Checkin create and Biometric Device read/write, though the server writes with permission checks bypassed).

1. Device gate on `device_identifier` (403 on failure).
2. `attendance_data` may be a JSON string or a list. Invalid JSON → "attendance_data must be a valid JSON array". Not a list → "attendance_data must be a list of records". Each element must be an object → "Each record must be a dict with 'user_id' and 'timestamp'", and contain both keys → "Each record must have 'user_id' and 'timestamp' keys".
3. Returns the result of `process_attendance_records` (2.4).

Payload example: `{"device_identifier": "CKUX201960123", "attendance_data": [{"user_id": "17", "timestamp": "2026-11-20 09:02:41"}, {"user_id": "17", "timestamp": "2026-11-20 17:08:05"}]}`.

#### 2.3.3 ZKTeco ADMS push — `/iclock/*` [OURS]

A website page renderer (Frappe `page_renderer` hook) that claims the path `iclock` and anything under `iclock/`. It is unauthenticated (devices cannot log in); the serial gate is the only protection. The internal handoff notes call it "an unused open door": the live path is the bridge.

Every response is plain text, HTTP 200 — even on errors — so a misbehaving device does not retry-storm. Every hit is logged to a dedicated `iclock` log file (method, endpoint, SN, query string).

| Request | Response |
|---|---|
| `GET /iclock/cdata?SN=<sn>` (handshake) | A config block, exactly: `GET OPTION FROM: <sn>` / `ATTLOGStamp=9999` / `OperLogStamp=9999` / `AttPhotoStamp=None` / `ErrorDelay=30` / `Delay=10` / `TransTimes=00:00;14:05` / `TransInterval=1` / `TransFlag=TransData AttLog OpLog` / `Realtime=1` / `Encrypt=None` (one per line). Stamp 9999 tells the device to upload everything it holds. Not gated by serial. |
| `POST /iclock/cdata?SN=<sn>&table=ATTLOG` (table name case-insensitive, `table` or `Table`) | Body is tab-separated lines; field 1 = user ID, field 2 = timestamp; other fields ignored. Blank lines skipped; lines with fewer than 2 fields or an empty user/timestamp counted as skipped. Unknown/disabled serial → logged warning, Error Log via the gate, response `OK: 0` — **the device believes the data was delivered and will not resend it**. Otherwise the records go to `process_attendance_records` with the SN as device identifier, the transaction is committed, response `OK: <synced count>`. |
| `POST cdata` with any other table (OPERLOG, USER, BIODATA, FINGERPRINT…) | `OK` (acknowledged, ignored) |
| `GET /iclock/getrequest` | `OK` (no commands are ever sent to ADMS devices) |
| `/iclock/ping`, `/iclock/devicecmd`, `/iclock/fdata`, any other path | `OK` |
| Any exception | Logged, Error Log "ZKTeco ADMS handler error" with endpoint, query string, first 2000 chars of body and traceback; response `OK` so the device clears its queue |

#### 2.3.4 Heartbeat ping — `ping(device_serial)` [OURS]

Whitelisted, POST, authenticated. The bridge calls it every sync cycle whether or not there were new punches. Device gate, then set `last_contact_time` = now (without touching `modified`), commit, return `{ok: true, device: <name>}`. This is what lets the heartbeat job tell "bridge alive, device quiet" from "bridge dead".

#### 2.3.5 Command tunnel [OURS]

- `poll_commands(device_serial, max_commands=5)` — whitelisted, GET or POST. Device gate. Take up to `max_commands` **Pending** commands for that device, oldest `requested_at` first. For each, claim it atomically: a single conditional update "set status Running, started_at now, attempts + 1, where name = X and status = Pending"; only if exactly one row changed is it returned (so two bridge processes never get the same command). Commit. Returns `{device, commands: [{name, command_type, payload}]}`, where payload is the parsed JSON, `{}` when empty, or `{"raw": "<text>"}` when not valid JSON.
- `report_command_result(device_serial, command, status, result=None)` — whitelisted, POST. Status must be `Done` or `Failed` ("status must be 'Done' or 'Failed'."). Device gate. Command must exist ("Command X not found.") and belong to the calling device (permission error "Command X does not belong to device Y."). If the command is already Done/Failed → return `{name, status, no_op: true}` without changes (idempotent re-reports). Otherwise set status, result (empty string if none), completed_at = now; commit.
- `enqueue_command(device, command_type, payload=None)` — whitelisted desk helper. Type must be `force_sync` or `test_connection` ("Unsupported command_type …"). Payload string kept as is, object serialised to JSON. Inserted **with** permission checks (the user needs create on Biometric Device Command). Commits, returns the name.

#### 2.3.6 The K40 Bridge (Windows application, shipped in the same repository) [OURS]

Re-implementers need its contract, not its internals:

- Tray/desktop app on a site PC; reads punches from ZKTeco devices (TCP 4370), Hikvision devices (ISAPI HTTP) or HTMS-86/HAMS Access `.mdb` files; keeps a local store of already-synced punches.
- Sync interval configurable (default once a day; 2-minute near-real-time possible). "Force Sync All / Selected" buttons locally; the server's `force_sync` command triggers the same.
- Pushes new punches in batches of **100** to `receive_attendance`, timestamps formatted `YYYY-MM-DD HH:MM:SS`, `device_identifier` = configured serial. It identifies each record's outcome by the id `"{user_id}_{timestamp}"` in the response lists: `synced_punches` (stored), `skipped_punches` (permanent business reason — stop resending), `failed_punches` (transient — retry). If a record is in none of the lists (older server) it is taken as synced only when the response has 0 errors and synced ≥ batch size, else retried.
- Calls the heartbeat ping every cycle; polls `poll_commands` every **30 seconds** in a separate loop and reports results.
- Known data hazard (bridge warns): an HTMS install can hold one employee number for several people; the server would attribute the punch to whoever holds that Attendance Device ID in the device's company.

---

### 2.4 From punches to Employee Checkin — `process_attendance_records(records, device_identifier)` [OURS]

Called by `receive_attendance` and by the ADMS handler. Input: list of `{user_id, timestamp}`.

#### 2.4.1 Steps

1. Empty input → returns success with all counts 0 and message "No attendance records to process".
2. If a device identifier is given, read the Biometric Device with that serial (no enabled filter — the gate already ran): its name, company and duplicate threshold. Threshold = the device's value if not null, else 60 seconds. No device row → no company filter and no allow-list (legacy behaviour).
3. For each record: trim `user_id` and `timestamp` (both as strings); if either is empty the record is **silently dropped** (not counted). Parse the timestamp with formats `YYYY-MM-DD HH:MM:SS`, then `YYYY-MM-DDTHH:MM:SS`, then ISO-8601. Unparseable → counted as **skipped** with detail "Invalid timestamp: …" (permanent). Group parsed records by (user_id, calendar date of the timestamp).
4. For each group, under its own savepoint:
   - Resolve the employee (2.4.2). None → roll back the savepoint, count every record in the group as **skipped**, detail "Employee not found having ID: {id} (company {company}) in device {serial}".
   - Merge and store (2.4.3). Count the group's records as **synced** (note: records dropped as near-duplicates still count as synced — they are "delivered").
   - Any exception → roll back the savepoint, count the group as **failed** (+1 error per group), detail "{id}: {first 100 chars of error}", Error Log "Biometric Processing Error" with device ID, date and error.
5. If a device identifier was given, update the device: `last_sync_time` = now and `total_synced` += synced count (this happens even when 0 were synced).
6. Commit (the function always commits — tests and callers must not rely on rollback).
7. Return `{success: true, synced, errors, skipped, message: "Synced N punches, S skipped, E errors.", error_details: first 10, synced_punches, failed_punches, skipped_punches}` where the three lists hold the `"{user_id}_{timestamp}"` ids.

#### 2.4.2 Which employee a punch belongs to — two steps, in this order

1. An Employee whose `attendance_device_id` = user ID **and** whose company = the device's company (if the device has no company: any company). This always wins.
2. Only on a miss: the device's **Allowed Employees** list. A row whose Device User ID equals the user ID wins (first such row). Otherwise, among rows with a **blank** Device User ID, an employee whose own Attendance Device ID equals the user ID.

Because step 2 is only reached when step 1 found nobody, a visitor can never shadow a host-company employee; together with the device's save validation and the per-company uniqueness on Employee, the match is unambiguous by construction. The employee's own current company is stamped on the check-in (`custom_company`), not the device's — so a visitor's punch carries the visitor's company.

Changing an employee's Attendance Device ID or company re-routes future punches only; stored check-ins keep their employee.

#### 2.4.3 Merge, de-duplicate, label

For the employee and date:

1. Read the day's existing check-ins (00:00:00 to 23:59:59.999999).
2. **Existing rows are always kept.** Walk the new timestamps in ascending order (exact repeats inside the batch collapsed first). Skip a new timestamp if it equals an existing row's time, or if the threshold is > 0 and it lies **strictly less than** `threshold` seconds from any punch already kept for the day (existing rows or new punches accepted earlier in this walk). Threshold 0 = only exact duplicates dropped.
3. Sort all kept times. Label by position: 1st IN, 2nd OUT, 3rd IN, … — **nothing forced**. An odd day therefore ends on IN, which shows at a glance that a punch is missing (client, 2026-10-15: "we do in out in"). Existing rows whose label differs are relabelled; new rows are inserted with: employee, employee name, `custom_company` = employee's company, time, label, `skip_auto_attendance` = 0, `device_id` = device serial. While inserting, a request-wide flag ("in biometric day reconcile") suppresses our per-check-in hooks (2.5), so the day is handled once, not per punch.
4. Run `sync_day(employee, date)` once for the day (2.6).

Why plain alternation is safe: every Shift Type is configured with HRMS's "Alternating entries as IN and OUT during the same shift", where HRMS takes the first punch as in and the last as out whatever the labels say. The labels are for people (the Attendance form's check-in log, the digest). A one-off migration relabelled all existing punches the same way (per employee per calendar date, ordered by time then name). Earlier the last punch was forced to OUT; that is gone.

#### 2.4.4 Worked examples

*De-duplication* (threshold 60 s). Batch for user 9901 on 2026-06-08: 09:00:01, 09:00:03, 09:00:05, 17:30:00, 17:30:02. Kept: 09:00:01 (IN), 17:30:00 (OUT). Re-sending the same batch inserts nothing. A later punch at 09:02:00 (119 s after 09:00:01) is kept → the day reads IN 09:00:01, OUT 09:02:00, IN 17:30:00 (odd, ends IN). A punch exactly 60 s after a kept one is kept (the test is "less than").

*Late-arriving punch.* Day already holds 09:00 IN, 13:00 OUT, 14:00 IN, 17:05 OUT. A punch at 08:30 arrives days later → IN 08:30, OUT 09:00, IN 13:00, OUT 14:00, IN 17:05.

*Cross-company.* Work number 9901 exists in company A and company B. A punch from A's device lands on A's employee only; the same number from B's device lands on B's employee.

---

### 2.5 Check-ins entered, edited or deleted outside the device pipeline [OURS]

Four Employee Checkin document hooks keep the day consistent for punches made on the desk form, through the REST API, by Data Import or by mobile apps. All four do nothing when the "in biometric day reconcile" flag is set (device pipeline and our own correction code set it) or when employee/time are missing. HRMS's auto attendance links punches with a direct query and fires no hooks.

| Event | Rule |
|---|---|
| **before_validate** | Only for an existing punch that is linked to an attendance and whose time changed. HRMS refuses any time change on a linked punch ("Please cancel the attendance before modifying time"). If every affected day (old date and new date) may be re-marked (passes the guards of 2.11.4: past, not paid, not a leave day, has a non-overnight rostered shift), the link is dropped so HRMS lets the move through; the day is rebuilt in on_update. If a day is inside a submitted salary slip, the save is refused with the *Payroll Already Submitted* message (more useful than HRMS's "cancel the attendance"). Otherwise (leave day, today, no shift) the link stays and HRMS's refusal stands. |
| **after_insert** | Relabel the day's alternation (overriding the log type the user picked). If the punch carries a `device_id` (a device punch that came through another door, e.g. HRMS's own check-in API) or its date is today or later → `sync_day` only. Otherwise it is a **hand entry on a past day**: stamp it (Corrected by HR, Device Time blank, reason "Added on Employee Checkin form", user, now), re-mark the day (2.11.6) with the note "Punch HH:MM:SS added on Employee Checkin {name}.", then write a Correction Log row (Punch Added, source Employee Checkin Form, before blank, after HH:MM:SS). |
| **on_update** | Skipped on insert. Only when `time` or `log_type` changed. Affected days = new date plus the old date. **Log type only**: relabel and `sync_day` each day (the alternation wins, so a manual label change is undone). **Time changed**: stamp the punch (Device Time = its time before this edit, unless it was already corrected, in which case the first device reading is kept; reason "Edited on Employee Checkin form"), relabel and re-mark each affected day with the note "Punch {name} moved on the Employee Checkin form: {old} → {new}.", then log Punch Time Edited (before/after as full date-times). Note: a device punch edited by hand is treated as a correction. |
| **after_delete** | Relabel and re-mark the day with the note "Punch HH:MM:SS ({name}) deleted on the Employee Checkin form.", then log Punch Deleted (before = clock time, after blank, reason "Deleted on Employee Checkin form"). |

"Re-mark the day" falls back to `sync_day` whenever the correction module refuses the day (2.11.6).

---

### 2.6 `sync_day` and `refresh_attendance_values` — refreshing numbers, never status [OURS]

`sync_day(employee, date)` runs after every device push group, after desk entries on today/device punches, and as the fallback for refused corrections.

1. First apply policy 3.4 for a saved leave day (`half_day_if_came_in`, 2.9.4) — **today included**.
2. Today or a future date → stop (today belongs to HRMS's realtime auto attendance).
3. Find the day's Attendance with status **Present or Half Day** and docstatus draft or submitted. None (no row, Absent, On Leave, Work From Home) → stop: creating rows and changing status is the repair tools' job.
4. Read the day's check-ins. Link every unlinked one to that row (HRMS helper) and clear its `skip_auto_attendance` flag.
5. Shift = the row's shift; else the most frequent shift among the day's check-ins; else the employee's Default Shift. None → stop.
6. `refresh_attendance_values(row, shift, check-ins)`:
   - Prepare check-ins: include skipped ones; any check-in missing `shift` or `shift_actual_end` gets HRMS's shift fetch run and saved; keep only those whose shift = this shift.
   - Run HRMS `ShiftType.get_attendance` on them [HRMS] → working hours, late-entry flag, early-exit flag, in time, out time (its status is discarded).
   - Round working hours to the Attendance field's own precision (1 decimal on older HRMS 15.x, 2 on later) **before comparing and before writing**. (Bug fixed: comparing an unrounded 8.32 against a stored 8.3 rewrote every row on every pass and never converged.)
   - Write only changed values among: working hours, HRMS late-entry and early-exit flags, in time, out time. If in or out time changed, also recompute the four deviation fields (2.9.3) using field-duty effective times (2.12) and the half-day-leave rule.
   - Written directly to the database — works on submitted rows and does **not** run validate. So a changed in-time does **not** re-run the >2 h late rule or the holiday flag. Use Repair / a correction to re-decide status.

*Worked example* (from the test suite). 09:00–17:00 shift. Punches 09:10 and 13:00 exist; a submitted Present row has in 09:10, out 13:00, hours 3.83. The device later pushes 17:20. Result: still Present, still submitted, out 17:20, hours 8.17 (8.2 at one-decimal precision), Late Exit 1200 s (20 min), 3 punches linked to the row.

---

### 2.7 Turning check-ins into Attendance

#### 2.7.1 Stock HRMS auto attendance [HRMS — relied on, unchanged]

Runs hourly (HRMS's own scheduler entry) for every Shift Type with **Enable Auto Attendance** ticked and both **Process Attendance After** and **Last Sync of Checkin** set (or auto-update last sync on). It takes unlinked, non-skipped check-ins whose shift has ended before last sync, computes status/hours with `get_attendance` (Absent / Half Day by the Shift Type's working-hour thresholds, else Present — see **03**), skips holidays unless "mark auto attendance on holidays" (holiday list = **Shift Type's list first**), creates a **submitted** Attendance in one step (insert + submit, so `validate` and `before_submit` run but **`before_save` does not** — which is why all our Attendance hooks are on `validate`), links the punches, and marks Absent every assigned employee-day with no attendance between Process Attendance After and last sync. On any validation error it permanently sets `skip_auto_attendance` on the punches (the "poison" our self-heal clears).

Our influence on it: the Attendance validate hooks (2.9) and a runtime patch making a check-in window of 0 mean "to the edge of the calendar day" for day shifts (**03**). With a whole-day window, the day is processed once last sync passes midnight, not at shift end.

Expected Shift Type configuration (see **03**): determine check-in/out = "Alternating entries as IN and OUT during the same shift", working hours = first check-in to last check-out.

#### 2.7.2 The shared per-day primitive — `reconcile_employee_day` [OURS]

Used by Attendance Fix, self-heal, Repair from Check-ins, the punch-correction rebuild, Field Duty (indirectly) and leave cancel. Inputs: shift (may be none), employee, date, a set of holiday dates to skip, counters, log lines, `include_skipped` (also use poisoned check-ins) and `mark_absent_when_no_checkins`.

| Situation | Action |
|---|---|
| Date in the holiday set | Do nothing |
| No check-ins, attendance exists (any status, draft or submitted) | Leave it (HR may have entered it) |
| No check-ins, no attendance, `mark_absent_when_no_checkins` on | Mark **Absent** via HRMS's `mark_attendance` (with the shift if any); counter + log "marked Absent (no checkins)" |
| No check-ins, no attendance, flag off | Do nothing |
| Check-ins, attendance exists and is **not Absent** | If On Leave: apply policy 3.4 (`half_day_if_came_in`); if it became Half Day, count + log. Link orphan check-ins (count "relinked"). If status Present/Half Day and a shift is known: `refresh_attendance_values` (count if changed). Status never otherwise changed. |
| Check-ins, attendance Absent or none, **no shift** | Keep what exists; log "punches carry no shift and the employee has no Default Shift" |
| Check-ins, Absent/none, shift known | Prepare check-ins for the shift (fetch shift where missing; drop skipped ones unless `include_skipped`; keep only those resolving to this shift). None left → keep the existing row, log "no checkins resolvable to this shift" (evidence is never deleted without a replacement). Otherwise: cancel and delete the Absent row (counter "absent rows deleted"); compute with HRMS `get_attendance`; create a submitted Attendance with HRMS `mark_attendance_and_link_log` (all Attendance validate hooks run); fill posting date if that field exists; clear the skip flag on the linked punches; log "created {name} ({status}, hours=…)". If HRMS rejected it (it swallows the validation error and poisons the punches with a comment), log "attendance creation rejected by HRMS — see checkin comments". |

#### 2.7.3 Nightly self-heal — `heal_unlinked_checkins` [OURS]

Scheduler: **daily_long** (midnight, long queue). Reason: stock auto attendance gives each (employee, day) exactly one attempt and fails permanently and silently when (F1) the device was offline and punches arrived after HRMS had already marked the day Absent (duplicate-attendance error → punches poisoned), (F2) any validation error poisons the punches, (F3) punches were stored before the employee had a shift assignment, so they carry no shift and are never selected.

1. Window: from 00:00 of (today − **45** days) up to, but excluding, 00:00 today.
2. Groups: distinct (employee, calendar date) having at least one check-in with **no attendance link** in the window, ordered by date then employee, at most **3000** groups per run (sized for ~265 employees × a ten-day outage; the rest drain the next night).
3. For each group, resolve the shift: the most frequent shift among that day's check-ins, else the employee's Default Shift. **Skip** the group unless: a shift was found; it has auto attendance enabled; it has a last-sync time; the date is on/after its Process Attendance After (if set); and the shift's day window has closed — shift end on that date (+1 day for overnight) plus the check-out allowance after shift end (with the whole-day rule: 0 = to 23:59:59) is **before** the shift's last-sync time. This keeps self-heal from racing the realtime flow.
4. Run `reconcile_employee_day` with `include_skipped` = yes, `mark_absent_when_no_checkins` = **no** (self-heal never marks anyone Absent — that is HRMS's job), and **no holiday skip** (punches on holidays still count). Per-group savepoint; on error roll back, Error Log "Attendance self-heal failed: {employee} {date}", continue.
5. Commit. If anything was created/updated/relinked or failed, write a summary line plus every per-day line to the `biometric` log.

Edge: self-heal only visits days with **unlinked** punches; a day whose punches are all linked but whose values are stale is not revisited (use Repair).

Holiday consequence: HRMS never auto-marks holidays (with the usual setting), so holiday work becomes attendance only through self-heal, Repair from Check-ins, a correction, or hand entry — not Attendance Fix (which skips holidays).

#### 2.7.4 Attendance Fix — bulk repair [OURS]

**Form behaviour (client script):**
- New document with Period = Month and no month chosen → fills BS Year and BS Month with the **current BS month** and From/To Date with its AD first/last day (server call). Changing Period to Month, or BS Year / BS Month, refreshes the dates.
- Draft with scope Selected Employees → button **Add Employees**: requires Company and dates; fetches every employee of the company employed in the period (and on the shift, if one is picked), adds those not already listed, alert "Added N employee(s). Remove the ones you do not want."
- Submitted: headline by status — Queued (orange) "Reconciliation is queued…", Running (orange) with a live progress bar and "Processing: {current step}", Fixed (green) "Fixed: N attendance row(s), N checkin(s) relinked, N stale Absent row(s) deleted.", Failed (red) "Reconciliation failed — see the Log field". The form listens to a realtime event `attendance_fix_progress` and reloads every 5 s while Running.

**Validate:**
1. Legacy scope value converted.
2. Month mode: BS Year and BS Month required ("Pick the BS Year and BS Month."); From/To = AD first and last day of that BS month, recomputed on the server so they can never disagree with the month shown. Unknown month → "{month} {year} is not a BS month the calendar knows."
3. From and To required ("Set From Date and To Date, or pick a BS Month."); From ≤ To.
4. Selected Employees: at least one row ("Add at least one employee, or set Repair Scope to All Employees."); no duplicates ("Row N: X is listed more than once."); all must belong to the Company (refused, listing up to 8 names); if a Shift Type is picked, employees not assigned to it (HRMS's assigned-employees helper on From Date, counting default shift) get an orange **warning** (not a block): they will be processed but their check-ins will not resolve to this shift, so nothing will change for them.

**On submit:** set status Queued and enqueue the worker on the **long** queue (timeout 4 hours) after commit. Never runs in the web request — a wide range fires every Attendance hook tens of thousands of times. **On cancel:** status back to Pending (nothing done by the run is undone).

**Worker:**
1. Runs as Administrator; skips if the document is no longer submitted or its status is not Queued/Running (no double runs). Sets Running, commits. Audit trail credits the document's owner.
2. Employees:
   - Selected Employees → exactly the listed names (not intersected with the shift roster — a lapsed assignment is exactly who a targeted repair is for).
   - All Employees with a Shift Type → employees assigned to it (or with it as default shift) on From Date.
   - All Employees without → the company's employees employed in the period.
   - Then, for every mode: keep only employees of the company **employed in the period** — status not Inactive, joined on/before To Date, and either Active or relieved on/after From Date.
   - If devices were chosen: keep only employees with at least one check-in in the period whose `device_id` is one of those devices' serials.
3. Each employee's dates are clipped to employment: from max(From, joining date) to min(To, relieving date). (Without it, a month run on a new joiner marks Absent before they existed, which HRMS rejects.)
4. Holidays: the employee's own holiday list, else the company's default holiday list (not the Shift Type's list) — those dates are skipped entirely.
5. For each employee and date, under a savepoint: shift = the picked Shift Type, else resolved per day as in self-heal (majority of that day's check-in shifts, else Default Shift). Run `reconcile_employee_day` with `include_skipped` = **no** and `mark_absent_when_no_checkins` = **yes**. On error: roll back that day, log "{employee} {date}: SKIPPED — {error}", Error Log, continue.
6. Progress: per employee and every 10 days processed, write % and message and publish the realtime event to the owner.
7. Finish: write counters and the last 500 log lines, status **Fixed**, commit. Fatal error outside the per-day loop: roll back, status **Failed**, append "FATAL:" + last 4000 chars of traceback to the log, Error Log, re-raise.

Important consequences: Attendance Fix is the **only** path that creates Absent rows from empty days; it skips holidays, so it never creates holiday-work attendance; it does not use poisoned (skipped) check-ins.

*Example.* HR picks Company NGI, Month, BS 2083 Kartik (AD 2026-10-18 → 2026-11-16), All Employees, no shift. For employee E joined 2026-11-01: days 1–16 Nov only. 3 Nov: punches 08:57 and 17:04, an Absent row exists → Absent deleted, Present created (hours 8.1). 4 Nov: no punches, no row → Absent. 5 Nov is a holiday on E's list → skipped.

#### 2.7.5 Repair from Check-ins — one day, from the Attendance form [OURS]

Button **Repair from Check-ins** on any saved, non-cancelled Attendance with employee and date. Confirm: "Rebuild attendance for {name} on {date} from the day's check-ins? Working hours, in/out and the late/early fields are recomputed. A stale **Absent** row with punches against it is replaced."

Server `repair_attendance_day(employee, date)`: HR Manager or System Manager only. Employee must exist. Shift = most frequent shift of that day's check-ins, else Default Shift; none → *No Shift* error ("…no rules to compute attendance against. Assign a shift and try again."). Then `reconcile_employee_day` with **no shift gates** (unlike self-heal — a human has made that judgement), **no holiday skip**, `include_skipped` = yes, `mark_absent_when_no_checkins` = **no** (creating an Absent from an empty day is a payroll decision). Under a savepoint; errors roll back, are logged and re-raised. Returns changed?, replaced? (the row name changed — a stale Absent was deleted and rebuilt), shift, before/after (status, hours), counters and log.

UI result: nothing changed → green alert "Already correct — nothing to change." Otherwise a dialog "Attendance repaired" with Shift, Before (status · hours or "no attendance row"), After, "N check-in(s) relinked", "stale Absent row replaced", and the log lines. If the row was replaced the form navigates to the new Attendance, else reloads.

Note the shift source differs from the correction tool (2.11): Repair uses the punches' resolved shift / Default Shift; the correction uses the **roster** (dated Shift Assignment, else Default Shift).

#### 2.7.6 Hand entry and Data Import

Attendance can be keyed or imported. It passes through all validate hooks (2.9): the shift is filled from the roster, deviations computed from the typed in/out, the late rule applied. HRMS does not derive working hours from typed in/out times, so hand rows carry 0 hours unless typed.

#### 2.7.7 Attendance form additions [OURS]

- **Checkin Log**: under the Status field (or the date field), a table of the day's Employee Checkins in time order — "Checkin" (green indicator) for IN, "Checkout" (orange) for OUT, the time as a link to the check-in. "No Employee Checkin records for this date." when none. Re-rendered when employee or date changes.
- **Repair from Check-ins** button (2.7.5).

---

### 2.8 Order of hooks on Attendance

On every Attendance save/submit-on-create, in this order:

1. The app's generic audit-trail handlers (cross-cutting, **09**).
2. **[HRMS]** Attendance controller `validate`: date not in future / before joining, one row per employee per day (half-day-leave exceptions), overlapping shifts, employee status, and `check_leave_record`: an approved, submitted Leave Application covering the date sets `leave_type`, `leave_application` and status **On Leave** (or **Half Day** on the leave's half-day date).
3. **[OURS]** in registration order:
   1. `set_holiday_flag` — tick Worked on Holiday (**04**).
   2. `mark_present_if_on_duty` — field duty (2.12).
   3. `set_shift_deviation_fields` (2.9.2).
   4. `enforce_late_arrival_half_day` (2.9.5).
   5. `half_day_when_working_on_leave` (2.9.4).
4. The app-wide numbering engine (wildcard validate, **01**).

On **Update after Submit** (only Late Excused / its reason are editable after submit): `check_late_excuse_change` (before) then `apply_late_excuse_change` (on) — 2.10.

Why `validate` and never `before_save`: HRMS auto attendance and our creators insert Attendance already submitted, and on that path Frappe runs `before_submit`, not `before_save`.

---

### 2.9 Attendance rules

#### 2.9.1 Is it standard? Summary

| Rule | Owner |
|---|---|
| Leave → On Leave / Half Day | [HRMS] |
| Status from working-hour thresholds | [HRMS] (thresholds are Shift Type settings, **03**) |
| Shift filled from roster on any Attendance | [OURS] |
| Four deviation fields, minute flooring, half-day-leave halves, early-closure end | [OURS] |
| >N hours late = Half Day (half absent) | [OURS], policy 1.2 |
| Came in on leave = Half Day (other half Present, leave kept) | [OURS], policy 3.4 |
| Field duty day is Present | [OURS] |
| Late Excused waiver | [OURS] |

#### 2.9.2 `set_shift_deviation_fields` (validate)

1. Reset the four deviation fields to 0.
2. If the row has no shift but has employee and date, fill the shift from the **roster** for that date: the latest-starting submitted, Active Shift Assignment covering the date, else the employee's Default Shift. (Hand-made rows arrive with no shift; without one every deviation stays 0 and late time, meals and the half-day rule silently read nothing.)
3. No shift → stop.
4. Effective times = punches widened by field duty (2.12). Compute the four values (2.9.3) with the row's company (for early closure) and half-day flag = "status is Half Day **and** a leave type or leave application is set".
5. Errors are logged ("Error calculating shift deviation for Attendance …"), never raised.

Edge (code as written): this hook runs before the "came in on leave" hook, so on the very save where On Leave becomes Half Day the deviations are measured against the whole shift (the half-day flag was still false). The direct-write path of policy 3.4 (2.9.4) re-measures with the halves.

#### 2.9.3 The deviation formula — `compute_shift_deviations` [OURS]

Inputs: shift (start, end), date, in time, out time, company, half-day flag.

- shift start = date + start time; shift end = date + end time (+1 day if end < start).
- **Flooring**: every deviation is whole minutes with the seconds dropped, stored in seconds: `floor(seconds / 60) × 60`. 30 min 59 s → 1800; 59 s → 0. (HR, 2026-11-02: "if 1.45 min late then we have to take 1 min"; it used to round to nearest, so 09:34:34 read 35 min late where HR's sheet said 34.)
- Owed window: full day = [shift start, shift end].
- **In**: diff = in − owed start. > 0 → Late Entry = floor(diff); < 0 → Early Entry = floor(|diff|).
- **Out**: closed-at = the closing time of a submitted Shift Early Closure for this company/shift/date (**03**), else shift end; for the first half of a half-day leave, closed-at = min(closed-at, owed end). If out > **shift end** → Late Exit = floor(out − shift end) (overtime always counts from the normal end, never from a closing time). Else if out < closed-at → Early Exit = floor(closed-at − out). Leaving between closed-at and shift end is neither.
- Only one of each pair is non-zero.
- **Half-day leave** (flag true and at least one of in/out present) [HR, 2026-11-05]: every shift has a 30-minute break starting exactly at its midpoint: break start = shift start + (shift end − shift start)/2, break end = break start + 30 min (9–17 → 13:00–13:30; 6–14 → 10:00–10:30; 12–20 → 16:00–16:30). Measure twice — first half: owed [shift start, break start]; second half: owed from break end to shift end. Cost = Late Entry + Early Exit. Take the half with the lower cost; first half on a tie. A late-arrival half day (no leave on it) is not a half-day leave and is measured against the whole shift.

*Worked examples:*

| Shift | In | Out | Flags | Result |
|---|---|---|---|---|
| 09:00–17:00 | 09:20:45 | 16:30:00 | full day | Late Entry 1200 s (20 min), Early Exit 1800 s, others 0 |
| 09:00–17:00 | 08:50 | 17:20 | full day | Early Entry 600, Late Exit 1200 |
| 09:00–17:00, early closure at 14:00 | 09:00 | 13:30 | full day | Early Exit 1800 (from 14:00, not 17:00) |
| 09:00–17:00, early closure at 14:00 | 09:00 | 15:00 | full day | Early Exit 0, Late Exit 0 |
| 09:00–17:00 | 13:50 | 17:00 | half-day leave | First half: late 4 h 50 m = 17400, cost 17400. Second half (owed 13:30–17:00): late 1200, early 0, cost 1200 → **Late Entry 1200 s** |
| 12:00–20:00 | 15:03 | 18:28 | half-day leave | First half (12:00–16:00): late 10980 s, cost 10980. Second half (16:30–20:00): Early Entry 87 min, Early Exit 92 min = 5520, cost 5520 → second half: **Early Entry 5220, Early Exit 5520** |
| 09:00–17:00 | 09:00 | 12:30 | half-day leave | First half (owed 09:00–13:00): Early Exit 1800, cost 1800. Second half (owed 13:30–17:00): Early Entry 16200, Early Exit 16200, cost 16200 → first half: **Early Exit 1800 s** |

#### 2.9.4 Came in while on leave → Half Day (policy 3.4, client meeting 2026-09-15) [OURS]

"Reporting to office while on leave counts as a half day." HRMS forces On Leave from the leave application and never looks at punches.

- **Validate hook `half_day_when_working_on_leave`**: if status is On Leave **and** a leave application is linked **and** (the row has an in time **or** the employee has any Employee Checkin on that calendar date) **and** no submitted regular salary slip covers the date → status Half Day, Half Day Status **Present** (the half worked); the leave type is kept so payroll still deducts the leave half and the leave balance still counts the full day.
- **Direct path `half_day_if_came_in(employee, date)`** — for a leave day already saved (HRMS updates an existing row for a leave with a direct write, no hooks; and punches arriving later link without saving the row). Finds a submitted Attendance On Leave with a leave application; if the person punched that day and the day is not paid → write status Half Day, Half Day Status Present directly; re-measure the deviations with the half-day rule; add comment "Came in while on leave: Half Day, leave kept (policy 3.4)." Called from: `sync_day` (every push, today included), Leave Application on_submit, `reconcile_employee_day` (On Leave rows), the correction tools on a leave day.
- **Leave Application `on_submit`** (after HRMS has marked the days): if the application is Approved, run the direct path for every day from From to To.
- **Leave Application `on_cancel`** (after HRMS has cancelled every On Leave / Half Day attendance in the leave's dates, marking nothing in their place): for every day from From to min(To, yesterday) that has punches, under a savepoint: if the day passes the correction guards (2.11.4) and now has no attendance, rebuild it from the punches (2.11.5) with the note "Marked again from the punches after leave {name} was cancelled." Refused days are silently skipped; errors are logged ("Re-marking after leave cancel failed: …"). Days without punches stay unmarked (absence is HRMS's call); today and later are left to the day's normal marking.
- A one-off migration applied the rule to all existing submitted On Leave rows with punches.

*Example:* Leave approved for 11–13 Sep (Home Leave). The person punched in on all three days → three Half Days, other half Present, Home Leave kept on each.

#### 2.9.5 More than N hours late → Half Day (policy 1.2, client meeting 2026-09-15) [OURS]

Validate hook `enforce_late_arrival_half_day`:

1. No shift or no in time → stop.
2. Worked on Holiday ticked → stop. Holiday work is not late: there is no shift start to arrive after (client, 2026-10-15).
3. Late Excused ticked → run the **undo** (below) and stop.
4. Status already On Leave, Absent or Half Day → stop.
5. Limit = Shift Type's **Half Day If Late By (Hours)** `custom_half_day_if_late_by_hours` (**03**; default 2). ≤ 0 or blank → rule off for that shift.
6. Cutoff = date + shift start + limit hours. If in time is **strictly after** the cutoff → status **Half Day**, Half Day Status **Absent**, leave type cleared. There is no grace period. This is HRMS's "half absent": the salary slip counts a Half Day with status Absent and no leave type as half a day absent (× the half-day fraction in Payroll Settings, normally 0.5) — pay identical to half LWP but nothing reads as leave (client: "nobody took leave").
7. Errors are logged, not raised.

The comparison uses the raw in time (seconds included), while Late Entry is floored: in 11:00:30 on a 09:00 shift with limit 2 h → **Half Day** although Late Entry shows exactly 120 min.

*Examples (09:00 shift, limit 2):* in 11:00:00 → Present, Late Entry 7200 s. In 11:01 → Half Day, half absent. Limit 0 → in 13:00 stays Present.

History a re-implementer must not resurrect: an absolute "late arrival cutoff time" on the Shift Type was removed (2026-10-13) because the desk form kept filling it with the time of saving and half-dayed whole companies; a short-lived "Late Half Day" leave type was replaced by half-absent.

**Undo for an excused day** (`_undo_excused_late_half_day`): only if status is Half Day, Half Day Status Absent and no leave type (the rule's own signature — a half day with a leave type was granted, not deducted). If the Shift Type's "working hours threshold for half day" is set and the row's working hours are below it, keep the Half Day (the short hours earned it independently). Otherwise status Present, Half Day Status cleared.

---

### 2.10 Late Excuse [OURS]

Purpose: the late rules are deliberately blind (landslide on the highway, a funeral). HR can waive one day: the lateness stays recorded and visible in reports, but is not fined (**07**) and a half day caused only by lateness goes back to Present. A reason is required ("a waiver nobody has to justify is a waiver nobody can audit").

**Where HR does it:**
- On the Attendance form: tick Late Excused, type the reason, **Update** (submitted) or Save (draft). No cancel/amend needed (both fields are Allow on Submit since 2026-10-29).
- From Monthly Attendance BS: the day's **Late Excused** cell. For HR Manager/System Manager, on a day with an Attendance and some late minutes (late-in plus early-leaving minutes) or already excused, the cell reads "Excuse ✎" (or a green "✓ Excused" chip with the reason as tooltip) and opens dialog **Late Excuse**: header with name, BS date (AD date), "Late in N min, left early N min · status", explanatory note; fields **Late Excused** (Check) and **Reason for Excusing** (Small Text, shown and mandatory when ticked). Save → endpoint below → alert "Excused. Day is now {status}." / "Excuse removed. Day is now {status}." and report refresh.

**Endpoint `set_late_excuse(attendance, excused, reason)`**: HR Manager/System Manager. Cancelled attendance → "Attendance X is cancelled." Sets the tick, and the reason (trimmed) only when ticked (cleared when unticked); saves with permissions bypassed; returns the new status and tick.

**Rules on a submitted Attendance (Update after Submit):**
- Before update: only if the tick or the reason changed. Ticked with an empty reason → *Reason Needed* "Give the reason for excusing the late arrival." If a submitted regular salary slip covers the day → *Already Paid* "Salary Slip X for this day is already submitted, so excusing the lateness would not change the pay. Cancel the slip first, or settle it as a Payroll Adjustment." (A draft slip is fine: the fine is recomputed when slips are made and again on submit.)
- On update: only if the tick changed. Re-run the late rule (2.9.5) on the document (excused → undo; unexcused → the rule may demote again) and write any changed status / half-day status / leave type directly.
- On a draft, the validate hooks do the same work.

A rebuild by a correction (2.11.5) carries Late Excused and its reason onto the new row and re-applies the undo.

---

### 2.11 Correcting a day: First IN / Last OUT, shift correction, Import Punches

Problem it solves: the commonest fault is a missing punch. Before this tool HR had to leave the report, find HRMS refusing to move a linked punch, cancel the attendance, fix the punch, then run Attendance Fix. Now one step, one transaction, from the cell HR is looking at.

#### 2.11.1 UI — dialog "Correct Attendance" (Monthly Attendance BS) [OURS]

For HR Manager/System Manager, on **past** days only, the IN, OUT and Shift cells of the report carry a pencil. A missing IN/OUT shows a red "— —" ("No punch recorded. Click to add it."). Corrected punches/shifts are highlighted with the stamp text as tooltip (2.11.8). Clicking opens:

| Field | Type | Default / notes |
|---|---|---|
| (intro) | HTML | Name · BS date (AD date); "Now: IN …, OUT …, status"; explanation; link "View this day's log" (opens the Correction Log list filtered to employee and date) |
| First IN | Time | current IN |
| Last OUT | Time | current OUT |
| Shift | Link → Shift Type | current shift; picker filtered to Shift Types whose `custom_company` = the report's company |
| Same Shift Until | Date | this day. "Leave as this day for one day; up to 31 days." |
| Reason | Small Text | Mandatory. "Kept in the Attendance Correction Log, e.g. Forgot to punch out; confirmed by supervisor." |

Primary **Save Correction**. Only changed parts are sent: punches only if IN or OUT differ from the current values (then both are required — "Enter both First IN and Last OUT." — and OUT must be after IN); shift only if a shift is chosen and differs from the current one or the until-date differs from the day ("Same Shift Until cannot be before this day."). Result dialog "Day Corrected": Attendance link — status, IN → OUT; "Changed: …"; "Also re-marked: …" per other day; "Overtime: …" lines; warnings in amber with ⚠. Report refreshes.

Report toolbar buttons related to this section (HR Manager/System Manager): **Correction Log** (everyone; opens the log filtered to the report's employee/period), **Import Punches**, **Field Duty** (opens the Field Duty list). Give Leave, Close Shift Early and Early Closures belong to **05**/**03**.

#### 2.11.2 Endpoint `correct_day(employee, attendance_date, in_time, out_time, reason, shift, shift_to_date)` [OURS]

POST, HR Manager/System Manager. Entirely one transaction: any refusal rolls back everything.

1. The stamp fields must exist (and the Shift Assignment stamp fields if a shift is given), else "Attendance correction is not set up on this site yet. Run bench migrate."
2. Reason: HTML stripped, trimmed; empty → *Reason Required* "Give a reason for the correction. It is kept with the change." Employee must exist.
3. In/out: both or neither ("Enter both First IN and Last OUT, or neither."); combined with the date; OUT must be after IN ("OUT (…) must be after IN (…).").
4. Days: from the date to `shift_to_date` (only when a shift is given; default the same day). End before start → refused. More than **31** days → "A shift correction covers at most 31 days. Use the Shift Roster for longer periods."
5. Guards for every day: past (2.11.4) and not paid. Read each day's existing attendance. If a shift change is requested and the **clicked** day is a leave day → refused (*Leave Day*: "{date} is {status} through leave. Its shift is not corrected here: change the leave itself."). Later days of a range are not leave-checked; a leave day inside the range keeps its row and only gets its shift field set (2.11.5).
6. Shift change (if any) — 2.11.7.
7. Shift for the clicked day = the **rostered** shift (after the change) — 2.11.4.
8. Punch change (if any) — 2.11.3.
9. If nothing changed at all → one entry "nothing changed; attendance re-marked from the punches" (type **Re-marked**). Saving unchanged values is how HR asks for a day to be re-marked from its punches.
10. Note for the Attendance comment: "Corrected from Monthly Attendance BS: {changes}. Reason: {reason}".
11. Re-mark every day of the range (2.11.5), with a request flag so follow-on log entries (replacement leave) are attributed to the report.
12. Write one Correction Log row per change entry per affected day (source Monthly Attendance BS; Before/After; reason; the day's new attendance name; check-in or shift assignment name).
13. If the new IN or OUT lies outside the shift's check-in window (start − before-minutes to end + after-minutes, with the whole-day rule) → warning "{times} is outside {shift}'s check-in window ({opens} to {closes}); it is counted because HR set it."
14. Return the clicked day (attendance, status, hours, IN, OUT, overtime lines, warnings), the change lines and the other days' lines.

#### 2.11.3 What happens to the punches (never a delete)

- Read the day's punches. The middle punches (all but first and last) must lie between the new IN and OUT inclusive; otherwise refused *Other Punches in the Way*: "The day also has punches at …, outside … to …. They would stay first or last. Choose times around them, or correct them in Employee Checkin."
- Exactly one punch: it is taken as whichever of the new IN / new OUT it is **closer** to (OUT only if strictly closer; a tie → IN). A 17:05 tap is kept as the OUT and a new IN is added.
- Two or more: first = IN side, last = OUT side. None: both added.
- For each side: no punch → insert a new Employee Checkin (employee, time, label) stamped Corrected by HR, reason, user, now, **Device Time blank**; change type **Punch Added**, before blank, after "IN 09:00". A punch at a different time → move it by direct write (HRMS would refuse a linked punch; the link is dropped in the rebuild anyway), stamped, Device Time = its device reading (its time before the move, or the reading saved by its first correction — so a second edit cannot launder a typed time as the device's); type **Punch Time Edited**, before "OUT 16:10", after "OUT 17:00". Same time → untouched, not stamped.
- Our check-in hooks are suppressed during these writes; then the day is relabelled once.

#### 2.11.4 Guards (shared with the form path and leave cancel)

| Guard | Refusal title / message gist |
|---|---|
| Date is today or later | *Not Yet*: "Only past days can be corrected. Today's attendance is marked automatically once the shift ends." |
| A submitted regular Salary Slip covers the date | *Payroll Already Submitted*: "{date} is inside submitted salary slip {slip}. Correcting attendance there would disagree with what was paid. Cancel the slip first." |
| Existing attendance is a leave day (status On Leave or Work From Home, or any leave application / leave type on it) | *Leave Day* (for shift corrections and for the form path; punch corrections on a leave day keep the row — policy 3.4) |
| No rostered shift (no dated assignment, no Default Shift, and no shift on the existing row) | *No Shift*: "{employee} has no shift on {date}. Assign one first, so there are rules to mark the day against." |
| Rostered shift is overnight (end ≤ start) | *Overnight Shift*: punches are grouped by calendar day; correct through Employee Checkin and Attendance Fix |

A **draft** salary slip covering the day is allowed with a warning: "Draft salary slip X covers this day. Run Prepare Payroll Inputs on its Payroll Entry before submitting, so it picks this up." (**07**)

#### 2.11.5 Re-marking a day

Per day of the correction:

- **Day has punches and is not a leave day → rebuild:**
  1. Cancel (if submitted) and delete the existing attendance, ignoring links (an approved Overtime Sheet row may link it; it is re-measured right after).
  2. **Pin** every punch of the day to the rostered shift: clear the attendance link and skip flag; set shift, shift start/end = date + shift times, actual start/end = the check-in window. Reason: HRMS's per-punch shift fetch gives a punch outside the rostered shift's window to the employee's Default Shift, splitting a day across two shifts (seen: a 09:00 IN on a 12–20 day went to the 9–17 default and the attendance silently ignored the time HR typed).
  3. `reconcile_employee_day` with the shift, no holiday skip, include skipped, no Absent marking. All Attendance validate hooks run (status by hours, the >2 h rule, holiday flag, deviations) — this is why the row is rebuilt rather than patched.
  4. No attendance came out → refuse *Attendance Not Marked*: "HRMS would not mark attendance from these times, so nothing was changed." + the log lines (whole correction rolled back).
  5. If the old row had Late Excused, copy the tick and reason and re-apply the undo (2.9.5), written directly.
  6. Comment the note on the new Attendance; re-measure approved Overtime Sheet rows for the day (**04**); re-check replacement leave for the day (**04**), writing a Correction Log row per outcome (type Replacement Leave, reason "Follows the corrected punches"; a ⚠ outcome is also shown as an orange message, never a failure).
  7. Warnings: draft slip (2.11.4); if the old row's shift differs from the rostered one: "Re-marked on {shift}, the shift rostered for this day; it was marked on {old} before."
- **No punches, or a leave day:** keep the row. If it exists: set its shift to the rostered shift (direct write), comment the note; for a leave day run `sync_day` (policy 3.4: punched → Half Day, leave kept; then values follow the punches). Overtime re-measure and replacement-leave re-check still run. Line "{date}: {status} kept, shift set to {shift}" (or "no attendance").

#### 2.11.6 The same re-mark from the Employee Checkin form — `remark_from_form` [OURS]

Called by the check-in hooks (2.5) for a past day. Returns "handled" or "not mine" (then the caller runs `sync_day`).

1. Run the guards. Refused because it is a leave day → apply policy 3.4 directly and, if the day is now Half Day with a leave type, show green "Came in while on leave: {date} is a Half Day, the other half Present, {leave type} kept (policy 3.4)." (title "Punch saved"). Any other refusal on a past day → orange message titled "Attendance for {date} not re-marked" with the reason. Return "not mine".
2. No punches left on the day (after a delete): leave the attendance as it is with an orange message "No punches are left on {date}, so its attendance X (status) was left as it is. Correct it by hand if it is wrong."
3. During Data Import, a patch or a migration: enqueue a background job on the short queue, de-duplicated per (employee, day) and enqueued after commit, so an import of ten punches for one day rebuilds it once.
4. Otherwise rebuild inline (2.11.5) under a savepoint so the report shows the change as soon as the save returns. Success → message "Attendance for {date} re-marked: {status}, {IN} → {OUT}." plus warnings and overtime lines (green; a transient alert if no warnings). Failure → roll back the rebuild only, Error Log, orange message "The punch was saved, but the attendance for {date} could not be re-marked (see Error Log). Use Correct First IN / Last OUT in Monthly Attendance BS." The punch save always stands.

Differences from the dialog: the punch is already saved, so refusals are warnings, not errors; the source in the log is "Employee Checkin Form".

#### 2.11.7 Shift correction (one day or a short range)

1. Target shift must exist (*No Such Shift*); if it has a company (`custom_company`), it must be the employee's (*Another Company's Shift*); it must not be overnight (*Overnight Shift*).
2. If every day of the range is already on that shift → no change.
3. "Before" = the distinct shift names held over the range ("no shift" where none), comma-joined.
4. Detach the days (clear `shift` on all their attendance rows and the shift fields on their check-ins — HRMS will not cancel an assignment still named by attendance or punches; **03**).
5. With a flag that makes our Shift Assignment hooks stand aside: carve the roster exactly as the roster tools do — the standing assignment ends the day before and resumes the day after, untouched outside the range (**03**) — and create one Active Shift Assignment covering exactly the range (not merged into a neighbour, so the stamp marks only corrected days).
6. Stamp it: Corrected from Monthly Attendance, Shift Before, Reason, Corrected By, Corrected On.
7. Change entry "shift {before} → {shift} for {span} ({assignment})", type **Shift Changed**, logged for every day of the range.

Why not HRMS's Shift Request: everyone holds an open-ended assignment, and HRMS refuses the overlap.

*Example (from tests):* shifts 9–17 and 12–20; employee on 9–17. Punch 12:00 on day D. Correct shift to 12–20 for D only → one new assignment D–D stamped "from 9–17"; D re-marked on 12–20, Late Entry 0 (it would have been 3 h late on 9–17); the day before is still 9–17.

#### 2.11.8 Report read-back

- Edited punches: for every punch with Corrected by HR in the period, a tooltip "{time} — was device read {original} | no punch on the device. Changed by {full name} on {yyyy-MM-dd HH:mm}. Reason: {reason}" keyed by (employee, date, punch time); the report highlights the IN or OUT cell whose punch is in the set.
- Corrected shifts: for every submitted stamped Shift Assignment overlapping the period, "Shift {before} → {shift}. Changed by {name} on {…}. Reason: {…}" on each covered day; the report shows an amber "✎ changed" Shift cell.

#### 2.11.9 Import Punches — staff with no device [OURS]

For people who sign a register, or a day the device was down. Button **Import Punches** (Monthly Attendance BS, HR Manager/System Manager) opens an extra-large dialog: Company (default = report's), help text, **Download Template**, **Upload Sheet** (.xlsx or .csv, private), a preview table, **Reason** (mandatory, default "Manual attendance sheet (no device punch)"), primary **Import**.

- Template: workbook "Punches - {company abbr}.xlsx", one sheet, header Employee, Employee Name, Date (AD), Miti, IN, OUT (bold, light-blue fill), one row per active employee of the company prefilled with ID and name, panes frozen at C2.
- Reading (nothing saved): header names are matched case-insensitively — employee: "employee", "employee id", "id", "employee code"; name: "employee name", "name"; AD date: "date (ad)", "date", "ad date"; BS date: "miti", "date (bs)", "bs date"; IN: "in", "in time", "first in"; OUT: "out", "out time", "last out". Missing required columns → "The first row must name Employee, Date (or Miti), IN and OUT columns." Lines with blank IN, blank OUT and no date are skipped silently. Employee = an exact Employee ID of the company, else a name matching exactly one active employee of the company (spaces normalised, case-insensitive); several matches → "'X' is more than one employee; give the Employee ID"; none → "no {company} employee 'X'". Dates: a date cell, or text `YYYY-MM-DD` (also `/` or `.`) — a year ≥ 2050 is read as **BS** and converted, otherwise AD. Times: a time cell, an Excel day fraction, or text such as `09:05`, `9.05`, `5 PM`, `12 AM`; a bare number without minutes or AM/PM is rejected. Per-line refusals: unreadable date/time, OUT not after IN, the same employee and day twice, a day that is not over yet ("only past days are entered"). Each error is "Row N: …".
- Preview: "N day(s) ready" table (Employee, Name, Date, IN, OUT) and "Not read:" lines in red.
- Import: endpoint `import_punches(rows, reason)` (POST, correction roles; reason required "Give a reason. It is kept on the punches and in the Attendance Correction Log."). Each row goes through `correct_day` with the IN/OUT and the reason, each under its own savepoint; a refused row (paid month, leave day, no shift…) is rolled back and reported with its error text, the rest still go in. Result "N day(s) entered." plus "Refused:" lines (orange if any). The punches are stamped as entered by hand with the reason; Correction Log rows record who did it.

---

### 2.12 Field Duty [OURS]

Problem: someone who punches in at 09:00, leaves at 10:00 for a site visit and never returns reads as gone at 10:00 — seven hours early, fined, no overtime for the evening the visit ran into; someone sent straight to a client has no punch and reads Absent. HR used to fix the month's sheet by hand.

#### 2.12.1 The rule

For a submitted Field Duty row for (employee, date):

- Duty window = earliest From to latest To across all submitted rows for that employee and date (validation keeps it to one row in practice), as date-times on that date.
- **Effective IN = earlier of the first punch and From; effective OUT = later of the last punch and To.** With no punch, the effective times are the duty window itself.
- Everything that measures a day uses the effective times: the four deviation fields (2.9.3), overtime hours and the meals that follow (**04**). The punches are never changed; the Attendance keeps the device's IN/OUT; the report's remarks say "Field duty 10:00-17:30 (Butwal: delivery)" (several spans comma-joined; place and purpose joined with ": ").
- A day with no punch is **Present**. Leave days stay leave. Field duty does **not** authorise overtime: the Overtime Sheet still decides who is paid for staying late (policy 5.1); duty only makes the hours measurable.

*Example:* 09:00–17:00 shift. Punches 09:00 only (or 09:00 and 10:00). Duty 10:30–17:30 at "Butwal", purpose "delivery". Effective 09:00 → 17:30: Early Exit 0, Late Exit 1800 s (30 min, measurable as overtime if an Overtime Sheet approves it). No punch at all and duty 10:00–16:00 → Present, Late Entry 3600 s, Early Exit 3600 s.

#### 2.12.2 Validate

1. Reason required (*Reason Needed* "Give the reason for the field duty.").
2. Every row: employee must belong to the document's company ("Row N: X does not work for {company}."); To must be after From ("Row N: To (…) must be after From (…)." — so a duty cannot cross midnight); the same (employee, date) may not appear twice on the sheet ("…is already on this sheet for {date}. Put the day on one row."); and may not already be on another **submitted** Field Duty (*Already On Field Duty*, with a link: "Cancel or amend that one.").

#### 2.12.3 Submit and cancel

Both run the same procedure; by the time it runs the document's own docstatus is saved, so on submit the duty is visible to the effective-time lookup and on cancel it is not.

1. Refuse if any row's date is inside a submitted regular salary slip (*Already Paid* "Row N: {date} is inside submitted salary slip X. Cancel the slip first.").
2. Note: submit "On field duty ({name}): the hours away count as time at work."; cancel "Field Duty {name} cancelled: measured from the punches again."
3. For each row whose date is not in the future (future days are handled when they are marked, since the Attendance hooks read the duty):
   - Look up the **submitted** attendance for the day.
   - Leave day (On Leave, or a leave type/application on it) and not a Half Day → skip.
   - Cancelling, and the attendance is the one this duty created (its name is in the row's Attendance field), and the day has no punches → comment and **cancel** that attendance (without the duty there is nothing to mark).
   - Attendance Present / Half Day / Work From Home → re-measure: recompute the four deviation fields from effective times (half-day-leave aware), write directly, comment, re-measure approved Overtime Sheet rows for the day.
   - Cancelling otherwise → nothing.
   - Submitting with no attendance or an Absent one → cancel the Absent (with comment), create a new **Present** attendance (amended from the Absent if there was one), insert and submit (validate fills the shift from the roster and the minutes from effective times), comment, store its name in the row's Attendance field.
4. Write "Attendance Rows Updated" = count of days changed; alert "N attendance day(s) updated."

#### 2.12.4 Attendance validate hook `mark_present_if_on_duty`

If status is Absent with no leave type and no leave application, and a submitted duty window exists for the employee and date → status Present. Covers HRMS marking the day Absent at shift end, after the duty was submitted.

#### 2.12.5 Excel import on the Field Duty form

Draft Field Duty, button group **Excel**: **Download Template** (needs Company; workbook "Field Duty - {abbr}.xlsx", header Employee, Employee Name, Date (AD), Miti, From, To, Place, Purpose, prefilled with active employees) and **Import from Excel** (.xlsx/.csv). Column names accepted as in 2.11.9 plus From: "from", "from time", "start"; To: "to", "to time", "end"; Place: "place", "location"; Purpose: "purpose", "work", "reason". Required: employee or name, a date column, From, To ("The first row must name Employee, Date (or Miti), From and To columns."). Lines with blank From, blank To and no date skipped. Errors per line as in 2.11.9 ("From 'x' is not a time"…). The rows **replace** the form's table; message "N row(s) read. Check them, then Save and Submit." with "Not read:" lines (orange when there are errors). Nothing is saved until HR saves and submits. Roles: HR Manager, System Manager.

---

### 2.13 Heartbeat alert — `check_bridge_heartbeats` [OURS]

Scheduler: **hourly**.

1. For each **enabled** device: recipients = its Alert Recipients' emails. None → skip entirely (Connection Status is not updated either).
2. Threshold = Alert Threshold (minutes), 0/blank → 120. Contact time = Last Contact Time, else Last Sync Time (for rows predating the heartbeat field).
3. Connected if contact time exists and is ≥ now − threshold; else Disconnected.
4. Same as stored Connection Status → nothing. Different → store the new status (without touching modified) and email — **only on a transition**, so a permanently dead device mails once:
   - **Down** — subject "[Biometric] Bridge for '{device name}' has stopped syncing"; body: device name, serial and IP ("—" if blank), "has not reported a sync in over {threshold} minutes", Last sync (contact time or "never"), Checked at, common causes (bridge PC off, device lost LAN, bridge crashed; punches are safe on the device until its memory fills), "You will receive a follow-up email once syncing resumes."
   - **Recovered** — subject "[Biometric] Bridge for '{device name}' is syncing again"; body: resumed, last sync, checked at, and "If days were lost while the bridge was offline, run an Attendance Fix for the affected date range so missing attendance is rebuilt from the catch-up checkins."
5. Mail is queued (not sent inline). A mail failure is logged ("Biometric heartbeat email failed for …") and does not block other devices; the new status is already stored. Commit.

Edge: a device whose stored status is blank and which is in contact gets a "syncing again" email on its first check (blank → Connected counts as a transition).

*Example:* threshold 120; last contact 10:05; the 12:00 run (cut-off 10:00) → still Connected; the 13:00 run (cut-off 11:00) → Disconnected, one Down mail; bridge pings at 15:20; 16:00 run → Connected, one Recovered mail.

---

### 2.14 Midday attendance digest — `send_daily_attendance_digest` [OURS]

Scheduler: cron **13:10 every day** (Asia/Kathmandu). Midday so the day is still correctable (someone chased at 13:10 can still punch out); :10 not :00 so it does not race HRMS's hourly auto attendance at :00. Purpose: "a bridge that stopped three days ago looks exactly like a workforce that stopped punching".

**Who and when.** Companies = distinct companies of enabled devices. Per company (errors logged per company, "Attendance digest failed: {company}"): recipients = distinct emails from **both** Alert Recipients and Digest Recipients of the company's enabled devices (client, 2026-10-15: everyone listed on the device is told). No recipients → skip (that is how the digest is turned off). Company holiday list (below) has today as a holiday → **not sent** (nobody is there to act); no data is lost because section A is a window.

**Company holiday list:** the first holiday list found on a Shift Type whose `custom_company` is the company; else the company's default holiday list; else the personal holiday list of any active employee of the company. (The Shift Type list is the one HRMS auto attendance honours and the only one reliably populated.)

**Section A — Missed Punches** (window = the **3** days before today, i.e. today−3 to today−1; every calendar day, holidays included; today excluded because no day shift has ended at send time). Employees (by Employee.company) with an **odd** number of check-ins on a calendar date. Columns: Date, Employee, Name, Department, Shift, Punches, First Punch, Last Punch, Hours, Attendance Status, Attendance — the last four from the day's draft/submitted Attendance ("— none —" when missing). Sorted newest date first, then name. The window overlaps on purpose: an unfixed day is reported again tomorrow; a row leaves the list by being corrected, not by ageing out; a bridge backlog pushed days late still appears.

**Section B — Not Seen Today** (as of send time). Submitted, Active Shift Assignments of active employees of the company covering today (employees on Default Shift only, with no assignment, are not covered). Due = shift start today ≤ now. Excluded: anyone with a check-in today; anyone with an approved, submitted Leave Application covering today; anyone for whom today is a holiday (holiday list = the assignment's Shift Type list, else the employee's, else the company list above). Columns: Employee, Name, Department, Shift, Shift Started, Minutes Overdue (floor of minutes since shift start). Sorted most overdue first.

**Section C — Device Status.** Each enabled device of the company: Device, Serial, IP, Last Contact (last contact else last sync), Last Sync, Silent (min), Total Synced, Status: "NEVER REPORTED" (no contact ever), "DOWN" (silent minutes > threshold, default 120), else "OK". Counted as "down" for the subject when status ≠ OK.

**Email.**
- Subject: "Attendance digest — {company} — {summary}", summary = comma-joined "N missed punch(es)", "N not seen", "N device(s) down" for non-zero counts, or "all clear".
- HTML: company heading; "Attendance digest · yyyy-mm-dd HH:MM"; three count chips (red if > 0, green if 0): missed punches, not seen today, devices down; if all zero a green box "Nothing to action. Every punch pairs up, everyone rostered has been seen, and all devices are reporting."; then the three sections with titles ("Missed Punches — {from} → {to}" or a single date, "Not Seen Today — {today}", "Device Status"), one-line blurbs, tables limited to **15** rows each with "…and N more — see the attached workbook.", or "None." in green.
- Attachment: workbook "attendance-digest-{first 20 chars of company, spaces → -}-{today}.xlsx" with three sheets (Missed Punches, Not Seen Today, Device Status), same columns, bold header, column width min(longest value + 2, 40), header row frozen. Omitted if the spreadsheet library is unavailable.
- Sent immediately, linked to the Company record.

**Preview endpoint** `preview_digest(company, for_date=None)` (System Manager/HR Manager): returns the rendered HTML without sending; `for_date` pins section A to that single day. No desk button calls it.

---

### 2.15 Scheduled jobs in this area

| Job | Schedule | What |
|---|---|---|
| `check_bridge_heartbeats` [OURS] | hourly | 2.13 |
| `heal_unlinked_checkins` [OURS] | daily_long (midnight, long queue) | 2.7.3 |
| `send_daily_attendance_digest` [OURS] | cron `10 13 * * *` | 2.14 |
| HRMS auto attendance + last-sync update [HRMS] | hourly (HRMS's own) | 2.7.1 |

Other daily_long jobs that read attendance (replacement leave grant, overtime measure-pending) run in random order relative to self-heal and re-scan their windows nightly — **04**. The scheduler must be enabled on the site for any of this to run.

---

### 2.16 Roles summary

| Action | Roles |
|---|---|
| Register/edit Biometric Device, queue bridge commands | HR Manager, System Manager (HR User read-only) |
| Bridge endpoints | Any authenticated user with a valid API key (gate = registered, enabled serial). ADMS `/iclock` is unauthenticated. |
| Attendance Fix create/submit | HR Manager, System Manager |
| Repair from Check-ins, Correct Attendance, Import Punches, Late Excuse from the report, Attendance Fix "Add Employees" roster | HR Manager, System Manager |
| Field Duty create/submit, its Excel template/import | HR Manager, System Manager |
| Attendance Correction Log | read: HR User, HR Manager, System Manager; delete: System Manager only; nobody writes |
| Digest preview | HR Manager, System Manager |

---

### 2.17 The separate apps `attendance_sync` and `biometric_integration`

Both are present on the bench. **avinashgroup_app does not use either**: it imports nothing from them, declares no dependency on them, and its own pipeline (endpoints, doctypes, hooks) is complete without them. Every reference to "attendance_sync" in our code is our own module of that name.

- `attendance_sync` (third-party): a Hikvision pull app with a "Device Configuration" doctype and an hourly job that fetches logs and creates check-ins. Not part of our design — do not rebuild.
- `biometric_integration`: our predecessor app. It has its own "Biometric Device" doctype (same name as ours), its own K40 bridge script posting to its own endpoint, and Attendance hooks (before_save deviation fields rounded to the nearest minute; before_submit "adjust out time up to shift end when approved"; on_update "auto-submit when out ≥ shift end"). Not part of our design — do not rebuild.

Unclear from the code: whether either app is still *installed* on the working site (that is site data, not code). If `biometric_integration` were installed, its Attendance hooks would also run and its deviation rounding would conflict with ours; the two Biometric Device doctypes would also clash. A re-implementation should have only our pipeline.

---

### 2.18 Edge cases and known landmines

- **Calendar-day grouping** breaks a genuine night shift (20:00→04:00 would split into two days). All current shifts are day shifts; the correction tools refuse overnight shifts.
- **Unregistered serial on ADMS** is acknowledged with `OK: 0` — the device will not resend. On the bridge path it is a 403 and the bridge retries.
- **Empty user ID / timestamp** records vanish silently (counted nowhere); bad timestamps are "skipped".
- **Near-duplicates count as synced** in the totals although not stored.
- **Last Sync Time is stamped even when 0 punches were stored** (any ingest call for a known serial).
- **Bridge commands never time out** (Running forever if a bridge dies mid-command).
- **`sync_day` writes bypass validate**: an earlier punch arriving later does not undo a late half day; a later IN does not create one. Use Repair or a correction.
- **Self-heal requires auto attendance on** the shift (plus last sync, plus the window closed); if auto attendance is off it does nothing. Repair has no such gate.
- **Attendance Fix skips holidays** (employee/company list) and never builds holiday-work attendance; it is the only path that marks Absent from empty days. With "consider unmarked attendance as Present" in Payroll Settings, running it over a period with missing punches turns paid days into unpaid ones.
- **Different holiday-list precedence**: our code uses employee list → company default; HRMS auto attendance and the digest prefer the Shift Type's list.
- **Leave day inside a shift-correction range** (not the clicked day) is not refused; it keeps its row with only the shift field changed.
- **Late rule compares raw seconds**, Late Entry is floored (11:00:30 = half day yet "120 min late").
- **Heartbeat first check** sends a "recovered" mail when the stored status was blank.
- **Field Duty To must be after From** on the same date — no duties across midnight.
- **The digest's Not Seen Today ignores employees without a Shift Assignment** (Default Shift only).
- HRMS `mark_attendance_and_link_log` swallows validation errors and poisons punches; our repair tools pass `include_skipped` to use them anyway (Attendance Fix does not).

---

### Re-implementation checklist for this area

1. Make `Employee.attendance_device_id` non-unique (plain index) and add the Employee validate rule "unique within company".
2. Add `custom_company` (fetched from employee) and the six HR-correction stamp fields to Employee Checkin; the four deviation Duration fields, Late Excused and its reason (both Allow on Submit) to Attendance; the five correction stamp fields to Shift Assignment. (Worked on Holiday comes with **04**; Half Day If Late By with **03**.)
3. Create Biometric Device (+ Alert Recipient child used twice, + Allowed Employee child) with the allow-list validation and the Force Bridge Sync button; Biometric Device Command.
4. Implement the device gate, then `receive_attendance`, heartbeat `ping`, `poll_commands` (atomic claim), `report_command_result` (idempotent), `enqueue_command`.
5. Implement `process_attendance_records`: grouping, per-group savepoint, two-step employee resolution, threshold de-duplication against kept punches, plain IN/OUT alternation, suppression flag for per-check-in hooks, device counters, result lists with `user_id_timestamp` ids, commit.
6. Optionally implement the `/iclock` ADMS renderer (always 200 plain text, exact config block).
7. Implement `compute_shift_deviations` (floor to minute, early-closure end, half-day-leave halves around the midpoint 30-minute break) and the roster lookup (dated assignment, else Default Shift).
8. Implement `refresh_attendance_values` (precision-rounded compare/write, never status) and `sync_day` (policy 3.4 first, past days, Present/Half Day only, link orphans, clear skip flags).
9. Register Attendance validate hooks in order: holiday flag → field-duty Present → shift + deviations → late half day (with excuse undo, holiday exemption) → came-in-on-leave; plus the two Update-after-Submit hooks for Late Excused.
10. Implement `reconcile_employee_day` exactly per the table in 2.7.2 on top of HRMS's `get_attendance`, `mark_attendance_and_link_log`, `mark_attendance`.
11. Implement the nightly self-heal (45-day window, 3000 groups, gates, no Absent, no holiday skip) and the Attendance form (check-in log, Repair from Check-ins).
12. Create Attendance Fix (+ Employee, + Device children) with BS-month period, validation, background worker, progress, counters and log.
13. Implement Leave Application on_submit / on_cancel hooks for policy 3.4 and re-marking after cancel.
14. Create Attendance Correction Log (immutable, list colours) and `log_correction`.
15. Implement the correction module: guards, punch move/add rules with device-reading preservation, pinning + rebuild, late-excuse carry-over, overtime and replacement-leave follow-ups, shift correction carving + stamps; the `correct_day` endpoint; the Employee Checkin hooks (before_validate detach, after_insert, on_update, after_delete) with background deferral under import; report read-back helpers.
16. Add the Correct Attendance and Late Excuse dialogs and the Import Punches dialog/template/reader/importer to Monthly Attendance BS (**09** for the report itself); `set_late_excuse` endpoint.
17. Create Field Duty (+ Row) with validation, submit/cancel procedure, effective-time function used by every measurement, the Attendance validate hook, report remarks helper and the Excel template/import.
18. Schedule: heartbeat hourly, self-heal daily (long queue, midnight), digest at 13:10; implement both emails and the 3-sheet workbook exactly.
19. Configure every Shift Type for "Alternating entries" and first-in/last-out hours (**03**), register devices with serial + company + recipients, fill every employee's Attendance Device ID and shift, and enable the scheduler.
20. Run the test scenarios in 2.4.4, 2.6, 2.9.3, 2.9.5, 2.11.7 and 2.12.1 as acceptance tests.


---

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


---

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


---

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


---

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


---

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


---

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


---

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


---

