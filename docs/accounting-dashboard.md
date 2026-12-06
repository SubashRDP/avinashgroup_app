# Accounting dashboard

Board at the top of the stock **Accounting** workspace (`/app/accounting`),
built on the shared board kit, so it looks and works like the CEO Dashboard
(see `docs/module-dashboards.md` and `avinashgroup_app/board_kit/README.md`).

Code: `avinashgroup_app/accounting/accounting_dashboard.py` (`get_board`,
`get_balances`, `get_menu`), spec `public/js/accounting_dashboard.js`, placed by
`public/js/trade_workspace.js`.

## What a user sees

Filter bar: Fiscal year (tick several to add them), Company, Branch, section
strip, period, Refresh, Print. Every pick and gear change is done in the
browser from one answer per fiscal-year pick (cached 30 min per user).

- **Tiles**: Money received (hero), Money paid, Net flow (own-account
  transfers in its foot line), Journal entries (count, total debit), Cash and
  bank (fills in after the second call). Flows have a 24-month sparkline.
- **Money in and out**: Received and paid (gear: Year / Quarterly / Monthly /
  Daily), By company, Net flow (gear), By branch.
- **Accounts and journals**: Money came into / Money went out of (bank / cash
  account), Cash and bank balance (biggest balances), Journal entries (gear,
  count), Journal entries by JV type (bars by number of entries, debit under
  the name: a few huge opening / contra entries would flatten the rest).
- **Payers and payees**: top payers / payees.
- **Reports**: Ledgers / Cash & bank / Statements / Receivable & payable, each
  opens in a new tab with the company, period and branch filled in.

## What counts

- **Money in / out** = submitted Payment Entries (Receive / Pay), company
  currency. Internal Transfers are kept out of in / out. Receipts booked
  through a Journal Entry are not counted (same rule as the CEO Dashboard).
- **Journal entries** by JV Type (`custom_p_type`), counted by entries.
- **Cash and bank balance** (`get_balances`, second call): GL balance up to
  today of leaf Asset accounts with type Cash / Bank, inter-company accounts
  (named after one of our companies) left out, same rule as
  `ceo_dashboard/money.py`. Raw SQL with `force index (fin_stmt_agg_index)`
  (~1-5 s on mysite1's 5.6M GL rows). Not tied to the fiscal-year pick, and
  branch does not apply (the card says "all branches" when a branch is
  picked). Shown as the ledger has them; some figures on the data copies
  cannot be right (NGI cash Rs 116 Cr, a Global IME account at −Rs 113 Cr).

## Who sees what

Accounts User, Accounts Manager, System Manager. Payment / Journal Entry figures
go through `frappe.get_list` (Company / Branch User Permissions, fiscal-year
rule); a block whose doctype the user cannot read is hidden. Balances need
read on GL Entry and cover only the companies the user may see.

## Tested

2026-12-02 on mysite1, FY 82/83: received, paid, entry counts, distinct
payers, account and party totals and JV count / debit matched direct SQL on
`tabPayment Entry` / `tabJournal Entry`, all companies and NGI alone. Checked
in headless Chrome: company pick, Year / Daily gear, 82/83 + 83/84, dark theme,
390 px width.
