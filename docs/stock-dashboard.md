# Stock dashboard

Board at the top of the stock **Stock** workspace (`/app/stock`). Since
2026-12-02 it is built on `board_kit`, so it looks and behaves like the CEO
Dashboard and the other module boards (see `docs/module-dashboards.md`).

Code: `avinashgroup_app/inventory/stock_dashboard.py` (`get_board`, `get_menu`),
`public/js/stock_dashboard.js` (the spec), placed by `public/js/trade_workspace.js`.

## Movement only

No "stock in hand" and no stock value, on purpose (agreed 2026-11-15): most gas
purchases are not received into stock, so the LP Gas bins run far below zero
(about −9.7 crore kg on mysite1), and Sales Invoice stock entries carry
valuation rate 0. A card on the page says so.

## What a user sees

- Tiles: **LP Gas out** (hero), Gas sold, Sales returns, Gas received, Net
  change, all in MT with a 24-month sparkline.
- **Gas movement**: out and in on the gear chart (Year / Quarterly / Monthly /
  Daily), By company.
- **Where and how**: By warehouse (company first in the name), What moved the
  gas (voucher type, out and in rows).
- **Other items**: every non-gas item that moved, in its own unit (never added
  together), top 25 by entries; "Why no stock balance?" note.
- Reports: gas, stock and analysis reports, opened in a new tab with the
  board's company and dates.

## Rules

- **LP Gas** = items whose Item Group is named "LP Gas" (one per company, Kg).
- Out / in = Stock Ledger Entries with negative / positive quantity, not
  cancelled. Sales Invoice / Delivery Note / POS Invoice: out = sold, in =
  sales return. Purchase Invoice / Receipt: in = purchased, out = purchase
  return. Anything else = other.
- No branch filter: Warehouse and Stock Ledger Entry have no branch.
- Stock User, Stock Manager, Accounts Manager, System Manager, with read
  permission on Stock Ledger Entry; figures through `frappe.get_list`.

## Checked (mysite1, 2026-12-03)

FY 82/83 gas out / in on the board = direct SQL on `tabStock Ledger Entry`,
all companies (48,455,533.5 / 19,179,492.3 kg) and NGI alone (24,822,013.7 /
17,138,959.7 kg); warehouses add up to the same out. Cold answer ~17 s for a
year plus the year before (it reads the ledger), then cached 30 min.
