# new_study_v3: pre-registration (committed before any data pull)

Date: 2026-12-21. **This is a new, separate ledger.** It has 8 trials in total, listed in `trials.csv` (H1 counts as 2 sub-tests, H5 as 3). It does not reuse earlier trial IDs. The optional H6 is **excluded**, because it would push the ledger past 8.

## Common rules

**Splits**
- Design: up to 2017-12, or the asset's first 60% of history if that ends earlier.
- Confirmation: 2018-01 onward. Sealed and opened once at the end.
- Event studies are assigned to a split by filing date.

**Evaluation (fixed)**

| Grade | Requirements |
|---|---|
| VALIDATED | Same sign as predicted in both splits; positive net of costs; Bonferroni p < 0.05/8 across all 8 ledger trials; net effect ≥ 2%/yr (H5) or ≥ 1% per event (H1, H2) |
| PROMISING | Same sign and positive net, but fails Bonferroni or the size threshold |
| REJECTED | Sign flips, or negative net |
| INSUFFICIENT | Below the minimum sample: 30 events per split for H1/H2, 60 months per split for H5 |

**Reported per result:**
- effect size and 95% CI;
- MDE at 80% power (2.8 × SE);
- raw and Bonferroni p;
- trial count (8).

A null is informative only if its CI excludes effects beyond the VALIDATED threshold.

**Controls**
- Filing-date timestamps; no look-ahead.
- Event-study standard errors clustered by event month (overlapping windows).
- Survivorship stated: issuers without price data are dropped and counted.

**Price sources, in priority order**
1. yfinance, the primary source (the existing Yahoo daily cache from smallcap_edge_v1 is reused where it holds the ticker);
2. a direct Stooq CSV download as backup;
3. FRED (API key in the environment) for T-bills (DTB3);
4. Ken French Data Library for daily size-decile portfolios and NYSE ME breakpoints.

The report states which sources actually worked.

## H1: convert issue announcement effect (N3-H1a, N3-H1b)

**Events**
- One event per parsed issue (convert_conviction_v1/rerun parser: 1,506 issues, 872 issuers).
- Day 0 = the first parsed 8-K filing date of the issue. If that is not a trading day, day 0 is the next trading day.
- Only validated fields are used.
- Issuer CIK → ticker comes from SEC submissions (the current ticker), with the smallcap_edge_v1 CIK master for older Russell tickers.

**Benchmark**
- The Ken French daily ME-decile portfolio matching the issuer's market cap on day −2 (price × the latest SEC dei shares outstanding filed before day 0, compared against NYSE ME breakpoints).
- If shares are unavailable (mostly before 2009), the benchmark is the average of deciles 1–5. The share of events using this fallback is reported.

**Statistics**
- AR = r_i − r_benchmark.
- H1a: CAR[−1,+1]. Predicted negative; the literature gives about −1.7% (1984–99) to −4.6% (2000–08). It is descriptive only, because the window starts before the filing. "Net" is not applicable; it is graded on sign and size only.
- H1b: CAR[+2,+60], net of 20 bps, for a short opened at the day +1 close. Predicted negative (long-run underperformance); the alternative is a reversal (positive).
- An event needs at least 80% of its window's days with returns.

**Note:** the sample starts in 2001, so the pre-2000 vs arbitrage-era comparison cannot be tested.

## H2: parser terms as a signal (N3-H2)

**Composite score** = equal-weight z-scores (within filing year) of:
- conversion premium = conversion price / close on day −2 − 1;
- call-protection years = years from day 0 to the call date ("not redeemable" counts as years to maturity; missing is left out);
- coupon.

At least 2 of the 3 inputs are required. A higher score means weaker terms for the issuer.

**Test (only one):** CAR[+2,+252] vs the size benchmark, top tercile minus bottom tercile (terciles within the split), net of 20 bps. Predicted negative.

## H3 and H4: LLM tests

**H3:** sentiment from an LLM at temperature 0 vs Loughran-McDonald, using post-cutoff periods only, with a check that anonymized scoring still carries the signal.

**H4:** a NoPeek-style 2×2 design (before/after cutoff × original/anonymized text) on 100 pre-cutoff events, with the outcome-sign accuracy difference-in-differences. A null is plausible given the published result.

**Rule:** if the environment has no LLM API key of its own, both are marked INSUFFICIENT and stop, with no substitute. The session's own model credentials are not used for research scoring.

## H5: trend filter on other assets (N3-H5a/b/c)

**Rule (fixed; Faber):**
- Signal at month-end close: price > 10-month SMA of month-end adjusted closes.
- The position is taken at the next month's first-day open (adjusted open = Open × AdjClose/Close) and held until the following month's first-day open. Otherwise the money sits in T-bills.
- Cost: 10 bps per switch.
- The 10-month length is not tuned. Faber's own work shows no single length is optimal.

**Assets:** GLD (gold), VNQ (REITs), PREMX (T. Rowe Price Emerging Markets Bond fund, a mutual fund with NAV-based opens).

**Statistic:** the annualized net return difference vs buy-and-hold (Newey-West SE). Sharpe and maxDD are also reported.
