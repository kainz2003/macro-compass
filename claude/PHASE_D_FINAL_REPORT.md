# Phase D: macro-to-market transmission, final research report (2026-12-18)

Research only. No production ranking, expected-return, risk-limit, broker or execution code was changed.
Nothing has been promoted. Inputs:
- `claude/phase_d_results.json`: S&P 500 stock panel, 2011–2026.
- `claude/phase_d_macro_lab.json`: E1–E4 below (`python -m compass.hist lab`).
- `claude/PHASE_D_SOURCES.md`: source audits.
- Earlier reports, reused rather than re-run: `docs/research/report_french.md`, `report_separation_french.md`,
  `signal_research.json` and `regime_backtest/`.

**Labels used below.** **Demonstrated** means out-of-sample, or a rule fixed in advance on data the rule never saw,
with a confidence interval reported. **Hypothesis** means plausible or supported only in sample. **Open** means it
cannot be tested yet.

## Results at a glance

**Stock level: comparisons A–F (Johnbrick S&P 500 panel).** Walk-forward test 2014-02 → 2026-01, monthly
rebalancing. Delisting at the last price; the −30% and −100% sensitivities give the same conclusion.

| Step | What it adds | Result |
|---|---|---|
| A | Passive equal weight | CAGR 10.9%, Sharpe 0.73, MDD −27.6%, ES95 −9.6% |
| A′ | Passive cap weight | About 3%/yr above A over this window (mega-cap decade) |
| B | Walk-forward factor selection, 18 factors | CAGR 10.6%, Sharpe 0.61, MDD −36.4%; excess vs EW +0.4%/yr (95% CI −2.0 to +3.0), vs CW −3.1%/yr; turnover 61%/month; break-even cost 139 bp |
| C | Macro industry allocation | Not run at stock level. E4 (below) finds no macro industry signal to build it from |
| D | C + factors | Same as B (C has no signal) |
| E | Valuation (ey, bm, sy, fcfy) | No valuation factor has a significant rank IC at 1, 3, 6 or 12 months (none has q_BH < 0.10) |
| F | Risk overlay | Not run on the stock panel. It is tested at market level in E3, where the overlay is independent of stock selection |

The factor tests cover 18 factors × 4 horizons = 72 tests:
- **None passes BY or Holm** at 0.10.
- **5 pass BH** at q = 0.07–0.09, but they are only two factors measured at overlapping horizons:
  - Net issuance at 6 and 12 months (t 2.7–2.9), which fits the hypothesis that low issuance or buybacks do better.
  - Leverage at 3, 6 and 12 months (t −2.9 to −3.25), the opposite of the hypothesised sign.
- Issuance was selected in most walk-forward folds, yet the walk-forward excess return is still about 0.

**Market and factor level, new experiments.**
- Data: CRSP-based French data, before costs. Macro inputs are known at t−1: Moody's spreads, the yield curve, and
  ALFRED first releases of industrial production (IP), CPI and the unemployment rate.
- Every rule was fixed in advance; no parameters were searched.
- Confidence intervals are 90%, from a 12-month block bootstrap of the strategy minus its comparator.

| Exp. | Question | Key numbers | Status |
|---|---|---|---|
| E4 | Macro → industry: rolling 120-month industry sensitivities to lagged changes in credit, curve, 10y, IP and CPI | IC 0.009 (t 0.93), 515 months 1983–2026. After 2002: 0.007 (t 0.55). Beyond industry momentum: 0.010 (t 1.09). Q5−Q1 Sharpe 0.06. Industry momentum alone: IC 0.047 (t 3.75); after 2002, t 2.42 | **Demonstrated null** for macro → industry. This matches `report_french` and `report_separation_french` |
| E2 | Industry → factors: regime-conditional FF5+UMD weights vs unconditional weights, out of sample 1983+ | Equal weight Sharpe 0.61; unconditional 0.56; timed by credit 0.60, Sahm 0.60, curve 0.55, growth 0.57, inflation 0.56. Every Sharpe-difference CI includes 0 (best: Sahm, −0.01 to +0.10) | **Demonstrated null** for factor timing |
| E1 | Momentum conditioned on market or credit state (UMD 1927–2026) | After 2002, raw UMD: Sharpe 0.11, MDD −58%. Bear-state off (market 24-month return < 0; off 16% of months): 0.39, MDD −25%. Vol-scaled: 0.29, −30%. Credit-stress off: 0.27, −18%. MDD-improvement CIs exclude 0 for bear-off (0.00 to 0.58) and credit-off (0.03 to 0.64); Sharpe CIs include 0. In rebound months, UMD averages −4.1% (105 months) | **Demonstrated as risk reduction** (crash avoidance). Repeats in every sub-period. Relies on market state, not mainly macro. Long-short, before costs |
| E3 | Macro risk-off rules for the equity/cash mix (1954–2026; half exposure when the signal is on), each vs a **constant mix with the same average exposure** | Sahm ≥ 0.3: Sharpe 0.54 vs 0.52, MDD −33% vs −45%, Calmar 0.32 vs 0.23. Two of three macro flags: 0.55 vs 0.52, MDD −36% vs −47%. Credit stress: no gain over the full sample (after 1990: MDD −30% vs −46%). Curve inversion: Sharpe +0.04, no MDD gain. Trend (10-month): 0.58 vs 0.52, MDD −30% vs −45%. Vol target: worse (Sharpe CI −0.09 to −0.02). Every macro CI includes 0 (MDD CI for Sahm: −0.04 to +0.16). Switching costs ≤ 0.07%/yr | **Hypothesis, consistent but not significant.** Drawdown cut by about 10–12 pp at equal average exposure with roughly unchanged Sharpe. Only about 8 independent bear markets drive the MDD statistic |
| Prior | Regime overlay in 17 economies vs constant mix (my re-analysis of `regime_backtest`) | Sharpe better in 12 of 17 (median +0.05); MDD better in 13 of 17 (median 6.3 pp). USA, point-in-time ALFRED: Sharpe 0.57 vs 0.59, MDD −31.7% vs −39.7% | **Hypothesis**: the OECD CLI is today's revised vintage (look-ahead), and the economies are correlated |

