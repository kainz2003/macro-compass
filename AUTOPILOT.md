# Autonomous paper portfolio (`compass/autopilot`)

This is a simulated portfolio only: no broker connection, no real orders, no real capital. It runs inside the existing `market-data` workflow, with no new infrastructure and $0/month.

## 1. Operating cycle

| When (New York time) | What runs |
|---|---|
| 09:37, 11:37, 13:37 (quotes runs) | <ul><li>Orders decided at the previous close are executed at **today's session open**.</li><li>Positions are valued with delayed intraday quotes (labelled as an estimate).</li><li>Nothing is decided.</li></ul> |
| 16:23 (daily run, after the close) | The full investment cycle for market date D (`engine.py`). |

**The daily cycle, in order:**
1. Verify the ledger hash chain and reconcile the replayed ledger against the cached state.
2. Settle orders.
3. Credit dividends.
4. Value at the close of D.
5. Apply halts.
6. Gather evidence.
7. Score convictions.
8. Construct the target portfolio.
9. Decide trades.
10. Record everything: ledger, forecast tracker, daily journal, dashboard, performance.

**Rules that hold throughout:**
- **Idempotent:** one cycle per market date. A re-run only settles pending orders, and each order fills once, by id.
- **No partial closes:** a daily bar becomes a close only after 16:15 New York on its date, so intraday runs never treat a partial bar as a close.

**Where the records live:** `docs/autopilot/`.

| File | Contents | Rewritten? |
|---|---|---|
| `ledger.jsonl` | orders, fills, dividends, decisions, halts, cycles | append-only, hash-chained |
| `journal.jsonl` | daily report | append-only |
| `convictions.jsonl` | forecast tracker | append-only |
| `state.json`, `history.json` | cache, rebuilt from the ledger | yes |
| `latest.json`, `performance.json`, `monitor.json` | derived | yes |

**Configuration:** `autopilot.json` at the repository root (optional) overrides any default in `config.py`. Defaults:
- starting capital USD 1,000,000;
- the policy portfolio;
- limits and costs.

The config hash is written into every cycle and fill, so a rule change is visible, and performance is never recomputed under new rules.

## 2. Execution

| Item | Assumption |
|---|---|
| Fill price | **The first session open after the decision** (market-on-open). Never the decision-day close. |
| Costs | Open × (1 ± (half-spread + 3 bp slippage + √-impact)) plus a commission of USD 0.005/share (min USD 1, max 1%). Half-spreads by class: equity 2 bp, Treasuries 1, credit 3, commodities and FX 4. Impact = σ_daily × √(order value / 20-day traded value). |
| Liquidity | An order larger than 1% of 20-day traded value fills **partially**. The remainder is cancelled and re-decided next cycle. |
| Unavailable price | An order with no executable open for 3 sessions is cancelled. |
| Cash | A buy is cut to available cash. No leverage. Shorting is off by default (`allow_short`). |
| Each fill records | decision and execution timestamps, quantity, execution and reference price, slippage, commission, cost, cash impact, thesis id, model version, config hash |
| Dividends | Credited on the ex-date to shares held before it. Withholding tax not modelled. |

## 3. Decision framework

### Strategic core: the policy portfolio

The policy is a global multi-asset mix:
- **Equities 60%:** US 40, Europe 6, UK 3, Japan 4, Canada 2, emerging markets 5.
- **Bonds 25%:** IEF 12, TIP 5, LQD 5, HYG 3.
- **Gold 5%; commodities 3%; short Treasuries 7%.**

It is also the benchmark that isolates the effect of active decisions.

### Active evidence: five pre-registered signals

The signals are 12-1 momentum, 200-day trend, low volatility, 36-month reversal and carry.

