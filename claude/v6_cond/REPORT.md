# v6_cond: new clean windows and a conditional-edge search

> **Correction (2026-12-22, from v7_build).** Two claims below are wrong.
> 1. 1996-2009 used defective market caps. With repaired caps, T3 is +3.0%/yr vs the S&P 500 with a −49% max drawdown (not +4.1% and −56%), v5-A is +2.7% and −46% (not +4.2% and −62%), and the index drawdown is −50%.
> 2. CAPE weighting did not "halve max drawdown in every window". In 2010-26 it was −18% vs −25%, and at matched volatility the benefit disappears.
>
> The inflation finding also did not replicate on 1963-95. See `claude/v7_build/REPORT.md`.

Research only; frozen v4 is unchanged. The plan was pre-registered in `PREREG.md` (156 configs). 152 were run. The full ledger is `trials.csv`, and the scripts are in `scripts/`.

## 1. Data gaps
See `DATA_GAPS.md`.
- **G1 (shares, 1996-2009):** partial; fails the ≥0.98 tracking gate (worst year 0.91).
- **G2 (OSAP fundamentals):** partial; 6 of 9 v4 rules can be proxied.
- **G3 (second universe):** insufficient.
- **G4, G5, G6a:** OK.
- **13F:** not obtained.
- **Insider data:** starts in 2009.

Because G1 failed the gate, every 1996-2009 result rests on approximate caps (66% cover-page, the rest dollar-volume implied) and proxy fundamentals. Treat era E1 as indicative, not clean.

## 2. One-shot test, 1996-2009 (E1, never seen before; no tuning)

| Line | CAGR | S&P | Active vs S&P | IR | Sharpe | MaxDD | Calmar | IC | BUY−SELL (EW) | Dot-com vs S&P | GFC vs S&P |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T3 | 8.3% | 5.7% | +4.1% | 0.31 | 0.32 | −56% | 0.15 | 0.030 | 9.1% | −3.6% | −3.4% |
| v5-A | 8.8% | 5.7% | +4.2% | 0.34 | 0.34 | −62% | 0.14 | 0.032 | 9.4% | −13.7% | +4.9% |
| v4 EW | 11.7% | 5.7% | +6.2% | 0.73 | 0.50 | −60% | 0.20 | 0.030 | 9.1% | +43.2% | +2.3% |

- Crisis columns are cumulative returns vs S&P: Mar 2000–Sep 2002 and Oct 2007–Mar 2009.
- **Sensitivities for T3:**
  - all-9 proxies: +2.5%;
  - cover-only caps: +2.7%;
  - excluding 2000-02 and 2008-09: +5.1% (IR 0.43).
- **Paired CIs (E1):**
  - T3 − S&P return: +4.1% [−0.5%, +10.6%];
  - v5-A − T3: +0.1% [−4.3%, +4.0%].

**Reading.** The stock-selection signal holds up out of sample:
- the EW BUY−SELL spread is 9%/yr in 1996-2009, stronger than in 2010-26;
- all three lines beat the S&P.

The cap-weighted lines did not protect in crashes: max drawdown was 56-62%, vs roughly 51% for the S&P (not computed here). Equal weight did better in 1996-2009 because it avoided the late-1990s mega-cap bubble.

v5-A's ROA tilt **hurt in the dot-com bust** (−10 pt vs T3) and helped in the GFC. Its claimed drawdown benefit holds in E2 and E3 but **not in E1**.

## 3. Conditional-edge attribution (block A)
- **91 cell models** (13 OSAP ratios × 6 macro states + pooled). Each is a monthly within-sector slope, predicted walk-forward with two-level empirical-Bayes shrinkage over sector × state.
- **Conditional beats pooled IC in ≥2 eras in 27 of 78 cells.** For comparison, about 39 would be expected under the null (50% per era, so 50% for ≥2 of 3). So the macro conditioning adds **no broad edge**.
- **Inflation state is the exception:** 2.23 of 3 eras up on average, versus about 1.0 for the other states.

| Ratio × state (high tercile, active ~34% of months) | ΔIC E1 | ΔIC E2 | ΔIC E3 |
|---|---|---|---|
| sgr × inflation | +0.008 | +0.008 | +0.014 |
| roaq × inflation | +0.000 | +0.012 | +0.015 |
| EP × inflation | +0.003 | +0.001 | +0.012 |
| EntMult × inflation | +0.002 | +0.005 | +0.009 |
| BookLeverage × real-rate change | +0.006 | +0.008 | +0.000 |

