# v5_search: pre-registration (written and committed before any new computation)

Research only. Frozen v4 (`claude/forward_test/research-v4/`), its scheduled task and every production file stay untouched.
The output is at most one **v5 candidate spec**, which can only be promoted by a live forward test. Nothing here is VALIDATED.

## 1. Frozen v4, exact definition (from `compass/hist/candidate.py`, `research-v4/spec.json`)

- **Universe:** S&P 500 point-in-time members (Johnbrick sp500-data intervals → `P_jb`) that have a Fama-French-12 industry from SEC SIC (`mask = uni & ind.notna()`). Monthly month-end dates.
- **Features:** every raw feature is converted to an industry-relative percentile rank within FF12 and centred to [−0.5, 0.5]. Industries with <6 valid names are missing (`interact.ind_rank`).
- **Rules half (v3):** the equal-weight mean of the available ranks of
  `d_accruals, accruals, fcf_conv, issuance, sh_yield, gpa, cheap_x_capex_cut, fcf_x_accrual_gain, mom_12_1`.
  - It needs ≥4 components.
  - `cheap_x_capex_cut = ind_rank(bm.clip(0)·capex_growth)` and `fcf_x_accrual_gain = ind_rank(fcfy.clip(0)·d_accruals)`.
  - `mom_12_1` is masked in bear states, defined as the equal-weight universe 24-month return < 0.
- **ML half (v4):** LightGBM regression.
  - Parameters: lr 0.03, max_depth 2, num_leaves 4, min_data_in_leaf 500, bagging 0.7 every 1, feature_fraction 0.7, λ2 5, seed 1, 300 rounds.
  - Monotone +1 on the 8 rule components (not mom); `mom_12_1, mom_6_1, hi52` are hidden in bear states.
  - Inputs: the 33 `spec.json` ml_features (32 industry ranks with ≥30% median coverage from 2011-07, plus size = mcap percentile − 0.5).
  - Label: 3-month forward return, industry-relative, percentile-ranked − 0.5.
  - Walk-forward: yearly refit on 1 Jan; training rows from 2011-07 to the refit date − (h+1) months; ≥20,000 rows required.
- **Blend:** the mean of the rules cross-sectional percentile and the ML percentile; the rules percentile alone where ML is missing.
- **Lists:** BUY = top quintile of the blend, SELL = bottom quintile. Equal weight, rebalanced monthly. No buffer and no caps.
- **Costs:** 10 bps and 25 bps one-way × turnover, reported as separate scenarios. The credit overlay is optional and not part of core v4.
- **Benchmark:** S&P 500 TR (^SP500TR) and the equal-weight member average.

**Comparator on pre-2016 data, `v4*`:** exactly the definition above, with the ML half walk-forward on the selection period itself.
- Under v4's own rule, ML exists only once ≥20,000 training rows are available, which is from about 2014; before that the blend is the rules half alone.
- The frozen `gbm.txt` is trained on labels through 2026-07, so it would be in-sample before 2016. It is never applied to selection data.

## 2. Data map: selection vs report

| Set | Universe | Period | Features | Role |
|---|---|---|---|---|
| **S1** | S&P 500 PIT (P_jb) | 2010-07..2015-12 (66 m) | full v4 set (gpa and Δ-features from 2011) | primary selection (S, M, P, R, C blocks) |
| **S2** | S&P 500 PIT (`long_panel_1995`) | 1996-01..2015-12 (240 m) | price/volume only: mom_12_1, mom_6_1, rev_1, lowvol (12 m daily sd), hi52, size; raw cross-sectional ranks (no FF12 for pre-2009 labels) | selection for price-only elements and the R block; pre-2010 era |
| **U2** | Russell 3000 PIT ex-S&P 500 (`sc2/features.parquet`) | 2010-07..2024-06 (168 m) | analog features: accr, issue, buyback (payout), gpa, mom12_1 (bear-masked), bm, ep, roa, ag, rev1, vol3, fscore, ins3/nbuy (insider) | second universe: replication, and ML-vs-rules on adequate length |
| **C** | S&P 500 PIT (P_jb) | 2016-01..2026-11 | full v4 | **CONTAMINATED**: one-time report on the frozen candidate only; also the diagnosis of live-era losses; never used for selection |

**Notes on the data:**
- U2 was used in smallcap_edge_v1 and boring_v1 but never for v4. Its feature analogs differ from v4.
- **U2 v4-proxy:** rules = the mean FF12-relative rank of [accr(−), issue(−), buyback(+), gpa(+), mom12_1(+, bear-masked)]. This uses the 5 of the 9 v4 components that have U2 analogs; d_accruals, fcf_conv and the two interactions have none.
- A v5 element that cannot be computed on U2 cannot satisfy "replicates in the second universe", so it cannot be promoted.

**Length:**
- Any evaluation with <60 months is INSUFFICIENT.
- S1 ML has about 24–36 walk-forward test months under a 12-month purge, so it is INSUFFICIENT by construction. ML-vs-rules is therefore judged on U2 (walk-forward test from about 2012-08, ≥140 months), with S1 shown for information only.

