# v5_engine: data audit, T3 edge attribution, and improvement search

Pre-registration: PREREG.md (b6f9f61), plus an arithmetic erratum committed before results (71 configurations, not 73).

Status: research only. Frozen v4, its scheduled tasks and production code are untouched. Nothing is deployed.

Cumulative trials: **1,881**. That is the 1,610 baseline, plus 71 configurations, plus 200 placebo runs.

## Bottom line

1. **Data audit**
   - Raw EDGAR market caps were badly wrong before repair: yearly correlation of the cap-weighted reconstruction with the S&P 500 fell as low as 0.45 (2012). After repair it is at least 0.992 in every year from 2010 to 2026.
   - Repairing the v4 inputs (value ratios and size) changes no conclusion. Rules-score Sharpe moves from 1.12 to 1.14 in 2010-15 and from 0.765 to 0.772 in 2016-26.
   - The Russell panel's market caps cannot be repaired with this rule. So the second universe (U2L, the Russell large caps outside the S&P) is **INSUFFICIENT**.
2. **Where T3's edge came from (2010-15)**
   - T3's +3.0%/yr active return was almost all stock selection within sectors (+2.9%), driven by its overweights.
   - Ten names produced 93% of it.
   - In 2016-26 the active return decays to +0.9%/yr. The decay estimate is −2.1%/yr, CI [−7.1, +1.8].
   - In that later period T3 underweighted mega-cap winners: momentum loading −0.18, and the top-50 names cost −0.8%/yr.
3. **Search results**
   - 71 configurations were tried. 12 meet the user's PAPER-TRACK rule; only **4 improve Sharpe in both eras**:
     - adding ROA to the rules;
     - scaling active weights by each sector's trailing IC;
     - orthogonalising the score to size, value and momentum;
     - loss harvesting.
   - None of the 2016-26 confidence intervals excludes zero, and the gains there are small (+0.01 to +0.03 Sharpe).
   - Benchmark-relative tilts, tracking-error budgets, volatility/yield-curve/dispersion conditioning, risk overlays and the cross-universe ML models did not help.
4. **Conclusion:** T3 is close to the limit of these inputs.
5. **Proposed next step:** one v5 paper line, T3 + ROA (spec_v5.json), alongside T3, frozen v4 and the S&P 500 from the 2026-12-31 rebalance. This is proposed only; no scheduled task has been created.

## 1. Data audit (Phase 1, zero trials)

**EDGAR item scan.** A flag is a jump of more than 10× the item's own trailing-12-month median, or an impossible cross-ratio.

| Field | Name-months | Jump rate | Jumps pre-2016 / 2016+ | Cross-ratio flags | Read |
|---|---|---|---|---|---|
| shares_outstanding | 142,984 | 0.45% | 336 / 307 | 164 caps > $1T before 2018 | **Unit/scale errors (main defect)**; repaired |
| net_income | 141,869 | 1.46% | 505 / 1,568 | 23 (abs NI > 2× assets) | Mostly sign changes or near-zero bases; ranks are robust |
| equity | 147,231 | 0.34% | 154 / 349 | 0 | Small denominators; ranks are robust |
| ocf | 141,505 | 0.53% | 198 / 557 | 12 | Same |
| liabilities | 102,695 | 0.08% | 30 / 54 | 160 (> 3× assets) | Mostly financials/REITs, not unit errors |
| revenue / capex / assets / gross profit | 60–147k | 0.04–0.13% | small | 9 / 12 / – / – | Clean |
| deposits / premiums | 9k / 7k | 0.1% | small | – | Clean |

**Market-cap repair**
- 646 share spikes and 894 turnover outliers were repaired: 1.46% of S&P name-months.
- Tracking of the cap-weighted reconstruction against the S&P 500 total return, raw vs repaired:
  - Raw yearly correlation: 0.45–0.996.
  - Repaired yearly correlation: 0.992–1.000.
  - Repaired yearly return gap: at most 2.7 points (2025), and below 1.5 points in every other year.
- The table is in results/tracking_by_year.csv.

