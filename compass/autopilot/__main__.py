"""python -m compass.autopilot run | replay --start YYYY-MM-DD [--end ...] [--out DIR] | verify | status

scheduled  the audited scheduled run (second-source check, cycle, reconciliation, run log, health, auto-pause)
resume   clear an automatic pause: --reason "..." (recorded in the ledger)
run      one scheduled cycle on the latest final bars (idempotent per market date); writes docs/autopilot/
replay   historical demonstration: the same engine, one cycle per past market day, with the clock set to each day's
         close (bars after that date are invisible); output is labelled 'historical replay (backtest)' and written to a
         separate directory so it can never be pooled with the live paper record
verify   ledger hash chain and replay reconciliation
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .data import close_utc
from .engine import Autopilot, ledger_state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "replay", "verify", "status", "scheduled", "resume", "health", "watchdog", "tiingo-check"])
    ap.add_argument("--trigger", default="manual")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--reason", default="")
    ap.add_argument("--require-private", action="store_true", help="refuse to write state under --docs (public repository)")
    ap.add_argument("--runs-json", type=Path, default=None, help="watchdog: GitHub API list of workflow runs")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--start")
    ap.add_argument("--end")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        r = Autopilot(a.docs, a.root, out=a.out).run()
        print(json.dumps(r, default=str))
        return 0
    if a.cmd == "scheduled":
        from .scheduler import run as sched_run
        from .scheduler import public_summary
        r = sched_run(a.docs, a.root, trigger=a.trigger, run_id=a.run_id, out=a.out, require_private=a.require_private)
        print(json.dumps(public_summary(r), default=str))      # public logs: status and counts only
        return r["exit_code"]
    if a.cmd == "resume":
        if not a.reason:
            print("resume needs --reason \"...\" (recorded in the ledger)")
            return 2
        from .scheduler import resume
        print(json.dumps(resume(a.docs, a.reason, out=a.out)))
        return 0
    if a.cmd == "tiingo-check":
        from .crosscheck import auth_check
        r = auth_check()
        print(json.dumps(r))
        return 0 if r["ok"] else 1
    if a.cmd == "watchdog":
        from .scheduler import watchdog
        runs = json.loads(a.runs_json.read_text()) if a.runs_json else []
        ok = [x.get("createdAt") or x.get("created_at") for x in runs if (x.get("conclusion") == "success")]
        r = watchdog([t for t in ok if t], datetime.now(timezone.utc))
        print(json.dumps(r))
        return 0 if r["ok"] else 1
    if a.cmd == "health":
        print((a.out or a.docs / "autopilot").joinpath("health.json").read_text())
        return 0
    if a.cmd == "replay":
        out = a.out or a.docs / "autopilot/replay"
        bars = json.loads((a.docs / "market/prices/ACWI.json").read_text())["bars"]
        days = [b[0] for b in bars if b[0] >= a.start and (not a.end or b[0] <= a.end)]
        last = None
        for d in days:
            now = close_utc(d).replace(minute=30)
            last = Autopilot(a.docs, a.root, now=now, replay=True, out=out).run()
        print(json.dumps({"days": len(days), "last": last}, default=str))
        return 0
    p = Autopilot(a.docs, a.root, out=a.out)
    chk = p.ledger.verify()
    rep = ledger_state(p.ledger.records(), p.state["capital"])
    ok = chk["ok"] and abs(rep["cash"] - p.state.get("cash", rep["cash"])) < 0.01
    print(json.dumps({"ledger": chk, "replay_matches_state": ok, "cash": rep["cash"], "positions": rep["positions"],
                      "last_cycle": p.state.get("last_cycle"), "pending": len(p.state.get("pending", []))}, default=str))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
