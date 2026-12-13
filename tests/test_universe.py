"""Security master: permanent ids, non-unique tickers, coverage tiers, ingestion parsers, reconciliation report."""
import json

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


def test_build_on_repository_sources_reconciles_counts(tmp_path):
    rep = U.build(root=__import__("pathlib").Path("."), out=tmp_path)
    rc = rep["reconciliation"]
    assert rc["acwi_companies_kept"] == 990 and rc["production_stocks"] == 166 and rep["rejected_unidentifiable"] == 0
    assert rep["total_securities"] == 990 + len(rc["production_not_in_acwi_us_listings"])
    d = json.loads(open("docs/data.json").read())
    assert rep["tiers"]["research_ready"] <= sum((s.get("verification") or {}).get("status") != "anomalous" for s in d["stocks"])
    assert sum(rep["by_country_of_listing"].values()) == rep["total_securities"]
    rows = json.loads((tmp_path / "screener.json").read_text())["rows"]
    assert len({r["id"] for r in rows}) == len(rows)


def test_confidence_is_capped_for_anomalous_or_incomplete_data():
    from compass.stockscore import apply_caps
    v = {"confidence": {"score": 0.9, "label": "high", "components": {"factor_coverage": 1.0, "from_filings": 1.0, "peer_adequacy": 1.0, "classification": 1.0}}}
    assert apply_caps(v, "anomalous") and v["confidence"]["label"] == "low"
    v = {"confidence": {"score": 0.9, "label": "high", "components": {"factor_coverage": 0.5, "from_filings": 1.0, "peer_adequacy": 1.0, "classification": 1.0}}}
    assert apply_caps(v, "partial") and v["confidence"]["label"] == "medium"
    v = {"confidence": {"score": 0.9, "label": "high", "components": {"factor_coverage": 1.0}}}
    assert not apply_caps(v, "partial") and v["confidence"]["label"] == "high"
