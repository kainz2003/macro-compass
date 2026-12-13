"""Scheduled operation of the paper portfolio (GitHub Actions, after the US close on every weekday).

One invocation = one audited run:
  1 repair    a ledger line cut off by an interrupted write is moved to a quarantine file (it was never a record)
  2 check     second price source (Tiingo) vs stored Yahoo bars -> halts / blocked symbols / confirmed splits
  3 cycle     the engine's daily cycle (idempotent per market date; interrupted cycles are recovered, never repeated)
  4 verify    ledger hash chain + replay == cached state (accounting reconciliation)
  5 audit     hash-chained run record in docs/autopilot/runs.jsonl: trigger, run id, timestamps, data quality, decisions,
              fills, accounting, errors; market dates that had no cycle are recorded once as "missed"
  6 guard     N consecutive failed / halted scheduled runs -> automatic pause (orders cancelled; manual resume)
  7 health    docs/autopilot/health.json: last success, alerts, and the run of consecutive scheduled market days
Missed days are never back-filled with decisions: deciding a past day after its later prices exist would use hindsight.
"""
from __future__ import annotations

import json
import traceback
from datetime import datetime, timezone
from pathlib import Path

from ..history import read_json, write_json_atomic
from ..trading.journal import Journal
from . import config as C
from . import crosscheck as X
from .data import PriceBook
from .engine import Autopilot, cycle_dates, ledger_state, open_orders
from .sessions import is_session, last_completed_session, sessions_between

OK_STATUSES = ("completed",)


def _ts(now): return now.strftime("%Y-%m-%dT%H:%M:%SZ")


def repair_tail(path: Path, now: datetime) -> str | None:
    """an append interrupted mid-line leaves invalid JSON as the last line; quarantine it (never edit earlier records)"""
    if not path.exists():
        return None
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    if not lines:
        return None
    try:
        json.loads(lines[-1])
        if lines[-1].endswith("\n"):
            return None
        path.write_text("".join(lines[:-1]) + lines[-1] + "\n", encoding="utf-8")     # complete record, missing newline
        return "added missing final newline"
    except json.JSONDecodeError:
        q = path.with_name(path.name + f".partial-{now.strftime('%Y%m%dT%H%M%SZ')}")
        q.write_text(lines[-1], encoding="utf-8")
        path.write_text("".join(lines[:-1]), encoding="utf-8")
        return f"truncated final line quarantined to {q.name}"


class PrivacyError(RuntimeError):
    pass


