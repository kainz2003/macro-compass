# Stock research (real)

Generated 2026-12-09T19:28Z · code b4b2f423225d · status **complete** · 191 months ['2011-01-31', '2026-11-30'] · current-universe (survivorship-biased)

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
| Gross profitability | **inconclusive** | 0.22 | -0.046 (-1.3, 1.00) | -0.023 (0.38) | -0.5 | -0.098 |
| Accruals | **promising** | 0.82 | 0.004 (0.3, 1.00) | 0.031 (0.06) | 1.3 | 0.025 |
| Asset growth | **rejected** | 0.82 | -0.010 (-0.4, 1.00) | -0.041 (0.02) | -1.0 | -0.064 |
| Net share issuance (12m) | **rejected** | 0.73 | -0.005 (-0.3, 1.00) | -0.012 (0.56) | -1.0 | -0.003 |
| Net share issuance (36m) | **inconclusive** | 0.64 | 0.017 (0.5, 1.00) | -0.003 (0.84) | -1.3 | -0.013 |

## Frozen combination (selected on 2011-01-31..2022-11-30, frozen 2022-11-30)

Factors: accruals; weight 10% each; industry-neutral. Rule: selected = train and validation IC > 0 at 3 months, Holm-adjusted validation p < 0.10 at some horizon, coverage of eligible stocks >= 50% and >= 20 stocks (train + validation only).
- validation (selection period, in-sample IC only): 3m IC frozen 0.014 vs stock-v2 0.012
- holdout (final, once): 3m IC frozen 0.029 vs stock-v2 0.024

## Industry-neutral vs global normalisation (validation mean IC)

| Factor | 1m neutral / global | 3m neutral / global | Material? |
|---|---|---|---|
| Gross profitability | -0.032 / -0.006 | -0.046 / -0.007 | yes |
| Accruals | 0.006 / 0.001 | 0.004 / 0.006 | no |
| Asset growth | -0.004 / -0.003 | -0.010 / 0.011 | yes |
| Net share issuance (12m) | -0.004 / 0.009 | -0.005 / 0.013 | yes |
| Net share issuance (36m) | 0.001 / 0.015 | 0.017 / 0.027 | no |

## Asset growth: acquisition sensitivity (4.6% of observations flagged; diagnostic only)

| Horizon | IC all (t) | IC ex-acquisitions (t) | Spread difference /yr | Material? |
|---|---|---|---|---|
| 1m | 0.001 (0.2) | 0.001 (0.1) | 0.006 | no |
| 3m | 0.005 (0.4) | 0.007 (0.6) | 0.001 | no |
| 6m | 0.011 (0.6) | 0.010 (0.6) | 0.003 | no |
| 12m | 0.022 (1.0) | 0.015 (0.7) | 0.008 | no |
Coverage: all 82%, excluding acquisitions 76%.

## Recommendation accuracy (top 10 each month, completed horizons only)

| Model | Horizon | Recs | Mean | Median | Hit rate | Excess vs SPY (t) | Rank IC |
|---|---|---|---|---|---|---|---|
| v2 | 1m | 1900 | 0.015 | 0.013 | 0.58 | 0.004 (1.8) | 0.013 |
| v2 | 3m | 1880 | 0.043 | 0.039 | 0.63 | 0.009 (1.8) | 0.017 |
| v2 | 6m | 1850 | 0.091 | 0.079 | 0.69 | 0.020 (2.2) | 0.022 |
| v2 | 12m | 1790 | 0.174 | 0.155 | 0.74 | 0.024 (1.3) | 0.014 |
| v2 | 24m | 1670 | 0.373 | 0.310 | 0.84 | 0.056 (1.7) | 0.027 |
| v1 | 1m | 1898 | 0.016 | 0.014 | 0.58 | 0.005 (1.7) | -0.002 |
| v1 | 3m | 1878 | 0.052 | 0.042 | 0.64 | 0.018 (2.6) | -0.000 |
| v1 | 6m | 1850 | 0.106 | 0.081 | 0.68 | 0.036 (2.9) | 0.016 |
| v1 | 12m | 1790 | 0.197 | 0.148 | 0.72 | 0.048 (1.9) | -0.010 |
| v1 | 24m | 1670 | 0.407 | 0.286 | 0.80 | 0.091 (2.6) | -0.051 |
