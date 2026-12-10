"""Phase 6B revision: score history, incomplete months, backtest constituents and costs, narratives, global collection,
key safety and website build."""
import json
import os
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from compass import backtest, btaudit, config, globalcollect as gc, narrative
from tests.mock_data import mock_all, mock_sector_weights

ROOT = Path(__file__).parent.parent
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node not installed")


def js(expr: str):
    code = f"const M=require({str(ROOT / 'docs/js/analysis.js')!r});process.stdout.write(JSON.stringify({expr}));"
    return json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True).stdout)


# ------------------------------------------------------------------ score history and dates
@needs_node
def test_axis_format_follows_the_span_so_daily_points_are_not_all_labelled_dec_26():
    assert js("[M.axisFormat(7), M.axisFormat(100), M.axisFormat(400), M.axisFormat(3000)]") == ["%d %b", "%d %b", "%b %y", "%Y"]


@needs_node
def test_ranges_and_points():
    assert js("M.rangeFrom('2026-12-07','3Y')") == "2023-12-07"
    assert js("M.rangeFrom('2026-12-07','MAX')") is None
    # 14 months of history: 1Y offered, 3Y/5Y not
    assert js("['1Y','3Y','5Y','MAX'].map(r => M.rangeAvailable('2025-10-31','2026-12-08',r))") == [True, False, False, True]
    assert js("M.rangeAvailable('1999-12-31','2026-12-08','S2000')") is True
    # observed points only: a gap stays a gap, nothing is carried forward, range filter applied
    pts = js("M.seriesPoints(['2026-01-31','2026-02-28','2026-03-31','2026-04-30'],[50,null,55,60],'2026-02-01')")
    assert pts == [["2026-03-31", 55], ["2026-04-30", 60]]


@needs_node
def test_incomplete_final_month_is_not_a_completed_month():
    m = ["2026-10-31", "2026-11-30", "2026-12-31"]
    assert js(f"M.completedMonths({json.dumps(m)}, '2026-12-08T23:48Z')") == 2
    assert js(f"M.completedMonths({json.dumps(m)}, '2026-12-31T23:00Z')") == 3


def test_audit_excludes_incomplete_month_from_cost_report():
    sbt = {"meta": {"generated": "2026-12-08T23:48Z"}, "months": ["2026-10-31", "2026-11-30", "2026-12-31"],
           "benchmarks": {"SPY": [None, 0.01, 0.5]},
           "strategies": {"s": {"label": "s", "ret": [None, 0.02, 0.9], "turnover": [1.0, 0.5, 0.5]}}}
    r = btaudit.stock_cost_report(sbt)
    assert r["_excluded_incomplete_months"] == ["2026-12-31"]
    assert r["s"]["full"]["0bp"]["periods"] == 1                            # the 90% "December" never enters


def test_reconstructed_score_history_from_backtest_signals(tmp_path):
    imf, cli, fred, px, fund = mock_all()
    fred = {**fred, "DTB3": pd.Series(4.0, index=px.index)}
    bt = backtest.run_all(px, cli, fred, mock_sector_weights(), tmp_path)
    sh = bt["score_history"]
    assert sh["basis"] == "reconstructed" and sh["dates"][0] == bt["meta"]["first_signal"] and len(sh["dates"]) == bt["meta"]["signals"]
    assert set(sh["industries"]) == {etf for _, etf, _, _ in config.INDUSTRIES if etf in px.columns}
    for grp in ("industries", "countries", "sectors"):
        for k, v in sh[grp].items():
            assert len(v) == len(sh["dates"])
            vals = [x for x in v if x is not None]
            assert len(set(vals)) > 1, (grp, k)                             # a real series, not one value repeated
    # equals a fresh recomputation at one date (no forward information)
    d = sh["dates"][3]
    sig = backtest.signals_at(pd.Timestamp(d), px, cli, mock_sector_weights())
    assert sh["industries"]["SMH"][3] == sig["scores"]["industries"]["SMH"]


# ------------------------------------------------------------------ backtest constituents and costs
@pytest.fixture(scope="module")
def bt_run(tmp_path_factory):
    imf, cli, fred, px, fund = mock_all()
    fred = {**fred, "DTB3": pd.Series(4.0, index=px.index)}
    return backtest.run_all(px, cli, fred, mock_sector_weights(), tmp_path_factory.mktemp("bt")), px


