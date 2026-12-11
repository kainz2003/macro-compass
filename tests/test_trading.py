"""Paper-trading foundation: paper-only enforcement, simulator, risk controls, decisions, engine, journal, evaluation."""
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from compass.trading import backtest, evaluate
from compass.trading.broker import LiveAccountRefused, Order, SimBroker, ib_commission
from compass.trading.decision import DecisionEngine
from compass.trading.engine import Engine
from compass.trading.ibkr import IBKRBroker
from compass.trading.journal import Journal
from compass.trading.risk import RiskLimits, RiskManager

NOW = datetime(2026, 12, 10, 16, 0, tzinfo=timezone.utc)


# ------------------------------------------------------------------ paper-only enforcement
class FakeIB:
    def __init__(self, accts):
        self.accts, self.c, self.disc = accts, False, False

    def isConnected(self):
        return self.c

    def connect(self, *a, **k):
        self.c = True

    def managedAccounts(self):
        return self.accts

    def disconnect(self):
        self.c, self.disc = False, True

    def reqMarketDataType(self, t):
        self.mdt = t


def test_ibkr_refuses_live_ports_and_live_accounts():
    with pytest.raises(LiveAccountRefused):
        IBKRBroker(port=7496)                                        # live TWS port
    with pytest.raises(LiveAccountRefused):
        IBKRBroker(port=4001)                                        # live Gateway port
    ib = FakeIB(["U1234567"])
    b = IBKRBroker(port=4002, ib=ib, module=object())
    with pytest.raises(LiveAccountRefused):
        b.connect()                                                  # live account on a paper port
    assert ib.disc
    ok = IBKRBroker(port=7497, ib=FakeIB(["DU999"]), module=object())
    ok.connect()
    assert ok.account_id == "DU999" and ok.ib.mdt == 3 and ok.mode == "paper"


def test_engine_refuses_non_paper_brokers(tmp_path):
    b = SimBroker()
    b.mode = "live"
    with pytest.raises(LiveAccountRefused):
        Engine(b, tmp_path, tmp_path / "s")


# ------------------------------------------------------------------ simulator and costs
def test_sim_broker_fills_costs_and_refuses_shorts_and_leverage():
    b = SimBroker(cash=10_000, prices={"AAA": (100.0, "t")}, slippage_bps=10)
    b.connect()
    o = b.place(Order("AAA", "BUY", 50))
    assert o.status == "filled" and b.fills()[0].price == pytest.approx(100.1)
    assert b.cash == pytest.approx(10_000 - 50 * 100.1 - 1.0)            # min USD 1 commission
    assert b.place(Order("AAA", "SELL", 60)).status == "rejected"         # no shorting
    assert b.place(Order("AAA", "BUY", 100)).status == "rejected"         # no leverage
    assert ib_commission(1000, 50) == 5.0 and ib_commission(10, 0.5) == pytest.approx(0.05)   # 1% cap on tiny trades
    lim = b.place(Order("AAA", "BUY", 1, order_type="LMT", limit_price=90))
    assert lim.status == "submitted" and b.cancel_all() == 1
    st = b.state()
    b2 = SimBroker()
    b2.restore(st)
    assert b2.positions()["AAA"].quantity == 50


# ------------------------------------------------------------------ risk
def _ctx(**kw):
    c = {"equity": 100_000, "positions": {}, "sector_of": {"AAA": "TECH", "BBB": "TECH"}, "currency_of": {}, "base": "USD", "price": 100.0, "quote_age_min": 5,
         "adv_value": 1e9, "trades_today": 0, "keys_today": set(), "expected_return": 0.10, "est_cost_pct": 0.002}
    return c | kw


def test_risk_limits_each_trip():
    rm = RiskManager(RiskLimits(max_position=0.10, max_sector=0.15))
    assert rm.check(Order("AAA", "BUY", 50, key="k"), _ctx()) == []
    assert any("position" in r for r in rm.check(Order("AAA", "BUY", 200, key="k"), _ctx()))
    assert any("sector" in r for r in rm.check(Order("AAA", "BUY", 90, key="k"), _ctx(positions={"BBB": 9000})))
    assert any("duplicate" in r for r in rm.check(Order("AAA", "BUY", 10, key="k"), _ctx(keys_today={"k"})))
    assert any("daily trade limit" in r for r in rm.check(Order("AAA", "BUY", 10, key="x"), _ctx(trades_today=10)))
    assert any("stale" in r for r in rm.check(Order("AAA", "BUY", 10, key="x"), _ctx(quote_age_min=90)))
    assert any("liquidity" in r for r in rm.check(Order("AAA", "BUY", 10, key="x"), _ctx(adv_value=None)))
    assert any("after costs" in r for r in rm.check(Order("AAA", "BUY", 10, key="x"), _ctx(expected_return=0.03)))
    # a risk-reducing sale passes exposure limits even when the book is over a limit
    assert rm.check(Order("AAA", "SELL", 100, key="s"), _ctx(positions={"AAA": 30_000})) == []


