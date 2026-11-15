# Stock dashboard

Dashboard at the top of the stock **Stock** workspace (`/app/stock`), in the
same style as the Selling / Buying / Accounting / Payroll dashboards (olive
accent).

Code: `avinashgroup_app/inventory/stock_dashboard.py` (data),
`public/js/stock_dashboard.js` (page), placed by `public/js/trade_workspace.js`,
styled by `public/css/trade_dashboard.css` (`.mode-stock`). Periods, company
scope and the trend's columns come from `sales_purchase/dashboard.py`.

## Movement only

No "stock in hand" and no stock value, on purpose (agreed 2026-11-15):

- Gas is issued from stock on every Sales Invoice, but most gas purchases are
  not received into stock (Shrawan 2083, NGI: 26.9 lakh kg out, 2.1 lakh kg
  in), so the LP Gas bins run to about −9.7 crore kg on mysite1.
- Sales Invoice stock entries have valuation rate 0, so value reads as zero.

The page shows what moved, which comes straight from submitted documents. A
small card on the page says why there is no balance.

## What a user sees

```
[ hero: Company ▾  Month | Fiscal year  ‹ Shrawan 2083 ›  ⟳ ]
[       LP Gas out  53.30 L kg  vs Ashadh      Stock entries | Warehouses ]
[ Gas sold | Sales returns | Gas received | Net change ]            (all kg)
[ Trend: gas out per day (or BS month), grey line = previous period ]   [ What moved the gas ]
[ By warehouse | By company ]                                          [ Other items moved ]
                                                                        [ Why no stock balance? ]
[ Reports: Gas & sales / Stock / Analysis → new tab ]
```

- **LP Gas** = items whose Item Group is named "LP Gas" (one per company, Kg).
- Out / in = Stock Ledger Entries with negative / positive quantity, not
  cancelled. Sales Invoice / Delivery Note / POS Invoice: out = sold, in =
  sales return. Purchase Invoice / Receipt: in = purchased, out = purchase
  return. Anything else (Stock Entry, Reconciliation) = other.
- **Other items** (stove parts, paint, raw material…) are listed per item in
  their own unit, never added together.
- Warehouse labels put the company first ("NGI · Gas Purchase / Stock (Sales)")
  because every company has warehouses with the same name.
- No branch filter: Warehouse and Stock Ledger Entry have no branch.

## Who sees what

Stock User, Stock Manager, Accounts Manager, System Manager, with read
permission on Stock Ledger Entry. Figures go through `frappe.get_list`
(Company User Permissions apply). Out and in are two queries because get_list
does not allow a CASE in its fields.

## Speed (mysite1, 128 MB InnoDB buffer pool)

A month: under 1 s cold (Shrawan with all companies ~10 s the very first time,
then cached). A fiscal year reads ~2.6 lakh wide ledger rows: ~20 s cold, then
cached 30 min. Expect better on live (bigger buffer pool).

## Tested

2026-11-15 on mysite1, real data: gas out / in and entry counts matched direct
SQL on `tabStock Ledger Entry` for Shrawan (all companies and NGI only) and
Ashadh 2083; the sold / returned / purchased split and the trend add up to the
totals. Checked in Chrome. Local data stops in August 2026.
