"""Phase 2: fundamental verification and anomaly detection."""
import copy
import json
from datetime import date

import pytest

import build_data
from compass import config, scoring, verify
from tests.mock_data import mock_all

ASOF = date(2026, 12, 7)


# ------------------------------------------------------------------ fixtures
def _f(val, end, form, filed, start=None):
    d = {"val": val, "end": end, "form": form, "filed": filed}
    if start:
        d["start"] = start
    return d


def _flow(fy, ytd, prior):
    return {"units": {"USD": [
        _f(fy, "2025-12-31", "10-K", "2026-02-10", "2025-01-01"),
        _f(prior, "2025-09-30", "10-Q", "2025-10-30", "2025-01-01"),
        _f(prior, "2025-09-30", "10-Q", "2026-10-30", "2025-01-01"),   # comparative re-filed: latest filing wins
        _f(ytd, "2026-09-30", "10-Q", "2026-10-30", "2026-01-01"),
        _f(25, "2026-09-30", "10-Q", "2026-10-30", "2026-07-01"),      # discrete quarter: must be ignored
    ]}}


def companyfacts(equity_begin=500.0, equity_end=700.0, drop=()):
    gaap = {
        "NetIncomeLoss": _flow(100, 90, 70),                        # TTM 120
        "Revenues": _flow(1000, 800, 700),                          # TTM 1100
        "OperatingIncomeLoss": _flow(200, 180, 150),                # TTM 230 -> margin 0.2091
        "StockholdersEquity": {"units": {"USD": [
            _f(equity_begin, "2025-09-30", "10-Q", "2025-10-30"),
            _f(equity_end, "2026-09-30", "10-Q", "2026-10-30")]}},   # avg 600 -> ROE 0.20
    }
    for k in drop:
        gaap.pop(k, None)
    return {"entityName": "TestCo", "facts": {"us-gaap": gaap, "dei": {"EntityCommonStockSharesOutstanding": {
        "units": {"shares": [_f(1.0e9, "2026-10-20", "10-Q", "2026-10-30")]}}}}}


def provider(**over):
    rec = {"shortName": "TestCo", "sector": "Technology", "country": "United States",
           "currentPrice": 50.0, "sharesOutstanding": 1.0e9, "marketCap": 5.0e10,
           "forwardEps": 2.5, "forwardPE": 20.0, "returnOnEquity": 0.21, "operatingMargins": 0.205,
           "debtToEquity": 80.0, "targetMeanPrice": 60.0, "numberOfAnalystOpinions": 20,
           "recommendationMean": 2.0, "currency": "USD", "financialCurrency": "USD"}
    rec.update(over)
    return rec


def sec_for(doc=None):
    return {"cik": 1, "retrieved_at": "2026-12-07T11:30:00Z", **verify.extract_sec_metrics(doc or companyfacts())}


def run(rec, sec=None, last_close=50.0, cfg=None):
    return verify.verify_stock("TST", rec, sec, last_close, "2026-12-07T11:21:00Z", cfg)


# ------------------------------------------------------------------ SEC parsing and TTM
def test_ttm_uses_fiscal_year_plus_ytd_minus_prior_ytd_and_records_periods():
    m = verify.extract_sec_metrics(companyfacts())
    ni = m["net_income"]
    assert ni["value"] == 120 and (ni["start"], ni["end"]) == ("2025-10-01", "2026-09-30")
    assert ni["filed"] == "2026-10-30" and ni["form"] == "10-Q" and ni["tag"] == "NetIncomeLoss"
    assert m["roe"]["value"] == pytest.approx(120 / 600)
    assert (m["roe"]["equity_begin_date"], m["roe"]["equity_end_date"]) == ("2025-09-30", "2026-09-30")
    assert m["op_margin"]["value"] == pytest.approx(230 / 1100)
    assert m["op_margin"]["period_end"] == "2026-09-30" and m["op_margin"]["filed"] == "2026-10-30"
    assert m["shares_outstanding"] == {"value": 1.0e9, "as_of": "2026-10-20", "filed": "2026-10-30", "form": "10-Q"}


