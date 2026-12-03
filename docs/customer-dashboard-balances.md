# Customer Dashboard tab: Cylinder and Gas

Customer form → **Dashboard** tab → **Stats**.

| Shown | Figure |
|---|---|
| Annual Billing | ERPNext's own (submitted Sales Invoices this fiscal year) |
| **Cylinder** | Record of Deposit Cylinders "1013" (313102) + Debtors (143101) + Advance from Customer (347959) |
| **Gas** | Debtors (143101) + Advance from Customer (347959) |
| Loyalty Points | ERPNext's own, only if any |

ERPNext's **Total Unpaid** is no longer shown for customers. It summed every
account with the customer as party (deposits included), so it mixed gas money
with refundable cylinder deposits. Supplier forms are unchanged.

## How it works

- `custom_code/customer_dashboard_balances.py` — `doc_events` Customer `onload`
  adds `cylinder_balance` and `gas_balance` to each company row of
  `__onload.dashboard_info` (filled by ERPNext's Customer.onload just before).
- `public/js/customer_dashboard_balances.js` (Customer `doctype_js`) — wraps
  `erpnext.utils.set_party_dashboard_indicators` and draws Annual Billing,
  Cylinder, Gas for Customer; anything else goes to ERPNext's original.

## Rules

- All companies: accounts are matched by **account number**, so each company
  uses its own 313102 / 143101 / 347959. A company without one of them (GEPL,
  GLMI, SGU have no 347959) just adds 0 for it.
- Balance = debit − credit of non-cancelled GL Entries for the customer, all
  dates. **Positive = customer owes us; negative = we hold their money**
  (advance or deposit).
- One block per company when the customer has entries in more than one. A
  company with only a deposit or advance (no Sales Invoice) also gets a block,
  with Annual Billing 0.
- If the balance query fails, the error goes to Error Log ("Customer dashboard
  balances") and the form shows ERPNext's original stats.

## Changing the accounts

Edit the three `*_NO` constants at the top of the Python module, then
`bench --site <site> clear-cache`.
