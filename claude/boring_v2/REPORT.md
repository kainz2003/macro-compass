# boring_v2: results (longer-history boringness test)

The data search is in `DATA_COVERAGE.md`. The pre-registration (`PREREG.md`) was committed in c9a1a57 before any score was computed. The run script is `scripts/boring2.py`, with `scripts/map*.py` for identity mapping. Outputs are `results.csv`, `trials.csv`, `t5_states.csv` and `diagnostics.json`. No raw data is in git. boring_v1 is not re-graded, and 2010–2012 is excluded.

## Data coverage (summary)

| Item | Coverage |
|---|---|
| Stock universe | S&P 500 point-in-time membership (`Johnbrick123/sp500-data`), survivorship-free prices (CRSP before 1996, then Yahoo, Tiingo and WIKI) |
| Scored subset (validated CIK → point-in-time EDGAR name + SIC) | 124,367 of 186,008 member-months (67%). Median 300 names a month in design, 455 in confirmation. Dead-firm member-months are under-covered (≈22%). |
| Survivorship gauge (scored-subset EW minus full S&P EW) | **+1.7%/yr** in design, +0.5%/yr in confirmation: the scored subset is survivor-tilted |
| True firm age | Wikidata inception 85% of member-months; Ritter founding (via PERMNO) 6.5%; EDGAR or first-price lower bound 8.2% |
| Market cap and fundamentals before 2009 | **Unavailable** (no free source); not substituted |
| Ken French 49 industries | 1926-07 onward, survivorship-free (portfolio level) |

The universe is large-cap only. SIC is the current code, not a historical one. Costs are 10 bps per side.

## Results

**How to read the table:**
- Splits: design (D) = return months 1996-02 to 2009-12 (167); confirmation (C) = 2013-01 to 2026-11 (168), opened once. For T2d, the design split is 1926-08 to 2009-12.
- Net = annualized equal-weight LS (boring minus exciting) after costs.
- Alpha = FF5 + momentum alpha of the net series, pooled, with Newey-West (12 lags). Bonferroni = p × 12.
- MDE = realized 80%-power MDE on the alpha.

| Trial | Net D | Net C | Net pooled | Alpha D / C | Pooled alpha [95% CI] | t | p Bonf | DSR | MDE | Tier | Informative null? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T1a composite LS | −2.9% | −2.6% | −2.7% | −7.0% / −0.4% | **−3.8%** [−6.9, −0.8] | −2.48 | 0.16 | 0.08 | 4.3% | **REJECTED** (net negative) | **yes** |
| T1b long-only boring − scored EW | −1.4% | −0.8% | −1.1% | −2.7% / +0.2% | −1.4% [−2.7, 0.0] | −1.98 | 0.57 | 0.09 | 1.9% | REJECTED | yes |
| T2a industry only | −3.2% | −4.0% | −3.6% | −9.2% / −0.9% | −5.3% [−9.1, −1.5] | −2.76 | 0.07 | 0.08 | 5.4% | REJECTED | yes |
| T2b name only | — | — | — | — | — | — | — | — | — | **INSUFFICIENT** (99 design months with ≥30 names per leg, below 120) | — |
| T2c true age only | −1.0% | −1.6% | −1.3% | −3.7% / −0.6% | −2.2% [−4.4, 0.0] | −1.98 | 0.57 | 0.14 | 3.1% | REJECTED | yes |
| **T2d KF49 industry component, 1926+** | −1.4% | −2.6% | −1.5% | −3.7% / −1.5% | **−3.2%** [−5.2, −1.1] | −3.01 | 0.03 | 0.02 | 3.0% | **REJECTED** | **yes** |
| T3a FF5 + momentum alpha of T1a | as T1a | | | | −3.8% [−6.9, −0.8] | −2.48 | 0.16 | 0.08 | 4.3% | REJECTED | yes |
| T3b Fama-MacBeth (controls: momentum and volatility only) | −1.9% | −2.1% | −2.0% (gross) | — | −2.0% [−4.7, +0.6] | −1.49 | 1.0 | 0.07 | 3.8% | REJECTED | yes |
| T4a × B/M; T4b × GP/A | — | — | — | — | — | — | — | — | — | INSUFFICIENT (no free fundamentals before 2009) | — |
| T5 macro regimes | every eligible state negative in both splits | | | | | | | | | REJECTED (recession: INSUFFICIENT, 2 confirmation months) | — |
| T6 small banks | — | — | — | — | — | — | — | — | — | INSUFFICIENT (no small banks in the S&P 500; no market caps) | — |