def test_incomplete_financial_statements_give_reasons_not_values():
    m = verify.extract_sec_metrics(companyfacts(drop=("OperatingIncomeLoss",)))
    assert m["op_margin"]["value"] is None and "operating income not reported" in m["op_margin"]["reason"]
    assert m["roe"]["value"] is not None                       # unaffected metric still computed

    doc = companyfacts()
    doc["facts"]["us-gaap"]["StockholdersEquity"]["units"]["USD"].pop(0)    # no opening equity
    m = verify.extract_sec_metrics(doc)
    assert m["roe"]["value"] is None and "equity at start and end" in m["roe"]["reason"]

    doc = companyfacts()
    rows = doc["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"]
    rows[:] = [r for r in rows if r["end"] != "2025-09-30"]               # prior-year YTD comparative missing
    m = verify.extract_sec_metrics(doc)
    assert m["net_income"]["value"] == 100 and "comparative unavailable" in m["net_income"]["method"]
    assert m["net_income"]["end"] == "2025-12-31"


def test_revenue_and_operating_income_period_mismatch_is_not_combined():
    doc = companyfacts()
    oi = doc["facts"]["us-gaap"]["OperatingIncomeLoss"]["units"]["USD"]
    oi[:] = [r for r in oi if r["end"] == "2025-12-31"]        # only FY2025; revenue runs to Sep 2026
    m = verify.extract_sec_metrics(doc)
    assert m["op_margin"]["value"] is None and "periods or units differ" in m["op_margin"]["reason"]


def test_ifrs_and_non_filers_are_not_eligible():
    m = verify.extract_sec_metrics({"entityName": "Foreign plc", "facts": {"ifrs-full": {}, "dei": {}}})
    assert m["eligible"] is False and "IFRS" in m["reason"]
    rep, _ = run(provider(), {"status": "no_cik", "eligible": False, "reason": "ticker not in SEC company list"})
    assert rep["reported"]["roe"]["status"] == "unverified" and rep["sec"]["eligible"] is False


# ------------------------------------------------------------------ clean case
def test_consistent_record_is_verified_and_scored_unchanged():
    rep, rec = run(provider(), sec_for())
    rp, es = rep["reported"], rep["estimates"]
    assert rp["market_cap"]["status"] == "verified" and rp["shares_outstanding"]["status"] == "verified"
    assert rp["roe"]["status"] == "verified" and rp["roe"]["sec"] == pytest.approx(0.2)
    assert rp["roe"]["period_end"] == "2026-09-30" and rp["roe"]["filed"] == "2026-10-30"
    assert rp["op_margin"]["status"] == "verified"
    assert es["forward_pe"]["status"] == "verified" and es["forward_eps"]["status"] == "unverified"
    assert es["analyst_target"]["status"] == "unverified" and es["analyst_target"]["reliable"] is True
    assert es["analyst_target"]["retrieved_at"] == "2026-12-07T11:21:00Z"
    assert rep["discrepancies"] == [] and rep["provisional_reasons"] == [] and rep["status"] == "partial"
    for k in ("forwardPE", "returnOnEquity", "operatingMargins", "debtToEquity", "targetMeanPrice", "recommendationMean"):
        assert rec[k] == provider()[k]


# ------------------------------------------------------------------ market cap
def test_incorrect_market_cap_is_flagged_but_does_not_touch_scoring():
    rep, rec = run(provider(marketCap=9.0e10), sec_for())
    m = rep["reported"]["market_cap"]
    assert m["status"] == "anomalous" and m["recomputed"] == pytest.approx(5.0e10) and m["rel_diff"] == pytest.approx(0.8)
    assert "market_cap_mismatch" in rep["flags"] and rep["discrepancies"][0]["metric"] == "market_cap"
    assert rep["provisional_reasons"] == [] and rec["marketCap"] == 9.0e10    # display-only metric


