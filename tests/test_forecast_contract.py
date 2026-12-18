"""Unified forecast contract (research layer, shadow): one record per security, horizon and benchmark; uncertainty lowers
conviction and size; alpha only behind the point-in-time validation gate."""
import json
import math
from datetime import datetime, timezone

from compass import forecast_contract as FC


GATE_OK = {"window": {"first_evaluated_month": "2023-01-31"}, "ic": {"research": {"6m": {"n": 41, "mean_ic": 0.06, "p_two_sided": 0.01}}}}


def _docs(tmp, validation=GATE_OK):
    d = tmp / "docs"
    (d / "market/prices").mkdir(parents=True)
    (d / "research").mkdir()
    (d / "history").mkdir()
    def bars(vol, n=300, seed=1):
        out, p = [], 100.0
        for i in range(n):
            p *= 1 + vol / math.sqrt(252) * math.sin(i * 1.7 + seed)
            out.append([f"2025-{1 + i // 28 % 12:02d}-{1 + i % 28:02d}", p, p, p, p, p, 1000])
        return {"bars": out}
    (d / "market/prices/SPY.json").write_text(json.dumps(bars(0.15)))
    (d / "market/prices/NOVOLROW.json").write_text(json.dumps(bars(0.30, seed=3)))
    rows = [{"ticker": f"S{i}", "level": 7, "score": 0.5 + i / 40, "vol": 0.20 + (0.30 if i == 9 else 0), "betas": {"market": 1.2}, "currency": "USD",
             "components": {"valuation": 0.9, "quality": 0.6}, "worst_stress": -0.2, "price_date": "2026-12-11", "valuation_date": "2026-12-10"} for i in range(10)]
    rows += [{"ticker": "GATED", "level": 2, "score": 0.99, "vol": 0.25}, {"ticker": "NOVOLROW", "level": 2}, {"ticker": "NOTHING", "level": 1}]
    (d / "research/research_ranking.json").write_text(json.dumps({"generated": "2026-12-11", "version": "selection-1.0.0", "weights": {"valuation": 0.4, "quality": 0.2}, "rows": rows}))
    if validation is not None:
        (d / "research/research_ranking_validation.json").write_text(json.dumps(validation))
    (d / "history/research_memory.json").write_text(json.dumps({"companies": {"S5": [{"date": "2026-12-01", "thesis": {"invalidation": [{"metric": "quality_overall", "op": "<", "threshold": 0.5, "current": 0.7, "text": "quality falls"}]}, "review": {}}]}}))
    return d


def test_contract_fields_horizons_and_uncertainty(tmp_path):
    F = FC.build(_docs(tmp_path), now=datetime(2026, 12, 15, tzinfo=timezone.utc))
    assert F["status"] == "shadow" and F["horizons"] == [1, 3, 6, 12] and F["layer"] == "research" and F["authorizes_trades"] is False
    assert F["signal_gate"]["passed"] and F["model"]["ic_applied"] == FC.IC_PRIOR
    r = FC.record(F, "S5", 12)
    for k in ("expected_return", "expected_excess", "p_outperform", "excess_interval_90", "residual_vol_h", "p05_return", "es95_return", "signal", "model", "vintage", "forecast_at", "invalidation", "benchmark"):
        assert k in r, k
    assert r["invalidation"][0]["text"] == "quality falls" and r["vintage"]["ranking"] == "2026-12-11" and r["model"]["calibrated"] is False
    lo, hi = r["excess_interval_90"]
    assert lo < r["expected_excess"] < hi and r["p05_return"] < r["expected_return"] and r["es95_return"] < r["p05_return"]
    for h in (1, 3):                                                            # no validated short-horizon signal
        x = FC.record(F, "S9", h)
        assert x["expected_excess"] == 0 and abs(x["p_outperform"] - 0.5) < 1e-12 and x["sizing_hint"] == 0
    assert FC.record(F, "S9", 12)["expected_excess"] > FC.record(F, "S1", 12)["expected_excess"]   # higher composite, higher alpha
    a, b = FC.record(F, "S8", 12), FC.record(F, "S9", 12)                       # S9: much higher volatility
    assert b["residual_vol_h"] > a["residual_vol_h"]
    assert b["sizing_hint"] / b["conviction"] < a["sizing_hint"] / a["conviction"]      # more uncertainty, smaller size per unit of conviction
    assert FC._size(0.3, 0.40) < FC._size(0.3, 0.20) and FC._size(-0.1, 0.2) == 0
    assert FC.record(F, "S0", 12)["expected_excess"] < 0                       # the lowest composite gets a negative alpha
    g = FC.record(F, "GATED", 12)
    assert g["expected_excess"] == 0 and not g["signal"]["eligible"]            # failed gates: no alpha, still a risk forecast
    assert FC.record(F, "NOVOLROW", 12)["vol_source"].startswith("price store") and FC.record(F, "NOVOLROW", 12)["beta_source"].startswith("1-year regression")
    assert {s["ticker"] for s in F["skipped"]} == {"NOTHING"}                   # missing data listed, never invented