**Point-in-time (c):** shares are checked against the median of the *prior* 12 months, turnover uses dollar volume through t and the cross-section at t, and EDGAR values enter only after filing (`sec.pit`: filed < as-of).

**Prices and delistings (d):** 130 one-day reversing spikes in 3.25M daily observations (141 in 6.36M for the 1995 panel), ≤ 0.004%. There are 864 universe exits but 200 delisting records; the rest are index deletions that keep trading.

**1996-2009 (e):** with no shares, caps were proxied by 12-month dollar volume. Correlation/TE: 1996-2002 0.93 / 12%, 2003-09 0.98 / 5%, 2010-15 control 0.987 / 2.9% (repaired caps: 1.0%). Too noisy, so **pre-2010 cap-weighted tests are INSUFFICIENT**.

**Affected studies (b)**

| Study / input | Uses EDGAR cap or shares | Re-run with repaired caps | Conclusion changed? |
|---|---|---|---|
| v4 value ratios (ey, sy, fcfy, bm, sh_yield) and interactions | yes | 5–6% of decile assignments change. Rules IC: 2010-15 0.0245 → 0.0246, 2016-26 0.0173 → 0.0174 | **No.** Frozen v4 is not changed |
| v4 size feature (ML input) | yes | 14.7% of size-tercile assignments change | No, ML is frozen. A v5 input uses repaired caps |
| Cost tiers (10/15/25 bp by cap) | yes | v4 2016-26 Sharpe 0.7638 → 0.7643 | No |
| retail_v1 cap-weighting | yes | already repaired | Already corrected (raw caps broke T0–T3) |
| timing_v1 SCOREBOARD cap rows | yes | superseded by retail_v1 | Already flagged |
| smallcap_edge, boring_v1, v5_search U2 (Russell) | yes (size buckets, liquidity filter) | Same rule: 1.1% of size terciles and 1.1% of bottom-20% filter flags change. Max cap after repair is still absurd (shares unit errors remain) | Not re-run. All were null; a 1% reassignment cannot create an edge. **Russell caps are unreliable for cap-weighting** |
| boring_v2 (S&P 1996-2009) | KF/price only | – | Not affected |
| patterns_v1 leg cap | no ledger entry or script found in the repo | – | Cannot be verified |

**Second-universe gate:** the 400 largest non-S&P Russell names vs MDY (S&P 400 ETF), 2010-24: correlation 0.44 with repaired caps (CAGR 4.1% vs 9.9%), 0.49 with dollar-volume weights. The equal-weight panel tracks (0.95), so the caps are at fault. **U2L is INSUFFICIENT**; stability rests on the two S&P eras.

## 2. Attribution of T3's edge (Phase 2)

Costs are 3 bp. Brinson attribution uses FF12 sectors. The factor model is FF5 + UMD + BAB with HAC standard errors.

| | 2010-15 (S1) | 2016-26 (C) |
|---|---|---|
| CAGR / Sharpe / maxDD | 16.5% / 1.30 / −15.3% | 16.9% / 0.96 / −23.1% |
| Active vs cap-weighted universe / TE / IR | +3.0% / 3.4% / 0.87 | +0.9% / 6.1% / 0.15 |
| vs S&P 500 TR | +2.9% | +1.6% |
| Brinson selection / allocation | **+2.9%** / +0.2% | +0.5% / +0.5% |
| Overweights / underweights | +2.5% / +0.5% | +1.0% / −0.0% |
| Mega caps (top 50) / rest | +1.9% / +1.1% | **−0.8%** / +1.8% |
| Share of active return from top 10 contributors | 93% | 218% (the other names net negative) |
| Active share / quarterly hit rate | 0.82 / 73% | 0.82 / 43% |
| Factor alpha (t) / R² | 5.2% (3.4) / 0.14 | 1.9% (1.2) / 0.40 |
| Notable loadings | SMB +0.17, RMW +0.13, CMA −0.10 | **UMD −0.18**, CMA +0.24, Mkt −0.12 |
| Rolling 36-month IR, min–max | 0.76 – 1.71 | −1.27 – 1.01 |
| Turnover / after-tax CAGR | 8.6%/month / 13.7% | 8.2%/month / 14.6% |

