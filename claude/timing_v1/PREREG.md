# timing_v1: pre-registration (committed before any computation)

Research only. Frozen v4, its scheduled task, the industry forward tests and every production file stay untouched.
The best possible outcome is a **FORWARD-TEST CANDIDATE**; nothing here can be VALIDATED.

## Question
1. Does timing v4's nine rule components with factor momentum improve prediction?
2. Does capped half-Kelly leverage on v4's long-only book improve risk-adjusted return?

## Data (same sets and code as v5_search, `claude/v5_search/scripts`)

| Set | Universe and period | Role |
|---|---|---|
| S1 | S&P 500 point-in-time, 2010-07 to 2015-12 | selection: v4\* = v3 rules half (v4's ML half has no rows before 2016) |
| S2 | S&P 500 point-in-time, price-only, 1996-01 to 2015-12 | selection; includes the 2000–02 and 2008–09 crises |
| U2 | Russell 3000 minus S&P 500 members, 2010-07 to 2024-05 | replication |
| C | S&P 500, 2016-01 to 2026-10 | CONTAMINATED: report only |

**Baselines by set:**
- S1: v4\* rules (9 components).
- U2: the 5-component analog proxy from v5_search.
- S2: a new price composite, the equal-weight mean of raw ranks of mom_12_1 (bear-masked), mom_6_1, rev_1, lowvol and hi52.
  - S2 has no fundamentals, so this is not v4. It is used only to test whether the timing rule works on a longer history with crises.

**Common settings:** returns are next-month returns including delistings; lists are top/bottom quintile, equal weight; costs are size-tiered at 10/15/25 bp, with a flat 15 bp on S2.

## Trials (4; no additions)

**T1a, factor momentum on/off.**
- Each month, each component's return is its top-minus-bottom quintile mean of the industry-relative next-month return.
- At decision month t, a component is kept (weight 1) if the sum of its last 12 realised returns is above 0 (months ≤ t−1). Otherwise its weight is 0.
- History rules:
  - fewer than 6 months of history means the component is kept;
  - if every component is off, all are kept.

**T1b, factor momentum sign.**
- Same as T1a, but a losing component is **flipped** (weight −1) instead of dropped. This is the Gupta–Kelly "long winners, short losers" form.

**T2a, half-Kelly leverage with an empirical mean.**
- Applied to the baseline BUY net returns.
- Exposure: e_t = clip(0.5 · μ̂_t / σ̂²_t, 0, 1.3), where:
  - μ̂ is the expanding mean of monthly excess return through t−1, with at least 24 months (e = 1 before that);
  - σ̂² is the variance of the previous 6 monthly returns.
- Costs:
  - leverage above 1 is financed at T-bill + 50 bp a year;
  - changes in exposure cost 15 bp × |Δe|;
  - exposure below 1 earns T-bills.

**T2b, half-Kelly leverage with a prior mean.**
- Same as T2a, but μ̂ is fixed at 0.5% a month (an equity-premium prior), so only the variance forecast varies.

**Comparators for T2:** e = 1, and **constant e = 1.3** with the same financing. The second separates timing from simply holding more market exposure.

## Promotion rules (frozen)

**T1 is a FORWARD-TEST CANDIDATE only if all of the following hold:**
- On S1, ΔIC and ΔBUY−SELL versus v4\* have paired-bootstrap 95% CIs (6-month blocks, 5,000 draws) that exclude 0 on the positive side.
- On U2, ΔIC > 0 and ΔBUY−SELL > 0, each with a one-sided p < 0.05.
- On S2, ΔIC > 0.
- On S1, ΔIC exceeds the 95th percentile of 200 placebo timings. Each placebo turns off (T1a) or flips (T1b) the same number of components each month, choosing them at random.
- Net Sharpe is not lower and maxDD is not worse on S1.
- DSR > 0.5, with N = 4.

**T2 is a FORWARD-TEST CANDIDATE only if all of the following hold:**
- On S2, net Sharpe exceeds both comparators, with the paired-bootstrap ΔSharpe CI lower bound above 0.
- On S1 and U2, ΔSharpe ≥ 0 versus both comparators.
- Calmar is not lower than e = 1 on S2, S1 and U2.
- DSR > 0.5, with N = 4.

Otherwise the result is REJECTED or PROMISING (all signs right, but the CI includes 0).

**Other checks:**
- Crisis sensitivity: results excluding 2000–02, 2008–09 and 2020.
- The C period is reported once, labelled contaminated.

**Power:** MDE on S1 is about 0.025 IC and 6%/yr spread (v5_search), so only large effects can pass.

## Mechanisms (written before results)
- **T1:** factor premia are autocorrelated over 1–12 months (factor momentum), so a component that has recently paid is more likely to pay next month.
- **T2:** volatility is predictable but expected return is not proportional to it, so scaling exposure by the inverse of forecast variance raises Sharpe, and a fractional Kelly fraction limits estimation-error damage.

## Ledger
The ledger adds 4 trials, plus 200 placebo runs that are not counted.