def test_halts(tmp_path):
    rm = RiskManager(state_dir=tmp_path)
    assert rm.halt_reasons(100, 100, 100, 0.5, True) == []
    assert any("daily loss" in r for r in rm.halt_reasons(97, 100, 100, 0.5, True))
    assert any("drawdown" in r for r in rm.halt_reasons(80, 80, 100, 0.5, True))
    assert any("stale" in r for r in rm.halt_reasons(100, 100, 100, 9, True))
    assert any("disconnected" in r for r in rm.halt_reasons(100, 100, 100, 0.5, False))
    rm.set_flag("KILL", True)
    assert rm.kill_switch() and "kill switch is on" in rm.halt_reasons(100, 100, 100, 0.5, True)
    rm.set_flag("KILL", False)
    assert not rm.kill_switch()


# ------------------------------------------------------------------ decisions
def _snap(**over):
    s = {"generated": NOW.isoformat(), "hash": "h", "sector_of": {"AAA": "TECH", "BBB": "ENRG", "CCC": "HLTH"},
         "companies": {"AAA": {"stance": "attractive", "expected_base": 0.15, "confidence": "high", "quality": "high", "value_per_share": 150},
                       "BBB": {"stance": "attractive", "expected_base": 0.15, "confidence": "medium", "quality": "moderate"},
                       "CCC": {"stance": "unattractive", "expected_base": -0.1, "confidence": "medium", "quality": "moderate"}},
         "theses": {}, "regime": {"growth": {"phase": "expansion"}}, "news": []}
    return s | over


ST = {"AAA": {"last": 100.0, "as_of": "2026-12-09", "vol": 0.25, "mom_12_1": 0.1, "adv_value": 1e9},
      "BBB": {"last": 50.0, "as_of": "2026-12-09", "vol": 0.3, "mom_12_1": -0.35, "adv_value": 1e9},
      "CCC": {"last": 20.0, "as_of": "2026-12-09", "vol": 0.2, "mom_12_1": 0.0, "adv_value": 1e9}}


def test_decisions_are_explained_and_news_alone_never_trades():
    D = {d.symbol: d for d in DecisionEngine().decide(_snap(), ST, {"CCC": 5000}, 100_000)}
    assert D["AAA"].action == "BUY" and 0 < D["AAA"].target_weight <= 0.10 and D["AAA"].reason and D["AAA"].stop
    assert D["BBB"].action == "NO_TRADE" and "momentum" in D["BBB"].reason
    assert D["CCC"].action == "SELL" and "unattractive" in D["CCC"].reason
    news = [{"title": "AAA recall", "importance": 3, "impact": {"direction": "negative"}, "companies": ["AAA"]}]
    D2 = {d.symbol: d for d in DecisionEngine().decide(_snap(news=news), ST, {}, 100_000)}
    assert D2["AAA"].action == "NO_TRADE" and "event risk" in D2["AAA"].reason
    good = [{"title": "AAA soars", "importance": 3, "impact": {"direction": "positive"}, "companies": ["CCC"]}]
    D3 = {d.symbol: d for d in DecisionEngine().decide(_snap(news=good), ST, {}, 100_000)}
    assert "CCC" not in D3                                            # positive news never creates a buy on an unattractive thesis
    D4 = DecisionEngine().decide(_snap(regime={"growth": {"phase": "contraction"}}), ST, {"AAA": 80_000}, 100_000)
    assert any(d.action == "HEDGE" for d in D4) and not any(d.action == "BUY" for d in D4)


def test_invalidated_thesis_triggers_sell():
    s = _snap(theses={"AAA": {"thesis": {"points": [], "invalidation": []}, "review": {"invalidated_by": ["the price exceeds the bull-case value"]}}})
    D = {d.symbol: d for d in DecisionEngine().decide(s, ST, {"AAA": 9000}, 100_000)}
    assert D["AAA"].action == "SELL" and "bull-case" in D["AAA"].reason


