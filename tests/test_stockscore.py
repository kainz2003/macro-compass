"""Phase 6A: industry-aware stock scoring (stock-v2)."""
import json
import math
from datetime import date

import numpy as np
import pytest

from compass import config, financials, history, metrics as mt, stockscore as ss

from .mock_data import mock_company_facts


def M(value, status="reported", source="sec"):
    return {"value": value, "status": status, "source": source}


def rows_and_metrics(spec):
    """spec: {ticker: (sector, industry, {metric: value or (value, status)})}"""
    rows, mm = [], {}
    for t, (sec, ind, ms) in spec.items():
        rows.append({"ticker": t, "sector": sec, "industry": ind})
        mm[t] = {k: (M(*v) if isinstance(v, tuple) else M(v)) for k, v in ms.items()}
    return rows, mm


# ------------------------------------------------------------------ classification, metric sets, weights
def test_archetype_mapping_and_metric_selection():
    assert ss.archetype("Banks - Regional", "FINL")["id"] == "bank"
    assert ss.archetype("REIT - Industrial", "REIT")["id"] == "reit"
    fb = ss.archetype("Something New", "TECH")
    assert fb["id"] == "hardware" and fb["confidence"] == "low"
    bank, sw, reit = (config.ARCHETYPES[a]["metrics"] for a in ("bank", "software", "reit"))
    assert "capital_ratio" in bank and "tangible_book_yield" in bank and "op_margin" not in bank and "ebitda_ev" not in bank
    assert "gross_margin" in sw and "rev_growth" in sw and "capital_ratio" not in sw
    assert "ffo_yield" in reit and "earnings_yield" not in reit
    for a, v in config.ARCHETYPES.items():
        assert abs(sum(v["weights"].values()) - 1) < 1e-9 and set(v["weights"]) == set(config.STOCK_V2["factors"]), a
        assert all(m in mt.CATALOG for m in v["metrics"]), a
        assert v["why"]
    assert config.ARCHETYPES["bank"]["weights"]["valuation"] > config.ARCHETYPES["software"]["weights"]["valuation"]
    assert config.ARCHETYPES["software"]["weights"]["growth"] > config.ARCHETYPES["bank"]["weights"]["growth"]
    for k, c in mt.CATALOG.items():                       # every metric is documented
        assert c["definition"] and c["source"] and c["unit"] and c["scope"] in ("archetype", "sector", "universe"), k
        assert c["direction"] in (-1, 0, 1)


# ------------------------------------------------------------------ robust normalisation
def test_robust_peer_scores_resist_outliers_and_respect_direction():
    vals = np.array([0.10, 0.11, 0.12, 0.13, 0.14, 5.0])
    zs = [ss.robust_z(vals, x, 1, 2.5) for x in vals[:5]]
    assert zs == sorted(zs) and zs[0] < -0.5 and zs[-1] > 0.5        # the outlier does not flatten everyone else
    assert ss.robust_z(vals, 5.0, 1, 2.5) == 2.5                       # and is itself capped
    assert ss.robust_z(vals, 0.10, -1, 2.5) > 0                        # lower-is-better flips the sign
    assert ss.robust_z(np.array([1.0, 2.0, math.inf]), math.inf, -1, 2.5) == -2.5   # net debt with no EBITDA: worst
    assert ss.robust_z(np.array([3.0] * 6), 3.0, 1, 2.5) == 0.0
    assert ss.percentile(np.array([1.0, 2, 3, 4, 5]), 5.0, 1) == 100 and ss.percentile(np.array([1.0, 2, 3, 4, 5]), 5.0, -1) == 0
    assert ss.absolute("roe", 0.09) == pytest.approx(50) and ss.absolute("net_debt_ebitda", 0.5) == 100


def _software(n, prefix, base, ind="Software - Application"):
    return {f"{prefix}{i}": ("TECH", ind, {"rev_growth": base + 0.01 * i, "gross_margin": 0.6 + 0.01 * i, "op_margin": 0.2 + 0.01 * i,
                                           "roic": 0.15, "fcf_yield": 0.04, "net_debt_ebitda": 1.0, "mom_12_1": 0.1 * i, "mom_6m": 0.05})
            for i in range(n)}


