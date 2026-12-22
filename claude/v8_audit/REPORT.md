# v8_audit: results

Research only. Frozen v4, the forward test and all scheduled tasks are unchanged. Nothing is validated or activated.

**Terms.** T3 = top 20% by v4 score, cap-weighted, quarterly. v5-A = T3 plus return on assets. C5 = half T3, half gross profitability x book/market. "Active" = yearly return minus the index. BUY−SELL = top fifth minus bottom fifth, equal-weighted, per year.
**Windows.** Development: R1 = S&P 1996-2009, X2 = 2010-07 to 2015, X3 = 2016 to 2024-11. Already used: R2 = top 500 1963-95, R3 = mid caps 1996-2024. **Holdouts, opened once:** H2 = mid caps 1963-95, H3 = small caps 1996-2024, H1 = S&P, last 12 months.

## 1. Bottom line
- **No new model passed.** Five leads were frozen from 1,559 configurations. None met the pre-set rule on the holdouts.
- **C5 is downgraded to WATCHLIST.** It fell 6 points further than T3 in 1996-2009 and lost to T3 in small caps.
- **Closest miss: L4**, 70% T3 plus 30% "calmer than its own five-year normal". It beat T3's Sharpe in all three development eras and both long holdouts, but the holdout gain (+0.04 Sharpe, +0.4%/yr) is below the minimum (+0.05 or +0.5%).
- **The basic edge held up.** T3's rules beat the index by 3.7%/yr in H2 and 4.7%/yr in H3, neither used before. Both use a six-rule proxy, not frozen v4.
- **We are near the limit of this data.** Most gains were variations of one theme and faded outside the sample.

## 2. Audit
| Defect | Affected | Fix |
|---|---|---|
| 16 signals had the wrong direction (v7 said 5); 31 undocumented | v7 single, change, theme, exit tests | registry of 322 signals; undocumented ones raise an error; 169 tests re-run |
| Missing returns counted as 0% | all earlier windows | excluded; 1,895 S&P gaps filled from observed prices. Changes ≤0.1 point, except v7's 12-month window (C5 +4.9% → +6.6%) |
| Equal scores ordered by rounding noise | C5 in 34 months, up to 2.6 points in one | fixed tie rule; C5 R1 +4.6% → +4.3% |
| One missing statistic erased a whole false-discovery test | v8 signal scan | fixed; leads 0 → 21 |
| Alphabet counted twice | H1 index | fixed; +7.5% → +8.5% (SPY +8.4%) |

- **Second engine:** T3, C5 and the index agree within 0.002 bp in every month.
- **Known answers:** eight published long-short portfolios reproduced at 0.98-0.998 correlation; three others only 0.65-0.74, because their filters cannot be rebuilt. S&P rebuild 0.9998. Random and shuffled scores earn about zero.
- **Tests:** 12 pass. **Lookahead:** no leak found in the leads; exceptions in `LOOKAHEAD_AUDIT.md`.
- **Stop-loss and exits:** no rule helped T3. Demoting C5 names down 25% in three months passed development, then failed the holdouts.

**Proxy v4.** Best rebuild correlates 0.50 with the real score in 2010-15 (old proxy 0.45, target 0.70). **Frozen v4 is therefore untested before 2010.** Degrading the real score to that quality cuts T3's X2 edge from 3.5% to about 1.5%, and C5's advantage over T3 becomes a coin flip.

## 3. Trying to break C5
| Attack | Result | Verdict |
|---|---|---|
| Factor regression vs T3 | alpha +4.1%, +1.4%, +1.0% (t 2.2, 0.7, 0.7) | survives |
| 24 neighbouring definitions | 17 positive | survives |
| Drop top 10 contributors | −1.2%, −3.0%, −1.9% (a harsh, one-sided test; dropping best and worst 10 leaves about zero) | **fails** |
| Drop best year | mean +0.1% | barely survives |
| Drop each sector | only tech turns it negative | survives |
| Drop 50 largest names | mean 0.0% | barely survives |
| Weighting | caps fine; equal weight −0.3% | survives |
| Delay 1-5 days (2010-24), 10 bp costs | gain stays | survives |
| 5-year windows ahead of T3 | 65% | survives |
| 1996-2009 drawdown | Intel is half of the extra loss, five names about 90% | concentration |
| T3 + simple value/profit tilt | Sharpe 0.87 vs C5 0.94 | survives |
| Holdouts | H2 better, H3 worse | **fails** |

A 10% name cap cuts C5's 1996-2009 drawdown from −55% to −50%. The simple tilt is our own index-style portfolio, not a real ETF.

**C1 and C4** (spent windows only): nearly all of C1's gain falls in 2010-24. C4 beat T3's Sharpe in all five windows by 0.02-0.11, but without its best year the return gain is about zero. Both stay WATCHLIST.

## 4. New theories
Blending T3 with pure noise passes the development rule 5-10% of the time, so single passes mean little. No portfolio family survived a false-discovery test.

