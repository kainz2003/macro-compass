# Idea-by-idea results

Change in Sharpe against T3, best setting per idea (**in-sample**). "Left-out": the best setting is picked on three eras and scored on the fourth, averaged. L4 itself scores +0.07, so an idea built on L4 adds something only above that. Data is the public OSAP signal and return cube, 1963-2025, unless noted. Eras: 1963-95, 1996-2009, 2010-15, 2016-25. T3 is the six-rule proxy in the first two.

| # | Mechanism | Settings | Best setting | 63-95 | 96-09 | 10-15 | 16-25 | Left-out | Result |
|---|---|---|---|---|---|---|---|---|---|
| 1 | few names stand out in some months | 12 | L4, names above z 0.8 | -0.01 | +0.05 | +0.08 | +0.09 | -0.14 | lead, about the same as L4 alone |
| 2 | wide dispersion rewards selection | 12 | T3, list shrinks with score dispersion ^2 | -0.01 | +0.11 | +0.19 | -0.04 | +0.02 | lead, fails left-out; frozen, partial |
| 3 | stop when expected alpha is below risk added | 9 | L4, alpha minus risk, penalty 10 | -0.02 | +0.00 | +0.11 | +0.07 | -0.09 | lead, about the same as L4 alone |
| 4 | size the bet by recent skill | 8 | index + 0-40% in 20 names of blend, by recent skill | -0.09 | -0.12 | -0.17 | +0.03 | -0.12 | no gain |
| 5 | agreement means less noise | 3 | T3, double weight where 3+ scorers agree | +0.02 | +0.02 | +0.01 | +0.01 | +0.02 | no gain |
| 6 | avoid sector bets | 4 | top 2 per sector | +0.10 | +0.34 | -0.06 | -0.10 | +0.07 | lead, gain gone since 2010 |
| 7 | constant tracking error | 3 | list size for 3% tracking error | -0.02 | -0.09 | +0.07 | -0.06 | -0.03 | no gain |
| 8 | volatility changes the best breadth | 4 | L4, fewer names when volatile | -0.03 | +0.02 | +0.12 | -0.02 | -0.04 | no gain |
| 9 | lasting ranks are more reliable | 3 | 3 months in top 40%, rest in index | -0.04 | +0.02 | -0.07 | +0.03 | -0.02 | no gain |
| 10 | index core plus few names | 4 | L4: 70% index + 30% in 6 names | -0.08 | -0.02 | +0.03 | -0.04 | -0.05 | no gain |
| 11 | constant active risk | 9 | L4, tracking error held at 4.5% | +0.01 | +0.02 | +0.10 | +0.09 | +0.03 | lead, about the same as L4 alone |
| 12 | sell the market, keep the selection (ranks, index, T-bill rate) | 16 | L4, 75% short index, 0.2% cost | +0.17 | +0.34 | +0.62 | -0.06 | +0.26 | lead; frozen, survivor |
| 13 | remove unintended beta | 2 | L4, beta held between 0.9 and 1.0 | +0.01 | +0.03 | +0.13 | +0.08 | +0.06 | lead, about the same as L4 alone |
| 14 | avoid hidden clusters | 3 | 20 clusters, at most 8 names each | +0.02 | +0.23 | -0.06 | -0.07 | -0.02 | no gain |
| 15 | avoid crash-prone names | 2 | drop top 20% by tail beta | -0.01 | -0.05 | +0.09 | +0.06 | +0.02 | no gain |
| 16 | prefer low downside beta | 2 | T3 + low downside beta 5% | -0.01 | +0.02 | +0.01 | -0.07 | -0.02 | no gain |
| 17 | alpha per unit of risk | 6 | T3 / volatility^0.5 | -0.02 | +0.01 | +0.16 | +0.02 | -0.01 | no gain |
| 18 | smaller weight for fat tails | 2 | L4, weight / expected shortfall | +0.02 | +0.02 | +0.25 | +0.04 | +0.08 | lead, about the same as L4 alone; frozen, survivor |
| 19 | equal sector risk | 2 | sector risk equalised 50% | +0.04 | +0.09 | -0.04 | -0.06 | -0.03 | no gain |
| 21 | trade when ranks move, not by calendar (ranks (filing dates start 2009)) | 6 | L4, monthly look, sell only 20% below the cut | +0.02 | +0.10 | +0.06 | +0.17 | +0.09 | lead, about the same as L4 alone; frozen, partial |
| 22 | spread timing luck | 2 | L4, three monthly tranches | -0.02 | +0.03 | +0.12 | +0.08 | +0.05 | lead, about the same as L4 alone |
| 24 | fast and slow signals | 3 | T3 averaged over 3 months | -0.02 | +0.01 | -0.05 | +0.01 | -0.05 | no gain |
| 25 | separate fast and slow sleeves | 2 | half T3 quarterly, half C5 yearly | +0.02 | -0.02 | -0.04 | +0.07 | +0.01 | no gain |
| 26 | defer taxes and trades | 2 | T3, sell only 40% below the cut | -0.04 | -0.13 | -0.09 | -0.08 | -0.12 | no gain |
| 28 | spread entry timing | 2 | L4, entry in three monthly steps | -0.02 | +0.01 | +0.12 | +0.04 | +0.04 | lead, about the same as L4 alone |
| 29 | avoid additions and likely deletions | 3 | skip the smallest 15% (deletion risk) | +0.00 | -0.04 | -0.01 | -0.00 | -0.02 | no gain |
| 31 | improving ranks lead | 3 | T3 + rising rank 15% | -0.01 | -0.04 | +0.14 | -0.00 | -0.03 | no gain |
| 32 | disagreement means noise | 2 | smaller weight when scorers disagree | +0.02 | -0.03 | +0.03 | +0.02 | +0.01 | no gain |
| 33 | broad improvement confirms cheapness | 4 | drop all names with under 40% improving | +0.01 | +0.10 | -0.14 | +0.03 | -0.03 | no gain |
| 34 | compare with true peers | 2 | T3 70% + cheap against 10 nearest peers 30% | +0.01 | +0.01 | -0.12 | -0.04 | -0.04 | no gain |
| 35 | reversal after a jump | 6 | L4, no new name up more than 30% last month | +0.01 | +0.02 | +0.10 | +0.07 | +0.05 | lead, about the same as L4 alone |
| 36 | each firm is its own benchmark | 20 | L4 80% + own-history all8 20% | +0.02 | +0.07 | +0.13 | +0.04 | +0.01 | lead, about the same as L4 alone; frozen, survivor |
| 37 | avoid default risk (leverage, volatility, returns) | 4 | drop weakest 25% | +0.01 | -0.01 | +0.07 | +0.05 | -0.01 | no gain |
| 38 | cash-backed, persistent earnings | 2 | T3 70% + accrual quality + persistence 30% | -0.05 | +0.02 | -0.02 | +0.02 | -0.01 | no gain |
| 39 | pricing power | 2 | T3 70% + margin trend only 30% | -0.02 | +0.02 | +0.10 | +0.05 | +0.04 | lead |
| 40 | price implies growth firms rarely deliver (accounting ratios, payout, sales growth) | 10 | T3 70% + gap 30%: r 0.08, earnings, vs trailing | -0.02 | -0.05 | +0.07 | +0.07 | -0.01 | no gain |
| 41 | ratios mean different things by stage (cash flow, outside financing) | 8 | C5 ranked inside stage | +0.00 | +0.00 | +0.02 | +0.02 | -0.05 | no gain |
| 42 | stock pay is a cost (XBRL, 2010-25 only) | 3 | T3 70% + earnings yield and low stock pay 30% | +0.00 | +0.00 | +0.04 | +0.03 | -0.02 | no gain |
| 43 | scorer skill persists | 7 | best of three by 36m skill, switch if gap > 0.01 | +0.01 | +0.06 | +0.12 | +0.08 | +0.05 | lead |
| 44 | narrow markets hurt selection (market caps, returns) | 6 | L4, half active when top-50 share says narrow | +0.01 | +0.01 | +0.12 | +0.11 | +0.05 | lead, about the same as L4 alone |
| 45 | learn scorer weights online | 3 | online weights, half-life 36m | -0.02 | +0.05 | +0.16 | +0.00 | +0.05 | lead |

**Tested another way**

| # | Idea | Result |
|---|---|---|
| 20 | Mid and small caps | Best absolute result of the study. See REPORT.md section 3 |
| 27 | Contribution rebalancing | Not simulated. It can only save trading cost (about 0.05% a year at 3 bp) and part of the 2.3-point gap between pre-tax and after-tax return |
| 46 | Remove one rule at a time | Proxy: every rule helps in 1963-2009, payout yield most. v4 2010-25: dropping gross profitability would have helped (+0.08, +0.15) |
| 47 | Resampled stress | REPORT.md section 2 |
| 49 | Shadow book | shadow_book_spec.json, proposal only |

**Not run:** 23 and 30 need weekly scores in every era. 48 (genetic search) repeats machine-learning exercises already rejected. 50 (era classifier): inputs are ranks, uniform every month, so single features carry no era signal; joint drift was not tested.
