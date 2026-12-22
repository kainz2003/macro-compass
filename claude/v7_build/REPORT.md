# v7_build: results

Research only. Frozen v4, the running forward test and all scheduled tasks are unchanged. Nothing here is validated or activated.

**Windows.** Exploration (in-sample, already spent): X2 = S&P 2010-07 to 2015, X3 = S&P 2016 to 2024-11. Confirmation (not used to choose candidates): R1 = S&P 1996-2009, R2 = 500 largest US stocks 1963-07 to 1995, R3 = mid caps (size rank 501-1500) 1996 to 2024-11. R4 = 2024-12 to 2025-11, shown only.

**Lines.** T3 = top 20% by v4 score, market-cap weighted. v5-A = the same with return on assets added. "Active" = return minus the window's own index, per year. Confirmation windows use a proxy score, not frozen v4 (section 7).

> **Corrected by v8_audit (2026-12-22).** (1) 16 signals had the wrong direction, not 5; the affected rows were re-run in `claude/v8_audit/results/ledger_RE.csv`. (2) Equal scores were ordered by rounding noise. With a fixed tie rule C5 in 1996-2009 is +4.3%/yr active and Sharpe 0.416 (was +4.6%, 0.429). (3) Missing returns counted as 0%; excluding them moves results by 0.1 point or less, except the last 12 months (C5 +6.6%, not +4.9%). (4) Stop-loss and exit rules have now been tested on valid bases. (5) **C5 is moved from PAPER-TRACK CANDIDATE to WATCHLIST**: it fell 6 points further than T3 in 1996-2009 and lost to T3 in small caps.

## 1. Bottom line
- **One candidate passes the pre-set rule, narrowly: C5**, half T3 and half "gross profitability x book-to-market". It beat T3 in all 3 confirmation windows by +1.5, +0.1 and +0.4 points/yr. The pooled gain is +0.5 points/yr with a 90% interval of −0.5 to +1.5, so it could be zero.
- **The inflation finding from v6 did not replicate** on 1963-95.
- **Confidence-based sizing adds little.** It never clearly beat fixed weights.
- **The basic v4-style edge is the most repeatable result.** T3 beat its index in all five windows, but by only +0.3%/yr in 2016-24.
- 1,783 configurations were run; the cumulative count is 3,816. After that many trials, no line has a deflated Sharpe above 0.36 in any window.

## 2. Data gaps
| Gap | Before | Now |
|---|---|---|
| S&P caps 1996-2009, yearly tracking | 0.910-0.995 | 0.9993-0.9999, all years pass |
| S&P caps 2010-2025 | not comparable | 0.998-0.9999, all years pass |
| v4 rules before 2010 | 6 of 9 | 6 of 9, not fixed |
| Second universe | insufficient | usable (top 500 from 1963, mid caps from 1996) |
| Macro series | 2 inflation/conditions series | + core CPI, PPI, wages, breakevens, expected inflation |

Since every year passes, "passing years only" equals the full results. Tracking by year: `results/g1_tracking.csv`. Details and coverage map: `DATA_GAPS.md`.

## 3. Why the edge changes by era
| Line | Era | Active | Factor-adjusted alpha | t |
|---|---|---|---|---|
| T3 | R1 | +3.0% | 1.7% | 1.2 |
| T3 | X2 | +3.5% | 3.0% | 1.9 |
| T3 | X3 | +0.3% | 1.9% | 1.3 |
| v5-A | R1 | +2.7% | 2.1% | 1.6 |
| v5-A | X2 | +5.3% | 6.0% | 3.7 |
| v5-A | X3 | +1.0% | 0.9% | 0.6 |

