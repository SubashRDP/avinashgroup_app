# Payroll dashboard

Dashboard at the top of the stock **Payroll** workspace (`/app/payroll`), in the
same style as the Selling / Buying dashboards (teal instead of blue / violet).

Code: `avinashgroup_app/payroll/payroll_dashboard.py` (data),
`public/js/payroll_dashboard.js` (page), placed by `public/js/trade_workspace.js`,
styled by `public/css/trade_dashboard.css` (`.mode-payroll`). The page borrows
the Selling / Buying chart and number helpers (`avinash_trade_dashboard.helpers`),
so `trade_dashboard.js` is loaded first.

## What a user sees

```
[ hero: Company ▾  Month | Fiscal year  ‹ Ashwin 2083 ›  ⟳ ]
[       Net pay  Rs 14.2K   vs Bhadra 2083        Employees paid | Average net pay ]
[ Gross pay | Deductions | SSF + income tax ]
[ Payroll trend: net pay per BS month of the FY, grey line = year before ]   [ This month's payroll ]
[ By company | By department ]                                              [ Earnings ] [ Deductions ]
[ Reports: Salary / Tax & SSF / Attendance & leave → each opens in a new tab ]
```

- A slip belongs to the BS month its period starts in (`start_date`) — same
  rule as the HR dashboard's Payroll card, so the two show the same totals.
- Totals are **submitted** slips. Dashain / leave-encashment payout slips
  (`custom_payout_type`) are pay too and are included; the hero says how much.
- With no month chosen, the page opens on the latest of the last 3 BS months
  that has slips (payroll runs after month end, so the current month is
  usually still empty).
- Month view compares with the previous month; fiscal-year view with the same
  days of the previous fiscal year (same period logic as Selling / Buying).
- "SSF + income tax" adds the deduction components listed in the HR
  dashboard's `STATUTORY_DEPOSITS` (SSF, Income Tax).
- Earnings / Deductions leave out statistical and "do not include in total"
  components, so they add up to gross and total deductions.
- "This month's payroll" (month view only): slips submitted / in draft, active
  employees with a submitted Salary Structure Assignment, and how many of them
  have no regular slip yet.
- By department shows the 8 biggest, then "N other departments", then "No
  department" (all companies together have 40+ departments).
- No Branch filter: no employee has a branch set (2026-11-15, mysite1).

## Who sees what

HR Manager, HR User, System Manager — and the figures only for someone who may
read Salary Slips. Every number goes through `frappe.get_list`, so Company User
Permissions apply as in the Salary Slip list. Answers are cached per user and
filter for 5 min (month) / 30 min (fiscal year); ⟳ skips the cache.

## Tested

2026-11-15 on mysite1, which has only test payroll (NGI, 2 employees, slips for
Shrawan / Bhadra-draft / Ashwin 2083): every total matched a direct SQL sum on
`tabSalary Slip`, components added up to gross. Then with dummy data
(160 employees in 4 companies, FY 82/83 + 83/84 to Kartik, 2,863 slips, all
named `DUMMY-…`): totals matched SQL for month, Ashwin (with Dashain payout
slips) and both fiscal years; ~0.1s warm, ~1s cold. Not yet seen on live data.