**IR by year**
- S1: 2010 −1.2, 2011 2.7, 2012 0.5, 2013 1.7, 2014 1.2, 2015 0.0.
- C: 2016 0.0, 2017 0.2, 2018 −0.3, 2019 −2.1, 2020 −0.4, 2021 0.3, 2022 1.9, 2023 −2.1, 2024 −0.5, 2025 0.2, 2026 1.3.

**Decay:** active return goes from +3.0% to +0.9%. The difference is −2.1%/yr, with a 95% block-bootstrap CI of [−7.1%, +1.8%].

**Reading:** T3 is a concentrated stock-selection edge (factor R² 0.14 in 2010-15), not a sector or size bet. In 2016-26 it is anti-momentum: it loses in mega-cap growth years (2019 and 2023, IR −2.1) and wins in value years (2022, +1.9). Its Sharpe edge over v4 equal-weight there (0.96 vs 0.81) comes mostly from lower turnover and a smaller drawdown, not alpha.

## 3. Funnel

| Stage | Count | Note |
|---|---|---|
| Configurations run (A 20, B 18, C 10, D 4, E 15, F 4) | 71 | Cap reached. No stop rule triggered: every batch had ≥ 1 candidate |
| Above the 95th percentile of placebo active return (S1) | 54 | Placebo is **uninformative**: a noise score in T3's construction loses at least 1.5%/yr versus T3 at its 95th percentile, so anything near T3 "passes" |
| Meet the user's PAPER-TRACK rule | 12 | A target is up in both eras, S1 Sharpe is not lower, S1 maxDD ≤ 3 points worse |
| Plateau test | n/a for all 12 | None of the candidates sits in a gridded family. The gridded families (A tilts, TE budgets, E buffers) produced no candidate except 130/30 |
| **Sharpe up in both eras** (stricter, as reported) | 4 (+1 trivial) | add ROA, sector-IC scaling, orthogonalisation, loss harvesting (drop fcf_conv: +0.009 / +0.002) |
| C-era CI excludes zero | 0 | |
| WATCHLIST | 5 | 130/30 sector-neutral, drop cheap_x_capex_cut, drop sh_yield, 10% buffer semiannual, cost-aware |

- PBO across the 71 configurations is 0.20.
- DSR on active return, with cumulative N = 1,881: add ROA 0.96, orthogonalisation 0.76, sector-IC 0.65, loss harvesting 0.58. S1 is contaminated-selection data, so treat these as information only.
- Several of the 12 PAPER-TRACK rows are artefacts of the rule:
  - "drop gpa", "raw ranks", "drop issuance" and "add lowvol" improve S1 strongly but *lower* C Sharpe (−0.03 to −0.07). They qualify only through small maxDD or spread gains.
  - "130/30" adds +0.17 Sharpe in S1 but −0.03 in C.

## 4. Best candidates vs T3 and v4

Costs are 3 bp. Paired block-bootstrap CIs vs T3 (block 6, 5,000 draws). After-tax uses 24% short-term and 15% long-term rates, FIFO by name, with losses carried forward. The IRA case equals the pre-tax CAGR.

