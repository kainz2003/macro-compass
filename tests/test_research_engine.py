"""Valuation extensions (reverse valuation, scenario returns, dividend discount, history) and quality assessment."""
import json

import pytest

from compass import quality, valuation as val

BASE = {"kind": "dcf", "revenue0": 100e9, "g0": 0.08, "g_terminal": 0.025, "margin": 0.20, "tax": 0.21, "da_pct": 0.04, "capex_pct": 0.05,
        "nwc_pct": 0.10, "wacc": 0.09, "years": 10, "roic_base": 0.15, "debt": 30e9, "cash": 10e9, "minority": 1e9, "shares": 5e9}


def test_reverse_dcf_recovers_the_growth_that_produced_the_price():
    price = val.value_per_share(dict(BASE, g0=0.12))
    mi = val.market_implied(BASE, "dcf_fcff", price)
    assert mi["implied"] == pytest.approx(0.12, abs=1e-6)
    assert "more growth" in mi["reading"]
    assert val.market_implied(BASE, "dcf_fcff", 1e9)["implied"] is None          # unexplainable price: reported, not forced


def test_reverse_ri_and_capitalisation():
    q = {"kind": "ri", "book": 50e9, "roe": 0.12, "coe": 0.10, "g": 0.03, "shares": 1e9}
    price = val.value_per_share(dict(q, roe=0.15))
    assert val.market_implied(q, "residual_income", price)["implied"] == pytest.approx(0.15, abs=1e-6)
    c = {"kind": "cap", "cf": 5e9, "coe": 0.09, "g": 0.01, "shares": 1e9}
    price = val.value_per_share(dict(c, g=0.03))
    assert val.market_implied(c, "normalised_fcf", price)["implied"] == pytest.approx(0.03, abs=1e-6)
    rm = val.market_implied(None, "revenue_multiple", 10.0, rev=50.0, bridge_items=(20.0, 5.0, 0.0, 10.0))
    assert rm["implied"] == pytest.approx((100 + 20 - 5) / 50)


def test_expected_returns_per_scenario():
    er = val.expected_returns({"bear": 80.0, "base": 100.0 * 1.331, "bull": None}, 100.0, 0.02, years=3)
    assert er["base"] == pytest.approx(0.10 + 0.02) and er["bull"] is None and er["bear"] < 0
    assert "not a forecast" in er["assumption"]


def test_dividend_discount_cross_check():
    d = val.dividend_discount({"dividends": 2e9, "net_income": 5e9}, {"equity": 50e9}, 1e9, 0.08, 0.025)
    g = min(0.1 * 0.6, 0.025)
    assert d["value_per_share"] == pytest.approx(2 * (1 + g) / (0.08 - g)) and d["payout"] == pytest.approx(0.4)
    assert val.dividend_discount({"dividends": 0}, {}, 1e9, 0.08, 0.025) is None
    assert val.dividend_discount({"dividends": 1e9}, {}, 1e9, 0.02, 0.025) is None   # CoE <= g


def test_valuation_history_is_append_only(tmp_path):
    p = tmp_path / "valuation_history.json"
    v = {"AAA": {"status": "valued", "value_per_share": 100.0, "price": 90.0, "scenarios": {"bear": 70.0, "bull": 130.0}, "method": "dcf_fcff", "confidence": {"label": "medium"}},
         "BBB": {"status": "not_valued"}}
    val.record_history(p, v, "2026-12-01")
    val.record_history(p, {"AAA": dict(v["AAA"], value_per_share=105.0)}, "2026-12-01")      # same-day rerun replaces
    val.record_history(p, {"AAA": dict(v["AAA"], value_per_share=110.0)}, "2026-12-08")
    val.record_history(p, {"AAA": dict(v["AAA"], value_per_share=1.0)}, "2026-11-01")        # never inserted into the past
    s = json.loads(p.read_text())["series"]
    assert [r[:2] for r in s["AAA"]] == [["2026-12-01", 105.0], ["2026-12-08", 110.0]] and "BBB" not in s


def _hist(series: dict) -> dict:
    """minimal SEC-style history: item -> {obs: {end: [(filed, value)]}}"""
    return {k: {"kind": "instant" if k in ("equity", "cash", "assets") else "flow", "obs": {e: [(e, v)] for e, v in obs.items()}} for k, obs in series.items()}


