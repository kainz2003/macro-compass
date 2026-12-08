"""Stage 6: macro allocation vs relative selection. Engines, combined allocation, attribution, look-ahead."""
import json

import numpy as np
import pandas as pd
import pytest

from compass import allocation, config, research_data as rd, separation as sp

from .sep_synth import make


@pytest.fixture(scope="module")
def planted():
    rets, f, ms = make(mom_edge=0.006, macro_edge=0.015, seed=1)
    return rets, f, ms, sp.prepare(rets, rd.F49_SECTOR, f, None, ms)


def test_macro_state_transitions():
    g = pd.Series(np.r_[np.full(80, 2.0), [1.0, 0.8, 0.6, 0.5, 0.4], [3.0, 3.5, 4.0, 4.5]], index=pd.period_range("1990-01", periods=89, freq="M"))
    ms = rd.macro_state(g, pd.Series(np.nan, index=g.index))
    assert ms.phase.iloc[84] == "Contraction" and ms.phase.iloc[-1] == "Expansion"
    assert ms.downgrade.iloc[81] == 1 and ms.downgrade.iloc[84] == 0 and ms.changed.iloc[85] == 1 and ms.changed.iloc[-1] == 0
    assert ms.quadrant.isna().all()                         # no inflation data -> no quadrant (never guessed)


def test_executor_matches_backtest_simulate(planted):
    *_, P = planted
    S, _ = sp.strategies(P)
    for k in ("production", "combined", "allocation_only"):
        chk = sp._check_against_simulate(S[k], P, sp.execute(S[k], P))
        assert chk["identical"] and chk["months_compared"] > 100, (k, chk)


def test_factorial_cells_separate_the_two_engines(planted):
    *_, P = planted
    S, _ = sp.strategies(P)
    contr = (P["ms"].phase == "Contraction")
    t_c, t_n = contr[contr].index[50], contr[~contr & P["ms"].phase.notna()].index[50]
    assert abs(S["selection_only"].loc[t_c].sum() - 1) < 1e-9                       # no macro: always fully invested
    assert abs(S["combined"].loc[t_c].sum() - 0.5) < 1e-9 and abs(S["combined"].loc[t_n].sum() - 1) < 1e-9
    a = S["allocation_only"].loc[t_n]                                                # no selection: every industry held
    assert (a > 0).sum() == P["alive"].loc[t_n].sum()
    for s in P["sectors"]:                                                           # equal weight within each sector
        w = a[[c for c in a.index if rd.F49_SECTOR[c] == s]]
        assert np.allclose(w[w > 0], w[w > 0].iloc[0])
    sel = S["selection_only"].loc[t_n]
    assert (sel > 0).sum() == sum(max(1, int(np.ceil(sp.SELECT_SHARE * len([c for c in sel.index if rd.F49_SECTOR[c] == s])))) for s in P["sectors"])
    # macro tilt moves sector budgets in the production direction
    ph = P["ms"].phase.loc[t_n]
    tl = __import__("compass.scoring", fromlist=["x"]).sector_tilts(ph, int(np.nan_to_num(P["ms"].infl_dir.loc[t_n])))
    budget = lambda W, s: W.loc[t_n, [c for c in W.columns if rd.F49_SECTOR[c] == s]].sum()  # noqa: E731
    hi, lo = max(tl, key=tl.get), min(tl, key=tl.get)
    assert budget(S["tilts_only"], hi) > budget(S["ew_industries"], hi) and budget(S["tilts_only"], lo) < budget(S["ew_industries"], lo)


def test_attribution_is_exact_and_isolates_engines(planted):
    *_, P = planted
    S, _ = sp.strategies(P)
    for k in ("selection_only", "allocation_only", "combined", "production"):
        A = sp.attribution(S[k], S["ew_industries"], P, sp.execute(S[k], P))
        assert A["check"].abs().max() < 1e-12
    held = sp.execute(S["selection_only"], P).held
    A = sp.attribution(S["selection_only"], S["ew_industries"], P, sp.execute(S["selection_only"], P))[held]
    assert A["cash_and_exposure"].abs().max() < 1e-12 and A["allocation"].abs().max() < 1e-12   # pure selection
    A = sp.attribution(S["exposure_only"], S["ew_industries"], P, sp.execute(S["exposure_only"], P))[held]
    assert A[["allocation", "selection", "interaction"]].abs().max().max() < 1e-12              # pure exposure


def test_no_look_ahead_in_signals_or_learned_tilts(planted):
    rets, f, ms, P = planted
    cut = rets.index[700]
    P2 = sp.prepare(rets.loc[:cut], rd.F49_SECTOR, f.loc[:cut], None, ms.loc[:cut])
    # scramble everything after the cut in the full data: decisions up to the cut must not change
    rng = np.random.default_rng(0)
    r3 = rets.copy()
    r3.loc[cut + 1:] = rng.normal(0, 0.2, r3.loc[cut + 1:].shape)
    m3 = ms.copy()
    m3.loc[cut + 1:, "phase"] = "Contraction"
    P3 = sp.prepare(r3, rd.F49_SECTOR, f, None, m3)
    for PP in (P2, P3):
        S, cache = sp.strategies(PP)
        L = sp._learned_tilts(PP)
        S0, _ = sp.strategies(P)
        assert np.allclose(S["combined"].loc[:cut].values, S0["combined"].loc[:cut].values)
        assert np.allclose(S["production"].loc[:cut].values, S0["production"].loc[:cut].values)
        assert np.allclose(L.loc[:cut].fillna(9).values, sp._learned_tilts(P).loc[:cut].fillna(9).values)
    # forecasts: a target that is pure future noise has no out-of-sample skill
    y = pd.Series(rng.normal(size=len(rets)), index=rets.index)
    r = sp.oos_r2(y, ms.phase, sp.window(rets.index, *sp.VALIDATION), 1)
    assert r["r2_oos"] < 0.02


