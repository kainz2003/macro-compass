"""Complete intelligence platform: macro intelligence, cross-asset, transmission, segments/SOTP, specialist frameworks,
signal research (FDR), connectivity checker, decision-engine fields, point-in-time additions. Synthetic data only."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from compass import connectivity, cross_asset, macro_intel, pit, segments, signal_research, specialist, transmission


def _m(start_year, values):
    return [[f"{start_year + i // 12}-{i % 12 + 1:02d}", v, "o"] for i, v in enumerate(values)]


# ------------------------------------------------------------------ macro intelligence
def test_turning_points_alternate_and_flag_forming():
    v = [100 + 2 * math.sin(i / 12 * math.pi) for i in range(72)]
    tp = macro_intel.turning_points([(f"m{i:03d}", x) for i, x in enumerate(v)])
    kinds = [p["type"] for p in tp["points"]]
    assert all(a != b for a, b in zip(kinds, kinds[1:])) and len(kinds) >= 4
    assert macro_intel.turning_points([("a", 1.0)] * 5) is None


def test_reaction_function_recovers_a_taylor_rule():
    rng = np.random.default_rng(0)
    cli = [100 + rng.normal() for _ in range(240)]
    cpi = {2005 + y: 2 + rng.normal() for y in range(21)}
    pol = [1.0 + 1.5 * cpi[2005 + i // 12] + 0.5 * (cli[i] - 100) for i in range(240)]
    panel = {"series": {"BIS:CBPOL:USA": {"obs": _m(2005, pol)}, "OECD:CLI:USA": {"obs": _m(2005, cli)},
                        "IMF:PCPIPCH:USA": {"obs": [[str(y), v, "actual"] for y, v in cpi.items()]}}}
    rf = macro_intel.reaction_function(panel, "USA")
    assert rf["inflation_coef"] == pytest.approx(1.5, abs=1e-6) and rf["cli_gap_coef"] == pytest.approx(0.5, abs=1e-6) and abs(rf["gap"]) < 1e-6


def test_pooled_recession_respects_publication_lag(monkeypatch):
    seen = []
    orig = macro_intel._logit_fit

    def spy(X, y, **k):
        seen.append(len(y))
        return orig(X, y, **k)
    monkeypatch.setattr(macro_intel, "_logit_fit", spy)
    rng = np.random.default_rng(1)
    S = {}
    for iso in ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"):
        cli = [100 + rng.normal() for _ in range(12 * 35)]
        S[f"OECD:CLI:{iso}"] = {"obs": _m(1990, cli)}
        S[f"IMF:NGDP_RPCH:{iso}"] = {"obs": [[str(1990 + y), float(rng.normal(2, 2)), "actual"] for y in range(35)]}
    r = macro_intel.pooled_recession({"series": S}, list({k.split(":")[2] for k in S}), first_test=2010)
    assert r["evaluation"] is None or r["evaluation"]["forecasts"] > 0
    # in year 2010 the training rows are years <= 2008 only: 8 countries x (2008 - 1991 + 1) = 144 rows at most
    assert seen and seen[0] <= 8 * 18


def test_vulnerability_ranks_and_momentum():
    snaps = {f"C{i}": {"current_account": -i, "gross_debt": 40 + 10 * i, "fiscal_balance": -i, "inflation": i, "real_policy_rate": 1 - i} for i in range(10)}
    v = macro_intel.vulnerability(snaps)
    assert v["C9"]["score"] > v["C0"]["score"] and len(v["C9"]["components"]) == 5
    cli = [100 + 0.01 * i for i in range(60)] + [101, 102]
    m = macro_intel.momentum({"series": {"OECD:CLI:USA": {"obs": _m(2020, cli)}}}, "USA")
    assert m["score"] > 0.5 and m["reading"] == "improving"


def test_surprise_index_signs_by_polarity():
    ev = {"events": {}}
    for i in range(8):
        ev["events"][f"e{i}"] = {"iso3": "USA", "event": "CPI y/y", "polarity": -1, "time_utc": f"2026-{i + 1:02d}-10T13:30:00Z", "period": None,
                                "facts": {"actual": [[f"2026-{i + 1:02d}-10", 3.0 + (0.4 if i == 7 else 0.05 * (i % 2))]], "consensus": [[f"2026-{i + 1:02d}-01", 3.0]],
                                          "prior": [], "revised_prior": []}}
    s = macro_intel.surprise_index(ev, "USA", "2026-08-20")
    assert s["events"] >= 1 and (s["index"] is None or s["index"] < 0)        # inflation above consensus is bad news


# ------------------------------------------------------------------ cross-asset
class FakePIT:
    def __init__(self, d):
        self.d = d

    def has(self, s):
        return s in self.d

    def known(self, s, asof):
        return [(p, v) for p, v in self.d[s] if p <= asof]


def test_rates_credit_fx_blocks():
    months = [f"{2015 + i // 12}-{i % 12 + 1:02d}-15" for i in range(130)]
    P = FakePIT({"DGS3MO": [(m, 1.0) for m in months], "DGS2": [(m, 2.0) for m in months], "DGS10": [(m, 2.0 + i / 100) for i, m in enumerate(months)],
                 "BAMLH0A0HYM2": [(m, 3.0 + (2 if i > 125 else 0)) for i, m in enumerate(months)], "BIS:REER:CA": [(m, 100 + i / 10) for i, m in enumerate(months)]})
    r = cross_asset.rates_block(P, "2030-01-01")
    assert r["slope_10y_3m"] == pytest.approx(r["y10"] - 1.0) and r["curvature"] == pytest.approx(4.0 - 1.0 - r["y10"]) and r["level_pct_10y"] > 0.9
    c = cross_asset.credit_block(P, "2030-01-01")
    assert c["high yield"]["pct_10y"] > 0.9 and "wide" in c["high yield"]["reading"]
    fx = cross_asset.fx_block({"series": {"BIS:CBPOL:USA": {"obs": _m(2024, [4.0])}, "BIS:CBPOL:CAN": {"obs": _m(2024, [3.0])}}}, P, "2030-01-01")
    cad = next(x for x in fx if x["currency"] == "CAD")
    assert cad["carry_vs_usd"] == pytest.approx(-1.0) and cad["reer_vs_10y_mean"] > 0


def test_asset_rows_regime_performance_and_correlation():
    idx = pd.date_range("2018-01-31", periods=60, freq="ME")
    M = pd.DataFrame({"SPY": np.exp(np.linspace(0, 0.6, 60)), "IEF": np.exp(np.linspace(0, 0.1, 60) + 0.01 * np.sin(np.arange(60))), "GLD": np.exp(np.cos(np.arange(60) / 5) / 10)}, index=idx)
    phases = {d.strftime("%Y-%m"): ("expansion" if d.month < 7 else "slowdown") for d in idx}
    rows, corr = cross_asset.asset_rows(M, phases)
    spy = next(r for r in rows if r["symbol"] == "SPY")
    assert spy["by_regime"]["expansion"]["months"] >= 6 and corr["assets"] == ["SPY", "IEF", "GLD"]
    assert cross_asset.diversification(M)["diversification_ratio"] > 0


# ------------------------------------------------------------------ transmission
def test_links_label_sources_and_propagation_ranges():
    L = transmission.links({"rates": {"rates": {"beta": -0.07, "range": [-0.08, -0.06], "t": -10, "months": 120, "source": "historical"}}})
    assert L["rates"]["rates"]["source"] == "historical" and L["rates"]["market"]["source"] == "assumption"
    out = transmission.propagate(L, {"rates": 1.0, "credit": 2.0})
    p, lo, hi = out["market"]
    assert lo <= p <= hi and p == pytest.approx(-0.03 - 0.14)
    assert out["rates"][0] == pytest.approx(-0.07 + 2 * 0.01)


def test_transmission_build_without_market_data(tmp_path):
    (tmp_path / "scenarios.json").write_text(json.dumps({"scenarios": [{"id": "x", "label": "X", "sectors": {"TECH": -2}}]}))
    r = transmission.build(tmp_path, today="2026-12-11")
    out = json.loads((tmp_path / "transmission.json").read_text())
    assert r["historical_links"] == 0 and "recession" in out["presets"] and out["links"]["credit"]["credit"]["source"] == "assumption"


# ------------------------------------------------------------------ segments and SOTP
XBRL = """<?xml version="1.0"?>
<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:us-gaap="http://fasb.org/us-gaap/2024" xmlns:co="http://example.com/co">
<context id="FY"><entity><identifier scheme="x">1</identifier></entity><period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>
<context id="FY_A"><entity><identifier scheme="x">1</identifier><segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">co:CloudServicesMember</xbrldi:explicitMember></segment></entity><period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>
<context id="FY_B"><entity><identifier scheme="x">1</identifier><segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">co:RetailStoresMember</xbrldi:explicitMember></segment></entity><period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>
<us-gaap:Revenues contextRef="FY">1000</us-gaap:Revenues>
<us-gaap:Revenues contextRef="FY_A">300</us-gaap:Revenues><us-gaap:Revenues contextRef="FY_B">700</us-gaap:Revenues>
<us-gaap:OperatingIncomeLoss contextRef="FY">140</us-gaap:OperatingIncomeLoss>
<us-gaap:OperatingIncomeLoss contextRef="FY_A">100</us-gaap:OperatingIncomeLoss><us-gaap:OperatingIncomeLoss contextRef="FY_B">50</us-gaap:OperatingIncomeLoss>
</xbrl>"""


def test_business_segments_parse_and_sotp():
    b = segments.parse_business(XBRL.encode(), ["Revenues"])
    assert b["status"] == "ok" and b["reconciled"] and [s["name"] for s in b["segments"]] == ["Retail Stores", "Cloud Services"]
    assert b["consolidated_operating_income"] == 140
    peers = {"software": {"ev_ebitda": 20.0, "ev_rev": 6.0}, "consumer": {"ev_ebitda": 10.0, "ev_rev": 1.0}, "industrial": {"ev_ebitda": 12.0}}
    v = segments.sotp(b, "industrial", peers, net_debt=200.0, minority=0.0, shares=10.0)
    assert v["status"] == "ok"
    ev = 100 * 24 + 50 * 12 + (140 - 150) * 12 * 1.2
    assert v["enterprise_value"] == pytest.approx(ev) and v["value_per_share"] == pytest.approx((ev - 200) / 10)
    assert segments.sotp({"status": "ok", "segments": b["segments"][:1]}, "x", peers, 0, 0, 1)["status"] == "not_applicable"
    assert segments.parse_business(XBRL.replace("StatementBusinessSegmentsAxis", "OtherAxis").encode(), ["Revenues"])["status"] == "no_business_segments"


# ------------------------------------------------------------------ specialist frameworks
def test_bank_insurer_reit_frameworks():
    bank = specialist.analyse("bank", {"flow": {"net_income": 10, "nii": 30, "noninterest_income": 10, "noninterest_expense": 20, "provision": 2},
                                       "inst": {"equity": 100, "goodwill": 20, "intangibles": 0, "assets": 1000, "loans": 600, "deposits": 800, "shares_outstanding": 10, "cet1_ratio": 0.12}}, 12.0, coe=0.10)
    assert bank["rotce"] == pytest.approx(10 / 80) and bank["nim_proxy"] == pytest.approx(0.03) and bank["efficiency_ratio"] == pytest.approx(0.5)
    assert bank["p_tbv"] == pytest.approx(120 / 80) and bank["cet1"]["value"] == 0.12 and bank["justified_p_tbv"] == pytest.approx((0.125 - 0.025) / 0.075)
    assert specialist.analyse("bank", {"flow": {}, "inst": {}}, None)["cet1"]["available"] is False
    ins = specialist.analyse("insurer", {"flow": {"premiums": 100, "claims": 65, "acquisition_costs": 20, "other_underwriting_expense": 10, "investment_income": 8, "net_income": 9},
                                         "inst": {"equity": 90, "assets": 900, "investments": 200}}, None)
    assert ins["combined_ratio"] == pytest.approx(0.95) and ins["investment_yield"] == pytest.approx(0.04) and ins["solvency"]["available"] is False
    reit = specialist.analyse("reit", {"flow": {"net_income": 50, "da": 40, "gain_on_property_sales": 10, "capex": 20, "operating_income": 80},
                                       "inst": {"debt_long_term": 1000, "cash": 0, "shares_outstanding": 10, "debt_due_1y": 100, "debt_due_2y": 100}}, 50.0)
    assert reit["ffo"] == 80 and reit["affo_proxy"] == 60 and reit["nav_per_share"]["base"] == pytest.approx((120 / 0.06 - 1000) / 10)
    assert reit["debt_due_within_2y_share"] == pytest.approx(0.2) and reit["occupancy"]["available"] is False
    assert specialist.analyse("software", {}, 1.0) is None


# ------------------------------------------------------------------ signal research
def test_benjamini_hochberg():
    assert signal_research.bh({"a": 0.001, "b": 0.02, "c": 0.5, "d": None}, q=0.10) == {"a", "b"}
    assert signal_research.bh({"a": 0.2, "b": 0.3}) == set()


def test_cross_test_finds_planted_signal_and_rejects_noise():
    rng = np.random.default_rng(3)
    idx = pd.period_range("1995-01", periods=300, freq="M")
    char = rng.normal(size=15)
    lp = np.cumsum(0.004 + 0.02 * char / 12 + rng.normal(scale=0.04, size=(300, 15)), axis=0)
    P = pd.DataFrame(np.exp(lp), index=idx, columns=[f"A{i}" for i in range(15)])
    X = pd.DataFrame(np.tile(char, (300, 1)), index=idx, columns=P.columns)
    good = signal_research.cross_test(P, X, {}, "2004-01")
    noise = signal_research.cross_test(P, pd.DataFrame(rng.normal(size=(300, 15)), index=idx, columns=P.columns), {}, "2004-01")
    assert good["mean_ic"] > 0.15 and good["ic_t_annual"] > 2 and good["sign_consistent"]
    assert abs(noise["mean_ic"]) < 0.1


def test_time_series_test_uses_only_realised_targets():
    idx = pd.period_range("2000-01", periods=240, freq="M")
    rng = np.random.default_rng(4)
    x = pd.Series(rng.normal(size=240), index=idx)
    y = pd.Series(0.5 * x.to_numpy() + rng.normal(scale=0.5, size=240), index=idx)
    r = signal_research.ts_test(y, x, "2008-01")
    assert r["oos_r2"] > 0.3 and r["sign_consistent"] and 0.6 < r["interval80_coverage"] <= 1.0


def test_signal_research_on_real_panel_shape(tmp_path):
    rng = np.random.default_rng(5)
    S = {f"YF:E{i}:C{i:02d}": {"obs": [[f"{1995 + m // 12}-{m % 12 + 1:02d}-28", float(np.exp(0.005 * m + rng.normal(0, 0.05))), "m"] for m in range(300)]} for i in range(10)}
    (tmp_path / "research/global").mkdir(parents=True)
    (tmp_path / "research/global/macro_panel.json").write_text(json.dumps({"series": S}))
    r = signal_research.build(tmp_path, today="2026-12-11")
    out = json.loads((tmp_path / "research/signal_research.json").read_text())
    assert r["tested"] >= 3 and "headline" in out and out["results"]["curve_slope"]["status"] == "unavailable"


# ------------------------------------------------------------------ connectivity and point-in-time additions
def test_connectivity_report_never_leaks_keys(monkeypatch):
    class R:
        status_code, content = 200, b"x"

    class Sess:
        def __init__(self):
            self.calls = []

        def get(self, url, params=None, headers=None, timeout=None):
            self.calls.append(params)
            return R()
        post = head = lambda self, *a, **k: R()
    monkeypatch.setenv("FRED_API_KEY", "SECRETKEY123")
    s = Sess()
    rep = connectivity.check(s)
    assert all(v["ok"] for v in rep.values()) and "SECRETKEY123" not in json.dumps(rep)
    monkeypatch.delenv("FRED_API_KEY")
    rep2 = connectivity.check(Sess())
    assert rep2["FRED (API key)"]["status"] == "skipped"


def test_statcan_ons_bis_loaders():
    js = [{"object": {"vectorDataPoint": [{"refPer": "2025-01-01", "value": 2.7, "releaseTime": "2025-02-18T08:30"}]}}]
    assert pit.load_statcan("STATCAN:v108785713", "M", 20, post=lambda url, body: js) == [["2025-01-01", 2.7, "2025-02-18", 2.7]]
    ons = '"Title","CPI"\n"2024","2.5"\n"2025 JAN","3.0"\n"2025 FEB","2.8"\n'
    assert pit.load_ons("ONS:D7G7:mm23", "M", 17, get=lambda url, p=None: ons)[0][:3] == ["2025-01-01", 3.0, "2025-02-17"]
    bis = "KEY,TIME_PERIOD,OBS_VALUE\nX,2025-01,101.5\n"
    assert pit.load_bis_reer("BIS:REER:CA", "M", 20, get=lambda url, p=None: bis)[0][:2] == ["2025-01-01", 101.5]
    assert pit.known_from("2025-04-01", "Q", 30) == "2025-07-30" and pit.known_from("2025-01-01", "A", 120) == "2026-04-30"


def test_thesis_decision_fields():
    from compass import thesis
    V = {"status": "valued", "method": "dcf_fcff", "price": 100.0, "scenarios": {"bear": 80.0, "base": 150.0, "bull": 190.0}, "confidence": {"label": "medium"},
         "market_implied": {}, "expected_returns": {"bear": -0.07, "base": 0.145, "bull": 0.24, "horizon_years": 3}}
    th = thesis.build("AAA", V, {"label": "high", "overall": 0.8, "dimensions": {}}, "ENRG",
                      [{"label": "Oil shock", "sectors": {"ENRG": 2}, "mechanism": "m"}], {})
    assert any("cut the base-case return below 4%" in x for x in th["evidence_that_would_change"])
    assert th["macro_sensitivity"] == ["Oil shock: sector direction +2"] and set(th["labels"]) == {"observed", "estimates", "model", "interpretation"}
    assert "news sentiment alone" in th["basis_note"]
