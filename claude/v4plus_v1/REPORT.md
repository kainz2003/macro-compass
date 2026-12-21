# v4plus_v1: can the programme's findings improve v4? (research only; v4 untouched)

The pre-registration (`PREREG.md`) was committed in 014132d before the run. The script is `scripts/v4plus.py`; results are in `results.csv` and `trials.csv`.

**Setup:**
- S&P 500, point-in-time, 2016-01 to 2026-11.
- Frozen v4 blend scores, equal-weight top and bottom quintiles.
- BUY is net of 25 bps × turnover.

**Δ columns:** change versus plain v4 (V0), with a 12-month block bootstrap 95% CI.

## Results

| Variant | Net Sharpe | Max DD | BUY − SELL spread (per yr) | BUY vs S&P (per yr) | Turnover per month | ΔSharpe [CI] | ΔMaxDD (points) | ΔSpread [CI] | 2016–20 / 2021–26 ΔSharpe | Tier |
|---|---|---|---|---|---|---|---|---|---|---|
| **V0 frozen v4** | 0.73 | −27.4% | 4.1% | −0.8% | 48% | — | — | — | — | baseline |
| L1 20-point buffer | **0.78** | −28.0% | 3.9% | **+0.2%** | **23%** | **+0.05 [+0.00, +0.09]**, p 0.03 | −0.5 | −0.3 [−1.7, +1.1] | +0.04 / +0.06 | **PROMISING** (Sharpe only) |
| L2 late-filing / restatement flags | 0.74 | −27.0% | 4.2% | −0.8% | 48% | +0.00 [−0.01, +0.02] | +0.4 | +0.1 [−0.4, +0.6] | +0.01 / −0.00 | REJECTED (tiny; sign flips in 2021–26) |
| L3 defensive quality / low-vol tilt (curve < 1.0) | 0.75 | **−20.5%** | 3.2% | −1.7% | 47% | +0.01 [−0.23, +0.23] | **+7.0** | −0.9 [−4.2, +2.5] | **+0.27 / −0.21** | REJECTED (flips) |
| L4 10-month trend overlay | 0.49 | −23.8% | (4.1%) | −6.7% | — | −0.24 [−0.65, +0.09] | +3.7 | 0 | −0.26 / −0.22 | REJECTED |
| L1 + L2 + L3 | 0.72 | −21.0% | 1.9% | −2.0% | 23% | −0.01 [−0.26, +0.18] | +6.5 | −2.2 [−5.7, +1.2] | +0.22 / −0.23 | REJECTED |
| All four | 0.41 | −20.7% | 1.9% | −8.1% | 23% | −0.32 [−0.70, +0.01] | +6.7 | −2.2 | −0.17 / −0.44 | REJECTED |

**No variant improves all three targets** (higher Sharpe, shallower drawdown, wider BUY − SELL spread), so there is **no forward-test candidate**. Nothing was frozen and no scheduled task was touched.

## What each layer does

- **L1 turnover buffer: the only consistent gain.**
  - Net Sharpe +0.05 in both sub-periods; the CI just excludes zero, but it fails Bonferroni (0.05/6).
  - BUY moves from −0.8% to +0.2%/yr against the S&P 500, entirely from halving turnover.
  - It does not widen the spread or reduce drawdown.
  - This confirms post-v4's construction finding; it is not new prediction.
- **L2 warning flags.** About 7 flagged names a month barely move a 100-name list. The effect at stock level (flagged names lag by 6.5–8.5%) is real but too small and rare to show at portfolio level.
- **L3 defensive tilt.**
  - Cut the maximum drawdown by 7 points (−27% to −20.5%) and helped strongly in 2016–20, but it hurt in 2021–26. The curve was below 1.0 in **61%** of months, so this was a near-permanent quality/low-vol tilt, not a regime signal.
  - It also narrows the spread, because the BUY list is pulled away from v4's ranking.
- **L4 trend overlay.**
  - Cuts drawdown but costs about a third of the Sharpe. Whipsaws (2018, 2020, 2022) sold near lows.
  - This repeats factors_v1, where the same ingredient reversed in the sealed period.

## Caveats

- 2016–2026 has already been used: L1 and L2 were discovered on it in post-v4, and it was factors_v1's sealed period. These are in-sample comparisons, which is why no tier above FORWARD-TEST CANDIDATE was possible.
- The S&P 500 universe is large-cap only. Small-cap findings (boring_v1 age, Russell) do not apply.
- Most other positive findings in this programme cannot be applied to a US large-cap stock ranking:
  - ex-US BAB (international);
  - emerging-market value;
  - convertible announcement reactions (descriptive, not tradable).

## Bottom line

**The programme's findings do not make v4 predict better.** The spread (BUY minus SELL, about 4%/yr) is not widened by any layer.

**The one change consistent with a better net Sharpe** is portfolio construction: keeping held names until they leave the top 40% (the 20-point buffer). That is a trading-cost improvement, already noted in post-v4.

**Drawdown can be cut by about 7 points** with a quality/low-vol tilt, but only by giving up spread and with unstable sub-period results.

**Next step, if wanted:** run the L1 buffer as a separate forward test next to frozen v4. Frozen v4 and its scheduled task stay as they are. This needs your approval.
