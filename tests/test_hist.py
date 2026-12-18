"""Phase D historical research package: offline tests on synthetic data (no network)."""
from compass.hist import ciks, membership as M, sec as S

import pytest


def _cur(*tickers):
    return [{"ticker": t, "name": t + " Inc", "cik": i + 1} for i, t in enumerate(tickers)]


def test_rebuild_reverse_walk_and_members_on():
    changes = [{"date": "2015-01-05", "added": "CCC", "removed": "OLD", "added_name": "C", "removed_name": "Old Co"},
               {"date": "2012-06-01", "added": "BBB", "removed": "GONE", "added_name": "B", "removed_name": "Gone Co"},
               {"date": "2010-01-04", "added": "AAA", "removed": "ZZZ"}]
    m = M.rebuild(_cur("AAA", "BBB", "CCC"), changes, today="2020-01-01")
    assert M.members_on(m, "2013-01-01") == ["AAA", "BBB", "OLD"]
    assert M.members_on(m, "2012-05-31") == ["AAA", "GONE", "OLD"]
    assert M.members_on(m, "2016-01-01") == ["AAA", "BBB", "CCC"]
    assert M.ever_members(m, "2012-01-01", "2020-01-01") == ["AAA", "BBB", "CCC", "GONE", "OLD"]
    assert m["names"]["GONE"] == "Gone Co" and m["quality"]["conflicts"] == []
    with pytest.raises(ValueError):                      # before the oldest change: refused, never guessed
        M.members_on(m, "2009-01-01")


def test_future_changes_are_undone_and_renames_followed():
    changes = [{"date": "2021-01-04", "added": "NEW", "removed": "XYZ"},      # announced, not yet effective
               {"date": "2013-12-23", "added": "FB", "removed": "DROP"},     # FB later renamed META
               {"date": "2010-01-04", "added": "AAA", "removed": "ZZZ"}]
    m = M.rebuild(_cur("AAA", "META", "NEW"), changes, today="2020-06-01")
    assert M.members_on(m, "2020-06-01") == ["AAA", "META", "XYZ"]
    assert M.members_on(m, "2013-12-22") == ["AAA", "DROP", "XYZ"]
    assert m["aliases"] == {"META": ["FB"]} and m["quality"]["conflicts"] == []


def test_name_matching_rejects_weak_matches():
    hits = [{"cik": 1, "entity": "TWITTER, INC.", "rank": 9}, {"cik": 2, "entity": "17 ICE BOX/SWEETER TWITTER, LLC", "rank": 1}]
    assert ciks.best_match("Twitter", hits)["cik"] == 1
    assert ciks.best_match("Lehman Brothers", hits) is None


def _doc():
    # FY2020 revenue 100 filed 2021-02-01; Q1-2021 YTD 30 vs Q1-2020 25 filed 2021-05-01; FY2020 restated to 90 in 2022
    rows = [["2020-01-01", "2020-12-31", 100.0, "2021-02-01", "10-K"],
            ["2020-01-01", "2020-03-31", 25.0, "2021-05-01", "10-Q"],
            ["2021-01-01", "2021-03-31", 30.0, "2021-05-01", "10-Q"],
            ["2020-01-01", "2020-12-31", 90.0, "2022-02-01", "10-K"]]
    inst = [[None, "2020-12-31", 500.0, "2021-02-01", "10-K"], [None, "2021-03-31", 520.0, "2021-05-01", "10-Q"]]
    return {"items": {"revenue": {"kind": "flow", "tags": [{"tag": "Revenues", "unit": "USD", "rows": rows}]},
                      "assets": {"kind": "instant", "tags": [{"tag": "Assets", "unit": "USD", "rows": inst}]}}}


def test_pit_no_lookahead_and_quarterly_ttm():
    d = _doc()
    assert S.pit(d, "2021-02-01") == {}                                   # filed that day: usable only from the next day
    p = S.pit(d, "2021-02-02")
    assert p["revenue"]["value"] == 100.0 and p["assets"]["value"] == 500.0
    p = S.pit(d, "2021-05-02")
    assert p["revenue"]["value"] == 105.0 and p["revenue"]["end"] == "2021-03-31"   # 100 + 30 - 25
    assert p["assets"]["value"] == 520.0
    assert S.pit(d, "2022-03-01")["revenue"]["value"] == 95.0              # restatement visible only after its filing


def test_slim_keeps_versions_and_flags_missing():
    doc = {"cik": 7, "entityName": "X", "facts": {"us-gaap": {"Assets": {"units": {"USD": [
        {"end": "2020-12-31", "val": 5, "filed": "2021-02-01", "form": "10-K"},
        {"end": "2020-12-31", "val": 6, "filed": "2022-02-01", "form": "10-K"},
        {"end": "2020-12-31", "val": 7, "filed": "2021-03-01", "form": "8-K"}]}}}}}
    s = S.slim(doc)
    assert [r[2] for r in s["items"]["assets"]["tags"][0]["rows"]] == [5.0, 6.0]   # 8-K dropped, both versions kept
    assert "revenue" not in s["items"] and s["last_filed"] == "2022-02-01"