- **How they are tested:** every day the rank IC (information coefficient) on 21-day returns relative to the asset class is measured walk-forward, using only outcomes known before the decision.
- **Shrinkage:** each IC is shrunk towards zero (prior sd 0.05).
- **When a signal moves money (validated tilts, budget 20%), all of these must hold:**
  - at least 36 samples;
  - t ≥ 2;
  - posterior IC above zero;
  - no lock from model governance (signal research on the country panel, or the autopilot's own registry entries);
  - model governance output exists.
- **The research sleeve:** every candidate signal also feeds a small, equal-weight research sleeve (budget 6%, at most 4% per asset, zero-sum within each asset class). It exists to generate **live out-of-sample evidence**, and is labelled as unvalidated everywhere.

### Risk

- **Volatility target:** ex-ante volatility (Ledoit-Wolf covariance, 1 year) capped at 11%; the excess goes to short Treasuries.
- **Drawdown:** risky assets are scaled to 75% at a 12% drawdown and to 50% at 20%.
- **Underperformance (rule fixed in advance):** if the 6-month information ratio against the policy is ≤ −1.0, the active budgets are halved; at ≤ −1.5 they go to zero.
- **Hard limits:**

  | Limit | Value |
  |---|---|
  | SPY | 45% |
  | Other equity ETFs | 15% each |
  | Sector | 15% |
  | Non-US country | 15% |
  | Non-USD currency | 40% |
  | Leverage | 1 |
  | Minimum cash | 1% |
  | Daily turnover (initial funding excluded) | 25% |
  | Daily estimated cost | 0.15% of NAV |

### Trade decision

The engine decides BUY, INCREASE, REDUCE, SELL, HOLD or NO TRADE.

- A trade happens only outside a **rebalancing band**: the larger of 1 point and 20% of the target weight.
- A change driven only by an active signal needs an expected benefit above **2× the estimated cost**.
- Every no-trade with a reason (band, cost, limits, missing price) is ledgered and listed in the journal.
- **Shorts:** supported by the code path only when enabled.

### Halts (no new risk; the daily report is still written)

- manual pause (`"paused": true` in `autopilot.json`);
- broken ledger chain;
- accounting mismatch;
- stale data (latest final bar more than 4 days old);
- a held instrument without a close on D;
- held instruments where the Yahoo history and quote endpoints disagree by more than 3%;
- negative cash;
- an implausible valuation move (more than 15 points different from the benchmark in one day).

### Alternatives

Every cycle records the chosen target, the passive policy, a long-only minimum-variance portfolio and inverse-volatility weights. The alternatives are tracked as shadow portfolios (10 bp per unit of turnover). None replaces the chosen construction automatically.

## 4. Conviction framework

Three numbers are kept separate for every asset, every day:

| Concept | Definition | What it is not |
|---|---|---|
| **Directional conviction** (0–100) | \|2P − 1\| × 100, where P = Φ(Σ posterior IC × z) is the probability of beating its asset class over 21 days. It uses validated signals only, so it is **0 when nothing is validated**. | Not a forecast's accuracy |
| **Forecast confidence** | "insufficient" with no validated signal; "medium" when t ≥ 2; "high" when every validated signal has t ≥ 3 | Not a direction |
| **Portfolio suitability** | marginal contribution to portfolio volatility: improves diversification / neutral / adds concentrated risk | Not attractiveness |

**Also recorded per asset:**
- expected return: the baseline prior plus the validated view, labelled with its basis;
- holding period: 1–3 months, reviewed at 21 days;
- 1-month 5% downside (historical) and risk/reward;
- supporting and conflicting evidence;
- invalidation conditions (the 200-day-average price; a two-standard-deviation monthly loss);
- regime, data quality, timestamp and data vintage.

**Calibration:** probabilities are scored after the horizon in `performance.json`, with reliability and hit rate by conviction bucket. Until 20 independent forecasts have been scored, the dashboard says calibration is unknown rather than inventing it.

## 5. Performance and benchmark methodology

**Returns:** the NAV is a **total return** after costs, with dividends, fees and cash included.

**Benchmarks:**
- **ACWI** (primary) and SPY: closes plus ex-date dividends, a total-return index.
- **Passive policy** and 60/40 ACWI/AGG: rebalanced monthly, with no costs (stated).
- Shadow alternatives.

**Ratios:**
- annualised with 252 days;
- the risk-free rate is DGS3MO from the point-in-time store (0% when unavailable, and labelled as such);
- **no ratio is shown before 63 observations**;
- every relative metric reports its t-statistic. Below 2, it is labelled "not distinguishable from zero".

**Reported:**
- total, annualised, excess and active return;
- volatility and downside deviation;
- Sharpe, Sortino and Calmar;
- beta, Jensen's alpha, tracking error and information ratio (against ACWI and against policy);
- maximum drawdown and recovery days;
- 97.5% expected shortfall;
- rolling 3/6/12-month returns;
- monthly and yearly returns;
- win rate, average win/loss, profit factor (closed round trips at average cost);
- turnover (initial funding excluded), transaction costs and dividends.

**Attribution:**
- position contributions;
- by class, region, sector and currency exposure;
- active return against policy, split into validated tilts, research sleeve and risk scaling, plus a residual for implementation, drift and costs;
- Brinson-Fachler allocation, selection and interaction by asset class;
- the return explained by beta against Jensen's alpha.

Attribution sums are arithmetic, not compounded.

**Forecast tracker:** every conviction is recorded at decision time, append-only.
- It is scored only after its 21-day horizon.
- To avoid overlap, the scored sample takes one date every 21 days.
- Reported: hit rate, Brier score and reliability, rank IC, and results by conviction bucket, class and regime.
