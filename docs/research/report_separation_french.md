# Macro allocation vs relative selection (french)

Generated 2026-12-08T04:04Z · code 618e34b59dd6 · data 399193d0a3e2d425 · status **complete**

**Recommendation:** Inconclusive: retain the production model. Research and paper-trading mode only; production weights unchanged.

Validation (walk-forward, decisions) 1960-01..2016-09; previously examined (not optimised on) 2016-10..2026-09. US industries only.

## Decision checks

| Check | Pass |
|---|---|
| macro overlay improves the selection engine (Sharpe CI > 0, both subperiods, drawdown not worse) | no |
| macro overlay at least reduces risk (vol and drawdown >= 10% lower, Sharpe within 0.05) | no |
| selection-only beats production (Sharpe CI > 0, both subperiods) | no |
| combined beats production (Sharpe CI > 0, both subperiods) | no |
| combined not contradicted by the previously examined 2016-2026 period | no |
| some sensitivity overlay beats selection-only after data snooping (Reality Check p < 0.05) | no |

## Strategies (net of 10 bp costs)

| Strategy | Window | CAGR | Vol | Sharpe | Max DD | Turnover/yr | Avg equity |
|---|---|---|---|---|---|---|---|
| production | validation | +14.8% | +16.9% | 0.64 | -38.9% | 6.7x | 100% |
| production | previously_examined | +11.4% | +18.2% | 0.56 | -26.1% | 7.4x | 100% |
| momentum_only | validation | +15.7% | +17.8% | 0.66 | -50.3% | 5.0x | 100% |
| momentum_only | previously_examined | +14.3% | +18.9% | 0.68 | -25.3% | 5.8x | 100% |
| mom_trend_top_quintile | validation | +15.4% | +17.3% | 0.66 | -45.4% | 5.4x | 100% |
| mom_trend_top_quintile | previously_examined | +15.3% | +18.7% | 0.73 | -24.6% | 5.7x | 100% |
| ew_industries | validation | +10.9% | +16.8% | 0.44 | -52.4% | 0.4x | 100% |
| ew_industries | previously_examined | +12.7% | +17.0% | 0.65 | -26.0% | 0.4x | 100% |
| tilts_only | validation | +10.7% | +16.7% | 0.43 | -51.5% | 1.8x | 100% |
| tilts_only | previously_examined | +11.5% | +17.1% | 0.59 | -26.7% | 2.3x | 100% |
| exposure_only | validation | +9.4% | +13.9% | 0.40 | -35.0% | 1.0x | 85% |
| exposure_only | previously_examined | +9.1% | +14.7% | 0.51 | -21.8% | 1.3x | 80% |
| allocation_only | validation | +9.2% | +14.1% | 0.38 | -35.7% | 1.8x | 85% |
| allocation_only | previously_examined | +8.3% | +15.0% | 0.45 | -22.5% | 2.3x | 80% |
| selection_only | validation | +12.8% | +16.7% | 0.54 | -52.2% | 4.9x | 100% |
| selection_only | previously_examined | +12.5% | +18.0% | 0.61 | -24.8% | 5.5x | 100% |
| selection_tilts | validation | +12.4% | +16.7% | 0.52 | -51.7% | 6.1x | 100% |
| selection_tilts | previously_examined | +11.1% | +18.0% | 0.55 | -24.4% | 6.9x | 100% |
| selection_exposure | validation | +10.7% | +14.1% | 0.48 | -35.4% | 4.7x | 85% |
| selection_exposure | previously_examined | +8.4% | +15.2% | 0.46 | -20.6% | 5.1x | 80% |
| combined | validation | +10.4% | +14.3% | 0.45 | -35.8% | 5.4x | 85% |
| combined | previously_examined | +7.5% | +15.6% | 0.39 | -22.0% | 5.8x | 80% |
| combined_unconstrained | validation | +12.8% | +15.0% | 0.59 | -31.3% | 5.9x | 85% |
| combined_unconstrained | previously_examined | +9.1% | +15.7% | 0.48 | -23.7% | 6.2x | 80% |
| ew_sectors | validation | +10.7% | +16.4% | 0.44 | -54.4% | 0.4x | 100% |
| ew_sectors | previously_examined | +12.3% | +16.8% | 0.64 | -27.7% | 0.4x | 100% |
| us_market | validation | +10.1% | +15.3% | 0.40 | -50.3% | 0.0x | 100% |
| us_market | previously_examined | +15.1% | +15.9% | 0.82 | -24.8% | 0.0x | 100% |