# ------------------------------------------------------------------ engine end to end (simulated)
def _docs(tmp_path: Path, generated: str) -> Path:
    d = tmp_path / "docs"
    (d / "companies").mkdir(parents=True)
    (d / "market/prices").mkdir(parents=True)
    (d / "companies/index.json").write_text(json.dumps({"generated": generated, "companies": _snap()["companies"]}))
    (d / "data.json").write_text(json.dumps({"stocks": [{"ticker": "AAA", "sector": "TECH"}, {"ticker": "BBB", "sector": "ENRG"}, {"ticker": "CCC", "sector": "HLTH"}]}))
    for sym, base, drift in (("AAA", 50, 0.002), ("BBB", 80, -0.002), ("CCC", 20, 0.0)):
        bars, p = [], base
        for i in range(300):
            p *= 1 + drift + (0.01 if i % 2 else -0.01)
            day = (NOW - timedelta(days=300 - i)).strftime("%Y-%m-%d")
            bars.append([day, p, p, p, p, p, 5_000_000])
        (d / f"market/prices/{sym}.json").write_text(json.dumps({"bars": bars}))
    return d


def test_engine_cycle_trades_within_limits_and_never_duplicates(tmp_path):
    docs = _docs(tmp_path, NOW.isoformat())
    b = SimBroker(cash=100_000)
    eng = Engine(b, docs, tmp_path / "paper", RiskManager(RiskLimits(max_quote_age_minutes=4320)), clock=lambda: NOW)
    r = eng.cycle()
    assert r["status"] == "ok" and [o["symbol"] for o in r["orders"]] == ["AAA"] and r["orders"][0]["status"] == "filled"
    r2 = eng.cycle()                                                   # same day: idempotency key blocks a second buy
    assert r2["orders"] == []
    kinds = {x["kind"] for x in eng.j.records()}
    assert {"snapshot", "reconcile", "decision", "order", "fill"} <= kinds and eng.j.verify()["ok"]
    dec = [x["data"] for x in eng.j.records("decision") if x["data"]["symbol"] == "AAA"][0]
    assert dec["snapshot"] and dec["reason"] and dec["invalidation"] is not None


def test_engine_halts_on_stale_data_and_kill_switch(tmp_path):
    docs = _docs(tmp_path, (NOW - timedelta(days=10)).isoformat())
    eng = Engine(SimBroker(), docs, tmp_path / "paper", clock=lambda: NOW)
    r = eng.cycle()
    assert r["status"] == "halted" and any("stale" in x for x in r["reasons"])
    docs2 = _docs(tmp_path / "x", NOW.isoformat())
    eng2 = Engine(SimBroker(), docs2, tmp_path / "p2", clock=lambda: NOW)
    eng2.risk.set_flag("KILL", True)
    assert eng2.cycle()["status"] == "halted"
    assert any(x["kind"] == "control" for x in eng2.j.records())


def test_journal_detects_tampering(tmp_path):
    j = Journal(tmp_path / "j.jsonl")
    for i in range(3):
        j.append("decision", {"i": i})
    assert j.verify() == {"ok": True, "records": 3}
    lines = (tmp_path / "j.jsonl").read_text().splitlines()
    lines[1] = lines[1].replace('"i":1', '"i":9')
    (tmp_path / "j.jsonl").write_text("\n".join(lines) + "\n")
    assert j.verify() == {"ok": False, "broken_at": 2}


# ------------------------------------------------------------------ evaluation and backtest
def test_metrics_and_round_trips():
    curve = [["2026-01-0%d" % i, v] for i, v in enumerate([100, 102, 101, 104, 103], start=1)]
    fills = [{"symbol": "A", "side": "BUY", "quantity": 10, "price": 10, "commission": 1, "time": "1", "regime": "expansion"},
             {"symbol": "A", "side": "SELL", "quantity": 10, "price": 12, "commission": 1, "time": "2", "regime": "expansion"},
             {"symbol": "B", "side": "BUY", "quantity": 10, "price": 10, "commission": 1, "time": "3"},
             {"symbol": "B", "side": "SELL", "quantity": 10, "price": 9, "commission": 1, "time": "4"}]
    m = evaluate.metrics(curve, fills, benchmark=[[d, 100 + i] for i, (d, _) in enumerate(curve)])
    assert m["total_return"] == pytest.approx(0.03) and m["round_trips"] == 2 and m["win_rate"] == 0.5
    assert m["profit_factor"] == pytest.approx((20 - 1 - 1) / (10 + 1 + 1)) and m["kind"] == "paper"
    assert "relative_return" in m and m["by_regime"]["expansion"]["trades"] == 1
    assert evaluate.metrics(curve[:2], [])["insufficient"]


