# v4plus_v1: pre-registration. A combined candidate built on frozen research-v4; v4 itself is not modified.

Date: 2026-12-21. This is a new ledger with 6 trials. It is research only:
- frozen research-v4 (spec, weights, picks) is untouched;
- the monthly forward-test scheduled task is unchanged;
- nothing reaches production.

## Goal

Test whether layering this programme's positive or consistent findings on top of v4 gives all three of the following versus plain v4, on the same point-in-time, walk-forward history:
1. a higher net Sharpe ratio for the BUY list;
2. a smaller maximum drawdown;
3. a larger BUY-minus-SELL spread.

## Baseline (V0)

**Scores:** frozen v4 blend scores. These are the walk-forward ML scores (yearly refits, 3-month embargo) averaged with the v3 rules. The data is point-in-time.

**Universe:** the S&P 500, point-in-time (sp500-data membership).

**Lists:**
- BUY = top quintile, SELL = bottom quintile, equal weight, rebalanced monthly.
- Run on 2016-01 to 2026-11 with `postv4.lists`, `weights` and `run_pf`.
- Delisted names use the last price.

**Costs:** 25 bps × turnover on BUY.

**Benchmarks:** S&P 500 total return and T-bills.

## Layers (each from earlier work; nothing is tuned here)

| Layer | Source | Rule (fixed) |
|---|---|---|
| **L1** turnover buffer | post-v4 batch 2 | A held BUY name stays while it is in the top 20% + 20 points. SELL has a symmetric 20-point buffer. |
| **L2** warning flags | post-v4 batch 3 | A late-filing notice (NT 10-K/10-Q) in the last 12 months **or** an 8-K 4.02 restatement in the last 24 months. Flagged names cannot be bought and are forced into SELL (they take the lowest score). |
| **L3** defensive quality / low-vol tilt | factors_v1 (quality and low vol stronger late in the cycle and in recessions, 2/2 Fidelity signs; Part B macro menu) | When the yield curve GS10 − TB3MS is < 1.0 (using the **previous** month's value, to respect publication lag), the BUY score becomes 0.5 × v4 percentile + 0.5 × the mean of v4's industry-relative `gpa` and `lowvol` percentiles. SELL is unchanged. |
| **L4** trend overlay on BUY | factors_v1 Part B best-Sharpe ingredient; boring_v1/ns3 H5 trend tests | If the S&P 500 total-return index at month-end is below its 10-month SMA, the BUY portfolio holds T-bills next month. There is a 10 bps switching cost. Only BUY returns are affected; the spread is computed without L4. |

## Trials (6; Bonferroni α = 0.05/6)

| ID | Configuration |
|---|---|
| V4P-L1 | V0 + L1 |
| V4P-L2 | V0 + L2 |
| V4P-L3 | V0 + L3 |
| V4P-L4 | V0 + L4 |
| V4P-L123 | V0 + L1 + L2 + L3 |
| V4P-ALL | V0 + L1 + L2 + L3 + L4 |

## Statistics, each against V0 over the same months

- **Δ net Sharpe (BUY):** 12-month block bootstrap 95% CI and p (2,000 draws).
- **Δ max drawdown (BUY net)**, with a bootstrap CI.
- **Δ BUY − SELL spread** (gross, annualized): the monthly difference series, Newey-West (12) t, and a bootstrap CI.
- Also reported: BUY net excess over the S&P 500, the share of months BUY beats SELL, turnover, and the 12-month per-stock BUY − SELL.
- **Split check:** 2016–2020 and 2021–2026 separately.

## Evaluation

**Honest framing:** 2016–2026 was already used to discover L1 and L2 (post-v4) and is the sealed period of factors_v1. **No layer can be VALIDATED on history.** The tiers are therefore capped:

| Tier | Requirements |
|---|---|
| FORWARD-TEST CANDIDATE | Point estimates improve **all three** targets (Sharpe up, drawdown smaller, spread larger) **and** each improvement has the same sign in both sub-periods |
| PROMISING | Improves 1–2 targets with no sign flip |
| REJECTED | Worsens net Sharpe, or flips sign between sub-periods |

Any confidence interval that excludes zero after Bonferroni is reported, but it does not lift the cap.

**If a candidate qualifies,** the best one (ranked by the number of targets improved, then by Δ Sharpe) is frozen as `claude/forward_test/research-v4plus/`, containing:
- the spec;
- the picks for 2026-11.

It is **not** added to any scheduled task without the user's approval.