## Paired comparisons (Sharpe difference, 95% block-bootstrap CI)

| Comparison | Window | Excess return diff /yr | HAC t | Sharpe diff | 95% CI |
|---|---|---|---|---|---|
| combined vs selection_only | validation | -2.5% | -2.66 | -0.087 | -0.198 to 0.026 |
| combined vs selection_only | 1960-1987 | -2.5% | -1.75 | -0.073 | -0.200 to 0.065 |
| combined vs selection_only | 1988-2016 | -2.6% | -2.06 | -0.108 | -0.270 to 0.069 |
| combined vs selection_only | previously_examined | -4.9% | -2.81 | -0.223 | -0.422 to -0.015 |
| combined vs allocation_only | validation | +1.1% | 2.09 | 0.073 | -0.004 to 0.155 |
| combined vs allocation_only | 1960-1987 | +2.2% | 2.69 | 0.134 | 0.028 to 0.249 |
| combined vs allocation_only | 1988-2016 | +0.1% | 0.17 | 0.002 | -0.098 to 0.109 |
| combined vs allocation_only | previously_examined | -0.7% | -0.51 | -0.062 | -0.287 to 0.118 |
| combined vs production | validation | -4.3% | -4.94 | -0.188 | -0.287 to -0.094 |
| combined vs production | 1960-1987 | -4.1% | -3.27 | -0.154 | -0.274 to -0.028 |
| combined vs production | 1988-2016 | -4.6% | -3.74 | -0.232 | -0.399 to -0.076 |
| combined vs production | previously_examined | -4.1% | -1.88 | -0.168 | -0.417 to 0.059 |
| selection_only vs production | validation | -1.8% | -2.47 | -0.101 | -0.190 to -0.023 |
| selection_only vs production | 1960-1987 | -1.6% | -1.84 | -0.081 | -0.171 to 0.004 |
| selection_only vs production | 1988-2016 | -2.0% | -1.78 | -0.125 | -0.277 to 0.014 |
| selection_only vs production | previously_examined | +0.9% | 0.49 | 0.054 | -0.191 to 0.264 |
| selection_only vs ew_industries | validation | +1.7% | 2.67 | 0.105 | 0.029 to 0.180 |
| selection_only vs ew_industries | 1960-1987 | +3.2% | 3.30 | 0.170 | 0.061 to 0.270 |
| selection_only vs ew_industries | 1988-2016 | +0.3% | 0.32 | 0.034 | -0.072 to 0.144 |
| selection_only vs ew_industries | previously_examined | -0.0% | -0.02 | -0.035 | -0.215 to 0.129 |
| allocation_only vs ew_industries | validation | -2.0% | -2.10 | -0.056 | -0.118 to -0.002 |
| allocation_only vs ew_industries | 1960-1987 | -1.5% | -1.08 | -0.037 | -0.152 to 0.101 |
| allocation_only vs ew_industries | 1988-2016 | -2.5% | -1.88 | -0.076 | -0.183 to 0.019 |
| allocation_only vs ew_industries | previously_examined | -4.3% | -2.88 | -0.195 | -0.372 to -0.004 |
| mom_trend_top_quintile vs production | validation | +0.6% | 1.17 | 0.020 | -0.043 to 0.082 |
| mom_trend_top_quintile vs production | 1960-1987 | +0.4% | 0.62 | 0.009 | -0.064 to 0.084 |
| mom_trend_top_quintile vs production | 1988-2016 | +0.8% | 0.97 | 0.033 | -0.092 to 0.146 |
| mom_trend_top_quintile vs production | previously_examined | +3.5% | 2.60 | 0.171 | 0.073 to 0.290 |
| selection_exposure vs selection_only | validation | -2.3% | -2.57 | -0.062 | -0.162 to 0.042 |
| selection_exposure vs selection_only | 1960-1987 | -2.4% | -1.83 | -0.066 | -0.179 to 0.063 |
| selection_exposure vs selection_only | 1988-2016 | -2.1% | -1.83 | -0.060 | -0.203 to 0.090 |
| selection_exposure vs selection_only | previously_examined | -4.1% | -2.53 | -0.159 | -0.317 to -0.003 |
| combined_unconstrained vs mom_trend_top_quintile | validation | -2.7% | -2.88 | -0.077 | -0.180 to 0.030 |
| combined_unconstrained vs mom_trend_top_quintile | 1960-1987 | -3.0% | -2.17 | -0.084 | -0.208 to 0.047 |
| combined_unconstrained vs mom_trend_top_quintile | 1988-2016 | -2.4% | -1.93 | -0.077 | -0.234 to 0.088 |
| combined_unconstrained vs mom_trend_top_quintile | previously_examined | -6.1% | -3.10 | -0.249 | -0.433 to -0.025 |
| combined_unconstrained vs production | validation | -2.1% | -2.61 | -0.057 | -0.152 to 0.032 |
| combined_unconstrained vs production | 1960-1987 | -2.6% | -2.24 | -0.075 | -0.188 to 0.049 |
| combined_unconstrained vs production | 1988-2016 | -1.6% | -1.41 | -0.044 | -0.185 to 0.105 |
| combined_unconstrained vs production | previously_examined | -2.6% | -1.37 | -0.078 | -0.280 to 0.118 |
| selection_tilts vs selection_only | validation | -0.3% | -1.40 | -0.021 | -0.046 to 0.003 |
| selection_tilts vs selection_only | 1960-1987 | +0.0% | 0.08 | 0.000 | -0.027 to 0.029 |
| selection_tilts vs selection_only | 1988-2016 | -0.7% | -1.97 | -0.047 | -0.090 to 0.001 |
| selection_tilts vs selection_only | previously_examined | -1.2% | -1.76 | -0.069 | -0.145 to -0.004 |

