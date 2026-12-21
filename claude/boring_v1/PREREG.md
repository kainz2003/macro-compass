# boring_v1: pre-registration (committed before any data pull or score computation)

Date: 2026-12-21. **This is a new, separate ledger.** It has 12 sub-trials, listed in `trials.csv`; no earlier trial IDs are reused. The mapping files `sic_boringness.csv` and `name_words.json` are frozen in this commit.

## Hypothesis

Boring stocks (conventional industry, plain name, long operating history) earn higher risk-adjusted returns than exciting ones. **Predicted sign: positive** (boring minus exciting) for every trial. A null is plausible: Green & Jame (2013) found no significant return effect of name fluency.

## Data, and the binding constraint on history

There is no free survivorship-free US equity universe with market caps before 2009: no CRSP, and the SEC XBRL share counts start in 2009. The only survivorship-aware universe available is the existing **Russell 3000 point-in-time panel** (smallcap_edge_v1, `prep/features.parquet`).

**The panel:**
- Covers 2010-07 to 2024-06, with monthly membership and CIK identity.
- Includes delisted names: terminal returns use the pessimistic variant "P" (primary).
- Prices come from that panel's multi-source cache (Yahoo, Tiingo-era, WIKI, recovered delisted sources, as documented in SMALL_CAP_EDGE_RESEARCH.md).
- Fundamentals are SEC XBRL with filing-date availability (`avail`).

**Other sources:**
- SEC submissions: names, former-names history with dates, SIC, and first filing date. These come from the cached `entities.parquet`, with a live data.sec.gov connectivity check.
- Ken French: monthly 5 factors (2×3) and momentum, plus NYSE ME breakpoints.
- FRED (API key): DGS10, BAA10Y, USREC.
- Green-Jame fluency data, AQR BAB, and an LLM key will each be checked once. If unreachable or absent, the item is INSUFFICIENT or noted, and nothing is substituted.

## Splits and minimum detectable effect (MDE)

**Splits:**
- Design: 1995–2012 is requested. Because the panel starts in 2010, the effective design split is **2010-08 to 2012-12 (29 months)**, the earliest available.
- Confirmation: **2013-01 to 2024-06 (138 months)**, sealed and opened once.

**Ex-ante MDE at 80% power**, assuming a decile long-short volatility of 10%/yr (2.8·σ/√years):

| Sample | MDE |
|---|---|
| Design | ≈18%/yr |
| Confirmation | ≈8.3%/yr |
| Pooled | ≈7.5%/yr |

So the study can detect only large effects. The 2%/yr threshold is below the MDE, so most nulls will be uninformative. This is accepted in advance and will be stated in the report. The diagnostics specified for 1995–2007 and for excluding 1998–2002 cannot be run.

## Universe and portfolio rules

**Universe:**
- Russell 3000 members at month-end m whose market cap is above the NYSE 20th-percentile breakpoint (Ken French) for month m.
- Common stocks only; the panel's own filters are kept.

**Timing:**
- Signals use information available at month-end m: names at date m, filings with avail ≤ m, and SIC as recorded.
- Returns are for month m+1, a one-month implementation lag.

**Costs:**
- Per side: 20 bps for small caps (below the NYSE median ME), 10 bps otherwise.
- The cost is charged on |Δweight| for each name, each month.
- Results are reported gross and net. **Equal weight is primary**; value weight is also reported for T1a.

## Boringness score (1 = most exciting, 10 = most boring)

Each component is converted to a cross-sectional percentile rank at each month (average rank for ties) and then to deciles via ceil(pct·10). The composite is the equal-weight mean of the three component deciles, re-ranked to deciles.

**A. Industry.** The SIC code maps to a 1–5 rating via `sic_boringness.csv`; unmapped codes get 3.

**B. Name.** Uses the point-in-time name: the SEC former-names entry whose date range covers m, otherwise the current name. Tokens are lowercase words.

name score =
- \+ #boring tokens (`boring_tokens` ∪ `states`)
- − #exciting tokens (exact tokens, prefixes, substrings)
- − 1 if unpronounceable: the first word has no vowel (a, e, i, o, u, y) or contains a run of ≥4 consonants
- − 1 if long: more than 20 characters after removing the legal suffixes

Green-Jame fluency data is used only if a free download exists; otherwise this rule stands.

**C. Age.** Years from the first EDGAR filing (`per_first`) to m. EDGAR starts in 1993–96, so age is top-coded at roughly 15–30 years in this sample. This caveat is accepted.