def test_planted_effects_are_found_and_design_respected(planted, tmp_path):
    rets, f, ms, _ = planted
    res = sp.run(rets, rd.F49_SECTOR, f, None, ms, tmp_path, "synthetic", "x", tmp_path / "registry.json")
    assert res["status"] == "complete" and res["engine_check"]["identical"]
    assert res["engine_a"]["best_by_horizon"]["1"]["factor"] in ("momentum", "mom_trend") and res["engine_a"]["best_by_horizon"]["1"]["t_hac"] > 3
    h1 = {h["id"]: h for h in res["engine_b"]["hypotheses"]}
    assert h1["H1b"]["supported_horizons"] and h1["H1c"]["supported_horizons"]            # planted volatility / drawdown effect
    p = res["performance"]
    assert p["combined"]["validation"]["vol"] < p["selection_only"]["validation"]["vol"]
    assert p["combined"]["validation"]["avg_exposure"] < 1 and p["selection_only"]["validation"]["avg_exposure"] == 1
    assert p["selection_only"]["validation"]["sharpe"] > p["ew_industries"]["validation"]["sharpe"]
    assert res["windows"]["previously_examined"][0] == "2016-10" and res["windows"]["validation"][1] == "2016-09"
    assert res["sensitivity"]["n_overlays"] == 55 and res["attribution"]["combined"]["max_abs_residual"] < 1e-12
    reg = json.loads((tmp_path / "registry.json").read_text())
    assert reg["entries"][-1]["stage"] == "separation" and reg["entries"][-1]["promote"] is False
    assert (tmp_path / "report_separation_synthetic.md").read_text().startswith("# Macro allocation vs relative selection")


def test_null_data_does_not_recommend_separation(tmp_path):
    rets, f, ms = make(mom_edge=0.0, macro_edge=0.0, seed=4)
    res = sp.run(rets, rd.F49_SECTOR, f, None, ms, None, "synthetic")
    assert res["decision"]["recommendation"] == "inconclusive"
    assert res["sensitivity"]["reality_check_p"] > 0.05


def test_short_history_is_inconclusive():
    rets, f, ms = make(T=300, seed=2)
    res = sp.run(rets, rd.F49_SECTOR, f, None, ms, None, "synthetic")
    assert res["status"] == "insufficient" and res["decision"]["recommendation"] == "inconclusive"


def test_snapshot_roundtrip_and_tamper_detection(tmp_path):
    rets, f, ms = make(T=200, seed=3)
    macro = ms[["growth_yoy", "infl_yoy"]]
    bm = pd.DataFrame({"Food": [0.5, 0.6]}, index=pd.PeriodIndex(["1990", "1991"], freq="Y"))
    man = rd.save_snapshot(tmp_path, rets, f, bm, macro, {"test": True})
    s = rd.load_snapshot(tmp_path)
    assert np.allclose(s["returns"].values, rets.values, rtol=1e-5, equal_nan=True) and s["returns"].index.equals(rets.index)
    assert s["bm"].index.freqstr.startswith("Y") and set(man["files"]) == {"returns", "factors", "bm", "macro"}
    import gzip
    p = tmp_path / rd.SNAPSHOT_FILES["returns"]
    p.write_bytes(gzip.compress(gzip.decompress(p.read_bytes()).replace(b"0.0", b"0.1", 1)))
    with pytest.raises(ValueError):
        rd.load_snapshot(tmp_path)


def test_live_allocation_frozen_rules():
    rng = np.random.default_rng(0)
    idf = pd.DataFrame([{"etf": e, "name": n, "sector": s, "score": 50.0, "coverage": 1.0, "mom_12_1": rng.normal(0, .2),
                         "mom_6m": rng.normal(0, .1), "trend": rng.normal(0, .05)} for n, e, s, _ in config.INDUSTRIES]).set_index("etf")
    a = allocation.build(idf, {"us_phase": "Contraction", "us_infl_dir": 0})
    assert a["risk_appetite"]["equity"] == 0.5 and abs(a["portfolio"]["cash"] - 0.5) < 1e-4
    assert a["tilts"]["defensive"] > a["tilts"]["cyclical"] * 0.5
    b = allocation.build(idf, {"us_phase": "Expansion", "us_infl_dir": 0})
    assert b["risk_appetite"]["equity"] == 1.0 and abs(sum(p["weight"] for p in b["portfolio"]["positions"]) - 1) < 1e-4
    for s in {p["sector"] for p in b["portfolio"]["positions"]}:          # best relative score is picked in each sector
        top = idf[idf.sector == s].assign(r=allocation.relative_scores(idf)).r.idxmax()
        assert top in [p["proxy"] for p in b["portfolio"]["positions"] if p["sector"] == s]
    assert b["model"]["status"] == "paper" and all(p["why"] and p["risks"] for p in b["portfolio"]["positions"])