- **2016-24 weakness is mega-cap tech.** T3 lost 1.2%/yr in the 50 largest names and 2.0%/yr in tech. Ranks 51 and below stayed positive in every era. Without the crisis years 2020 and 2022, T3's active return in X3 is −1.2%/yr.
- **v5-A in the dot-com bust** lagged T3 by 10.5 points. Four names explain it: Intel −7.1, AT&T −4.6, Bristol-Myers −3.2, Pfizer −1.9 (other names offset part). Return on assets kept its ranking power inside sectors, so this was concentration, not signal failure.
- **No crash protection.** In 2008-09 T3 fell 49%, v5-A 46% and the index 50%. These are fully invested stock books. Name caps of 5% or 10% did not fix that and cost return in X3.
- **Inflation mechanism.** Splits by pricing power, real assets and rate direction gave no consistent pattern across the two periods.

## 4. Searches (all in-sample except the 1963-95 rows)
**Inflation, 1963-95 (the key test):**

| Line | Sharpe | Active | BUY−SELL |
|---|---|---|---|
| T3 | 0.463 | +1.9% | 6.8% |
| Inflation-conditioned + T3 | 0.502 | +2.6% | 6.9% |
| Same ratios, no inflation + T3 | 0.512 | +2.7% | 7.6% |

The unconditioned version is better, so inflation adds nothing. State effects agreed in sign between old and new data 62.5% of the time, and no inflation effect reached |t| = 2.

- **Sector x ratio x state:** 34 of 182 shrunk cells beat the pooled version in both eras; about 45 would by chance.
- **Weighting:** cap weighting beat equal and inverse-volatility weighting for T3 and v5-A. A 15% cap on v5-A changed little in X3 (0.000 Sharpe). Holding the top 10 passively and picking among the rest was about neutral. The active book outside the top 10 alone was worse in X3.
- **Top-N sweep, 5 to 100 names:** no size of T3 or v5-A qualified. T3 top-5 made +11.7% and +6.4% active, but Sharpe was below T3 in both eras.
- **Other patterns:** 4 of 48 passed. Gates, insider buying, buybacks and size-neutral momentum did not.
- **Machine learning** (ridge, elastic net, boosting, random forest; 1 to 12 months): ranking power existed (information coefficient about 0.03, then 0.015), but every model alone had a lower Sharpe than T3 in X2. 4 of 42 blends passed. Shuffled labels gave about zero, so no leakage was seen.
- **Pass rates mean little on their own.** Blending T3 with pure noise passed the exploration rule 23% of the time. No signal family survived a 5% false-discovery limit.

**Overlays on T3:**

| Overlay | Sharpe X2 / X3 | MaxDD X2 / X3 | MaxDD at equal volatility |
|---|---|---|---|
| None | 1.33 / 0.91 | −16% / −23% | −16% / −23% |
| CAPE ±25% | 1.35 / 0.92 | −13% / −18% | −15% / −23% |
| CAPE full (v6) | 1.36 / 0.93 | −9% / −11% | −15% / −23% |
| Volatility-managed | 1.22 / 0.79 | −16% / −21% | −17% / −26% |
| 10-month trend, half out | 1.38 / 0.90 | −13% / −17% | −15% / −22% |

CAPE lowers drawdown only by holding less stock.

## 5. Confidence-based sizing
**Answer: no clear improvement in Sharpe, alpha or drawdown after costs.** The best adaptive version (C4, 10% name cap) against the same portfolio with fixed weights:

| Window | Fixed Sharpe | Adaptive | Difference, 90% interval | MaxDD fixed / adaptive | Percentile vs random confidence |
|---|---|---|---|---|---|
| R2 | 0.494 | 0.520 | −0.01 to +0.05 | −47% / −49% | 95 |
| R1 | 0.404 | 0.427 | −0.02 to +0.07 | −48% / −48% | 92 |
| X2 | 1.461 | 1.444 | −0.10 to +0.08 | −12% / −12% | 48 |
| X3 | 0.886 | 0.952 | −0.03 to +0.17 | −19% / −20% | 100 |
| R3 | 0.674 | 0.697 | 0.00 to +0.06 | −46% / −46% | 92 |