## 1. Newly supplied resources that are genuinely useful
- **Kenneth French library.** Long, survivorship-free industry and factor history. It is what made E1–E4 possible.
  It is already wired in through `research_data.french`.
- **skfolio** (BSD-3). The optimiser to adopt *if* an allocation layer is ever justified. It covers CVaR and CDaR,
  HRP/HERC and walk-forward cross-validation. Riskfolio-Lib is the alternative; use one of the two, not both.
- **DBnomics API.** Useful for non-US macro. It serves latest revised values only, so use it for market series or
  with explicit release lags.
- **JKP public factor returns** (via `globalfactordata`). An external benchmark for cross-country factor work; check
  the licence first.
- **Insider data.** The KPH3802 / austin-starks method, tested on our own Form 345 data sets.
- **Batch 1 sources** (unchanged): Johnbrick as the primary panel (licence still unknown), austin-starks,
  waterscep index options (2008–2025, hedging tests) and the FINRA short-interest history.

## 2. Duplicates or rejects (ignore)
- Duplicates of what we already have: tidyfinance, tianrui-yin, macrotrace and ElliottPurdue.
- Sector-rotation-screener: a weaker version of E4.
- The four DCF repos: current Yahoo data only, no point-in-time inputs.
- The NY Fed nowcast repo: method reference only, no vintage archive.
- Regime-Adaptive-HRP: no licence, and its HMM is fitted in sample.
- Histories too short for backtests: Google Trends, ETF flows and holdings (2025+), prediction markets, ATS volume.
- jkp-data: needs WRDS (paid).
- Needs a paid LLM run over EDGAR: supply-chain-extractor.
- Details are in `PHASE_D_SOURCES.md` §3 and §6.

## 3. How the five-layer framework is tested (now implemented)
Each layer is scored by the *incremental* out-of-sample gain over the layer below it, after costs:
- **Macro → industry.** IC of macro-implied industry forecasts, and the residual IC after industry momentum (E4).
- **Industry/regime → factors.** Conditional vs unconditional factor weights (E2), and conditional momentum (E1).
- **Factors → securities.** Walk-forward factor selection on the S&P 500 panel (B), with BY/BH corrections.
- **Valuation → returns.** Valuation-factor ICs (E). A real intrinsic-value model is still to be built (§6).
- **Portfolio → outcomes.** Overlay vs a *risk-matched constant mix* (E3). A raw drawdown reduction on its own is
  never counted, because holding more cash also reduces drawdowns.

All of this is reproducible with `python -m compass.hist lab` and `python -m compass.hist study`.

## 4. Most promising economic → industry relationships
- No linear macro-*change* → industry relationship survived (E4, `report_french`, `report_separation_french`).
- What remains is **industry momentum** (IC 0.047). It is a market signal, not a macro one.
- Still worth investigating, as hypotheses only:
  - Nonlinear stress transitions, such as credit-spread jumps → financials and cyclicals in the following
    3–6 months. Few episodes exist, so power is low.
  - Rate-level shocks → long-duration sectors.
  - Commodity prices → energy and materials. This needs commodity data, which has not been audited.

## 5. Factors that warrant conditional testing
- **Momentum: yes, as a sizing input, not as an alpha boost.** Turning it off in bear states, or scaling by
  volatility, cut post-2002 momentum drawdowns from −58% to −25…−30% (E1).
- Long-only relevance must be shown on the stock panel: scale the momentum tilt down when the market's 24-month
  return is negative. This is the next stock-level test.
- Value, profitability and investment: regime timing did not help (E2), so no further conditional testing is
  justified until a new hypothesis exists.

## 6. Can valuation improve security-level expected returns?
- **Not shown.** Simple yields (earnings, book, sales, FCF) have no significant IC on the 2011–2026 S&P 500 panel.
- Net issuance is the only cash-flow signal with a BH-level result (6–12 months). It is a hypothesis to retest
  with buyback data, not a finding.
- The earlier positive value result was survivorship bias, found in the smoke run.
- A point-in-time intrinsic-value model is untested: EV-based multiples, sector-relative scores, and a DCF using
  dynamic discount rates from `macro.py`. Its prior is weak in a large-cap universe over this window.

