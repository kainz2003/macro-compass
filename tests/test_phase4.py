"""Phase 4: explanations, recommendations, portfolio construction and backtesting."""
import copy
import json

import numpy as np
import pandas as pd
import pytest

import build_data
from compass import config, explain, history
from tests.mock_data import mock_all, mock_geo, mock_sector_weights


def _country(**over):
    c = {"iso3": "USA", "etf": "SPY", "score": 60.0, "rank": 2, "coverage": 1.0, "phase": "Expansion", "quadrant": "Goldilocks",
         "infl_dir": -1, "s_growth": 70.0, "s_inflation": 40.0, "s_labor": 55.0, "s_lead": 65.0, "s_market": 50.0,
         "gdp_cur": 1.8, "gdp_next": 2.4, "gdp_trend": 2.0, "cpi_cur": 3.0, "cpi_next": 2.5, "unemp_cur": 4.2, "unemp_next": 4.5,
         "cli": 100.6, "cli_3m": 0.3, "cli_asof": "2026-10", "etf_trend": 0.05, "etf_12_1": 0.12,
         "tilts": {"TECH": 1.0, "UTIL": -2.0, "ENRG": 0.0, "FINL": 0.0}}
    c.update(over)
    return c


# ------------------------------------------------------------------ M1 explanations
def test_contributions_sum_to_score_minus_50_and_are_ranked():
    con = explain.contributions(_country())
    pts = [r["points"] for r in con]
    assert sum(pts) == pytest.approx(0.25 * 20 + 0.15 * -10 + 0.10 * 5 + 0.25 * 15 + 0.25 * 0)   # = 7.75
    assert con[0]["factor"] == "growth" and con[-1]["factor"] == "inflation"     # largest +, largest -
    assert con[0]["points"] == pytest.approx(5.0) and con[-1]["points"] == pytest.approx(-1.5)


def test_missing_factor_is_dropped_and_reweighted_not_guessed():
    con = explain.contributions(_country(s_lead=None))
    assert next(r for r in con if r["factor"] == "lead")["points"] is None
    assert next(r for r in con if r["factor"] == "growth")["points"] == pytest.approx(0.25 * 20 / 0.75, abs=0.005)


def test_indicator_directions():
    ind = {r["indicator"].split(" (")[0].split(" 2")[0]: r for r in explain.indicators(_country(), "USA", 2026)}
    assert ind["Real GDP growth"]["direction"] == "improving"            # 1.8 -> 2.4
    assert ind["CPI inflation"]["direction"] == "improving"              # 3.0 -> 2.5, closer to 2% target
    assert ind["Unemployment"]["direction"] == "deteriorating"           # rising
    assert ind["OECD leading indicator"]["direction"] == "improving"
    none = explain.indicators(_country(cli=None, cli_3m=None, unemp_next=None), "USA", 2026)
    assert all(r["direction"] is None for r in none if r["value"] is None)


def test_vs_previous_snapshot_and_implications():
    e = explain.explain_country(_country(), "USA", 2026, {"score": 55.0, "rank": 4, "phase": "Recovery", "s_growth": 60.0}, "2026-12-01")
    v = e["vs_previous"]
    assert v["score"] == 5.0 and v["rank"] == -2 and v["phase_changed"] and v["factors"]["growth"] == 10.0
    assert e["implications"]["asset_classes"]["Government bonds"] == 1          # Goldilocks mapping
    assert e["implications"]["sectors_favoured"] == ["TECH"] and e["implications"]["sectors_avoid"] == ["UTIL"]
    assert "largest support: growth (+5.0 pts)" in e["summary"]
    assert explain.explain_country(_country(), "USA", 2026)["vs_previous"]["available"] is False


def test_build_uses_previous_archived_snapshot(tmp_path, monkeypatch):
    imf, cli, fred, px, fund = mock_all()
    meta = {k: {"attempted_at": "x", "retrieved_at": "x"} for k in ("imf", "oecd_cli", "fred", "prices", "fundamentals")}
    meta["geo"] = {"cache": mock_geo()}
    monkeypatch.setattr(build_data, "gather", lambda demo, skip: ({**imf, "vintage": "World Economic Outlook (October 2026)"}, cli, fred, px, fund, meta))
    h = tmp_path / "h"
    prev = {"meta": {"generated": "2020-01-02T00:00Z", "sources": {}}, "regime": {},
            "countries": [{"iso3": "USA", "score": 10.0, "rank": 20, "phase": "Contraction"}], "sectors": [], "industries": [], "stocks": []}
    history.archive(prev, h)
    assert build_data.main(["--out", str(tmp_path / "d.json"), "--history-dir", str(h)]) == 0
    usa = next(c for c in json.loads((tmp_path / "d.json").read_text())["countries"] if c["iso3"] == "USA")
    assert usa["explain"]["vs_previous"]["date"] == "2020-01-02" and usa["explain"]["vs_previous"]["phase_from"] == "Contraction"