**Forward return:** next-month total return including delisting returns (`study.forward_returns`; U2 `fwd`). Rebalance at month end t; returns over t→t+1.

## 3. Goal ordering and metrics

**Prediction first.** On each set:
- mean monthly Spearman rank IC versus the 1-month industry-relative return (also 3 m);
- the Q5−Q1 equal-weight spread;
- **BUY−SELL spread**, the annualised mean of top-minus-bottom list returns.

**Then portfolio:**
- net long-only BUY Sharpe (excess of T-bill), net return versus S&P TR, maxDD, Calmar and turnover.
- Costs use the size-tiered model: 10 bps for the top mcap tercile, 15 bps for the middle and 25 bps for the bottom, one-way.

Changes that only cut costs or drawdown (P, R and C blocks with an unchanged signal) are reported in a separate "portfolio/risk" table and are **not** called better prediction.

## 4. Frozen search space (all configurations logged in `trials.csv`; nothing added after results)

Each configuration changes one block relative to `v4*` unless it is in block X. The total is 222 configurations, under the 400 budget.

**S, signal construction (rules half; the ML half is unchanged): 69 configurations**
- **S-grid, 54 = 3×3×2×3:**
  - transform ∈ {rank (v4), z-score winsorised ±3σ, z-score winsorised at 1/99 pct};
  - neutralisation ∈ {FF12 industry (v4), raw, FF12 + size-tercile};
  - orthogonalise to FF5+UMD characteristics ∈ {no, yes}. "Yes" is a monthly cross-sectional OLS residual of the composite on log mcap, bm, roa, asset_growth and mom_12_1;
  - component weighting ∈ {equal (v4), inverse-variance of the trailing-36 m component IC, trailing-36 m mean-IC weights floored at 0}.
- **Drop-one, 9:** v4 rules minus each component.
- **Add-family, 6** (one OSAP-standard definition each, added to the v4 rules at equal weight):
  - quality = roa;
  - earnings-revision proxy = earn_mom (the XBRL year-over-year quarterly EPS change scaled by price);
  - short-term reversal = −rev_1;
  - low volatility = lowvol;
  - insider cluster buys (≥2 distinct insider open-market buys in 3 m; **U2 only, DATA-BLOCKED on S1**);
  - all available families together.
  - Accruals, 12-1 momentum and buyback yield are already v4 components.

**M, model: 40 configurations (20 on U2 plus the same 20 on S1, which is INSUFFICIENT)**
- **Ridge:** α ∈ {1, 10, 100} × label ∈ {1 m, 3 m} = 6.
- **One regularised GBM:** LightGBM with depth 3, num_leaves 6, min_leaf 1000, lr 0.02, 500 rounds, λ2 10, feature_fraction 0.6, monotone as v4; label ∈ {1 m, 3 m}; plus the v4-architecture GBM with label ∈ {1 m, 3 m} = 4.
- Each model is evaluated stand-alone and blended 50/50 with the rules percentile, giving 20.
- **Walk-forward:** expanding window, annual retrain, 12-month purge between the training labels' end and the test start.
- Inputs: S1 uses the v4 ml_features; U2 uses the U2 analog features plus size.

**P, portfolio (signal = v4*): 92 configurations**
- weighting ∈ {equal, inverse 12 m vol, rank-weighted} × list threshold ∈ {10, 20, 30%} × buffer ∈ {0, 10, 20, 30, 40%} × rebalance ∈ {monthly, quarterly} = 90.
- Plus 2 configurations: EW 20% with a single-name cap of 2×EW, and EW 20% with an FF12 sector cap of 30%.
- A buffer of b% means a held name stays while its rank is within the threshold + b% band; entries still need the threshold.

**R, risk (applied to v4* BUY net returns; evaluated on S1 and on the S2 price-composite BUY portfolio): 8 configurations**
- Volatility target of 15% annualised with lookback ∈ {3, 6, 12 m}, exposure capped at 1.0 (3).
- Drawdown rule: exposure 50% after a drawdown worse than −15% from peak, back to 100% when the drawdown recovers above −5% (1).
- Breadth filter: exposure 50% when fewer than 40% of the universe trade above their 10-month average (1).
- Correlation filter: exposure 50% when the average pairwise 63-day correlation is in the top quintile of its trailing 60 months (1).
- Credit-spread overlay (BAA10Y, 36 m z-score), continuous exposure = 1 − clip(z, 0, 2)/4, and binary 50% when z > 1 (2).
- The flat-curve and 10-month trend overlays are excluded (prior evidence: a near-permanent tilt, and sold near lows).

**C, costs (signal v4*, size-tiered costs): 3 configurations**
- Monthly one-way turnover budget of 20% or 10%, filled in order of score improvement (2).
- Trade only if expected gain > cost: the expected gain is the trailing-36 m decile-mapped next-month return difference between the candidate and the held name (1).

