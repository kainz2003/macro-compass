"""Research layer (restored v4 ranking): isolation from production and trading, the readiness ladder and gates, the
convergence component, and the point-in-time replay used for validation (no look-ahead, split consistency)."""
import ast
import json
import math
from pathlib import Path

import pytest

from compass import company_ranking as C
from compass import company_ranking_validation as CV
from compass import financials as fm
from compass import valuation as V

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = {"company_ranking", "company_ranking_validation", "forecast_contract"}


def _imports(path: Path) -> set:
    out = set()
    for n in ast.walk(ast.parse(path.read_text())):
        if isinstance(n, ast.ImportFrom):
            out |= {n.module or ""} | {f"{n.module}.{a.name}" if n.module else a.name for a in n.names}
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
    return {x.split(".")[-1] for x in out}


def test_research_layer_is_isolated_from_production_and_trading():
    prod = [ROOT / "compass/selection.py", ROOT / "compass/scoring.py", ROOT / "compass/recommend.py", ROOT / "compass/portfolio.py",
            ROOT / "build_data.py", *sorted((ROOT / "compass/trading").glob("*.py")), *sorted((ROOT / "compass/autopilot").glob("*.py"))]
    for p in prod:
        assert not (_imports(p) & RESEARCH), f"{p.name} imports the research layer"
        src = p.read_text()
        for f in ("research_ranking", "security_forecasts", "forecast_contract", "company_ranking_validation", "compass.company_ranking", "import company_ranking"):
            assert f not in src, f"{p.name} references {f}"
    js = [ROOT / "docs/js/desk.js", ROOT / "docs/js/portfolio-ui.mjs", ROOT / "docs/js/pf-core.mjs", ROOT / "functions/api/[[route]].js"]
    for p in js:
        src = p.read_text()
        assert "research_ranking" not in src and "security_forecasts" not in src and "rranking" not in src, p.name
    rr = (ROOT / "docs/js/research_ranking.js").read_text()
    assert "/api/" not in rr and "data-decision" not in rr and "fetch(" not in rr and "#/desk" not in rr   # read-only, no route to decisions
    for m in RESEARCH:                                                            # research modules never touch trading, nor the
        # production desk artifact research/company_ranking.json written by selection.write_artifact
        assert "research/company_ranking.json" not in (ROOT / f"compass/{m}.py").read_text(), m
        assert not (_imports(ROOT / f"compass/{m}.py") & {"desk", "broker", "ibkr", "engine", "risk", "selection", "journal"}), m


def _bars(n, px=100.0, vol=2e6, step=0.0005, last="2026-12-11"):
    from datetime import date, timedelta
    d0 = date.fromisoformat(last) - timedelta(days=n - 1)
    return [[(d0 + timedelta(days=i)).isoformat(), 0, 0, 0, px * (1 + step) ** i, px * (1 + step) ** i, vol] for i in range(n)]


def _co(base=150.0, bear=90.0, q=0.7, conf=0.8, qlabel="high", clabel="high", status="valued", arch="software"):
    return {"valuation": {"status": status, "archetype": arch, "scenarios": {"base": base, "bear": bear, "bull": base * 1.4},
                          "confidence": {"score": conf, "label": clabel}, "expected_returns": {"dividend_yield": 0.0}, "method": "dcf_fcff"},
            "quality": {"overall": q, "label": qlabel, "dimensions": {"balance-sheet strength": 0.6}}, "stock_v2": {"data_state": {"state": "current"}}}


def _entry(t, co=None, n=900, stmts=True, nrev=6, ident=True, **kw):
    b = kw.pop("bars", None) or _bars(n)
    return {"ticker": t, "name": t, "company_id": t, "country": "USA", "sector": "TECH", "currency": "USD", "identified": ident,
            "bars": b, "co": co, "stmts": stmts, "nrev": nrev, "filing_dates": stmts, "ifrs_currency": None} | kw


