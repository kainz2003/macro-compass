"""Point-in-time regime history, strategy simulation, statistics; TSMC-type currency anomalies; valuation gaps."""
import json

import numpy as np
import pytest

from compass import regime_backtest as rb
from compass.forecast import add_months


def months(start, n):
    out, m = [], start
    for _ in range(n):
        out.append(m)
        m = add_months(m, 1)
    return out


def panel(n=240, jump_at=None, seed=3):
    rng = np.random.default_rng(seed)
    ms = months("2000-01", n)
    cli = 100 + np.cumsum(rng.normal(0, 0.15, n))
    if jump_at is not None:
        cli[jump_at:] += 3.0
    eq = 100 * np.exp(np.cumsum(rng.normal(0.006, 0.045, n)))
    S = {"OECD:CLI:AAA": {"obs": [[m, float(v), "observation (revised)"] for m, v in zip(ms, cli)]},
         "BIS:CBPOL:AAA": {"obs": [[m, 2.0 + 0.01 * i, "o"] for i, m in enumerate(ms)]},
         "IMF:PCPIPCH:AAA": {"obs": [[str(y), 2.0 + (y % 3), "actual"] for y in range(1999, 2021)]},
         "IMF:NGDP_RPCH:AAA": {"obs": [[str(y), float(rng.normal(2, 2)), "actual"] for y in range(1999, 2022)]},
         "IMF:LUR:AAA": {"obs": [[str(y), 5.0 + rng.normal(), "actual"] for y in range(1999, 2022)]},
         "YF:EAA:AAA": {"obs": [[f"{m}-28", float(v), "m"] for m, v in zip(ms, eq)]}}
    return {"series": S}, ms


def test_classification_uses_only_published_data():
    P, ms = panel(jump_at=100)
    from compass.forecast import annual, monthly
    cli, pol = monthly(P, "OECD:CLI:AAA"), monthly(P, "BIS:CBPOL:AAA")
    cpi, _ = annual(P, "IMF:PCPIPCH:AAA")
    before = rb.classify(P, "AAA", ms[101], cli, pol, cpi)                 # the jump month is not yet public (2-month lag)
    after = rb.classify(P, "AAA", ms[102], cli, pol, cpi)
    assert before["evidence"][0]["as_of"] == ms[99] and after["evidence"][0]["as_of"] == ms[100]
    assert after["evidence"][0]["change_3m"] > before["evidence"][0]["change_3m"] + 2.5
    mar, apr = rb.classify(P, "AAA", "2010-03", cli, pol, cpi), rb.classify(P, "AAA", "2010-04", cli, pol, cpi)
    assert mar["inflation"]["year"] == 2008 and apr["inflation"]["year"] == 2009       # IMF annual CPI usable from April
    assert after["evidence"][0]["quality"].startswith("revised")


def test_weights_earn_next_month_and_quarterly_rebalance():
    recs = {m: {"phase": "contraction" if i % 2 else "expansion", "liquidity": None} for i, m in enumerate(months("2000-01", 40))}
    eq = {m: 100 * 1.01 ** i for i, m in enumerate(months("2000-01", 41))}
    sim = rb.simulate(months("2000-01", 40), recs, eq, {}, "phase", "fixed", "M")
    r0 = sim["rows"][0]
    assert r0["decided"] == "2000-01" and r0["month"] == "2000-02" and r0["w_equity"] == 1.0
    assert r0["r"] == pytest.approx(1.0 * 0.01)                                            # no cash yield available: 0, stated
    q = rb.simulate(months("2000-01", 40), recs, eq, {}, "phase", "fixed", "Q")
    changes = [x["decided"] for a, x in zip(q["rows"], q["rows"][1:]) if x["w_equity"] != a["w_equity"]]
    assert all(int(m[5:7]) % 3 == 0 for m in changes)


def test_statistics_and_multiple_testing():
    rng = np.random.default_rng(1)
    a = rng.normal(0.004, 0.02, 240)
    t = rb.nw_t(a)
    ci = rb.bootstrap_ci(a, 500, 6, 7)
    assert t > 2 and ci[0] < a.mean() * 12 < ci[1]
    q = rb._qvalues({"x": 0.001, "y": 0.04, "z": 0.5})
    assert q["x"] <= q["y"] <= q["z"] and q["x"] == pytest.approx(0.003)
    assert rb.nw_t(np.zeros(5)) is None