It is slightly positive in 4 of 5 windows, so it is worth watching. Predicted odds of beating the index run only from 46% to 54%, and in 2016-24 they were too high in most deciles (`results/calibration.png`). The Brier score equals a coin-flip constant. Adding noise to the confidence scores shrinks the gain smoothly. Factor timing, variable N, variable gross, optimizer and meta-allocation did not improve on fixed weights. Weight histories: `results/p3g_*_weights.csv`.

## 6. Self-improvement rounds
| Round | Configs | Outcome |
|---|---|---|
| 1 Signals and selection | 30 | Best lead was a "default risk" theme. **Void: sign error** |
| 2 Exits and risk | 30 | Built on that lead. **Void** |
| 3 Ablation | 28 | Exposed the error. **Void** except the diagnosis |
| 2/3 redone on the best valid base | 20 | 16 of 20 variants pass, a plateau. None beat the base's lowest-era gain; a simple sum works as well as the product (C2) |

75 signals had no documented direction and had been set to "higher is better". 23 now take their parent signal's direction, and 52 are void. The stop-loss and exit ideas were not re-tested on the valid base.

## 7. Confirmation
Change vs T3:

| Line | R1 active / Sharpe | R2 | R3 | Mean | Tier |
|---|---|---|---|---|---|
| **C5** 50% T3 + 50% gross profit x value | +1.5% / +.02 | +0.1% / +.02 | +0.4% / +.01 | +0.7% / +.02 | **PAPER-TRACK CANDIDATE** |
| C4 v5-A, confidence-sized | +0.5% / +.02 | +0.6% / +.04 | +0.1% / +.05 | +0.4% / +.04 | WATCHLIST |
| C3 v5-A, score-weighted | +0.5% / +.03 | +0.4% / +.02 | −0.2% / +.00 | +0.3% / +.02 | WATCHLIST |
| C1 70% T3 + 30% value x operating profit | +0.5% / +.01 | −0.0% / −.00 | −0.1% / −.01 | +0.1% / −.00 | WATCHLIST |
| C2 additive C1 | +0.2% / −.01 | −0.2% / −.01 | +0.0% / −.01 | +0.0% / −.01 | WATCHLIST |
| v5-A | −0.3% / −.02 | −0.4% / −.03 | +0.1% / +.03 | −0.2% / −.01 | WATCHLIST here |

The bar was +0.5%/yr active or +0.05 Sharpe on average, positive in at least 2 of 3. None of 300 noise blends met it.

**Problems with C5:** its 1996-2009 drawdown was −55%, 6 points worse than T3. Its BUY−SELL spread is lower than T3's in 4 of 5 windows. Its Sharpe gain is almost nil.

**Full comparison (CAGR / Sharpe / max drawdown):**

| Line | R1 | X2 (in-sample) | X3 (in-sample) | R3 mid caps |
|---|---|---|---|---|
| C5 | 10.0% / .43 / −55% | 17.6% / 1.38 / −10% | 17.1% / 1.02 / −19% | 13.1% / .66 / −46% |
| C4 | 9.4% / .43 / −48% | 18.6% / 1.44 / −12% | 16.1% / .95 / −20% | 13.0% / .70 / −46% |
| C1 | 9.4% / .42 / −47% | 19.1% / 1.49 / −11% | 18.4% / 1.06 / −18% | 12.6% / .64 / −47% |
| T3 | 8.9% / .41 / −49% | 17.1% / 1.33 / −16% | 15.8% / .91 / −23% | 12.7% / .65 / −49% |
| v5-A | 8.6% / .38 / −47% | 19.3% / 1.49 / −11% | 16.6% / .95 / −19% | 12.9% / .67 / −46% |
| v4 equal weight | 11.9% / .52 / −59% | 15.6% / 1.17 / −19% | 14.8% / .79 / −27% | not run |
| Index | 5.8% / .23 / −50% | 13.1% / 1.06 / −16% | 15.4% / .90 / −23% | 9.5% / .46 / −53% |
| Equal-weight index | 8.6% / .37 / −55% | 13.3% / .97 / −20% | 13.1% / .69 / −28% | 9.5% / .45 / −54% |

