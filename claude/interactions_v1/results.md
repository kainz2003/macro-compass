# interactions_v1 results (2026-12-18)

**Label: NO INTERACTION SIGNAL. NOT VALIDATED.**

The pre-registered Step 1 gate failed, so Step 2 (the six interactions) was not run.

Setup: walk-forward LightGBM; 35 features (v4 inputs + size + coverage); yearly purged folds 2013–2026; 166 OOS
months.

| Horizon | Depth 1 OOS IC (t) | Depth 2 OOS IC (t) | Depth 2 − depth 1 | Paired NW t | Gate (Δ ≥ 0.005, \|t\| ≥ 2) |
|---|---|---|---|---|---|
| 1m | 0.0005 (0.08) | 0.0047 (0.76) | +0.0042 | 1.92 | ✘ |
| 6m | 0.0032 (0.39) | 0.0030 (0.33) | −0.0003 | −0.05 | ✘ |

- Coverage (DoltHub analyst count) exists only from 2017-11, for a median of about 440 names a month. It is missing
  before then, and LightGBM handles the missing values natively.
- Both models are weak against the 2013+ industry-relative label. Neither is a v4 replacement. The v4 frozen IC
  (0.037, 2016+) comes from its rules/ML blend, not from this configuration.
- Ledger: +2 specifications (both horizons). Step 2 interactions were not run and are not counted.
