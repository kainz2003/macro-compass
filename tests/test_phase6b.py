
"""Phase 6B: industry KPIs, trends, earnings-quality evidence, valuation engine and its invariants, JS/Python parity."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from compass import kpis, valuation as val
from compass.stockresearch import month_end

ROOT = Path(__file__).parent.parent
BASE = {
    "kind": "dcf",
    "revenue0": 100e9,
    "g0": 0.08,
    "g_terminal": 0.025,
    "margin": 0.20,
    "tax": 0.21,
    "da_pct": 0.04,
    "capex_pct": 0.05,
    "nwc_pct": 0.10,
    "wacc": 0.09,
    "years": 10,
    "roic_base": 0.15,
    "debt": 30e9,
    "cash": 10e9,
    "minority": 1e9,
    "shares": 5e9,
}


def vps(**kw):
    return val.value_per_share(dict(BASE, **kw))


# ------------------------------------------------------------------ valuation invariants (Part 8)
def test_higher_wacc_never_increases_dcf_value():
    for roic in (None, 0.05, 0.15, 0.40):
        v = [vps(wacc=w, roic_base=roic) for w in np.arange(0.05, 0.16, 0.005)]
        assert all(b <= a + 1e-9 for a, b in zip(v, v[1:])), roic


def test_higher_terminal_growth_never_reduces_dcf_value():
    for roic in (None, 0.05, 0.09, 0.15, 0.40):
        v = [vps(g_terminal=g, roic_base=roic) for g in np.arange(0.0, 0.041, 0.0025)]
        assert all(b >= a - 1e-9 for a, b in zip(v, v[1:])), roic


def test_more_net_debt_reduces_equity_value():
    assert vps(debt=40e9) < vps() < vps(cash=20e9)
    assert vps(minority=5e9) < vps()
    b = val.bridge(100.0, 30.0, 10.0, 2.0, 4.0)
    assert b["equity_value"] == 78.0 and b["value_per_share"] == 19.5
    assert val.bridge(100.0, None, None, None, 0)["value_per_share"] is None


def test_terminal_value_undefined_when_wacc_not_above_growth():
    assert vps(wacc=0.025) is None and vps(wacc=0.02) is None
    assert val.value_per_share({
        "kind": "ri",
        "book": 1,
        "roe": 0.1,
        "coe": 0.02,
        "g": 0.03,
        "shares": 1,
    }) is None


def test_ri_and_capitalisation_formulas():
    assert val.justified_pb(0.15, 0.10, 0.03) == pytest.approx(12 / 7)
    assert val.justified_pb(0.10, 0.10, 0.03) == pytest.approx(1.0)
    assert val.capitalise(10, 0.08, 0.02) == pytest.approx(10 * 1.02 / 0.06)

    q = {
        "kind": "ri",
        "book": 50e9,
        "roe": 0.12,
        "coe": 0.10,
        "g": 0.025,
        "shares": 1e9,
    }
    assert val.value_per_share(q) == pytest.approx(50 * (0.095 / 0.075))
    assert val.value_per_share(dict(q, coe=0.11)) < val.value_per_share(q)


def test_dcf_mechanics_hand_check():
    p = dict(BASE, ronic=0.15, years=2, g0=0.10, g_terminal=0.02)
    r = val.dcf_fcff(p)

    r1 = 110e9
    f1 = r1 * 0.2 * 0.79 + r1 * 0.04 - r1 * 0.05 - 10e9 * 0.10
    r2 = r1 * 1.02
    f2 = r2 * 0.2 * 0.79 + r2 * 0.04 - r2 * 0.05 - (r2 - r1) * 0.10
    tv = r2 * 1.02 * 0.2 * 0.79 * (1 - 0.02 / 0.15) / (0.09 - 0.02)

    assert r["ev"] == pytest.approx(f1 / 1.09 + f2 / 1.09 ** 2 + tv / 1.09 ** 2)
    assert 0 < r["terminal_share"] < 1


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_value_per_share_matches_python():
    cases = [
        BASE,
        dict(BASE, roic_base=None),
        dict(BASE, wacc=0.12, g_terminal=0.03),
        dict(BASE, g0=-0.05, margin=0.08),
        {
            "kind": "ri",
            "book": 50e9,
            "roe": 0.12,
            "coe": 0.10,
            "g": 0.025,
            "shares": 1e9,
        },
        {
            "kind": "cap",
            "cf": 3e9,
            "coe": 0.085,
            "g": 0.025,
            "shares": 0.7e9,
        },
    ]

    js = (
        "const M=require(%r);const C=%s;"
        "console.log(JSON.stringify(C.map(q=>M.valuePerShare(q))));"
        % (str(ROOT / "docs/js/analysis.js"), json.dumps(cases))
    )

    out = json.loads(
        subprocess.run(
            ["node", "-e", js],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )

    for q, j in zip(cases, out):
        assert j == pytest.approx(val.value_per_share(q), rel=1e-12)


def test_method_selection_by_company_type():
    I = {
        "flow": {
            "revenue": 10e9,
            "operating_income": 2e9,
            "ocf": 2.5e9,
            "capex": 0.5e9,
        },
        "inst": {},
        "hist": {},
        "imeta": {},
    }

    assert val.select_method("bank", "mature", None, I)[0] == "residual_income"
    assert val.select_method("insurer", "mature", None, I)[0] == "residual_income"
    assert val.select_method("reit", "mature", None, I)[0] == "ffo_capitalisation"
    assert val.select_method("mining", "mature", None, I)[0] == "normalised_fcf"
    assert val.select_method("software", "mature", None, I)[0].startswith("dcf_fcff")

    loss = dict(
        I,
        flow={
            "revenue": 10e9,
            "operating_income": -1e9,
            "ocf": -1e9,
            "capex": 0.5e9,
        },
    )
    assert val.select_method("software", "growth", None, loss)[0] == "revenue_multiple"


def test_cannot_value_when_required_inputs_missing():
    I = {
        "flow": {
            "revenue": 10e9,
            "operating_income": 2e9,
        },
        "inst": {},
        "hist": {},
        "imeta": {},
    }
    rec = {"archetype": "software", "lifecycle": {"label": "mature"}}

    r = val.value_company(
        "X",
        I,
        rec,
        None,
        {"date": "2026-12-01"},
        {},
    )

    assert r["status"] == "not_valued"
    assert "price" in r["reason"]
    assert "value_per_share" not in r


# ------------------------------------------------------------------ KPIs, peers, trends, earnings quality
def test_trend_classification_is_material_and_sign_consistent():
    s = [
        (str(2015 + i), v)
        for i, v in enumerate([0.20, 0.21, 0.22, 0.23, 0.24, 0.25])
    ]

    assert kpis.trend(s, 5, 1)["state"] == "improving"
    assert kpis.trend(s, 5, -1)["state"] == "deteriorating"

    flat = [(str(2015 + i), 0.200 + 0.0005 * (i % 2)) for i in range(6)]
    assert kpis.trend(flat, 5, 1)["state"] == "stable"
    assert kpis.trend(s[:2], 3, 1) is None

    assert kpis.trend(
        [("2020", 0.1), ("2021", float("nan")), ("2022", 0.2)],
        3,
        1,
    ) is None


def test_assessment_is_tempered_by_absolute_quality():
    assert kpis.assessment(90, 80) == "strong"
    assert kpis.assessment(90, 10) == "weak"
    assert kpis.assessment(None, None) == "no comparable peers"
    assert kpis.assessment(None, 80) == "strong (absolute)"


def test_peer_stats_requires_minimum_group():
    groups = {
        f"T{i}": {
            "industry": "A" if i < 3 else "B",
            "archetype": "x",
            "sector": "s",
            "universe": "u",
        }
        for i in range(8)
    }
    values = {f"T{i}": float(i) for i in range(8)}

    r = kpis.peer_stats(values, groups, "T0")
    assert r["level"] != "industry" and r["n"] >= 5
    assert kpis.peer_stats({}, groups, "T0") is None


def test_catalogue_documents_every_kpi():
    cat = kpis.catalogue()
    assert len(cat) >= 20

    for k in cat:
        assert k["formula"]
        assert k["significance"]
        assert k["unit"]
        assert k["source"]
        assert k["direction"] in (1, -1, 0)
        assert "limitations" in k
        assert "applies_to" in k


def test_research_summary_reads_real_phase6a_run():
    p = ROOT / "docs/research/stock_research.json"

    if not p.exists():
        pytest.skip("no research archive")

    r = kpis.research_summary(json.loads(p.read_text()))

    # Expected values reflect the actual archived Phase 6A research run.
    assert r["coverage"] == pytest.approx(0.815, abs=0.001)

    assert r["validation_12m"]["mean_ic"] == pytest.approx(
        0.0347432546, abs=1e-6
    )
    assert r["validation_12m"]["t_hac"] == pytest.approx(
        5.25863098, abs=1e-5
    )

    assert r["holdout_12m"]["mean_ic"] == pytest.approx(
        0.06267891, abs=1e-6
    )

    assert r["in_production_score"] is False
    assert kpis.research_summary({"meta": {"status": "running"}}) is None


# ------------------------------------------------------------------ data quality
def test_partial_final_month_is_dropped():
    idx = pd.bdate_range("2026-10-01", "2026-12-08")
    df = pd.DataFrame(
        {"A": np.arange(len(idx), dtype=float)},
        index=idx,
    )

    m = month_end(df, idx.max())
    assert list(m.index.strftime("%Y-%m")) == ["2026-10", "2026-11"]

    full = df.loc[:"2026-11-30"]
    assert list(month_end(full, full.index.max()).index.strftime("%Y-%m")) == [
        "2026-10",
        "2026-11",
    ]


def test_peer_percentile_treats_float_noise_as_ties():
    groups = {
        f"T{i}": {
            "industry": "A",
            "archetype": "x",
            "sector": "s",
            "universe": "u",
        }
        for i in range(8)
    }

    vals = {
        k: (0.1 if i % 2 else 0.30000000000000004 / 3)
        for i, k in enumerate(groups)
    }

    assert kpis.peer_stats(vals, groups, "T0")["pct"] == 50.0