| Theory | Configs | Outcome |
|---|---|---|
| Intangible-adjusted value | 30 | drawdown help only |
| Cheap quality pairs | 52 | cash profitability x book/market is best |
| Value-spread timing | 16 | noise |
| Mega-cap handling | 28 | 10% cap plus sector limits is most even |
| Defensive tilts | 28 | low beta cuts R1 drawdown 2-15 points but costs 1.0-2.7%/yr of return |
| Sizing | 9 | small gains, not significant |
| Ensembles, meta-labels | 18 | match a constant mix |
| List size 10-100 | 30 | uneven: T3 with 15 names gains +0.12 Sharpe, with 10 or 20 about zero |
| Events | 24 | inherit the base's gain |
| C5 improvement | 104 | low beta plus sector limits: +0.07 Sharpe over C5, almost no extra return over T3 |
| Signal scan beyond C5 | 248 | 21 leads (payout, short interest, seasonality) |
| XBRL ratios | 580 | no lead; best q 0.36 |
| Text, links, prices, events | 118 | no lead; best q 0.20 |
| Regimes, machine learning, C5 errors | 28 | clusters add nothing; trees alone below T3 |
| Interactions, horizons | 52 | no lead; ranking power lasts 12 months |

The 21 scan leads did not carry over: as a third ingredient they averaged −0.11 to +0.01 Sharpe against C5.

## 5. Holdouts
Difference from T3 (Sharpe / active):

| Line | H2 | H3 | Rule |
|---|---|---|---|
| C5 (reference) | +.055 / +0.3% | −.031 / −0.6% | fail |
| L1 cash-profit blend, 40 names | +.116 / +1.6% | −.021 / −0.1% | fail |
| L2 C5 + low beta, limits | +.055 / −0.4% | +.008 / −1.1% | fail |
| L3 safety when credit is stressed | +.094 / +0.4% | −.013 / −1.1% | fail |
| L4 volatility vs own history | +.040 / +0.4% | +.042 / +0.4% | fail, narrowly |
| L5 C5 with exits | +.040 / −0.2% | −.011 / −0.9% | fail |

**H1** (12 months, decides nothing): T3 +25.1%, L4 +23.9%, C5 +18.6%, L1 +13.9%, index +8.5%, equal weight +15.5%. T3 was built with some of these months.

**Attacks on L4:** the reversed signal loses in 4 of 5 windows; a second volatility measure helps in all 5; a one-month delay is harmless. But a three-year history fails in X3, a 50% weight fails in R1 and X3, equal weighting removes the gain in the S&P, and one of three shuffled versions beat it in X2. It also narrows BUY−SELL in 4 of 5 windows.
**Attacks on L1:** in small caps, plain T3 with a shorter list did better, so the added ingredient failed.

## 6. Final comparison
No line qualified as a final candidate; L4 and L1 are shown as the nearest. Cells: R1 / X2 / X3.

| Line | CAGR % | Sharpe | Max drawdown % | BUY−SELL % | After-tax CAGR % |
|---|---|---|---|---|---|
| T3 | 9.0 / 17.2 / 15.8 | .41 / 1.33 / .91 | 49 / 16 / 23 | 9.1 / 3.7 / 3.7 | 7.4 / 14.1 / 13.2 |
| v5-A | 8.6 / 19.3 / 16.6 | .39 / 1.50 / .95 | 46 / 11 / 19 | 9.0 / 4.2 / 3.9 | 7.2 / 16.1 / 14.3 |
| C5 | 9.8 / 17.6 / 17.2 | .42 / 1.38 / 1.02 | 55 / 10 / 19 | 9.0 / 3.1 / 4.2 | 8.3 / 15.2 / 14.6 |
| v4 proxy | 9.0 / 13.9 / 17.6 | .41 / 1.09 / 1.07 | 49 / 16 / 17 | 9.1 / 1.5 / 3.8 | 7.4 / 11.8 / 15.6 |
| L4 | 9.8 / 18.7 / 19.0 | .46 / 1.46 / 1.04 | 49 / 11 / 18 | 8.1 / 3.2 / 2.5 | 7.9 / 15.2 / 15.8 |
| L1 | 13.0 / 20.5 / 18.1 | .54 / 1.46 / 1.02 | 51 / 14 / 22 | 10.3 / 3.2 / 4.9 | 10.6 / 16.6 / 14.3 |
| S&P 500 | 5.8 / 13.2 / 15.5 | .23 / 1.06 / .90 | 50 / 16 / 24 | – | – |
| Equal weight | 8.6 / 13.3 / 13.0 | .37 / .97 / .68 | 55 / 20 / 28 | – | – |

L4 and L1 were chosen on these eras, so their rows are flattering. In development L4 beats T3 by 1.5%/yr (90% interval 0.2 to 2.8), but its deflated Sharpe after 5,429 trials is 0.04, so it cannot be told apart from luck in the search. T3 beat the index in 21 of 29 calendar years and 85% of five-year windows. Full tables: `results/final_*.csv`.

## 7. Paper-track proposal (not activated)
`spec_v8.json` proposes tracking **L4 with a 10% name cap** beside T3 and C5 for 36 months. The cap matters: uncapped L4 held about 37% in Apple at the September 2026 rebalance, and v5-A 39%. The capped version kept most of the gain in R1, X2 and X3 (Sharpe .45 / 1.43 / 1.01), but was tested after the holdouts opened.

## 8. What the data cannot answer
- **Frozen v4 before 2010,** or any post-freeze performance: no such months exist yet.
- **Final-month losses of delisted firms.** An assumed −55% loss changed small-cap active return by only 0.1 point, but that is an assumption.
- **Small-cap trading costs.** At 25 bp T3 keeps +4.4%/yr in H3; real spreads may be wider.
- **Drawdowns.** Every line is fully invested and fell 45-55% in 1996-2009.
- **Known data flaws.** Moderna's +177% day in August 2026 is unverified (H1 only). JKP data and intraday prices were unavailable.

1,613 configurations and evaluations were logged; the cumulative count is 5,429. Ledgers, post-mortems and rejected ideas are in this folder.
