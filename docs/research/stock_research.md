# Stock research (real)

Generated 2026-12-09T22:11Z · code 0d45db0d44f7 · status **complete** · 191 months ['2011-01-31', '2026-11-30'] · current-universe (survivorship-biased)

## Limitations

- Current-universe simulation: the 166 stocks are today's universe. Firms delisted, acquired or bankrupt before today are absent, so results are biased upward (survivorship). Industry classifications are today's.
- stock-v1 is a partial reconstruction: forward P/E and analyst inputs have no history (SEC trailing earnings yield used; analyst factor dropped).
- Historical fundamentals: SEC Company Facts only (filing date + 1 day). Yahoo fields, analyst estimates and IFRS filers' provider data are excluded from historical scores.
- Market cap uses split-adjusted closes x point-in-time shares outstanding; missing where no dated share count exists.
- Macro overlay and v1 regime factor: ALFRED first-release phase (point in time).
- No trading costs assumed. Turnover is reported but not charged.
- A held stock whose prices stop is exited at its last available price (delisting return unknown).

## Candidate factors (segments {'train': ['2011-01-31', '2018-11-30'], 'validation': ['2018-12-31', '2022-11-30'], 'holdout': ['2022-12-31', '2026-11-30']}; Holm across 20 validation tests; holdout columns are diagnostics only)

| Factor | Class | Coverage | Val. IC 3m (t, Holm p) | Holdout IC 3m (p) | FM t holdout | Spread holdout /yr |
|---|---|---|---|---|---|---|
| Gross profitability | **inconclusive** | 0.21 | -0.054 (-1.3, 1.00) | -0.030 (0.28) | -0.7 | -0.111 |
| Accruals | **promising** | 0.81 | 0.004 (0.3, 1.00) | 0.031 (0.06) | 1.3 | 0.024 |
| Asset growth | **rejected** | 0.81 | -0.012 (-0.5, 1.00) | -0.040 (0.02) | -0.9 | -0.067 |
| Net share issuance (12m) | **rejected** | 0.73 | -0.006 (-0.3, 1.00) | -0.011 (0.57) | -0.9 | -0.005 |
| Net share issuance (36m) | **inconclusive** | 0.64 | 0.016 (0.5, 1.00) | 0.000 (0.98) | -1.1 | -0.009 |

## Frozen combination (selected on 2011-01-31..2022-11-30, frozen 2022-11-30)

Factors: accruals; weight 10% each; industry-neutral. Rule: selected = train and validation IC > 0 at 3 months, Holm-adjusted validation p < 0.10 at some horizon, coverage of eligible stocks >= 50% and >= 20 stocks (train + validation only).
- validation (selection period, in-sample IC only): 3m IC frozen 0.015 vs stock-v2 0.013
- holdout (final, once): 3m IC frozen 0.028 vs stock-v2 0.023

## Industry-neutral vs global normalisation (validation mean IC)

| Factor | 1m neutral / global | 3m neutral / global | Material? |
|---|---|---|---|
| Gross profitability | -0.040 / -0.005 | -0.054 / -0.006 | yes |
| Accruals | 0.006 / 0.001 | 0.004 / 0.006 | yes |
| Asset growth | -0.005 / -0.003 | -0.012 / 0.011 | yes |
| Net share issuance (12m) | -0.003 / 0.009 | -0.006 / 0.013 | yes |
| Net share issuance (36m) | 0.001 / 0.015 | 0.016 / 0.027 | no |

## Asset growth: acquisition sensitivity (4.6% of observations flagged; diagnostic only)

| Horizon | IC all (t) | IC ex-acquisitions (t) | Spread difference /yr | Material? |
|---|---|---|---|---|
| 1m | 0.001 (0.2) | 0.000 (0.0) | 0.006 | no |
| 3m | 0.003 (0.3) | 0.005 (0.4) | 0.002 | no |
| 6m | 0.009 (0.5) | 0.008 (0.5) | 0.004 | no |
| 12m | 0.021 (0.9) | 0.014 (0.6) | 0.009 | no |
Coverage: all 82%, excluding acquisitions 76%.

## Recommendation accuracy (top 10 each month, completed horizons only)

| Model | Horizon | Recs | Mean | Median | Hit rate | Excess vs SPY (t) | Rank IC |
|---|---|---|---|---|---|---|---|
| v2 | 1m | 1900 | 0.015 | 0.013 | 0.58 | 0.004 (1.9) | 0.013 |
| v2 | 3m | 1880 | 0.043 | 0.039 | 0.63 | 0.009 (1.8) | 0.017 |
| v2 | 6m | 1850 | 0.090 | 0.079 | 0.69 | 0.020 (2.2) | 0.022 |
| v2 | 12m | 1790 | 0.174 | 0.156 | 0.74 | 0.024 (1.3) | 0.014 |
| v2 | 24m | 1670 | 0.376 | 0.312 | 0.84 | 0.060 (1.7) | 0.027 |
| v1 | 1m | 1898 | 0.016 | 0.014 | 0.58 | 0.005 (1.7) | -0.002 |
| v1 | 3m | 1878 | 0.052 | 0.040 | 0.64 | 0.017 (2.5) | -0.000 |
| v1 | 6m | 1850 | 0.105 | 0.080 | 0.68 | 0.034 (2.8) | 0.015 |
| v1 | 12m | 1790 | 0.195 | 0.148 | 0.72 | 0.045 (1.8) | -0.010 |
| v1 | 24m | 1670 | 0.402 | 0.282 | 0.80 | 0.086 (2.5) | -0.053 |
