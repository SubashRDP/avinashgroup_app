# Accounting dashboard

Dashboard at the top of the stock **Accounting** workspace (`/app/accounting`),
in the same style as the Selling / Buying / Payroll dashboards (orange accent).

Code: `avinashgroup_app/accounting/accounting_dashboard.py` (data),
`public/js/accounting_dashboard.js` (page), placed by `public/js/trade_workspace.js`,
styled by `public/css/trade_dashboard.css` (`.mode-accounting`). Periods,
company / branch scope and the trend's columns come from
`sales_purchase/dashboard.py` (`_period`, `_scope`, `_buckets`).

## What a user sees

```
[ hero: Company ▾  Branch ▾  Month | Fiscal year  ‹ Shrawan 2083 ›  ⟳ ]
[       Money received  Rs 37.63 Cr  ▲70% vs Ashadh     Receipts | Payments | Journal entries ]
[ Money received | Money paid | Net flow | Journal entries ]
[ Trend: Received / Paid per day (or BS month), grey line = previous period ]   [ Cash and bank balance ]
[ Money came into (account) | Money went out of (account) ]
[ By company | Journal entries by JV Type ]                                       [ Top payers ] [ Top payees ]
[ Reports: Ledgers / Cash & bank / Statements / Receivable & payable → new tab ]
```

- **Money in / out** = submitted Payment Entries (Receive / Pay), company
  currency. Internal Transfers are shown separately in the hero note, not in
  in / out. Receipts booked through a Journal Entry are not counted (same rule
  as the CEO Dashboard and the Selling / Buying "Money received" tile).
- **Journal entries** by JV Type (`custom_p_type`): bars by number of entries,
  with the total debit beside each (a few huge contra / opening entries would
  flatten the rest if bars went by amount).
- **Cash and bank balance** loads in a second call (`get_balances`), after the
  page is on screen: GL balance up to today of leaf accounts with root type
  Asset and account type Cash / Bank; inter-company accounts (named after one
  of our companies) left out — same rule as `ceo_dashboard/money.py`. Shown as
  the ledger has them; some figures on the data copies cannot be right
  (NGI "cash" Rs 116 Cr, a Global IME account at −Rs 113 Cr). Branch does not
  apply to balances.

## Who sees what

Accounts User, Accounts Manager, System Manager. Payment / Journal Entry figures
go through `frappe.get_list` (Company / Branch User Permissions, fiscal-year
rule). The balance query is raw SQL on the GL scoped to the companies the user
may see, and needs read permission on GL Entry.

## Speed (mysite1, 5.6M GL rows)

- Main figures: ~7 s the first time for a month with all companies, ~0.6 s for
  one company; cached 5 min (month) / 30 min (fiscal year).
- Balances: ~2-5 s cold with `force index (fin_stmt_agg_index)` (17-60 s
  without it); cached 30 min.

## Tested

2026-11-15 on mysite1, real data (Shrawan / Bhadra 2083, FY 82/83): received,
paid, transfer and JV totals matched direct SQL on `tabPayment Entry` /
`tabJournal Entry` for all companies and for one company; the trend added up
to the total. Checked in Chrome. Local data stops in August 2026, so the
current month is nearly empty there.
