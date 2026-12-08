"""Phase 6A: SEC point-in-time integrity, experimental factors, factor research, recommendation accuracy and the monthly
top-10 backtester. All data here are synthetic (tests/mock_data.py); nothing is empirical evidence."""
import json
import math
import shutil
import subprocess
from datetime import date

import numpy as np
import pandas as pd
import pytest

from compass import config, financials as fm, metrics as mt, stockresearch as sr, stockscore as ss

from .mock_data import mock_company_facts, mock_stock_dataset

NODE = shutil.which("node")


def H(item, kind, pts):
    """history item from [(end, filed, value)]"""
    obs = {}
    for e, f, v in pts:
        obs.setdefault(e, []).append([f, float(v), "10-Q", None, 0])
    return {item: {"kind": kind, "tags": ["x"], "obs": obs}}


# ------------------------------------------------------------------ total debt
def _debt(inst, tags):
    return mt.total_debt(inst, {k: {"tag": t} for k, t in tags.items()})


def test_total_debt_without_double_counting():
    T = {"debt_combined": "DebtLongtermAndShorttermCombinedAmount", "debt_long_term": "LongTermDebt", "debt_noncurrent": "LongTermDebtNoncurrent",
         "debt_current": "LongTermDebtCurrent", "short_borrowings": "ShortTermBorrowings"}
    # 1. a genuinely combined tag wins, even when LongTermDebt is also present; components only cross-check it
    d = _debt({"debt_combined": 130.0, "debt_long_term": 100.0, "debt_noncurrent": 90.0, "debt_current": 10.0, "short_borrowings": 30.0}, T)
    assert d["value"] == 130.0 and d["tags"] == ["DebtLongtermAndShorttermCombinedAmount"] and d["coverage"] == "complete" and not d["flags"]
    d = _debt({"debt_combined": 200.0, "debt_noncurrent": 90.0, "debt_current": 10.0}, T)
    assert d["value"] == 200.0 and d["flags"]                                         # inconsistent components are flagged
    # 2. components: non-current + current maturities + short-term borrowings; LongTermDebt is not added on top
    d = _debt({"debt_long_term": 100.0, "debt_noncurrent": 90.0, "debt_current": 10.0, "short_borrowings": 30.0}, T)
    assert d["value"] == 130.0 and d["coverage"] == "complete" and "LongTermDebt" not in d["tags"]
    # current maturities are never dropped just because LongTermDebt exists (the previous behaviour)
    d = _debt({"debt_long_term": 90.0, "debt_noncurrent": 90.0, "debt_current": 10.0}, T)
    assert d["value"] == 100.0 and d["coverage"].startswith("partial") and "short-term borrowings" in d["coverage"]
    # DebtCurrent already contains short-term debt: short-term borrowings are not added again
    d = _debt({"debt_noncurrent": 90.0, "debt_current": 25.0, "short_borrowings": 15.0}, T | {"debt_current": "DebtCurrent"})
    assert d["value"] == 115.0 and any("already includes" in f for f in d["flags"])
    d = _debt({"debt_noncurrent": 80.0}, {"debt_noncurrent": "LongTermDebtAndCapitalLeaseObligations"})
    assert d["value"] == 80.0 and "current maturities" in d["coverage"] and "finance leases included" in d["method"]
    # 3. LongTermDebt alone is not assumed to include current maturities
    d = _debt({"debt_long_term": 100.0, "debt_current": 10.0}, T)
    assert d["value"] is None and d["coverage"].startswith("ambiguous")
    d = _debt({"debt_long_term": 100.0, "short_borrowings": 5.0}, T)
    assert d["value"] == 105.0 and d["coverage"].startswith("partial") and d["tags"] == ["LongTermDebt", "ShortTermBorrowings"]
    assert _debt({}, {}) is None
    # an ambiguous total leaves debt-based metrics missing (never zero)
    m = mt.compute(mt.inputs_live({}, {}, {"status": "ok", "ttm": {k: {"value": v, "end": "2026-12-31"} for k, v in {"operating_income": 50.0, "da": 10.0, "revenue": 400.0}.items()},
                                           "instant": {"debt_long_term": {"value": 100.0, "end": "2026-12-31", "tag": "LongTermDebt"},
                                                       "debt_current": {"value": 10.0, "end": "2026-12-31", "tag": "LongTermDebtCurrent"},
                                                       "cash": {"value": 20.0, "end": "2026-12-31"}}, "history": {}}, None, {}))
    assert "net_debt_ebitda" not in m and "ebitda_ev" not in m


# ------------------------------------------------------------------ point-in-time availability, shares and market cap
def test_filings_are_usable_only_from_the_next_day_and_restatements_wait():
    h = H("net_income", "flow", [("2024-12-31", "2025-02-15", 100), ("2024-12-31", "2026-02-15", 80)])
    assert fm.as_of(h, "2025-02-15") == {}                                             # same day: not yet usable
    assert fm.as_of(h, "2025-02-16")["net_income"]["value"] == 100
    assert fm.as_of(h, "2026-02-15")["net_income"]["value"] == 100                     # restatement not yet filed
    assert fm.as_of(h, "2026-02-16")["net_income"]["value"] == 80