def run(docs: Path, root: Path, trigger: str = "manual", run_id: str | None = None, now: datetime | None = None,
        fetch=X.fetch, out: Path | None = None, require_private: bool = False) -> dict:
    now = now or datetime.now(timezone.utc)
    cfg = C.load(root)
    d = Path(out) if out else Path(docs) / "autopilot"
    if require_private and (d.resolve() == Path(docs).resolve() or Path(docs).resolve() in d.resolve().parents):
        # the public repository is published on GitHub: runtime portfolio state must go to the private state store
        raise PrivacyError(f"refusing to write portfolio state under {docs}: use --out <private checkout>")
    d.mkdir(parents=True, exist_ok=True)
    started, errors, notes, check, res = _ts(now), [], [], None, None
    for f in ("ledger.jsonl", "runs.jsonl"):
        r = repair_tail(d / f, now)
        if r:
            notes.append(f"{f}: {r}")
    runs = Journal(d / "runs.jsonl")
    n0 = len(Journal(d / "ledger.jsonl").records())
    try:
        syms = C.symbols(cfg)
        pb = PriceBook(Path(docs), syms, now)
        D = pb.last_date(cfg["benchmarks"]["primary"]) or pb.last_date("SPY")
        led = Journal(d / "ledger.jsonl")
        recs = led.records()
        st = read_json(d / "state.json", None) or {}
        held = {s: q for s, q in ledger_state(recs, st.get("capital", cfg["starting_capital"]))["positions"].items() if abs(q) > 1e-9}
        critical = set(held) | set(cfg["policy"]) | {o["symbol"] for o in open_orders(recs)}
        halts, blocked, splits = [], [], []
        expected = last_completed_session(now)
        if D and D < expected:
            halts.append(f"primary prices not updated: latest final bar {D}, expected session {expected} (NYSE calendar)")
        if D and D in cycle_dates(recs) and led.verify()["ok"]:
            notes.append(f"cycle for {D} already recorded: second-source check skipped (quota), settlement only")
        elif D:
            rows, errs = fetch(syms, D, cfg["second_source"]["lookback_days"])
            check = X.compare(pb, D, syms, rows, errs, critical, cfg)
            halts, blocked = check["halts"], check["blocked"]
            first_buy = {}
            for r in recs:
                if r["kind"] == "fill":
                    first_buy.setdefault(r["data"]["symbol"], r["data"]["execution_date"])
            applied = {(r["data"]["symbol"], r["data"]["date"]) for r in recs if r["kind"] == "split"}
            spl = {s: [x for x in pb.splits.get(s, []) if x[0] > first_buy.get(s, "9999")] for s in held}
            splits, sh = X.splits_to_apply(spl, held, applied, rows, D)
            halts += sh
        res = Autopilot(docs, root, now=now, out=out, extra_halts=halts, blocked=blocked, splits=splits).run()
    except Exception as e:  # noqa: BLE001  any crash is recorded and alerted; the ledger is never rewritten
        errors.append(f"{type(e).__name__}: {e}")
        errors.append(traceback.format_exc(limit=3)[-600:])
    # ---- verification and audit
    led = Journal(d / "ledger.jsonl")
    recs = led.records()
    chk = led.verify()
    st = read_json(d / "state.json", None) or {}
    rep = ledger_state(recs, st.get("capital", cfg["starting_capital"]))
    acct_ok = chk["ok"] and abs(rep["cash"] - st.get("cash", rep["cash"])) < 0.01 and all(
        abs((st.get("positions") or {}).get(s, 0) - rep["positions"].get(s, 0)) < 1e-6 for s in set(st.get("positions") or {}) | set(rep["positions"]))
    new = recs[n0:]
    from collections import Counter as _C
    acts = _C(r["data"].get("action") for r in new if r["kind"] == "decision")
    events = {"by_kind": dict(_C(r["kind"] for r in new)),
              "decisions": {k: v for k, v in acts.items() if k},
              "rejected_or_no_trade": acts.get("NO TRADE", 0) + sum(1 for r in new if r["kind"] == "risk_rejection"),
              "fill_costs_usd": round(sum(r["data"].get("cost", 0) for r in new if r["kind"] == "fill"), 2),
              "cancels": [r["data"]["reason"] for r in new if r["kind"] == "cancel"][:10],
              "recovery": [r["kind"] for r in new if r["kind"] in ("recovery", "reconcile", "control", "split")]}
    status = "failed" if errors else (res or {}).get("status", "failed")
    if status == "completed" and (res or {}).get("halts"):
        status = "halted"
    prior = runs.records()
    missed_logged = {r["data"]["date"] for r in prior if r["kind"] == "missed"}
    done = cycle_dates(recs)
    first = min(done) if done else None
    upto = last_completed_session(now)
    market_dates = sessions_between(first, upto) if first else []
    if first:
        market_dates = [first] + market_dates
    cur = (res or {}).get("market_date") or ""
    bound = cur or upto                                   # a session still being processed is not yet missed
    missed = [x for x in market_dates if first < x < bound and x not in done and x not in missed_logged] if first else []
    for x in missed:
        runs.append("missed", {"date": x, "detected_by_run": run_id, "note": "no cycle recorded for this market date; not back-filled (hindsight)"}, _ts(now))
    rec = {"run_id": run_id, "trigger": trigger, "started": started, "finished": _ts(datetime.now(timezone.utc)) if trigger != "test" else started,
           "market_date": (res or {}).get("market_date"), "status": status, "orders": (res or {}).get("orders", 0), "fills": (res or {}).get("fills", 0),
           "halts": (res or {}).get("halts", []), "ledger_events": events, "data_quality": None if not check else {**{k: check[k] for k in ("available", "summary", "max_abs_diff", "blocked", "errors", "tiingo_requests", "tiingo_retrieved_at")},
                                                    "symbols": check["symbols"]},
           "accounting": {"ledger_chain": chk, "replay_matches_state": acct_ok, "cash": round(rep["cash"], 2), "positions": len(rep["positions"])},
           "errors": errors, "notes": notes, "kill_switch": C.kill_switch(), "config_hash": cfg["hash"]}
    runs.append("run", rec, _ts(now))
    # ---- automatic pause after repeated scheduled failures / halts
    n = cfg["schedule"]["auto_pause_after"]
    sched = [r["data"] for r in runs.records("run") if r["data"]["trigger"] == "schedule" and r["data"]["status"] != "already_completed"]
    if len(sched) >= n and all(r["status"] in ("failed", "halted") for r in sched[-n:]) and not st.get("auto_paused") and chk["ok"]:
        st["auto_paused"] = {"since": _ts(now), "reason": f"{n} consecutive scheduled runs failed or halted"}
        write_json_atomic(d / "state.json", st)
        led.append("control", {"action": "auto_pause", **st["auto_paused"]}, _ts(now))
    health = build_health(runs.records(), recs, st, now, cfg, market_dates)
    write_json_atomic(d / "health.json", health)
    return {"run": rec, "health": health, "exit_code": 1 if (errors or not acct_ok) else 0}


