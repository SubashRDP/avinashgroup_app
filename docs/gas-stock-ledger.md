# Gas Stock Ledger

LPG stock per company, pooled across its two warehouses. Read from Stock Ledger
Entries; writes nothing.

## The files

| File | Owns |
| --- | --- |
| `gas_stock_pool.py` | The one calculation: quantity, moving-average value, warehouse positions |
| `gas_stock_checks.py` | Data Check: what a person should look at |
| `gas_stock_ledger.py` | Filters, the four views, the panel above the table |
| `gas_stock_ledger_print.py` | Ledger prints (Standard, Legacy) and the landscape table for every other view |
| `test_gas_stock_ledger.py` | The promises below, no database needed |

All under `avinash_group_app/report/gas_stock_ledger/`.

## Views

| View | Group By |
| --- | --- |
| Ledger | Item, Warehouse, Party, Refinery, Movement |
| Summary | Month (BS), Day, Warehouse, Party, Refinery, Cylinder Size |
| Stock Book | Item, Warehouse |
| Data Check | - |

Old names still open: Detail, Daily Summary, Monthly Summary (BS), Refinery Summary.

## What it promises

- Opening + movements = closing, for quantity and for value.
- One period's closing is the next one's opening.
- In, Out and Balance are in one unit. The voucher's own quantity and UOM have
  their own columns, exactly as its lines state them.
- MT to 4 decimals, so rows add up to their totals.
- A movement filter drops opening and closing; the balance is then a running total.

## Value

Off by default. Receipts cost `incoming_rate`, not `stock_value_difference`, which
also holds ERPNext's revaluation of older stock. Sales are booked at zero cost and
move at the running average. Stock at or below zero is carried at the latest
purchase rate; that change is shown as "Stock repriced", and values say provisional.

## Gotchas

- The two warehouses never meet: one only grows, the other is always negative. Read
  the Total line. Value per warehouse means little for the same reason.
- On demo-nggroup sales came from FACT without older purchases, so the opening is
  hugely negative. See `year-end-reversal.md` for what was zeroed.
- Data Check never says which side of a mismatch is right, and corrects nothing.
- Frappe turns a report into a background (Prepared) one after a run over 15 s. If
  the desk says "This is a background report", untick Prepared Report on the Report.

## Tests

```bash
cd sites && ../env/bin/python -m unittest \
  avinashgroup_app.avinash_group_app.report.gas_stock_ledger.test_gas_stock_ledger
```