## Engine increments (validation Sharpe)

- ew_industries: +0.437
- selection_only: +0.542
- allocation_only: +0.381
- combined: +0.454
- selection_effect_alone: +0.105
- allocation_effect_alone: -0.056
- macro_increment_given_selection: -0.087
- selection_increment_given_macro: +0.073
- interaction: -0.032

## Engine A: relative selection IC by horizon (validation)

| Score | 1m | 3m | 6m | 12m | sector-neutral 1m | 2016-26 1m |
|---|---|---|---|---|---|---|
| momentum | 0.076 (t 6.5) | 0.095 (t 5.7) | 0.109 (t 5.6) | 0.102 (t 4.9) | 0.062 | 0.017 |
| trend | 0.072 (t 6.2) | 0.085 (t 5.0) | 0.107 (t 5.4) | 0.120 (t 6.0) | 0.048 | 0.016 |
| mom_trend | 0.077 (t 6.6) | 0.095 (t 5.6) | 0.113 (t 5.8) | 0.115 (t 5.7) | 0.058 | 0.016 |
| value | 0.011 (t 1.1) | 0.031 (t 1.7) | 0.049 (t 2.0) | 0.059 (t 1.9) | 0.010 | -0.005 |
| mom_trend_value | 0.072 (t 6.6) | 0.096 (t 5.9) | 0.120 (t 6.0) | 0.123 (t 5.1) | 0.053 | 0.018 |

## Engine B: macro hypotheses (validation; supported = HAC |t| > 2 in the expected direction and same sign in both subperiods)

| Id | Hypothesis | Horizons supported | 12m diff (t) |
|---|---|---|---|
| H1a | Contraction: lower forward market excess return | none | +5.7% (2.0) |
| H1b | Contraction: higher forward volatility | [12] | +2.2% (2.2) |
| H1c | Contraction: deeper forward drawdown | none | -2.2% (-1.5) |
| H2 | Expansion: cyclicals beat defensives | none | -1.8% (-1.0) |
| H3 | Reflation: industrials, materials and energy lead | none | +2.2% (1.2) |
| H4 | Stagflation: energy and materials lead | none | +4.9% (1.8) |
| H5 | Contraction: defensives beat cyclicals | none | +3.1% (1.7) |

## Out-of-sample R2 for the market (walk-forward)

