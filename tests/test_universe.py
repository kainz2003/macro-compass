"""Security master: permanent ids, non-unique tickers, coverage tiers, ingestion parsers, reconciliation report."""
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import shutil

import pytest

from compass import universe as U


def test_registry_ids_are_permanent_and_merge_on_identifier_upgrade(tmp_path):
    r = U.Registry(tmp_path / "ids.json")
    a = r.resolve(["LST:XSTO:VOLV B"], "t1")
    b = r.resolve(["SCFIGI:BBG000BCRT21", "LST:XSTO:VOLV B"], "t2")      # FIGI found later: same security id
    assert a == b
    r.save()
    r2 = U.Registry(tmp_path / "ids.json")
    assert r2.resolve(["SCFIGI:BBG000BCRT21"], "t3") == a
    assert r2.resolve(["LST:XTKS:7203"], "t3") != r2.resolve(["LST:XNYS:TM"], "t3")


def test_same_ticker_on_two_exchanges_is_two_securities():
    ks = {tuple(U.keys_of({"ticker": "RIO", "mic": m})) for m in ("XLON", "XASX")}
    assert len(ks) == 2


def test_tiers_keep_incomplete_companies_with_limitations():
    t = U.tiers({"has_price": True, "mic": "XHKG"})
    assert t["tier"] == 1 and "no validated identifier (FIGI / CIK / ISIN): ticker mapping unconfirmed" in t["limitations"]
    t = U.tiers({"figi": "X", "has_price": True, "sec_filer": True,
                 "production": {"score": 70, "coverage": 1, "confidence_v2": "high", "verification": {"status": "anomalous"}}})
    assert not t["flags"]["fundamentals"] and not t["flags"]["backtest_ready"] and not t["flags"]["research_ready"] and t["tier"] == 3
    assert "financial data failed verification (anomalous)" in t["limitations"]


def test_ishares_and_sec_parsers():
    csv = 'Fund Holdings as of,"Dec 10, 2026"\n\nTicker,Name,Sector,Asset Class,Market Value,Weight (%),Location,Exchange,Currency,Market Currency\n' \
          'ASML,ASML HOLDING NV,Information Technology,Equity,1,1,Netherlands,Euronext Amsterdam,EUR,EUR\nEUR,EUR CASH,Cash and/or Derivatives,Cash,1,1,-,-,EUR,EUR\n'
    rows = U.parse_ishares(csv, "IEFA")
    assert len(rows) == 1 and rows[0]["ticker"] == "ASML" and rows[0]["source"] == "ishares:IEFA"
    sec = U.parse_sec_exchange({"fields": ["cik", "name", "ticker", "exchange"], "data": [[320193, "Apple Inc.", "AAPL", "Nasdaq"], [1, "X", "XOTC", "OTC"]]})
    assert [r["ticker"] for r in sec] == ["AAPL"] and sec[0]["mic"] == "XNAS" and sec[0]["cik"]


OFFICIAL_HOLDINGS_EXCERPTS = {
    'ITOT': '# Source-derived excerpt; only identifier and classification fields retained.\nTicker,Name,Sector,Asset Class,ISIN,Location,Exchange,Currency,Market Currency\nAAPL,APPLE,Information Technology,Equity,,United States,NASDAQ,USD,USD\n',
    'IEFA': '# Source-derived excerpt; only identifier and classification fields retained.\nTicker,Name,Sector,Asset Class,ISIN,Location,Exchange,Currency,Market Currency\nASML,ASML HOLDING,Information Technology,Equity,,Netherlands,Euronext Amsterdam,USD,EUR\n',
    'IEMG': '# Source-derived excerpt; only identifier and classification fields retained.\nTicker,Name,Sector,Asset Class,ISIN,Location,Exchange,Currency,Market Currency\n2330,TAIWAN SEMICONDUCTOR MANUFACTURING,Information Technology,Equity,,Taiwan,Taiwan Stock Exchange,USD,TWD\n',
    'XCS_CA': '# Source-derived excerpt; only identifier and classification fields retained.\nTicker,Name,Sector,Asset Class,ISIN,Location,Exchange,Currency,Market Currency\nKXS,KINAXIS INC,Information Technology,Equity,,Canada,Toronto Stock Exchange,CAD,CAD\n',
}

@pytest.mark.parametrize("fund", ["ITOT", "IEFA", "IEMG", "XCS_CA"])
def test_current_official_holdings_format_excerpts(fund):
    rows = U.parse_ishares(OFFICIAL_HOLDINGS_EXCERPTS[fund], fund)
    assert len(rows) == 1
    assert rows[0]["ticker"] and rows[0]["name"] and rows[0]["mic"]
    assert rows[0]["source"] == f"ishares:{fund}"

