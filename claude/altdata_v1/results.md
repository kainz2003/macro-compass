# altdata_v1: unconventional public-data features. **NOT VALIDATED**: no feature passes discovery

Pre-registration: `PREREG.md` (commit f5d2537, before any feature was computed). 6 trials; the ledger goes from 539 to **545**. The panel is v4's survivorship-free S&P 500 panel (small caps are DATA-BLOCKED). Results from 2013 on are not a holdout.

## Feature status

| ID | Status |
|---|---|
| A1, A2, A7, A8, A9, A10 | Tested; all rejected at discovery |
| A1b cluster buys | PRIOR-TESTED (§2e: do not work in large caps); not re-run |
| A3 Risk Factors cosine | PRIOR-TESTED (IC 0.007, t 1.01; incremental t 0.46); not re-run |
| A4 federal contracts, A5 patents, A6 H-1B | BLOCKED: no CIK key, and name matching is disallowed |

## Discovery: residual IC6 vs v4, first half of each feature's sample

Pass required the correct sign and t ≥ 2. All values are sign-adjusted; the correlation columns are means of monthly Spearman correlations.

| Feature | Coverage (own window) | Discovery window | Residual IC | NW t | Min. detectable IC | IC top 20% size / rest | Corr v4 | Corr issuance | Corr leverage | Corr size | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A1 Insider net open-market purchases / mcap, 90d (+) | 91% | 2010-02 → 2018-05 | 0.0117 | **0.78** | 0.042 | -0.0103 / 0.0151 | -0.065 | 0.003 | -0.052 | -0.022 | REJECT (discovery) |
| A2 Red flags: 8-K 4.01/4.02/3.01 + NT 10-K/Q, 12m (−) | 100% | 2010-02 → 2018-05 | 0.0168 | **1.98** | 0.0238 | -0.0188 / 0.0204 | 0.028 | 0.035 | -0.014 | 0.055 | REJECT (discovery) |
| A7 Short-volume ratio 20d / 252d (−) | 94% | 2010-05 → 2018-07 | 0.0159 | **1.89** | 0.0236 | 0.0192 / 0.017 | 0.018 | -0.053 | -0.001 | 0.016 | REJECT (discovery) |
| A8 Congress net purchases / mcap, 90d (+) | 69% | 2014-04 → 2020-06 | 0.0038 | **0.55** | 0.019 | 0.014 / -0.0037 | -0.001 | -0.004 | 0.008 | 0.034 | REJECT (discovery) |
| A9 8-K 3.02 unregistered sales, 12m (−) | 100% | 2010-02 → 2018-05 | -0.0106 | **-0.99** | 0.03 | -0.0309 / -0.0076 | 0.053 | 0.159 | -0.043 | 0.042 | REJECT (discovery) |
| A10 Wikipedia views 4w / 26w (−) | 73% | 2016-02 → 2021-05 | 0.0077 | **0.84** | 0.0258 | -0.0162 / 0.0049 | 0.008 | 0.016 | -0.013 | 0.004 | REJECT (discovery) |

Gate 1 fails for all six features, so there is no confirmation, Holm, placebo, cost, DSR or concentration step. A2 (t 1.98) and A7 (t 1.89) fall just short. Under the pre-registration they are rejects, and they will not be re-tested.

## Matching audit and coverage

| Feature | Matching audit (100 random) | Coverage top 20% size / rest | Coverage range by year |
|---|---|---|---|
| A1 | exact CIK key, 0/100 | 100% / 89% | 29%–97% |
| A2 | exact CIK key, 0/100 | 100% / 100% | 100%–100% |
| A7 | ticker to PIT label by construction; FINRA files carry no names | 94% / 85% | 89%–99% |
| A8 | 96/100 automatic name match; the 4 mismatches checked by hand are correct (IBM, RTX, GE, VFC), so 0 errors | 76% / 67% | 0%–97% |
| A9 | exact CIK key, 0/100 | 100% / 100% | 100%–100% |
| A10 | 95/100 automatic; the 5 mismatches are correct renames or abbreviations (BXP, MAA, PTC, ADP, GHC), so 0 errors | 54% / 43% | 65%–76% |

## Event study (descriptive; pre-registered to run regardless of gates)

CAR from the availability date vs the equal-weight mean of the same FF12 industry × size tercile. Values are sign-adjusted so that positive means the expected direction. t uses date-clustered means.

| Event | CAR [0,+5] | CAR [0,+60] |
|---|---|---|
| A2 | +0.09% (t -0.06, n 413) | -0.76% (t -0.73, n 403) |
| A9 | +0.15% (t 0.76, n 595) | -0.54% (t -0.9, n 582) |
| A8_purchases | +0.05% (t 0.38, n 20551) | -0.03% (t 2.0, n 19600) |
| A8_sales | -0.02% (t 0.99, n 19106) | -0.07% (t -1.13, n 17936) |

No event shows an economically meaningful drift. The A8 purchase t 2.0 at +60 days comes with a negative pooled mean of −0.03%.

## Data built (raw data in `HIST_DIR`, outside git)

| Data | Location | Notes |
|---|---|---|
| FINRA Reg SHO daily short volume, 2009-08 → 2026-12, filtered to panel tickers | `ext/finra_regsho/` | FNSQ+FNYX before 2018-08 (no FNQC files exist), CNMS after. The venue change in 2018 is absorbed by the own-history ratio |
| Wikipedia daily pageviews | `ext/wiki/` | 538 articles via Wikidata P5531 (CIK); 647 of 821 panel labels mapped |
| Congressional trades | `ext/sc/congress-trading-monitor` | 64,648 trades, filing dates 2014+ |
| Insider Form 4 | — | Existing extracts |
| 8-K items and NT filings | — | Existing `sec_sub` |

Caveats:
- Form D is not in the cache (S&P 500 issuers rarely file it).
- A7 misses tickers that changed name (only the panel label's ticker is used).
- The delisting-return sensitivity was not reached because no portfolio was formed.
