# boring_v1: results

**Separate ledger with 12 sub-trials.** The pre-registration, together with the frozen `sic_boringness.csv` and `name_words.json`, was committed (df6bc29) before any data pull or score computation. The analysis is `scripts/boring.py`. Outputs are `results.csv`, `trials.csv`, `t5_states.csv` and `diagnostics.json`. No raw data is in git.

## Results

**How to read the table:**
- Net = the equal-weight LS (boring deciles 8–10 minus exciting deciles 1–3), annualized, after 20/10 bps per side.
- Alpha = the FF5 + momentum alpha of the net series, pooled, with Newey-West (12 lags) t-stat and 95% CI.
- Splits: design 2010-08 to 2012-12 (29 months; the earliest available) and confirmation 2013-01 to 2024-06 (138 months).
- Bonferroni = p × 12.
- MDE = 80% power on the pooled alpha.

| Trial | Net design | Net confirm | Net pooled (gross) | Alpha [95% CI] | t | p raw / Bonf | DSR | MDE | Tier |
|---|---|---|---|---|---|---|---|---|---|
| T1a composite LS | +0.7% | +0.8% | +0.8% (1.3%) | +1.3% [−0.6, 3.2] | 1.33 | 0.19 / 1.0 | 0.32 | 2.8% | **PROMISING** (forward test only) |
| T1a value-weighted (reported only) | −19.1% | +1.3% | −2.3% | −1.8% [−17, 14] | −0.23 | 0.82 | 0.17 | 22% | (REJECTED) |
| T1b long-only boring − EW universe | −0.5% | +0.3% | +0.2% (0.3%) | +1.0% [0.0, 2.0] | 1.88 | 0.06 / 0.73 | 0.28 | 1.5% | REJECTED (sign flip) |
| T2a industry only | −0.5% | −1.8% | −1.5% | +0.3% [−1.8, 2.4] | 0.30 | 0.77 / 1.0 | 0.11 | 3.0% | REJECTED |
| T2b name only | −2.4% | −0.1% | −0.5% | +0.8% [−1.7, 3.3] | 0.62 | 0.53 / 1.0 | 0.15 | 3.6% | REJECTED |
| T2c age only | +1.7% | +3.1% | +2.8% (3.2%) | **+2.4% [0.7, 4.1]** | 2.81 | 0.005 / 0.059 | 0.73 | 2.4% | **PROMISING** (misses Bonferroni) |
| T3a FF5 + momentum alpha of T1a | same as T1a | | | +1.3% [−0.6, 3.2] | 1.33 | 0.19 / 1.0 | 0.32 | 2.8% | PROMISING |
| T3b Fama-MacBeth with controls | — | — | — | — | — | — | — | — | INSUFFICIENT (21 design months with full controls, below 24) |
| T4a boringness × B/M (average of 3 cells) | −0.2% | +0.8% | +0.6% | +0.7% [−1.6, 3.0] | 0.61 | 0.54 / 1.0 | 0.31 | 3.3% | REJECTED. Cells by value tercile (low, mid, high B/M): −1.2%, −0.7%, +3.2% |
| T4b boringness × GP/A | — | — | — | — | — | — | — | — | INSUFFICIENT (22 design months). Cells by GP/A tercile (low, mid, high): +3.0%, −0.7%, −4.0% |
| T5 macro regimes | see below | | | | | | | | PROMISING only in "expansion", which is ≈ the whole sample; no regime-specific edge |
| T6 small banks: plain vs fancy name | — | — | — | — | — | — | — | — | INSUFFICIENT (5 design months with ≥30 per leg). Descriptive only: the FM plain-name coefficient is +2.2%/yr, t 2.2, almost entirely 2013+ |
| T7 LLM score | — | — | — | — | — | — | — | — | INSUFFICIENT (no LLM API key of our own; not substituted) |

**T5 regime states** (T1a net, design / confirm, then pooled alpha):

| State | Net design | Net confirm | Alpha | t | Verdict |
|---|---|---|---|---|---|
| 10y yield rising | — | — | — | — | INSUFFICIENT (8 design months) |
| 10y yield falling | +1.3% | −1.6% | +2.9% | 2.6 | REJECTED (sign flip; p 0.009, Bonferroni-72 fails) |
| Credit spread high | +1.2% | −1.4% | +2.6% | 1.6 | REJECTED |
| Credit spread low | — | — | — | — | INSUFFICIENT (3 design months) |
| Recession | — | — | — | — | INSUFFICIENT (2 months total) |
| Expansion | +0.7% | +1.5% | +0.7% | 0.7 | PROMISING |