def test_periods_store_entry_exit_prices_and_ranks(bt_run):
    bt, px = bt_run
    P = bt["runs"]["industry-5-conviction-monthly"]["periods"]
    p = P[2]
    for t, (a, b) in p["px"].items():
        assert a == pytest.approx(px.loc[p["start"], t], abs=1e-3) and b == pytest.approx(px.loc[p["end"], t], abs=1e-3)
    assert set(p["px"]) == set(p["weights"])
    assert p["info"]["n"] == 5 and all(v[0] <= 10 for v in p["info"]["ranks"].values())


@needs_node
def test_holdings_on_date_reconstructs_the_portfolio(bt_run, tmp_path):
    bt, px = bt_run
    P = bt["runs"]["industry-5-conviction-monthly"]["periods"]
    f = tmp_path / "p.json"
    f.write_text(json.dumps(P))
    k = 4
    d = (pd.Timestamp(P[k]["start"]) + pd.Timedelta(days=3)).date().isoformat()
    H = js(f"M.holdingsOn(require({str(f)!r}), {d!r})")
    assert H["period"]["start"] == P[k]["start"]
    assert {r["ticker"] for r in H["rows"]} == set(P[k]["weights"])
    for r in H["rows"]:
        a = next(i for i in range(k, -1, -1) if r["ticker"] not in P[i - 1]["weights"] or i == 0) if k else 0
        assert r["entry_date"] == P[a]["start"] and r["entry_px"] == P[a]["px"][r["ticker"]][0]
        if r["exit_date"]:
            nx = next(i for i in range(k + 1, len(P)) if r["ticker"] not in P[i]["weights"])
            assert r["exit_date"] == P[nx]["start"] and r["removal_reason"].endswith("top 5 held") or "below" in r["removal_reason"]
            assert r["exit_px"] == P[nx - 1]["px"][r["ticker"]][1]
    assert js(f"M.holdingsOn(require({str(f)!r}), '1990-01-01')") is None


@needs_node
def test_cost_repricing_is_exact(bt_run, tmp_path):
    bt, px = bt_run
    r = bt["runs"]["industry-10-equal-monthly"]
    n = len(r["nav"])
    dates = bt["dates"][-n:]
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"nav": r["nav"], "dates": dates, "periods": r["periods"]}))
    same = js(f"(()=>{{const R=require({str(f)!r});return M.navAtCost(R.nav,R.dates,R.periods,10,10)}})()")
    assert same == pytest.approx(r["nav"])
    gross = js(f"(()=>{{const R=require({str(f)!r});return M.navAtCost(R.nav,R.dates,R.periods,0,10)}})()")
    fifty = js(f"(()=>{{const R=require({str(f)!r});return M.navAtCost(R.nav,R.dates,R.periods,50,10)}})()")
    k = np.prod([(1 - 0) / (1 - p["turnover"] * 0.001) for p in r["periods"]])
    assert gross[-1] == pytest.approx(r["nav"][-1] * k) and fifty[-1] < r["nav"][-1] < gross[-1]


@needs_node
def test_stock_holdings_on_date():
    H = [["2024-01-31", "2024-02-29", "AAA", 0.5, 1, 90, 10.0, 11.0, 0.1, 0.05, None],
         ["2024-01-31", "2024-02-29", "BBB", 0.5, 2, 80, 20.0, 19.0, -0.05, -0.025, None],
         ["2024-02-29", "2024-03-31", "AAA", 0.5, 1, 91, 11.0, 12.0, 0.09, 0.045, None],
         ["2024-02-29", "2024-03-31", "CCC", 0.5, 2, 85, 5.0, 5.5, 0.1, 0.05, None]]
    months = ["2024-01-31", "2024-02-29", "2024-03-31"]
    r = js(f"M.stockHoldingsOn({json.dumps(H)}, {json.dumps(months)}, '2024-02-10')")
    assert r["start"] == "2024-01-31" and [x["ticker"] for x in r["rows"]] == ["AAA", "BBB"]
    a, b = r["rows"]
    assert a["entry_date"] == "2024-01-31" and a["exit_date"] is None and a["spell_contrib"] == pytest.approx(0.095)
    assert b["exit_date"] == "2024-02-29" and b["exit_px"] == 19.0 and "not in the top 10" in b["removal_reason"]
    assert js(f"M.stockHoldingsOn({json.dumps(H)}, {json.dumps(months)}, '2024-03-31')")["start"] == "2024-02-29"


