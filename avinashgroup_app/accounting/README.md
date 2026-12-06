# accounting

The Accounting dashboard shown at the top of the stock **Accounting** workspace
(`/app/accounting`).

## Entry points

| What | Where |
| --- | --- |
| Data (whitelisted) | `accounting_dashboard.get_board(fiscal_years, force)`, `accounting_dashboard.get_balances(fiscal_years, force)` (cash and bank, second call), `accounting_dashboard.get_menu()` (reports list) |
| Page script | `public/js/accounting_dashboard.js`, a spec for `public/js/board_kit.js` (styles: `css/ceo_dashboard.css` + `css/board_kit.css`) |
| Placement on the workspace | `public/js/trade_workspace.js`, loaded from `app_include_js` in `hooks.py` |

Periods, company / branch scope and the trend's columns come from
`sales_purchase/dashboard.py`; the page borrows the Selling / Buying chart and
number helpers (`avinash_trade_dashboard.helpers`).

No doctypes, no scheduled jobs, nothing writes. Answers are cached per user and
filter: 5 min (month) / 30 min (fiscal year); balances 30 min. See
`docs/accounting-dashboard.md`.