**No trial is VALIDATED, and no null is informative.** Every alpha CI includes +2%/yr. The realized pooled MDE (1.5–3.6%/yr) is close to the 2% threshold, so the study is not powerful enough to rule out a modest effect.

## Diagnostics (not trials)

- **Correlation of boringness with known characteristics** (mean monthly Spearman): size +0.13, value (B/M) +0.30, profitability −0.02, low volatility +0.33. Industry (sic2) explains R² = 0.52. Boringness is largely a value / low-vol / industry tilt.
- **Sector-neutral T1a** (ranks within sic2): net +0.8%/yr, alpha t 0.17. Nothing is left within industries.
- **Subperiods (T1a net):**

  | Period | Net |
  |---|---|
  | 2010-08 to 2012 | +0.7% |
  | 2013–2018 | −1.7% |
  | 2019–2024 | +3.5% |

  The sign is unstable. The 1995–2007 subperiod and the dot-com exclusion cannot be run, because the data starts in 2010.
- **Banks and utilities:** excluding SIC 60xx and 49xx raises T1a net from +0.8% to +1.7%/yr. The weak effect is **not** carried by banks or utilities.
- **Value weighting:** the value-weighted T1a is negative and extremely noisy (design −19%/yr, from a few mega-caps among the exciting stocks). Equal weight is primary, as pre-registered.

## Data availability

**Sources that worked:**
- SEC: `data.sec.gov` returned 200; names, former names and first filing dates came from the cached entities file.
- Ken French: 5 factors, momentum and ME breakpoints.
- FRED: DGS10, BAA10Y, USREC.
- AQR BAB was reachable but is not part of the pre-registered tests, so it was not used.

**Gaps:**
- No free Green-Jame fluency file exists, so the frozen pronounceability rule was used.
- There is no LLM key, so T7 is INSUFFICIENT.

**Prices** come from the existing survivorship-aware Russell 3000 panel (smallcap_edge_v1's multi-source cache), not yfinance. Delisted names are included, with pessimistic terminal returns.

**Universe and coverage:**
- Russell 3000 members above the NYSE 20th ME percentile: median 1,689 names per month, 167 months, 271,794 stock-months.
- Median 518 names per T1a long leg.
- Point-in-time SEC names cover 100% of the universe.

## Caveats

1. **History.** The requested 1995–2012 design period is impossible without CRSP. The usable design split is 29 months, which is why T3b, T4b and T6 fail the pre-registered 24-month minimum. That happens because XBRL controls and bank leg counts are thin in 2010–11.
2. **Age is top-coded.** EDGAR begins around 1993–96, so 48% of stock-months have a first filing before 1997. The age sort therefore partly separates "listed before EDGAR" from recent IPOs. T2c may be the known underperformance of young firms and recent IPOs, not "boringness".
3. **Industry ratings and the name word list** are subjective. They were frozen beforehand but not validated.
4. **Russell 3000 only:** microcaps and non-index stocks are excluded.
5. Costs are a simple per-side rate on |Δweight|; market impact is not modelled.

## Does boringness predict returns beyond known factors?

**Not detectably.**
- The composite boring-minus-exciting portfolio earned about +0.8%/yr net, with an FF5 + momentum alpha of +1.3%/yr (t 1.3). Its sign was the same in both splits, so it is PROMISING, which by the rules means a forward test only.
- It disappears within industries, and boringness is mostly a value, low-volatility and industry tilt.
- Neither the industry nor the name component has any standalone effect, consistent with Green & Jame's null on name fluency.
- The only component with signal is firm age: +2.4%/yr alpha, t 2.8, positive in both splits. It narrowly misses Bonferroni across 12 trials (adjusted p 0.06). Because age is top-coded at the start of EDGAR, it is most likely the established young-firm/IPO underperformance effect rather than a new boringness premium.
- Regime, value and profitability interactions show no stable pattern.
- Because every CI still includes +2%/yr, the study cannot rule out a modest boringness premium. It can say that none is visible beyond factor and industry exposure in 2010–2024 Russell 3000 data.