def test_peer_fallback_shrinkage_and_absolute_only():
    spec = _software(6, "S", 0.10)
    spec |= {"T0": ("TECH", "Information Technology Services", {"rev_growth": 0.30, "op_margin": 0.25, "mom_12_1": 0.2, "mom_6m": 0.1}),
             "T1": ("TECH", "Information Technology Services", {"rev_growth": 0.05, "op_margin": 0.10, "mom_12_1": 0.0, "mom_6m": 0.0})}
    spec |= {"K0": ("FINL", "Banks - Regional", {"roe": 0.15, "capital_ratio": 0.13, "mom_12_1": 0.1, "mom_6m": 0.0})}
    r = ss.score_all(*rows_and_metrics(spec))
    m = {x["id"]: x for x in r["T0"]["metrics"]}
    assert m["rev_growth"]["peer_level"] == "archetype" and m["rev_growth"]["peer_n"] == 8     # 2-member industry -> archetype
    assert "shrinkage" not in m["rev_growth"]                                                    # < 3 in industry: no narrow weight
    assert {x["id"]: x for x in r["S0"]["metrics"]}["rev_growth"]["peer_level"] == "industry"
    k = {x["id"]: x for x in r["K0"]["metrics"]}
    assert k["capital_ratio"]["peer_level"] is None and "absolute score only" in k["capital_ratio"]["note"]   # one bank: no peers
    assert k["capital_ratio"]["absolute"] == 100 and "relative" not in k["capital_ratio"]
    assert r["K0"]["factors"]["balance"]["basis"].startswith("absolute only")
    assert r["K0"]["confidence"]["components"]["peer_adequacy"] < 1
    # 3-4 company industry: its own z is blended in
    spec2 = _software(6, "S", 0.10) | {f"I{i}": ("TECH", "Information Technology Services", {"rev_growth": 0.02 * i, "mom_12_1": 0.1, "mom_6m": 0.0}) for i in range(3)}
    r2 = ss.score_all(*rows_and_metrics(spec2))
    assert "weight 0.38" in {x["id"]: x for x in r2["I2"]["metrics"]}["rev_growth"]["shrinkage"]


def test_absolute_quality_stops_best_of_a_weak_group_scoring_as_strong():
    weak = {f"W{i}": ("TECH", "Software - Application", {"gross_margin": 0.10 + 0.01 * i, "op_margin": -0.20 + 0.01 * i, "roic": -0.10 + 0.01 * i,
                                                          "mom_12_1": 0.0, "mom_6m": 0.0}) for i in range(5)}
    strong = {f"G{i}": ("TECH", "Software - Infrastructure", {"gross_margin": 0.70 + 0.01 * i, "op_margin": 0.30 + 0.01 * i, "roic": 0.25 + 0.01 * i,
                                                               "mom_12_1": 0.0, "mom_6m": 0.0}) for i in range(5)}
    r = ss.score_all(*rows_and_metrics(weak | strong))
    bw, bs = r["W4"]["factors"]["quality"], r["G4"]["factors"]["quality"]
    assert bw["relative"] == pytest.approx(bs["relative"])            # both top of their own peer group
    assert bw["absolute"] < 20 < 90 < bs["absolute"] and bs["score"] - bw["score"] > 25


# ------------------------------------------------------------------ positive / negative / missing / anomalous metrics
def _inputs(flow=None, inst=None, provider=None, hist=None, mcap=1e10, vrep=None):
    I = mt.inputs_live(provider or {}, provider or {}, {"status": "ok", "ttm": {k: {"value": v, "end": "2026-12-31"} for k, v in (flow or {}).items()},
                                                        "instant": {k: {"value": v, "end": "2026-12-31"} for k, v in (inst or {}).items()},
                                                        "history": hist or {}}, vrep, {})
    I["mcap"] = mcap
    return I


def _hist(item, vals, kind="flow"):
    return {item: {"kind": kind, "tags": ["x"], "obs": {f"{2020 + i}-12-31": [[f"{2021 + i}-02-15", v, "10-K", 0]] for i, v in enumerate(vals)}}}