def test_shares_outstanding_disagreeing_with_sec_cover_page():
    rep, _ = run(provider(sharesOutstanding=1.3e9, marketCap=6.5e10), sec_for())
    assert rep["reported"]["shares_outstanding"]["status"] == "anomalous"
    assert rep["reported"]["market_cap"]["status"] == "verified"            # internally consistent, still flagged
    assert "shares_disagree_with_sec" in rep["flags"]


# ------------------------------------------------------------------ forward P/E and EPS
def test_forward_pe_discrepancy_excluded_and_provisional():
    rep, rec = run(provider(forwardPE=35.0))                                 # price/EPS = 20
    m = rep["estimates"]["forward_pe"]
    assert m["status"] == "anomalous" and m["recomputed"] == 20.0 and m["used_in_score"] is False
    assert rec["forwardPE"] is None and "forward_pe_mismatch" in rep["flags"]
    assert any(r.startswith("forward_pe excluded") for r in rep["provisional_reasons"])


def test_missing_forward_eps_leaves_pe_unverified_not_verified():
    rep, rec = run(provider(forwardEps=None))
    assert rep["estimates"]["forward_pe"]["status"] == "unverified"
    assert "forward_eps" in rep["missing"] and "forward_pe_not_recomputable_missing_eps" in rep["flags"]
    assert rec["forwardPE"] == 20.0 and rep["provisional_reasons"] == []
    rep, rec = run(provider(forwardEps=None, forwardPE=400.0))               # implausible and uncheckable
    assert rep["estimates"]["forward_pe"]["status"] == "anomalous" and rec["forwardPE"] is None


def test_negative_eps_never_produces_a_cheap_valuation():
    rep, rec = run(provider(forwardEps=-1.25, forwardPE=12.0))
    m = rep["estimates"]["forward_pe"]
    assert m["status"] == "anomalous" and "non_positive_forward_eps" in rep["flags"]
    assert rec["forwardPE"] == pytest.approx(-40.0)          # negative -> existing "cheapest-last" path
    rep, rec = run(provider(forwardEps=-1.25, forwardPE=None))
    assert rep["estimates"]["forward_pe"]["status"] == "missing" and rec["forwardPE"] == pytest.approx(-40.0)


def test_currency_mismatch_keeps_pe_unverified():
    rep, _ = run(provider(financialCurrency="TWD", forwardPE=4.0))
    assert rep["estimates"]["forward_pe"]["status"] == "unverified"
    assert "quote_and_reporting_currency_differ" in rep["flags"]


# ------------------------------------------------------------------ ROE / margin / leverage
def test_invalid_roe_cases():
    rep, rec = run(provider(returnOnEquity=3.5))                             # implausible, no SEC check
    assert rep["reported"]["roe"]["status"] == "anomalous" and rec["returnOnEquity"] is None
    assert "roe_implausible_unverified" in rep["flags"]

    rep, rec = run(provider(returnOnEquity=0.45), sec_for())                 # SEC says 0.20
    assert rep["reported"]["roe"]["status"] == "anomalous" and rec["returnOnEquity"] is None
    assert rep["discrepancies"][0]["independent"] == pytest.approx(0.2)

    rep, rec = run(provider(returnOnEquity=0.45), sec_for(), cfg={"on_discrepancy": "use_sec"})
    assert rec["returnOnEquity"] == pytest.approx(0.2) and rep["reported"]["roe"]["score_source"] == "sec"

    rep, rec = run(provider(returnOnEquity=2.0, debtToEquity=-350.0), sec_for(companyfacts(-50.0, -40.0)))
    assert rep["reported"]["roe"]["status"] == "anomalous" and rec["returnOnEquity"] is None
    assert rep["reported"]["debt_to_equity"]["status"] == "anomalous" and rec["debtToEquity"] is None
    assert "roe_with_non_positive_equity" in rep["flags"]


def test_extreme_but_sec_confirmed_roe_is_kept():
    doc = companyfacts(equity_begin=90.0, equity_end=70.0)                   # ROE = 120 / 80 = 1.5
    rep, rec = run(provider(returnOnEquity=1.48), sec_for(doc))
    assert rep["reported"]["roe"]["status"] == "verified" and rec["returnOnEquity"] == 1.48
    assert "roe_extreme_but_verified" in rep["flags"]