| Horizon | State | Excess return R2 (DM t) | Volatility R2 (DM t) |
|---|---|---|---|
| 1m | phase (static) | +0.44% (0.7) | – (–) |
| 1m | quadrant (static) | +0.63% (0.9) | – (–) |
| 1m | below trend (level) | -0.16% (-0.4) | – (–) |
| 1m | decelerating (change) | +0.51% (1.0) | – (–) |
| 1m | downgrade (transition) | -0.09% (-0.9) | – (–) |
| 3m | phase (static) | -0.26% (-0.2) | -0.98% (-0.9) |
| 3m | quadrant (static) | +0.43% (0.4) | -0.42% (-0.4) |
| 3m | below trend (level) | -0.24% (-0.2) | -0.95% (-0.8) |
| 3m | decelerating (change) | +0.08% (0.1) | -0.57% (-1.3) |
| 3m | downgrade (transition) | -0.25% (-1.3) | -0.20% (-0.7) |
| 6m | phase (static) | -0.93% (-0.6) | +0.07% (0.0) |
| 6m | quadrant (static) | +0.53% (0.4) | +0.33% (0.2) |
| 6m | below trend (level) | -0.79% (-0.5) | +0.29% (0.1) |
| 6m | decelerating (change) | -0.04% (-0.0) | -0.96% (-0.8) |
| 6m | downgrade (transition) | +0.14% (0.2) | -0.16% (-0.7) |
| 12m | phase (static) | +0.54% (0.2) | +1.24% (0.5) |
| 12m | quadrant (static) | -0.72% (-0.3) | -0.28% (-0.1) |
| 12m | below trend (level) | -1.59% (-0.5) | +2.04% (0.7) |
| 12m | decelerating (change) | +1.74% (0.8) | -0.76% (-0.5) |
| 12m | downgrade (transition) | -0.17% (-0.4) | -0.33% (-1.3) |

## Attribution vs EW industries (validation, % per year, arithmetic)

| Strategy | Cash/exposure | Allocation | Selection | Interaction | Costs | Total |
|---|---|---|---|---|---|---|
| selection_only | -0.00% | -0.00% | +2.16% | +0.00% | -0.49% | +1.67% |
| allocation_only | -1.74% | -0.09% | -0.00% | +0.00% | -0.18% | -2.01% |
| combined | -1.74% | -0.09% | +1.61% | -0.10% | -0.54% | -0.86% |
| production | -0.00% | +2.18% | +1.34% | +0.64% | -0.67% | +3.49% |

## Excess return by regime at formation (validation, % per year)

| Strategy | Recovery | Expansion | Slowdown | Contraction |
|---|---|---|---|---|
| production | +9.9% | -2.0% | +22.3% | +15.9% |
| momentum_only | +11.1% | -2.3% | +24.9% | +16.9% |
| mom_trend_top_quintile | +9.8% | -2.5% | +24.9% | +16.7% |
| selection_only | +9.2% | -3.9% | +19.2% | +14.3% |
| allocation_only | +9.1% | -4.5% | +15.6% | +5.5% |
| combined | +8.6% | -4.2% | +19.0% | +6.9% |
| combined_unconstrained | +9.5% | -2.7% | +25.1% | +8.1% |
| ew_industries | +9.4% | -4.1% | +15.7% | +11.2% |
| us_market | +6.2% | -2.2% | +14.2% | +8.4% |

## Sensitivity grid (55 overlays on selection)

Best market_trend@0.5|nonex0 Sharpe 0.587 vs selection-only 0.542; Reality Check p 0.999, SPA p 1.000, PBO 0.02; walk-forward chooser Sharpe 0.542.

Engine check vs backtest.simulate: {'months_compared': 117, 'max_abs_monthly_difference': 4.955847714427364e-07, 'identical': True}

## Investable ETF check ['2022-08', '2026-12']

Investable ETF closes, US-listed. Under five years: descriptive only, no significance claimed.
- production: CAGR +15.5%, Sharpe 0.59, max DD -19.5%
- momentum_only: CAGR +14.0%, Sharpe 0.51, max DD -20.1%
- selection_only: CAGR +15.4%, Sharpe 0.64, max DD -13.6%
- allocation_only: CAGR +12.7%, Sharpe 0.62, max DD -11.8%
- combined: CAGR +14.5%, Sharpe 0.67, max DD -12.5%
- ew_industries: CAGR +14.7%, Sharpe 0.66, max DD -11.6%
- SPY: CAGR +15.0%, Sharpe 0.72, max DD -11.5%
