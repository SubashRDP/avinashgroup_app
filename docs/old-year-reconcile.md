# Old-year reconcile: no unpaid bill up to 82/83

Script: `avinashgroup_app/scripts/old_year_reconcile.py`. Goes with the year-end reversal
(`docs/year-end-reversal.md`).

## Why

FACT brought the sales across, but not which receipt paid which bill. So thousands of old
bills show outstanding even when the customer owes nothing. Credit control
(`custom_code/SalesInvoice/credit_control.py`) and the ageing reports count those bills.

Rule agreed on 3 Dec 2026:
- A bill the customer paid is linked to that payment.
- A bill still open after the year-end reversal is linked to the reversal.
- Nothing dated after 16 Jul 2026 takes part. No 83/84 receipt pays an old bill, and no
  83/84 bill is touched.

## Order (per company)

| # | Command | What it does |
|---|---|---|
| 1 | `old_year_reconcile.run(company, step="pay")` | Receipts (also those on the advance account) and ordinary journal credits pay the customer's bills: first the bill of the same day and amount (cash / POS), then oldest first. JV Type "Opening Entry" journals are skipped. Linking an advance receipt posts Cr Debtors / Dr Advance on the receipt, dated in the old year. |
| 2 | `year_end_reversal.run(company, include_8283=1, ...)` | The zero, built from the ledger as step 1 left it. |
| 3 | `old_year_reconcile.run(company, step="rest")` | Open bills are linked to the reversal's and lump entries' Debtors credits. Unallocated receipts are linked to the reversal's debit on the advance account. Links only, no GL. |

Step 1 refuses once a reversal of 82/83 exists, and step 3 refuses before one exists.

**If the zero is already posted** (as on live for GEPL, 3 Dec 2026):

| # | Command | What it does |
|---|---|---|
| 1 | `old_year_reconcile.run(company, step="pay", ignore_reversal=1)` | Same as above. Afterwards Debtors and Advance are off zero per customer in 82/83. |
| 2 | `year_end_reversal.run(company, include_8283=1, top_up=1, ...)` | Posts a second, small 82/83 reversal of what step 1 moved. |
| 3 | `old_year_reconcile.run(company, step="rest")` | As above. |

Every step works the same way:
- The default run is a trial. It reconciles each customer, reports what is left, and rolls back.
- `commit=1, confirm="<company name>"` keeps the result and commits customer by customer. A
  stopped run can simply be started again.
- `report_only=1` only shows what is open.
- `customers="A,B"` tries a few customers.
- A customer that fails is rolled back and listed; the run goes on.

```
bench --site SITE execute avinashgroup_app.scripts.old_year_reconcile.run --kwargs '{"company":"GEPL","step":"pay","report_only":1}'
bench --site SITE execute avinashgroup_app.scripts.old_year_reconcile.run --kwargs '{"company":"GEPL","step":"pay"}'
bench --site SITE execute avinashgroup_app.scripts.old_year_reconcile.run --kwargs '{"company":"GEPL","step":"pay","commit":1,"confirm":"Grishma Enterprises Pvt. Ltd."}'
```

## GEPL on demo-nggroup, 3 Dec 2026

| | Bills open up to 82/83 | Receipts unallocated |
|---|---|---|
| Before | 16,751 = 38,02,36,285.64 | 9,946 = 15,53,30,751.98 |
| After step 1 (13,530 bills by receipt, 5,826 of them same day and amount) | 6,257 = 22,48,08,390.47 | 59 = 15,08,984.28 |
| After step 3 (trial) | 0 | 0 |

- Step 1: 515 customers in about 25 minutes, no failures.
- The zero after step 1 needed 180 lines for 82/83, instead of 985.

## Landmines

- **Step 1 before the zero.** Run after it, step 1 leaves Debtors and Advance off zero per
  customer in 82/83. `ignore_reversal=1` exists for test copies only.
- **ERPNext's `allocate_entries` is too slow.** It walks every bill for every payment, so the
  oldest-first allocation is done in the script. The linking itself is ERPNext's
  `reconcile_allocations`.
- **Frappe's 200,000-writes limit.** One customer with 4,775 cash bills goes over it, so the
  limit is raised for the run and each customer is its own transaction.
- **Credit notes are not used as payment.** ERPNext would create a new journal for each. None
  are open up to 82/83.
- **Later receipts already on old bills are reported, not changed.** On GEPL there are 6
  (61,800), left for accounts to decide.