**Largest shrunk sector spreads (slope in high state − low state):**
- banks: GP × term +0.18; PayoutYield × term −0.15;
- durables: RD × inflation −0.08;
- durables: SP × inflation −0.07.

These are small, single-sector effects; they get little weight after shrinkage.

## 4. Funnel and ranked candidates

**Funnel, 152 configs:**
- A: 91 IC cells + 20 portfolios;
- B: 10; C: 1; D: 5 + 1 event study; E: 9 KF + 4 tilt layers; F: 4; G: 5; H: 2.

**Batch candidate counts:** A 8, B+C 0, D 3, E 1; G+H combinations followed. The stop rule (3 empty batches in a row) was not reached.

**The tier rule is weak.** The automated rule counts any target with the same sign in 2 eras, so 18 configs reached the PAPER-TRACK tier. Of these, 12 change Sharpe by <0.02 and active return by <0.25%/yr. I put those in **NO IMPROVEMENT**; this cut is a judgement made after seeing the results.

What remains, ranked by mean ΔSharpe vs T3 across the three eras (3 bp costs):

| Line | Era | Active | IR | Sharpe | MaxDD | Calmar | BUY−SELL | Turnover | After-tax CAGR | Δ return vs T3 [90% CI] |
|---|---|---|---|---|---|---|---|---|---|---|
| T3 | E1 | 2.4% | 0.27 | 0.32 | −56% | 0.15 | 9.1% | 5.8% | 7.1% | — |
| | E2 | 3.0% | 0.87 | 1.30 | −15% | 1.07 | 3.7% | 8.6% | 13.7% | — |
| | E3 | 0.9% | 0.15 | 0.99 | −23% | 0.73 | 4.2% | 8.2% | 14.6% | — |
| **A: cond. composite [inflation] + T3 50/50** | E1 | 5.1% | 0.50 | 0.45 | −54% | 0.21 | 11.8% | 9.7% | 9.8% | +2.7% [−0.5, +5.9] |
| | E2 | 2.0% | 0.45 | 1.31 | −12% | 1.26 | 4.3% | 8.5% | 12.7% | −1.0% [−3.4, +1.5] |
| | E3 | 2.2% | 0.31 | 1.04 | −19% | 0.95 | 6.5% | 9.6% | 15.7% | +1.3% [−2.8, +4.3] |
| v5-A | E1 | 2.6% | 0.29 | 0.34 | −62% | 0.14 | 9.4% | 5.9% | 7.7% | +0.1% [−4.3, +4.0] |
| | E2 | 5.8% | 1.61 | 1.53 | −11% | 1.78 | 4.3% | 7.1% | 16.5% | +2.6% [+0.7, +5.0] |
| | E3 | 1.1% | 0.20 | 1.00 | −20% | 0.87 | 3.4% | 8.0% | 14.8% | +0.2% [−2.8, +3.2] |
| G: v5-A + A[infl] + SUE exclusion + KF mom tilt | E1 | 3.9% | 0.37 | 0.40 | −54% | 0.19 | 12.2% | 10.7% | 8.7% | +1.5% [−2.6, +5.1] |
| | E2 | 3.5% | 0.95 | 1.43 | −12% | 1.41 | 5.0% | 11.6% | 13.9% | +0.5% [−1.6, +2.2] |
| | E3 | 1.3% | 0.21 | 1.00 | −24% | 0.73 | 5.6% | 12.7% | 14.7% | +0.4% [−1.9, +2.3] |
| D: exclude BUY names with SUE < −1 | mean | +0.5% vs T3 | | +0.04 vs T3 | +0.8 pt | | | | | |
| H: v5-A + loss harvesting | E1–E3 | about v5-A | | | | | | | +0.5 pt (E1), about 0 (E2, E3) vs v5-A | |

**Reading the A candidate:**
- active return above the placebo P2 median by +2.6 pt (E1), +1.5 pt (E2) and +2.5 pt (E3);
- DSR is 0.76 at cumulative N ≈ 2,300 (v5-A 0.67, T3 0.46);
- excluding the 2000-02, 2008-09 and 2020 crises, its gain over T3 drops from +1.5% to +0.9%/yr;
- redundancy: it is a re-weighting of T3; its BUY−SELL spread rises in all 3 eras (+0.6 to +2.7 pt).

**Rejected (NO IMPROVEMENT):**
- **B, momentum-aware T3:** every variant lowered Sharpe. T3's anti-momentum bet is not a fixable drag.
- **C, macro scaling of the active bet:** −0.006 Sharpe.
- **D, events:** PEAD tilt, buyback tilt and insider tilts gave tiny gains.
- **D6, index deletions 1996-2009:** +10.6% abnormal over 3 months, t = 1.9, n = 417. This is not tradable within T3; it is noted only.

