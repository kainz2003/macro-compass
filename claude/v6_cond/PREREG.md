# v6_cond: data gaps, new clean windows, conditional edges (pre-registration, committed before computation)

Research only. v4 and its scheduled tasks stay frozen. The frozen candidates are **T3** (retail_v1) and **v5-A = T3 + ROA** (v5_engine/spec_v5.json). Tiers: PAPER-TRACK / WATCHLIST / NO IMPROVEMENT, as the user defined them. CIs are reported but are not gates.

## Phase 0: ledger and windows

- **Cumulative trials before this phase:** 1,881 (v5_engine).
- **patterns_v1 / patterns_v2:** no script, report, result or ledger row exists in this repo (all 16 remote branches searched) or in the session scratch data.
  - They are logged as UNRECONCILED rows with an unknown count, and the user is asked to supply the counts.
  - The baseline is reported as "1,881 + patterns (unknown)".
  - The OSAP files the task describes as already downloaded are not present, so they are downloaded fresh in this phase (G2).
- **Spent windows:**
  - S&P 500 2010-2026, used to select T3 and v5-A;
  - S&P 500 1996-2009 price-only, used in the retail design;
  - S&P 500 1996-2009 fundamental factors from 1926 KF portfolios (boring_v2, factors_v1).
- **New windows** (each opened once per frozen candidate, with no tuning):
  - **W1:** S&P 500 PIT members 1996-01..2009-12, cap-weighted, with fundamentals from G1/G2. Used for the one-shot test of T3, v5-A and v4 EW, and as era E1 for Phase 3.
  - **W0:** Ken French 49 industries 1926-07..1995-12. New for block E (industry rotation).
  - **U3:** a second universe from G3, only if its index-tracking gate passes (correlation ≥ 0.95 and a CAGR gap ≤ 2 pts vs a free ETF benchmark).
- **Eras for stability:** E1 = 1996-2009 (new), E2 = 2010-2015, E3 = 2016-2026 (OSAP-based signals end with the OSAP sample, about 2025-12).

## Phase 1: data gaps (zero trials; match rates and audits reported)

| Gap | Fix | Pass test |
|---|---|---|
| G1 shares 1996-2009 | (a) cover-page "shares outstanding" parsed from 10-K/10-Q/10-K405 on EDGAR (first ~60 KB of each document), for 1996-2009 S&P members with a resolved CIK; a stale value is carried ≤ 6 months; split-adjusted by the price-panel split factors between filing date and month-end; the v5 causal repair is applied. (b) OSAP has no Size in public files (Size, Price and STreversal need WRDS), so (b) can supply caps only indirectly; it is used for permno ↔ ticker matching through Mom12m/Mom6m returns. | Yearly correlation ≥ 0.98 of the cap-weighted reconstruction with the S&P 500 TR, every year 1996-2009 |
| G2 fundamentals 1996-2009 | OSAP 2026.10 Predictors (+ Placebos) matched to tickers by return-based momentum signals; each v4 component mapped to its closest OSAP signal; proxy error measured as the 2010-15 rank correlation of OSAP vs XBRL versions | Report only; T3 proxy-score correlation reported |
| G3 second universe | Russell repair v2 (share-class consistency, split adjustment, a turnover band of [0.1, 10]× median, a hard cap of ≤ 1.2× the largest S&P cap); otherwise S&P 400/600 if free membership exists | MDY or IJR tracking gate (above) |
| G4 industries | KF49 1926+ (cached) and Siccodes49; stock SIC from the SEC submissions API (current SIC only; limitation stated) | Coverage % |
| G5 macro | FRED (T10Y3M/GS10−TB3MS, BAA−AAA, BAA−GS10, CPI, ICSA, INDPRO, NFCI, WTI, TWEXB/DTWEXBGS, M2SL, VIXCLS/VXO, USREC), Shiller CAPE, Welch-Goyal. Release lag: 1 month for monthly macro and 0 for market series; ALFRED first-release values where cached (CPI, INDPRO); revised-only series flagged | Availability table |
| G6 events | 8-K Item 2.02 dates from submissions JSON (items field); Form 4 from the cached insider quarters (2006+); 13F and FINRA short interest flagged as forward-only or not used; buybacks from XBRL repurchase flows | Coverage % |

Every gap that is not filled goes into DATA_GAPS.md with the fallback.

## Phase 2: one-shot W1 test

- **Candidates:** frozen T3, v5-A and v4 EW on W1. Before 2016, v4 is rules-only, so v4* = rules.
- **Score:** the rules use the OSAP-mapped components. Fundamentals use the G1 caps where needed; momentum (mom_12_1) comes from our own prices.
- **Construction and costs:** as in retail_v1 (quarterly, 20% buffer, 3 bp).
- **Reported:** active return vs the S&P 500 TR, IR, Sharpe, maxDD, BUY−SELL, and crash windows (2000-03..2002-09, 2007-10..2009-03).
- **Sensitivity:** exclusions of 2000-02 and 2008-09; proxy choice (all-OSAP rules vs the subset with a direct OSAP equivalent).
- Reported whatever the result.

## Phase 3: fixed space (156 configurations; nothing added after results)

**A. Industry × ratio × macro (111)**
- **Ratios (13, OSAP):**
  - value: BM, EP, SP, EntMult;
  - quality: roaq, GP, Accruals;
  - growth: sales growth (or the closest OSAP signal), earnings growth (ChEQ-style fallback);
  - BookLeverage, PayoutYield, RD, Investment.