def test_issuer_disambiguation_by_filing_window():
    hits = [{"cik": 1, "entity": "Allergan plc", "rank": 9}, {"cik": 2, "entity": "ALLERGAN INC", "rank": 5},
            {"cik": 3, "entity": "Alcoa Corp (AA)", "rank": 9}]
    facts = {1: {"status": "ok", "first_filed": "2013-10-31", "last_filed": "2020-05-07"},
             2: {"status": "ok", "first_filed": "2009-08-10", "last_filed": "2015-02-19"},
             3: {"status": "ok", "first_filed": "2016-12-01", "last_filed": "2026-10-29"}}.get
    # removed in 2015: the issuer that stopped filing at the removal wins over the namesake that kept filing
    assert ciks.best_match("Allergan", hits, [[None, "2015-03-23"]], facts)["cik"] == 2
    # spin-off that inherited the name and started filing only after the removal is rejected
    assert ciks.best_match("Alcoa", hits, [[None, "2016-11-01"]], facts) is None
    assert ciks.best_match("Alcoa", hits, [["2017-01-01", None]], facts)["cik"] == 3


def test_pit_merges_tags_after_a_tag_switch():
    fy = {"tag": "Revenues", "unit": "USD", "rows": [["2021-01-01", "2021-12-31", 100.0, "2022-02-01", "10-K"]]}
    q = {"tag": "RevenueFromContractWithCustomerExcludingAssessedTax", "unit": "USD",
         "rows": [["2021-01-01", "2021-03-31", 20.0, "2022-05-01", "10-Q"], ["2022-01-01", "2022-03-31", 26.0, "2022-05-01", "10-Q"]]}
    p = S.pit({"items": {"revenue": {"kind": "flow", "tags": [fy, q]}}}, "2022-06-01")["revenue"]
    assert p["value"] == 106.0 and p["end"] == "2022-03-31" and "+" in p["tag"]


def test_match_history_finds_renamed_issuer_and_rejects_subsidiary_name_only():
    idx = {"names": {"1011006": {"YAHOO INC": ["2009-08-01", "2017-05-10"], "ALTABA INC.": ["2017-08-01", "2019-11-01"]},
                     "1962736": {"Yahoo, Inc.": ["2023-05-01", "2026-11-01"]}}}
    m = ciks.match_history("Yahoo", [["1999-12-08", "2017-06-19"]], idx)
    assert m["cik"] == 1011006                                   # found under its filing-time name, not today's
    assert ciks.match_history("Yahoo", [["1999-12-08", "2017-06-19"]], {"names": {"1962736": idx["names"]["1962736"]}}) is None
    hits = [{"cik": 9, "entity": "CHESAPEAKE ENERGY LOUISIANA LLC", "rank": 1}]
    no_facts = lambda c: {"status": "not_found"}  # noqa: E731
    assert ciks.best_match("Chesapeake Energy", hits, [[None, "2018-03-19"]], no_facts) is None      # XBRL era: refused
    assert ciks.best_match("Chesapeake Energy", hits, [[None, "2008-03-19"]], no_facts)["cik"] == 9  # pre-XBRL: name only


def test_predecessor_found_and_chain_merges_history():
    idx = {"names": {"701221": {"CIGNA CORP": ["2009-08-01", "2018-11-01"]},
                     "1739940": {"Cigna Corp": ["2019-02-28", "2026-11-01"]},
                     "999": {"CIGNA FUNDS LLC": ["2009-01-01", "2018-12-01"]}}}
    p = ciks.predecessors(1739940, ["Cigna Group", "The Cigna Group"], "2019-02-28", idx)
    assert [x["cik"] for x in p] == [701221]
    old = {"status": "ok", "cik": 701221, "items": {"assets": {"kind": "instant", "tags": [
        {"tag": "Assets", "unit": "USD", "rows": [[None, "2017-12-31", 60.0, "2018-02-01", "10-K"]]}]}}}
    new = {"status": "ok", "cik": 1739940, "items": {"assets": {"kind": "instant", "tags": [
        {"tag": "Assets", "unit": "USD", "rows": [[None, "2018-12-31", 150.0, "2019-02-28", "10-K"]]}]}}}
    assert S.pit_chain([old, new], "2018-06-01")["assets"]["cik"] == 701221
    assert S.pit_chain([old, new], "2019-06-01")["assets"]["value"] == 150.0


def test_extra_revenue_tags_used_only_after_production_tags():
    doc = {"facts": {"us-gaap": {"SalesRevenueGoodsNet": {"units": {"USD": [
        {"start": "2013-01-01", "end": "2013-12-31", "val": 7, "filed": "2014-02-01", "form": "10-K"}]}}}}}
    s = S.slim(doc)
    assert s["items"]["revenue"]["tags"][0]["tag"] == "SalesRevenueGoodsNet" and s["slim_version"] == S.SLIM_VERSION