def test_official_holdings_download_urls_are_verified_current_sources():
    for fund in ("ITOT", "IEFA", "IEMG"):
        url = urlparse(U.ISHARES_FUNDS[fund])
        assert url.netloc == "www.ishares.com"
        assert url.path.endswith("/latest-holdings.csv")
    xcs = urlparse(U.ISHARES_FUNDS["XCS_CA"])
    assert xcs.netloc == "www.blackrock.com"
    assert xcs.path.endswith("/1464253357814.ajax")
    assert parse_qs(xcs.query) == {"fileType": ["csv"], "fileName": ["XCS_holdings"], "dataType": ["fund"]}


@pytest.mark.parametrize(("exchange", "location", "mic"), [
    ("Nasdaq Omx Helsinki Ltd.", "Finland", "XHEL"),
    ("Nasdaq Omx Nordic", "Sweden", "XSTO"),
    ("Wiener Boerse Ag", "Austria", "XWBO"),
    ("New Zealand Exchange Ltd", "New Zealand", "XNZE"),
    ("Irish Stock Exchange - All Market", "Ireland", "XDUB"),
    ("Bursa Malaysia", "Malaysia", "XKLS"),
    ("Philippine Stock Exchange Inc.", "Philippines", "XPHS"),
    ("Kuwait Stock Exchange", "Kuwait", "XKUW"),
    ("Athens Exchange S.A. Cash Market", "Greece", "XATH"),
    ("Abu Dhabi Securities Exchange", "United Arab Emirates", "XADS"),
    ("Qatar Exchange", "Qatar", "DSMD"),
    ("Dubai Financial Market", "United Arab Emirates", "XDFM"),
    ("Egyptian Exchange", "Egypt", "XCAI"),
    ("Bse Ltd", "India", "XBOM"),
    ("Bolsa De Valores De Colombia", "Colombia", "XBOG"),
    ("Prague Stock Exchange", "Czech Republic", "XPRA"),
    ("Budapest Stock Exchange", "Hungary", "XBUD"),
])
def test_official_exchange_names_resolve_to_verified_mics(exchange, location, mic):
    from compass.globalcollect import exchange_info
    assert exchange_info(exchange, location)[0] == mic
    assert U.MIC_COUNTRY.get(mic)


def test_unverified_exchange_names_remain_unidentifiable():
    from compass.globalcollect import exchange_info
    assert exchange_info("Standard-Classica-Forts", "Russian Federation")[0] is None
    assert not U.keys_of({"ticker": "SAMPLE", "mic": None, "isin": None, "country_listing": None})


def test_build_on_repository_sources_reconciles_counts(tmp_path):
    repo = Path(__file__).parents[1]
    root = tmp_path / "root"
    (root / "docs" / "research" / "global").mkdir(parents=True)
    shutil.copy2(repo / "docs" / "data.json", root / "docs" / "data.json")
    shutil.copy2(repo / "docs" / "research" / "global" / "universe.json", root / "docs" / "research" / "global" / "universe.json")
    out = tmp_path / "out"
    rep = U.build(root=root, out=out)
    rc = rep["reconciliation"]
    assert rc["acwi_companies_kept"] == 990 and rc["production_stocks"] == 166 and rep["rejected_unidentifiable"] == 0
    assert rep["total_securities"] == 990 + len(rc["production_not_in_acwi_us_listings"])
    d = json.loads((repo / "docs" / "data.json").read_text())
    assert rep["tiers"]["research_ready"] <= sum((s.get("verification") or {}).get("status") != "anomalous" for s in d["stocks"])
    assert sum(rep["by_country_of_listing"].values()) == rep["total_securities"]
    rows = json.loads((out / "screener.json").read_text())["rows"]
    assert len({r["id"] for r in rows}) == len(rows)


def test_confidence_is_capped_for_anomalous_or_incomplete_data():
    from compass.stockscore import apply_caps
    v = {"confidence": {"score": 0.9, "label": "high", "components": {"factor_coverage": 1.0, "from_filings": 1.0, "peer_adequacy": 1.0, "classification": 1.0}}}
    assert apply_caps(v, "anomalous") and v["confidence"]["label"] == "low"
    v = {"confidence": {"score": 0.9, "label": "high", "components": {"factor_coverage": 0.5, "from_filings": 1.0, "peer_adequacy": 1.0, "classification": 1.0}}}
    assert apply_caps(v, "partial") and v["confidence"]["label"] == "medium"
    v = {"confidence": {"score": 0.9, "label": "high", "components": {"factor_coverage": 1.0}}}
    assert not apply_caps(v, "partial") and v["confidence"]["label"] == "high"
