# v9_ideas: results

**Bottom line: we are near the limit of what this data can give for S&P stock picking.** 261 settings across 43 ideas produced one change that clearly adds to L4, the best rule we already had: selling index futures against half the portfolio. It lifts Sharpe and halves drawdowns, but it earns less than the market in most eras. Among long-only choices, small caps show the largest edge. Nothing is validated and nothing was activated.

**How to read this**
- **T3**: top 20% by v4, weighted by market cap. **L4**: 70% T3 + 30% "volatility is low for this firm". **C5**: 50% T3 + 50% gross profitability x book-to-market.
- Before July 2010, "T3" is a six-rule proxy. Frozen v4 cannot be tested there.
- All eras had been used before. In-sample numbers are marked IS and left-out numbers OOS. Even OOS is optimistic, because the ideas were written after seeing these eras.
- Costs are 3 bp unless stated.

## 1. Ideas
All of them, with mechanism, data and era results, are in [IDEAS.md](IDEAS.md). The most important ones:

| Idea | Change in Sharpe vs T3: 63-95 / 96-09 / 10-15 / 16-25 (IS) | Left-out era (OOS) | Verdict |
|---|---|---|---|
| L4, for reference | +.01 / +.05 / +.12 / +.08 | n/a | already known |
| 12 Hedge part of the market | +.12 / +.28 / +.27 / +.22 | +.18 | **adds to L4** |
| 36 Compare each firm with its own past | +.02 / +.07 / +.13 / +.04 | +.01 | same as L4 |
| 18 Smaller weight for fat tails | +.02 / +.02 / +.25 / +.04 | +.08 | same as L4 |
| 21 Monthly look | +.02 / +.10 / +.06 / +.17 | +.09 | small gain, not confirmed |
| 43 Pick the best scorer by recent skill | +.01 / +.06 / +.12 / +.08 | +.05 | same as L4 |
| 2 List shrinks when dispersion is high | -.01 / +.11 / +.19 / -.04 | +.02 | fails left-out |
| 1 Score threshold | -.01 / +.05 / +.08 / +.09 | -.14 | no |
| 3 Marginal alpha cutoff | -.02 / .00 / +.11 / +.07 | -.09 | no |
| 11 Constant active risk | +.01 / +.02 / +.10 / +.09 | +.03 | no |
| 17 Score per unit of volatility | -.02 / +.01 / +.16 / +.02 | -.01 | no |
| 40 Expectations gap | -.02 / -.05 / +.07 / +.07 | -.01 | no |
| 41 Life-cycle stage | .00 / .00 / +.02 / +.02 | -.05 | no |
| 4 Index core plus satellite | -.09 / -.12 / -.17 / +.03 | -.12 | no |

The hedge row shows the frozen setting; other rows show the best plain setting of the idea.

**Noise check.** T3 mixed with random noise meets the lead rule 3% of the time. Of the 230 rows, 60 met it, but most contain L4 or are correlated with it. Random families of ten pass the left-out test 13% of the time.

## 2. List size and concentration
No variable-size rule beats L4 at its plain 20% list. Averages over four eras (IS):

| Criterion | Best rule | Value | T3 | L4 |
|---|---|---|---|---|
| Sharpe | L4, 10 names | 0.93 | 0.79 | 0.85 |
| Return per year | L4, 10 names | 18.3% | 13.8% | 14.9% |
| Drawdown | top 3 per sector | -27% | -34% | -31% |
| Return / drawdown | L4, shrinks with score dispersion | 0.76 | 0.56 | **0.80** |

Ten names look best, but two facts argue against them:
- The gain comes from 1996-2009 and 2010-15 (+.32 and +.23 Sharpe). It is -.05 in 1963-95 and +.06 since 2016.
- Resampled five-year paths show a bad-case drawdown of -53%, against -46% for the full list. They beat T3 in 58% of paths; plain L4 does so in 64%.

Fixed lists of 20 to 50 names were no better than the 20% list.

## 3. Mid and small caps
Idea 20 gives the strongest long-only result. Small caps overlap with an earlier holdout, so this is IS.

| Size rank | Period | Line | Active/yr at 10 bp | 20 bp | 30 bp | Estimated spreads | Sharpe | Index Sharpe |
|---|---|---|---|---|---|---|---|---|
| 501-900 | 1996-2024 | T3 | 1.8% | 1.6% | 1.4% | 1.9% | 0.62 | 0.49 |
| | | L4 | 1.6% | 1.4% | 1.2% | 1.7% | 0.63 | 0.49 |
| | | C5 | 2.2% | 2.0% | 1.8% | 2.3% | 0.64 | 0.49 |
| 901-1500 | 1996-2024 | T3 | 3.2% | 2.9% | 2.6% | 3.3% | 0.62 | 0.42 |
| | | L4 | 2.1% | 1.8% | 1.5% | 2.2% | 0.58 | 0.42 |
| | | C5 | 3.1% | 2.8% | 2.6% | 3.1% | 0.61 | 0.42 |
| 1001-3000 | 1996-2024 | T3 | 4.3% | 4.2% | 4.0% | 4.2% | 0.64 | 0.40 |
| | | L4 | 4.4% | 4.3% | 4.1% | 4.4% | 0.66 | 0.40 |
| | | C5 | 4.1% | 4.0% | 3.9% | 4.1% | 0.63 | 0.40 |

