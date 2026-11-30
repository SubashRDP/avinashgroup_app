# Year-end reversal script

`avinashgroup_app/scripts/year_end_reversal.py` posts one Journal Entry per company per closed year that takes the
year to zero. The module docstring says why, and what it refuses to do.

1. Take a backup: `bench --site SITE backup`. Run when nobody is entering: saving a Journal Entry of the company waits.
2. Read only: `bench --site SITE execute avinashgroup_app.scripts.year_end_reversal.run --kwargs '{"company": "NGN", "report_only": 1}'`
3. Trial: the same without `report_only`. It posts, checks every account and party is zero, and rolls back.
4. Keep it: add `"commit": 1, "confirm": "<full company name>"`. The log is written to the site's `private/files`.

82/83 is left out unless `"include_8283": 1`. The report lists lump entries still posted in later years; until they
are cancelled and FACT's opening is in, customers show too low and credit control lets them buy.
A year that is already zero is skipped, so a second run posts nothing. To undo, cancel the entries by hand.