## 7. Can macro improve risk reduction, hedging or positioning?
- This is the most promising area. The evidence is consistent but **not statistically established**:
  - Unemployment-rising and multi-flag rules cut the maximum drawdown by 11–12 pp against a same-exposure constant
    mix over 72 years, and held up after 1990.
  - The 17-economy overlay improved drawdown in 13 of 17 economies.
  - Market-state rules do as well or better: trend for equity exposure, and bear state for momentum.
- So macro is at best a *complementary risk indicator*, not a unique one.
- Volatility targeting of the market did not help.
- Options-based hedging is untested; the waterscep data could support it.
- Signal roles as the evidence stands:

| Role | Signals |
|---|---|
| Alpha | Industry momentum |
| Risk indicators | Sahm or unemployment rising, credit stress after 1990, bear state |
| Confirmation | Curve inversion, trend |
| Sizing | Momentum bear-state or vol scaling |
| Hedging | None tested yet |

## 8. Data gaps that block credible validation
- **Unresolved exits.** 57 of 180 in-horizon index exits have no resolved terminal value.
  - The walk-forward had 36–82 delisting events.
  - Results are robust across the last / −30% / −100% delisting modes, but stock-deal terms are only implied.
- **Johnbrick licence.** None stated, and the content is CRSP-derived. It cannot be redistributed or used in
  production without clearance.
- **Tiingo.** 21 of 328 removed-member tickers downloaded; paused. Its coverage of pre-2012 exits is poor
  (about 61 have no usable listing).
- **Analyst estimates.** No free point-in-time source, so PEAD, revisions and earnings-call signals are blocked.
- **Point-in-time macro.**
  - Only ALFRED (US) is point-in-time.
  - The OECD CLI and DBnomics are revised data.
  - First releases rebase (handled by marking those windows missing, never bridging them).
- **French data** is before costs and not directly investable. The stock panel only covers 2011–2026, which has
  one bear market plus the 2020 crash.

## 9. Experiments to run first, ranked by value × feasibility
1. **Momentum-tilt sizing on the stock panel.** Bear-state and vol-scaled rules from E1 applied to `mom_12_1`,
   long-only, after costs. Cheap, with a specific pre-registered hypothesis.
2. **E3 overlay on the actual research portfolio,** plus an out-of-sample test on non-US markets using market
   prices only (DBnomics or JKP), to escape the CLI look-ahead.
3. **Insider cluster buying** from SEC Form 345 data sets, 2009+, keyed by filing date and CIK. Uses existing
   infrastructure; free.
4. **Resolve the 57 unresolved exits** using DEFM14A / 8-K deal terms. This raises confidence in every stock-level
   result.
5. **Sector-relative point-in-time valuation and intrinsic value** (SIC from EDGAR → French 49 industries).
6. **Options-based tail hedge vs the E3 overlay,** using waterscep data. Lower priority; the data needs validation
   first.
7. **FINRA short interest** with publication lags.

Not recommended: a nowcast DFM, prediction markets, gamma, ATS or Google Trends.

## 10. Evidence that would justify advancing a strategy toward production
- **Pre-registered rule.** The rule and its parameters are fixed before the test and recorded in a commit.
- **Out-of-sample success:**
  - A positive improvement against the correct comparator (a same-exposure constant mix for overlays; EW and CW
    benchmarks for selection).
  - A 90% bootstrap CI that excludes 0 for the primary metric.
  - A BY-adjusted q below 0.10 across all variants tried.
- **Robustness.** It holds in at least 2 of 3 sub-periods and in at least half of the independent markets. It
  survives the −100% delisting mode, the 25/100/300 bp borrow sensitivity and twice the estimated costs.
- **Clean data.** No look-ahead inputs (revised vintages are disqualifying), and a data source that is licensed for
  the intended use.
- **Approval path.** Then a paper-shadow period with formal approval. Nothing here meets these criteria yet.

## Assessment
**Does the evidence suggest Macro Compass can gain a measurable advantage from macro-to-market transmission, improve
portfolio risk management, both, or neither?**

**At most, risk management. No return advantage is demonstrated.**
- **Demonstrated:**
  - Macro does not improve return forecasts for industries (E4), factor allocation (E2), or individual S&P 500
    stocks (walk-forward excess ≈ 0; 0 of 72 factor tests pass BY). This repeats every earlier test (`report_french`,
    `signal_research` 0 of 21, `regime_backtest` 0 of 272).
  - Conditioning momentum on the market state reduces its crash risk (E1); this is a known, replicated effect.
- **Promising hypothesis:**
  - Macro risk-off rules, mainly unemployment and multiple flags, lower drawdowns by about 10 pp at equal average
    exposure without lowering Sharpe. The effect is consistent across 72 years and 13 of 17 economies, but not
    statistically significant.
  - Simple trend rules achieve about the same, so macro's *unique* contribution is unproven.
- **Unresolved:**
  - Hedging with options.
  - Nonlinear stress-transition effects on industries.
  - Valuation models beyond simple yields.
  - Everything that depends on analyst estimates.