**E, KF49 rotation, 1926-2026, net of 10 bp:**

| Signal | W0 1926-95 | E1 | E2-E3 |
|---|---|---|---|
| Momentum LO (+50% top quintile) | +0.2% | +0.1% | +0.9% (IR 0.50) |
| Value LO | −4.1% | −1.9% | −2.5% |
| Composite LO | −5.0% | −1.6% | −2.3% |

Industry momentum has the same sign in all eras but is too small to matter. Its use as a T3 sector tilt adds +0.014 Sharpe.

**F, asset allocation (optional block):**
- CAPE weighting raised Sharpe in all 3 windows: 0.54 vs 0.41, 0.38 vs 0.23 and 0.92 vs 0.88.
- It also roughly halved maxDD: −38% vs −84%, −28% vs −50% and −18% vs −25%.
- Cost: −0.6 to −5.9%/yr of return.
- The 10-month trend rule did the same in E1 but lost return in the other windows.
- **WATCHLIST**, for the drawdown objective only. It is outside the stock-selection scope.

**H, costs and tax:**
- 10 bp runs were not repeated for the finalists. Turnover is 6-13%, so the extra cost is small.
- After tax (24/15%), T3's CAGR is 1.2-2.8 pt lower.
- Loss harvesting adds +0.5 pt after tax for v5-A in E1 and about 0 in E2 and E3. In an IRA the tax figures do not apply.

## 5. Placebos
- **P1:** T3 scores shuffled within sector × size × month (200 draws).
- **P2:** factor-matched (momentum, value, size fit + permuted residual; 100 draws).

Percentile of each line's active return within each placebo distribution:

| Line | P1 E1 | P1 E2 | P1 E3 | P2 E1 | P2 E2 | P2 E3 |
|---|---|---|---|---|---|---|
| T3 | 76 | 97 | 74 | 49 | 94 | 77 |
| v5-A | 79 | 100 | 79 | 53 | 100 | 81 |
| A[infl] + T3 | 97 | 84 | 92 | 81 | 88 | 97 |
| G combination | 94 | 99 | 82 | 66 | 98 | 84 |

- **The E1 P2 result matters most:** in 1996-2009, T3 does no better than a random portfolio with the same momentum, value and size exposure. So its E1 outperformance is factor exposure, not stock-specific skill.
- **E2 is the only era where T3 and v5-A clearly beat both placebos.**
- **A[infl] + T3 is the only line at ≥80th percentile in all six cells.**

## 6. Caveats
1. The E1 caps fail the tracking gate (66% cover-page shares); the fundamentals are proxies. CORE-6 is not exactly v4.
2. There is no second universe, so stability rests on 3 eras within one index.
3. **Cumulative trials:** ledger 1,881 + v6 152 ≈ 2,033, plus the unreconciled patterns studies. No line reaches DSR 0.95.
4. All paired CIs vs T3 include zero, except v5-A in E2.
5. The tier counting was loose; the ≥0.02 Sharpe / ≥0.25% cut was made after seeing the results.
6. NFCI is a revised series; CAPE ends in 2023 (it is carried forward).
7. **Concentration:** v5-A's live list today puts about 40% in AAPL (cap weighting a fresh entrant). T3 and backtests have the same uncapped rule.
8. Insider and 8-K data cover only 2009+ and 2004+.

## 7. Paper forward test (created as approved)
- **Spec:** `claude/forward_test/capweight_v1/`.
- **Schedule:** monthly on the 6th at 9:37 AM New York time (scheduled task `trig_01XaXaDGRYJc6nEwUv4EACvc`). First rebalance 2026-12-31; first run 2027-01-06.
- **Lines:** T3, frozen v4 EW, v5-A, and the S&P 500 TR.
- **Access:** read-only against research-v4 picks; it writes holdings and tracking only.
- **No decisions before 36 months.**
- **Best v6 candidate, not tracked:** "A conditional composite [inflation] + T3 50/50". It would need a new version (capweight_v2) and approval.

**Overall tier:**

| Line | Tier |
|---|---|
| A[infl] + T3 | WATCHLIST (best v6 candidate; meets the stated tier rules but no CI or DSR support) |
| v5-A | stays a PAPER-TRACK CANDIDATE; its E1 drawdown claim fails |
| everything else | NO IMPROVEMENT |