| Line | After-tax CAGR R1 / X2 / X3 | BUY−SELL R1 / X2 / X3 | Calendar years ahead of S&P (of 30) | Rolling 5-year windows ahead |
|---|---|---|---|---|
| C5 | 8.6 / 15.2 / 14.6% | 9.0 / 3.3 / 4.1% | 73% | 94% |
| C4 | 7.8 / 15.2 / 13.3% | 9.1 / 4.1 / 3.9% | 67% | 98% |
| C1 | 7.9 / 16.0 / 15.5% | 9.7 / 4.1 / 5.4% | 80% | 100% |
| T3 | 7.4 / 14.0 / 13.2% | 9.1 / 3.9 / 3.7% | 70% | 85% |
| v5-A | 7.2 / 16.1 / 14.2% | 9.1 / 4.1 / 3.9% | 67% | 97% |

These S&P-only counts mix in-sample and confirmation years, and 5-year windows overlap. In a taxable account in 2016-24, only C1 stayed near an untaxed index (15.5% vs 15.4%). By year: `results/final_calendar_years.csv`.

- **Placebos.** Against random portfolios with the same momentum, value and size, C5 ranks at the 93rd, 98th, 100th, 91st and 100th percentile (R2, R1, X2, X3, R3). T3: 86, 78, 99, 64, 98.
- **Stress.** 10 bp costs take about 0.1 point/yr. A one-month delay cuts T3's X2 edge from 3.5% to 1.6%; C5 keeps its own (3.9% to 4.2%). A −55% assumed loss for failing names barely moves results.
- **Last 12 months (R4):** C5 +4.9% active, T3 −0.5%, v5-A −3.3%, C4 −3.8%, C3 −8.9%. Too short to use.
- **Mid caps:** T3 earned +2.6%/yr (interval 1.0 to 4.1) and was positive in all four sub-periods, but only +0.4% in 2016-24 against the published Ken French mid-cap portfolio. At 50 bp costs it is +1.8%.

## 8. What went wrong and what to distrust
1. **Confirmation tests a proxy.** The pre-2010 score has a rank correlation of only 0.44 (2010-15) and 0.35 (2016-24) with frozen v4. R1-R3 support value, profitability and momentum rules in general, not v4 itself.
2. **R2 and R3 were computed twice.** The first run counted 11,985 securities without returns as 0%, which inflated mid-cap edges by about 2.3 points/yr. No tier changed. Both runs are saved.
3. **v6 errors, now corrected there.** CAPE did not halve drawdown in every window, and the 1996-2009 drawdowns were overstated by bad caps.
4. Caps and returns are reconstructed from public signals, without final delisting returns. S&P 1996-2009 had been seen in v6 for T3 and v5-A.
5. Not done: JKP and international stock-level data, a wider XBRL panel, and re-testing exits.

## 9. Ranked leads and proposal
- **Confirmed by the rule:** C5 only, narrowly.
- **Watchlist:** C4, C3, C1, C2, v5-A, and the untested exploration leads in `results/leaderboard_all.csv`.
- **Rejected:** inflation and other macro conditioning, factor timing, machine learning as a replacement, equal weighting, volatility management.
- **Cannot be answered with this data:** whether frozen v4 itself worked before 2010.

`spec_v7.json` proposes paper-tracking C5, with C4 and C1 beside it, for 36 months. It is not active and needs approval.

**Next experiments, in order:**
1. Paper-track C5, C4 and C1.
2. Rebuild the three missing v4 rules from 1996-2009 filings, to fix item 1.
3. Test T3 on mid caps with real trading costs and frozen v4 inputs.
4. Test C5 on international data (JKP).