def test_point_in_time_shares_split_adjustment_and_market_cap():
    h = H("shares_outstanding", "instant", [("2023-01-31", "2023-02-20", 100e6), ("2023-04-30", "2023-05-20", 101e6),
                                             ("2023-07-31", "2023-08-20", 404e6)])      # 4-for-1 split on 2023-06-15
    splits = [("2023-06-15", 4.0)]
    a = fm.shares_as_of(h, "2023-06-30", splits)
    assert a["raw"] == 101e6 and a["value"] == 404e6 and a["split_factor"] == 4.0      # pre-split count on today's basis
    b = fm.shares_as_of(h, "2023-09-01", splits)
    assert b["value"] == 404e6 and not b["flags"]
    c = fm.shares_as_of(h, "2023-09-01", [])                                           # split not recorded: flagged, not hidden
    assert c["flags"] and "no recorded split" in c["flags"][0]
    mc = fm.market_cap_as_of(25.0, h, "2023-06-30", splits)
    assert mc["value"] == 25.0 * 404e6 and mc["shares_as_of"] == "2023-04-30"
    assert fm.market_cap_as_of(25.0, h, "2023-02-01", splits) is None                  # nothing filed yet
    assert fm.market_cap_as_of(None, h, "2023-09-01", splits) is None
    # weighted-average diluted shares are never used for market cap
    d = H("shares_diluted", "flow", [("2022-12-31", "2023-02-20", 99e6)])
    assert fm.market_cap_as_of(25.0, d, "2024-01-01") is None
    I = mt.inputs_pit(d, "2024-01-01", 25.0, {})
    assert I["mcap"] is None and "unavailable" in I["mcap_source"]


def test_cover_page_shares_are_extracted_with_accession_numbers():
    f = fm.extract(mock_company_facts("ABC", "Software - Application", 5e10), date(2027, 3, 1))
    obs = f["history"]["shares_outstanding"]["obs"]
    first = next(iter(obs.values()))[0]
    assert len(obs) > 10 and first[3] and first[3].startswith("0000-")                # filing date, value, form, accession
    assert f["instant"]["shares_outstanding"]["tag"] == "dei:EntityCommonStockSharesOutstanding"


# ------------------------------------------------------------------ archived fallback and history directory
def test_archived_history_is_used_when_the_download_fails_and_states_are_labelled():
    hist = fm.extract(mock_company_facts("ARC", "Packaged Foods", 3e10), date(2027, 3, 1))["history"]
    rows = [{"ticker": "ARC", "sector": "STAP", "industry": "Packaged Foods"}, {"ticker": "IFR", "sector": "STAP", "industry": "Packaged Foods"},
            {"ticker": "NON", "sector": "STAP", "industry": "Packaged Foods"}]
    sec = {"ARC": {"financials": {"status": "fetch_failed"}}, "IFR": {"financials": {"status": "not_available", "reason": "IFRS filer"}}}
    prov = {"IFR": {"returnOnEquity": 0.2, "marketCap": 1e10}}
    r = ss.build_live(rows, prov, prov, sec, {}, {}, {"ARC": hist}, "2027-03-01")
    assert r["ARC"]["data_state"]["state"] == "archived_annual"
    assert any(m["basis"] == "archived fiscal year" for m in r["ARC"]["metrics"] if m.get("basis"))
    assert r["IFR"]["data_state"]["state"] == "provider_fallback" and "IFRS" in r["IFR"]["data_state"]["reason"]
    assert r["IFR"]["confidence"]["components"]["data_state"] == 0.4
    assert r["NON"]["data_state"]["state"] == "missing"


def test_custom_history_directory_is_used_for_reading_and_writing(tmp_path):
    import build_data
    hd = tmp_path / "myhist"
    hd.mkdir()
    hist = fm.extract(mock_company_facts("AAPL", "Consumer Electronics", 3e12), date(2027, 3, 1))["history"]
    (hd / "fundamentals.json").write_text(json.dumps({"schema": 1, "companies": {"AAPL": {"currency": "USD", "history": hist}}}))
    data = {"stocks": [{"ticker": "AAPL", "sector": "TECH", "industry": "Consumer Electronics", "mom_12_1": 0.1, "mom_6m": 0.0}],
            "meta": {"generated": "2027-03-01T00:00Z"}}
    ctx = {}
    build_data._stock_v2(data, {}, {}, {"AAPL": {"financials": {"status": "fetch_failed"}}}, None, {}, ctx, hd)
    assert data["stocks"][0]["data_state_v2"] == "archived_annual" and "AAPL" in ctx["fundamentals"]
    from compass import history
    history.archive_fundamentals(hd, ctx["fundamentals"], "2027-03-01T00:00Z")
    assert json.loads((hd / "fundamentals.json").read_text())["companies"]["AAPL"]["history"]["revenue"]["obs"]


