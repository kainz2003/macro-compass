# smallcap_edge_v1: pre-registration (written before any return was computed)

## Universe and timing
- Point-in-time Russell 3000 June lists, 2010–2023. The 2013 list is missing, so the 2012 list is carried forward for 2013-07..2014-06 (it was known at the time).
- Holding window: the month after each list through the month of the next list.
- Small-cap universe ("SC"): members ranked below 1,000 by market cap at the June list month-end, the Russell 2000 proxy. Market cap = unadjusted price × shares outstanding from the latest first-reported SEC filing filed on or before the date.
- Signals use data at month-end t; returns are for month t+1.
- Fundamentals: first-reported XBRL values, each item usable only from its own filing date onward (`filed <= t`). Annual values from 10-K; stale after 18 months.

## Sample split (holdout opened once)
| Window | Months |
|---|---|
| Development | 2010-08 .. 2022-06 |
| Subperiods | S1 2010-08..2014-06, S2 2014-07..2018-06, S3 2018-07..2022-06 |
| Holdout | 2022-07 .. 2024-06 (24 months) |

The holdout is evaluated once, only for candidates that pass in development.

## Portfolio construction (fixed)
- Monthly quintile sorts within SC, equal-weighted.
- Long-short = Q5 − Q1, signed so that Q5 is the predicted winner.
- Also long-only Q5 minus the SC equal-weighted average.
- Newey-West t-statistics (3 lags).
- At least 30 names per leg is required, otherwise the month is skipped.

## Data-caveat runs (each counted as a trial)
| Code | Treatment |
|---|---|
| P | Pessimistic terminal returns for the 266 missing names (and any name whose terminal observation is absent): −100% for bankruptcy or listing failure, 0% for merger, −30% for unknown or other |
| X | The 266 missing names excluded entirely |
| N | No sye3124: its months removed; names left without a terminal observation get the P treatment |

Headline = P. A result must have the same sign and t > 2 in X and N.

## Costs (per side, by 3-month average daily dollar volume)
| ADV | Low (bps) | Mid (bps) | High (bps) |
|---|---|---|---|
| > $20m | 10 | 20 | 40 |
| $5–20m | 25 | 50 | 100 |
| $1–5m | 50 | 100 | 200 |
| < $1m | 100 | 200 | 400 |

Capacity: square-root impact, cost = daily vol × sqrt(trade $ / ADV $), added to the mid-scenario half-spread. Capacity is the AUM at which net alpha reaches 0.

## Hypotheses (signal → direction)
1. **Value:** B/M+, E/P+, EBITDA/EV+, FCF/P+
2. **Quality:** ROA+, GP/A+, accruals−, leverage−, F-score+
3. **Momentum:** 12-1+, industry-adjusted 12-1+
4. **Volatility:** low vol+ (60-day daily sd)
5. **Investment:** asset growth−
6. **Size within SC:** small+
7. **Combinations:** value+quality (equal rank average); value+momentum; quality+momentum; value+quality+momentum
8. **Junk filter:** SC size effect inside (a) all names, (b) excluding unprofitable, (c) excluding top-quintile leverage, (d) excluding bottom-quintile F-score
9. **Statements:** net share issuance−, buyback yield+, Δgross margin+, ΔWC/assets−, cash runway (unprofitable firms; short runway−)
10. **Macro:** each of the 8 single factors' long-short return split by regime (rate level high/low, curve slope, credit spread, CPI YoY, new orders YoY, dollar YoY, real-time Sahm recession flag); difference t-test. SC minus large-cap (R1000 proxy) return by regime.
11. **Events:** Russell deletions post-list drift (Jul–Dec)+; additions drift−; insider net open-market buying (Form 4 code P, last 3 months)+; January SC minus large-cap; turn-of-year. Short interest: data only from 2021-06, so it is recorded as untestable.
12. **Distress:** expanding-window logit hazard of failure exit (bankruptcy, listing failure); avoid the top-decile hazard. Acquisition hazard: long the top decile.
13. **Liquidity:** Amihud illiquidity+ (premium); dollar volume−
14. **Sector and period:** every passing signal rerun excluding biotech/pharma (SIC 2833–2836, 8731), energy (SIC 1300–1399, 2900–2999), financials (SIC 6000–6799), and excluding 2020–2021.

## Statistics and trial counting
- Every signal × universe filter × parameter × data-caveat run is one trial, appended to TRIAL_LEDGER.json (the start is 545).
- Deflated Sharpe ratio uses the full ledger count.
- Benjamini-Hochberg q and Bonferroni on development p-values use all trials in this study.

A candidate must pass all of the following:
- development P-run t ≥ 2 and Bonferroni-adjusted significance or DSR > 0.95;
- the same sign in X and N;
- positive in all three development subperiods;
- positive net of mid costs.
Then the holdout is opened once.
