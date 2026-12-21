# boring_v2: pre-registration (committed before any score computation or test run)

Date: 2026-12-21. **New ledger, with a hard cap of 12 sub-trials** (listed in `trials.csv`). boring_v1 is not re-graded, and 2010-01 to 2012-12 is treated as used and **excluded** from both splits. The data search and the Step 2 decision are in `DATA_COVERAGE.md`.

## Frozen score

The score is identical to boring_v1 (the files `sic_boringness.csv` and `name_words.json` are copied unchanged):
- three components (A industry, B name, C age), each converted to monthly cross-sectional deciles;
- composite = equal-weight mean of the three deciles, re-ranked to deciles;
- the same name rule, using the point-in-time EDGAR former name covering month m, else the current EDGAR name.

**SIC** is the current EDGAR SIC (caveat: not historical).

**C (age) is replaced by true firm age** = years from the founding year to m. Sources, in priority order:
1. Ritter founding year, matched by CRSP PERMNO. Founding years of 1900/1901 mean "no later than".
2. Wikidata inception (P571), via the CIK.
3. Otherwise a **lower bound** = years since the earliest of the first price date in sp500-data (data starts 1968) and the first EDGAR filing, flagged `age_lb`.

The share of lower-bound ages is reported.

## Universe, data and timing

**Universe:**
- S&P 500 members at month-end m (`membership_intervals`, start ≤ m < end).
- The member needs a validated CIK with both SIC and name; otherwise it is excluded from scoring.
- This is the survivor-tilted scored subset: 58% of member-months, 17% of dead-firm member-months.

**Prices and returns:**
- Prices: `sp500-data` `adj_close`.
- The return for month m+1 is the last adjusted close in m+1 divided by the last adjusted close in m, minus 1.
- A name delisted during m+1 earns its return to its last price. A name with no price in m+1 is dropped, and the drops are counted.

**Costs:** 10 bps per side on |Δweight| (all names are large caps; there is no market cap available for a small/large split).

**Weighting:** equal weight. Value weighting is **unavailable** before 2009 (no shares data).

**Splits:**
- Design: returns 1996-02 to 2009-12 (167 months).
- Excluded: 2010-01 to 2012-12.
- Sealed confirmation: 2013-01 to the latest month, opened once.

**Factors:** Ken French FF5 (2×3) + momentum.

**Macro (FRED):** DGS10, BAA10Y, USREC.

## Trials (Bonferroni α = 0.05/12; predicted sign positive = boring minus exciting)

| ID | Test |
|---|---|
| B2-T1a | Composite LS: deciles 8–10 minus 1–3, EW, net |
| B2-T1b | Long-only deciles 8–10 minus the EW scored universe, net (long leg's costs) |
| B2-T2a / T2b / T2c | Single sorts on industry A / name B / true age C: percentile > 0.7 minus ≤ 0.3 |
| B2-T2d | **Industry component only, portfolio level** (see below) |
| B2-T3a | FF5 + momentum alpha of the T1a net series (the same series as T1a, logged as requested) |
| B2-T3b | Fama-MacBeth, return(m+1) on the composite z with **available controls only**: momentum 12-1 and 3-month daily volatility (winsorized 1/99). Size, B/M, profitability and investment are **unavailable before 2009 and are not substituted**. Effect = coefficient × (mean z, deciles 8–10 minus 1–3), annualized, gross. |
| B2-T4a / T4b | Boringness × B/M and × GP/A: **INSUFFICIENT by construction** (no fundamentals before 2009). Logged. |
| B2-T5 | T1a net LS by regime: DGS10 6-month change > 0 vs ≤ 0 at m; BAA10Y above vs below its trailing 120-month median at m; NBER recession vs expansion in m+1. Each state needs ≥12 months per split. VALIDATED only if some state meets every criterion at α = 0.05/72. |
| B2-T6 | Small banks: **INSUFFICIENT by construction** (the S&P 500 has no small-cap banks, and there are no market caps). Logged. |

**B2-T2d details:**
- Each of the 49 Ken French industries gets a rating: the mean `sic_boringness` rating over every 4-digit SIC in its definition (`Siccodes49`).
- Industries in the top 30% of ratings form the long leg, the bottom 30% the short leg. Equal weight across industries, using each industry's value-weighted return.
- Industries with missing returns (−99.99) are excluded that month, and a leg needs ≥5 industries.
- Splits: design 1926-08 to 2009-12, confirmation 2013-01 onward.
- Alpha uses FF5 + momentum from 1963-07. This test is survivorship-free, but it **tests the industry component only**.

**Minimum sample:** ≥120 design months and ≥60 confirmation months. Stock-level legs need ≥30 names per month (months failing that are dropped).

## Evaluation (same as v1)

| Grade | Requirements |
|---|---|
| VALIDATED | Net mean > 0 in design and in confirmation; pooled net > 0; pooled FF5 + momentum alpha with NW(12) p < 0.05/12; pooled net alpha ≥ 2%/yr |
| PROMISING | Same sign and positive net, but fails Bonferroni or the size threshold → forward test only |
| REJECTED | Sign flip, or net negative |
| INSUFFICIENT | Below the minimum sample, or data unavailable |

**Reported per trial:** effect and 95% CI, t, raw and adjusted p, deflated Sharpe, and the survivorship statement.

A null is informative only if the CI excludes net alpha above 2%/yr.

## Ex-ante minimum detectable effect (80% power)

Assuming a residual LS volatility of 6%/yr (smaller legs than v1, whose realized value was about 3.6%), MDE = 2.8·σ/√years:

| Sample | MDE |
|---|---|
| Design (13.9 years) | ≈4.5%/yr |
| Confirmation (≈13.9 years) | ≈4.5%/yr |
| Pooled | ≈3.2%/yr |
| T2d pooled alpha (1963-07 onward, about 47 years) | ≈2.5%/yr |

These are above the 2% threshold, so informative nulls are unlikely; this is accepted in advance.

## Required checks (diagnostics, not trials)

1. Sector-neutral T1a (composite ranked within sic2).
2. Age vs IPO effect: Fama-MacBeth of return(m+1) on the true-age percentile, with a recent-IPO dummy (first listing within 3 years; listing = Ritter offer date, else first price date) and log(1 + years since listing).
3. T1a excluding banks (SIC 60xx) and utilities (49xx).
4. Survivorship gauge: monthly EW return of the scored subset minus the EW return of all S&P 500 members.
5. Correlation of boringness with momentum, low volatility and industry R².
6. Subperiods 1996–2007, 2008–09 and 2013+; a sensitivity check excluding the dot-com years 1998–2002.
7. Share of lower-bound ages.

Every result carries this **survivorship statement:** the prices are survivorship-free, but the scored subset under-covers dead firms (17% of their member-months).