# ------------------------------------------------------------------ narratives
def _c(iso, **kw):
    base = {"iso3": iso, "name": iso, "score": 50.0, "rank": 1, "coverage": 1.0, "phase": "Expansion", "quadrant": "Goldilocks", "infl_dir": 0,
            "gdp_next": 2.0, "gdp_cur": 2.0, "gdp_trend": 2.0, "cpi_next": 2.0, "cpi_cur": 2.0, "unemp_next": 5.0, "unemp_cur": 5.0,
            "cli": 100.0, "cli_3m": 0.0, "cli_asof": "2026-10", "etf_12_1": 0.05, "etf_6m": 0.02, "etf_trend": 0.01, "etf": "X", "tilts": {}}
    return base | kw


def test_factor_detail_matches_production_scoring():
    from compass import scoring
    imf, cli, fred, px, fund = mock_all()
    df, _ = scoring.score_countries(imf, cli, px, {}, 2026)
    rows = [{"iso3": i, **{k: (None if pd.isna(v) else v) for k, v in r.items() if not isinstance(v, (dict, list))}} for i, r in df.iterrows()]
    fd = narrative.factor_detail(rows)
    for r in rows:
        for f in narrative.FACTOR_INPUTS:
            a, b = r.get(f"s_{f}"), fd[r["iso3"]][f]["score"]
            assert (a is None) == (b is None) and (a is None or abs(a - b) < 1e-6), (r["iso3"], f)
        pts = sum(v["points"] for v in fd[r["iso3"]].values() if v["points"] is not None)
        assert pts == pytest.approx(r["score"] - 50, abs=0.6)              # points add up to the composite (up to clipping)


def test_growth_score_explanation_on_known_inputs():
    cs = [_c("AAA", gdp_next=9.0, gdp_trend=2.0, gdp_cur=1.0), _c("BBB", gdp_next=2.0), _c("CCC", gdp_next=2.5), _c("DDD", gdp_next=1.5, gdp_cur=1.0)]
    fd = narrative.factor_detail(cs)["AAA"]["growth"]
    gn = next(r for r in fd["inputs"] if r["id"] == "gdp_next")
    assert gn["mean"] == pytest.approx(3.75) and gn["status"] == "forecast"
    assert gn["z"] == pytest.approx((9 - 3.75) / np.std([9, 2, 2.5, 1.5]), abs=1e-9)
    txt = narrative.factor_text("growth", fd, "AAA")
    assert txt.startswith(f"Growth {fd['score']:.0f}:") and "50 + 20 x z" in txt and "forecast" in txt
    missing = narrative.factor_detail([_c("A", cli=None, cli_3m=None), _c("B", cli=None, cli_3m=None), _c("C", cli=None, cli_3m=None)])
    assert missing["A"]["lead"]["score"] is None
    assert "not scored" in narrative.factor_text("lead", missing["A"]["lead"], "A") and "redistributed" in narrative.factor_text("lead", missing["A"]["lead"], "A")


def test_country_narrative_is_specific_and_reproducible():
    cs = [_c("AAA", gdp_next=6.0, gdp_cur=-2.0, gdp_trend=2.0, cli=None, cli_3m=None, phase="Expansion", quadrant="Reflation", infl_dir=1, cpi_next=3.5, cpi_cur=2.5,
             tilts={"ENRG": 2.0, "UTIL": -1.5}), _c("BBB"), _c("CCC", gdp_next=1.0), _c("DDD", gdp_next=0.5)]
    fd = narrative.factor_detail(cs)
    a = narrative.country_narrative(cs[0], fd["AAA"], 2026)
    b = narrative.country_narrative(cs[0], fd["AAA"], 2026)
    assert a == b
    assert "no OECD leading indicator" in a["regime"] and "6.0%" in a["regime"]
    assert "rebound from a -2.0%" in a["risks"] and "annual IMF forecasts" in a["risks"]
    assert "Energy" in a["industries"] and "commodity prices" in a["industries"] and "Utilities" in a["industries"]
    assert "favour equities, commodities" in a["assets"]
    other = narrative.country_narrative(cs[1], fd["BBB"], 2026)
    assert other["regime"] != a["regime"] and other["industries"] != a["industries"]