**X, mechanical combinations: 10 configurations**
- Best S + best M (if it beats rules on U2) + best P + best R + best C. The "best" in each block is the highest S1 mean IC for S and M, and the highest S1 net Sharpe for P, R and C.
- They are added cumulatively (5), then each element is removed from the full combination (5, the ablation).

**Placebo (not counted in the budget): 400 configurations.** v4* rules plus one persistent pure-noise component (cross-sectional N(0,1), monthly AR(1) ρ = 0.95, ranked within FF12) at equal weight. The P/R/C choice is drawn uniformly from the grids above. The placebo distribution is the ΔIC, Δspread and ΔSharpe versus v4*.

## 5. Controls

- **Walk-forward only.** Trailing-IC weights use only information through t−1, and ML uses the 12-month purge. Blocked CV across eras (S2: 1996–2002, 2003–2009, 2010–2015) and across universes (S1 ↔ U2).
- **Deflated Sharpe ratio** (Bailey and López de Prado) on the candidate's BUY−SELL series, with N = all 222 configurations plus the variance of their Sharpe ratios.
- **PBO** via CSCV, with 16 blocks over S1 months and all configurations' BUY−SELL series.
- **Placebo:** each candidate Δ must exceed the placebo 95th percentile.
- **Plateau:** every one-step grid neighbour keeps ≥50% of the candidate's ΔIC with the same sign.
- **Stability:** ΔIC > 0 in at least 2 of 3 eras: pre-2010 (S2; price elements only), 2010–15 (S1), and 2016–26 (C, a non-selection check only). It must also hold in U2.
- **Crisis sensitivity:** results excluding 2000–02, 2008–09 and 2020 (where covered).
- **Ablation:** every element of a combination must add positively (ΔIC ≥ 0 and Δnet Sharpe ≥ 0 when removed in turn).
- **Paired bootstrap versus v4*:** moving-block length 6 months, 5,000 draws. 95% CIs reported separately for ΔIC, ΔSharpe, ΔmaxDD, ΔCalmar and ΔBUY−SELL; they are never combined into one score.

**Ex-ante MDE.** S1 has 66 months. With a paired monthly ΔIC sd of σ, MDE(80% power, 5% two-sided) ≈ 2.8σ/√66 ≈ 0.35σ. The realised σ and the resulting MDE are reported in the diagnosis, before candidates are judged.

## 6. Mechanisms (one sentence each, written before results)

- **Neutralisation and size:** v4's industry ranks still carry an unintended size tilt, and removing it should reduce noise, not alpha.
- **z-score and winsorising:** keeping magnitudes in the extremes should help if mispricing is concentrated in extreme accruals and issuance.
- **Orthogonalisation:** stripping time-varying FF5+UMD premia should leave the more stable firm-specific mispricing component.
- **IC weighting:** component efficacy is persistent enough that trailing IC predicts next-period IC.
- **Quality and ROA:** profitable firms are under-priced relative to their cash-flow persistence (Novy-Marx).
- **Earnings revision:** investors underreact to fundamental news (post-earnings drift).
- **Short-term reversal:** returns to liquidity provision for one-month losers.
- **Low volatility:** leverage-constrained investors bid up high-beta stocks (BAB).
- **Insider buying:** insiders trade on private information.
- **ML:** non-linear and conditional interactions among the accounting signals that a linear average misses.
- **Buffer:** most turnover near the thresholds is rank noise, so holding names longer cuts costs at little signal loss.
- **Volatility target:** volatility clusters while expected returns do not scale with it.
- **Drawdown rule:** drawdowns in factor portfolios persist over short horizons (momentum crashes).
- **Breadth, correlation and credit:** fundamental signals fail when the market trades as one factor under stress.
- **Cost rules:** trading only when expected gain exceeds cost removes churn whose expected value is negative.

## 7. Promotion rule (frozen)

**FORWARD-TEST CANDIDATE** only if all of the following hold on the selection data:
1. On S1, the ΔIC and ΔBUY−SELL spread versus v4* have paired-bootstrap 95% CIs that exclude 0 (positive).
2. The net Sharpe point estimate is ≥ v4*'s and maxDD is not worse.
3. Δ exceeds the placebo 95th percentile.
4. DSR > 0.5.
5. It replicates on U2: ΔIC > 0 and ΔBUY−SELL > 0, each with a one-sided bootstrap p < 0.05.
6. Price-only elements must also hold on S2.

Otherwise the result is "no robust improvement". The C period is reported once for the frozen candidate, labelled **contaminated**.

## 8. Outputs

The deliverables are:
1. diagnosis tables;
2. the funnel;
3. the best 3 versus v4*, with CIs;
4. the ablation;
5. ML versus rules;
6. caveats;
7. a forward-test plan.

Files: `trials.csv` (all configurations), `results/*.csv` and `REPORT.md` (≤2,000 words). Scripts go in `scripts/`. No raw data is committed.
