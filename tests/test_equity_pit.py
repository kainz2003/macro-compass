"""Point-in-time macro store and the equity/sector forecasting engine (synthetic data; no network)."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from compass import equity_forecast as ef
from compass import pit


# ------------------------------------------------------------------ point-in-time store
def fake_get(url, params=None, timeout=60):
    p = params or {}
    if "stlouisfed" in url and p.get("output_type") == 4:          # ALFRED first releases (published with a lag, later revised)
        return json.dumps({"observations": [{"date": "2025-01-01", "value": "100", "realtime_start": "2025-02-14"},
                                             {"date": "2025-02-01", "value": "101", "realtime_start": "2025-03-14"},
                                             {"date": "2024-02-01", "value": "98", "realtime_start": "2024-03-14"}]})
    if "stlouisfed" in url:
        if p.get("series_id") == "BAMLH0A0HYM2":
            raise OSError("timeout")
        return json.dumps({"observations": [{"date": "2025-01-01", "value": "100.5"}, {"date": "2025-02-01", "value": "101.2"}, {"date": "2024-02-01", "value": "98"}]})
    if "ecb.europa.eu" in url:
        return "KEY,TIME_PERIOD,OBS_VALUE\nX,2025-01,2.7\nX,2025-02,2.6\n"
    return None


def test_store_keeps_first_releases_and_never_rewrites_vintages(tmp_path):
    r = pit.build(tmp_path, post=lambda u, b: [], get=fake_get, key="k", now="2025-04-01T00:00Z")
    assert "BAMLH0A0HYM2" in r["failed"] and r["ok"] >= 20
    st = json.loads((tmp_path / "research/pit/macro.json").read_text())
    cpi = st["series"]["CPILFESL"]
    assert cpi["vintage_method"] == "alfred_first" and ["2025-01-01", 100.0, "2025-02-14", 100.5] in cpi["obs"]
    ecb = st["series"]["ECB:ICP.M.U2.N.XEF000.4.ANR"]
    assert ecb["obs"][0][:3] == ["2025-01-01", 2.7, "2025-02-17"]        # month end + 17-day lag
    assert st["meta"]["status"]["BAMLH0A0HYM2"]["ok"] is False

    def later(url, params=None, timeout=60):                          # the source later revises ECB January to 2.9
        return "KEY,TIME_PERIOD,OBS_VALUE\nX,2025-01,2.9\nX,2025-02,2.6\n" if "ecb" in url else fake_get(url, params, timeout)
    pit.build(tmp_path, post=lambda u, b: [], get=later, key="k", now="2025-05-01T00:00Z")
    o = json.loads((tmp_path / "research/pit/macro.json").read_text())["series"]["ECB:ICP.M.U2.N.XEF000.4.ANR"]["obs"][0]
    assert o == ["2025-01-01", 2.7, "2025-02-17", 2.9]                  # first-recorded vintage kept; latest stored separately


def test_queries_never_see_unpublished_or_revised_data(tmp_path):
    pit.build(tmp_path, post=lambda u, b: [], get=fake_get, key="k", now="2025-04-01T00:00Z")
    P = pit.PIT(json.loads((tmp_path / "research/pit/macro.json").read_text()))
    assert P.last("CPILFESL", "2025-02-13") == ("2024-02-01", 98.0)      # January not yet published
    assert P.last("CPILFESL", "2025-02-14") == ("2025-01-01", 100.0)     # first print, not the revised 100.5
    assert P.yoy("CPILFESL", "2025-03-20") == pytest.approx((101 / 98 - 1) * 100)
    assert P.known("CPILFESL", "2020-01-01") == []


def test_keyless_mode_flags_missing_vintages(tmp_path):
    def csv_get(url, params=None, timeout=60):
        return "DATE,VAL\n2025-01-01,3.1\n" if "fredgraph" in url else fake_get(url, params, timeout)
    pit.build(tmp_path, post=lambda u, b: [], get=csv_get, key="", now="2025-04-01T00:00Z")
    s = json.loads((tmp_path / "research/pit/macro.json").read_text())["series"]["CPILFESL"]
    assert s["vintage_method"] == "lagged_latest" and s["obs"][0][2] == "2025-02-14"   # Jan 31 + 14-day lag


def test_monitor_derives_curve_liquidity_and_credit():
    def ser(vals, method="market", freq="D"):
        return {"vintage_method": method, "frequency": freq, "obs": [[d, v, d, v] for d, v in vals]}
    st = {"series": {"DGS10": ser([("2025-01-02", 4.0)]), "DGS3MO": ser([("2025-01-02", 4.5)]), "DGS2": ser([("2025-01-02", 4.2)]),
                     "BAMLH0A0HYM2": ser([("2024-09-01", 3.0), ("2025-01-02", 4.5)]),
                     "WALCL": ser([("2024-09-01", 7_000_000), ("2025-01-02", 6_800_000)]), "RRPONTSYD": ser([("2024-09-01", 300), ("2025-01-02", 100)]),
                     "WTREGEN": ser([("2024-09-01", 700_000), ("2025-01-02", 800_000)])}}
    m = pit.monitor(st, "2025-01-10")
    assert m["curve_10y_3m"] == pytest.approx(-0.5) and m["hy_oas_change_3m"] == pytest.approx(1.5)
    assert m["net_liquidity_bn"] == pytest.approx(6800 - 100 - 800)
    assert m["net_liquidity_change_3m_bn"] == pytest.approx(-200 + 200 - 100)


# ------------------------------------------------------------------ equity engine
def panel(n_assets=12, months=300, signal=0.0, seed=0):
    """monthly prices; with signal > 0 the 12-month forward return loads on a persistent, observable characteristic"""
    rng = np.random.default_rng(seed)
    idx = pd.period_range("1995-01", periods=months, freq="M")
    char = rng.normal(size=n_assets)
    lp = np.zeros((months, n_assets))
    for t in range(1, months):
        lp[t] = lp[t - 1] + 0.005 + signal * char / 12 + rng.normal(scale=0.05, size=n_assets)
    P = pd.DataFrame(np.exp(lp), index=idx, columns=[f"A{i}" for i in range(n_assets)])
    feats = ef.base_features(P)
    feats["char"] = pd.DataFrame(np.tile(char, (months, 1)) + rng.normal(scale=0.1, size=(months, n_assets)), index=idx, columns=P.columns)
    return P, feats


def test_baseline_uses_only_realised_returns():
    P, _ = panel()
    b = ef.baseline_frame(P)
    t = P.index[100]
    P2 = P.copy()
    P2.iloc[101:] *= 5                                                   # change the future
    assert ef.baseline_frame(P2).loc[t].equals(b.loc[t])


def test_walk_forward_trains_only_on_realised_targets(monkeypatch):
    P, f = panel(months=200)
    seen = []
    orig = ef.fit

    def spy(feats, target, base, months):
        seen.append(max(months))
        return orig(feats, target, base, months)
    monkeypatch.setattr(ef, "fit", spy)
    wf = ef.walk_forward(P, f)
    first = wf["pred"].index[0]
    assert seen[0] + 12 <= first                                         # last training month's target ends before the forecast date


def test_planted_signal_is_found_and_used():
    P, f = panel(signal=0.25, seed=1)
    ev = ef.evaluate(ef.walk_forward(P, f), f)
    assert ev["oos_r2_vs_baseline"] > 0 and ev["mean_rank_ic"] > 0.2 and ev["ic_t_annual"] > 2 and ev["model_used"] is True
    cur = ef.current(P, f, ev)
    hi = max(cur, key=lambda a: f["char"][a].iloc[-1])
    assert cur[hi]["basis"].startswith("model") and cur[hi]["expected_12m"] == cur[hi]["model_12m"]


def test_no_signal_falls_back_to_baseline():
    P, f = panel(signal=0.0, seed=2)
    ev = ef.evaluate(ef.walk_forward(P, f), f)
    assert ev["model_used"] is False
    cur = ef.current(P, f, ev)
    assert all(r["expected_12m"] == r["baseline_12m"] and r["basis"].startswith("baseline") for r in cur.values())


def test_risk_block_and_sensitivities():
    P, _ = panel(n_assets=1, months=200, seed=3)
    r = ef.risk_block(P["A0"])
    assert 0 < r["vol_ewma"] < 1 and r["cvar5_12m"] <= r["var5_12m"] < 0.5 and -1 < r["max_drawdown_10y"] <= 0
    d = np.log(P["A0"]).diff()
    s = ef.sensitivities(P["A0"], {"x": d * 0.5 + 0.0})
    assert s[0]["beta"] == pytest.approx(2.0, rel=1e-6)


def test_sector_inputs_from_french_and_bm_timing():
    idx = pd.period_range("2000-01", periods=60, freq="M")
    rets = pd.DataFrame({"Chips": 0.01, "Softw": 0.02, "Banks": 0.005, "Oil": -0.01}, index=idx)
    bm = pd.DataFrame({"Chips": [0.2, 0.4, 0.4, 0.4, 0.4], "Softw": [0.2, 0.4, 0.4, 0.4, 0.4], "Banks": [1.0] * 5, "Oil": [0.8] * 5},
                      index=pd.period_range("2000", periods=5, freq="Y"))
    P, f = ef.sector_inputs({"returns": rets, "bm_annual": bm})
    assert {"TECH", "FINL", "ENRG"} <= set(P.columns)
    assert f["log_bm"].loc[pd.Period("2001-06", "M"), "TECH"] == pytest.approx(math.log(0.2))   # 2001 value not public until July
    assert f["log_bm"].loc[pd.Period("2001-07", "M"), "TECH"] == pytest.approx(math.log(0.4))


def test_build_on_a_panel_writes_markets_and_carries_sector_model(tmp_path):
    P, _ = panel(n_assets=6, months=260, seed=4)
    isos = ["USA", "CAN", "JPN", "DEU", "BRA", "IND"]
    S = {f"YF:ETF{i}:{iso}": {"obs": [[str(t.to_timestamp(how="end").date()), float(v), "m"] for t, v in P[c].items()]} for i, (iso, c) in enumerate(zip(isos, P.columns))}
    S["OECD:CLI:USA"] = {"obs": [[str(t) + "-01", 100 + math.sin(k / 9), "o"] for k, t in enumerate(P.index)]}
    (tmp_path / "research/global").mkdir(parents=True)
    (tmp_path / "research/global/macro_panel.json").write_text(json.dumps({"series": S}))
    (tmp_path / "equity_forecasts.json").write_text(json.dumps({"meta": {"generated": "2026-11-01"}, "sectors": {"assets": {"TECH": {"expected_12m": 0.08}}, "backtest": {"model_used": False}}}))
    r = ef.build(tmp_path, today="2026-12-01")
    out = json.loads((tmp_path / "equity_forecasts.json").read_text())
    assert r["markets"] == 6 and out["markets"]["assets"]["USA"]["region"] == "United States"
    assert out["sectors"]["assets"]["TECH"]["expected_12m"] == 0.08 and out["sectors"]["carried_from"] == "2026-11-01"
    assert out["us_equity_risk_premium"]["available"] is False
