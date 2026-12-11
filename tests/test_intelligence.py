"""Forecasting engine (models, honest backtests, vintages, regimes) and the news intelligence service."""
import json
import math

import numpy as np
import pytest

from compass import forecast as fc
from compass import news


# ------------------------------------------------------------------ forecasting
def test_models_basic_properties():
    y = np.array([1.0, 2.0, 3.0, 2.0, 1.0, 2.0, 3.0, 2.0, 1.0, 2.0, 3.0])
    assert fc.m_naive(y, 3) == [3.0] * 3
    assert fc.m_mean10(y, 1)[0] == pytest.approx(np.mean(y[-10:]))
    a, b = fc.ar1_fit(np.array([0.0, 1.0] * 20))
    assert b == pytest.approx(-0.95)                    # persistence is clipped
    path = fc.m_ar1(np.array([5.0] + [2.0] * 30), 50)
    assert abs(path[-1] - 2.0) < 1e-6                    # converges to the mean
    assert fc.m_revert100(np.array([100 + 2 * 0.9 ** k for k in range(60)][::-1]), 3)[0] > 100


def test_backtest_uses_only_past_data_and_naive_wins_on_a_random_walk():
    rng = np.random.default_rng(1)
    rw = np.cumsum(rng.normal(size=200))
    seen = []

    def spy(y, h):
        seen.append(len(y))
        return fc.m_naive(y, h)
    bt = fc.backtest(rw, {"naive": fc.m_naive, "spy": spy, "mean10": fc.m_mean10}, [1], range(50, 200))
    assert seen[0] == 50 and seen[-1] == 199              # at origin o the model saw exactly y[:o]
    assert bt[1]["mean10"]["theil_u"] > 1.0               # a mean model does not beat the random-walk baseline
    assert bt[1]["naive"]["theil_u"] == pytest.approx(1.0)


def test_mean_reverting_series_ar1_beats_naive_and_intervals_calibrate():
    rng = np.random.default_rng(2)
    y = [0.0]
    for _ in range(400):
        y.append(0.3 * y[-1] + rng.normal())
    y = np.array(y)
    bt = fc.backtest(y, fc.ANNUAL_MODELS, [1], range(60, 400))
    assert bt[1]["ar1"]["theil_u"] < 0.95
    cov = fc.coverage(bt[1]["ar1"]["errors"])
    assert 0.7 < cov < 0.9                                # 80% intervals built from past errors only
    assert fc.interval([0.1] * 5) is None                 # too few errors: no interval


def _panel(n_years=40):
    rng = np.random.default_rng(3)
    obs = [[str(1985 + i), round(2 + rng.normal(), 2), "actual (revised)"] for i in range(n_years)]
    obs += [[str(1985 + n_years), 2.1, "estimate"], [str(1986 + n_years), 2.2, "forecast"]]
    cli = [[f"{1990 + i // 12}-{i % 12 + 1:02d}", 100 + math.sin(i / 10), "observation"] for i in range(420)]
    rate = [[f"{1990 + i // 12}-{i % 12 + 1:02d}", 3.0 + (0.25 if i > 410 else 0), "observation"] for i in range(420)]
    cpi = [[str(1985 + i), 2.0 + 0.1 * i % 3, "actual (revised)"] for i in range(n_years)] + [[str(1985 + n_years), 3.5, "estimate"]]
    S = {"IMF:NGDP_RPCH:USA": {"obs": obs}, "IMF:PCPIPCH:USA": {"obs": cpi}, "OECD:CLI:USA": {"obs": cli}, "BIS:CBPOL:USA": {"obs": rate}}
    return {"meta": {"generated": "x"}, "series": S}


def test_annual_forecast_structure_and_baseline_rule():
    f = fc.forecast_annual(_panel(), "USA", "NGDP_RPCH")
    x = f["forecasts"][0]
    assert x["target"] == f["last_actual"][0] + 1 and x["consensus_imf"] == 2.1
    assert x["primary_model"] in ("ensemble", "naive")    # cli_bridge is reported, never selected
    assert "cli_bridge" in x["models"]
    if x["primary_model"] == "naive":
        assert x["beats_naive"] is False
    assert fc.forecast_annual({"series": {}}, "USA", "NGDP_RPCH") is None


def test_regimes_follow_the_oecd_phase_convention():
    up = [("2026-0%d" % i, v) for i, v in enumerate([99.0, 99.2, 99.4, 99.6, 99.8, 99.9, 99.95], start=1)]
    assert fc.growth_phase(up)["phase"] == "recovery"
    assert fc.growth_phase([(m, 201 - v) for m, v in up])["phase"] == "slowdown"
    assert fc.inflation_regime([(2024, 6.0), (2025, 7.0)], {2026: 8.0}, "contraction")["regime"] in ("stagflation risk",)
    assert fc.liquidity([("m%d" % i, 5.0 - 0.1 * i) for i in range(8)])["regime"].startswith("policy easing")


