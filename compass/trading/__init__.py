"""Paper-trading foundation (paper only; live execution is not implemented and is refused by every adapter).

broker.py    broker-neutral data model and adapter interface; SimBroker (local simulated execution with costs)
ibkr.py      Interactive Brokers adapter (TWS API via ib_async/ib_insync, optional); refuses any non-paper session
risk.py      pre-trade risk limits, kill switch, pause, stale-data and duplicate-order protection
decision.py  decision engine on the shared intelligence layer (theses, valuation, quality, regimes, scenarios, news)
journal.py   append-only, hash-chained audit log of snapshots, decisions, orders and fills
engine.py    one decision cycle: freshness check, reconcile, decide, risk-check, execute, record
evaluate.py  strategy evaluation (paper / backtest results are labelled and never mixed)
backtest.py  point-in-time backtest harness on daily prices
run.py       local runner (CLI): --broker sim|ibkr, --once/--loop, --kill, --pause, --resume, --cancel-all, --publish
"""
