
"""Scheduled paper portfolio: second price source, fail-closed rules, missed / duplicate / interrupted runs, recovery,
automatic pause, kill switch, splits and the consecutive-day evidence counter. Synthetic prices only (deterministic);
the 'schedule' here is simulated by setting the clock, it is NOT evidence of real scheduled operation."""
import json

import pytest

from compass.autopilot import scheduler as SCH
from compass.autopilot.data import PriceBook, close_utc
from compass.autopilot.engine import Autopilot, ledger_state, open_orders
from compass.trading.journal import Journal
from tests.test_autopilot import bdays, gov, write_prices

DS = bdays(420)


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    write_prices(d)
    gov(d)
    return d


def fake_fetch(docs, scale=None, drop=None, fail=False, split=None):
    """Tiingo stand-in built from the stored bars (optionally scaled / dropped); never written anywhere"""
    def f(symbols, D, lookback):
        if fail:
            return {}, ["tiingo: set secret/env TIINGO_API_KEY"]
        out = {}
        for s in symbols:
            p = docs / f"market/prices/{s}.json"
            if not p.exists():
                continue
            rows = [{"date": b[0], "close": b[4] * ((scale or {}).get(s, 1.0)), "adj_close": b[5], "split_factor": 1.0, "dividend": 0.0}
                    for b in json.loads(p.read_text())["bars"] if b[0] <= D][-8:]
            if drop and s in drop:
                rows = [r for r in rows if r["date"] != D]
            if split and s in split:
                for r in rows:
                    if r["date"] == split[s][0]:
                        r["split_factor"] = split[s][1]
            out[s] = rows
        return out, []
    return f


def sched(docs, tmp, d, fetch=None, trigger="schedule", minute=40):
    return SCH.run(docs, tmp, trigger=trigger, run_id=f"r-{d}-{minute}", now=close_utc(d).replace(minute=minute),
                   fetch=fetch or fake_fetch(docs), out=docs / "autopilot")


def ledger(docs):
    return Journal(docs / "autopilot/ledger.jsonl").records()


def test_scheduled_run_records_audit_and_stores_no_raw_second_source_values(docs, tmp_path):
    r = sched(docs, tmp_path, DS[300], fetch=fake_fetch(docs, scale={"SPY": 1.0013}))
    assert r["run"]["status"] == "completed" and r["exit_code"] == 0 and r["run"]["orders"] > 5
    dq = r["run"]["data_quality"]
    assert dq["available"] and dq["summary"].get("ok", 0) > 20 and dq["max_abs_diff"] == pytest.approx(0.0013, abs=1e-6)
    assert r["run"]["accounting"]["replay_matches_state"] and Journal(docs / "autopilot/runs.jsonl").verify()["ok"]
    assert r["run"]["ledger_events"]["by_kind"]["order"] == r["run"]["orders"] and r["run"]["data_quality"]["symbols"]["SPY"]["yahoo_retrieved_at"]
    r2 = sched(docs, tmp_path, DS[301])
    assert r2["run"]["ledger_events"]["fill_costs_usd"] > 0
    spy_t = json.loads((docs / "market/prices/SPY.json").read_text())["bars"][300][4] * 1.0013
    blob = "".join(p.read_text() for p in (docs / "autopilot").glob("*.json*"))
    assert f"{spy_t:.4f}"[:-1] not in blob                       # Tiingo close itself is never persisted (licence)
    h = json.loads((docs / "autopilot/health.json").read_text())
    assert h["consecutive_scheduled_market_days"] == 2 and not h["evidence_complete"]


def test_duplicate_execution_adds_nothing(docs, tmp_path):
    sched(docs, tmp_path, DS[300]); sched(docs, tmp_path, DS[301])
    n = len(ledger(docs))
    r = sched(docs, tmp_path, DS[301], minute=55)
    assert r["run"]["status"] == "already_completed" and len(ledger(docs)) == n


def test_second_source_unavailable_fails_closed(docs, tmp_path):
    r = sched(docs, tmp_path, DS[300], fetch=fake_fetch(docs, fail=True))
    assert r["run"]["status"] == "halted" and r["run"]["orders"] == 0
    assert any("second price source unavailable" in h for h in r["run"]["halts"])
    assert any("last cycle halted" in a for a in r["health"]["alerts"])