def test_operating_margin_disagreement_and_missing_provider_value():
    rep, rec = run(provider(operatingMargins=0.40), sec_for())
    assert rep["reported"]["op_margin"]["status"] == "anomalous" and rec["operatingMargins"] is None
    rep, rec = run(provider(operatingMargins=None), sec_for())
    m = rep["reported"]["op_margin"]
    assert m["status"] == "missing" and m["sec"] == pytest.approx(0.2091, abs=1e-4)
    assert rec["operatingMargins"] is None and "op_margin" in rep["missing"]   # no invented value


# ------------------------------------------------------------------ analyst consensus
def test_missing_analyst_count_excludes_target_and_recommendation():
    rep, rec = run(provider(numberOfAnalystOpinions=None))
    m = rep["estimates"]["analyst_target"]
    assert m["reliable"] is False and "missing_analyst_count" in rep["flags"]
    assert rec["targetMeanPrice"] is None and rec["recommendationMean"] is None
    assert any("analyst_target excluded" in r for r in rep["provisional_reasons"])


def test_low_analyst_count_excluded():
    rep, rec = run(provider(numberOfAnalystOpinions=3))
    assert "low_analyst_count" in rep["flags"] and rec["targetMeanPrice"] is None
    assert "3 estimates < minimum 5" in rep["provisional_reasons"][0]


def test_anomalous_analyst_target_excluded_but_preserved():
    rep, rec = run(provider(targetMeanPrice=175.0))                          # +250% implied upside
    m = rep["estimates"]["analyst_target"]
    assert m["status"] == "anomalous" and m["target"] == 175.0 and m["upside"] == pytest.approx(2.5)
    assert rec["targetMeanPrice"] is None and rec["recommendationMean"] == 2.0   # 20 analysts: rec still valid
    assert rep["raw"]["target_price"] == 175.0
    rep, rec = run(provider(targetMeanPrice=-5.0))
    assert rep["estimates"]["analyst_target"]["status"] == "anomalous"


def test_missing_target_keeps_recommendation_when_coverage_sufficient():
    rep, rec = run(provider(targetMeanPrice=None))
    assert rep["estimates"]["analyst_target"]["status"] == "missing" and rec["recommendationMean"] == 2.0


# ------------------------------------------------------------------ missing records
def test_empty_fundamentals_are_missing_and_provisional():
    for rec_in in ({}, None, {k: None for k in config.FUNDAMENTAL_VALID_FIELDS}):
        rep, _ = run(rec_in)
        assert rep["status"] == "missing" and rep["provisional_reasons"] == ["provider fundamentals unavailable"]


def test_price_falls_back_to_last_close_and_flags_disagreement():
    rep, rec = run(provider(currentPrice=None))
    assert "price_from_last_close" in rep["flags"] and rep["estimates"]["forward_pe"]["recomputed"] == 20.0
    rep, _ = run(provider(currentPrice=50.0), last_close=40.0)
    assert "price_disagrees_with_last_close" in rep["flags"]


# ------------------------------------------------------------------ scoring integration
def test_excluded_inputs_cannot_raise_a_score():
    """Same stock, absurd provider inputs: the verified pipeline must not score it higher than with
    the inputs missing, whereas raw scoring would reward them (ROE clipped to the top, D/E to zero)."""
    imf, cli, fred, px, fund, meta = _inputs()
    t = "ADBE"
    bad = copy.deepcopy(fund)
    bad[t].update(returnOnEquity=9.0, debtToEquity=-500.0, operatingMargins=3.0)
    tilts = {c: 0 for c, *_ in config.SECTORS}
    raw_q = scoring.score_stocks(px, bad, tilts).loc[t, "s_quality"]
    _, clean, _ = verify.verify_all(bad, [t], None, {}, {}, ASOF)
    fund_v = {**bad, t: clean[t]}
    ver = scoring.score_stocks(px, fund_v, tilts).loc[t]
    gone = {**bad, t: {**bad[t], "returnOnEquity": None, "debtToEquity": None, "operatingMargins": None}}
    assert pd_isna(ver["s_quality"]) and pd_isna(scoring.score_stocks(px, gone, tilts).loc[t, "s_quality"])
    assert raw_q > 70


