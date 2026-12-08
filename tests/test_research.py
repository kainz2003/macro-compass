"""Phase 5: research statistics, point-in-time data handling, walk-forward validation, governance."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from compass import stats


# ------------------------------------------------------------------ statistics
def test_newey_west_matches_iid_t_and_widens_under_autocorrelation():
    rng = np.random.default_rng(0)
    x = rng.normal(0.1, 1, 2000)
    nw = stats.newey_west_t(x, lags=0)
    assert nw["t"] == pytest.approx(x.mean() / (x.std(ddof=0) / math.sqrt(len(x))), rel=1e-6)
    ar = np.convolve(rng.normal(0.1, 1, 2012), np.ones(12) / 12, mode="valid")[:2000]      # overlapping 12-period means
    assert abs(stats.newey_west_t(ar, lags=11)["t"]) < abs(stats.newey_west_t(ar, lags=0)["t"]) * 0.6


def test_deflated_sharpe_penalises_many_trials():
    one = stats.deflated_sharpe(0.15, 240, 1, 0.0)["dsr"]
    many = stats.deflated_sharpe(0.15, 240, 200, 0.05 ** 2)["dsr"]
    assert one > 0.95 and many < one
    assert stats.deflated_sharpe(0.0, 240, 1, 0.0)["dsr"] == pytest.approx(0.5)


def test_pbo_near_half_for_noise_and_low_for_a_genuine_edge():
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.04, (480, 30))
    # pure noise: a full-sample "winner" exists by chance, so CSCV PBO sits well above zero (here ~0.27)
    p_noise = stats.pbo_cscv(noise, n_splits=10)["pbo"]
    edge = noise.copy()
    edge[:, 7] += 0.02                                      # one configuration is genuinely better throughout
    p_edge = stats.pbo_cscv(edge, n_splits=10)["pbo"]
    assert p_noise > 0.15 and p_edge < 0.05 and p_noise > p_edge + 0.15
    assert stats.pbo_cscv(noise[:50], n_splits=16)["pbo"] is None    # too short: reported unavailable


def _ar(seed, phi, T=300, K=20):
    g = np.random.default_rng(seed)
    e = g.normal(0, 0.03, (T + 20, K))
    x = np.zeros_like(e)
    for t in range(1, len(e)):
        x[t] = phi * x[t - 1] + e[t]
    return x[20:]


def test_reality_check_size_and_power():
    """Measured calibration (nominal 5%). RC is the primary multiple-testing control; SPA is reported but
    over-rejects on persistent series in small samples (~10-15% at AR 0.2-0.5, T=300), so it is not used
    alone for decisions."""
    for phi, rc_max, spa_max in ((0.0, 0.10, 0.10), (0.5, 0.12, 0.25)):
        r = [stats.spa_test(_ar(7000 + k, phi), reps=300, seed=k) for k in range(120)]
        assert np.mean([x["rc_p"] < 0.05 for x in r]) <= rc_max
        assert np.mean([x["spa_p"] < 0.05 for x in r]) <= spa_max
    alt = _ar(1, 0.2)
    alt[:, 3] += 0.008
    r = stats.spa_test(alt, reps=400)
    assert r["rc_p"] < 0.05 and r["spa_p"] < 0.05 and r["best_model"] == 3
    assert stats.spa_test(alt[:15], reps=50)["spa_p"] is None


def test_politis_white_block_tracks_persistence():
    assert stats.politis_white_block(_ar(3, 0.0, 600, 1)[:, 0]) < stats.politis_white_block(_ar(3, 0.7, 600, 1)[:, 0])


def test_block_bootstrap_ci_contains_mean_and_reports_short_samples():
    rng = np.random.default_rng(3)
    x = rng.normal(0.05, 1, 600)
    ci = stats.block_bootstrap_ci(x, reps=300)
    assert ci["lo"] < x.mean() < ci["hi"]
    assert stats.block_bootstrap_ci(x[:10])["lo"] is None


# ------------------------------------------------------------------ research data + engine
import json as _json
import pandas as _pd
from compass import config
from compass import research, research_data as rd


def test_parse_french_csv_sections_and_missing():
    txt = ("This file was created by CMPT_IND_RETS\n\n  Average Value Weighted Returns -- Monthly\n"
           ",Agric,Food \n192607,   2.37,   0.12\n192608,  -99.99,   2.65\n\n"
           "  Sum of BE / Sum of ME\n,Agric,Food \n1926,  0.50,  0.80\n1927, 0.55, 0.81\n")
    d = rd.parse_french_csv(txt)
    m = next(v for k, v in d.items() if "Monthly" in k)
    a = next(v for k, v in d.items() if "BE" in k)
    assert m.index.freqstr.startswith("M") and str(m.index[0]) == "1926-07"
    assert np.isnan(m.iloc[1, 0]) and m.iloc[1, 1] == 2.65
    assert a.index.freqstr.startswith("Y") and a.shape == (2, 2)


def test_alfred_yoy_is_point_in_time():
    obs = _pd.period_range("2000-01", "2001-03", freq="M")
    fr = _pd.DataFrame({"obs": obs, "value": np.arange(100.0, 100.0 + len(obs)),
                        "published": [o.to_timestamp(how="end") + _pd.Timedelta(days=15) for o in obs]})
    t = _pd.DatetimeIndex(["2001-01-31", "2001-02-28"])
    y = rd.yoy_as_of(fr, t)
    # at 2001-01-31 only Dec-2000 (value 111) is known: yoy vs Dec-1999 unavailable -> uses 2000-12 vs 1999-12 -> NaN
    assert np.isnan(y.iloc[0])
    # at 2001-02-28 Jan-2001 (112) is published (Feb 15); compares with Jan-2000 (100); Feb-2001 not yet known
    assert abs(y.iloc[1] - 12.0) < 1e-9


def test_regime_from_yoy_phases():
    g = _pd.Series(np.r_[np.full(80, 2.0), [1.0, 1.2, 1.5, 1.8], [3.0, 3.2, 3.5, 3.0, 2.8, 2.6]])
    r = rd.regime_from_yoy(g, _pd.Series(np.linspace(1, 20, len(g))))
    assert r.phase.iloc[83] == "Recovery" and r.phase.iloc[86] == "Expansion" and r.phase.iloc[-1] == "Slowdown"
    assert r.infl_dir.iloc[-1] == 1


def _synthetic(T=420, N=30, edge=0.0, seed=0):
    """Industry returns with persistent cross-sectional drift: edge > 0 plants real 12-1 momentum."""
    rng = np.random.default_rng(seed)
    mu = np.zeros((T, N))
    a = rng.normal(0, 1, N)
    for t in range(1, T):
        a = 0.97 * a + rng.normal(0, 0.25, N)
        mu[t] = a
    r = 0.005 + edge * mu + rng.normal(0, 0.05, (T, N))
    idx = _pd.period_range("1980-01", periods=T, freq="M")
    cols = [f"I{i}" for i in range(N)]
    sectors = [c for c, _, _ in config.SECTORS]
    sec = {c: sectors[i % len(sectors)] for i, c in enumerate(cols)}
    ph = np.array(["Recovery", "Expansion", "Slowdown", "Contraction"])[(np.arange(T) // 18) % 4]
    regime = _pd.DataFrame({"phase": ph, "infl_dir": 0}, index=idx)
    ds = {"returns": _pd.DataFrame(r, index=idx, columns=cols), "sector": sec, "source": "synthetic", "investable": False,
          "hash": rd.sha256(str(seed) + str(edge)), "factors": None, "bm_annual": None}
    return ds, regime


def test_walk_forward_purges_and_never_uses_test_rows(monkeypatch):
    configs = research.grid()
    assert len(configs) == 66 and all(abs(sum(c.values()) - 1) < 1e-9 for c in configs)
    assert research.purge_cut(200, 3) == 194
    idx = _pd.period_range("1990-01", periods=300, freq="M")
    icm = _pd.DataFrame(np.random.default_rng(1).normal(0, .1, (300, 66)), index=idx)
    seen = []
    orig = research.select
    monkeypatch.setattr(research, "select", lambda x, *a, **k: (seen.append(x.index[-1]), orig(x, *a, **k))[1])
    wf = research.walk_forward(icm, configs, config.INDUSTRY_WEIGHTS, h=3, end=280)
    starts = [_pd.Period(s["from"], "M") for s in wf["selections"]]
    assert wf["oos"].index.max() <= idx[279]                     # holdout rows untouched
    assert wf["oos"].index.min() == starts[0]
    assert max(seen) <= starts[-1] - 6                           # purge (h) + embargo (h) before the last test block
    assert all(p < starts[0] - 5 for p in seen[:len(research.SCHEMES) + 1])   # first refit sees no row within 6 months


def test_null_data_retains_production_weights(tmp_path):
    ds, regime = _synthetic(edge=0.0, seed=3)
    res = research.run(ds, regime, tmp_path / "out", holdout_months=120, registry_path=tmp_path / "out" / "registry.json")
    assert res["status"] == "complete" and res["decision"]["promote"] is False
    assert (tmp_path / "out" / "report_synthetic.md").exists()
    reg = _json.loads((tmp_path / "out" / "registry.json").read_text())
    assert reg["total_configurations_examined"] == 66 * len(research.SCHEMES)
    research.run(ds, regime, tmp_path / "out", holdout_months=120, registry_path=tmp_path / "out" / "registry.json")
    reg2 = _json.loads((tmp_path / "out" / "registry.json").read_text())
    assert len(reg2["entries"]) == 2 and reg2["entries"][0] == reg["entries"][0]   # append-only


def test_planted_momentum_is_detected(tmp_path):
    ds, regime = _synthetic(edge=0.01, seed=5)
    res = research.run(ds, regime, tmp_path, holdout_months=120)
    f = res["factor_report"]["factors"]["momentum"]["1"] if "1" in res["factor_report"]["factors"]["momentum"] else res["factor_report"]["factors"]["momentum"][1]
    assert f["mean_ic"] > 0.05 and f["t_hac"] > 3
    w = res["candidate"]["weights"]                              # noise factor (regime) is down-weighted; 1-SE rule stays near production
    assert w["regime"] < config.INDUSTRY_WEIGHTS["regime"] and w["momentum"] + w["trend"] >= 0.7
    assert res["holdout"]["ic_candidate"]["mean_ic"] > 0.03


def test_short_sample_is_inconclusive(tmp_path):
    ds, regime = _synthetic(T=90, seed=2)
    res = research.run(ds, regime, tmp_path)
    assert res["status"] == "insufficient" and res["decision"]["promote"] is False


# ------------------------------------------------------------------ governance
from compass import governance


def _data(day, w):
    return {"meta": {"generated": f"{day}T12:00Z", "price_asof": day},
            "portfolio": {"portfolios": {config.MODEL["paper"]["portfolio"]: {"positions": [{"proxy": k, "weight": v} for k, v in w.items()],
                                                                               "cash": round(1 - sum(w.values()), 6)}}}}


def test_paper_ledger_is_append_only_and_tamper_evident(tmp_path):
    p = tmp_path / "paper.json"
    assert governance.append_paper(_data("2026-12-07", {"XLK": 0.5, "XLE": 0.5}), p)["appended"]
    assert not governance.append_paper(_data("2026-12-20", {"XLF": 1.0}), p)["appended"]      # same month: frozen
    assert governance.append_paper(_data("2027-01-04", {"XLF": 1.0}), p)["appended"]
    led = _json.loads(p.read_text())
    assert [e["month"] for e in led["entries"]] == ["2026-12", "2027-01"]
    assert led["entries"][0]["weights"] == {"XLK": 0.5, "XLE": 0.5} and led["entries"][0]["model_version"] == config.MODEL["version"]
    assert governance.verify(led)[0]
    led["entries"][0]["weights"]["XLK"] = 0.9                                                  # rewrite history
    p.write_text(_json.dumps(led))
    st = governance.append_paper(_data("2027-02-01", {"XLB": 1.0}), p)
    assert not st["appended"] and "hash chain" in st["error"]
    assert len(_json.loads(p.read_text())["entries"]) == 2


def test_model_info_tracks_weight_changes(monkeypatch):
    h0 = governance.model_info()["weights_hash"]
    monkeypatch.setitem(config.INDUSTRY_WEIGHTS, "regime", 0.5)
    assert governance.model_info()["weights_hash"] != h0
    assert config.MODEL["auto_apply_research"] is False


def test_paper_track_replays_ledger(tmp_path):
    p = tmp_path / "paper.json"
    governance.append_paper(_data("2026-01-05", {"A": 1.0}), p)
    governance.append_paper(_data("2026-02-02", {"B": 1.0}), p)
    idx = _pd.bdate_range("2026-01-01", "2026-03-31")
    px = _pd.DataFrame({"A": np.linspace(100, 110, len(idx)), "B": 100.0}, index=idx)
    tr = governance.paper_track(px, p)
    assert tr["verified"] and tr["entries"] == 2 and tr["nav"][-1] > 1.0 and len(tr["periods"]) == 2