# ------------------------------------------------------------------ M2 recommendations
from compass import portfolio, recommend, scoring  # noqa: E402


def _scored():
    imf, cli, fred, px, fund = mock_all()
    _, ctx = scoring.us_macro(fred)
    cdf, regime = scoring.score_countries(imf["data"], cli, px, ctx, 2026)
    idf = scoring.score_industries(px, regime["global_tilts"], regime["global_infl_dir"])
    return cdf, idf, px, regime


def test_conviction_formula_and_levels():
    assert recommend.conviction(80.0, [True, True, True, True], 1.0) == (1.0, 1.0, "high")
    c, a, lvl = recommend.conviction(65.0, [True, False, True, None], 0.5)       # strength .5, agree 2/3, rel .5
    assert c == pytest.approx(0.5 * (0.5 + 0.5 * 2 / 3) * 0.75, abs=1e-4) and a == pytest.approx(0.667, abs=1e-3) and lvl == "medium"
    assert recommend.conviction(45.0, [False, False], 1.0)[2] == "none"           # below 50: no long conviction
    assert recommend.conviction(None, [True], 1.0) == (0.0, 0.0, "none")


def test_industry_score_preserves_existing_composite_without_geo():
    cdf, idf, px, regime = _scored()
    recs = recommend.industry_recs(idf, stocks=None)
    by = {r["etf"]: r for r in recs}
    for etf, row in idf.iterrows():
        assert by[etf]["score"] == pytest.approx(row.score, abs=1e-3)              # geo dropped -> composite unchanged
        assert by[etf]["components"]["geo_macro"] is None
        assert any("No geographic revenue data" in x for x in by[etf]["risks"])
    assert [r["rank"] for r in recs] == list(range(1, len(recs) + 1))
    assert recs == sorted(recs, key=lambda r: -r["score"])


def test_industry_geo_component_blends_and_needs_minimum_breadth():
    cdf, idf, px, regime = _scored()
    etfs = list(idf.index[:3])
    stocks = [{"ticker": f"T{i}", "industry_etf": e, "geo": {"status": "ok", "alignment": 40.0 + 10 * i, "coverage": 1.0}}
              for i, e in enumerate(etfs)]
    recs = {r["etf"]: r for r in recommend.industry_recs(idf, stocks)}
    hi = recs[etfs[2]]
    assert hi["components"]["geo_macro"] > 50
    assert hi["score"] == pytest.approx(0.8 * hi["components"]["composite"] + 0.2 * hi["components"]["geo_macro"], abs=1e-3)
    two = {r["etf"]: r for r in recommend.industry_recs(idf, stocks[:2])}             # below min breadth: ignored
    assert all(r["components"]["geo_macro"] is None for r in two.values())


def test_opportunities_use_local_cycle_and_diversified_top10():
    cdf, idf, px, regime = _scored()
    recs = recommend.industry_recs(idf)
    sw = mock_sector_weights()
    opps = recommend.opportunities(cdf, idf, px, recs, sector_weights=sw)
    etfc = {c[0]: c[3] for c in config.COUNTRIES}
    for o in opps:                                                    # materiality rule
        if o["proxy_type"] == "broad country ETF":
            assert sw[etfc[o["iso3"]]][o["sector"]] >= config.RECOMMEND["min_materiality"]
    assert len([o for o in opps if o["iso3"] == "USA"]) == len(idf)
    top = [o for o in opps if o["top10"]]
    assert len(top) == 10 and len({o["proxy"] for o in top}) == 10
    from collections import Counter
    assert max(Counter(o["iso3"] for o in top).values()) <= 2 and max(Counter(o["etf"] for o in top).values()) <= 3
    us = next(o for o in opps if o["iso3"] == "USA" and o["etf"] == "SMH")
    assert us["proxy"] == "SMH" and us["proxy_type"] == "industry ETF"
    cn = next(o for o in opps if o["iso3"] == "CHN" and o["etf"] == "FDN")
    assert cn["proxy"] == "KWEB" and cn["proxy_type"] == "country-industry ETF"
    broad = [o for o in opps if o["proxy_type"] == "broad country ETF"]
    for o in broad:                                                   # industry parts shrunk by materiality
        m = min(1, o["inputs"]["materiality"] / config.RECOMMEND["full_materiality"])
        assert o["inputs"]["materiality_factor"] == pytest.approx(m, abs=1e-3)
    assert broad and all(o["proxy"] == etfc[o["iso3"]] for o in broad)
    # local fit really is country-specific: same industry, different country tilts -> different fit
    fits = {o["iso3"]: o["inputs"]["fit_raw"] for o in opps if o["etf"] == "XOP"}
    exp = {iso: (cdf.loc[iso, "tilts"] or {}).get("ENRG", 0) + 0.5 * 1 * int(cdf.loc[iso, "infl_dir"]) for iso in fits}
    assert fits == pytest.approx(exp)
    t0 = top[0]
    assert t0["why"] and any("broad-market" in r for r in t0["risks"]) == (t0["proxy_type"] == "broad country ETF")


