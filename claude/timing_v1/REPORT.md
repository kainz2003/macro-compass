# timing_v1: report

**Verdict: all 4 trials are REJECTED.** Pre-registration was committed first (6c55fa3). v4 is unchanged.

## T1: factor-momentum timing of v4's components

On average 26–37% of components are switched off or flipped each month.

| Trial | S1 ΔIC [95% CI] | S1 ΔBUY−SELL | U2 ΔIC | S2 ΔIC (excluding crises) | C ΔIC (contaminated) | Placebo |
|---|---|---|---|---|---|---|
| T1a, drop losing components | −.006 [−.017, .000] | −1.6%/yr | −.004 | −.020 (−.022) | −.005 | 37th pct; DSR .38 |
| T1b, flip losing components | −.021 [−.049, −.006] | −3.6%/yr | −.011 | −.052 (−.051) | −.015 | 41st pct; DSR .13 |

Timing **lowers** IC in every set. Flipping a "losing" component is clearly harmful, with a CI that excludes 0 on the wrong side. Turnover rises by 10–20 points.

v4's components do not have exploitable factor momentum at a 12-month lookback. A recent loser tends to pay again, so following recent winners loses.

## T2: half-Kelly leverage, capped at 1.3× (ΔSharpe [95% CI])

| Trial | Set | vs 1.0× | vs constant 1.3× | Mean exposure | Time at cap |
|---|---|---|---|---|---|
| T2a, empirical mean | S1 | +.06 [−.08, +.19] | +.07 | 1.19 | 64% |
| | U2 | −.15 [−.37, .00] | −.15 | 1.13 | 58% |
| | S2 1996–2015 | −.04 [−.08, .00] | −.03 | 1.22 | 72% |
| | C (contaminated) | −.17 [−.35, −.04] | −.16 | 1.17 | 69% |
| T2b, prior mean | S1 / U2 / S2 / C | −.14 / −.22 / −.06 / −.18 | about the same | 1.0–1.2 | 48–82% |

The rule is at the cap most of the time, so it is mostly plain 1.3× leverage. When it de-levers, it does so after volatility has already spiked, which is late. MaxDD worsens from −23% to −29% on S2 and from −27% to −35% on C.

Constant 1.3× leverage keeps Sharpe roughly unchanged; financing costs about 0.01. It adds return in proportion to the extra risk and nothing more.

## Conclusion

The math works only with a real timing edge. These tests confirm v5_search: timing v4's signals by their recent performance, or varying leverage by forecast risk, subtracts value.

Leverage itself is a separate choice about how much risk to take, not a source of edge. A steady 1.3× on v4 raised return by about 3–4%/yr with about 30% deeper drawdowns and the same Sharpe ratio.

Files: `PREREG.md`, `scripts/timing.py`, `trials.csv` and `results.json`, plus `scripts/scoreboard.py` and `scoreboard.csv` (see `SCOREBOARD.md`).