# ------------------------------------------------------------------ experimental factors
def test_experimental_factor_definitions():
    pts = lambda item, kind, vals: H(item, kind, [(f"{2021 + i}-12-31", f"{2022 + i}-02-15", v) for i, v in enumerate(vals)])  # noqa: E731
    h = {**pts("gross_profit", "flow", [40, 50]), **pts("net_income", "flow", [10, 12]), **pts("ocf", "flow", [8, 20]),
         **pts("assets", "instant", [100, 140]), **pts("goodwill", "instant", [5, 30])}
    h.update(H("shares_outstanding", "instant", [("2020-01-31", "2020-02-20", 100), ("2022-01-31", "2022-02-20", 110), ("2023-01-31", "2023-02-20", 121)]))
    I = mt.inputs_pit(h, "2023-03-01", 10.0, {})
    x = mt.experimental(I, "industrials")
    assert x["gross_profitability"]["value"] == pytest.approx(50 / 120)
    assert x["accruals"]["value"] == pytest.approx((12 - 20) / 120)
    assert x["asset_growth"]["value"] == pytest.approx(0.4) and x["asset_growth"]["acquisition_flag"]     # goodwill +25% of prior assets
    assert x["net_issuance_12m"]["value"] == pytest.approx(0.10)
    assert x["net_issuance_36m"]["value"] == pytest.approx(0.21)
    b = mt.experimental(I, "bank")
    assert {b[k]["status"] for k in ("gross_profitability", "accruals", "asset_growth")} == {"not_applicable"}
    assert "net_issuance_12m" in b
    assert mt.experimental(I, "reit")["gross_profitability"]["status"] == "not_applicable"
    # issuance is split-adjusted and distinct from stock-pay dilution (which uses diluted averages)
    h2 = H("shares_outstanding", "instant", [("2022-01-31", "2022-02-20", 100), ("2023-01-31", "2023-02-20", 200)])
    I2 = mt.inputs_pit(h2, "2023-03-01", 10.0, {}, [("2022-06-01", 2.0)])
    assert mt.experimental(I2, "software")["net_issuance_12m"]["value"] == pytest.approx(0.0)
    assert "dilution" not in mt.compute(I2)
    for k in mt.EXPERIMENTAL:                                      # never part of a stock-v2 composite
        assert all(k not in a["metrics"] for a in config.ARCHETYPES.values())


# ------------------------------------------------------------------ research statistics helpers
def test_forward_return_alignment_purge_and_holm():
    idx = pd.date_range("2020-01-31", periods=6, freq="ME")
    tr = pd.DataFrame({"A": [100, 110, 121, 133.1, np.nan, np.nan]}, index=idx)
    f1 = sr.fwd_returns(tr, list(idx), 1)
    assert f1.iloc[0, 0] == pytest.approx(0.10) and math.isnan(f1.iloc[3, 0]) and math.isnan(f1.iloc[5, 0])
    assert sr.fwd_returns(tr, list(idx), 3).iloc[0, 0] == pytest.approx(0.331)
    months = list(idx)
    assert sr.purge(months[:4], months, 2) == months[:2]
    adj = sr.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj["a"] == pytest.approx(0.03) and adj["c"] == pytest.approx(0.06) and adj["b"] == pytest.approx(0.06)
    seg = sr.segments(list(range(100)))
    assert len(seg["train"]) == 50 and len(seg["validation"]) == 25 and len(seg["holdout"]) == 25


# ------------------------------------------------------------------ end-to-end on synthetic data
@pytest.fixture(scope="module")
def planted():
    D = mock_stock_dataset(gamma=1.0, months=150, n_per_ind=6, delist="2019-06-30")
    return D, sr.run(D, None, "2013-01-31", "SYNTHETIC")


def test_planted_factor_is_validated_and_classes_are_reported(planted):
    D, r = planted
    F = r["factor_research"]["factors"]
    assert F["net_issuance_12m"]["classification"]["class"] == "validated"
    assert all(v["classification"]["class"] in ("promising", "validated", "inconclusive", "rejected") for v in F.values())
    v = F["net_issuance_12m"]["horizons"]["3"]
    assert v["validation"]["p_holm"] is not None and v["validation"]["p_holm"] >= v["validation"]["p"]
    assert r["meta"]["label"] == "SYNTHETIC" and "survivorship" in r["meta"]["universe_type"]
    assert any("Current-universe simulation" in x for x in r["meta"]["limitations"])


def test_null_factors_are_not_validated():
    D = mock_stock_dataset(gamma=0.0, months=150, n_per_ind=6, seed=3)
    r = sr.run(D, None, "2013-01-31", "SYNTHETIC")
    assert not [f for f, v in r["factor_research"]["factors"].items() if v["classification"]["class"] == "validated"]


def test_short_history_says_validation_is_not_possible():
    D = mock_stock_dataset(months=40, n_per_ind=5)
    r = sr.run(D, None, "2014-06-30", "SYNTHETIC")
    assert r["meta"]["status"] == "insufficient" and "need >= 36" in r["meta"]["reason"]


