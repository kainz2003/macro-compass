# Paper trading (Interactive Brokers): setup, costs, safety

Paper trading only. Live execution is **not implemented**. Every adapter refuses live sessions, and so does the engine.

## What runs where

| Component | Where | Why |
|---|---|---|
| Intelligence layer (valuations, theses, forecasts, news) | GitHub Actions → `docs/` → Cloudflare (existing pipelines) | Already scheduled; free |
| Paper-trading runner `python -m compass.trading.run` | **Your own computer** | A broker API needs a continuously running, logged-in TWS or IB Gateway. GitHub Actions jobs are short-lived and cannot hold that connection. Cloudflare Workers cannot run IB Gateway. |
| Simulated paper account (`--broker sim`) | Your computer or any Python environment | No broker needed; fills on delayed or end-of-day prices with an IBKR-style cost model |

At the $0/month constraint, the honest architecture is local. Running a broker gateway every 5 minutes, unattended, needs an always-on machine; a cloud VM would be a paid service. The runner sleeps outside US market hours, so a laptop that is on during the session is enough.

## Interactive Brokers requirements (verify on IBKR's site; terms change)

- **Paper account.** IBKR provides a paper-trading login to clients and also offers a free trial account. The paper login has its own username. ([IBKR knowledge base](https://ibkb.interactivebrokers.com/tag/paper-trader))
- **API host.** The TWS API connects to a running TWS or IB Gateway. The default socket ports are 7496 (TWS live), 7497 (TWS paper), 4001 (Gateway live) and 4002 (Gateway paper). ([IBKR Campus](https://www.interactivebrokers.com/campus/trading-lessons/installing-configuring-tws-for-the-api/)) The adapter accepts only 7497 and 4002, or ports you list in `IB_PAPER_PORTS`.
- **Market data.** A paper user can share the live user's market-data subscriptions. Without sharing, it receives delayed data where available. ([IBKR knowledge base](https://ibkb.interactivebrokers.com/article/1719)) The adapter requests delayed data (market-data type 3) so that it works without paid subscriptions.
  - **Possible cost:** real-time data needs IBKR market-data subscriptions on the live account (monthly fees, some waived above commission thresholds). None is required by this system. Check IBKR's current market-data pricing before subscribing.
- **Canadian residents.** IBKR's API documentation has a section restricting Canadian residents from *programmatically trading Canadian products*. Treat TSX-listed names as out of scope for API trading unless IBKR confirms otherwise for your account. The decision engine's default universe is US-listed. ([TWS API docs](https://www.interactivebrokers.com/docs/tws-api/doc/tws-settings/tws-configuration-for-api-use/introduction))
- **Python client.** Install `pip install ib_async` (the maintained successor of `ib_insync`) on the machine running IB Gateway. It is optional and not in `requirements.txt`, so the cloud pipeline is unaffected.

### Cost assessment

| Item | Cost |
|---|---|
| IBKR paper account, TWS/IB Gateway, TWS API | $0 |
| Delayed market data | $0 |
| Real-time market data | **Paid** (optional; not required) |
| Simulated broker | $0 |
| Always-on cloud machine | **Paid**, so not used; run locally |

## Setup (IB Gateway, paper)

1. Install IB Gateway (stable) and log in with the **paper** username (choose "Paper Trading").
2. Configure → Settings → API → Settings:
   - enable socket clients;
   - port 4002;
   - trusted IP 127.0.0.1;
   - untick "Read-Only API" only when you want paper orders placed.
3. `git clone` or `git pull` the repository so that `docs/` holds the latest intelligence files.
4. `pip install -r requirements.txt ib_async`
5. Dry checks:
   - `python -m compass.trading.run --broker ibkr --port 4002 --status` prints the `DU…` account and positions. A live account raises `LiveAccountRefused`.
   - `python -m compass.trading.run --broker sim --once` runs a simulated cycle against `docs/`.
6. Run:
   - `python -m compass.trading.run --broker ibkr --port 4002 --loop` runs one cycle every 5 minutes from 09:35 to 15:55 New York time, on weekdays.
7. Publish a summary to the private site (optional):
   - `python -m compass.trading.run --publish` writes `docs/paper/summary.json`. It contains equity, metrics and decisions, with no account identifiers.
   - You decide whether to commit it.

State lives in `paper/` (git-ignored):
- `journal.jsonl`: hash-chained audit log;
- `state.json`: equity peak, day start, idempotency keys, equity curve;
- `sim_account.json`;
- `KILL` / `PAUSE` flag files.

## Controls

| Control | How |
|---|---|
| Kill switch | `--kill` (creates `paper/KILL`). Blocks new orders and cancels open orders on the next cycle |
| Manual pause | `--pause`; `--resume` clears both flags |
| Emergency cancellation | `--cancel-all` (IBKR global cancel) |
| Journal integrity | `--verify` recomputes the hash chain |
| Broker disconnection | The cycle halts and records the reason; it never retries orders blindly |
| Stale data | Halt if the intelligence snapshot is more than 3 days old. An order is rejected if its price is older than 30 minutes (IBKR) or 3 days (simulator on end-of-day closes) |
| Duplicate orders | Idempotency key `date:symbol:side` (stored, and sent to IBKR as `orderRef`) |
| Trade frequency | At most 10 orders per day: a ceiling, not a target; zero is normal |
| Exposure limits | Position 10%, sector 30%, gross 1.0x, net 1.0x, leverage 1.0x, non-USD 50%, order ≤ 1% of average daily traded value |
| Loss limits | Daily loss 2%, drawdown 15% (halt) |
| Minimum edge | Base-case expected return after estimated costs ≥ 4% a year |

All limits are in `compass/trading/risk.py` (`RiskLimits`).

## Decision rules (summary; full text in `compass/trading/decision.py`)

**BUY** requires every one of these:
- an attractive thesis;
- expected return after costs above the hurdle;
- valuation confidence above low;
- quality above low;
- 12-1 momentum above -20%;
- no invalidation met;
- no high-importance negative news;
- no risk-off regime (US contraction or credit stress).

**SELL** when any of these holds:
- the thesis turns unattractive;
- an invalidation condition is met;
- base expected return falls below 0.

**REDUCE** applies above the position limit.

**HEDGE** applies in a risk-off regime when net exposure is above 50%. It is a recommendation only; no short orders are sent.

**News is context only.** It can block a buy but never creates a trade.

## Before any live-trading consideration (not part of this system)

1. At least 6–12 months of paper results through different regimes, evaluated against the benchmark and against the backtest.
2. A written review of the decision rules, the risk limits and the failure modes, including disconnections, partial fills, corporate actions and holidays.
3. A separate live adapter, written and reviewed on its own, with explicit human approval of each enabling step. It should not be a flag on the paper adapter.
4. Tax, account and regulatory review (including the Canadian-product API restriction).
