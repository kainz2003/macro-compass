"""Model governance, the research registry and growth-at-risk. Synthetic data only."""
import json
import math

import numpy as np
import pytest

from compass import model_governance as g
from compass import growth_risk, transmission


def test_distribution_helpers():
    assert g.tcdf(2.0, 10) == pytest.approx(0.96331, abs=1e-4) and g.tcdf(-1.0, 5) == pytest.approx(0.18161, abs=1e-4)
    assert g.ninv(0.975) == pytest.approx(1.959964, abs=1e-6) and g.ninv(0.01) == pytest.approx(-2.326348, abs=1e-6)
    assert g.bh({"a": 0.001, "b": 0.5}) == {"a"}


def test_dm_and_deterioration_monitor():
    rng = np.random.default_rng(0)
    eb = rng.normal(0, 1.0, 60)
    good = g.dm_test(rng.normal(0, 0.6, 60), eb)
    assert good["loss_ratio"] < 1 and good["p_value"] < 0.01
    em = np.r_[rng.normal(0, 0.5, 50), rng.normal(0, 1.6, 12)]
    eb2 = rng.normal(0, 1.0, 62)
    m = g.monitor(em, eb2, window=8)
    assert m["status"] == "deteriorating" and m["cusum_alarm_at"] is not None and m["cusum_alarm_at"] >= 45
    assert g.cusum_alarm(rng.normal(0, 0.6, 80), rng.normal(0, 1, 80)) is None
    assert g.monitor([0.1] * 5, [0.2] * 5)["status"] == "insufficient"


def test_calibration_decomposition_and_regimes():
    rng = np.random.default_rng(1)
    p = np.repeat([0.05, 0.15, 0.35, 0.75], 100)
    y = (rng.random(400) < p).astype(float)
    c = g.calibration(p, y)
    assert c["brier"] == pytest.approx(c["reliability"] - c["resolution"] + c["uncertainty"], abs=1e-12)
    assert c["reliability"] < 0.01 and abs(c["calibration_in_the_large"]) < 0.05
    br = g.by_regime([1, 1, 3], [2, 2, 1], ["x", "x", "y"])
    assert br["x"]["loss_ratio"] == pytest.approx(0.25) and br["y"]["loss_ratio"] == pytest.approx(9.0)


def test_stability_detects_breakdown():
    rng = np.random.default_rng(2)
    x = rng.normal(size=240)
    y = np.r_[0.8 * x[:180], -0.8 * x[180:]] + rng.normal(0, 0.3, 240)
    assert g.stability(y, x, 60)["status"] == "breakdown"
    y2 = 0.8 * x + rng.normal(0, 0.3, 240)
    assert g.stability(y2, x, 60)["status"] == "stable"


def test_deflated_sharpe_penalises_trials():
    one, many = g.deflated_sharpe(0.15, 240, 1), g.deflated_sharpe(0.15, 240, 100)
    assert one > 0.95 and many < one and g.deflated_sharpe(0.0, 240, 1) == pytest.approx(0.5)


def test_registry_locks_rejections_and_needs_a_holdout(tmp_path):
    R = g.Registry(tmp_path / "log.jsonl")
    spec = {"candidate": "x"}
    assert R.evaluate("s:x", "fam", spec, False, {}, "2020-01-01", "2020-02-01")["decision"] == "rejected"
    assert R.evaluate("s:x", "fam", spec, False, {}, "2020-01-01", "2020-03-01") is R.entries[-1] and len(R.entries) == 1      # idempotent
    d = R.evaluate("s:x", "fam", spec, True, {}, "2021-06-01", "2021-07-01")                                              # passes, no holdout
    assert d["decision"] == "locked" and "17 so far" in d["reason"]
    v = R.evaluate("s:x", "fam", {"candidate": "x", "window": 24}, True, {}, "2021-07-01", "2021-07-01")                  # variant of a rejected idea
    assert v["decision"] == "locked" and v["variant_of_rejected"] and R.trials("fam") == 2
    assert R.evaluate("s:x", "fam", spec, True, {}, "2023-03-01", "2023-04-01", holdout_passed=False)["decision"] == "locked"
    assert R.evaluate("s:x", "fam", spec, True, {}, "2023-04-01", "2023-05-01", holdout_passed=True)["decision"] == "readmitted"
    assert R.evaluate("s:y", "fam", {"candidate": "y"}, True, {}, "2023-01-01", "2023-01-01")["decision"] == "operational"
    assert g.Registry(tmp_path / "log.jsonl").verify()
    lines = (tmp_path / "log.jsonl").read_text().splitlines()
    e = json.loads(lines[0]); e["decision"] = "operational"; lines[0] = json.dumps(e, sort_keys=True)
    (tmp_path / "log.jsonl").write_text("\n".join(lines) + "\n")
    assert not g.Registry(tmp_path / "log.jsonl").verify()                                                                # tampering is detected