def test_disagreement_policy_symbol_halts_other_symbol_blocked(docs, tmp_path):
    r = sched(docs, tmp_path, DS[300], fetch=fake_fetch(docs, scale={"SPY": 1.05}))
    assert r["run"]["status"] == "halted" and r["run"]["orders"] == 0
    tmp2 = tmp_path / "b"; tmp2.mkdir()
    d2 = tmp2 / "docs"; write_prices(d2); gov(d2)
    r = SCH.run(d2, tmp2, trigger="schedule", run_id="x", now=close_utc(DS[300]).replace(minute=40),
                fetch=fake_fetch(d2, scale={"XLK": 1.05}), out=d2 / "autopilot")
    assert r["run"]["status"] == "completed" and r["run"]["data_quality"]["blocked"] == ["XLK"]
    assert not any(o["symbol"] == "XLK" for o in open_orders(Journal(d2 / "autopilot/ledger.jsonl").records()))


def test_stale_or_missing_second_source_for_policy_symbol_halts(docs, tmp_path):
    r = sched(docs, tmp_path, DS[300], fetch=fake_fetch(docs, drop={"IEF"}))
    assert r["run"]["status"] == "halted" and "IEF tiingo_stale" in " ".join(r["run"]["halts"])


def test_missed_days_recorded_not_backfilled_and_streak_resets(docs, tmp_path):
    for k in range(300, 303):
        sched(docs, tmp_path, DS[k])
    r = sched(docs, tmp_path, DS[306])                                   # 303-305 never ran
    missed = [x["data"]["date"] for x in Journal(docs / "autopilot/runs.jsonl").records("missed")]
    assert missed == DS[303:306] and any("missed market dates" in a for a in r["health"]["alerts"])
    cyc = [x["data"]["date"] for x in ledger(docs) if x["kind"] == "cycle"]
    assert not set(DS[303:306]) & set(cyc)                               # no hindsight back-fill
    assert r["health"]["consecutive_scheduled_market_days"] == 1
    r = sched(docs, tmp_path, DS[307])
    assert len(Journal(docs / "autopilot/runs.jsonl").records("missed")) == 3   # recorded once


def test_evidence_counter_logic_simulated_clock_not_evidence(docs, tmp_path):
    for k in range(300, 321):
        r = sched(docs, tmp_path, DS[k])
        assert r["exit_code"] == 0
    h = r["health"]
    assert h["consecutive_scheduled_market_days"] == 21 and h["evidence_complete"] and len(h["evidence"]) == 20
    assert all(e["accounting"]["replay_matches_state"] and e["status"] == "completed" for e in h["evidence"])
    assert Journal(docs / "autopilot/ledger.jsonl").verify()["ok"]
    # a manual run does not count as scheduled evidence
    tmp2 = tmp_path / "m"; tmp2.mkdir(); d2 = tmp2 / "docs"; write_prices(d2); gov(d2)
    r = SCH.run(d2, tmp2, trigger="workflow_dispatch", run_id="m", now=close_utc(DS[300]).replace(minute=40), fetch=fake_fetch(d2), out=d2 / "autopilot")
    assert r["health"]["consecutive_scheduled_market_days"] == 0


def test_interrupted_ledger_write_is_quarantined(docs, tmp_path):
    sched(docs, tmp_path, DS[300])
    p = docs / "autopilot/ledger.jsonl"
    with p.open("a") as f:
        f.write('{"seq": 999, "kind": "fill", "da')                     # crash mid-append
    r = sched(docs, tmp_path, DS[301])
    assert r["run"]["status"] == "completed" and Journal(p).verify()["ok"]
    assert list((docs / "autopilot").glob("ledger.jsonl.partial-*")) and r["run"]["notes"]


def test_interrupted_cycle_never_decides_twice(docs, tmp_path):
    sched(docs, tmp_path, DS[300])
    p = docs / "autopilot/ledger.jsonl"
    lines = p.read_text().splitlines(keepends=True)
    assert json.loads(lines[-1])["kind"] == "cycle"
    p.write_text("".join(lines[:-1]))                                     # orders written, cycle record lost
    st = json.loads((docs / "autopilot/state.json").read_text()); st["last_cycle"] = None; st["pending"] = []
    (docs / "autopilot/state.json").write_text(json.dumps(st))
    n_orders = len([r for r in ledger(docs) if r["kind"] == "order"])
    r = sched(docs, tmp_path, DS[300], minute=55)
    assert r["run"]["status"] == "recovered_interrupted"
    assert len([x for x in ledger(docs) if x["kind"] == "order"]) == n_orders
    r = sched(docs, tmp_path, DS[301])                                    # pending orders rebuilt from the ledger and filled
    assert r["run"]["fills"] == min(n_orders, 10)
    assert r["run"]["accounting"]["replay_matches_state"]