def test_no_sector_weights_means_no_broad_etf_ideas():
    cdf, idf, px, regime = _scored()
    opps = recommend.opportunities(cdf, idf, px, recommend.industry_recs(idf), sector_weights=None)
    assert {o["proxy_type"] for o in opps} <= {"industry ETF", "country-industry ETF", "regional industry ETF"}
    assert {o["iso3"] for o in opps} <= {"USA", "CHN", "EUR"}
    eu = [o for o in opps if o["proxy"] == "EUFN"]
    assert len(eu) == 3 and all(o["iso3"] == "EUR" and o["country"] == "Europe" for o in eu)   # one idea per industry, not 7
    members = [m for m in config.REGIONAL_ETFS["EUFN"]["members"]]
    assert eu[0]["components"]["country_macro"] == pytest.approx(float(np.mean([cdf.loc[m, "score"] for m in members])), abs=1e-3)


def test_opportunity_weights_reweight_missing_parts():
    o = recommend._wavg({"country_macro": 60.0, "local_fit": 40.0, "theme_price": None, "proxy_price": None},
                        config.RECOMMEND["opportunity_weights"])
    assert o == pytest.approx((0.35 * 60 + 0.30 * 40) / 0.65)


# ------------------------------------------------------------------ M3 portfolio construction
def _cand(i, score, conv, proxy=None, iso="USA", sector="TECH"):
    return {"id": f"C{i}", "etf": f"E{i}", "proxy": proxy or f"P{i}", "score": score, "conviction": conv, "iso3": iso,
            "sector": sector, "level": "high"}


def test_equal_weight_fills_slots_and_leaves_cash_for_weak_signals():
    cands = [_cand(i, 70 - i, 0.5, sector=f"S{i}", iso=f"C{i}") for i in range(4)] + [_cand(9, 52, 0.1)]   # last below min score
    pf = portfolio.build(cands, 5, "equal")
    assert [p["weight"] for p in pf["positions"]] == [0.2] * 4 and pf["cash"] == pytest.approx(0.2) and pf["unfilled_slots"] == 1


def test_conviction_weighting_scales_with_conviction_and_respects_caps():
    cands = [_cand(i, 80 - i, c, sector=f"S{i}", iso=f"C{i}") for i, c in enumerate([0.9, 0.45, 0.225, 0.1, 0.05])]
    pf = portfolio.build(cands, 5, "conviction")
    w = [p["weight"] for p in pf["positions"]]
    assert w[0] == pytest.approx(0.25)                  # 1.5x slot = 0.30, capped at 25% for N=5
    assert w[1] == pytest.approx(0.20) and w[2] == pytest.approx(0.10)
    assert pf["cash"] == pytest.approx(1 - sum(w)) and pf["cash"] > 0.3


def test_duplicate_instruments_merged_and_concentration_caps():
    cands = [_cand(0, 80, 0.5, proxy="EWJ", iso="JPN", sector="INDU"), _cand(1, 79, 0.5, proxy="EWJ", iso="JPN", sector="INDU"),
             _cand(2, 78, 0.5, proxy="X1", iso="USA", sector="TECH"), _cand(3, 77, 0.5, proxy="X2", iso="USA", sector="TECH"),
             _cand(4, 76, 0.5, proxy="X3", iso="USA", sector="TECH")]
    pf = portfolio.build(cands, 5, "equal")
    assert [p["proxy"] for p in pf["positions"]].count("EWJ") == 1 and pf["merged"][0]["id"] == "C1"
    assert pf["by_country"]["USA"] == pytest.approx(0.4, abs=1e-5) and pf["by_sector"]["TECH"] <= 0.4 + 1e-9
    assert sum(p["weight"] for p in pf["positions"]) + pf["cash"] == pytest.approx(1.0)


