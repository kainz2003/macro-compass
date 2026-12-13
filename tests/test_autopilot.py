"""Autonomous paper portfolio: execution timing, accounting, idempotency, halts, dividends, signals, performance.
Synthetic prices only (deterministic)."""
import json
from datetime import date, timedelta

import numpy as np
import pytest

from compass.autopilot import config as C
from compass.autopilot import performance as P
from compass.autopilot import signals as S
from compass.autopilot.data import PriceBook, close_utc
from compass.autopilot.engine import Autopilot, ledger_state


def bdays(n, start=date(2024, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def write_prices(docs, n=420, retrieved="2030-01-01T00:00:00Z", divs=None, shock=None):
    rng = np.random.default_rng(7)
    ds = bdays(n)
    (docs / "market/prices").mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(C.symbols(C.load())):
        r = rng.normal(0.0003 + 0.0001 * (i % 5), 0.01, n)
        if shock and s in shock:
            r[-1] = shock[s]
        c = 50 * np.exp(np.cumsum(r))
        o = np.r_[c[0], c[:-1] * (1 + rng.normal(0, 0.002, n - 1))]
        bars = [[d, float(o[k]), float(max(o[k], c[k])), float(min(o[k], c[k])), float(c[k]), float(c[k]), 2e6] for k, d in enumerate(ds)]
        (docs / f"market/prices/{s}.json").write_text(json.dumps({"symbol": s, "retrieved_at": retrieved, "bars": bars, "dividends": (divs or {}).get(s, [])}))
    return ds


def gov(docs):
    (docs / "research").mkdir(exist_ok=True)
    (docs / "research/governance.json").write_text(json.dumps({"generated": "2024-01-01", "registry_chain_valid": True, "registry": {"rejected_or_locked": []}}))


def run(docs, tmp, d, replay=True, **kw):
    now = close_utc(d).replace(minute=45) if not kw.get("now") else kw["now"]
    return Autopilot(docs, tmp, now=now, replay=replay, out=docs / "autopilot").run()


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    write_prices(d)
    gov(d)
    return d


def test_orders_fill_at_next_open_and_reconcile(docs, tmp_path):
    ds = bdays(420)
    r1 = run(docs, tmp_path, ds[300])
    assert r1["status"] == "completed" and r1["orders"] > 5 and r1["fills"] == 0       # decided, nothing filled at the decision close
    st = json.loads((docs / "autopilot/state.json").read_text())
    assert st["positions"] == {} and st["cash"] == pytest.approx(1_000_000)
    r2 = run(docs, tmp_path, ds[301])
    assert r2["fills"] == r1["orders"]
    ap = Autopilot(docs, tmp_path, out=docs / "autopilot")
    fills = [r["data"] for r in ap.ledger.records("fill")]
    spy = next(f for f in fills if f["symbol"] == "SPY")
    bars = json.loads((docs / "market/prices/SPY.json").read_text())["bars"]
    assert spy["execution_date"] == ds[301] and spy["reference_price"] == pytest.approx(bars[301][1])          # next session open
    assert spy["price"] > spy["reference_price"] and spy["cost"] > 0                                          # spread + slippage paid
    rep = ledger_state(ap.ledger.records(), 1_000_000)
    assert rep["cash"] == pytest.approx(st2 := json.loads((docs / "autopilot/state.json").read_text())["cash"]) and rep["cash"] > 0
    nav = rep["cash"] + sum(q * json.loads((docs / f"market/prices/{s}.json").read_text())["bars"][301][4] for s, q in rep["positions"].items())
    assert json.loads((docs / "autopilot/latest.json").read_text())["nav"] == pytest.approx(nav)
    assert ap.ledger.verify()["ok"] and st2 > 0


def test_rerun_is_idempotent(docs, tmp_path):
    ds = bdays(420)
    run(docs, tmp_path, ds[300]); run(docs, tmp_path, ds[301])
    n_led = len((docs / "autopilot/ledger.jsonl").read_text().splitlines())
    n_jr = len((docs / "autopilot/journal.jsonl").read_text().splitlines())
    r = run(docs, tmp_path, ds[301])
    assert r["status"] == "already_completed" and r["fills"] == 0
    assert len((docs / "autopilot/ledger.jsonl").read_text().splitlines()) == n_led
    assert len((docs / "autopilot/journal.jsonl").read_text().splitlines()) == n_jr


def test_partial_bar_is_not_a_close(tmp_path):
    docs = tmp_path / "docs"
    ds = write_prices(docs, retrieved="2030-01-01T00:00:00Z")
    pb = PriceBook(docs, ["SPY"], close_utc(ds[-1]) - timedelta(hours=3))           # mid-session on the last day
    assert pb.last_date("SPY") == ds[-2]
    assert pb.open_after("SPY", ds[-2])[0] == ds[-1]                                  # today's open is executable


def test_stale_data_halts_without_orders(docs, tmp_path):
    ds = bdays(420)
    r = run(docs, tmp_path, ds[-1], replay=False, now=close_utc(ds[-1]) + timedelta(days=10))
    assert r["halts"] and "stale" in r["halts"][0] and r["orders"] == 0
    j = [json.loads(x) for x in (docs / "autopilot/journal.jsonl").read_text().splitlines()]
    assert j[-1]["status"] == "halted" and "halted" in j[-1]["summary"]               # a daily report is still written


def test_price_disagreement_and_tampering_halt(docs, tmp_path):
    ds = bdays(420)
    now = lambda d: close_utc(d) + timedelta(hours=1)
    run(docs, tmp_path, ds[-3], replay=False, now=now(ds[-3]))
    run(docs, tmp_path, ds[-2], replay=False, now=now(ds[-2]))
    spy = json.loads((docs / "market/prices/SPY.json").read_text())["bars"][-1][4]
    (docs / "market/quotes.json").write_text(json.dumps({"quotes": {"SPY": {"last": spy * 1.10, "bar_date": ds[-1]}}}))
    r = run(docs, tmp_path, ds[-1], replay=False, now=now(ds[-1]))
    assert any("disagree" in h for h in r["halts"]) and r["orders"] == 0
    p = docs / "autopilot/ledger.jsonl"
    lines = p.read_text().splitlines()
    rec = json.loads(lines[2]); rec["data"]["quantity"] = 1.0; lines[2] = json.dumps(rec)
    p.write_text("\n".join(lines) + "\n")
    st = docs / "autopilot/state.json"
    s = json.loads(st.read_text()); s["last_cycle"] = None; st.write_text(json.dumps(s))
    r2 = Autopilot(docs, tmp_path, now=now(ds[-1]), replay=False, out=docs / "autopilot").run()
    assert any("hash chain" in h for h in r2["halts"])


def test_dividends_credited_to_holders(tmp_path):
    docs = tmp_path / "docs"
    ds = bdays(420)
    write_prices(docs, divs={"SPY": [[ds[305], 1.5]]})
    gov(docs)
    for d in ds[300:307]:
        run(docs, tmp_path, d)
    ap = Autopilot(docs, tmp_path, out=docs / "autopilot")
    dv = [r["data"] for r in ap.ledger.records("dividend")]
    q = ledger_state(ap.ledger.records(), 1e6)["positions"]["SPY"]
    assert len(dv) == 1 and dv[0]["amount"] == pytest.approx(q * 1.5)


def test_limits_drawdown_and_locks(docs, tmp_path):
    ap = Autopilot(docs, tmp_path, out=docs / "autopilot")
    w = ap._limits({"SPY": 0.9, "EWJ": 0.5, "XLK": 0.3})
    assert w["SPY"] <= 0.45 and w["EWJ"] <= 0.15 and w["XLK"] <= 0.15
    ev = {"momentum_12_1": {"samples": 40, "t": 3.0, "posterior_ic": 0.03}, "trend_200": {"samples": 10, "t": 3.0, "posterior_ic": 0.03},
          "low_vol": {"samples": 40, "t": 3.0, "posterior_ic": 0.03}}
    v = S.validated(ev, {"low_vol"})
    assert v == {"momentum_12_1": 0.03, "trend_200": 0.0, "low_vol": 0.0}


def test_signal_evidence_uses_only_known_outcomes(tmp_path):
    docs = tmp_path / "docs"
    ds = write_prices(docs)
    pb = PriceBook(docs, list(C.UNIVERSE), close_utc(ds[-1]) + timedelta(hours=1))
    cl = {s: pb.closes(s) for s in C.UNIVERSE if pb.has(s)}
    D = ds[350]
    ev = S.evidence(cl, {}, ds, D)
    for e in ev.values():
        if e.get("last"):
            assert ds.index(e["last"]) + S.HORIZON <= ds.index(D)
    assert all(abs(e["posterior_ic"]) <= abs(e["mean_ic"] or 0) + 1e-12 for e in ev.values())   # shrinkage towards zero


def test_performance_statistics_and_gating():
    r = np.r_[np.full(30, 0.001)]
    assert P.stats(r)["reliable"] is False and "sharpe" not in P.stats(r)
    rng = np.random.default_rng(1)
    b = rng.normal(0.0004, 0.01, 300)
    p = 0.5 * b + rng.normal(0.0002, 0.002, 300)
    s = P.stats(p, 0.0, b)
    assert s["beta"] == pytest.approx(0.5, abs=0.05) and s["tracking_error"] > 0 and s["max_drawdown"] <= 0
    assert s["expected_shortfall_97_5"] > 0 and s["observations"] == 300


def test_forecasts_scored_only_after_horizon_and_full_replay(docs, tmp_path):
    ds = bdays(420)
    for d in ds[300:330]:
        run(docs, tmp_path, d)
    perf = json.loads((docs / "autopilot/performance.json").read_text())
    f = perf["forecasts"]
    assert f["scored"] > 0 and all(True for _ in [0])
    recs = [json.loads(x) for x in (docs / "autopilot/convictions.jsonl").read_text().splitlines()]
    late = [r for r in recs if ds.index(r["date"]) + 21 > 329]
    assert f["scored"] <= len(recs) - len(late)                                          # unmatured forecasts never scored
    assert perf["vs_primary"]["observations"] == 29 and perf["vs_primary"]["reliable"] is False
    assert "policy (passive)" in perf["curves"] and "active_vs_policy" in perf["attribution"]
    latest = json.loads((docs / "autopilot/latest.json").read_text())
    assert latest["mode"].startswith("historical replay") and latest["convictions"][0]["forecast_confidence"]
    c = latest["convictions"][0]
    for k in ("direction", "directional_conviction", "expected_return_annual", "holding_period", "downside_1m_5pct", "supporting", "conflicting",
              "invalidation", "regime", "forecast_confidence", "portfolio_suitability", "timestamp", "data_vintage"):
        assert k in c


def test_monitor_flags_volatility_scaled_moves(tmp_path):
    from compass.autopilot.monitor import build
    docs = tmp_path / "docs"
    ds = write_prices(docs, shock={"XLE": -0.09})
    pb = PriceBook(docs, C.symbols(C.load()), close_utc(ds[-1]) + timedelta(hours=1))
    m = build(docs, pb, ds[-1], close_utc(ds[-1]), C.load())
    assert any(f["symbol"] == "XLE" and f["kind"] == "move" for f in m["flags"]) and m["price_type"].startswith("end-of-day")


def test_pause_switch_blocks_orders(docs, tmp_path):
    (tmp_path / "autopilot.json").write_text(json.dumps({"paused": True}))
    r = run(docs, tmp_path, bdays(420)[300])
    assert r["orders"] == 0 and "paused" in r["halts"][0]
