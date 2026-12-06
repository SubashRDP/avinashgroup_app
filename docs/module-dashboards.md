# Module dashboards (CEO style)

Since 2026-12-02 (branch `feature/module-dashboards`) the Selling, Buying,
Accounting, Stock and Payroll dashboards are built like the CEO Dashboard: same look, same charts, same behaviour, same colours. Code layout
and how to add a board: `avinashgroup_app/board_kit/README.md`.

## HR is not one of them

The HR dashboard (`/app/hr`, `hr/hr_dashboard.py`, `public/js/hr_dashboard.js`)
was made by Sijan and stays as he made it (decided 2026-12-03). A CEO-style
version was built and taken out; it is saved in
`hr_ceo_style_backup_2026-12-03.patch` in the bench folder.

## Where they are

| Board | Route | Data |
| --- | --- | --- |
| Selling | `/app/selling` | `sales_purchase/dashboard.get_board(mode="selling")` |
| Buying | `/app/buying` | `sales_purchase/dashboard.get_board(mode="buying")` |
| Accounting | `/app/accounting` | `accounting/accounting_dashboard.get_board` |
| Stock | `/app/stock` | `inventory/stock_dashboard.get_board` |
| Payroll | `/app/payroll` | `payroll/payroll_dashboard.get_board` |

## What every board has (from the CEO Dashboard)

```
[ Fiscal year ▾  Company ▾  (Branch ▾)   Sections: Zone · Zone · Reports   1 Shrawan 2083 – 16 Mangsir 2083  Updated 17:46 ⟳ 🖶 ]
[ Showing: NGI ✕  Clear all ]                                         (only when something is picked)
[ hero tile ][ tile ][ tile ][ tile ][ tile ]       label · figure with small unit · one line · 24-month sparkline
[ Zone (tinted panel) ]
   [ time chart  ‹Year|Quarterly|Monthly|Daily›  ⏷ Table ]   [ By company  ▇▇▇▇ share bar + bars ]
   [ more cards ... ]
[ Reports menu: links open in a new tab with the board's company and dates ]
```

- **Fiscal year**: tick one year, or several to add them together.
- **Company / Branch**: tick several; a click on a company or branch bar does
  the same. Picks narrow every figure; the chips row lists them.
- **Time charts**: the gear picks the unit; a click on a bar opens it one unit
  down (‹ Back and crumbs to go up); the funnel button switches Bars / Line /
  Pie; Table shows the figures.
- **Tiles**: the period figure for the picked years; the sparkline is the last
  24 months, the picked years drawn stronger.
- Answers are cached 30 min on the server and 10 min in the page; ⟳ reads
  the books again.

## Differences from the CEO Dashboard, on purpose

- No URL state (the boards live on ERPNext / HRMS workspaces).
- No comparison badges (off on the CEO Dashboard too).

## Board notes

- **Selling / Buying**: net = base net total of submitted invoices (returns
  negative). Money received / paid = Payment Entries (Receive / Pay) only, not
  Journal Entries. Customer / supplier and item lists cover the picked years;
  each company × branch sends its largest 40.
- **Selling / Buying inter-company switch**: "Excl. inter-company" (the
  default) leaves out customers / suppliers that are our own group companies,
  "Incl." counts everything. Same rule as the CEO Dashboard
  (`ceo_dashboard.api._is_group_company`: "Is Internal" ticked, or named like
  one of our Companies). Covers sales, purchases, money and the lists.
- Accounting, Stock, Payroll: see their own docs files.

## Old files no longer loaded

`public/css/trade_dashboard.css` is not loaded by any board any more (the
boards use `ceo_dashboard.css` + `board_kit.css`). Kept until the new boards
are accepted. `public/css/hr_dashboard.css` is still in use: Sijan's HR
dashboard loads it.