def test_backtest_is_point_in_time_and_lagged():
    days = [(datetime(2026, 1, 1) + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(30)]
    prices = {"A": [(d, 100.0 + i) for i, d in enumerate(days)]}
    seen = []

    def sig(d, hist):
        seen.append(max(x for x, _ in hist["A"]) <= d)
        return {"A": 1.0} if d == days[5] else None
    r = backtest.run(prices, sig, days[0])
    assert all(seen)                                                   # the signal never saw a future price
    assert r["fills"][0]["time"] == days[6]                            # executed the next day, not at the signal close
    assert r["metrics"]["kind"] == "backtest" and "survivorship" in r["metrics"]["survivorship"]


# ------------------------------------------------------------------ strategy research
def _px(n_assets=8, months=150, seed=0, trend=None):
    import random
    rnd = random.Random(seed)
    out = {}
    for i in range(n_assets):
        p, rows = 100.0, []
        for m in range(months):
            d = f"{2005 + m // 12}-{m % 12 + 1:02d}-28"
            p *= 1 + (trend[i] if trend else 0.005) + rnd.gauss(0, 0.04)
            rows.append((d, p))
        out[f"S{i}"] = rows
    return out


def test_metrics_annualise_by_data_frequency():
    monthly = [[f"2020-{m:02d}-28", 100 * 1.01 ** m] for m in range(1, 13)]
    m = evaluate.metrics(monthly, [])
    assert m["periods_per_year"] == 12
    daily = [[(datetime(2020, 1, 1) + timedelta(days=i)).strftime("%Y-%m-%d"), 100 + i % 3] for i in range(30)]
    assert evaluate.metrics(daily, [])["periods_per_year"] == 252


def test_backtest_respects_the_ten_order_ceiling_and_cost_model():
    from compass.trading import research
    px = _px(n_assets=15, months=30)
    r = backtest.run(px, lambda d, h: {s: 1 / 15 for s in h} if d == px["S0"][13][0] else None, px["S0"][0][0],
                     cost_fn=research.sqrt_impact_cost({s: 1e6 for s in px}, {s: 0.02 for s in px}, spread_bps=10))
    by_day = {}
    for f in r["fills"]:
        by_day[f["time"]] = by_day.get(f["time"], 0) + 1
    assert max(by_day.values()) <= 10 and len(by_day) >= 2                  # the rest waits for the next period
    assert r["metrics"]["slippage_costs"] > 0
    c = research.sqrt_impact_cost({"X": 1e6}, {"X": 0.02}, spread_bps=10)("X", 100, 100.0, "d")
    assert c == pytest.approx(0.0005 + 0.02 * math.sqrt(1e4 / 1e6))


def test_walk_forward_never_selects_on_test_data(monkeypatch):
    from compass.trading import research
    px = _px(n_assets=6, months=170, seed=3, trend=[0.012, 0.0, 0.0, 0.0, 0.0, -0.005])
    calls = []
    orig = research._run

    def spy(prices, sig, start, end, **kw):
        calls.append((start, end, max(d for s in research._slice(prices, start, end).values() for d, _ in s)))
        return orig(prices, sig, start, end, **kw)
    monkeypatch.setattr(research, "_run", spy)
    wf = research.walk_forward(px, "2012-01-01", "2016-12-31", train_years=5, cands=research.candidates(tops=(2,), sizings=("equal",)))
    assert wf["folds"] and wf["oos"]["kind"] == "backtest"
    for f in wf["folds"]:
        y = int(f["years"][0])
        train_calls = [c for c in calls if c[1] == f"{y - 1}-12-31"]
        assert train_calls and all(c[2] <= f"{y - 1}-12-31" for c in train_calls)     # selection saw no test-year price
    assert wf["equal_weight"] is not None


def test_signal_attribution_and_rejection_analysis():
    from compass.trading import research
    px = _px(n_assets=8, months=60, seed=4)
    a = research.signal_attribution(px, "2006-01-01", "2009-12-31", top=3)
    assert set(a["contribution_to_sharpe"]) == {"momentum", "low_vol"}
    recs = [{"kind": "risk_rejection", "data": {"symbol": "A", "reasons": ["stale or missing price (90 min old; limit 30 min)"]}},
            {"kind": "decision", "data": {"action": "NO_TRADE", "reason": "valuation confidence low; event risk: high-importance negative news"}},
            {"kind": "halt", "data": {"reasons": ["broker disconnected"]}}, {"kind": "order", "data": {}}]
    r = research.rejection_analysis(recs)
    assert r["orders"] == 1 and r["reasons"]["risk: stale or missing"] == 1 and r["reasons"]["blocked: valuation confidence low"] == 1
    assert r["most_rejected"] == {"A": 1}
