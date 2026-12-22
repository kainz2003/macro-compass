# v9_ideas: pre-registration (committed before any run)
Research only. v4, the forward test and scheduled tasks are untouched; nothing is validated or activated. Engine: `v8_audit/scripts/v8lib.py` (audited returns, signal registry, tie rule). Trials enter at 5,429.

## Windows
E1 = top 500, 1963-07..1995-12. E2 = S&P 500, 1996-2009. E3 = S&P, 2010-07..2015-12. E4 = S&P, 2016-01..2025-11 (cube end). T3 is frozen v4 in E3-E4 and the six-rule proxy in E1-E2. **All four are spent**; every full-era number is in-sample. Out-of-sample labels apply only to the left-out numbers below. Post-freeze months: none exist yet.

## Numeric rule
- **LEAD** (vs T3, same construction cost 3 bp): the same metric better in >= 2 eras and mean >= +0.05 Sharpe or >= +0.5%/yr active; max drawdown never more than 3 points worse in any era.
- **Freeze:** at most 5 leads, best per idea, ranked by the minimum over eras of delta Sharpe, computable from EDGAR and prices. Written to FROZEN_LEADS.md and committed before confirmation.
- **Confirmation, once per frozen lead.** (i) Leave-one-era-out: pick the best variant of the idea on three eras (mean delta Sharpe), score it on the fourth; pass = mean left-out delta >= +0.05 Sharpe or +0.5%/yr and better in >= 3 of 4 eras. (ii) Partition: 20 random splits; pick the variant on half the names in odd years, score on the other names in even years; pass = median delta Sharpe > 0 and > 0 in >= 15 of 20.
- **SURVIVOR** = passes both. PARTIAL = one. Otherwise REJECTED. Survivors go to the shadow-book proposal only. Limit of the method: ideas were written after seeing earlier results on these eras, so even left-out numbers are optimistic.
- Reported, not gates: placebo percentiles (T3 + noise; random scores with the same N schedule), paired block-bootstrap CIs, deflated Sharpe, drawdown at matched volatility, 10 bp stress.

## Ideas (mechanism; test; falsifier). Falsifier for all: fails the LEAD rule, or the reversed rule does as well.
| # | Mechanism | Test (configs) |
|---|---|---|
| 1 | few names stand out in some months | N = names above a fixed z of the raw composite, z from past data only; z .5-1.5 x T3, L4, C5 (12) |
| 2 | dispersion raises the pay-off to selection | N = 100 x (median/dispersion)^k in 25-200; return and score dispersion; reversed (12) |
| 3 | stop adding names when expected alpha < risk added | trailing 120m return by rank bucket, shrunk 50%; 3 penalties x 3 scorers (9) |
| 4 | size the bet by recent skill | satellite 0-40% from shrunk 36m IC; N 20/50 x 4 scorers (8) |
| 11 | active risk drifts with market volatility | active share = target / forecast tracking error; 3 targets x 3 (9) |
| 17 | information ratio, not raw score | (score-.5)/vol^p, p .5/1 x 3 (6) |
| 20 | thin coverage, no capacity limit | T3, L4, C5 on ranks 501-900, 901-1500, 1001-3000; 10/20/30 bp and estimated spreads (18) |
| 36 | each firm is its own benchmark | z vs own 5 years: B/M, E/P, S/P, cash yield, gross profit, cash profit, asset growth, turnover; 3 composites (20) |
| 40 | price implies growth the firm rarely delivers | value-driver implied growth minus trailing growth or sustainable growth; r 8/10% (10) |
| 41 | the same ratio means different things by stage | stage from signs of operating, investing, financing cash flow; pre-set and walk-forward weights (8) |
| 43 | scorer skill persists | choose T3/L4/C5 by 36m or 60m IC with switching penalty vs equal blend (7) |
| Tier 2 | 5 agreement (3), 9 persistence gate (3), 14 correlation clusters (3), 21 trade only on large rank change (6), 24 multi-speed components (3), 26 tax-lot clock (2), 27 contributions (1), 33 breadth of improvement (4), 35 entry filter after a jump (6), 37 Merton distance to default (4), 42 SBC-adjusted profit, E3-E4 only (3), 44 narrow breadth (6), 46 rule ablation (6), 47 resampling (descriptive) | ~50 |
| Tier 3 | 6, 7, 8, 10, 12, 13, 15, 16, 18, 19, 22, 25, 28, 29, 31, 32, 34, 38, 39, 45, 50 if budget remains | ~50 |

Not run: 23 and 30 (need daily or weekly scores for all eras), 48 (genetic search repeats the banned ML exercise), 49 (proposal only). Filing dates exist only from 2009, so 21 is tested as "re-score monthly, trade on large rank change".

**Stop:** 700 configs, or two consecutive batches of about 100 with no config above the placebo 90th percentile.