## Trials (12 sub-trials, one ledger, Bonferroni α = 0.05/12)

LS means long boring deciles 8–10 minus short exciting deciles 1–3, equal weight, net of costs. Every series is monthly.

| ID | Test |
|---|---|
| B1-T1a | Composite LS. Value-weighted also reported. |
| B1-T1b | Long-only deciles 8–10 minus the equal-weight universe (the long leg's costs only) |
| B1-T2a / T2b / T2c | Single sorts: industry A / name B / age C, each as an LS of the component's percentile >0.7 vs ≤0.3 |
| B1-T3a | FF5 + momentum alpha of the T1a net LS series, with CAPM and FF3 alphas and loadings also reported. It shares a series with T1a and is logged because it was requested. |
| B1-T3b | Fama-MacBeth (monthly cross-sectional OLS) |
| B1-T4a | Boringness × value 3×3 sort |
| B1-T4b | Boringness × profitability 3×3 sort |
| B1-T5 | Boringness × macro regime |
| B1-T6 | Banks case study |
| B1-T7 | LLM boringness score vs the rule-based score |

**T3b (Fama-MacBeth) details:**
- Regression: return(m+1) on the composite z-score with controls log ME, B/M, GP/A, asset growth, momentum 12-1 and 3-month volatility. Controls are winsorized at 1/99 percent each month.
- Effect = coefficient × (mean z of deciles 8–10 − mean z of deciles 1–3), annualized. This is gross, with no cost.

**T4a / T4b (3×3 sorts):**
- Independent terciles: boringness × B/M (T4a) and boringness × GP/A (T4b).
- The series is the average, across the three B/M (or GP/A) terciles, of the boring-tercile minus exciting-tercile net LS. Each cell is reported.

**T5 (macro regimes on the T1a net LS):**
- (i) DGS10 6-month change > 0 vs ≤ 0, measured at m;
- (ii) BAA10Y at m above vs below its trailing 120-month median;
- (iii) NBER recession (USREC) vs expansion, in month m+1.

A regime state needs ≥12 months in each split, otherwise it is INSUFFICIENT. The 2020 recession is only 2 months, so (iii) is expected to be INSUFFICIENT. The trial is VALIDATED only if some state meets all the VALIDATED criteria at α = 0.05/(12·6).

**T6 (banks case study):**
- Sample: SIC 6021/6022/6035/6036 in the Russell 3000 with **no** NYSE-20th screen, limited to the bottom half of bank ME each month.
- Plain = name score ≥ 1 with no penalty; fancy = name score ≤ 0.
- Statistics: the net LS (plain − fancy) and the Fama-MacBeth coefficient on the plain dummy, with controls log ME, B/M, ROA and equity/assets.
- A month needs ≥30 firms per leg. The trial is INSUFFICIENT if fewer than 24 qualifying months remain in either split.

**T7:** LLM scoring (anonymized, temperature 0, three runs averaged) only if the environment holds an LLM API key of its own. Otherwise INSUFFICIENT. The session's model credentials are never used.

**Minimum sample:** ≥24 months per split, and ≥30 stocks per leg per month (months failing that are dropped).

## Evaluation (fixed)

| Grade | Requirements |
|---|---|
| VALIDATED | Net LS mean > 0 in both design and confirmation; pooled net mean > 0; pooled FF5 + momentum alpha of the net series has Newey-West (12 lags) p < 0.05/12; pooled net alpha ≥ 2%/yr |
| PROMISING | Same sign and positive net, but fails Bonferroni or the size threshold. Forward test only. |
| REJECTED | Sign flips, or net negative |
| INSUFFICIENT | Below the minimum sample, or data unreachable |

**T3b** uses its coefficient-implied effect in place of the alpha (gross, NW12).

**Reported per trial and split:**
- effect and 95% CI;
- t-statistic;
- net return and alpha;
- raw and Bonferroni p;
- deflated Sharpe (N = number of runnable trials);
- the tier.

A null is informative only if the CI excludes net alpha above 2%/yr.

## Required diagnostics (not trials)

- Mean monthly Spearman correlation of boringness with log ME, B/M, GP/A, −vol3 (low-vol), plus the industry R² (sic2 dummies).
- A sector-neutral T1a, ranking within sic2.
- Subperiods 2010–2012 and 2013+. The 1995–2007 and 2008–09 periods are not available.
- The dot-com exclusion is not applicable, because the sample starts in 2010.
- Share of the T1a effect from banks (60xx) and utilities (49xx): T1a re-run excluding them.