def test_portfolio_is_deterministic_on_ties():
    cands = [_cand(i, 70, 0.5, sector=f"S{i}", iso=f"C{i}") for i in (3, 1, 2)]
    a, b = portfolio.build(cands, 2, "equal"), portfolio.build(list(reversed(cands)), 2, "equal")
    assert a == b and [p["id"] for p in a["positions"]] == ["C1", "C2"]


# ------------------------------------------------------------------ M4 backtest engine
from compass import backtest  # noqa: E402


def _px(n=12, **paths):
    idx = pd.bdate_range("2026-01-05", periods=n)
    return pd.DataFrame({k: v for k, v in paths.items()}, index=idx, dtype=float)


def test_no_return_credited_before_the_trade_executes():
    # A jumps +50% ON the signal day and +20% ON the execution day; only the later +10% may be earned
    a = [100, 100, 150, 180, 198, 198]
    px = _px(6, A=a)
    sig_day = px.index[2]
    res = backtest.simulate(px, [(sig_day, {"A": 1.0}, {})], cost_bps=0, band=0)
    assert res["dates"][0] == str(px.index[3].date())                  # executes the next trading day
    assert res["nav"][-1] == pytest.approx(198 / 180)


def test_transaction_costs_turnover_and_band():
    px = _px(6, A=[100] * 6, B=[100] * 6)
    t = px.index
    res = backtest.simulate(px, [(t[0], {"A": 1.0}, {}), (t[2], {"A": 0.5, "B": 0.5}, {}), (t[3], {"A": 0.503, "B": 0.497}, {})],
                            cost_bps=10, band=0.005)
    p = res["periods"]
    assert p[0]["turnover"] == pytest.approx(1.0) and p[0]["cost"] == pytest.approx(0.001)
    assert p[1]["turnover"] == pytest.approx(1.0)                        # sell .5 A, buy .5 B
    assert p[2]["turnover"] == 0 and p[2]["weights"] == {"A": 0.5, "B": 0.5}      # 0.3% drift < 0.5% band: no trade
    assert res["nav"][-1] == pytest.approx((1 - 0.001) * (1 - 0.001))
    assert p[0]["ret"] == pytest.approx(-0.001)                          # period return is net of its entry cost


def test_cash_earns_risk_free_and_weights_drift():
    px = _px(4, A=[100, 100, 110, 121])
    rf = pd.Series(0.001, index=px.index)
    res = backtest.simulate(px, [(px.index[0], {"A": 0.5}, {})], rf_daily=rf, cost_bps=0, band=0)
    d2 = 0.5 * 0.10 + 0.5 * 0.001
    w_a = 0.5 * 1.1 / (1 + d2)                                           # drifted weight after day 2
    d3 = w_a * 0.10 + (1 - w_a) * 0.001
    assert res["nav"][-1] == pytest.approx((1 + d2) * (1 + d3))
    assert sum(res["periods"][0]["contrib"].values()) == pytest.approx(0.5 * 0.10 + w_a * 0.10 * (1 + d2), abs=1e-6)


def test_signals_ignore_prices_after_signal_date():
    imf, cli, fred, px, fund = mock_all()
    t = px.index[400]
    a = backtest.signals_at(t, px, cli, mock_sector_weights())
    px2 = px.copy()
    px2.iloc[401:] = px2.iloc[401:] * np.linspace(0.2, 5, len(px2) - 401)[:, None]   # rewrite the future
    b = backtest.signals_at(t, px2, cli, mock_sector_weights())
    assert [r["etf"] for r in a["industry"]] == [r["etf"] for r in b["industry"]]
    assert [o["id"] for o in a["geo"]] == [o["id"] for o in b["geo"]]
    assert a["industry"][0]["score"] == b["industry"][0]["score"]


def test_cli_publication_lag():
    s = pd.Series([99.0, 99.5, 100.0, 100.5], index=pd.period_range("2026-01", periods=4, freq="M"))
    got = backtest.cli_as_of({"USA": s}, pd.Timestamp("2026-04-14"), 45)["USA"]   # Feb ends 28 Feb + 45d = 14 Apr
    assert [str(p) for p in got.index] == ["2026-01", "2026-02"]
    assert backtest.cli_as_of({"USA": s}, pd.Timestamp("2026-02-01"), 45) == {}