def test_quality_scores_measurable_evidence_and_refuses_to_guess():
    yrs = [f"{y}-12-31" for y in range(2019, 2025)]
    rev = dict(zip(yrs, [100, 110, 121, 133, 146, 160]))
    h = _hist({"revenue": rev, "gross_profit": {e: v * 0.6 for e, v in rev.items()}, "net_income": {e: v * 0.2 for e, v in rev.items()},
               "equity": {e: v * 0.8 for e, v in rev.items()}, "ocf": {e: v * 0.25 for e, v in rev.items()}, "capex": {e: v * 0.03 for e, v in rev.items()},
               "shares_diluted": dict(zip(yrs, [100, 99, 98, 97, 96, 95]))})
    I = {"hist": h, "flow": {"revenue": 160, "operating_income": 40, "da": 5, "interest_expense": 2, "sbc": 2}, "inst": {"cash": 30, "debt_long_term": 20}, "imeta": {}}
    q = quality.assess("AAA", I, {"core": {"roic_base": 0.20}, "assumptions": [{"name": "WACC", "value": 0.09}]})
    assert q["label"] == "high" and q["scored_dimensions"] >= 6
    assert q["dimensions"]["pricing power (evidence)"] == pytest.approx(0.7)              # flat gross margin 2021->2023
    assert all(v.startswith("needs qualitative research") for v in q["not_assessed"].values())
    empty = quality.assess("ZZZ", {"hist": {}, "flow": {}, "inst": {}})
    assert empty["label"] is None and empty["overall"] is None                              # no data: no score


def _valued(price=100.0, base=150.0, implied=0.10, model=0.08, conf="medium"):
    return {"status": "valued", "method": "dcf_fcff", "price": price, "value_per_share": base, "scenarios": {"bear": base * 0.7, "base": base, "bull": base * 1.3},
            "confidence": {"label": conf}, "market_implied": {"driver": "initial revenue growth", "implied": implied, "model": model},
            "expected_returns": val.expected_returns({"bear": base * 0.7, "base": base, "bull": base * 1.3}, price, None)}


def test_thesis_is_measurable_and_memory_detects_changes(tmp_path):
    from compass import thesis
    scen = [{"label": "Oil-price shock", "sectors": {"ENRG": 2}, "mechanism": "terms of trade"}]
    q = {"label": "high", "overall": 0.8, "dimensions": {"returns on capital": 0.9, "growth consistency": 0.6}}
    t1 = thesis.build("AAA", _valued(), q, "ENRG", scen)
    assert t1["stance"] == "attractive" and any("Oil-price shock" in p for p in t1["points"])
    assert {c["metric"] for c in t1["invalidation"]} >= {"market_implied_gap", "quality_overall", "price_vs_bull", "confidence"}
    p = tmp_path / "research_memory.json"
    r1 = thesis.remember(p, {"AAA": t1}, "2026-12-01")
    assert r1["AAA"]["changes"] == ["first thesis"]
    t2 = thesis.build("AAA", _valued(base=100.0, implied=0.20, conf="low"), dict(q, overall=0.6), "ENRG", scen)
    r2 = thesis.remember(p, {"AAA": t2}, "2026-12-08")["AAA"]
    assert r2["needs_review"] and any("base value" in c for c in r2["changes"])
    assert len(r2["invalidated_by"]) >= 3                    # implied gap, quality drop, value cut, low confidence
    assert len(json.loads(p.read_text())["companies"]["AAA"]) == 2
    assert thesis.build("ZZZ", {"status": "not_valued", "reason": "x"}, None, None, [])["stance"] == "no view"


def test_thesis_enrichment_connects_sector_news_and_catalysts():
    from compass import thesis
    ctx = {"sectors": {"TECH": {"expected_12m": 0.03, "fundamentals": {"eps_revision_30d": -0.02}}}, "sector_model_used": False,
           "news": {"AAA": [{"title": "AAA wins large contract", "importance": 2, "impact": {"direction": "positive"}, "published": "2026-12-09T10:00:00Z"},
                            {"title": "AAA faces probe", "importance": 3, "impact": {"direction": "negative"}, "published": "2026-12-10T10:00:00Z"}]},
           "earnings": {"AAA": "2027-01-28T21:00:00"}}
    q = {"label": "high", "overall": 0.8, "dimensions": {"returns on capital": 0.9, "balance-sheet strength": 0.3}}
    scen = [{"label": "Trade-war escalation", "sectors": {"TECH": -2}, "mechanism": "tariffs"}]
    th = thesis.build("AAA", _valued(), q, "TECH", scen, ctx)
    assert any("strong returns on capital" in x for x in th["supporting_evidence"])
    assert any("weak balance-sheet strength" in x for x in th["counterarguments"]) and any("sector TECH" in x and "baseline" in x for x in th["counterarguments"])
    assert any("2027-01-28" in x for x in th["catalysts"]) and any("contract" in x for x in th["catalysts"])
    assert any("probe" in x for x in th["risks"]) and any("Trade-war" in x for x in th["risks"])
    assert [r["case"] for r in th["scenario_analysis"]] == ["bear", "base", "bull"] and th["confidence_assessment"]["label"] in ("high", "medium", "low")
    prior = dict(th, risks=[], catalysts=[])
    ev = thesis.evaluate(prior, th)
    assert any(c.startswith("new risk") for c in ev["changes"])