def test_negative_and_undefined_metrics():
    m = mt.compute(_inputs(flow={"net_income": -5e8, "operating_income": -2e8, "da": 1e8, "revenue": 4e9},
                           inst={"equity": -1e9, "debt_noncurrent": 8e8, "debt_current": 2e8, "cash": 5e8}, hist=_hist("eps_diluted", [1.0, -0.5, 0.4])))
    assert m["earnings_yield"]["value"] == pytest.approx(-0.05)        # losses give a negative yield, not a missing P/E
    assert m["net_debt_ebitda"]["value"] == math.inf and "ranked worst" in m["net_debt_ebitda"]["note"]
    assert m["eps_growth"]["value"] is None and "not positive" in m["eps_growth"]["note"]   # undefined, never zero
    assert "roic" not in m                                              # invested capital <= 0: not meaningful
    assert "book_yield" in m and m["book_yield"]["value"] < 0
    m2 = mt.compute(_inputs(flow={"ocf": -4e8, "capex": 1e8}, inst={"cash": 1.5e9}))
    assert m2["cash_runway"]["value"] == pytest.approx(3.0)
    m3 = mt.compute(_inputs(flow={"ocf": 4e8, "capex": 1e8}, inst={"cash": 1e8}))
    assert m3["cash_runway"]["value"] == 10.0                           # self-funding, capped


def test_missing_is_not_zero_and_anomalous_is_excluded():
    m = mt.compute(_inputs(flow={"revenue": 1e9, "operating_income": 2.5e9}))   # 250% margin: implausible
    assert m["op_margin"]["status"] == "anomalous"
    spec = _software(6, "S", 0.10)
    spec["S0"][2]["op_margin"] = (9.0, "anomalous")
    del spec["S1"][2]["gross_margin"]
    rows, mm = rows_and_metrics(spec)
    r = ss.score_all(rows, mm)
    s0 = {x["id"]: x for x in r["S0"]["metrics"]}
    assert "relative" not in s0["op_margin"] and "op_margin" not in r["S0"]["factors"]["quality"]["metrics"]
    s1 = {x["id"]: x for x in r["S1"]["metrics"]}
    assert s1["gross_margin"]["status"] == "missing" and "gross_margin" not in r["S1"]["factors"]["quality"]["metrics"]
    # a factor with no data is dropped and the weights renormalised: coverage < 1, score still 0..100
    spec2 = {f"N{i}": ("TECH", "Software - Application", {"mom_12_1": 0.1 * i, "mom_6m": 0.0}) for i in range(5)}
    r2 = ss.score_all(*rows_and_metrics(spec2))
    assert r2["N0"]["coverage"] == pytest.approx(0.20) and set(r2["N0"]["factors"]) == {"momentum"}
    assert r2["N0"]["confidence"]["label"] != "high"
    # Phase 2 removed the provider ROE (anomalous): no fallback value appears
    m4 = mt.compute(_inputs(provider={}, vrep={"reported": {"roe": {"status": "anomalous"}}}))
    assert "roe" not in m4


# ------------------------------------------------------------------ lifecycle
@pytest.mark.parametrize("ind,ms,label", [
    ("Software - Application", {"rev_growth": 0.40, "op_margin": -0.10, "fcf_margin": -0.05}, "Early-stage / high-growth"),
    ("Software - Application", {"rev_growth": 0.18, "op_margin": 0.20, "fcf_margin": 0.15, "earnings_variability": 0.2}, "Growth"),
    ("Packaged Foods", {"rev_growth": 0.03, "op_margin": 0.18, "fcf_margin": 0.12, "earnings_variability": 0.1}, "Mature"),
    ("Semiconductors", {"rev_growth": 0.05, "op_margin": 0.15, "fcf_margin": 0.1, "earnings_variability": 0.8}, "Cyclical"),
    ("Banks - Diversified", {"rev_growth": 0.40}, "Financial institution"),
    ("REIT - Retail", {}, "Real estate (REIT)"),
    ("Gold", {"rev_growth": 0.3}, "Asset-heavy / commodity"),
    ("Utilities - Regulated Electric", {}, "Regulated / infrastructure"),
])
def test_lifecycle_rules(ind, ms, label):
    a = ss.archetype(ind, "TECH")
    life = ss.lifecycle(a, ind, {k: M(v) for k, v in ms.items()})
    assert life["label"] == label and life["reason"] and life["confidence"] in ("high", "medium", "low")


def test_lifecycle_confidence_drops_with_missing_or_borderline_inputs():
    a = ss.archetype("Software - Application", "TECH")
    assert ss.lifecycle(a, "x", {"rev_growth": M(0.20)})["confidence"] == "low"
    assert ss.lifecycle(a, "x", {k: M(v) for k, v in {"rev_growth": 0.125, "op_margin": 0.2, "fcf_margin": 0.1, "earnings_variability": 0.2}.items()})["confidence"] == "medium"


