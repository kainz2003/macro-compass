# Lookahead audit by data family
Measured checks: `results/lookahead_checks.csv`. A test in `tests/` cuts all data after a date and confirms that earlier scores do not change.

| Family | When it becomes known | Checked | Result |
|---|---|---|---|
| EDGAR fundamentals | filing date strictly before the month-end | filing at least 1 day old; median 91 days from period end to use | OK. 143 of 1.17 million rows (0.01%) carry a period end on or after the as-of date. The filings were already public; the period labels look like filer errors |
| Public OSAP signals | authors' lags (about 6 months for annual accounts) | IC one month later is almost the same; 2.6% of GP values change in January-March | OK. The authors use today's Compustat, so later restatements may be included |
| Index membership | list at that month-end | 473-498 matched members a month; 68% of 1996 members later left | OK, no survivorship |
| Prices, splits | adjusted closes | 466 daily moves above 45%; those among S&P members look like real events (2008 banks, AIG, Globe Life) | OK for splits. **Unverified:** MRNA +177% on 2026-08-19 (affects H1 only) |
| Market caps | month-end | cap change differs from return by 40+ points in 0.14% of firm-months | OK. The own 2026 panel gave GOOG and GOOGL the full company cap each; fixed for H1 |
| Macro | CPI one month late, never revised; rates and spreads at month-end | release lags in code | OK, except unemployment, industrial production and NFCI, which are revised series. No lead uses them |
| 10-K text, SEC events | filing date | same store as fundamentals | OK |
| Frozen v4 score | trained on data that overlap 2010-2026 | design | **Not clean:** T3 and v5-A are in-sample in X2, X3 and H1 |
| Proxy v4 "distilled" | fitted on 2016-24, used on 2010-15 | design | Lookahead by construction; used only to measure similarity |
| Final month of delisted firms | not in free data | drop / zero / assumed-loss versions | changes active return by 0.1 point or less, except in the 12-month window R4 (C5 up to 1.7 points) |
