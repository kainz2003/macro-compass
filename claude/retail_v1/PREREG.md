# retail_v1: pre-registration (committed before any strategy result)

Research only. Frozen v4, its scheduled tasks, the industry forward tests and all production files stay untouched.
The best possible outcome is a **FORWARD-TEST CANDIDATE**.

## 0. Data repair (done; zero trials): `mcap_repair.json`

SEC share counts contain unit errors: some market caps reach $155 trillion before 2016, and caps are also wrong after 2016.

**Causal repair** (`scripts/mcap_repair.py`):
- A month whose implied share count is more than 3× away from the trailing 12-month median of earlier months is replaced by that median.
- A name whose turnover (12-month dollar volume ÷ cap) is below 1% or above 50× the cross-sectional median gets a dollar-volume-implied cap.
- Flags: 646 share-count spikes and 894 turnover outliers.

**Gate** (cap-weighted point-in-time S&P members vs ^SP500TR): **passed.**

| Period | Our CAGR | S&P CAGR | Correlation | Tracking error |
|---|---|---|---|---|
| 2010–15 | 13.0% | 13.2% | .998 | 1.0% |
| 2016–26 | 15.8% | 15.0% | .997 | 1.2% |

Before the repair, correlation was .63 in 2010–15 and .88 in 2016–26.

**Consequence:** the cap-weighted v4 rows in `timing_v1/SCOREBOARD.md` used broken caps and are superseded by this study.

## 1. Retail advantages being exploited

- **Costs:** commission-free trading, with small orders inside the quoted spread and no market impact.
  - S&P 500 names: **3 bp one-way**, with sensitivity at 10 bp.
  - Names after an index deletion: 10 bp.
- **No capacity limit:** retail can trade weekly, hold few names, and buy what index funds are forced to sell.
- **No benchmark or career risk:** retail can hold a concentrated or unusual book.

## 2. Periods

**v4-based variants (T0–T3):**
- Selection is S&P 500 2010-07 to 2015-12, 66 months. This is the first test of cap-weighted v4 on data with valid caps.
- In that period v4's ML half does not exist (v4\* = rules half).
- 2016-01 to 2026-10 is reported once and labelled contaminated.

**New price-only patterns (T4–T7)** were never used by v4:
- Design: 1996–2009, using the S&P point-in-time long panel.
- Confirmation: 2010-01 to 2026-10.
- Replication where monthly data allow: Russell 3000 minus S&P members, 2010–2024.

## 3. Trials (9; no additions)

**T0, cap-weighted v4 BUY.**
- Top quintile of the v4 score, weighted by repaired market cap, monthly, at 3 bp.
- Benchmark: ^SP500TR.

**T1, score-tilted index.**
- All members except the SELL quintile.
- Weights ∝ repaired cap × (0.5 + score percentile), monthly.

**T2, concentrated.**
- The 30 highest-scoring BUY names, cap-weighted.
- Single-name cap of 10%, monthly.

**T3, low-turnover (tax-friendly).**
- T0 with quarterly rebalancing and a 20% buffer.

**T4, S&P deletion rebound.**
- Names removed from the S&P 500 and still trading at the first month-end after removal.
- Held 12 months, equal weight, 10 bp.
- Return measured against the S&P 500 TR.

**T5, same-calendar-month seasonality** (Heston–Sadka).
- Signal: a stock's mean return in the same calendar month over the previous 1–10 years, with at least 3 years required.
- Long the top quintile and short the bottom quintile, equal weight, monthly, 3 bp.

**T6, weekly reversal in large caps.**
- On each last trading day of the week, long the bottom decile of 5-day return among S&P members.
- Held 5 trading days, equal weight.
- Measured against the equal-weight member return, net of 3 bp one-way. The 10 bp result is reported separately.

**T7, turn-of-month.**
- Hold the equal-weight S&P members from the close of trading day −2 of the month through day +3 of the next month; otherwise hold T-bills.
- 3 bp per switch.
- Measured as Sharpe versus buy-and-hold of the same members.

**T8, mechanical combination.**
- The best of T0–T3 by 2010–15 net Sharpe.
- Plus a 20% sleeve in each of T4–T7 that confirms, with weights scaled to sum to 1.
- Evaluated 2010-07 onward; the 2016+ part is contaminated for the v4 component.

## 4. Rules (frozen)

**T0–T3, on 2010-07 to 2015-12:**
- **FORWARD-TEST CANDIDATE** if:
  - the net Sharpe is above the S&P's;
  - the active return versus the S&P is above 0, with a paired block-bootstrap 95% CI excluding 0;
  - maxDD is no worse than the S&P's plus 3 points.
- **PROMISING** if the active return is above 0, Sharpe is not lower, and the CI includes 0.
- T1–T3 must also beat T0 on Sharpe (Δ ≥ 0) and active return.

**T4–T7:**
- Design period: same sign as the mechanism with a Newey–West t ≥ 2.
- Confirmation period: the same sign with t ≥ 2.5. This is a Bonferroni-style threshold for the 4 sleeves.
- Net of retail costs.
- DSR > 0.5 with N = 9.
- Otherwise REJECTED, or PROMISING if only the design or only the confirmation test passes.

**Contamination:** this is the 6th study run on this S&P panel. 2016–26 has been used for v4's design, so all 2016+ v4 numbers are optimistic.

## 5. Mechanisms (written before results)

- **T0–T2:** v4's edge is in ranking within industries, while cap weighting removes v4's implicit small-cap and equal-weight drag against a cap-weighted index.
- **T3:** most turnover is rank noise, so a buffer keeps the edge at lower cost.
- **T4:** index funds sell deleted names regardless of price, so the price pressure reverses afterwards.
- **T5:** recurring seasonal demand, such as earnings timing, dividends and flows, repeats in the same calendar month.
- **T6:** short-term liquidity provision; the profit is consumed by institutional costs but not at 3 bp.
- **T7:** month-end flows from pay cycles, pension contributions and window dressing push prices up around the turn of the month.

## 6. Ledger

The ledger adds 9 trials.