def test_company_narrative_uses_only_supplied_data():
    s = {"ticker": "ZZZ", "name": "Zed Corp", "sector": "TECH", "industry": "Software", "industry_etf": "IGV", "country": "United States", "score": 70, "rank": 3,
         "geo": {"status": "unavailable"}}
    co = {"fundamentals": {"archetype_label": "Software", "kpis": [{"label": "Gross margin", "unit": "ratio", "value": 0.8, "peer_median": 0.7, "assessment": "strong"}],
                           "trends": {}, "unavailable": []},
          "valuation": {"status": "not_valued", "reason": "no reliable debt figure"}, "stock_v2": {"score": 60}}
    o = narrative.company_narrative(s, co, {"IGV": {"etf": "IGV", "rank": 2, "tilt": 0.8}}, {"us_phase": "Expansion"})
    text = " ".join(o["facts"] + o["model"])
    assert "gross margin 80.0% vs peer median 70.0%" in text and "Not valued: no reliable debt figure" in text
    assert "not reported in a usable form" in text and o["stance"] == "attractive"
    assert "description" not in " ".join(o["facts"]).lower()                # nothing invented about what the company does


# ------------------------------------------------------------------ global collection (mocked network)
HOLD = '''iShares MSCI ACWI ETF
Fund Holdings as of,"Dec 07, 2026"
Inception Date,"Mar 26, 2008"

Ticker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Quantity,Price,Location,Exchange,Currency,FX Rate,Market Currency,Accrual Date
"AAPL","APPLE INC","Information Technology","Equity","1","4.50","1","1","1","United States","NASDAQ","USD","1.00","USD","-"
"7203","TOYOTA MOTOR
CORP","Consumer Discretionary","Equity","1","0.40","1","1","1","Japan","Tokyo Stock Exchange","USD","150","JPY","-"
"700","TENCENT HOLDINGS LTD","Communication","Equity","1","0.60","1","1","1","China","Hong Kong Exchanges And Clearing Ltd","USD","7.8","HKD","-"
"1299","AIA GROUP LTD","Financials","Equity","1","0.20","1","1","1","Hong Kong","Hong Kong Exchanges And Clearing Ltd","USD","7.8","HKD","-"
"NOVOB","NOVO NORDISK CLASS B","Health Care","Equity","1","0.30","1","1","1","Denmark","Omx Nordic Exchange Copenhagen A/S","USD","6.5","DKK","-"
"XYZ","NORDIC THING","Industrials","Equity","1","0.10","1","1","1","Sweden","Nasdaq Omx Nordic","USD","10","SEK","-"
"USD","USD CASH","Cash and/or Derivatives","Cash","1","0.10","1","1","1","United States","-","USD","1.00","USD","-"
'''


def test_holdings_parsing_selection_and_exchange_mapping():
    meta, h = gc.parse_holdings(HOLD)
    assert meta["as_of"] == "2026-12-07" and len(h) == 6                    # cash row dropped
    assert h[1]["name"] == "TOYOTA MOTOR CORP"                              # multi-line quoted name joined
    sel, sm = gc.select_universe(h, {"USA": 1, "JPN": 1, "CHN": 1, "DNK": 1, "SWE": 1})
    by = {r["ticker"]: r for r in sel}
    assert sm["outside_30_economies"] == {"Hong Kong": 1}                   # AIA (Hong Kong) is not one of the 30
    assert by["7203"]["yahoo"] == "7203.T" and by["700"]["yahoo"] == "0700.HK" and by["700"]["mic"] == "XHKG"
    assert by["NOVOB"]["mic"] == "XCSE" and by["XYZ"]["mic"] is None and by["XYZ"]["yahoo"] is None   # ambiguous venue left unresolved
    assert "_w" not in by["AAPL"] and "weight" not in by["AAPL"]            # fund weights are not published