def test_interval_scales_with_horizon_and_ledger_is_append_only(tmp_path):
    d = _docs(tmp_path)
    F = FC.build(d, now=datetime(2026, 12, 15, tzinfo=timezone.utc))
    r3, r12 = FC.record(F, "S5", 3), FC.record(F, "S5", 12)
    assert abs(r12["residual_vol_h"] / r3["residual_vol_h"] - 2.0) < 1e-9       # sqrt(12/3)
    p = d / "history/security_forecast_ledger.jsonl"
    n = FC.append_ledger(p, F)
    assert n == 2 * len(F["securities"]) and FC.append_ledger(p, F) == 0        # once per month
    G = FC.build(d, now=datetime(2027, 1, 4, tzinfo=timezone.utc))
    before = p.read_text()
    assert FC.append_ledger(p, G) == n and p.read_text().startswith(before)     # new month appended, history untouched


def test_walk_forward_evaluation_scores_matured_forecasts_and_keeps_failures(tmp_path):
    d = tmp_path / "docs"
    (d / "market/prices").mkdir(parents=True)
    from datetime import date, timedelta
    days = [(date(2025, 1, 1) + timedelta(days=i)).isoformat() for i in range(500)]
    (d / "market/prices/SPY.json").write_text(json.dumps({"bars": [[x, 0, 0, 0, 100, 100, 1] for x in days]}))
    (d / "market/prices/UP.json").write_text(json.dumps({"bars": [[x, 0, 0, 0, 100 * 1.001 ** i, 100 * 1.001 ** i, 1] for i, x in enumerate(days)]}))
    (d / "market/prices/DN.json").write_text(json.dumps({"bars": [[x, 0, 0, 0, 100 * 0.999 ** i, 100 * 0.999 ** i, 1] for i, x in enumerate(days)]}))
    led = d / "ledger.jsonl"
    rows = [{"month": "2025-01", "at": "2025-01-05T00:00:00Z", "t": t, "h": 3, "b": "SPY", "er": 0.02, "ex": 0.01, "sd": 0.05, "v": "x", "s": "Tech", "c": "USA", "mc": "large", "rg": "Expansion"}
            for t in ("UP", "DN")] + [{"month": "2026-03", "at": "2026-03-01T00:00:00Z", "t": "UP", "h": 12, "b": "SPY", "er": 0.1, "ex": 0.01, "sd": 0.1, "v": "x"}]
    led.write_text("\n".join(json.dumps(r) for r in rows))
    E = FC.evaluate(d, led, today="2026-01-01")
    assert E["matured"] == 2 and E["pending"] == 1
    o = E["overall"]["3m"]
    assert o["n"] == 2 and o["hit_rate"] == 0.5 and o["status"].startswith("insufficient")       # one hit, one failure, both kept
    assert {m["t"] for m in E["largest_misses"]} == {"UP", "DN"} and E["by_sector"]["3m|Tech"]["n"] == 2
    up = next(m for m in E["largest_misses"] if m["t"] == "UP")
    assert abs(up["realised_excess"] - (1.001 ** 90 - 1)) < 0.01                                      # 3 months after the forecast date, not before


def test_signal_gate_withholds_alpha_unless_the_research_ranking_validates(tmp_path):
    for i, val in enumerate((None,                                                                        # no validation at all
                             {"ic": {"research": {"6m": {"n": 41, "mean_ic": -0.0565, "p_two_sided": 0.054}}}},   # this release's result
                             {"ic": {"research": {"6m": {"n": 41, "mean_ic": 0.03, "p_two_sided": 0.20}}}})):    # positive, not significant
        F = FC.build(_docs(tmp_path / str(i), val), now=datetime(2026, 12, 15, tzinfo=timezone.utc))
        assert not F["signal_gate"]["passed"] and F["model"]["ic_applied"] == 0.0 and F["model"]["ic_prior"] == FC.IC_PRIOR
        for s in F["securities"]:
            for h in s["horizons"].values():
                assert h["expected_excess"] == 0 and h["sizing_hint"] == 0 and h["alpha_applied"] is False and abs(h["p_outperform"] - 0.5) < 1e-12
        r = FC.record(F, "S5", 12)
        assert r["excess_interval_90"][0] < 0 < r["excess_interval_90"][1] and r["p05_return"] < r["expected_return"]   # still a risk forecast
