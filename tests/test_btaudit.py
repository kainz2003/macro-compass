"""Phase 6B Part 1/6: backtest audit, cost runs, delisting handling, proxy extension, look-ahead and walk-forward."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from compass import btaudit as ba

ROOT = Path(__file__).parent.parent
M = pd.date_range("2020-01-31", periods=7, freq="ME")


def test_risk_metrics_drawdown_es_and_recovery():
    r = pd.Series([0.10, -0.20, 0.05, 0.10, 0.10, -0.01], index=M[1:])
    m = ba.risk_metrics(r)
    assert m["total_return"] == pytest.approx(np.prod(1 + r.values) - 1)
    assert m["max_drawdown"] == pytest.approx(-0.20)
    ep = m["max_drawdown_episode"]
    assert ep["trough"] == "2020-03-31" and ep["recovered"] == "2020-06-30" and ep["periods_to_recover"] == 3
    assert m["expected_shortfall_95"] <= m["var_95"] <= 0
    assert ba.risk_metrics(pd.Series([0.01]))["periods"] == 1


def test_cost_runs_monotone_and_break_even():
    rng = np.random.default_rng(1)
    g = pd.Series(0.01 + 0.03 * rng.normal(size=60), index=pd.date_range("2015-01-31", periods=60, freq="ME"))
    to = pd.Series(0.8, index=g.index)
    c = ba.cost_runs(g, to)
    cagr = [c[k]["cagr"] for k in ("0bp", "10bp", "25bp", "50bp")]
    assert all(b < a for a, b in zip(cagr, cagr[1:]))
    assert c["10bp"]["cost_drag_total"] == pytest.approx(60 * 0.8 * 0.001)
    be = c["break_even_bps"]
    net = g - to * be / 1e4
    assert abs((1 + net).prod() - 1) < 0.01
    assert ba.cost_runs(g, to * 0)["break_even_bps"] is None


def _pit():
    rets = pd.DataFrame({"A": [np.nan, 0.10, 0.05, 0.02], "B": [np.nan, 0.00, 0.20, np.nan], "C": [np.nan, -0.05, 0.01, 0.03]},
                        index=pd.date_range("2021-01-31", periods=4, freq="ME"))
    w = {"2021-01-31": {"A": 0.5, "B": 0.5}, "2021-03-31": {"A": 0.5, "C": 0.5}}
    return rets, w


def test_delisting_modes_and_sensitivity():
    rets, w = _pit()
    dl = {"B": ("2021-03-15", None)}                                   # delists inside March
    s = ba.delisting_sensitivity(w, rets, dl, cost_bps=0)
    tr = {k: v["total_return"] for k, v in s.items()}
    assert tr["last_price"] > tr["minus_30"] > tr["minus_100"]
    one = ba.simulate_pit(w, rets, dl, "minus_100", 0)
    assert one["delisting_events"][0]["return_used"] == pytest.approx((1.2) * 0 - 1)
    wa, wb = 0.5 * 1.10 / 1.05, 0.5 * 1.00 / 1.05                      # weights drift with February returns
    assert one["returns"]["net"].iloc[1] == pytest.approx(wa * 0.05 + wb * -1.0)
    prov = ba.simulate_pit(w, rets, {"B": ("2021-03-15", -0.10)}, "minus_100", 0)
    assert prov["delisting_events"][0]["source"] == "provider"


def test_simulation_refuses_missing_returns_and_non_pit_universe():
    rets, w = _pit()
    with pytest.raises(ValueError, match="missing return"):
        ba.simulate_pit({"2021-01-31": {"A": 0.5, "B": 0.5}}, rets, {}, cost_bps=0)   # B held into April: no price, no delisting record
    with pytest.raises(ValueError, match="not point in time"):
        ba.simulate_pit({"2021-03-31": {"B": 1.0}}, rets, {"B": ("2021-03-15", None)}, cost_bps=0)


def test_costs_charged_on_turnover():
    rets, w = _pit()
    a = ba.simulate_pit(w, rets, {"B": ("2021-03-15", None)}, "minus_30", 0)["returns"]
    b = ba.simulate_pit(w, rets, {"B": ("2021-03-15", None)}, "minus_30", 25)["returns"]
    assert (a["net"] - b["net"]).values == pytest.approx((a["turnover"] * 25 / 1e4).values)
    assert a["turnover"].iloc[0] == pytest.approx(1.0)


def test_lookahead_check():
    assert ba.lookahead_check(["2024-01-31"], {"2024-01-31": ["2023-12-31", "2024-01-15"]}) == []
    assert len(ba.lookahead_check(["2024-01-31"], {"2024-01-31": ["2024-01-31", None]})) == 2


def test_proxy_extension_is_labelled_and_gated():
    idx = pd.date_range("2000-01-31", periods=120, freq="ME")
    rng = np.random.default_rng(3)
    proxy = pd.Series(rng.normal(0.01, 0.04, 120), index=idx)
    actual = (proxy + rng.normal(0, 0.003, 120))[60:]
    r = ba.extend_with_proxy(actual, proxy, "French Oil")
    assert r["status"] == "extended" and r["proxy_periods"] == 60 and r["first_actual"] == str(idx[60].date())
    assert set(r["source"]) == {"actual", "proxy:French Oil"} and (r["source"][r["returns"].index >= idx[60]] == "actual").all()
    assert r["actual_only"]["periods"] == 60 and "not investable" in r["label"]
    noise = pd.Series(rng.normal(0.01, 0.04, 120), index=idx)
    assert ba.extend_with_proxy(actual, noise, "bad")["status"] == "rejected"
    assert ba.extend_with_proxy(actual[:10], proxy, "short")["status"] == "rejected"


def test_walk_forward_splits_never_overlap():
    d = list(range(100))
    s = ba.walk_forward(d, train=48, test=12, embargo=1)
    assert len(s) == 4
    for x in s:
        assert x["train"][1] < x["test"][0] - 1 + 1 and x["test"][0] - x["train"][1] == 2
    assert ba.PROSPECTIVE["prospective_start"] > ba.PROSPECTIVE["used_periods"][-1][1]


def test_audit_ci_reconciles_costs_on_real_backtest():
    p = ROOT / "docs/backtest.json"
    if not p.exists():
        pytest.skip("no backtest archive")
    bt = json.loads(p.read_text())
    a = ba.audit_ci(bt, "geo-5-conviction-monthly", "2024-12-09", "2026-12-07")
    assert a["costs"]["reconciles"]
    assert a["costs"]["sum_reported"] == pytest.approx(a["costs"]["total_turnover"] * 0.001, abs=1e-6)
    assert a["concentration"]["max_single_weight"] <= 0.25 + 1e-9
    assert 0 <= a["cash"]["avg_weight"] <= 1 and "reconstructed" in a["label"]
    assert a["rebalances_after_initial"] == a["trades_in_window"] - 1


def test_stock_cost_report_on_real_archive():
    p = ROOT / "docs/research/stock_backtest.json"
    if not p.exists():
        pytest.skip("no stock archive")
    r = ba.stock_cost_report(json.loads(p.read_text()))
    v = r["v2_equal"]["full"]
    assert v["0bp"]["cagr"] > v["10bp"]["cagr"] > v["25bp"]["cagr"]
    assert any(e["episode"].startswith("2020 COVID") for e in r["v2_equal"]["episodes"])


def test_selection_bias_on_real_backtest():
    p = ROOT / "docs/backtest.json"
    if not p.exists():
        pytest.skip("no backtest archive")
    bt = json.loads(p.read_text())
    s = ba.selection_bias(bt)
    assert s["variants"] == len(bt["runs"]) and 0 <= s["pbo"]["pbo"] <= 1 and 0 <= s["deflated_sharpe"]["dsr"] <= 1
    assert s["to"] <= bt["dates"][-1]                                       # no week labelled after the last price