| Config | Era | ΔActive vs T3 [CI] | ΔSharpe [CI] | ΔmaxDD [CI] | CAGR | After-tax | Sharpe | maxDD | Calmar | Active / IR / TE | B−S spread | Turnover/mo | Active / Sharpe at 10 bp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **T3 + ROA** | S1 | +2.8 [+0.7,+5.0] | +0.23 [−0.02,+0.43] | +4.4 [+0.7,+7.9] | 19.5% | 16.5% | 1.53 | −11.0% | 1.78 | 5.8 / 1.61 / 3.6 | 4.3% | 7.1% | 5.6 / 1.52 |
| | C | +0.2 [−2.8,+3.2] | +0.02 [−0.19,+0.19] | +3.4 [−3.5,+7.0] | 17.1% | 14.8% | 0.98 | −19.7% | 0.87 | 1.1 / 0.20 / 5.7 | 3.4% | 8.1% | 1.0 / 0.97 |
| **Sector-IC scaling** | S1 | +1.5 [−0.4,+3.8] | +0.20 [−0.08,+0.46] | +5.2 [0.0,+8.8] | 18.3% | 14.9% | 1.50 | −10.1% | 1.80 | 4.5 / 1.02 / 4.4 | 3.7% | 13.2% | 4.2 / 1.48 |
| | C | +0.1 [−1.2,+1.9] | +0.03 [−0.05,+0.14] | +1.8 [−1.3,+4.0] | 17.1% | 14.6% | 0.99 | −21.3% | 0.80 | 1.0 / 0.21 / 4.9 | 4.2% | 10.9% | 0.9 / 0.98 |
| **Orthogonalised score** | S1 | +1.2 [−1.0,+3.5] | +0.11 [−0.19,+0.30] | +4.0 [−1.6,+6.8] | 17.9% | 14.8% | 1.41 | −11.4% | 1.57 | 4.2 / 1.18 / 3.6 | 3.6% | 8.5% | 4.1 / 1.40 |
| | C | +0.3 [−1.8,+2.0] | +0.02 [−0.15,+0.13] | +1.9 [−4.7,+3.9] | 17.2% | 14.8% | 0.98 | −21.2% | 0.81 | 1.3 / 0.22 / 5.8 | 4.2% | 8.4% | 1.1 / 0.97 |
| Loss harvesting (tax overlay) | S1 | +0.3 [−0.4,+1.0] | +0.03 [−0.03,+0.12] | 0.0 | 16.9% | 14.3% (+0.6) | 1.33 | −15.4% | 1.10 | 3.3 / 0.95 / 3.5 | – | 9.0% | 3.2 / 1.32 |
| | C | +0.4 [−1.3,+2.8] | +0.01 [−0.10,+0.13] | +1.1 [−1.4,+2.6] | 17.3% | 15.2% (+0.6) | 0.98 | −22.0% | 0.79 | 1.4 / 0.23 / 6.1 | – | 9.1% | 1.2 / 0.97 |
| T3 (reference) | S1 / C | – | – | – | 16.5 / 16.9% | 13.7 / 14.6% | 1.30 / 0.96 | −15.3 / −23.1% | 1.07 / 0.73 | 3.0 / 0.87 / 3.4 · 0.9 / 0.15 / 6.1 | 3.7 / 4.2% | 8.6 / 8.2% | 2.8 / 1.29 · 0.8 / 0.95 |
| Frozen v4, equal-weight, monthly | S1 / C | | | | 15.7 / 15.3% | 12.3 / 12.6% | 1.17 / 0.81 | −19.0 / −27.0% | | | | 20 / 24% | |

**Mechanisms (written before testing)**
- **ROA:** profitability adds a quality cushion. Consistent with that, the gain shows up as a smaller maxDD in both eras (+4.4 and +3.4 points).
- **Sector-IC scaling:** sectors where the signal has worked recently keep working. It is active 100% of the time as a continuous scale, but it raises turnover to 13%/month.
- **Orthogonalisation:** removing size, value and momentum exposure cleans the stock-selection part.
- **Loss harvesting:** pure tax timing. It adds about 0.6%/yr after tax in both eras.

