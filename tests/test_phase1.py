"""Phase 1: source metadata, coverage, freshness, validation and failed-build preservation."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest

import build_data
from compass import config, sources
from tests.mock_data import mock_all

ASOF = date(2026, 12, 7)
ELIGIBLE = [c[0] for c in config.COUNTRIES if c[4]]


def _demo_inputs():
    imf, cli, fred, px, fund = mock_all()
    meta = {k: {"attempted_at": "2026-12-07T11:20:00Z", "retrieved_at": "2026-12-07T11:21:00Z"}
            for k in ("imf", "oecd_cli", "fred", "prices", "fundamentals")}
    imf = {**imf, "vintage": "World Economic Outlook (October 2026)"}
    return imf, cli, fred, px, fund, meta


def _live(monkeypatch, inputs):
    """Run main() as a live (non-demo) build with the given gather() output."""
    monkeypatch.setattr(build_data, "gather", lambda demo, skip: inputs)


# ------------------------------------------------------------------ coverage
def test_empty_fundamental_responses_count_as_missing():
    full = {k: 1.0 for k in config.FUNDAMENTAL_VALID_FIELDS}
    fund = {"A": {}, "B": {k: None for k in config.FUNDAMENTAL_VALID_FIELDS + ["shortName"]},
            "C": full, "E": {"shortName": "Name only"}}
    r = sources.fundamentals_report(fund, ["A", "B", "C", "D", "E"])
    assert (r["requested"], r["retrieved"], r["valid"]) == (5, 4, 1)
    assert r["coverage_pct"] == 20.0
    assert r["missing"] == ["A", "B", "D", "E"]
    assert r["empty_or_invalid"] == ["A", "B", "E"] and r["failed_requests"] == ["D"]
    assert r["status"] == "partial"


def test_oecd_denominator_excludes_ineligible_countries():
    months = pd.period_range("2025-01", "2026-10", freq="M")
    cli = {iso: pd.Series(100.0, index=months) for iso in ELIGIBLE}
    cli["OECD"] = pd.Series(100.0, index=months)          # aggregate rows must not inflate coverage
    r = sources.oecd_report(cli, ASOF)
    assert r["requested"] == len(ELIGIBLE) == 19 and r["valid"] == 19
    assert r["coverage_pct"] == 100.0 and r["not_eligible"] == ["SAU"]
    assert "SAU" not in r["observations"] and r["missing"] == []


def test_missing_oecd_country_and_fred_series_are_listed():
    months = pd.period_range("2025-01", "2026-10", freq="M")
    cli = {iso: pd.Series(100.0, index=months) for iso in ELIGIBLE if iso != "TUR"}
    r = sources.oecd_report(cli, ASOF)
    assert r["missing"] == ["TUR"] and r["observations"]["TUR"] is None
    assert r["coverage_pct"] == round(100 * 18 / 19, 1) and r["freshness"]["status"] == "partial"

    fred = {sid: pd.Series([1.0], index=[pd.Timestamp(ASOF - timedelta(days=2))]) for sid in config.FRED_SERIES}
    del fred["ICSA"]
    fred["UNRATE"] = pd.Series([float("nan")], index=[pd.Timestamp("2026-11-01")])  # all-NaN = missing
    f = sources.fred_report(fred, ASOF)
    assert f["missing"] == ["ICSA", "UNRATE"] and f["valid"] == len(config.FRED_SERIES) - 2
    assert f["observations"]["ICSA"] is None


def test_imf_coverage_requires_both_forecast_years():
    imf, *_ = mock_all()
    del imf["data"]["PCPIPCH"]["IND"][2027]
    r = sources.imf_report(imf, 2026, ASOF)
    assert r["indicators"]["PCPIPCH"]["missing"] == ["IND"]
    assert r["valid"] == 19 and r["missing"] == ["IND"]          # valid = all three indicators complete


# ------------------------------------------------------------------ freshness & observation dates
def test_fred_latest_observation_and_frequency_based_staleness():
    fred = {
        "CPIAUCSL": pd.Series([1.0, 1.1], index=pd.to_datetime(["2026-09-01", "2026-10-01"])),  # 67d: fresh
        "UNRATE": pd.Series([4.0], index=pd.to_datetime(["2026-06-01"])),                      # 189d: stale
        "T10Y2Y": pd.Series([0.5], index=pd.to_datetime(["2026-12-04"])),                      # 3d: fresh
        "DCOILWTICO": pd.Series([70.0], index=pd.to_datetime(["2026-11-20"])),                 # 17d > 10: stale
        "DTWEXBGS": pd.Series([120.0], index=pd.to_datetime(["2026-11-25"])),                  # 12d <= 14 override
    }
    r = sources.fred_report(fred, ASOF)
    assert r["observations"]["CPIAUCSL"] == "2026-10-01" and r["latest_observation"] == "2026-12-04"
    by = r["freshness"]["by_series"]
    assert by["CPIAUCSL"]["status"] == "fresh" and by["UNRATE"]["status"] == "stale"
    assert by["DCOILWTICO"]["status"] == "stale" and by["DTWEXBGS"]["status"] == "fresh"
    assert by["DTWEXBGS"]["max_age_days"] == 14
    assert r["freshness"]["stale"] == ["DCOILWTICO", "UNRATE"] and r["freshness"]["status"] == "stale"


def test_oecd_stale_country_flagged_with_observation_month():
    cli = {iso: pd.Series(100.0, index=pd.period_range("2025-01", "2026-10", freq="M")) for iso in ELIGIBLE}
    cli["IND"] = pd.Series(100.0, index=pd.period_range("2025-01", "2026-05", freq="M"))
    r = sources.oecd_report(cli, ASOF)
    assert r["observations"]["IND"] == "2026-05" and r["latest_observation"] == "2026-10"
    assert r["freshness"]["stale"] == ["IND"] and r["freshness"]["status"] == "stale"


def test_imf_vintage_preserved_and_aged():
    imf, *_ = mock_all()
    for label, status in [("World Economic Outlook (October 2026)", "fresh"),
                          ("World Economic Outlook (April 2026)", "stale")]:
        r = sources.imf_report({**imf, "vintage": label}, 2026, ASOF)
        assert r["vintage"] == label and r["freshness"]["status"] == status
    assert sources.imf_report({**imf, "vintage": "WEO"}, 2026, ASOF)["freshness"]["status"] == "unknown"
    r = sources.imf_report({**imf, "vintage": None}, 2026, ASOF)
    assert r["freshness"]["status"] == "missing" and r["vintage_date"] is None


def test_retrieval_timestamps_separate_from_observation_dates(tmp_path, monkeypatch):
    _live(monkeypatch, _demo_inputs())
    out = tmp_path / "data.json"
    assert build_data.main(["--out", str(out)]) == 0
    src = json.loads(out.read_text())["meta"]["sources"]
    assert src["fred"]["retrieved_at"] == "2026-12-07T11:21:00Z"
    assert src["fred"]["latest_observation"] != src["fred"]["retrieved_at"]
    assert src["oecd_cli"]["latest_observation"] == "2026-10"     # mock CLI ends Oct 2026
    assert src["imf"]["vintage"] == "World Economic Outlook (October 2026)"
    assert src["imf"]["latest_observation"] is None and src["fundamentals"]["latest_observation"] is None


def test_no_retrieved_at_when_fetch_returned_nothing():
    r = sources.fred_report({}, ASOF, attempted_at="2026-12-07T11:20:00Z", retrieved_at="2026-12-07T11:21:00Z")
    assert r["retrieved_at"] is None and r["attempted_at"] == "2026-12-07T11:20:00Z"
    assert r["status"] == "failed" and r["freshness"]["status"] == "missing"


def test_legacy_coverage_block_keeps_shape_with_corrected_counts(tmp_path, monkeypatch):
    imf, cli, fred, px, fund, meta = _demo_inputs()
    fund = {**fund, "AAPL": {}, "MSFT": {k: None for k in fund["MSFT"]}}
    _live(monkeypatch, (imf, cli, fred, px, fund, meta))
    out = tmp_path / "data.json"
    assert build_data.main(["--out", str(out)]) == 0
    m = json.loads(out.read_text())["meta"]
    assert m["coverage"]["fundamentals"] == len(build_data.stock_tickers()) - 2
    assert m["coverage"]["oecd_cli"] == 19 and set(m["coverage"]["imf"]) == set(config.IMF_INDICATORS)
    assert {"AAPL", "MSFT"} <= set(m["sources"]["fundamentals"]["missing"])


# ------------------------------------------------------------------ validation & preservation
def _seed(path):
    path.write_text('{"previous": true}')
    return path.read_text()


def test_failed_build_preserves_previous_dataset(tmp_path, monkeypatch):
    imf, cli, fred, px, fund, meta = _demo_inputs()
    _live(monkeypatch, (imf, cli, fred, px.iloc[:, :10], fund, meta))   # 10 tickers < min_prices
    out = tmp_path / "data.json"
    before = _seed(out)
    assert build_data.main(["--out", str(out)]) == 1
    assert out.read_text() == before
    assert list(tmp_path.iterdir()) == [out]                          # no temp file left behind


def test_missing_imf_data_fails_validation(tmp_path, monkeypatch):
    imf, cli, fred, px, fund, meta = _demo_inputs()
    _live(monkeypatch, ({"data": {}, "vintage": None}, cli, fred, px, fund, meta))
    out = tmp_path / "data.json"
    before = _seed(out)
    assert build_data.main(["--out", str(out)]) == 1 and out.read_text() == before


def test_exception_during_scoring_preserves_previous_dataset(tmp_path, monkeypatch):
    _live(monkeypatch, _demo_inputs())
    monkeypatch.setattr(build_data.scoring, "score_sectors", lambda *a, **k: 1 / 0)
    out = tmp_path / "data.json"
    before = _seed(out)
    assert build_data.main(["--out", str(out)]) == 1 and out.read_text() == before


def test_write_atomic_rejects_invalid_and_non_finite_data(tmp_path):
    out = tmp_path / "data.json"
    before = _seed(out)
    bad = {"meta": {"demo": True}, "regime": {}, "us_macro": [], "countries": [], "sectors": [],
           "industries": [], "stocks": []}
    with pytest.raises(sources.ValidationError):
        sources.write_atomic(bad, out)
    with pytest.raises(ValueError):
        sources.write_atomic({**bad, "x": float("nan")}, out)
    assert out.read_text() == before and list(tmp_path.iterdir()) == [out]


def test_score_out_of_range_rejected(tmp_path, monkeypatch):
    _live(monkeypatch, _demo_inputs())
    data = build_data.build(build_data.argparse.Namespace(demo=False, skip_fundamentals=False, year=None))
    assert sources.validate(data) == []
    data["stocks"][0]["score"] = 140
    assert any("outside 0-100" in e for e in sources.validate(data))


def test_fail_on_stale_blocks_update_when_enabled(tmp_path, monkeypatch):
    imf, cli, fred, px, fund, meta = _demo_inputs()
    fred = {**fred, "UNRATE": fred["UNRATE"].loc[:"2025-12-31"]}   # ~11 months old: stale
    _live(monkeypatch, (imf, cli, fred, px, fund, meta))
    data = build_data.build(build_data.argparse.Namespace(demo=False, skip_fundamentals=False, year=None))
    assert "UNRATE" in data["meta"]["sources"]["fred"]["freshness"]["stale"]
    assert sources.validate(data) == []                               # default: flagged, not blocking
    assert any("stale" in e for e in sources.validate(data, {"fail_on_stale": True}))


def test_timed_passes_meta_keyword_to_fetcher():
    wrapper_meta = {}
    fetch_meta = {}

    def fetch(*, meta):
        meta["source"] = "oecd"
        return {"IND": [1]}

    result = build_data._timed(
        wrapper_meta, "oecd_cli", fetch, meta=fetch_meta
    )

    assert result == {"IND": [1]}
    assert fetch_meta["source"] == "oecd"
    assert wrapper_meta["oecd_cli"]["attempted_at"] is not None
    assert wrapper_meta["oecd_cli"]["retrieved_at"] is not None