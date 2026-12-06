# board_kit — every module dashboard, built like the CEO Dashboard

The Selling, Buying, Accounting, Stock and Payroll dashboards follow the
CEO Dashboard (`/app/ceo-dashboard`) in look, charts and behaviour, so they
read as one product. The CEO Dashboard itself is not built on this kit (it
came first and has its own cards); the kit copies its parts.

## Pieces

| File | What it is |
| --- | --- |
| `board_kit/timeline.py` | Server side shared by every board: fiscal-year pick → timeline (BS months and their AD dates, "data through"), companies the user may see, the cache. |
| `public/js/board_kit.js` | `avinash_board.mount(el, spec)`: filter bar, top tiles, zones, cards, gear charts, bar lists, tooltip, reports, drawer. |
| `public/css/ceo_dashboard.css` | The CEO Dashboard's own stylesheet, loaded as-is: every colour and style. |
| `public/css/board_kit.css` | The little the boards need on top (reports list, workspace spacing). |
| `public/js/trade_workspace.js` | Puts a board on its stock workspace (`/app/selling` …) and loads the files with its own `?v=` (`BOARD_ASSET_VERSION`). |

Each board = one whitelisted `get_board(fiscal_years=None, force=0)` in its own
module plus one spec file in `public/js/`:

| Board | Server | Spec |
| --- | --- | --- |
| Selling / Buying | `sales_purchase/dashboard.py` `get_board(mode, …)` | `public/js/trade_dashboard.js` |
| Accounting | `accounting/accounting_dashboard.py` | `public/js/accounting_dashboard.js` |
| Stock | `inventory/stock_dashboard.py` | `public/js/stock_dashboard.js` |
| Payroll | `payroll/payroll_dashboard.py` | `public/js/payroll_dashboard.js` |

## How a board works (the CEO's logic)

1. The browser asks once per fiscal-year pick. The server answers with
   `timeline.header(...)` plus the board's rows, cached 30 min per user
   (`timeline.cached`); Refresh (⟳) reads again.
2. Day rows start with the AD date and the company index:
   `[date, company, ...dims, ...values]`. They cover the whole timeline (the
   picked years and one year before), so tiles get a 24-month sparkline and
   the Year gear has last year beside this one.
3. Lists that are only ever shown for the picked years (top parties, items,
   departments) are summed per company (× branch) over the picked years only,
   with no date: `[company, ..., key, values]`.
4. Every click is computed in the browser: company / branch picks narrow
   everything, the gear (Year / Quarterly / Monthly / Daily) re-buckets day
   rows, a click on a bar opens it one unit down ("‹ Back" and crumbs),
   Bars / Line / Pie and Table switch the drawing.
5. Figures go through `frappe.get_list` wherever the old board did, so a user
   sees what their list views show (role, Company / Branch User Permissions,
   the fiscal-year rule).

## A spec

```js
avinash_board.mount(el, {
  key: "selling", title: "Selling",
  method: "avinashgroup_app.sales_purchase.dashboard.get_board", args: { mode: "selling" },
  extras: [{ key: "bal", method: "...get_balances" }],   // later calls; cards with needs: "bal" wait
  dims: { br: { label: "Branch", picker: true, name, key, fromKey, items, show } },
  tiles: (c) => [{ hero, zone, label, value, foot, spark, sparkFmt }],
  zones: [{ key, zone, title, kpis?, hidden?, cards: [
    { name, type: "gear", span, title, kind: "amt"|"kg"|"count", grains?, ratio?,
      series: (c) => [{ label, cls: "cur"|"bill"|"coll", rows, val, ok, date? }] },
    { name, type: "bars", span, title, dim?, share?, max?, fmt?, items: (c) => [{ val, label, sub, cur, tipRows? }] },
    { name, type: "table", rows: (c) => ({ headers, rows }) },
    { name, type: "html", render: (c, kit) => html },
  ] }],
  reports: { method: "...get_menu", args, zone },
});
```

`c` (the context) gives the data (`c.d`, `c.extra`), the picks (`c.co(i)`,
`c.on(dim, v)`, `c.inWin(date)`), sums (`c.sum`, `c.group`, `c.months24`,
`c.companyItems`) and the CEO's number formats (`c.rs`, `c.mt`, `c.num`,
`c.cnt`, `c.inr`).

## Colours

Only the CEO's. Zones: `sales` (blue), `buy` (orange), `money` (green),
`credit` (purple), `cust` (teal). Series: `cur` / `bill` (accent), `coll`
(second colour). A board never brings its own palette.

## Not copied from the CEO Dashboard

- URL state: the boards sit on stock workspaces whose URL is not ours.
- Comparison badges ("+12% vs last year"): off on the CEO Dashboard too.
- The Map screen and the CEO's own cards (credit snapshot, gone quiet …).

See `docs/module-dashboards.md`.