def test_governance_build_end_to_end(tmp_path):
    rng = np.random.default_rng(3)
    yrs = list(range(2000, 2025))
    fc = {"economies": {"USA": {"annual": {"NGDP_RPCH": {"forecasts": [{"horizon_years": 1, "primary_model": "ensemble",
          "paired_errors": {"target_years": yrs, "ensemble": list(rng.normal(0, 0.5, 25)), "naive": list(rng.normal(0, 1.5, 25))}}]}}}}}
    (tmp_path / "forecasts.json").write_text(json.dumps(fc))
    preds = [["USA", 1990 + i % 30, float(p), 0.1, int(rng.random() < p)] for i, p in enumerate(rng.uniform(0.02, 0.4, 200))]
    (tmp_path / "macro_intel.json").write_text(json.dumps({"recession_model": {"evaluation": {"brier_skill": 0.1, "predictions": preds}}}))
    (tmp_path / "research").mkdir()
    (tmp_path / "research/signal_research.json").write_text(json.dumps({"data_end": "2025-11-01", "results": {
        "mom": {"type": "cross-sectional", "p_value": 0.4, "accepted": False, "long_short_net_sharpe": 0.3, "months": 240}}}))
    r = g.build(tmp_path, today="2026-12-11")
    G = json.loads((tmp_path / "research/governance.json").read_text())
    assert r["chain_valid"] and G["macro_forecasts"]["summary_h1"]["NGDP_RPCH"]["beats_naive_count"] == 1
    assert G["recession_model"]["calibration"]["n"] == 200 and "signal:mom" in G["registry"]["rejected_or_locked"]
    assert G["signals"]["best_net_sharpe"]["deflated_sharpe_probability"] is not None
    n = r["registry_entries"]
    assert g.build(tmp_path, today="2026-12-12")["registry_entries"] == n                                                  # reruns add nothing


def test_breakdown_keeps_the_assumption():
    hist = {"rates": {"rates": {"beta": 0.2, "range": [0.1, 0.3], "source": "historical", "stability": {"status": "breakdown"}}}}
    L = transmission.links(hist)["rates"]["rates"]
    assert L["source"] == "assumption" and L["historical_rejected"]["beta"] == 0.2 and L["range"][1] >= 0.3


# ------------------------------------------------------------------ growth at risk
def test_quantile_regression_recovers_heteroskedastic_quantiles():
    rng = np.random.default_rng(4)
    x = rng.uniform(-1, 2, 4000)
    y = 2 - 0.5 * x + (0.5 + 0.8 * np.clip(x, 0, None)) * rng.normal(size=4000)
    X = np.column_stack([np.ones_like(x), x])
    b05, b50 = growth_risk.qreg(X, y, 0.05), growth_risk.qreg(X, y, 0.5)
    assert b50[1] == pytest.approx(-0.5, abs=0.08) and b05[1] < -1.2                       # the lower tail falls much faster


class FakePIT:
    def __init__(self, gdp, fci):
        self.g, self.f = gdp, fci

    def has(self, s):
        return True

    def known(self, sid, asof):
        if sid == growth_risk.FCI:
            return [(p, v) for p, v in self.f if p < asof]
        return [(p, v) for p, v in self.g if growth_risk._qi(p) + 1 <= growth_risk._qi(asof) - 0]


def test_growth_at_risk_walk_forward(monkeypatch):
    rng = np.random.default_rng(5)
    n = 220
    fci = rng.normal(size=n)
    gq = np.zeros(n)
    for i in range(1, n):
        gq[i] = 2.5 - 2.0 * max(fci[i - 1], 0) + (0.5 + 3 * max(fci[i - 1], 0)) * rng.normal()
    G = [(growth_risk._q(1980 * 4 + i), float(gq[i])) for i in range(n)]
    F = [(f"{growth_risk._q(1980 * 4 + i)[:7]}-15", float(fci[i])) for i in range(n)]
    R = growth_risk.rows(FakePIT(G, F))
    seen = []
    orig = growth_risk.predict

    def spy(train, x):
        seen.append(max(r["q"] for r in train))
        return orig(train, x)
    monkeypatch.setattr(growth_risk, "predict", spy)
    ev = growth_risk.evaluate(R)
    tested = [r["q"] for r in R if r["y"] is not None][-len(seen):]
    assert all(m <= q - 5 for m, q in zip(seen, tested))                                   # publication lag respected
    assert ev["quantile_scores"]["0.05"]["skill"] > 0 and ev["beats_unconditional"]
    assert 0 < ev["q05_exceedance_rate"] < 0.2