def test_no_look_ahead_in_historical_scores():
    D = mock_stock_dataset(months=60, n_per_ind=5, seed=5)
    cut = D["tr"].index[40]
    p1 = sr.build_panel(D, "2014-01-31")
    D2 = {**D, "tr": D["tr"].copy(), "close": D["close"].copy(), "histories": {}}
    D2["tr"].loc[cut + pd.Timedelta(days=1):] *= 3.0                    # change every future price ...
    D2["close"].loc[cut + pd.Timedelta(days=1):] *= 3.0
    for t, h in D["histories"].items():                                 # ... and add a wild filing dated after the cut
        D2["histories"][t] = fm.merge_history(h, {"net_income": {"kind": "flow", "tags": ["x"], "obs": {"2016-12-31": [[str((cut + pd.Timedelta(days=5)).date()), 1e15, "10-K", None, 0]]}}})
    p2 = sr.build_panel(D2, "2014-01-31")
    for t in [m for m in p1["months"] if m <= cut]:
        a, b = p1["frames"][t], p2["frames"][t]
        pd.testing.assert_series_equal(a.v2, b.v2)
        pd.testing.assert_series_equal(a.v1, b.v1)


def test_recommendation_accuracy_uses_completed_horizons_only(planted):
    D, r = planted
    a = r["accuracy"]["v2"]
    n = r["meta"]["n_months"]
    for h, x in a["horizons"].items():
        assert x["completed_months"] + x["incomplete_months"] == n
        assert x["completed_months"] == n - int(h)
    assert a["horizons"]["24"]["recommendations"] < a["horizons"]["1"]["recommendations"]
    assert all("missing_forward_price" in x for x in a["horizons"].values())    # reported, never silently dropped
    dl = D["universe"][0]["ticker"]                                              # delisted 2019-06-30 in this dataset
    before = [t for t in r["_backtest"]["months"] if t < "2019-06-30"]
    assert before and dl in D["tr"].columns and D["tr"][dl].loc["2019-07-31":].isna().all()
    assert set(a["deciles"]["3"]) == {str(i) for i in range(1, 11)} and "excess_vs_SPY" in a["horizons"]["3"]
    assert all(rec["model"].startswith("stock-v2") for rec in a["recent"])


def test_top10_construction_weights_and_macro_overlay(planted):
    D, r = planted
    B = r["_backtest"]
    eq = B["strategies"]["v2_equal"]
    starts = sorted({h[0] for h in eq["holdings"]})
    for s in starts[:20]:
        rows = [h for h in eq["holdings"] if h[0] == s]
        assert len(rows) == 10 and all(h[3] == pytest.approx(0.10) for h in rows) and sorted(h[4] for h in rows) == list(range(1, 11))
    cv = B["strategies"]["v2_conviction"]
    cap = config.PORTFOLIO["max_position"][10]
    for s in sorted({h[0] for h in cv["holdings"]}):
        rows = [h for h in cv["holdings"] if h[0] == s]
        assert len(rows) <= 10 and all(h[3] <= cap + 1e-9 for h in rows) and sum(h[3] for h in rows) <= 1 + 1e-4
    mac = B["strategies"].get("v2_macro_equal")
    assert mac is not None
    assert min(x for x in mac["exposure"] if x is not None) == pytest.approx(0.5)


def test_holdings_match_portfolio_returns_zero_costs_and_delisting(planted):
    D, r = planted
    B = r["_backtest"]
    eq = B["strategies"]["v2_equal"]
    months, ret, rf = B["months"], eq["ret"], B["rf"]
    for i in range(1, 60):
        rows = [h for h in eq["holdings"] if h[1] == months[i]]
        w = sum(h[3] for h in rows)
        contrib = sum((h[9] or 0.0) for h in rows)
        assert ret[i] == pytest.approx(contrib + (1 - w) * rf[i], abs=3e-5)       # zero costs: return = sum of contributions + cash
    assert all(t is None or t >= 0 for t in eq["turnover"]) and sum(t for t in eq["turnover"] if t) > 0
    assert r["meta"]["costs"] == "No trading costs assumed."
    dl = [h for s in B["strategies"].values() for h in s["holdings"] if h[10]]
    if dl:
        assert all("last price" in h[10] for h in dl)


def test_benchmarks_are_total_returns(planted):
    D, r = planted
    B = r["_backtest"]
    idx = pd.DatetimeIndex(B["months"])
    spy = np.array(B["benchmarks"]["SPY"][1:], dtype=float)
    raw = D["bench"]["SPY"].pct_change().reindex(idx).values[1:]
    assert len(spy) > 100 and np.allclose(spy, raw, atol=1e-6)
    # stock holding returns use dividend-adjusted closes: total return exceeds the price change
    h = B["strategies"]["v2_equal"]["holdings"][0]
    assert h[8] > h[7] / h[6] - 1


def test_attribution_and_strategy_set(planted):
    D, r = planted
    S = r["_backtest"]["strategies"]
    assert {"v1_equal", "v1_conviction", "v2_equal", "v2_conviction"} <= set(S)
    assert all(f"v2+{f}_equal" in S for f in mt.EXPERIMENTAL)
    assert "v2+promising_equal" in S and S["v2+promising_equal"]["factors"]
    a = S["v2_equal"]["attribution"]
    assert a["max_abs_residual"] < 1e-9 and abs(a["total"]["costs"]["annual"]) < 1e-12
    assert S["v1_equal"]["model_version"].startswith("stock-v1 (partial")