def test_build_writes_forecasts_and_append_only_vintages(tmp_path):
    (tmp_path / "research/global").mkdir(parents=True)
    (tmp_path / "research/global/macro_panel.json").write_text(json.dumps(_panel()))
    r = fc.build(tmp_path, today="2026-12-01")
    assert r["economies"] == 1 and r["vintage_rows"] > 0
    out = json.loads((tmp_path / "forecasts.json").read_text())
    assert "USA" in out["economies"] and out["economies"]["USA"]["regime"]["growth"]["phase"]
    fc.build(tmp_path, today="2026-12-01")                         # same-day rerun replaces, no duplicates
    assert fc.build(tmp_path, today="2026-12-08")["vintage_stored"] is False       # unchanged data: no duplicate vintage
    p = _panel()
    p["series"]["IMF:NGDP_RPCH:USA"]["obs"][-3][1] = 9.9                          # new data arrives
    (tmp_path / "research/global/macro_panel.json").write_text(json.dumps(p))
    assert fc.build(tmp_path, today="2026-12-15")["vintage_stored"] is True
    v = json.loads((tmp_path / "history/forecast_vintages.json").read_text())["rows"]
    assert sorted({r[0] for r in v}) == ["2026-12-01", "2026-12-15"]


def test_live_accuracy_only_scores_ex_ante_vintages():
    panel = {"series": {"IMF:NGDP_RPCH:USA": {"obs": [["2025", 2.0, "actual"]]}}}
    store = {"rows": [["2025-03-01", "USA", "NGDP_RPCH", "2025", 1, "naive", 3.0], ["2026-06-01", "USA", "NGDP_RPCH", "2025", 1, "naive", 2.0]]}
    acc = fc.live_accuracy(store, panel)
    assert acc["NGDP_RPCH|naive"] == {"n": 1, "mae": 1.0, "rmse": 1.0}                 # the post-period vintage is ignored


# ------------------------------------------------------------------ news
RSS = """<?xml version="1.0"?><rss><channel>
<item><title>US imposes new export controls on advanced chips to China</title><link>https://x.test/a</link><pubDate>Thu, 10 Dec 2026 14:00:00 GMT</pubDate><description>Nvidia shares fell.</description></item>
<item><title>Federal Reserve issues FOMC statement</title><link>https://x.test/b</link><pubDate>Wed, 09 Dec 2026 19:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_rss_parsing_and_dedup_of_syndicated_stories():
    a = news.parse_rss(RSS, "CNBC", "2026-12-10T15:00:00Z")
    assert a[0]["published"] == "2026-12-10T14:00:00Z" and a[0]["summary"] == "Nvidia shares fell."
    b = [{"title": "US imposes new export controls on advanced chips to China", "url": "https://y.test/z", "publisher": "BBC", "published": "2026-12-10T15:00:00Z", "related": ["NVDA"]}]
    d = news.dedupe(a + b)
    assert len(d) == 2 and d[-1]["syndications"][0]["publisher"] == "BBC" and d[-1]["related"] == ["NVDA"]
    assert news.parse_rss("<not xml", "X", "t") == []


def test_enrichment_links_themes_entities_and_never_claims_price_direction():
    idx = news.entity_index({"companies": [{"name": "NVIDIA CORP", "yahoo": "NVDA", "sector_gics": "Information Technology"},
                                           {"name": "TARGET CORP", "yahoo": "TGT", "sector_gics": "Consumer Discretionary"},
                                           {"name": "ASML HOLDING", "yahoo": "ASML", "sector_gics": "Information Technology"}]}, [])
    n = news.enrich({"title": "US tightens export controls on chips; Nvidia warns on China sales", "url": "u", "publisher": "CNBC", "related": []}, idx)
    assert "NVDA" in n["companies"] and "trade" in n["categories"] and "technology" in n["categories"]
    assert n["themes"][0]["id"] == "chip_export_controls" and {"USA", "CHN"} <= set(n["economies"]) and "TECH" in n["sectors"]
    assert "ASML" in n["indirect_companies"]
    assert n["impact"]["direction"] == "negative" and "not a price forecast" in n["impact"]["note"]
    t = news.enrich({"title": "Fed holds rates, says inflation target still in sight", "url": "v", "publisher": "Federal Reserve", "source_kind": "official", "related": []}, idx)
    assert "TGT" not in t["companies"]                    # 'target' the word is not Target the company
    assert t["importance"] == 3 and "USA" in t["economies"] and "monetary policy" in t["categories"]


def test_build_merges_sources_keeps_window_and_survives_feed_failures(tmp_path):
    (tmp_path / "market").mkdir()
    (tmp_path / "market/news.json").write_text(json.dumps({"items": [{"title": "Apple beats estimates", "url": "https://y/1", "publisher": "Reuters via Yahoo",
                                                                      "published": "2026-12-10T12:00:00Z", "related": ["AAPL"]}]}))

    def fetch(url):
        if "federalreserve" in url:
            raise OSError("timeout")
        return RSS
    r = news.build(tmp_path, fetch, {"companies": []}, [], now="2026-12-10T16:00:00Z")
    assert r["sources"]["Federal Reserve"] == "failed" and r["items"] >= 3
    out = json.loads((tmp_path / "news.json").read_text())
    assert out["themes"]["chip_export_controls"]["count"] >= 1
    assert out["items"][0]["published"] >= out["items"][-1]["published"]
    r2 = news.build(tmp_path, None, {"companies": []}, [], now="2026-12-30T16:00:00Z")   # 14-day window drops old stories
    assert r2["items"] == 0 or all(i["published"] >= "2026-12-16" for i in json.loads((tmp_path / "news.json").read_text())["items"])
