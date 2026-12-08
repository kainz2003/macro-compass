# Factor research report: french (french)

Generated 2026-12-08T02:41Z · code c8e2eda2365a · data 399193d0a3e2d425 · status **complete**

**Decision:** Retain existing production weights: evidence of improvement is insufficient (see failed checks).

## Data coverage

| Variable | First | Last | Obs | Point-in-time | Investable | Note |
|---|---|---|---|---|---|---|
| 49 industry returns (French) | 1926-07 | 2026-09 | 1203 | yes (CRSP, survivorship-free) | no |  |
| Industry BE/ME (French) | 1926 | 2026 | 101 | lagged to July | no |  |
| FF5 + momentum factors | 1927-01 | 2026-09 | 1197 | yes | no |  |
| INDPRO first releases (ALFRED) | 1927-01 | 2026-10 | 1198 | yes (first-release dates) | no | first publication 1927-02-28 |
| CPIAUCSL first releases (ALFRED) | 1972-07 | 2026-10 | 651 | yes (first-release dates) | no | first publication 1972-08-22 |
| Cycle phase (point-in-time proxy) | 1933-01 | 2026-09 | 1125 | yes | no | INDPRO YoY vs 10y median + 3m change; CPI YoY 3m change |

## Factor diagnostics (exploration period, 1-month horizon)

| Factor | Months | Mean IC | HAC t | 95% CI | Hit rate | Q5-Q1 /yr | Positive decades |
|---|---|---|---|---|---|---|---|
| regime | 1005 | -0.0079 | -1.06 | -0.021 to 0.007 | 46% | -0.6% | 4/9 |
| momentum | 1005 | 0.0695 | 7.82 | 0.053 to 0.086 | 60% | +8.0% | 9/9 |
| mom_12_1 | 1005 | 0.0695 | 7.83 | 0.052 to 0.087 | 61% | +7.7% | 9/9 |
| mom_6m | 1005 | 0.0527 | 5.87 | 0.038 to 0.070 | 60% | +5.8% | 9/9 |
| trend | 1005 | 0.0581 | 6.44 | 0.043 to 0.076 | 60% | +6.5% | 9/9 |
| value | 1005 | 0.0082 | 0.96 | -0.008 to 0.026 | 52% | +2.8% | 5/9 |

## Ablation (production composite with vs without each factor)

| Factor | IC with | IC without | HAC t | Verdict |
|---|---|---|---|---|
| regime | 0.0469 | 0.0674 | -4.596 | hurts |
| momentum | 0.0469 | 0.0183 | 7.495 | adds information |
| trend | 0.0469 | 0.0349 | 4.602 | adds information |

## Weights

Production {'regime': 0.4, 'momentum': 0.35, 'trend': 0.25} · candidate {'regime': 0.3, 'momentum': 0.5, 'trend': 0.2} (recency scheme hl5)
Bootstrap uncertainty of selected weights: {'regime': {'mean': 0.182, 'p05': 0.1, 'p95': 0.3}, 'momentum': {'mean': 0.547, 'p05': 0.5, 'p95': 0.6}, 'trend': {'mean': 0.271, 'p05': 0.2, 'p95': 0.3}}

## Holdout 2016-10 to 2026-09 (single confirmation run)

IC candidate 0.000 vs production -0.007; difference HAC t 1.280
Reality Check p 0.174 · SPA p 0.323 · PBO 0.106 · deflated Sharpe 0.512 · configurations examined (cumulative) 462

| Check | Pass |
|---|---|
| holdout IC improvement significant (HAC t > 2) | no |
| Reality Check rejects 'no config beats production' (p < 0.05) | no |
| PBO below 0.5 | yes |
| deflated Sharpe above 0.95 | no |
| improves in at least 3 of 4 regimes | yes |
| turnover no more than 1.5x production | yes |
| beats equal weights and momentum-only in holdout | no |
| candidate differs from production weights | yes |