# ------------------------------------------------------------------ browser range logic (analysis.js) mirrors Python
def _node(js, tmp=None):
    import tempfile
    from pathlib import Path
    root = Path(__file__).parent.parent
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(js.replace("require('./docs/js/analysis.js')", "require(" + json.dumps(str(root / "docs/js/analysis.js")) + ")"))
    try:
        return json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, check=True).stdout)
    finally:
        Path(f.name).unlink()


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_date_range_rebasing_and_stats_match_python(planted):
    D, r = planted
    B = r["_backtest"]
    s = B["strategies"]["v2_equal"]
    js = f"""const M=require('./docs/js/analysis.js');const months={json.dumps(B['months'])},ret={json.dumps(s['ret'])},rf={json.dumps(B['rf'])},spy={json.dumps(B['benchmarks']['SPY'])};
    const rows={json.dumps(s['holdings'])};
    const sel=M.rangeSelect(months,'2015-02-10','2018-07-15');const st=M.rangeStats(ret,sel.i0,sel.i1,rf,spy);const nav=M.rebased(ret,sel.i0,sel.i1);
    const h=M.holdingsInRange(rows,sel.effStart,sel.effEnd);const c=M.consolidate(h);
    console.log(JSON.stringify({{sel,st,first:nav[0],last:nav[nav.length-1],n:nav.length,hmin:h.map(x=>x[0]).sort()[0],hmax:h.map(x=>x[1]).sort().pop(),
      cnt:h.length,cons:c.reduce((a,x)=>a+x.months,0),
      bad1:M.rangeSelect(months,'2018-01-01','2015-01-01').error,bad2:M.rangeSelect(months,'2030-01-01','2031-01-01').error,
      clip:M.rangeSelect(months,'1990-01-01','2035-01-01'),cad:M.toCAD([null,0.1,0.1],[1.0,1.0,1.1])}}))"""
    o = _node(js)
    assert o["sel"]["effStart"] == "2015-02-28" and o["sel"]["effEnd"] == "2018-06-30"     # first rebalance on/after, last valuation on/before
    assert o["first"] == 100 and o["n"] == o["sel"]["i1"] - o["sel"]["i0"] + 1
    assert o["st"]["total_return"] == pytest.approx(o["last"] / 100 - 1)
    assert o["hmin"] >= "2015-02-28" and o["hmax"] <= "2018-06-30" and o["cons"] == o["cnt"]
    assert o["bad1"] and o["bad2"] and o["clip"]["clipped"] and o["clip"]["effStart"] == B["months"][0]
    assert o["cad"][2] == pytest.approx(1.1 * 1.1 - 1)
    idx = pd.DatetimeIndex(B["months"])
    py = sr.perf_stats(pd.Series(s["ret"], index=idx, dtype=float).iloc[o["sel"]["i0"] + 1:o["sel"]["i1"] + 1],
                       pd.Series(B["rf"], index=idx, dtype=float), pd.Series(B["benchmarks"]["SPY"], index=idx, dtype=float))
    for k in ("total_return", "cagr", "vol", "sharpe", "sortino", "max_drawdown", "calmar", "win_rate"):
        assert o["st"][k] == pytest.approx(py[k], rel=1e-9, abs=1e-12), k
    assert o["st"]["beta"] == pytest.approx(py["beta"], rel=1e-9)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_holding_changes_mark_entries_and_exits():
    rows = [["2020-01-31", "2020-02-29", "A"], ["2020-01-31", "2020-02-29", "B"], ["2020-02-29", "2020-03-31", "A"], ["2020-02-29", "2020-03-31", "C"]]
    o = _node(f"const M=require('./docs/js/analysis.js');console.log(JSON.stringify(M.holdingChanges({json.dumps(rows)})))")
    assert o["status"] == ["entered", "entered", "held", "entered"] and o["exits"]["2020-02-29"] == ["B"]


# ------------------------------------------------------------------ corrections: frozen selection, industry neutrality, strategy variants
def test_holdout_returns_cannot_change_the_frozen_factor_set():
    D = mock_stock_dataset(gamma=1.0, months=150, n_per_ind=6, seed=11)
    p1 = sr.build_panel(D, "2013-01-31")
    fr1 = sr.factor_research(p1, D["tr"])
    val_end = pd.Timestamp(fr1["segments"]["validation"][1])
    rng = np.random.default_rng(0)
    D2 = {**D, "tr": D["tr"].copy(), "close": D["close"].copy()}
    after = D2["tr"].index > val_end
    shock = pd.DataFrame(np.cumprod(1 + rng.normal(-0.05, 0.2, (after.sum(), D2["tr"].shape[1])), axis=0), index=D2["tr"].index[after], columns=D2["tr"].columns)
    D2["tr"].loc[after] = D2["tr"].loc[after].values * shock.values             # wreck every holdout return
    D2["close"].loc[after] = D2["close"].loc[after].values * shock.values
    p2 = sr.build_panel(D2, "2013-01-31")
    fr2 = sr.factor_research(p2, D2["tr"])
    assert fr1["frozen"]["factors"] == fr2["frozen"]["factors"] and fr1["frozen"]["factors"]
    for f in mt.EXPERIMENTAL:
        assert fr1["factors"][f]["selection"] == fr2["factors"][f]["selection"]
        assert json.dumps(fr1["factors"][f]["selection_stats"], sort_keys=True, default=str) == json.dumps(fr2["factors"][f]["selection_stats"], sort_keys=True, default=str)
    h1 = fr1["factors"]["net_issuance_12m"]["horizons"][3]["holdout"]["mean_ic"]
    h2 = fr2["factors"]["net_issuance_12m"]["horizons"][3]["holdout"]["mean_ic"]
    assert h1 != h2                                                             # the holdout diagnostics did change ...
    assert fr1["frozen"]["frozen_at"] == str(val_end.date())                   # ... the frozen model did not