def test_build_permanent_records_and_outputs(tmp_path):
    P, _ = panel()
    (tmp_path / "research/global").mkdir(parents=True)
    (tmp_path / "research/global/macro_panel.json").write_text(json.dumps(P))
    r = rb.build(tmp_path, today="2020-01-15")
    assert r["economies"] == 1 and r["tests"] == 16
    p = tmp_path / f"research/regime_backtest/{rb.VERSION}/AAA.json"
    E = json.loads(p.read_text())
    assert {"phase|fixed|M", "phase_policy|vol_scaled|Q"} <= set(E["variants"]) and E["accuracy"]["months_scored"] > 24
    v = E["variants"]["phase|fixed|M"]["vs_local"]
    for k in ("annualised", "sharpe", "sortino", "max_drawdown", "information_ratio", "tracking_error", "t_nw", "excess_ci90", "halves", "rolling_latest", "by_regime", "deterioration", "attribution"):
        assert k in v
    first = E["records"][0]
    assert first["estimates_at_time"]["months_of_evidence"] == 0 and "rationale" in first          # nothing known before the first month
    E["records"][5]["phase"] = "recovery" if E["records"][5]["phase"] != "recovery" else "slowdown"
    p.write_text(json.dumps(E))
    rb.build(tmp_path, today="2020-01-15")
    E2 = json.loads(p.read_text())
    assert E2["records"][5]["phase"] == E["records"][5]["phase"] and E2["revision_drift_months"] == 1   # stored month kept; drift counted
    S = json.loads((tmp_path / f"research/regime_backtest/{rb.VERSION}/summary.json").read_text())
    assert S["results"]["AAA"]["phase|fixed|M"]["vs_local"]["q"] is not None and S["multiple_testing"]["tests"] == 16
    assert any("survivorship" in d for d in E2["disclosures"])


# ------------------------------------------------------------------ TSMC-type anomalies
def _fx(tmp_path, ccy, usd_per):
    (tmp_path / "market/prices").mkdir(parents=True, exist_ok=True)
    (tmp_path / f"market/prices/{ccy}USD_X.json").write_text(json.dumps({"bars": [["2026-12-11", 0, 0, 0, usd_per, usd_per, 0]]}))


def test_cross_currency_valuation_is_converted_or_unavailable(tmp_path, monkeypatch):
    from compass import fx, market
    info = {"marketCap": 1.709e12, "currency": "USD", "financialCurrency": "TWD", "totalDebt": 9.5e11, "totalCash": 2.9e12,
            "freeCashflow": 1.0426e12, "totalRevenue": 3.6e12, "ebitda": 2.4e12, "netIncomeToCommon": 1.7e12}
    monkeypatch.setattr(fx, "DOCS", tmp_path)
    fx._usd_per.cache_clear()
    none = market.valuation_metrics(info, 329.0, [])
    assert none["enterprise_value"] is None and none["fcf_yield"] is None and "no stored FX" in none["currency_note"]
    _fx(tmp_path, "TWD", 0.03026)
    fx._usd_per.cache_clear()
    v = market.valuation_metrics(info, 329.0, [])
    assert v["enterprise_value"] > 0 and v["fcf_yield"] == pytest.approx(1.0426e12 * 0.03026 / 1.709e12) and v["fcf_yield"] < 0.03
    assert v["dividend_yield"] is None or v["dividend_yield"] >= 0
    raw = market.valuation_metrics({**info, "financialCurrency": "USD"}, 329.0, [])
    assert raw["fcf_yield"] > 0.5                                                              # what the mixed-unit ratio looked like


def test_valuation_explains_missing_inputs():
    from compass.valuation import value_company
    I = {"flow": {}, "inst": {}, "hist": {}, "fmeta": {}, "imeta": {}, "provider": {}, "mcap": 1.7e12}
    out = value_company("TSM", I, {"archetype": "semiconductors", "lifecycle": {"label": "Growth"}}, 329.0, {"date": "2026-12-11"}, {})
    assert out["status"] == "not_valued" and "diluted shares" in out["missing_inputs"] and "filed income and cash-flow statements" in out["missing_inputs"]
    assert "IFRS" in out["reason"]


def test_forward_returns_are_yield_based_not_historical(tmp_path):
    from compass.cross_asset import forward_returns
    (tmp_path / "market/prices").mkdir(parents=True)
    (tmp_path / "market/prices/SPY.json").write_text(json.dumps({"bars": [["2026-12-10", 0, 0, 0, 600.0, 600.0, 1]], "dividends": [["2026-03-20", 2.0], ["2026-06-20", 2.0], ["2026-09-19", 2.0], ["2026-12-05", 2.0], ["2025-12-01", 9.0]]}))
    f = forward_returns({"available": True, "y10": 4.5, "y3m": 4.0, "breakeven_10y": 2.2, "real_10y": 2.3, "as_of": "2026-12"}, {"high yield": {"oas": 3.0}}, tmp_path)
    rows = {r["symbol"]: r for r in f["rows"]}
    assert rows["IEF"]["expected"] == pytest.approx(0.045) and rows["BIL"]["kind"] == "observed"
    assert rows["HYG"]["expected"] == pytest.approx(0.045 + 0.03 - 0.021)
    assert rows["SPY"]["expected"] == pytest.approx(8 / 600 + 0.015 + 0.022) and rows["EFA"]["kind"] == "unavailable"
    assert forward_returns({"available": False}, {}, tmp_path)["available"] is False