T2d's long leg is Food, Soda, Beer, Smoke, BldMt, FabPr, Util, Paper, Boxes, Trans, Whlsl, Rtail, Banks, Insur and Other. Its short leg is the tech, health and biotech-type industries.

**T5 states** (pooled alpha): rising 10y yield −4.9% (t −2.6); falling −2.4%; high credit spread −5.5%; low −2.2%; expansion −3.4% (t −2.2). None is positive in either split.

## Required checks

| Check | Result |
|---|---|
| Sector-neutral T1a (ranked within sic2) | Net D −1.0%, C −2.7%; alpha −3.5% (t −2.8). Still negative within industries. |
| Age vs IPO effect (FM age percentile, controlling for a recent-IPO dummy and log years since listing) | −2.4%/yr D, −2.3%/yr C (t −1.4). Older is not better once listing age is controlled. |
| T1a without banks and utilities | Net D −2.5%, C −2.9%; alpha −4.4% (t −2.5). Not driven by banks or utilities. |
| Correlations | Spearman with low volatility +0.26, with momentum −0.01; industry R² 0.54 |
| Subperiods (T1a net) | 1996–2007 −2.6%; 2008–09 −4.2%; 2013+ −2.6% |
| Excluding the 1998–2002 dot-com years | −2.0% (alpha t −1.1): the negative sign survives, but significance falls |

## Caveats

1. **Survivor tilt.** The scored subset misses most dead firms, and it beats the full S&P 500 by about 1.7%/yr in design. Its effect on a boring-minus-exciting spread has no known sign. T2d (Ken French 49 industries) is free of this bias and agrees on the industry component.
2. **Large caps only.** These results say nothing about small caps, where v1's weak positive came from.
3. **Missing controls before 2009.** Size, value, profitability and investment are unavailable, so T3b uses momentum and volatility only. The FF5 + momentum alphas do control for these factors at portfolio level.
4. **Age data.** Age mostly comes from Wikidata inception dates, which mix founding dates with incorporation and merger dates. 8% are lower bounds.
5. **Current SIC** misclassifies firms that changed business.
6. **Name component.** Ties leave too few names per leg before about 2004, so it could not be tested.
7. **Negative results are not new hypotheses.** Several negative t-statistics are large, but the pre-registered hypothesis was positive. Any "exciting minus boring" premium would need its own pre-registration; this is not one.

## Does boringness predict returns beyond known factors?

**No, and with the longer history the evidence points against a boring premium.**
- In the S&P 500 from 1996 to 2009 and again from 2013 to 2026, boring stocks underperformed exciting ones by about 2.7%/yr net. After FF5 + momentum the alpha was −3.8%/yr (CI −6.9% to −0.8%).
- This is an informative null: the CI excludes a positive alpha of 2%/yr or more.
- The survivorship-free Ken French test of the industry component, from 1926 onward, gives the same answer: boring industries had an FF5 + momentum alpha of −3.2%/yr (t −3.0).
- The negative sign holds within industries, without banks and utilities, and in every regime.
- The true-age component (founding dates) shows no premium for old firms once listing age is controlled.
- boring_v1's weak positive composite (Russell 3000, 2010–24) does not generalize to large caps or to a longer window. The name component remains untested at scale.
- Further large-cap boringness trials are not recommended. A small-cap test over a long history would still need pre-2009 market caps and fundamentals, which have no free source.