def test_accounting_mismatch_rebuilds_from_ledger_then_recovers(docs, tmp_path):
    sched(docs, tmp_path, DS[300]); sched(docs, tmp_path, DS[301])
    st = json.loads((docs / "autopilot/state.json").read_text()); st["cash"] += 5000
    (docs / "autopilot/state.json").write_text(json.dumps(st))
    r = sched(docs, tmp_path, DS[302])
    assert r["run"]["status"] == "halted" and any(x["kind"] == "reconcile" for x in ledger(docs))
    assert r["run"]["accounting"]["replay_matches_state"]
    assert sched(docs, tmp_path, DS[303])["run"]["status"] == "completed"


def test_auto_pause_after_three_halted_runs_cancels_orders_and_resume(docs, tmp_path):
    sched(docs, tmp_path, DS[300])
    assert open_orders(ledger(docs))
    for k in (301, 302, 303):
        sched(docs, tmp_path, DS[k], fetch=fake_fetch(docs, fail=True))
    st = json.loads((docs / "autopilot/state.json").read_text())
    assert st["auto_paused"]
    r = sched(docs, tmp_path, DS[304])
    assert r["run"]["status"] == "halted" and not open_orders(ledger(docs))   # stale orders cancelled, never filled late
    SCH.resume(docs, "reviewed: key restored", out=docs / "autopilot")
    assert sched(docs, tmp_path, DS[305])["run"]["status"] == "completed"


def test_kill_switch(docs, tmp_path, monkeypatch):
    sched(docs, tmp_path, DS[300])
    monkeypatch.setenv("AUTOPILOT_KILL_SWITCH", "true")
    r = sched(docs, tmp_path, DS[301])
    assert r["run"]["status"] == "halted" and r["run"]["fills"] == 0 and r["run"]["kill_switch"]
    assert not open_orders(ledger(docs))


def test_late_run_fills_at_the_first_open_after_the_decision_never_a_later_one(docs, tmp_path):
    sched(docs, tmp_path, DS[300])
    n = len(open_orders(ledger(docs)))
    r = Autopilot(docs, tmp_path, now=close_utc(DS[306]).replace(minute=40), out=docs / "autopilot").run()
    fills = [x["data"] for x in ledger(docs) if x["kind"] == "fill"]
    assert r["fills"] == min(n, 10)
    assert {f["execution_date"] for f in fills} == {DS[301]}
    assert len(fills) <= 10


def test_split_applied_only_when_second_source_confirms(docs, tmp_path):
    sched(docs, tmp_path, DS[300])
    sched(docs, tmp_path, DS[301])

    positions = ledger_state(ledger(docs), 1_000_000)["positions"]
    assert positions, "Expected at least one filled position"

    # Select an actually held security because the daily cap may exclude SPY.
    symbol = next(iter(positions))
    q0 = positions[symbol]

    p = docs / f"market/prices/{symbol}.json"
    d = json.loads(p.read_text())
    d["splits"] = [[DS[302], 2.0]]
    p.write_text(json.dumps(d))

    r = sched(docs, tmp_path, DS[302])
    assert r["run"]["status"] == "halted"
    assert "not confirmed" in " ".join(r["run"]["halts"])

    r = sched(
        docs,
        tmp_path,
        DS[303],
        fetch=fake_fetch(docs, split={symbol: (DS[302], 2.0)}),
    )

    updated_positions = ledger_state(ledger(docs), 1_000_000)["positions"]
    assert updated_positions[symbol] == pytest.approx(2 * q0)

    split_records = [x for x in ledger(docs) if x["kind"] == "split"]
    assert split_records[0]["data"]["symbol"] == symbol
    assert split_records[0]["data"]["confirmed_by"] == "tiingo split factor"


