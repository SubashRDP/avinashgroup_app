# Daily Sales and Purchase

`/app/query-report/Daily Sales and Purchase`. Code:
`avinashgroup_app/avinash_group_app/report/daily_sales_and_purchase/`.
Built and checked on demo-nggroup, December 2026.

It answers, for any day or period: what came in, what went out, in which UOM, for
how much money, and how much gas is left.

## Views

| View | Rows |
| --- | --- |
| Summary (default) | Per company and item, a heading (closing stock when an opening is entered, "Purchases Entered To" when purchases lag), then Purchase, Sales and Margin rows in one set of columns: Quantity, Unit, Rate, Amount, the period before, Change %. With several companies, a Group block per item that leaves out their sales to each other; then Total Purchase, Sales and Margin |
| Day, Item and UOM | Per day: each item's opening, one line per UOM (14.2 KG, 5 KG, 1 MT ...), returns on their own line, total with closing balance |
| Day Total | One line per day and item: opening, bought, sold, closing; with a chart |
| Period by UOM | Same as the first, for the whole period at once |
| Vouchers | Every bill line with party, branch, vehicle and a running balance; a receipt not yet billed says so |

**Items**: LP Gas / All Goods (stock items) / Goods and Charges (adds freight,
fees and expenses; use this one to agree sales with the Sales Register).
**Weight In**: Kg (default) or MT. Changes every weight, the gas balance and the rate
on total lines (per MT or per Kg); UOM quantities and amounts stay the same.
**Show VAT** adds VAT and the amount including VAT. All other amounts are before VAT.

## Rules

1. **Weight = quantity x the size in the UOM's name** (14.2 KG = 14.2, 1 MT =
   1,000). The conversion factor on the bill is not used: many bills carry a wrong one.
2. **Purchase = goods received.** Each Purchase Receipt, plus each Purchase Invoice
   line that bills no receipt. The bill of a counted receipt is not counted again.
   So purchases here agree with receipts, not with the Purchase Register's bill dates.
3. **Balance = opening + purchase − sales ± adjustment**, one stock per company and
   item (the Purchase and Sales warehouses are only an accounting split). In MT for gas.
4. **The count starts at the fiscal year start** from 0, or from a Stock
   Reconciliation: "Opening Stock" = stock at the start of its day, "Stock
   Reconciliation" = stock at the end of its day. Enter every warehouse of the item
   in the same count: the lines are added up as the company's whole stock.
   *Count Stock From* overrides the start. A period over two fiscal years has no balance.
5. **UOM Balance** appears only for cylinder sizes the company buys ready filled
   (GEPL). A plant buys in MT and fills cylinders, so it has no stock per size.
6. **Balance Amount** = balance x last purchase rate. Blank when the balance is zero
   or below. It is not the accounts' stock valuation.
7. **With Show, Branch, Customer or Supplier set there is no balance**: part of the
   movement cannot give the stock. A user limited to branches never sees one.

8. **Group companies.** A customer or supplier whose name (without "Pvt. Ltd.",
   brackets or "(Ven)") or PAN is one of the seven companies is a group party.
   With two or more companies chosen, a sale between two of them is left out of
   the Group lines and the cards: it is the same gas twice. It is not shown
   as a row of its own.
9. **Margin** = sales less the same weight at the period's average purchase
   price (the last purchase price if nothing was bought). A spread before
   filling, transport and other costs, not the accounts' cost of sales; it is
   not thrown off when purchases are entered late.
10. **The period before** is the Nepali month before when a whole month is chosen,
    else the same number of days just before.

## Cards

Gas Sold, Sales Amount, Gas Bought, Purchase Amount, Gas Gross Margin, Margin per
MT, 14.2 kg Cylinders Sold (real cylinders, not MT ÷ 14.2), Gas Stock ("Not known"
until an opening stock is entered), and "Purchases Entered Only To" in red when
purchases lag. With several companies the figures are outside the group.

## What the notes on the report mean

- *Purchases are not entered as far as sales* (shown first): Bought and the stock
  are short for the period; margin is not.

- *No opening stock is entered*: enter the 1 Shrawan stock as Opening Stock.
- *Last purchase entered is ...*: sales are entered further than purchases, so the
  balance is too low until purchases catch up.
- *Billed with a wrong conversion*: MT here is right, Stock Ledger is not.
- *Price per kg cannot be gas*: the UOM itself is wrong on that bill (cylinders typed
  as MT). The figures include it as typed; fix the bill.

## Found in the books (83/84 to Mangsir, demo-nggroup)

- Wrong conversions from 19 Aug 2026: 1 MT at 14.2, 450/50/5 KG at 14.2, 14.2 KG at 1.
  Gas Stock Ledger and Stock Balance are wrong by this much, the report is not.
- GEPL: purchases of 14.2 KG with Update Stock unticked are missing from stock.
- NGN-GRN-83/84-00089: 17.59 MT received in "Nos".
- GEPL 82/83: 114 purchase lines of cylinders typed as "1 MT" (17,167).
- No company has an opening gas stock for 83/84.

## Tests

```bash
cd sites && ../env/bin/python -m unittest \
  avinashgroup_app.avinash_group_app.report.daily_sales_and_purchase.test_daily_sales_and_purchase
```

## Not done

Own print layout (the desk's Print / Excel work) and a link in the Nepal Gas Reports workspace.