# ------------------------------------------------------------------ outputs and explanations
def test_contributions_sum_and_explanation():
    r = ss.score_all(*rows_and_metrics(_software(7, "S", 0.05)))
    for v in r.values():
        assert sum(v["contributions"].values()) == pytest.approx(v["score"] - 50, abs=0.05)
        assert 0 <= v["score"] <= 100 and v["why"].startswith(f"{v['score']:.0f}/100")
        assert "Strongest" in v["why"] and "percentile" in v["why"]
        assert all(m.get("peer_pct") is None or 0 <= m["peer_pct"] <= 100 for m in v["metrics"])
    best = max(r, key=lambda t: r[t]["score"])
    assert r[best]["rank"] == 1 and r[best]["universe_pct"] == 100


# ------------------------------------------------------------------ SEC financials and point in time
def test_financials_extract_history_and_point_in_time():
    doc = mock_company_facts("XYZ", "Software - Application", 5e10)
    f = financials.extract(doc, date(2027, 3, 1))
    assert f["status"] == "ok" and {"revenue", "net_income", "ocf", "capex"} <= set(f["ttm"]) and "equity" in f["instant"]
    ni = f["history"]["net_income"]["obs"]["2025-12-31"]
    assert len(ni) == 2 and ni[0][0] < ni[1][0]                        # original and restatement both kept
    before = financials.as_of(f["history"], "2026-06-30")["net_income"]
    after = financials.as_of(f["history"], "2027-03-01")
    assert before["end"] == "2025-12-31" and before["value"] == ni[0][1]   # restatement not yet filed
    assert after["net_income"]["end"] == "2026-12-31" and after["net_income"]["prior_value"] == ni[1][1]
    assert financials.as_of(f["history"], "2020-01-01") == {}          # nothing filed yet
    assert financials.extract({"facts": {"ifrs-full": {}}})["status"] == "not_available"


def test_merge_history_never_drops_archived_values():
    old = {"revenue": {"kind": "flow", "tags": ["Revenues"], "obs": {"2024-12-31": [["2025-02-01", 100.0, "10-K", 0]]}}}
    new = {"revenue": {"kind": "flow", "tags": ["RevenueFromContractWithCustomerExcludingAssessedTax"],
                       "obs": {"2024-12-31": [["2026-02-01", 95.0, "10-K", 0]], "2025-12-31": [["2026-02-01", 120.0, "10-K", 0]]}}}
    m = financials.merge_history(old, new)
    assert m["revenue"]["obs"]["2024-12-31"] == [["2025-02-01", 100.0, "10-K", 0], ["2026-02-01", 95.0, "10-K", 0]]
    assert len(m["revenue"]["tags"]) == 2 and financials.merge_history(m, {}) == m


def test_point_in_time_scores_ignore_later_filings_and_provider_data():
    docs = {t: mock_company_facts(t, "Software - Application", 5e10) for t in ("A1", "A2", "A3", "A4", "A5")}
    hists = {t: financials.extract(d, date(2027, 3, 1))["history"] for t, d in docs.items()}
    rows = [{"ticker": t, "sector": "TECH", "industry": "Software - Application"} for t in hists]
    px = {t: 100.0 for t in hists}
    mom = {t: {"mom_12_1": 0.1 * i, "mom_6m": 0.0} for i, t in enumerate(hists)}
    a = ss.build_pit(rows, hists, px, mom, "2026-06-30")
    extra = {t: financials.merge_history(h, {"revenue": {"kind": "flow", "tags": ["Revenues"],
                                                         "obs": {"2026-12-31": [["2026-07-15", 1e15, "10-K", 0]]}}}) for t, h in hists.items()}
    b = ss.build_pit(rows, extra, px, mom, "2026-06-30")                # filed after the date: must not matter
    assert {t: v["score"] for t, v in a.items()} == {t: v["score"] for t, v in b.items()}
    m = {x["id"]: x for x in a["A1"]["metrics"]}
    assert m["fwd_earnings_yield"]["status"] == "not_point_in_time" and m["rev_growth"]["period_end"] == "2025-12-31"
    assert all(x["filed"] is None or x["filed"] <= "2026-06-30" for x in a["A1"]["metrics"])
    assert a["A1"]["point_in_time"] and a["A1"]["as_of"] == "2026-06-30"


