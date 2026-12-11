# Macro Compass: research and innovation report

Branch `research-innovation`. This report covers four things:

- a critical review of the platform;
- 15 ranked improvements;
- what was built and what was deliberately not built;
- the evidence behind each decision.

"Free" here means licence-compatible and $0/month.

## 1. Where the current platform can mislead (found by running it on the real panel)

| Finding | Evidence | Consequence / fix |
|---|---|---|
| "GDP forecasts beat naive in 30/30" overstates the evidence | **0 of 30** countries significant against naive (Diebold-Mariano with the HLN correction, FDR 10%; samples of up to 25 years). The pooled sign test (30/30 with a loss ratio below 1) is strong, but countries' errors are correlated. | Counts replaced by formal tests on the Validation page. The ensemble stays: it is not *worse*, and the pooled evidence favours it. |
| CPI: the ensemble is selected in 23 economies without a significant edge; 4 are deteriorating (CHN, IDN, JPN, NOR); 6 have CUSUM alarms | governance run | Flagged for review. Selection by in-sample RMSE is the weak point. |
| Unemployment model is worse than naive (median loss ratio 1.39); 7 CUSUM alarms | governance run | Naive is already used where the model fails. Now monitored. |
| **Pooled recession model: all of its skill is in the first half of the sample** | Brier skill **+54%** before the median year, **−1%** after; reliability is good (0.005) | **Rejected by governance**: the base rate is now published and the model probability stays visible. Revised CLI and IMF data make even the first-half result optimistic. |
| Signal research: 11 candidates, none accepted | best net Sharpe 0.31; deflated-Sharpe probability **0.19** after 11 trials | All 11 are rejected and **locked**, so re-runs cannot quietly promote them. |
| The optimiser used the raw sample covariance from one year of daily data | about 10–40 holdings against about 250 observations: noisy correlations push min-variance into corners | Ledoit-Wolf shrinkage. Which estimator is used is decided by a walk-forward test. |
| Risk was reported as volatility only | volatility misses asymmetric losses and how holdings fall together on bad days | Expected shortfall and each holding's contribution to it. |
| Historical macro links were accepted on full-sample significance alone | a relationship can reverse in the latest five years and still be significant over the full sample | Rolling stability check; a link that has broken down keeps its prior. |
| Little incremental value | <ul><li>vulnerability score (arbitrary equal weights; untested)</li><li>scenario link assumptions (directional judgement)</li><li>news sentiment (already excluded from decisions)</li></ul> | Labelled. Not extended until they are validated (see 15). |

## 2. Ranked improvements

**Scoring:** expected decision value × data feasibility × testability; complexity counts against.

**Fields per item:**
- **Problem / why:** what it fixes and why that matters here.
- **Method.**
- **Data:** whether it is free and its coverage.
- **Complexity / compute.**
- **Bias risk:** overfitting or look-ahead.
- **Validation vs the current system.**
- **Benefit:** estimated, not promised.
- **Dependencies.**
- **Decision.**

### 1. Model governance, with a locked research registry — BUILT (`compass/model_governance.py`)

- **Problem / why:** models were judged by point estimates and counts, with no monitoring over time and nothing stopping a rejected idea from being re-tested until it "works" (garden of forking paths).
- **Method:**
  - Diebold-Mariano test with the HLN correction and a Student-t p-value; Benjamini-Hochberg false-discovery control across series.
  - Deterioration: a test on the recent window plus a Page CUSUM (k = 0.5, h = 4).
  - Calibration: Brier score with the Murphy decomposition (reliability, resolution, uncertainty).
  - Results split by regime.
  - Deflated Sharpe ratio (Bailey and López de Prado, 2014).
  - An append-only, hash-chained registry. A rejected hypothesis is locked until it passes on at least 36 months of data after its rejection; every variant counts as another trial in its family.
- **Data:** the platform's existing outputs.
- **Complexity / compute:** medium; seconds.
- **Bias risk:** none added; it *reduces* overfitting.
- **Validation:** unit tests with known distributions; the real-panel run above.
- **Benefit:** high. It changed two published conclusions on its first run.
- **Decision:** implemented.

### 2. Shrinkage covariance, with the estimator chosen out of sample — BUILT (`pf-core.mjs`)

- **Problem / why:** the sample covariance is noisy when there are many assets relative to observations, and minimum-variance weights magnify that noise.
- **Method:** Ledoit-Wolf (2004) shrinkage towards a scaled identity matrix.
  - A walk-forward test (252-day window, monthly holding period) compares the realised volatility of minimum variance using the sample estimate, minimum variance using shrinkage, HRP and equal weight.
  - The optimiser uses whichever estimate has the lower realised volatility.