def test_pricebook_reads_splits(docs):
    p = docs / "market/prices/SPY.json"; d = json.loads(p.read_text()); d["splits"] = [[DS[10], 4.0]]; p.write_text(json.dumps(d))
    assert PriceBook(docs, ["SPY"], close_utc(DS[300])).splits["SPY"] == [(DS[10], 4.0)]


def test_watchdog_is_calendar_aware():
    from datetime import datetime, timezone
    t = lambda x: datetime.fromisoformat(x).replace(tzinfo=timezone.utc)
    # Friday 2026-12-11 session; Monday 2026-12-14 09:00 UTC: Friday's run must exist
    assert SCH.watchdog(["2026-12-11T21:45:00Z"], t("2026-12-14T09:00:00"))["ok"]
    assert not SCH.watchdog(["2026-12-10T21:45:00Z"], t("2026-12-14T09:00:00"))["ok"]
    # Christmas 2026 (Friday) is a holiday: on Monday 28th the last session is Thursday 24th (early close)
    r = SCH.watchdog(["2026-12-24T19:00:00Z"], t("2026-12-28T09:00:00"))
    assert r["ok"] and r["session"] == "2026-12-24"


def test_refuses_to_write_state_into_the_public_docs_folder(docs, tmp_path):
    with pytest.raises(SCH.PrivacyError):
        SCH.run(docs, tmp_path, trigger="schedule", now=close_utc(DS[300]), fetch=fake_fetch(docs), out=docs / "autopilot", require_private=True)
    r = SCH.run(docs, tmp_path, trigger="schedule", now=close_utc(DS[300]).replace(minute=40), fetch=fake_fetch(docs), out=tmp_path / "private", require_private=True)
    assert r["run"]["status"] == "completed" and not (docs / "autopilot").exists()


def test_public_log_summary_has_no_holdings_or_cash(docs, tmp_path):
    sched(docs, tmp_path, DS[300]); r = sched(docs, tmp_path, DS[301])
    s = json.dumps(SCH.public_summary(r))
    assert "cash" not in s and "SPY" not in s and "positions" not in s and r["run"]["fills"] > 0


def test_nyse_calendar_holidays_early_closes_and_dst():
    from compass.autopilot import sessions as S
    assert sorted(S.holidays(2026)) == ["2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
                                        "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25"]
    assert "2027-12-24" in S.holidays(2027) and "2027-07-05" in S.holidays(2027) and "2027-12-31" not in S.holidays(2027)
    assert "2022-01-01" not in S.holidays(2022) and not S.is_session("2025-01-09")          # Saturday New Year; Carter day
    assert S.early_close("2026-11-27") and S.early_close("2026-12-24") and not S.early_close("2027-12-23")
    assert S.close_time_utc("2026-03-06").hour == 21 and S.close_time_utc("2026-03-09").hour == 20      # DST from 8 March
    assert S.close_time_utc("2026-11-27").hour == 18
    assert S.sessions_between("2026-12-23", "2026-12-29") == ["2026-12-24", "2026-12-28", "2026-12-29"]
    from datetime import datetime, timezone
    assert S.last_completed_session(datetime(2026, 12, 26, 12, tzinfo=timezone.utc)) == "2026-12-24"


def test_provider_error_messages_never_contain_the_key(monkeypatch, tmp_path):
    from compass.autopilot import crosscheck as X
    from compass.providers import REGISTRY
    import compass.tiingo_budget as TB

    class R:
        status_code, headers = 401, {}
    monkeypatch.setenv("TIINGO_API_KEY", "sekret-123")
    monkeypatch.setattr(TB, "BUDGET", TB.Budget(tmp_path))
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    rows, errs = X.fetch(["SPY", "IEF"], "2026-12-11")
    assert rows == {} and errs and all("sekret" not in e for e in errs) and "quota or authorisation" in errs[-1]
    r = X.auth_check()
    assert r["ok"] is False and r["http_status"] == 401 and "sekret" not in json.dumps(r)


def test_outage_then_automatic_recovery_without_manual_action(docs, tmp_path):
    sched(docs, tmp_path, DS[300])
    assert sched(docs, tmp_path, DS[301], fetch=fake_fetch(docs, fail=True))["run"]["status"] == "halted"
    r = sched(docs, tmp_path, DS[302])
    assert r["run"]["status"] == "completed" and not r["health"]["auto_paused"]