**What did not work:** benchmark-relative tilts and TE budgets (Sharpe S1 1.06–1.20, C 0.91–0.98; tilting dilutes a concentrated edge); 130/30 (S1 +0.17, C −0.03); cross-universe ridge/GBM (S1 1.10–1.23, C 0.80–0.92; ML loses to the rules); buffers and frequency (T3's 20%-quarterly was already best on S1); tax-aware holding (−0.05 Sharpe).

## 5. Conditioning (block C; % of 2010-26 months where the condition changes the bet)

| Condition | Binary rule: S1 / C Sharpe, % of time active | Continuous rule: S1 / C Sharpe, % of time active | Interaction slope t (IC / active) |
|---|---|---|---|
| Signal dispersion | 1.23 / 0.97, 61% | 1.24 / 0.98, 91% | +0.6 / +0.9 |
| Market volatility (6-month) | 1.29 / 0.95, 34% | 1.29 / 0.95, 94% | −1.2 / +0.3 |
| Yield-curve slope (z) | 1.30 / 0.96, 40% | 1.28 / 0.95, 100% | −0.5 / **+1.8** |
| Earnings season | rebalance Feb/May/Aug/Nov: 1.27 / 0.97 | ×1.5 in filing months: 1.23 / 0.92, 33% | −1.2 / +0.3 |
| Sector IC | IC > 0 only: 1.32 / 0.93 | rank-scaled: **1.50 / 0.99**, 100% | – |
| T3 | 1.30 / 0.96 | | |

- None of the time-series conditions changes the IC.
- The yield-curve slope's link to active return (t = 1.8, more active return when the curve is steep) is the only hint. Its continuous rule did not convert that into Sharpe.
- No time condition is worth a paper line.
- Sector-IC scaling is a cross-sectional condition, not a timing one.

## 6. Caveats

- **Spent windows:** all S&P 1996-2026 is spent. Improvements were selected on S1 (where T3 itself was chosen) and only sign-checked on C (used in v4's design). No clean window exists, and the second universe failed its gate.
- **Survivorship:** PIT membership with delisting returns. A few missing delisting returns likely flatter long-only results slightly.
- **Costs and taxes:** flat 3/10 bp with no impact (fine at retail size); every candidate keeps its sign at 10 bp. Taxes use a simplified average-cost model with dividends untaxed; read after-tax figures as relative.
- **Short samples and multiple testing:** S1 is 66 months, so ±2% active cannot be resolved. With N = 1,881, T3 + ROA's DSR of 0.96 is selection-biased and its C check (+0.02 Sharpe) is weak.
- **Russell caps** are unusable for cap-weighting; earlier Russell size buckets (all null) carry about 1% misclassification.

## 7. Paper forward-test spec (proposed; no scheduled task created)

- **Lines** (all paper, $100k notional each, frozen code and specs):
  1. T3: cap-weighted v4 BUY list, quarterly, 20% buffer, repaired caps.
  2. Frozen v4 equal-weight BUY list, monthly (existing spec, unchanged).
  3. **v5-A = T3 + ROA** (claude/v5_engine/spec_v5.json).
  4. S&P 500 total return (benchmark).
- Loss harvesting is tracked as an after-tax shadow column on lines 1 and 3, not as a separate line.
- **Start:** the 2026-12-31 month-end. T3 and v5-A then rebalance at the Mar/Jun/Sep/Dec month-ends; v4 rebalances monthly.
- **Data:** the existing v4 monthly pipeline's scores; caps = price × EDGAR shares with the documented repair; fills at the next close, at 3 bp.
- **Scheduled task:** monthly, on the 2nd business day at 14:37 UTC, which avoids the 21:40, 01:10 and 12:20 UTC windows. It writes only to `claude/forward_test/capweight_v1/` (holdings, returns, counts and checksums; no prices). It is read-only against v4 and must not touch `trig_0147vi6qYrqHbXq9JkWgEBYZ` or `trig_01Wj9nbxMpJpMn6yQZwJC1L1`.
- **Evaluation:** no decisions before 36 months; per-line active return, IR, Sharpe, maxDD, after-tax return and turnover, plus paired CIs for T3 − v4, v5-A − T3 and T3 − S&P; drop v5-A if it trails T3 by more than 3%/yr after 24 months.

## Files

- **scripts/:**
  - audit.py: Phase 1.
  - v5eng.py: the separate v5 engine.
  - attr.py: Phase 2 and the U2L gate.
  - search.py: Phase 3.
  - cis.py: report-only CIs.
- **trials.csv:** 71 configurations × 2 eras.
- **results/:** audit.json, audit_items.csv, tracking_by_year.csv, attribution.json, u2l_dvol_gate.json, search_summary.json, s1_with_controls.csv, top3.csv, candidates_ci.csv.
- **spec_v5.json:** the frozen v5-A paper spec.
- No raw data is committed.
