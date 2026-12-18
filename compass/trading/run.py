"""Local paper-trading runner.

  python -m compass.trading.run --broker sim --once                  simulated paper account (state in paper/)
  python -m compass.trading.run --broker ibkr --port 4002 --loop     IB Gateway (paper): decisions become APPROVAL-DESK PROPOSALS
                                                                     (origin 'rules engine'); nothing is sent until approved in the desk
  python -m compass.trading.run --kill | --pause | --resume | --cancel-all | --status | --verify
  python -m compass.trading.run --publish                            write docs/paper/summary.json (no account ids)

State, journal and the simulated account live in --state (default paper/, git-ignored). The intelligence snapshot is
read from --docs (a checkout of the repository, updated by `git pull`). Live trading is not implemented: the IBKR
adapter refuses non-paper ports and non-'DU' accounts.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .broker import SimBroker
from .engine import Engine
from .evaluate import metrics
from .journal import Journal
from .risk import RiskLimits, RiskManager


def market_open(now: datetime) -> bool:
    ny = now.astimezone(ZoneInfo("America/New_York"))
    return ny.weekday() < 5 and (9, 35) <= (ny.hour, ny.minute) <= (15, 55)      # holidays: the broker rejects orders; prices go stale and halt


def make_broker(a, state: Path):
    if a.broker == "ibkr":
        from .ibkr import IBKRBroker
        return IBKRBroker(a.host, a.port, a.client_id)
    b = SimBroker(cash=a.cash)
    st = state / "sim_account.json"
    if st.exists():
        b.restore(json.loads(st.read_text()))
    return b


def publish(state: Path, docs: Path, broker_name: str) -> Path:
    j = Journal(state / "journal.jsonl")
    s = json.loads((state / "state.json").read_text()) if (state / "state.json").exists() else {}
    fills = [r["data"] for r in j.records("fill")]
    curve = s.get("equity_curve", [])
    dec = [r["data"] | {"ts": r["ts"]} for r in j.records("decision") if r["data"]["action"] != "HOLD"][-40:]
    out = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "kind": "paper", "broker": broker_name,
           "mode": "simulated" if broker_name == "sim" else "paper", "equity": curve[-1][1] if curve else None, "equity_curve": curve,
           "metrics": metrics(curve, fills) if len(curve) >= 3 else {"trades": len(fills)},
           "decisions": [{k: d.get(k) for k in ("ts", "symbol", "action", "confidence", "expected_return", "reason")} for d in dec],
           "state": {"kill_switch": (state / "KILL").exists(), "paused": (state / "PAUSE").exists()}, "journal": j.verify(),
           "rejections": __import__("compass.trading.research", fromlist=["rejection_analysis"]).rejection_analysis(j.records()),
           "note": "paper results only (no account identifiers); never comparable to backtests or live performance"}
    p = docs / "paper/summary.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Macro Compass paper-trading runner (paper only)")
    ap.add_argument("--broker", choices=["sim", "ibkr"], default="sim")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--state", type=Path, default=Path("paper"))
    ap.add_argument("--desk-state", type=Path, default=Path("paper/desk"), help="approval desk state (ibkr: where rules-engine proposals go)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=4002)
    ap.add_argument("--client-id", type=int, default=17)
    ap.add_argument("--cash", type=float, default=100_000.0)
    ap.add_argument("--interval", type=int, default=300)
    ap.add_argument("--max-quote-age", type=float, default=None,
                    help="minutes; default 30 for ibkr, 4320 (3 days) for sim, which fills on end-of-day/delayed closes")
    g = ap.add_mutually_exclusive_group()
    for f in ("once", "loop", "kill", "pause", "resume", "cancel_all", "status", "verify", "publish"):
        g.add_argument("--" + f.replace("_", "-"), action="store_true")
    a = ap.parse_args(argv)
    a.state.mkdir(parents=True, exist_ok=True)
    rm = RiskManager(RiskLimits(max_quote_age_minutes=a.max_quote_age or (30.0 if a.broker == "ibkr" else 4320.0)), state_dir=a.state)
    j = Journal(a.state / "journal.jsonl")
    if a.kill or a.pause:
        rm.set_flag("KILL" if a.kill else "PAUSE", True, "set from CLI")
        j.append("control", {"action": "kill switch on" if a.kill else "pause on"})
        print("kill switch ON (delete paper/KILL or use --resume to clear)" if a.kill else "paused")
        return 0
    if a.resume:
        rm.set_flag("KILL", False)
        rm.set_flag("PAUSE", False)
        j.append("control", {"action": "resume"})
        print("resumed")
        return 0
    if a.verify:
        print(json.dumps(j.verify()))
        return 0
    if a.publish:
        print(publish(a.state, a.docs, a.broker))
        return 0
    b = make_broker(a, a.state)
    if a.cancel_all:
        b.connect()
        n = b.cancel_all()
        j.append("control", {"action": "cancel_all", "cancelled": n})
        print(f"cancelled {n}")
        return 0
    desk = None
    if a.broker == "ibkr":                     # the single controlled order path: proposals to the approval desk, never direct orders
        from .desk import Desk
        desk = Desk(b, a.docs, a.desk_state)
    eng = Engine(b, a.docs, a.state, rm, desk=desk)
    if a.status:
        b.connect()
        print(json.dumps({"account": b.account(), "positions": {s: p.quantity for s, p in b.positions().items()}, "kill": rm.kill_switch(), "paused": rm.paused()}, default=str))
        return 0
    while True:
        if not a.loop or market_open(datetime.now(timezone.utc)):
            res = eng.cycle()
            print(json.dumps(res, default=str))
            if isinstance(b, SimBroker):
                (a.state / "sim_account.json").write_text(json.dumps(b.state()), encoding="utf-8")
        if not a.loop:
            return 0
        time.sleep(a.interval)


if __name__ == "__main__":
    raise SystemExit(main())