def test_openfigi_batches_and_keys(monkeypatch):
    calls = []

    class R:
        status_code = 200

        def __init__(self, body):
            self.body = body

        def json(self):
            return [{"data": [{"figi": "BBG" + j["idValue"], "compositeFIGI": "C" + j["idValue"], "shareClassFIGI": "S" + j["idValue"], "securityType": "Common Stock"}]}
                    for j in self.body]

    def post(url, data=None, headers=None, timeout=None):
        calls.append((len(json.loads(data)), dict(headers)))
        return R(json.loads(data))

    rows = [{"ticker": f"T{i}", "mic": "XTKS"} for i in range(150)]
    out = gc.openfigi_map(rows, post, key="secret-key-123", pause=0)
    assert [c[0] for c in calls] == [100, 50] and calls[0][1]["X-OPENFIGI-APIKEY"] == "secret-key-123"
    assert out["map"][("T5", "XTKS")]["share_class_figi"] == "ST5" and out["keyed"]
    calls.clear()
    gc.openfigi_map(rows[:25], post, key="", pause=0)
    assert [c[0] for c in calls] == [10, 10, 5] and "X-OPENFIGI-APIKEY" not in calls[0][1]


def test_gleif_accepts_only_exact_name_and_country():
    class R:
        def __init__(self, d):
            self.d = d

        def json(self):
            return {"data": self.d}

    def get(url, params=None, tries=1, **kw):
        return R([{"id": "529900T8BM49AURSDO55", "attributes": {"entity": {"legalName": {"name": "Toyota Motor Corporation"},
                                                                            "legalAddress": {"country": "JP"}, "headquartersAddress": {"country": "JP"}}}}])
    ok = gc.gleif_domicile([{"ticker": "7203", "mic": "XTKS", "name": "TOYOTA MOTOR CORP", "index_country": "JPN"}], get)
    assert ok[("7203", "XTKS")]["domicile_iso2"] == "JP"
    bad = gc.gleif_domicile([{"ticker": "7203", "mic": "XTKS", "name": "TOYOTA MOTOR CORP", "index_country": "USA"}], get)
    assert bad == {}                                                        # country disagrees: domicile stays unknown


def test_build_universe_separates_identity_and_dedupes():
    sel = [{"ticker": "AAA", "name": "Alpha Inc", "index_country": "USA", "mic": "XNAS", "trading_currency": "USD", "yahoo": "AAA"},
           {"ticker": "AAA.B", "name": "Alpha Inc class B", "index_country": "USA", "mic": "XNAS", "trading_currency": "USD", "yahoo": "AAA-B"},
           {"ticker": "2330", "name": "Taiwan Semiconductor Manufacturing", "index_country": "TWN", "mic": "XTAI", "trading_currency": "TWD", "yahoo": "2330.TW"}]
    figi = {("AAA", "XNAS"): {"figi": "F1", "share_class_figi": "SC1"}, ("AAA.B", "XNAS"): {"figi": "F2", "share_class_figi": "SC1"},
            ("2330", "XTAI"): {"figi": "F3", "share_class_figi": "SC3"}}
    prod = [{"ticker": "TSM", "name": "Taiwan Semiconductor Manufacturing Company Limited", "val_status": "valued"}]
    u = gc.build_universe(sel, figi, {}, {"AAA": 1}, prod, {"AAA", "2330.TW"})
    c = u["coverage"]
    assert c["identified"] == 2 and c["valid_identifiers"] == 2 and c["price_coverage"] == 2 and c["fundamental_coverage"] == 1
    assert any(d["kind"] == "same share-class FIGI" for d in u["duplicates"])
    assert u["adr_links"] == [{"us_ticker": "TSM", "home_ticker": "2330", "home_mic": "XTAI", "match": "normalised name"}]
    t = next(x for x in u["companies"] if x["ticker"] == "2330")
    assert t["domicile_iso2"] is None and t["index_country"] == "TWN" and t["trading_currency"] == "TWD" and t["revenue_geography"] is None


def test_macro_coverage_labels_gaps_proxies_and_forecasts():
    today = date(2026, 12, 9)
    series = {"IMF:NGDP_RPCH:TWN": {"iso3": "TWN", "dimension": "growth", "frequency": "A", "source": "IMF", "obs": [["2025", 3.0, "actual (revised)"], ["2027", 2.5, "forecast"]]},
              "YF:EWT:TWN": {"iso3": "TWN", "dimension": "equity", "frequency": "M", "source": "Yahoo", "proxy": True, "obs": [["2026-11-30", 50.0, "market observation"]]}}
    row = next(r for r in gc.coverage_by_economy(series, today) if r["iso3"] == "TWN")
    d = row["dimensions"]
    assert d["growth"]["has_forecast"] and d["growth"]["last_actual"] == "2025" and not d["growth"]["stale"]
    assert d["equity"]["proxy"] and not d["leading"]["available"] and "no OECD composite leading indicator" in d["leading"]["reason"]
    assert row["confidence"] == "low"
    sgp = next(r for r in gc.coverage_by_economy({}, today) if r["iso3"] == "SGP")
    assert "exchange rate" in sgp["dimensions"]["monetary"]["reason"]