def build_health(run_recs: list[dict], ledger_recs: list[dict], st: dict, now: datetime, cfg: dict, market_dates: list[str]) -> dict:
    runs = [r["data"] for r in run_recs if r["kind"] == "run"]
    missed = [r["data"]["date"] for r in run_recs if r["kind"] == "missed"]
    sched_ok = {}
    for r in runs:                          # a market date counts once its cycle ran on schedule, completed, and reconciled
        if r["trigger"] == "schedule" and r["status"] in OK_STATUSES and r["accounting"]["replay_matches_state"] and r["market_date"]:
            sched_ok.setdefault(r["market_date"], r)
    anchor = max((r["market_date"] for r in runs if r["market_date"]), default=None)
    streak = []
    for x in reversed([m for m in market_dates if anchor and m <= anchor]):
        if x not in sched_ok:
            break
        streak.append(x)
    streak.reverse()
    last = runs[-1] if runs else None
    alerts = []
    if last and last["status"] in ("failed",):
        alerts.append(f"last run failed: {'; '.join(last['errors'][:1])}")
    if last and last["status"] == "halted":
        alerts.append("last cycle halted: " + "; ".join(last["halts"][:2]))
    if last and not last["accounting"]["replay_matches_state"]:
        alerts.append("accounting reconciliation failed")
    new_missed = [r["data"]["date"] for r in run_recs if r["kind"] == "missed" and last and r["data"].get("detected_by_run") == last["run_id"]]
    if new_missed:
        alerts.append(f"missed market dates (no cycle): {', '.join(sorted(new_missed)[-5:])}")
    if st.get("auto_paused"):
        alerts.append(f"automatically paused since {st['auto_paused']['since']}: {st['auto_paused']['reason']}")
    need = cfg["schedule"]["evidence_days"]
    return {"generated": _ts(now), "mode": "paper (simulated, no broker)",
            "last_run": last, "last_success": next((r for r in reversed(runs) if r["status"] in OK_STATUSES), None),
            "consecutive_scheduled_market_days": len(streak), "evidence_required": need, "evidence_complete": len(streak) >= need,
            "evidence": [{k: sched_ok[x].get(k) for k in ("market_date", "run_id", "trigger", "started", "finished", "status", "orders", "fills", "ledger_events",
                                                  "data_quality", "accounting", "notes", "errors")} for x in streak[-need:]],
            "missed_market_dates": missed[-20:], "auto_paused": st.get("auto_paused"), "kill_switch": C.kill_switch(),
            "alerts": alerts, "runs_recorded": len(runs)}


def resume(docs: Path, reason: str, now: datetime | None = None, out: Path | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    d = Path(out) if out else Path(docs) / "autopilot"
    st = read_json(d / "state.json", None) or {}
    was = st.pop("auto_paused", None)
    write_json_atomic(d / "state.json", st)
    Journal(d / "ledger.jsonl").append("control", {"action": "resume", "reason": reason, "was": was}, _ts(now))
    return {"resumed": bool(was), "was": was}


def watchdog(successful_runs: list[str], now: datetime, grace_hours: float = 10.0) -> dict:
    """calendar-aware: a successful paper run must exist after the close of the last completed session (+ grace).
    `successful_runs`: ISO timestamps of successful paper-portfolio workflow runs (from the GitHub API, no private data)."""
    from .sessions import close_time_utc
    from datetime import timedelta
    sess = last_completed_session(now)
    due = close_time_utc(sess) + timedelta(hours=grace_hours)
    if now < due:                       # the run for that session may still be pending; check the session before it
        prev = last_completed_session(close_time_utc(sess) - timedelta(minutes=1))
        sess, due = prev, close_time_utc(prev)
    else:
        due = close_time_utc(sess)
    ok = any(datetime.fromisoformat(t.replace("Z", "+00:00")) >= due for t in successful_runs)
    return {"ok": ok, "session": sess, "needed_after": _ts(due), "last_success": max(successful_runs) if successful_runs else None}


def public_summary(r: dict) -> dict:
    """what may appear in PUBLIC workflow logs and issues: status and counts only (no holdings, cash or symbols)"""
    run_, h = r["run"], r["health"]
    return {"status": run_["status"], "market_date": run_["market_date"], "orders": run_["orders"], "fills": run_["fills"],
            "accounting_ok": run_["accounting"]["replay_matches_state"], "second_source_available": (run_.get("data_quality") or {}).get("available"),
            "halt_count": len(run_["halts"]), "error_count": len(run_["errors"]), "alerts": len(h["alerts"]),
            "auto_paused": bool(h.get("auto_paused")), "consecutive_scheduled_market_days": h["consecutive_scheduled_market_days"]}