def test_archive_fundamentals_is_append_only(tmp_path):
    h1 = {"T": {"currency": "USD", "history": {"revenue": {"kind": "flow", "tags": ["Revenues"], "obs": {"2024-12-31": [["2025-02-01", 1.0, "10-K", 0]]}}}}}
    history.archive_fundamentals(tmp_path, h1, "2026-12-08T00:00Z")
    h2 = {"T": {"currency": "USD", "history": {"revenue": {"kind": "flow", "tags": ["Revenues"], "obs": {"2024-12-31": [["2026-02-01", 2.0, "10-K", 0]]}}}}}
    history.archive_fundamentals(tmp_path, h2, "2026-12-09T00:00Z")
    obs = json.loads((tmp_path / "fundamentals.json").read_text())["companies"]["T"]["history"]["revenue"]["obs"]["2024-12-31"]
    assert [o[1] for o in obs] == [1.0, 2.0]


# ------------------------------------------------------------------ pipeline integration and regressions
def _build(tmp_path, name, monkeypatch=None, break_v2=False):
    import build_data
    if break_v2:
        from compass import narrative
        boom = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))  # noqa: E731
        monkeypatch.setattr(ss, "build_live", boom)
        monkeypatch.setattr(narrative, "factor_detail", boom)             # Phase 6B revision layers switched off too
    out = tmp_path / name / "data.json"
    out.parent.mkdir()
    hd = tmp_path / name / "hist"
    assert build_data.main(["--demo", "--out", str(out), "--history-dir", str(hd), "--write-history"]) == 0
    return out.parent


def test_v2_is_added_without_changing_production_outputs(tmp_path, monkeypatch):
    a = _build(tmp_path, "with")
    d = json.loads((a / "data.json").read_text())
    s = d["stocks"][0]
    assert {"score_v2", "archetype", "lifecycle", "confidence_v2", "v2_quality"} <= set(s)
    assert d["meta"]["stock_model"]["research"]["id"] == "stock-v2" and d["meta"]["stock_model"]["production"]["id"] == "stock-v1"
    idx = json.loads((a / "companies" / "index.json").read_text())
    co = json.loads((a / "companies" / f"{s['ticker']}.json").read_text())
    assert s["ticker"] in idx["companies"] and co["stock_v2"]["score"] is not None
    assert d["meta"]["stock_model"]["research"]["version"] == config.STOCK_V2["version"]
    assert {"fundamentals", "valuation"} <= set(co) and "val_status" in s
    assert (a / "hist" / "fundamentals.json").exists()
    b = _build(tmp_path, "without", monkeypatch, break_v2=True)
    e = json.loads((b / "data.json").read_text())
    assert "score_v2" not in e["stocks"][0]
    key = lambda x: {k: x[k] for k in ("ticker", "score", "rank", "s_regime", "s_momentum", "s_quality", "s_value", "s_analyst", "why", "provisional")}  # noqa: E731
    assert [key(x) for x in d["stocks"]] == [key(x) for x in e["stocks"]]              # production stock scores identical
    for x in (d, e):
        x["recommendations"]["sector_weights"].pop("retrieved_at", None)
    assert d["recommendations"] == e["recommendations"] and d["portfolio"] == e["portfolio"]
    assert d["allocation"] == e["allocation"] and d["regime"] == e["regime"]          # macro allocation untouched
    assert "narrative" in d["countries"][0]["explain"] and "narrative" not in e["countries"][0]["explain"]
    strip = lambda c: {k: v for k, v in c.items() if k != "explain"} | {"explain": {k: v for k, v in c["explain"].items() if k not in ("factors", "narrative")}}  # noqa: E731
    assert [strip(c) for c in d["countries"]] == [strip(c) for c in e["countries"]]  # country scores and old explanations identical
    assert d["sectors"] == e["sectors"] and d["industries"] == e["industries"]
    bt1, bt2 = (json.loads((x / "backtest.json").read_text()) for x in (a, b))
    assert bt1["runs"] == bt2["runs"] and bt1["benchmarks"] == bt2["benchmarks"]       # backtests untouched


def test_metric_documentation_is_current():
    from pathlib import Path
    assert (Path(__file__).parent.parent / "STOCK_METRICS.md").read_text(encoding="utf-8") == mt.markdown(), "regenerate: python -m compass.metrics > STOCK_METRICS.md"