def test_run_all_is_deterministic_and_reports_actual_period(tmp_path):
    imf, cli, fred, px, fund = mock_all()
    fred = {**fred, "DTB3": pd.Series(4.0, index=px.index), "DEXCAUS": pd.Series(1.35, index=px.index)}
    a = backtest.run_all(px, cli, fred, mock_sector_weights(), tmp_path)
    b = backtest.run_all(px, cli, fred, mock_sector_weights(), tmp_path)
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
    assert len(a["runs"]) == 16 and a["meta"]["first_trade"] == a["dates"][0]
    first_sig = pd.Timestamp(a["meta"]["first_signal"])
    assert len(px.loc[:first_sig]) > 252                                   # never signals without 12m of history
    r = a["runs"]["industry-5-equal-monthly"]
    assert all(set(p["weights"]) <= {etf for _, etf, _, _ in config.INDUSTRIES} for p in r["periods"])
    assert all(p["start"] > p["signal"] for p in r["periods"])             # trade strictly after signal
    q = a["runs"]["industry-5-equal-quarterly"]
    assert len(q["periods"]) < len(r["periods"])
    assert a["benchmarks"]["SPY"][0] == 1.0 and a["fx_cad_per_usd"][0] == 1.35 and a["cash_index"][-1] > 1
    assert a["archived"]["periods"] == 0


def test_archived_track_replays_recorded_weights(tmp_path):
    imf, cli, fred, px, fund = mock_all()
    for d in ("2026-10-01", "2026-10-15", "2026-11-02"):
        history.write_json_atomic(tmp_path / f"snapshots/2026/{d}.json",
                                  {"date": d, "portfolios": {"industry-5-equal": {"w": {"SMH": 0.5, "XLE": 0.5}, "cash": 0}}})
    history.write_json_atomic(tmp_path / "index.json", {"dates": ["2026-10-01", "2026-10-15", "2026-11-02"]})
    arc = backtest.archived_track(px, tmp_path)
    m = arc["runs"]["industry-5-equal-monthly"]
    assert arc["first"] == "2026-10-01" and [p["signal"] for p in m["periods"]] == ["2026-10-01", "2026-11-02"]
    assert m["periods"][0]["weights"] == {"SMH": 0.5, "XLE": 0.5}


def test_metrics():
    dates = [str(d.date()) for d in pd.bdate_range("2025-01-01", periods=253)]
    nav = list(np.linspace(1, 1.1, 253))
    m = backtest.metrics(nav, dates, bench=[1.0] * 253, rf_annual=0.0)
    assert m["total_return"] == pytest.approx(0.1) and m["max_drawdown"] == 0 and m["excess_cagr"] == pytest.approx(m["cagr"])
    dd = backtest.metrics([1, 1.2, 0.9, 1.0], dates[:4])
    assert dd["max_drawdown"] == pytest.approx(0.9 / 1.2 - 1)


# ------------------------------------------------------------------ UI metrics parity (Node)
import shutil, subprocess  # noqa: E402,E401
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_backtest_metrics_match_python():
    rng = np.random.default_rng(3)
    dates = [str(d.date()) for d in pd.bdate_range("2024-01-01", periods=500)]
    nav = list(np.cumprod(1 + rng.normal(0.0004, 0.01, 500)))
    bench = list(np.cumprod(1 + rng.normal(0.0003, 0.009, 500)))
    py = backtest.metrics(nav, dates, bench, rf_annual=0.0)
    r = subprocess.run([NODE, "-e", f"const M=require('./docs/js/analysis.js');console.log(JSON.stringify(M.btMetrics({json.dumps(dates)},{json.dumps(nav)},{json.dumps(bench)},null)))"],
                       capture_output=True, text=True, cwd=build_data.Path(build_data.__file__).parent, timeout=60)
    js = json.loads(r.stdout)
    for k in ("total_return", "cagr", "volatility", "sharpe", "max_drawdown", "excess_cagr"):
        assert js[k] == pytest.approx(py[k], abs=1e-4), k
    w = subprocess.run([NODE, "-e", "const M=require('./docs/js/analysis.js');console.log(JSON.stringify([M.windowIdx(['2024-01-01','2024-01-02','2024-01-03'],'2024-01-02','2024-01-09'),M.drawdown([1,1.2,0.9,null,1.3])]))"],
                       capture_output=True, text=True, cwd=build_data.Path(build_data.__file__).parent, timeout=60)
    win, dd = json.loads(w.stdout)
    assert win == [1, 2] and dd[2] == pytest.approx(0.9 / 1.2 - 1) and dd[3] is None and dd[4] == 0


def test_southeast_asia_member_maps_to_covered_members_only():
    from compass import geo
    assert geo.map_member("amat:SoutheastAsiaMember") == {"label": "Southeast Asia", "countries": ["IDN"], "mapping": "inferred"}