def test_collect_end_to_end_writes_no_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENFIGI_API_KEY", "figi-SECRET-998877")
    monkeypatch.setenv("FRED_API_KEY", "fredsecret0123456789abcdefabcdef")

    class R:
        def __init__(self, j=None, text=""):
            self.j, self.text = j, text

        def json(self):
            return self.j

        def __bool__(self):
            return True

    def get(url, params=None, headers=None, timeout=None, tries=3):
        if "imf.org" in url and url.endswith("indicators"):
            return R({"indicators": {"NGDP_RPCH": {"source": "WEO Oct 2026"}}})
        if "imf.org" in url:
            ind = url.rsplit("/", 1)[1]
            return R({"values": {ind: {"USA": {"2025": 2.0, "2027": 2.1}, "TWN": {"2025": 3.0}}}})
        if "worldbank" in url:
            return R([{}, [{"countryiso3code": "USA", "date": "2024", "value": 2.5}, {"countryiso3code": "USA", "date": "2023", "value": None}]])
        if "bis.org" in url:
            return R(text="TIME_PERIOD,OBS_VALUE\n2026-10,4.5\n") if url.endswith(".US") else None
        if "ishares" in url:
            return R(text=HOLD)
        if "gleif" in url:
            return R({"data": []})
        if "sec.gov" in url:
            return R({"0": {"ticker": "AAPL", "cik_str": 320193}})
        return None

    class P:
        status_code = 200

        def __init__(self, body):
            self.body = body

        def json(self):
            return [{"data": [{"figi": "F" + j["idValue"], "shareClassFIGI": "S" + j["idValue"]}]} for j in self.body]

    def fetch_px(tickers, period="2y"):
        idx = pd.bdate_range("2026-09-01", "2026-12-08")
        return pd.DataFrame({t: np.linspace(10, 11, len(idx)) for t in tickers if t in ("SPY", "EWT", "AAPL", "7203.T")}, index=idx)

    out = tmp_path / "docs/research/global"
    res = gc.collect(out, tmp_path / "cache", get=get, post=lambda url, data=None, headers=None, timeout=None: P(json.loads(data)),
                     fetch_cli=lambda start=None: {"USA": pd.Series([100.1, 100.2], index=pd.PeriodIndex(["2026-09", "2026-10"], freq="M"))},
                     fetch_px=fetch_px, today=date(2026, 12, 9))
    panel = json.loads((out / "macro_panel.json").read_text())
    s = panel["series"]
    assert s["IMF:NGDP_RPCH:USA"]["obs"] == [["2025", 2.0, "estimate"], ["2027", 2.1, "forecast"]]
    assert s["WB:NY.GDP.MKTP.KD.ZG:USA"]["obs"] == [["2024", 2.5, "actual (revised)"]]             # the null stays out, not zero
    eq = s["YF:SPY:USA"]
    assert eq["proxy"] and eq["obs"][-1][0] == "2026-11-30"                                        # partial December dropped
    assert panel["meta"]["openfigi_keyed"] is True and res["universe"]["identified"] >= 3
    for p in out.rglob("*"):
        if p.is_file():
            t = p.read_text()
            assert "figi-SECRET-998877" not in t and "fredsecret0123456789" not in t and not re.search(r"api_key=\w", t)
    assert list((tmp_path / "cache").glob("acwi_holdings_*.csv"))                                  # raw file only in the cache
    assert not list(out.rglob("*.csv"))
    # second run with unchanged data writes no new vintages (append-only, change-driven)
    res2 = gc.collect(out, tmp_path / "cache", get=get, post=lambda url, data=None, headers=None, timeout=None: P(json.loads(data)),
                      fetch_cli=lambda start=None: {"USA": pd.Series([100.1, 100.2], index=pd.PeriodIndex(["2026-09", "2026-10"], freq="M"))},
                      fetch_px=fetch_px, today=date(2026, 12, 9))
    assert json.loads((out / "macro_panel.json").read_text())["meta"]["vintages_written"] == 0


