# Stock research (real)

Generated 2026-12-08T23:48Z · code 0a7210351591 · status **complete** · 192 months ['2011-01-31', '2026-12-31'] · current-universe (survivorship-biased)

## Limitations

- Current-universe simulation: the 166 stocks are today's universe. Firms delisted, acquired or bankrupt before today are absent, so results are biased upward (survivorship). Industry classifications are today's.
- stock-v1 is a partial reconstruction: forward P/E and analyst inputs have no history (SEC trailing earnings yield used; analyst factor dropped).
- Historical fundamentals: SEC Company Facts only (filing date + 1 day). Yahoo fields, analyst estimates and IFRS filers' provider data are excluded from historical scores.
- Market cap uses split-adjusted closes x point-in-time shares outstanding; missing where no dated share count exists.
- Macro overlay and v1 regime factor: ALFRED first-release phase (point in time).
- No trading costs assumed. Turnover is reported but not charged.
- A held stock whose prices stop is exited at its last available price (delisting return unknown).

## Candidate factors (segments {'train': ['2011-01-31', '2018-12-31'], 'validation': ['2019-01-31', '2022-12-31'], 'holdout': ['2023-01-31', '2026-12-31']}; Holm across 20 validation tests; holdout columns are diagnostics only)

| Factor | Class | Coverage | Val. IC 3m (t, Holm p) | Holdout IC 3m (p) | FM t holdout | Spread holdout /yr |
|---|---|---|---|---|---|---|
| Gross profitability | **inconclusive** | 0.21 | -0.043 (-1.1, 1.00) | -0.010 (0.68) | -0.3 | -0.076 |
| Accruals | **promising** | 0.82 | 0.003 (0.2, 1.00) | 0.031 (0.06) | 1.4 | 0.024 |
| Asset growth | **inconclusive** | 0.81 | -0.001 (-0.0, 1.00) | -0.037 (0.06) | -0.8 | -0.057 |
| Net share issuance (12m) | **inconclusive** | 0.73 | 0.000 (0.0, 1.00) | -0.011 (0.59) | -0.9 | -0.000 |
| Net share issuance (36m) | **inconclusive** | 0.64 | 0.019 (0.6, 1.00) | -0.005 (0.69) | -1.4 | -0.015 |

## Frozen combination (selected on 2011-01-31..2022-12-31, frozen 2022-12-31)

Factors: accruals; weight 10% each; industry-neutral. Rule: selected = train and validation IC > 0 at 3 months, Holm-adjusted validation p < 0.10 at some horizon, coverage of eligible stocks >= 50% and >= 20 stocks (train + validation only).
- validation (selection period, in-sample IC only): 3m IC frozen 0.016 vs stock-v2 0.014
- holdout (final, once): 3m IC frozen 0.026 vs stock-v2 0.021

## Industry-neutral vs global normalisation (validation mean IC)

| Factor | 1m neutral / global | 3m neutral / global | Material? |
|---|---|---|---|
| Gross profitability | -0.031 / -0.006 | -0.043 / -0.000 | yes |
| Accruals | 0.006 / -0.000 | 0.003 / 0.005 | yes |
| Asset growth | 0.003 / 0.011 | -0.001 / 0.024 | yes |
| Net share issuance (12m) | 0.000 / 0.011 | 0.000 / 0.023 | yes |
| Net share issuance (36m) | 0.005 / 0.016 | 0.019 / 0.034 | no |

## Asset growth: acquisition sensitivity (4.7% of observations flagged; diagnostic only)

| Horizon | IC all (t) | IC ex-acquisitions (t) | Spread difference /yr | Material? |
|---|---|---|---|---|
| 1m | 0.004 (0.5) | 0.004 (0.5) | 0.003 | no |
| 3m | 0.007 (0.6) | 0.009 (0.7) | -0.001 | no |
| 6m | 0.011 (0.6) | 0.010 (0.6) | 0.003 | no |
| 12m | 0.022 (1.0) | 0.016 (0.7) | 0.008 | no |
Coverage: all 82%, excluding acquisitions 76%.

## Recommendation accuracy (top 10 each month, completed horizons only)

| Model | Horizon | Recs | Mean | Median | Hit rate | Excess vs SPY (t) | Rank IC |
|---|---|---|---|---|---|---|---|
| v2 | 1m | 1910 | 0.015 | 0.014 | 0.58 | 0.004 (2.0) | 0.014 |
| v2 | 3m | 1890 | 0.043 | 0.039 | 0.63 | 0.009 (1.9) | 0.016 |
| v2 | 6m | 1860 | 0.090 | 0.080 | 0.69 | 0.020 (2.3) | 0.023 |
| v2 | 12m | 1800 | 0.174 | 0.156 | 0.74 | 0.025 (1.4) | 0.016 |
| v2 | 24m | 1680 | 0.374 | 0.311 | 0.84 | 0.058 (1.8) | 0.031 |
| v1 | 1m | 1908 | 0.015 | 0.014 | 0.58 | 0.004 (1.5) | -0.002 |
| v1 | 3m | 1888 | 0.050 | 0.040 | 0.64 | 0.016 (2.3) | -0.002 |
| v1 | 6m | 1860 | 0.104 | 0.079 | 0.68 | 0.034 (2.8) | 0.014 |
| v1 | 12m | 1800 | 0.195 | 0.147 | 0.72 | 0.046 (1.9) | -0.010 |
| v1 | 24m | 1680 | 0.405 | 0.285 | 0.80 | 0.089 (2.6) | -0.052 |
