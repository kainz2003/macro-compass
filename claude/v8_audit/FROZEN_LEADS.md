# Frozen leads (written before H1, H2 or H3 was opened)
Rule from PREREG: LEADs computable from EDGAR and prices, best row per family, ranked by the minimum over eras of delta Sharpe vs T3, must beat C5 on mean delta Sharpe, at most five. Applied mechanically to 1,559 logged configurations. The boosted-tree lead (minimum 0.049) is excluded because its inputs include option and analyst data.

| id | rule | min / mean dSharpe vs T3 in development |
|---|---|---|
| L1 | 70% T3 + 30% rank(CBOperProf rank x B/M rank) in sector; 40 names, cap-weighted. Other universes: top 8%, 8% buffer | .113 / .124 |
| L2 | 80% C5 + 20% low beta (BetaFP) in sector; sectors within 5 points of the index; 10% name cap | .098 / .125 |
| L3 | L1's score, 20% of names; when the Baa-Aaa spread is above the 70th percentile of its past, 40% weight on safety (low idiosyncratic volatility, beta, leverage, cash-flow variance) | .060 / .085 |
| L4 | 70% T3 + 30% (idiosyncratic volatility vs the firm's own five-year history, low is good) in sector | .050 / .101 |
| L5 | C5; names down more than 25% in three months keep 30% of their score | .049 / .069 |

Everything else as T3: quarterly, 20% buffer, cap-weighted, 3 bp. On H2 and H3 T3 is the six-rule proxy, because v4 cannot be computed there. C5 is run as reference. **CANDIDATE** = better than T3 on both H2 and H3 on the same metric, mean at least +0.05 Sharpe or +0.5%/yr, drawdown never more than 3 points worse. H1 (12 months) is reported and decides nothing. Each window is opened once. No rule changes afterwards.