def test_frozen_combination_is_evaluated_once_and_labelled(planted):
    D, r = planted
    fz = r["factor_research"]["frozen"]
    assert fz["factors"] == r["meta"]["frozen_factors"] and fz["holdout_evaluation"]["evaluated_once"]
    assert set(fz["holdout_evaluation"]) >= {"validation (selection period, in-sample IC only)", "holdout (final, once)"}
    S = r["_backtest"]["strategies"]
    assert S["v2+promising_equal"]["factors"] == fz["factors"] == S["v2+promising_conviction"]["factors"]
    assert S["v2+promising_equal"]["selection_basis"] == "factors frozen on train + validation"
    # diagnostic class 'validated' never alters selection: every selected factor is in the frozen set and vice versa
    sel = {f for f, v in r["factor_research"]["factors"].items() if v["selection"]["selected"]}
    assert sel == set(fz["factors"])
    assert all(v["classification"]["selected_for_combination"] == v["selection"]["selected"] for v in r["factor_research"]["factors"].values())


def _frame(n=10, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for ind, arch, sec, base in (("Software - Application", "software", "TECH", 0.30), ("Packaged Foods", "staples", "STAP", 0.05)):
        for k in range(n):
            rows.append({"ticker": f"{ind[:3]}{k}", "industry": ind, "archetype": arch, "sector": sec, "x_gross_profitability": base + rng.normal(0, 0.02)})
    return pd.DataFrame(rows).set_index("ticker")


def test_industry_neutral_scores_remove_industry_level_differences():
    months = pd.date_range("2015-01-31", periods=40, freq="ME")
    rng = np.random.default_rng(1)
    frames, fwd = {}, {}
    for t in months:
        df = _frame(seed=int(t.month + t.year))
        frames[t] = df
        ind_ret = np.where(df.industry == "Software - Application", 0.03, -0.01)   # industry return gap, no stock-level signal
        fwd[t] = pd.Series(ind_ret + rng.normal(0, 0.005, len(df)), index=df.index)
    panel = {"months": list(months), "frames": frames}
    neu = sr.neutral_panel(panel, "gross_profitability")
    glob = sr.stacked(panel, "x_gross_profitability").apply(pd.to_numeric)
    F = pd.DataFrame(fwd).T
    g_ic, n_ic = sr._ic_rows(glob, F).mean(), sr._ic_rows(neu, F).mean()
    assert g_ic > 0.6 and abs(n_ic) < 0.15                                      # the global IC was an industry effect
    one = neu.iloc[0]
    assert abs(one[one.index.str.startswith("Sof")].median()) < 0.3 and abs(one[one.index.str.startswith("Pac")].median()) < 0.3


def test_applicability_coverage_and_small_peer_groups():
    df = _frame(n=6)
    banks = pd.DataFrame([{"ticker": f"BK{k}", "industry": "Banks - Regional", "archetype": "bank", "sector": "FINL", "x_asset_growth": 0.05 * k,
                           "x_gross_profitability": None} for k in range(6)]).set_index("ticker")
    df["x_asset_growth"] = np.linspace(0, 0.3, len(df))
    full = pd.concat([df, banks])
    z = sr.neutral_month(full, "asset_growth")
    assert z[banks.index].isna().all() and z[df.index].notna().all()           # inapplicable to banks: never scored
    panel = {"months": [pd.Timestamp("2020-01-31")], "frames": {pd.Timestamp("2020-01-31"): full}}
    assert sr.eligible_counts(panel, "asset_growth").iloc[0] == len(df)         # banks are not in the coverage denominator
    tiny = full.iloc[:3].copy()                                                 # 3 software firms, archetype-scope metric: no peers
    assert sr.neutral_month(tiny, "asset_growth").isna().all()
    iss = pd.DataFrame([{"ticker": f"T{k}", "industry": f"Ind{k}", "archetype": "industrials", "sector": "INDU" if k < 3 else "TECH",
                         "x_net_issuance_12m": 0.01 * k} for k in range(6)]).set_index("ticker")
    assert sr.neutral_month(iss, "net_issuance_12m").notna().all()              # universe-scope metric may use broader peers


def test_fama_macbeth_sector_fixed_effects_strip_sector_signals():
    months = pd.date_range("2015-01-31", periods=40, freq="ME")
    rng = np.random.default_rng(2)
    secs = pd.Series(["A"] * 15 + ["B"] * 15, index=[f"S{i}" for i in range(30)])
    x = pd.DataFrame({t: (secs == "A").astype(float) + rng.normal(0, 0.01, 30) for t in months}).T
    y = pd.DataFrame({t: (secs == "A") * 0.03 + rng.normal(0, 0.01, 30) for t in months}).T
    G = pd.DataFrame({t: secs for t in months}).T
    assert sr.fama_macbeth(y, {"factor": x})["t_hac"] > 5
    assert abs(sr.fama_macbeth(y, {"factor": x}, G)["t_hac"]) < 3


def test_equal_and_conviction_variants_share_signals_and_dates(planted):
    D, r = planted
    S = r["_backtest"]["strategies"]
    keys = {k.rsplit("_", 1)[0] for k in S}
    for k in keys:
        assert f"{k}_equal" in S and f"{k}_conviction" in S, k
    assert {"v2+promising", "v2_macro"} <= keys and all(f"v2+{f}" in keys for f in mt.EXPERIMENTAL)
    for k in ("v2+net_issuance_12m", "v2+promising", "v2_macro"):
        e, c = S[f"{k}_equal"], S[f"{k}_conviction"]
        assert e["factors"] == c["factors"] and e["macro"] == c["macro"] and e["label"].replace("equal", "") == c["label"].replace("conviction", "")
        de, dc = sorted({h[0] for h in e["holdings"]}), sorted({h[0] for h in c["holdings"]})
        assert set(dc) <= set(de)                                               # same rebalance dates (conviction may hold cash only)
        for d in dc[:12]:
            ce = {h[2]: h for h in e["holdings"] if h[0] == d}
            for h in (h for h in c["holdings"] if h[0] == d):
                if h[2] in ce:
                    assert h[5] == ce[h[2]][5] and h[4] == ce[h[2]][4]       # identical score and rank (same signal)
    sp = sr.strategies({"months": [], "frames": {}}, ["accruals"])
    assert sp["v2+promising_equal"]["score"] is sp["v2+promising_conviction"]["score"]
    mac = S["v2_macro_conviction"]
    assert min(x for x in mac["exposure"] if x is not None) < 0.6               # the macro cut applies to conviction weights too


# ------------------------------------------------------------------ refinements: inception, issuance windows, acquisitions, v1 conviction
def test_frozen_combination_has_no_pre_freeze_holdings_or_returns(planted):
    D, r = planted
    B = r["_backtest"]
    frz = r["factor_research"]["frozen"]["frozen_at"]
    months = B["months"]
    for meth in ("equal", "conviction"):
        s = B["strategies"][f"v2+promising_{meth}"]
        assert s["frozen_at"] == frz and s["inception"] == min(m for m in months if m >= frz)
        assert s["first_return_month"] == months[months.index(s["inception"]) + 1]
        assert all(h[0] >= s["inception"] for h in s["holdings"]) and min(h[0] for h in s["holdings"]) == s["inception"]
        pre = [x for m, x in zip(months, s["ret"]) if m <= s["inception"]]
        assert all(x is None for x in pre)                                  # no return before it could be constructed
        post = [x for m, x in zip(months, s["ret"]) if m > s["inception"]]
        assert post[0] is not None
        assert s["stats_full"]["months"] == sum(x is not None for x in s["ret"]) == len(post)
    v2 = B["strategies"]["v2_equal"]                                        # independently specified models keep full history
    assert v2["inception"] == months[0] and v2["ret"][1] is not None
    assert all(B["strategies"][f"v2+{f}_equal"]["inception"] == months[0] for f in mt.EXPERIMENTAL)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_strategy_range_starts_at_inception():
    months = [f"2020-{m:02d}-28" for m in range(1, 13)]
    o = _node(f"""const M=require('./docs/js/analysis.js');const m={json.dumps(months)};
      console.log(JSON.stringify({{a:M.strategyRange(m,'2020-01-01','2020-12-31','2020-06-28'),b:M.strategyRange(m,'2020-08-01','2020-12-31','2020-06-28'),
      c:M.strategyRange(m,'2020-01-01','2020-03-31','2020-06-28'),d:M.strategyRange(m,'2020-01-01','2020-12-31',null)}}))""")
    assert o["a"]["effStart"] == "2020-06-28" and o["a"]["inceptionApplied"]
    assert o["b"]["effStart"] == "2020-08-28" and not o["b"]["inceptionApplied"]
    assert "starts on 2020-06-28" in o["c"]["error"] and o["d"]["effStart"] == "2020-01-28"


def test_issuance_measurement_windows():
    win = config.STOCK_V2["issuance"]
    sp_ = lambda pts: H("shares_outstanding", "instant", [(e, f, v) for e, f, v in pts])  # noqa: E731
    ok = sp_([("2020-01-31", "2020-02-20", 100), ("2022-01-31", "2022-02-20", 110), ("2023-01-31", "2023-02-20", 121)])
    x = mt.experimental(mt.inputs_pit(ok, "2023-03-01", 10.0, {}), "industrials")
    assert x["net_issuance_12m"]["value"] == pytest.approx(0.10) and abs(x["net_issuance_12m"]["elapsed_months"] - 12) < 0.5
    assert x["net_issuance_36m"]["value"] == pytest.approx(0.21) and abs(x["net_issuance_36m"]["elapsed_months"] - 36) < 0.5
    # stale current count: latest count is 14 months old at the scoring date
    stale_now = sp_([("2020-01-31", "2020-02-20", 100), ("2022-01-31", "2022-02-20", 110)])
    x = mt.experimental(mt.inputs_pit(stale_now, "2023-03-31", 10.0, {}), "industrials")
    assert x["net_issuance_12m"]["value"] is None and "months old" in x["net_issuance_12m"]["note"]
    assert x["net_issuance_12m"]["status"] == "missing" and win["max_current_age_months"] == 6
    # stale historical count: the only earlier count is 30 months back -> no 12-month figure (never relabelled)
    stale_then = sp_([("2020-07-31", "2020-08-20", 100), ("2023-01-31", "2023-02-20", 121)])
    x = mt.experimental(mt.inputs_pit(stale_then, "2023-03-01", 10.0, {}), "industrials")
    assert x["net_issuance_12m"]["value"] is None and x["net_issuance_12m"]["elapsed_months"] == pytest.approx(30, abs=0.5)
    assert x["net_issuance_36m"]["value"] is None                         # 30 months is also not 36
    # split adjustment and filing availability are preserved
    sp2 = sp_([("2022-01-31", "2022-02-20", 100), ("2023-01-31", "2023-02-20", 200)])
    assert mt.experimental(mt.inputs_pit(sp2, "2023-03-01", 10.0, {}, [("2022-06-01", 2.0)]), "software")["net_issuance_12m"]["value"] == pytest.approx(0.0)
    assert mt.experimental(mt.inputs_pit(sp2, "2023-02-20", 10.0, {}, [("2022-06-01", 2.0)]), "software").get("net_issuance_12m", {}).get("value") is None


def test_asset_growth_acquisition_sensitivity_is_reported_separately():
    months = pd.date_range("2015-01-31", periods=40, freq="ME")
    rng = np.random.default_rng(4)
    frames, fwd = {}, {}
    for t in months:
        df = _frame(n=10, seed=int(t.month + 13 * t.year))
        ag = rng.normal(0.05, 0.03, len(df))
        acq = np.zeros(len(df), bool)
        acq[:4] = True
        ag[:4] = 0.6                                                        # acquirers: high asset growth ...
        df["x_asset_growth"], df["acq_flag"] = ag, acq
        df = df.drop(columns=["x_gross_profitability"])
        frames[t] = df
        fwd[t] = pd.Series(np.where(acq, -0.04, 0.0) + rng.normal(0, 0.01, len(df)), index=df.index)   # ... then lag
    panel = {"months": list(months), "frames": frames}
    F = pd.DataFrame(fwd).T
    fw = {h: F for h in sr.HORIZONS}
    seg = sr.segments(list(months))
    neu = sr.neutral_panel(panel, "asset_growth")
    a = sr.acquisition_sensitivity(panel, fw, seg, list(months), neu, sr.eligible_counts(panel, "asset_growth").replace(0, np.nan))
    d = a["difference"][1]
    assert a["flagged_share"] == pytest.approx(0.2) and a["excluding_acquisitions"]["coverage"] < a["all_observations"]["coverage"]
    assert d["ic_all"] > 0.3 and abs(d["ic_ex_acquisitions"]) < 0.15 and d["material"]   # the effect came from acquisitions
    assert "Diagnostic only" in a["note"]
    assert neu.notna().sum().sum() == sum(f["x_asset_growth"].notna().sum() for f in frames.values())  # main factor keeps them


def test_asset_growth_sensitivity_present_and_selection_unchanged(planted):
    D, r = planted
    v = r["factor_research"]["factors"]["asset_growth"]
    assert {"all_observations", "excluding_acquisitions", "difference", "flagged_share"} <= set(v["acquisition_sensitivity"])
    assert "acquisition_sensitivity" not in r["factor_research"]["factors"]["accruals"]
    acq_cov = v["acquisition_sensitivity"]["all_observations"]["coverage"]
    assert acq_cov == pytest.approx(v["coverage"], abs=1e-3)              # 'all observations' is the main factor itself


def test_stock_v1_conviction_uses_v1_inputs():
    r = pd.Series({"mom_12_1": 0.1, "v1_quality": -0.5, "v1_value": 0.4, "v1_cov": 0.75, "v2_quality": 80, "v2_valuation": 20, "v2_conf": 0.3})
    assert sr._signals(r, "v1") == [True, False, True] and sr._reliability(r, "v1") == 0.75
    assert sr._signals(r, "v2") == [True, True, False] and sr._reliability(r, "v2") == 0.3
    S = sr.strategies({"months": [], "frames": {}}, ["accruals"], "2020-01-31")
    assert S["v1_equal"]["model"] == S["v1_conviction"]["model"] == "v1"
    assert all(S[k]["model"] == "v2" for k in S if not k.startswith("v1"))
    assert S["v2+promising_conviction"]["frozen_at"] == "2020-01-31" and S["v2_conviction"]["frozen_at"] is None


def test_v1_portfolios_report_their_conviction_inputs(planted):
    D, r = planted
    S = r["_backtest"]["strategies"]
    assert S["v1_conviction"]["conviction_inputs"] == "v1" and S["v2_conviction"]["conviction_inputs"] == "v2"
    p = sr.build_panel({**D, "tr": D["tr"].iloc[:30], "close": D["close"].iloc[:30]}, "2013-01-31")
    f = p["frames"][p["months"][-1]]
    assert {"v1_quality", "v1_value", "v1_cov"} <= set(f.columns) and f.v1_cov.between(0, 1).all()