- **Data:** your price history.
- **Complexity / compute:** low; under 1 second in the browser.
- **Bias risk:** low; the choice is itself made out of sample.
- **Validation:** a JS test shows shrinkage wins (and cuts turnover) when noise dominates. Turnover is reported.
- **Benefit:** medium-high for portfolios with more than about 10 holdings.
- **Decision:** implemented.

### 3. US growth-at-risk (Adrian, Boyarchenko and Giannone, 2019) — BUILT (`compass/growth_risk.py`)

- **Problem / why:** the platform forecast the *mean* of growth, while risk sits in the lower tail. Financial conditions move the lower quantiles far more than the median.
- **Method:**
  - Quantile regressions (fitted by IRLS) of average growth over the next four quarters on current growth and the NFCI, at 5/25/50/75/95%.
  - Quantile crossing removed by sorting (rearrangement).
- **Data:** ALFRED first-release GDP growth and the NFCI (FRED). Both free; NFCI from 1971.
- **Complexity / compute:** low.
- **Bias risk:**
  - Targets and growth are first releases.
  - Training uses rows q ≤ t−5 only (the target's publication lag), and a test checks it.
  - The NFCI is revised, which is a stated look-ahead risk.
- **Validation:** walk-forward pinball loss against the unconditional quantile; DM test on the 5% losses with HAC lag 3; how often actual growth falls below the forecast 5% quantile (should be about 5%).
- **Publication rule:** the quantile model is published only if it passes; otherwise the unconditional distribution is.
- **Benefit:** medium-high (tail-aware macro view, recession context).
- **Dependencies:** the PIT store (daily run).
- **Decision:** implemented. Its pass/fail result is unknown until the first live data run.

### 4. Expected shortfall and component ES — BUILT

- **Problem / why:** volatility treats gains and losses alike and misses how holdings co-move in crashes.
- **Method:** historical 97.5% one-day expected shortfall; the contributions −wᵢ·E[rᵢ | tail] sum to the total.
- **Data:** prices.
- **Complexity:** low.
- **Bias risk:** none. The sample is the last 3 years; the tail of 19 days is noisy, which is stated.
- **Validation:** unit test of the additivity.
- **Benefit:** medium. It shows which holdings drive losses in the tail.
- **Decision:** implemented (Optimise page).

### 5. Formal forecast comparison, replacing "beats naive" counts — BUILT (part of 1)

- **Method:** DM/HLN, BH correction and a pooled sign test, with the correlation caveat stated.
- **Benefit:** high for honesty, low for performance.
- **Decision:** implemented.

### 6. Calibration of probabilities and theses — BUILT (part of 1)

- **Problem / why:** probability models need reliability, not just skill. Thesis expected returns had no record of how they turned out.
- **Method:**
  - Murphy decomposition and a reliability table.
  - A monthly **thesis ledger** (expected base return and price), scored after 12 months: rank IC, bias, and error by confidence label.
- **Data:** forward-collected only. Needs about 20 theses that are 12 months old.
- **Benefit:** high over time. It is the prerequisite for item 13.
- **Decision:** implemented.

### 7. Stability of relationships in the transmission map — BUILT

- **Method:** rolling 60-month slopes; sign persistence; the latest window tested against the full sample (two standard errors). A breakdown keeps the prior assumption and widens the range.
- **Bias risk:** the 2-SE rule is a heuristic, not a formal break test. Bai-Perron would be more formal but is unnecessary at this level of precision.
- **Benefit:** medium (scenario results are less overconfident).
- **Decision:** implemented.

### 8. Term-premium decomposition — BUILT (data only)

- **Method:** 10-year yield = expected short-rate path + term premium, using the Kim-Wright model estimate published on FRED (THREEFYTP10).
  - The ACM estimates from the New York Fed are the alternative, but they need a separate file download.
- **Data:** free; daily from 1990.
- **Bias risk:** it is a revised MODEL OUTPUT and is labelled as such.
- **Validation:** none needed for display. As a signal, it is queued in "untested variables".
- **Benefit:** medium for interpretation.
- **Decision:** implemented (Cross-Asset rates).

### 9. Hierarchical risk parity (López de Prado, 2016) — BUILT (as a candidate)

- **Method:** single-linkage clustering, quasi-diagonal ordering, recursive bisection; no matrix inversion.
- **Validation:** inside the walk-forward estimator test. HRP is shown as an alternative and is never chosen automatically.
- **Benefit:** low-medium; the literature on whether it beats simple allocations is mixed.
- **Decision:** implemented as an option.

### 10. Credit-to-GDP gap early warning (Drehmann et al.; BIS) — RECOMMENDED NEXT

- **Problem / why:** the vulnerability score is untested equal weighting. The credit gap is the best-documented free early-warning indicator of banking crises.
- **Data:**
  - BIS credit-gap dataset: free, about 44 economies, quarterly from the 1960s to 1980s.
  - Crisis dates: Laeven and Valencia (2018), free.
- **Method:** AUROC (area under the ROC curve) for signalling a crisis 5 to 12 quarters ahead; thresholds of 2 and 10 percentage points (Basel III).
- **Bias risk:** the BIS one-sided HP filter is quasi-real-time, but the credit data are revised. Only around 20 crises in the sample.
- **Validation:** AUROC against the current vulnerability score, and against random scoring.
- **Benefit:** medium-high for the vulnerability dashboard.
- **Not built because:** the BIS series key and the crisis file can't be fetched or verified from this workspace. It needs one live check first (add it to the connectivity workflow).

### 11. Dynamic-factor nowcast of US GDP — RECOMMENDED AFTER THE PIT STORE MATURES

- **Method:** a mixed-frequency dynamic factor model on about 10 monthly ALFRED series, estimated with the Kalman filter and EM.
- **Data:** free. **ALFRED vintages allow a genuine real-time backtest.**
- **Complexity:** high; needs statsmodels (new dependency) or about 300 lines.
- **Compute:** minutes per month.
- **Bias risk:** moderate (choice of specification).
- **Validation:** real-time RMSE against an AR(1) model and the current CLI bridge at the nowcast horizon.
- **Benefit:** medium. US-only; it is not the platform's main decision point.

### 12. Forecast combination with trimming — LOW PRIORITY

- The ensemble is already an equal-weight combination; equal weights are hard to beat (the "forecast combination puzzle").
- **Test:** trimmed or inverse-MSE weights, using the governance DM test.
- **Benefit:** low.

### 13. Black-Litterman with calibrated thesis views — DEFERRED UNTIL ITEM 6 HAS EVIDENCE

- **Problem / why:** max-Sharpe on raw thesis returns is extreme. Black-Litterman blends views with equilibrium returns, using each view's confidence.
- **Why it waits:** the confidence of each view must come from the thesis calibration ledger. Without it, the view uncertainty Ω is arbitrary, which makes the result an unfounded model rather than evidence.

### 14. Regime models (Markov switching; Bayesian online change-point detection) — TEST ONLY

- **Doubt:** they may add little to the existing CLI phases.
- **Test:** do Markov-switching regimes improve the regime-interaction signals over CLI phases (in the signal_research family, which counts as more trials)?
- **Benefit:** uncertain.

### 15. Validating the existing heuristics (vulnerability weights, scenario link matrix)

- **Method:**
  - Vulnerability: AUROC against crises (needs item 10's crisis data).
  - Scenarios: hit rate of historical analogues (did the scenario's asset directions occur in analogous episodes?).
- **Benefit:** medium. Turns judgement into tested statements, or labels them clearly as unvalidated.

### Considered and rejected for now

- **BVAR / SVAR:** identification assumptions dominate the results, and they add little to an allocation decision.
- **Nonlinear ML on the annual country panel:** about 30 × 25 observations, so overfitting is almost certain.
- **Connectedness networks (Diebold-Yilmaz):** descriptive, with no tested decision value.
- **Residual-income valuation and reverse DCF:** already covered. Market-implied expectations exist, and justified P/TBV and P/B are the residual-income steady state.
- **Accruals and earnings quality:** already in `kpis.py`.

## 3. Self-improving loop (operational on this branch)

1. **Each run** (research workflow, equity stage): `signal_research` runs, then `model_governance`.
2. **Governance:**
   - tests every model against its baseline;
   - flags deterioration, calibration and instability;
   - writes `docs/research/governance.json`;
   - appends decisions to `docs/research/registry_log.jsonl` (hash-chained; unchanged results add no entries).
3. **Enforcement:**
   - `signal_research` refuses to accept a locked candidate;
   - `macro_intel` publishes the base rate while the recession model is rejected;
   - transmission keeps its priors when a historical link breaks down;
   - the optimiser uses whichever covariance estimate won out of sample;
   - growth-at-risk publishes the unconditional distribution unless its quantile model passes.
4. **The variable queue** (`untested_variables`) lists point-in-time series never tested as signals; new tests must be pre-registered in `signal_research`.

## References

- Adrian, Boyarchenko and Giannone (2019), *Vulnerable Growth*, AER.
- Ledoit and Wolf (2004), *Honey, I shrunk the sample covariance matrix*.
- López de Prado (2016), *Building diversified portfolios that outperform out of sample*.
- Bailey and López de Prado (2014), *The deflated Sharpe ratio*.
- Diebold and Mariano (1995); Harvey, Leybourne and Newbold (1997).
- Benjamini and Hochberg (1995).
- Murphy (1973).
- Drehmann (2013) and Drehmann and Juselius (2014), BIS, on credit-to-GDP gaps.
- Laeven and Valencia (2018), systemic banking crises database.
- Kim and Wright (2005); Adrian, Crump and Moench (2013), on term premia.
