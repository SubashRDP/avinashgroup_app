# inventory

The Stock dashboard shown at the top of the stock **Stock** workspace
(`/app/stock`). Named `inventory`, not `stock`, so it is never confused with
ERPNext's own `erpnext.stock` module.

## Entry points

| What | Where |
| --- | --- |
| Data (whitelisted) | `stock_dashboard.get_board(fiscal_years, force)`, `stock_dashboard.get_menu()` (reports list) |
| Page script | `public/js/stock_dashboard.js` (a `board_kit` spec, styled by `css/ceo_dashboard.css` + `css/board_kit.css`) |
| Placement on the workspace | `public/js/trade_workspace.js`, loaded from `app_include_js` in `hooks.py` |

Movement only (gas out / in in Kg, by voucher, warehouse, company) — no stock
in hand or stock value, because the ledger's balances and valuation are not
believable on these sites; the module docstring says why.

No doctypes, no scheduled jobs, nothing writes. Answers are cached per user and
filter: 5 min (month) / 30 min (fiscal year). See `docs/stock-dashboard.md`.