def test_ladder_levels_gates_and_research_labels(tmp_path):
    E = [_entry("NOID", ident=False), _entry("NOSTMT", stmts=False), _entry("SHORTREV", _co(), nrev=3),
         _entry("NOVAL", {**_co(), "valuation": {"status": "not_valued", "reason": "missing diluted shares"}}),
         _entry("LOWQ", _co(qlabel="low")), _entry("STALE", _co(), bars=_bars(900, last="2026-11-01")),
         _entry("ILLIQ", _co(), bars=_bars(900, vol=10)), _entry("KNIFE", _co(), bars=_bars(900, step=-0.003)),
         _entry("SHORTPX", _co(), n=300)] + [_entry(f"OK{i}", _co(base=110 + 20 * i, bear=80 + 5 * i, q=0.5 + i / 20)) for i in range(6)]
    R = C.rank_entries(E, tmp_path, {}, "2026-12-11", "2026-12-11", with_betas=False)
    by = {r["ticker"]: r for r in R["rows"]}
    assert R["layer"] == "research" and R["authorizes_trades"] is False and "does not drive" in R["disclaimer"]
    assert by["NOID"]["level"] == 1 and "identifier" in by["NOID"]["stops_at"]
    assert by["NOSTMT"]["level"] == 2 and "statements" in by["NOSTMT"]["stops_at"]
    assert by["SHORTREV"]["level"] == 3 and "3 fiscal years" in by["SHORTREV"]["stops_at"]
    assert by["NOVAL"]["level"] == 4 and "missing diluted shares" in by["NOVAL"]["stops_at"]
    for t, why in (("LOWQ", "quality low"), ("STALE", "price stale"), ("ILLIQ", "traded value"), ("KNIFE", "falling-knife")):
        assert by[t]["level"] == 6 and why in by[t]["stops_at"] and "rank" not in by[t], t
    assert by["SHORTPX"]["level"] == 7          # as coded in v4: level >= 5 passing every gate is promoted (documented)
    el = sorted((r for r in R["rows"] if r.get("rank")), key=lambda r: r["rank"])
    assert R["eligible"] == len(el) == 7 and sum(R["ladder_counts"].values()) == len(E)
    for r in el:
        assert set(r["components"]) == set(C.WEIGHTS) and 0 <= r["score"] <= 1 and r["missing_components"] == []
    ok = {r["ticker"]: r for r in el if r["ticker"].startswith("OK")}
    assert ok["OK5"]["components"]["valuation"] > ok["OK0"]["components"]["valuation"]       # more convergence upside, higher percentile
    assert C.WEIGHTS == {"valuation": 0.40, "downside": 0.10, "quality": 0.20, "strength": 0.05, "confidence": 0.15, "risk": 0.10}


def test_missing_component_is_dropped_and_weights_renormalised(tmp_path):
    co = _co()
    co["quality"]["dimensions"] = {}                                              # no balance-sheet strength
    E = [_entry("A", co)] + [_entry(f"B{i}", _co(base=120 + i)) for i in range(3)]
    R = C.rank_entries(E, tmp_path, {}, "2026-12-11", "2026-12-11", with_betas=False)
    a = next(r for r in R["rows"] if r["ticker"] == "A")
    assert a["missing_components"] == ["strength"]
    w = {k: v for k, v in C.WEIGHTS.items() if k != "strength"}
    assert abs(a["score"] - round(sum(w[k] * a["components"][k] for k in w) / sum(w.values()), 4)) < 1e-4


def test_convergence_reprices_with_the_production_valuation_function():
    q = {"kind": "dcf", "revenue0": 1000.0, "g0": 0.05, "g_terminal": 0.025, "margin": 0.2, "tax": 0.21, "da_pct": 0.03, "capex_pct": 0.04,
         "nwc_pct": 0.05, "wacc": 0.09, "ronic": 0.12, "years": 10, "debt": 100.0, "cash": 50.0, "minority": 0.0, "shares": 10.0}
    base = V.value_per_share(q)
    v = {"status": "valued", "inputs_js": q, "scenarios": {"base": 2 * base, "bear": base, "bull": 3 * base}, "expected_returns": {"dividend_yield": 0.01}}
    r = C.reprice(v, base / 2)
    assert abs(r["values"]["base"] - base) < 1e-9 and abs(r["values"]["bear"] - base / 2) < 1e-9          # scenarios move with the base
    assert abs(r["expected_annual"]["base"] - (2 ** (1 / V.HORIZON_YEARS) - 1 + 0.01)) < 1e-12 and abs(r["upside"] - 1.0) < 1e-12
    assert C.reprice({"status": "not_valued"}, 10) is None and C.reprice(v, None) is None