- **State variables (6), terciles on an expanding history, release-lagged:** term spread, credit spread (BAA−AAA), CPI inflation y/y, 12-month change in the real rate (GS10 − inflation), NFCI, VIX/VXO. Plus a pooled (no-state) model.
- **91 cell models (13 × 7):**
  - The monthly within-sector slope of the next-3-month return on the sector-rank of the ratio is computed per FF12 sector.
  - Sector × tercile means are shrunk by empirical Bayes toward the sector mean, then toward the pooled mean.
  - The window is expanding (walk-forward, 3-month gap).
  - Only shrunk effects are reported.
- **20 strategies:**
  - 7 conditional composites: score = Σ shrunk slope(sector, current state) × rank, cap-weighted top quintile in T3's construction, one per state variable plus pooled.
  - 7 of the same blended 50/50 with the v4 rules.
  - 6 sector-specific pre-tests that replace the v4 score inside one sector only:
    - banks: BM, RoE, −leverage;
    - REITs/utilities: PayoutYield, −leverage;
    - energy/materials: SP, EntMult;
    - tech: GP, RD, SP;
    - healthcare: RD, cash;
    - staples/discretionary: GP, roaq.
- **Mechanism:** ratio pay-offs differ by sector economics and by the cost of capital and credit conditions; shrinkage keeps only the persistent part.

**B. Momentum-aware T3 (10)**
- Active momentum exposure (weighted mom_12_1 rank minus benchmark) floored at {0, −0.1, −0.2}: 3.
- A regime gate halving the active bet when the trailing-12-month return of the 10 largest-cap names minus the cap-weighted index is above its expanding 75th percentile. Gate measures: trend (12-month) or dispersion (12-month cross-sectional SD of top-50 caps); scale {0.5, 0}: 4.
- Never underweight a name in the top 50 by cap whose momentum percentile is above X, for X ∈ {70, 80, 90}: 3.
- **Mechanism:** T3's anti-momentum loading loses in narrow mega-cap rallies; limiting that bet removes an unrewarded exposure.

**C. Macro regime scaling of the active bet (1)**
- m = clip(1 + 0.5·z, 0.5, 1.5), where z = mean of the standardised (term spread, −credit spread, −VIX, −NFCI).
- **Mechanism:** fundamental mispricing corrects faster in calm, steep-curve regimes.

**D. Events (6)**
1. PEAD tilt: the active weight is multiplied by 1 + 0.5·sign(SUE). SUE is the XBRL EPS change vs the same quarter a year earlier, divided by the SD of the last 8 changes. It enters at the 8-K 2.02 date, or at the filing date + 1 if that is missing.
2. Exclude BUY names with SUE < −1.
3. Insider cluster buy (≥ 2 insiders, 90 days) ×1.5 active weight (2006+).
4. Insider net selling (≥ 3 sellers, no buyers) ×0.5.
5. Buyback increase (XBRL repurchases up y/y) ×1.25.
6. Index-deletion re-test on W1 (event study, as in retail T4).

**Mechanisms:** slow reaction to earnings news; insider information; signalling by repurchases; forced selling by index funds.

**E. Industry rotation on KF49 (16)**
- **Signals (4):**
  - industry momentum (12-1);
  - industry value (KF49 BE/ME);
  - yield-curve conditional (trailing-120-month industry beta to term-spread changes × current term-spread z);
  - inflation conditional (industry beta to CPI surprises × current inflation z).
- **Constructions (3):** quintile long-short; long-only overweight of the top quintile (+50%) vs the market; a 4-signal composite in the long-only form.
- 4 × 3 = 12, tested on W0, E1 and E2+E3, net of 10/30 bp.
- Plus 4 sector-tilt layers on T3: the sector weights of T3 are tilted ±25% by each signal, with KF49 mapped to stocks by SIC.
- **Mechanism:** industry momentum and value are long-documented, and macro exposures make industry pay-offs state-dependent.

**F. Asset allocation (4)**
- Equity vs T-bills vs 10-year bonds (Shiller/FRED, 1926+):
  1. CAPE-decile equity weight;
  2. term-spread state;
  3. credit + VIX state;
  4. 10-month trend (allowed here as allocation only).
- Reported only as a whole-portfolio Sharpe/maxDD change, not as a T3 signal.

**G. Combinations (6)**
- From each of A, B, D and E-tilt, take the PAPER-TRACK config with the highest mean ΔSharpe across eras.
- Add each to v5-A alone (≤ 4), then add all of them together (1), and all of them together with loss harvesting (1).
- Report redundancy as the correlation of active returns.
- The final combination is re-tested once on W1, its untouched window.

**H. Costs and taxes (2)**
- Loss-harvesting variants of the final candidate and of T3.
- 3/10 bp, 24%/15% after tax, and the IRA case are reported for all finalists.

## Controls

- Walk-forward only; empirical-Bayes shrinkage of cells; cumulative N reported; DSR for top candidates.
- **New placebos:**
  - P1: T3 scores shuffled within sector × size-tercile × month cells (200 draws);
  - P2: factor-matched random: T3 score fitted on the momentum, value (BM) and size ranks each month, plus residuals permuted within the month (100 draws).
  - Percentiles are reported, and a candidate should clear the placebo median by a clear margin.
- Paired block-bootstrap CIs vs T3 and v4.
- **Stability:** same sign in ≥ 2 of E1/E2/E3, or in U3.
- **Sensitivity:** excluding 2000-02, 2008-09 and 2020; proxy quality for E1.
- **Stop rules:** the 156-config cap, or 3 consecutive batches (A, B+C, D, E+F, G+H) with no new candidate. If G1 and G2 both fail, W1 tests fall back to price-only and KF tests.

## Forward test

The user approved one monthly paper task (9:37 AM New York time): T3, frozen v4, v5-A and the S&P 500, from the 2026-12-31 rebalance, read-only against v4, with no decisions before 36 months. No other scheduled task will be created.
