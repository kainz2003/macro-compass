# qual_rank_v1 results (2026-12-18)

**Label: SIZE/LEVERAGE/QUALITY PROXY. NOT VALIDATED.**

Stopped at the Arm A gate as pre-registered. Arms B (LLM pilot) and C (forward test) were not run; no scheduled task
was created.

## Arm A: mechanical (2010–2026, monthly, including delisted names, about 484 names a month)
Hashes were verified before scoring (`ratings/hashes.json`).

| Metric | Value | Gate |
|---|---|---|
| 6m rank IC (NW 90% CI) | 0.0382 (0.0209, 0.0555); t 3.64 | CI excludes 0 ✔ |
| Minimum detectable IC (80% power) | 0.0294 | — |
| Quintile L/S net, 10 bp | +2.71%/yr (t 2.29, Sharpe 0.56) | positive ✔ |
| Quintile L/S net, 30 bp | +1.90%/yr (t 1.59) | — |
| BUY vs index | +1.92%/yr | — |
| SELL vs index | -1.20%/yr | — |
| Shorting SELL, net of 2% borrow | -0.80%/yr | negative: borrow eats it |
| Placebo (1,000 shuffles) | 100.0th percentile | ✔ |
| **Fama-MacBeth incremental t (vs v4, size, leverage, momentum)** | **1.38** (coef 0.022) | **< 2 ✘** |
| Controls in the same regression | v4 t 1.66; size t 2.21; leverage t -2.03; momentum t -0.67 | — |
| DSR (ledger 513 trials; 948 with exploratory pairs) | 0.16 (0.12) | — |

**Single-factor 6m IC (t), descriptive:**
- f1 industry HHI: 0.0215 (1.79)
- f2 margin stability: 0.0104 (0.82)
- f3 net debt/EBITDA: -0.0069 (-0.56)
- **f4 net issuance: 0.0376 (3.76)**
- f5 accruals: 0.0104 (1.21)
- f6 NT/restatement flags: 0.0072 (1.17)

**Reading.**
- The composite ranks stocks about as well as v4 on its own (IC 0.038), and it beats every placebo.
- Its signal comes mostly from net issuance, which v4 already uses.
- Once v4, size and leverage are in the same regression, it adds nothing significant (t 1.4).
- As a short book it loses money after a 2% borrow fee.

## Arm B: LLM pilot
Not run (gate failed). See `LEAKAGE.md`.

## Arm C: forward test
Not run (gate failed). No scheduled task.