def test_point_in_time_history_hides_later_and_same_day_filings():
    h = {"revenue": {"kind": "flow", "obs": {"2022-12-31": [["2023-02-10", 100.0, "10-K"], ["2024-02-10", 90.0, "10-K/A"]],
                                              "2023-12-31": [["2024-02-10", 120.0, "10-K"]]}}}
    a = CV.hist_as_of(h, "2024-02-10")                                            # filed that day: not yet usable
    assert list(a["revenue"]["obs"]) == ["2022-12-31"] and a["revenue"]["obs"]["2022-12-31"] == [["2023-02-10", 100.0, "10-K"]]
    assert fm.annual_values(a, "revenue") == [("2022-12-31", 100.0)]           # the restatement is invisible until filed
    assert fm.annual_values(CV.hist_as_of(h, "2024-02-11"), "revenue") == [("2022-12-31", 90.0), ("2023-12-31", 120.0)]
    assert CV.hist_as_of(h, "2023-01-01") == {}


def test_split_basis_restates_shares_filed_before_a_split():
    I = {"inst": {"shares_outstanding": 100.0}, "flow": {"shares_diluted": 98.0, "eps_diluted": 15.0},
         "fmeta": {"shares_outstanding": {"end": "2025-03-31"}, "shares_diluted": {"end": "2024-12-31"}, "eps_diluted": {"end": "2024-12-31"}}}
    out = CV.split_basis(I, [("2025-06-10", 15.0)])
    assert out["inst"]["shares_outstanding"] == 1500.0 and out["flow"]["shares_diluted"] == 1470.0 and out["flow"]["eps_diluted"] == 1.0
    J = {"inst": {"shares_outstanding": 100.0}, "flow": {}, "fmeta": {"shares_outstanding": {"end": "2025-09-30"}}}
    assert CV.split_basis(J, [("2025-06-10", 15.0)])["inst"]["shares_outstanding"] == 100.0       # filed after the split: unchanged


@pytest.mark.skipif(not (ROOT / "docs/history/fundamentals.json").exists(), reason="stored filings not present")
def test_replay_ignores_information_after_the_date():
    D = CV.dataset(ROOT / "docs")
    keep = [u for u in D["universe"] if u["ticker"] in ("AAPL", "MSFT", "KO", "PG", "JNJ", "XOM", "V", "MA", "HD", "PEP")]
    D["universe"] = keep
    asof = "2025-06-30"
    before = CV.research_as_of(D, ROOT / "docs", asof)
    h = json.loads(json.dumps(D["histories"]["AAPL"]))                            # a filing dated after `asof` with absurd figures
    for item in ("revenue", "operating_income", "net_income", "ocf"):
        if item in h:
            h[item]["obs"]["2025-09-27"] = [["2025-10-31", 1e15, "10-K"]]
    D["histories"]["AAPL"] = h
    D["bars"] = {t: b + [["2025-07-15", 0, 0, 0, 1e6, 1e6, 1e12]] if t == "AAPL" else b for t, b in D["bars"].items()}
    after = CV.research_as_of(D, ROOT / "docs", asof)
    strip = lambda R: [{k: v for k, v in r.items() if k != "betas"} for r in R["rows"]]   # noqa: E731
    assert json.dumps(strip(before), sort_keys=True, default=str) == json.dumps(strip(after), sort_keys=True, default=str)
    assert all(r.get("price_date", asof) <= asof for r in after["rows"])