def pd_isna(v):
    import pandas as pd
    return pd.isna(v)


def _inputs():
    imf, cli, fred, px, fund = mock_all()
    meta = {k: {"attempted_at": "2026-12-07T11:20:00Z", "retrieved_at": "2026-12-07T11:21:00Z"}
            for k in ("imf", "oecd_cli", "fred", "prices", "fundamentals")}
    return {**imf, "vintage": "World Economic Outlook (October 2026)"}, cli, fred, px, fund, meta


def test_build_writes_verification_and_provisional_flags(tmp_path, monkeypatch):
    imf, cli, fred, px, fund, meta = _inputs()
    fund = copy.deepcopy(fund)
    fund["AAPL"]["numberOfAnalystOpinions"] = 2
    fund["MSFT"]["forwardPE"] = fund["MSFT"]["forwardPE"] * 2
    fund["NVDA"] = {}
    sec = {"AAPL": sec_for(), "SAP": {"status": "not_eligible", "eligible": False, "reason": "IFRS filer"}}
    meta["sec"] = {"attempted_at": "2026-12-07T11:25:00Z", "retrieved_at": "2026-12-07T11:29:00Z", "results": sec}
    monkeypatch.setattr(build_data, "gather", lambda demo, skip: (imf, cli, fred, px, fund, meta))
    out = tmp_path / "data.json"
    assert build_data.main(["--out", str(out)]) == 0
    d = json.loads(out.read_text())
    st = {s["ticker"]: s for s in d["stocks"]}
    assert st["AAPL"]["provisional"] and "low_analyst_count" in st["AAPL"]["verification"]["flags"]
    assert st["AAPL"]["upside"] is None                                     # unreliable target not shown as upside
    assert st["MSFT"]["provisional"] and st["MSFT"]["fpe"] is None
    assert st["MSFT"]["verification"]["estimates"]["forward_pe"]["status"] == "anomalous"
    assert st["MSFT"]["verification"]["raw"]["forward_pe"] is not None     # raw value preserved
    if "NVDA" in st:
        assert st["NVDA"]["verification"]["status"] == "missing" and st["NVDA"]["provisional"]
    clean = [s for s in d["stocks"] if s["ticker"] not in ("AAPL", "MSFT", "NVDA")]
    assert all(not s["provisional"] for s in clean)
    v = d["meta"]["verification"]
    assert v["sec_source"]["requested"] == len(build_data.stock_tickers())
    assert v["sec_source"]["eligible"] == 1 and v["sec_source"]["coverage_pct"] == 100.0
    assert v["sec_source"]["not_eligible"]["SAP"] == "IFRS filer"
    assert v["summary"]["provisional"] >= 2 and "MSFT" in v["summary"]["with_discrepancies"]
    # Phase 1 metadata untouched
    assert set(d["meta"]["sources"]) == {"imf", "oecd_cli", "fred", "prices", "fundamentals"}


def test_sec_source_report_without_sec_run():
    r = verify.sec_source_report(None, ["A", "B"], ASOF, {"attempted_at": None, "reason": "fundamentals skipped"})
    assert r["status"] == "not_run" and r["coverage_pct"] is None and r["reason"] == "fundamentals skipped"


def test_stale_sec_period_flagged():
    sec = sec_for()
    reps, _, _ = verify.verify_all({"TST": provider()}, ["TST"], {"TST": sec}, {}, {}, date(2027, 9, 1))
    assert reps["TST"]["sec"]["stale_filing"] and "stale_sec_filing" in reps["TST"]["flags"]
    r = verify.sec_source_report({"TST": sec}, ["TST"], date(2027, 9, 1))
    assert r["freshness"]["stale"] == ["TST"]
