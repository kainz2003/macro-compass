# Platform audit: redundancy map, priorities and governance assessment

## Redundancy map

| Area | Implementations found | Decision |
|---|---|---|
| Paper trading | <ol><li>`compass/trading` engine: stock-level, state in git-ignored `paper/`, manual or IBKR runner, never scheduled</li><li>`compass/governance.py` monthly frozen model-portfolio ledger (`docs/history/paper.json`)</li><li>`trading/research.py` walk-forward backtests</li><li>`strategy_research.json`</li></ol> | **New `compass/autopilot` is the one autonomous paper portfolio.** <ul><li>It **reuses** `trading.journal.Journal` (hash chain) and `trading.evaluate.round_trips`.</li><li>`trading/` is retained as the local IBKR (paper-only) path.</li><li>The monthly model-portfolio ledger is retained as a frozen historical record (its tests and readers depend on it). It is superseded for decisions; retire it after 3 months of autopilot history.</li><li>The backtests are relabelled "Strategy research" under Governance.</li></ul> |
| Hash-chained logs | `trading/journal.py`, `model_governance.Registry`, `governance.py` paper chain | Autopilot uses `Journal` (no fourth implementation). The other two are kept: they have different record schemas and are already tested. |
| Benjamini-Hochberg | `signal_research.bh`, `model_governance.bh` | **Consolidated**: `signal_research` imports the governance one. |
| Covariance / optimisation | `pf-core.mjs` (browser) and the autopilot (Python) | Same Ledoit-Wolf estimator in both; they are kept separate because one runs in the browser and one server-side. |
| Company scores | `scoring.py`, `stockscore.py` (v2), `quality.py`, `kpis.py` | Kept, untouched. None has demonstrated predictive value; the autopilot does not use them (ETF universe). |
| Forecasting | `forecast.py` ensemble, `equity_forecast` ridge, `macro_intel` recession, `growth_risk`, `signal_research` | Kept, with governance gates. The equity ridge is not validated, so the baseline is used. The recession model is rejected, so the base rate is used. |
| Navigation | 12 top-level tabs | **8 sections** organised around decisions (below). |

## Little or no demonstrated value (measured, not assumed)

**Signals and models:**
- **All 11 country-panel signals** fail FDR and are locked.
- **The pooled recession model** has no skill in the second half of the sample.
- **Unemployment forecasts** are worse than naive.
- **The equity ridge model** fails out of sample.

**Autopilot signals on its ETF universe (one-year replay):**

| Signal | IC | t |
|---|---|---|
| momentum | +0.08 | 1.6 |
| trend | +0.03 | 0.6 |
| low volatility | −0.08 | −1.7 |
| 36-month reversal | −0.08 | −1.0 |
| carry | −0.14 | −2.9 (wrong sign, so never used) |

None qualifies; the portfolio runs on policy plus the research sleeve.

**Untested heuristics:** the vulnerability score, the scenario link assumptions, and company scoring weights.

## Improvement list (ranked)

1. **Done in this branch:**
   - autonomous paper portfolio with ledger, journal, forecast tracker and accountability (the platform can now be judged on results);
   - navigation redesign;
   - data-freshness page;
   - consolidation of the duplicate FDR code.
2. **After 3–6 months of live history:**
   - review conviction calibration;
   - promote or keep locked the autopilot signals (registry family `autopilot_signals`);
   - retire the monthly model-portfolio ledger.
3. **Credit-to-GDP gap early warning:** test it by AUROC before it can enter the policy tilts (carried over from the research report).
4. **Independent second price source** (e.g. Stooq daily CSV), so price disagreement is checked across providers, not across two Yahoo endpoints.
5. **FX history for currency attribution:** store CCYUSD=X bars. Currency attribution is currently exposure-based only.

## Model and data governance assessment

**What is enforced:**
- Every autopilot input is labelled with its source and freshness, shown on Governance → Data freshness.
- Prices are end-of-day or delayed, never real-time.
- Partial bars are never closes.
- Halts stop new risk when data is stale or disagrees.
- Validated tilts need governance output; until the research workflow writes `docs/research/governance.json` (it is not on main yet), the autopilot runs policy plus the research sleeve only.
- Rejected signals stay locked.

**Gaps:**
- The re-admission path needs a post-rejection holdout statistic, and no caller computes it yet, so a locked signal currently stays locked.
- The NFCI and most non-US macro data are revised series.
- The price cross-check uses one provider.

## Website changes

**New navigation:** Dashboard · Portfolio · Journal · Performance · Global Macro · Research · Scenarios & Risk · Governance. It replaces the 12 tabs; every existing view is still reachable.

**New views:**

| View | Route | Shows |
|---|---|---|
| Investment dashboard | `#/home`, the default | value, capital, cash, invested, daily P&L, return vs ACWI, drawdown, last cycle, ledger status, halts; chart against benchmarks; what changed in markets; risks; today's decisions and fills; top convictions; important news |
| Paper portfolio | `#/autopilot` | positions, pending orders, sortable conviction table with expandable evidence, construction alternatives, signal evidence, limits |
| Investment journal | `#/journal` | daily entries, decisions, executions, no-trade reasons, conviction changes, risks |
| Performance | `#/performance` | curves, accountability verdicts with t-statistics, risk-adjusted table, attribution (active split, Brinson, positions, regions), trading statistics, rolling and monthly returns, conviction scoring |
| Data freshness | `#/freshness` | every input's last update and status; instrument table with volatility-scaled moves |
