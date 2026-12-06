# Payroll dashboard

Dashboard at the top of the stock **Payroll** workspace (`/app/payroll`), built
on the board kit (`avinashgroup_app/board_kit/README.md`), so it looks and
works like the CEO Dashboard: one answer per fiscal-year pick, every click
(company, gear, opening a bar, Bars / Line / Pie, Table) done in the browser.

Code: `avinashgroup_app/payroll/payroll_dashboard.py` (`get_board`, `get_menu`),
`public/js/payroll_dashboard.js` (the spec), placed by `public/js/trade_workspace.js`.

## What a user sees

```
[ Fiscal year ▾ (tick several)  Company ▾   period · Updated · ⟳ 🖨 ]
[ Net pay (hero) | Gross pay | Deductions | SSF + income tax | Employees paid ]   each with a 24-month sparkline
Payroll     [ Gross and net pay: gear Year / Quarterly / Monthly ]  [ By company (net pay, click = pick) ]
People      [ By department (gross pay) ]                           [ Payout slips (Dashain / encashment) ]
Components  [ Earnings ]                                            [ Deductions ]
Reports     Salary / Tax & SSF / Attendance & leave, opened in a new tab with company + period
```

- A slip belongs to the BS month its period starts in (`start_date`), same rule
  as the HR dashboard used to. No Daily gear: payroll runs once a month.
- Totals are **submitted** slips, Dashain / leave-encashment payout slips
  (`custom_payout_type`) included; the hero foot and "Payout slips" say how much.
- "SSF + income tax" adds the deduction components in the HR dashboard's
  `STATUTORY_DEPOSITS` (SSF, Income Tax).
- Earnings / Deductions leave out statistical and "do not include in total"
  components, so they add up to gross and total deductions.
- Employees paid = distinct employees with a submitted slip in the picked years
  (its sparkline: regular slips per month).
- By department: the 8 biggest, then "N other departments", then "No department".
- No Branch filter: no employee has a branch set (2026-11-15, mysite1).

## Who sees what

HR Manager, HR User, System Manager; figures only for someone who may read
Salary Slips. Everything goes through `frappe.get_list`, so Company User
Permissions apply as in the Salary Slip list. Cached 30 min per user and pick;
⟳ reads again.

## Tested

2026-12-02 on mysite1 with the dummy payroll (`DUMMY-…`, 160 employees, 4
companies, 2,854 submitted slips, FY 82/83 + 83/84 to Kartik): gross,
deductions, net, SSF + tax, slips, employees, earnings / deductions and payout
net matched direct SQL for FY 82/83 (all companies and NGN) and 83/84 + both
years together; ~0.2s cold.

## This month (moved from the HR dashboard, 2026-12-06)

A "This month" section at the top, for the payroll month (current BS month,
or the latest of the last few with attendance or slips). It follows the
Company pick, not the Fiscal year pick, because it describes today.

- **Month close**: per paying company, Attendance → Overtime → Payroll entry →
  Slips → Journal → Paid, with "+ Run payroll" and "Payroll entries" links.
- **Due soon**: TDS and SSF deposits on this month's submitted slips, with the
  deposit day (`STATUTORY_DEPOSITS`), and the Dashain allowance deadline.
- **Earlier months not finished** (red box above the table, only when needed):
  the last `EARLIER_MONTHS` (3) months, per company "not run", "slips not
  submitted", "journal not posted" or "not paid". Due soon also lists those
  months' deposits; a late one stays `LATE_DAYS_SHOWN` (30) days, then drops,
  because nothing in the books says the deposit was made.
- **Before you run payroll**: draft payroll entries, and active employees
  without a Payroll Cost Center or a Salary Structure Assignment (each opens
  the filtered list), shown as three boxes (red / amber, green ✓ at 0). Only
  companies that run payroll count (a submitted Salary Structure Assignment),
  as in the month close.

The links card starts with **Payroll work** (Run Payroll, Payroll Entries,
Salary Slips, Payroll Adjustments, Additional Salary, Employee Advances,
Salary Revisions, Structure Assignments) and ends with **Setup**. The HR page
no longer shows any of this.

