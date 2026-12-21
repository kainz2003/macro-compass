# v5_engine: pre-registration (committed before any computation in this phase)

Research only. The search starts from **T3** (retail_v1): cap-weighted v4 BUY list, quarterly rebalancing, 20% buffer, repaired caps.
- **v5 is a separate engine** in `claude/v5_engine/`.
- v4, its scheduled tasks and production files are not touched.
- Nothing is deployed, and nothing is VALIDATED.

## Phase 0: cumulative multiple-testing baseline

| Ledger | Trials |
|---|---|
| Old ledger (final) | 961 |
| new_study_v3 | 8 |
| boring_v1 | 12 |
| boring_v2 | 12 |
| factors_v1 (new ledger) | 376 |
| v4plus_v1 | 6 |
| v5_search | 222 |
| timing_v1 | 4 |
| retail_v1 | 9 |
| **Baseline N** | **1,610** (upper bound; boring_v2 may already be inside factors' 376) |

- No patterns_v1 or patterns_v2 entries exist in the repo ledger, so none are counted.
- Every configuration in this phase is added to that N for deflated Sharpe ratios.

## Spent data and what remains

**Spent:**
- S&P 500 2016–2026: used for v4's design and for factors' sealed data.
- S&P 500 1996–2009: retail design, plus earlier v4 research.
- **S&P 500 2010–2015:** retail confirmation; v5_search, timing and retail selection. It is **partially spent**, so any selection on it is labelled *contaminated-selection*.
- Russell 3000 ex-S&P 2010–2024 (all sizes): used by smallcap_edge, boring_v1, and v5_search replication with an equal-weight v4 proxy.

**Least-used window (declared and protected):**
- **U2L:** the 400 largest Russell 3000 names that are not in the S&P 500 each month, about an S&P 400 analogue. Repaired caps, cap-weighted construction, 2010-07 to 2024-05.
- Cap-weighted, benchmark-relative v4 construction has **never** been tested there.
- It is the replication universe and the closest thing to clean data.

**Truly clean:** live time from 2026-12-31 onward, which can only be used as paper forward tests.

**Consequences:**
- All historical evidence here is either contaminated-selection (S&P 2010–15), a contaminated era check (S&P 2016–26), or replication (U2L).
- Pre-2009 data cannot test cap-weighted v4: there are no XBRL fundamentals or shares, so it is INSUFFICIENT for v4. It is used only for the price-only index-tracking audit (Phase 1e).

## Phase 1: data integrity audit (zero trials)

- **(a)** Scan every EDGAR item (assets, equity, shares, net income, OCF, revenue, capex, liabilities, gross profit, deposits, premiums) for unit and scale errors:
  - time-series jumps more than 10× from the item's own trailing median;
  - impossible cross-ratios (e.g. revenue/assets > 20, |net income| > 2×assets);
  - S&P index tracking with raw vs repaired caps, by year.
- **(b)** List the studies that used EDGAR shares or caps. Re-run the affected v4/v5 parts: value-ratio features rebuilt with repaired caps, cost tiers, the U2 baseline with repaired Russell caps. For the Russell-panel studies (smallcap_edge, boring_v1), report the size-bucket reassignment rate.
- **(c)** Show that the repair rule uses only information through t: trailing medians of earlier months, and dollar volume through t.
- **(d)** Audit split, dividend and delisting handling: one-day jumps that reverse, adjusted vs unadjusted returns, delisting-return coverage.
- **(e)** Price-only index tracking for 1996–2009, with caps proxied by dollar volume (sp-data volume), plus gap marking.

## Phase 2: decomposition of T3's edge (zero trials)

1. Brinson attribution: sector allocation vs selection.
2. Size split: mega caps (top 50 by cap) vs the rest.
3. FF5 + UMD + BAB loadings.
4. Active share and quarterly hit rate.
5. Share of active return from the top 10 contributors.
6. Overweights (BUY) vs underweights (non-BUY, including SELL).
7. Information ratio by year and over rolling 3 years.
8. Decay from 2010–15 to 2016–26, with a block-bootstrap CI.

## Phase 3: fixed search space (71 configurations plus 200 placebo runs; nothing added after results)

*Erratum (recorded before any Phase 3 result): the header first said 73, but the blocks listed below add to 20+18+10+4+15+4 = 71. No configuration was added or removed.*

**Evaluation:**
- Every configuration is evaluated on S1 (S&P 2010-07..2015-12, contaminated-selection), C (S&P 2016-01..2026-10, contaminated era) and U2L where it can be defined.
- The baseline is **T3**; costs are 3 bp, with a 10 bp sensitivity.
- Benchmark-relative weights are w = cap index weight + m·(target − cap index weight).

**A. Benchmark-relative construction (batch 1, 20 configurations)**
- Tilt: w ∝ cap × (1 + k·t), where t = +1 for BUY, −1 for SELL, 0 otherwise.
  - k ∈ {0.5, 1, 2}
  - × {sector-neutral (FF12 weights kept at index weights), not}
  - × active-weight cap per name ∈ {1%, 2%}
  - = 12 configurations.
- Tracking-error budget ∈ {2%, 3%, 4%} × {sector-neutral, not} = 6. The tilt scale is set so the trailing-24-month realised tracking error of the k = 1 active book matches the budget, clipped to [0.25, 3].
- 130/30: 130% in cap-weighted BUY, −30% in cap-weighted SELL, with or without a sector-neutral short. Shorts cost 50 bp/yr to borrow. 2 configurations.
- Quarterly rebalancing and a 20% buffer apply where list-based.

**B. Signal (batch 2, 18 configurations; T3 construction with a modified score)**
- Raw (non-industry) ranks: 1.
- Orthogonalised to size, value and momentum: 1.
- Trailing-36-month IC weighting, inverse-variance or mean-IC: 2.
- Drop each of the 9 rules in turn: 9.
- Add OSAP-style features: ROA, earnings momentum, −1-month return, low volatility, all four together: 5.
- The insider feature exists only on U2L, so it is reported on U2L only.

**C. Conditioning (batch 3, 10 configurations; active scale m set ex ante; % of time active reported)**

| Condition | Binary rule | Continuous rule |
|---|---|---|
| Signal dispersion (cross-sectional std of the composite, tercile by expanding history ≥24 months) | m = 1.5 when high, 0.5 when low, 1 otherwise | m = 1 + 0.5·z, clipped to [0.5, 1.5] |
| Market volatility (trailing 6-month S&P volatility) | high-vol tercile: m = 0.5, otherwise 1 | m = 1 − 0.5·z, clipped |
| Yield-curve slope (GS10 − TB3MS, 60-month z) | m = 1.5 when z < −1, otherwise 1 | m = 1 − 0.25·z, clipped to [0.5, 1.5] |
| Earnings season | rebalance at Feb/May/Aug/Nov ends (right after filing peaks) instead of Mar/Jun/Sep/Dec | monthly check, active bet ×1.5 in the month after each filing peak, ×1 otherwise |
| Sector | active bet only in FF12 sectors whose trailing-36-month sector IC is above 0 (otherwise index weight) | active bet scaled by the sector's trailing IC rank, clipped to [0, 2] |

Also reported, as diagnostics rather than configurations: interaction regressions of monthly IC and active return on each condition, with shrunk subgroup means.

**D. Risk overlays on the active book only (batch 3, 4 configurations)**
- Active-volatility scaling to 3% with a 6- or 12-month lookback: 2.
- Drawdown de-risking: active drawdown worse than −5% halves the active bet until it recovers above −2%: 1.
- Correlation-breakdown filter: high average correlation (top quintile of trailing 60 months) halves the active bet: 1.
- The 10-month trend filter is excluded.

**E. Costs and taxes (batch 4, 15 configurations)**
- Buffer ∈ {10, 20, 30, 40%} × rebalance ∈ {monthly, quarterly, semiannual} = 12. T3 itself is buffer 20%, quarterly.
- Cost-aware: trade only if the expected gain (trailing-36-month decile map) exceeds cost: 1.
- Tax-aware: a held name in profit for under 12 months is kept while its score stays in the top 50%: 1.
- Loss harvesting: at each rebalance, sell lots more than 10% below cost that are not in the top decile, and replace them with the next-best BUY name: 1.
- **After-tax returns for all E configurations and the top candidates:**
  - FIFO lots; 24% short-term and 15% long-term tax rate;
  - losses offset gains in the same year and carry forward;
  - tax is paid at year-end from the portfolio;
  - an IRA (no-tax) case equals the pre-tax result.

**F. Model (batch 4, 4 configurations)**
- Ridge (α = 10) and a regularised GBM (as in v5_search).
- Trained on U2 (Russell ex-S&P, all sizes) analog features: expanding window, annual refit, 12-month purge.
- Applied to S&P members' analog features. No S&P labels are ever used, so this is a cross-universe test.
- Each model is used alone and blended 50/50 with the v4 score, inside T3's construction.

**Placebo (200 runs):** T3's construction with the score replaced by persistent noise (AR(1) ρ = 0.95, FF12 ranks), and the A, D and E choices drawn at random. Candidates are reported by their percentile against this distribution.

## Controls and tiers (user-specified, practical)

**Controls:**
- Walk-forward only.
- DSR (with cumulative N), PBO and placebo percentile are reported as information, not as gates.
- Paired block-bootstrap CIs versus T3 and versus v4.
- Plateau check on grid neighbours, and ablation.
- 3 bp vs 10 bp costs; results excluding the 2020 stress year.

**Tiers:**
- **PAPER-TRACK CANDIDATE** if all of the following hold:
  - it improves at least one of IC, BUY−SELL spread, Sharpe, return or maxDD versus T3 on S1;
  - Sharpe is not lower and maxDD is no more than 3 points worse;
  - the improvement has the same sign in at least 2 of {S1, C, U2L};
  - a mechanism was written in advance.
- **WATCHLIST:** improves a target but fails stability or has a short sample.
- **NO IMPROVEMENT:** otherwise.

**Stop rules:** the configuration cap, or 3 consecutive batches with no new candidate.

## Mechanisms (written before results)

- **A:** keeping index weights and tilting by the score captures the selection edge while cutting unintended size and sector bets, so the information ratio rises.
- **B:** as in v5_search, cleaner and better-weighted signals give a higher IC.
- **C:**
  - opportunity rises with dispersion;
  - fundamental signals are noisier in high volatility;
  - an inverted curve favours quality and cash-flow names;
  - fundamentals are freshest right after filings;
  - the edge persists by sector.
- **D:** active drawdowns cluster, so shrinking the active bet after losses or in correlated markets limits damage.
- **E:**
  - wider buffers and slower rebalancing cut cost-driven turnover;
  - deferring gains to long-term treatment and harvesting losses raises after-tax return without changing the signal.
- **F:** a cross-universe model learns stable relationships without S&P labels.

## Paper forward test (proposed only; not created)

The spec is given in REPORT.md, and the scheduled task is created only after approval.