- In ranks 1001-3000 all three lines have t near 4, and both halves of the period are positive. 1963-95 gives 5.0% to 5.5% at 10 bp.
- Drawdown is still about -50% to -53%. The edge is over a small-cap index, not over the S&P 500.
- Ranks 901-1500 faded: T3 earned 5.6% a year in the first half and 1.0% in the second.
- These use the proxy, not frozen v4. L4 adds little to T3 here.

## 4. Own-history and expectations gap
- **Own history (36).** Single measures do little: gross profitability is best (+.04), sales yield worst (-.04). Averaging all eight helps only together with volatility against own history, which is L4 already.
- **Expectations gap (40).** All ten versions fail. Best +.02 on average. Comparing implied growth with sustainable growth was no better than using trailing growth.

## 5. The five frozen leads
Frozen and committed before confirmation. "Halves" picks a setting on half the names in odd years and scores it on the other half in even years, 20 times.

| Lead | Left-out era vs T3 | Halves vs T3, median (wins) | Frozen setting vs L4 in halves | Formal result | My reading |
|---|---|---|---|---|---|
| F1 L4 monthly, 50% index short | +.18, 3 of 4 | +.09 (17 of 20) | +.01 (12 of 20) | survivor | real diversification, but needs shorting |
| F3 L4 + own history / shortfall weights | +.07, 4 of 4 | +.05 (15) | +.06 (18) | survivor | L4 with small changes; below L4 since 2016 |
| F4 L4 / shortfall weights | +.07, 4 of 4 | +.08 (18) | +.03 (18) | survivor | same; below L4 since 2016 |
| F2 L4 monthly, 10% cap | +.06, 4 of 4 | +.01 (12) | -.05 (6) | partial | no |
| F5 T3, fewer names in high dispersion | +.02, 2 of 4 | +.07 (16) | -.05 (4) | partial | no |

L4 alone would score +.07 against T3 over the four eras, so F3 and F4 gain almost nothing beyond it.

**Stress, average of four eras (IS):**

| | T3 | L4 | F1 | F3 | F4 |
|---|---|---|---|---|---|
| Sharpe | 0.79 | 0.85 | **1.01** | 0.89 | 0.87 |
| Return per year | 13.8% | 14.9% | 11.1% | 14.9% | 14.5% |
| Worst drawdown (1996-2009) | -49% | -49% | **-28%** | -45% | -45% |
| Gain vs T3 at 10 bp / 25 bp | n/a | .06 / .06 | .21 / .17 | .10 / .10 | .08 / .07 |
| Gain vs T3, trades one month late | n/a | .11 | .25 | .13 | .13 |
| Active return without top 10 contributors | 0.0% | -0.1% | n/a | 0.1% | -0.6% |
| Return after tax | 11.5% | 12.3% | not computed | 12.3% | 12.0% |

- **F1 costs return.** Against the index it made -0.4%, +2.7%, -2.4% and -3.6% a year in the four eras. It suits someone who wants a smoother ride. Shorting 75% did worse than T3 in 2016-25, because the market itself was strong.
- **The gains are uncertain.** Averaged over the eras, the lower 90% bound of the gain over T3 is below zero for every lead (F1: -.06).
- **All long-only lines rely on a few winners.** Without the ten best names (known only afterwards) the active return is about zero.
- **Deflated Sharpe**, using 5,690 trials: .54 to .61 for T3, L4, C5, F4 and F5 in 1996-2009, .63 for F3, .70 for F2 and .87 for F1; at least .94 in the other eras. The test is lenient here because the trials are close relatives.

## 6. Ranking
1. **T3 or C5 in small caps:** largest edge after costs. Blocked by missing point-in-time data for small firms that no longer trade.
2. **L4 with a 10% cap:** best simple S&P rule.
3. **F1:** best Sharpe and drawdown, if shorting futures is acceptable.
4. **C5:** similar to L4, but its 1996-2009 drawdown is 6 points worse than T3's.
5. **F3, F4:** record only.

**Shadow book (proposal, not activated):** [shadow_book_spec.json](shadow_book_spec.json). Seven variants: index control, T3, L4 capped, C5, F1, F3, F4. Every variant is recorded monthly, and a bandit rule splits research attention only. Review after 36 months; early stop from month 18. Even with a true information ratio of 0.5, the expected t after 36 months is only 0.9, so it can expose failures but cannot prove success.

## 7. Caveats
- F1's futures are charged 0.2% a year, with no margin calls or tax effects.
- Historical sector labels cut L4's Sharpe by 0.05 in 2016-24 (see [v9_data](../v9_data/REPORT.md)).
- Lighter ideas had only 2 to 6 settings, so "no gain" means "not at these settings".
- The last combination batch was designed after seeing the first three.
- Contribution rebalancing was bounded, not simulated. Four ideas were not run; IDEAS.md says why.
- Trials so far: 5,429 + 261 here + 109 data reruns = **5,799**.