def test_redaction():
    assert gc.redact("GET /x?series_id=GDP&api_key=abcdef0123 failed") == "GET /x?series_id=GDP&api_key=REDACTED failed"
    with pytest.raises(RuntimeError):
        gc._write(Path("/tmp/never.json"), {"note": "api_key=abc123"})


def test_repository_outputs_contain_no_credentials():
    pat = re.compile(r"(api_key|apikey|api_token)=[A-Za-z0-9]{8,}|X-OPENFIGI-APIKEY\"?\s*:\s*\"[A-Za-z0-9-]{6,}", re.I)
    for p in list((ROOT / "docs").rglob("*.json")) + list((ROOT / "docs").rglob("*.js")) + list((ROOT / "docs").rglob("*.html")):
        assert not pat.search(p.read_text(errors="ignore")), p
    for k in ("FRED_API_KEY", "OPENFIGI_API_KEY"):
        assert k not in (ROOT / "docs/js/app.js").read_text(encoding="utf-8")


# ------------------------------------------------------------------ website build
@needs_node
def test_frontend_parses_and_wires_new_pages():
    for f in ("docs/js/app.js", "docs/js/analysis.js"):
        subprocess.run([NODE, "--check", str(ROOT / f)], check=True)
    app = (ROOT / "docs/js/app.js").read_text(encoding="utf-8")
    for fn in ("scoreHistory(", "narrativeBlock(", "factorTable(", "overviewSection(", "drawHold(", "srHold(", "score_history.json", "research/global/macro_coverage.json"):
        assert fn in app, fn
    css = (ROOT / "docs/css/app.css").read_text()
    assert ".fig{position:relative;min-height:160px}" in css


def test_long_reconstruction_uses_production_rules_and_labels(tmp_path, monkeypatch):
    from compass import fetchers
    imf, cli, fred, px, fund = mock_all()
    monkeypatch.setattr(fetchers, "fetch_prices", lambda t, period="2y": px[[c for c in t if c in px.columns]])
    monkeypatch.setattr(fetchers, "fetch_oecd_cli", lambda start=None, meta=None: cli)
    monkeypatch.setattr(fetchers, "fetch_fred", lambda start=None, meta=None: {"DTB3": pd.Series(4.0, index=px.index)})
    monkeypatch.setattr(fetchers, "fetch_sector_weights", lambda etfs: mock_sector_weights())
    res = btaudit.long_reconstruction(tmp_path, start_px="2000-01-01")
    bt = json.loads((tmp_path / "backtest_long.json").read_text())
    assert "survivorship" in bt["meta"]["label"] and bt["meta"]["instrument_first_price"]["SPY"] == str(px.index[0].date())
    assert len(bt["runs"]) == 16 and res["first_trade"] == bt["dates"][0]
    assert (tmp_path / "score_history_long.json").exists() and "score_history" not in bt


def test_workflows_map_repository_secrets_to_the_environment():
    upd = (ROOT / ".github/workflows/update.yml").read_text()
    res = (ROOT / ".github/workflows/research.yml").read_text()
    assert re.search(r"FRED_API_KEY:\s*\$\{\{\s*secrets\.FRED_API_KEY\s*\}\}", upd)
    for k in ("FRED_API_KEY", "OPENFIGI_API_KEY"):
        assert re.search(rf"{k}:\s*\$\{{\{{\s*secrets\.{k}\s*\}}\}}", res), k
    assert "python -m compass.globalcollect --out docs/research/global" in res and "git add docs/research" in res
    assert "docs/score_history.json" in upd and "docs/companies" in upd
    for f in list((ROOT / "compass").glob("*.py")) + [ROOT / "build_data.py"]:     # keys only ever read from the environment
        t = f.read_text()
        assert not re.search(r"(api_key|apikey)\s*=\s*[\"'][A-Za-z0-9]{12,}[\"']", t, re.I), f


def test_openfigi_rejected_key_is_counted_not_silent():
    class R:
        status_code = 401

        def json(self):
            return {"error": "Invalid API key."}

    out = gc.openfigi_map([{"ticker": "T", "mic": "XTKS"}], lambda *a, **k: R(), key="bad", pause=0)
    assert out["map"] == {} and out["errors"] == 1 and out["keyed"]
