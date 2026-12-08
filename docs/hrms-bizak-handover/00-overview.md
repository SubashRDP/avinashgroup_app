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
