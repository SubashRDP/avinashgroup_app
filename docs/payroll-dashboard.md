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
  as the HR dashboard's Payroll card. No Daily gear: payroll runs once a month.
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
