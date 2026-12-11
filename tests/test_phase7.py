"""Phase 7: central Yahoo client (cache, pacing, retries, missing values), market data (prices, quotes, dividends,
splits, valuation metrics, profiles, history preservation), economic calendar (time zones, surprises, post-release
updates, relevance inputs), 30-economy dashboard, workflows and privacy configuration. External providers are mocked."""
import json
import shutil
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from compass import calendar_events as ce, economies, globaldata as gd, market, yahoo

ROOT = Path(__file__).parent.parent


class Clock:
    def __init__(self):
        self.t, self.slept = 0.0, []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def frame(symbols, days=300, split_on=None, div_on=None, missing_for=()):
    idx = pd.bdate_range("2025-01-02", periods=days)
    cols = {}
    for s in symbols:
        base = 100 + np.arange(days) * 0.1
        close = pd.Series(base, index=idx)
        if s in missing_for:
            close.iloc[-3:] = np.nan
        cols.update({(s, "Open"): close, (s, "High"): close + 1, (s, "Low"): close - 1, (s, "Close"): close, (s, "Adj Close"): close * 0.99,
                     (s, "Volume"): pd.Series(1e6, index=idx), (s, "Dividends"): pd.Series(0.0, index=idx), (s, "Stock Splits"): pd.Series(0.0, index=idx)})
        if div_on:
            cols[(s, "Dividends")].iloc[div_on] = 0.5
        if split_on:
            cols[(s, "Stock Splits")].iloc[split_on] = 4.0
    return pd.DataFrame(cols)


@pytest.fixture
def client(tmp_path):
    clk = Clock()
    calls = {"download": 0}

    def dl(syms, **k):
        calls["download"] += 1
        return frame(syms, split_on=200, div_on=250, missing_for=("BAD",))
    c = yahoo.YahooClient(cache_dir=tmp_path / "cache", min_interval=0.5, download=dl, clock=clk, sleep=clk.sleep)
    c.calls, c.clk = calls, clk
    return c


# ---------------------------------------------------------------- Yahoo client
def test_cache_pacing_and_retries(tmp_path):
    clk = Clock()
    n = {"x": 0}

    def flaky():
        n["x"] += 1
        if n["x"] < 3:
            raise ConnectionError("rate limited")
        return {"v": 1}
    c = yahoo.YahooClient(cache_dir=tmp_path, min_interval=1.0, tries=3, clock=clk, sleep=clk.sleep)
    r = c.cached("quote", "X", flaky)
    assert r["ok"] and r["data"] == {"v": 1} and c.stats["retries"] == 2 and r["source"].startswith("Yahoo")
    assert c.cached("quote", "X", flaky)["cached"] is True and n["x"] == 3            # second call served from cache
    assert c.stats["cache_hits"] == 1
    t0 = clk.t
    c.cached("quote", "Y", lambda: 1)
    c.cached("quote", "Z", lambda: 2)
    assert clk.t - t0 >= 1.0                                                           # requests at least min_interval apart


def test_failure_keeps_stale_good_value(tmp_path):
    clk = Clock()
    c = yahoo.YahooClient(cache_dir=tmp_path, tries=2, clock=clk, sleep=clk.sleep)
    c.cached("quote", "K", lambda: {"v": 7}, ttl=0)
    r = c.cached("quote", "K", lambda: (_ for _ in ()).throw(TimeoutError("down")), ttl=0)
    assert r["ok"] and r["stale"] and r["data"] == {"v": 7} and "TimeoutError" in r["error"]
    r2 = c.cached("quote", "NEW", lambda: (_ for _ in ()).throw(TimeoutError("down")))
    assert r2["ok"] is False and r2["data"] is None


def test_history_parses_bars_dividends_splits_and_missing(client):
    h = client.history(["AAA", "BAD"])
    a = h["AAA"]
    assert a["ok"] and len(a["bars"]) == 300 and a["dividends"][0][1] == 0.5 and a["splits"][0][1] == 4.0
    assert len(h["BAD"]["bars"]) == 297                                                # NaN closes dropped, never 0
    assert all(b[4] is not None and b[4] > 0 for b in h["BAD"]["bars"])
    client.history(["AAA", "BAD"])
    assert client.calls["download"] == 1                                               # identical request cached


def test_num_and_news_normalisation():
    assert yahoo.num(float("nan")) is None and yahoo.num("x") is None and yahoo.num(0) == 0.0
    n = yahoo.normalise_news({"id": "1", "content": {"title": "T", "pubDate": "2026-12-10T10:00:00Z", "provider": {"displayName": "Reuters"},
                                                     "canonicalUrl": {"url": "https://x"}}}, "AAPL")
    assert (n["title"], n["publisher"], n["url"], n["symbol"]) == ("T", "Reuters", "https://x", "AAPL")
    old = yahoo.normalise_news({"uuid": "2", "title": "Old", "publisher": "AP", "link": "https://y", "providerPublishTime": 1765360800})
    assert old["published"].startswith("2025-12-10") and old["publisher"] == "AP"


class FakeTicker:
    def __init__(self, s):
        self.s = s
        self.options = ("2026-12-19",)
        self.recommendations_summary = pd.DataFrame({"period": ["0m"], "strongBuy": [10], "buy": [5]})
        self.analyst_price_targets = {"mean": 250.0}
        self.earnings_dates = pd.DataFrame({"EPS Estimate": [1.2], "Reported EPS": [np.nan]}, index=pd.to_datetime(["2027-01-28"]))
        self.institutional_holders = pd.DataFrame({"Holder": ["Vanguard"], "pctHeld": [0.08]})
        self.income_stmt = pd.DataFrame({pd.Timestamp("2025-12-31"): {"Total Revenue": 400.0}})

    def get_info(self):
        return {"longName": "Fake Inc", "quoteType": "EQUITY", "currency": "USD", "marketCap": 1000.0, "totalDebt": 100.0, "totalCash": 50.0,
                "trailingEps": 5.0, "forwardEps": 6.0, "totalRevenue": 400.0, "ebitda": 105.0, "freeCashflow": 50.0, "netIncomeToCommon": 40.0,
                "earningsGrowth": 0.1, "priceToBook": 3.0, "notKept": "x"}

    def option_chain(self, e):
        class C:
            calls = pd.DataFrame({"strike": [100.0], "impliedVolatility": [0.3], "openInterest": [10], "bid": [1.0], "ask": [1.1]})
            puts = pd.DataFrame({"strike": [90.0], "impliedVolatility": [0.35], "openInterest": [5], "bid": [0.5], "ask": [0.6]})
        return C()

    def get_news(self, count=20):
        return [{"id": "n1", "content": {"title": "Fake beats", "pubDate": "2026-12-09T12:00:00Z", "provider": {"displayName": "Wire"},
                                         "canonicalUrl": {"url": "https://n/1"}}}]


def test_profile_bundle_parts_are_independent(tmp_path):
    clk = Clock()
    c = yahoo.YahooClient(cache_dir=tmp_path, ticker_factory=FakeTicker, clock=clk, sleep=clk.sleep, tries=1)
    p = c.profile("FAKE")["parts"]
    assert p["info"]["data"]["longName"] == "Fake Inc" and "notKept" not in p["info"]["data"]
    assert p["options"]["data"]["calls"][0]["strike"] == 100.0 and p["options"]["data"]["nearest"] == "2026-12-19"
    assert p["holders"]["data"]["institutional_holders"][0]["Holder"] == "Vanguard"
    assert p["news"]["data"][0]["title"] == "Fake beats"
    assert p["analyst"]["ok"] and p["earnings"]["data"]["earnings_dates"][0]["Reported EPS"] is None   # not yet reported: None
    assert "fund" not in p                                                              # equities get no fund block


# ---------------------------------------------------------------- market data
def test_valuation_metrics_definitions():
    info = FakeTicker("X").get_info()
    v = market.valuation_metrics(info, 100.0, [["2026-06-01", 1.0], ["2026-09-01", 1.0]])
    assert v["enterprise_value"] == 1050.0 and v["pe_trailing"] == 20.0 and v["pe_forward"] == pytest.approx(100 / 6)
    assert v["ev_to_ebitda"] == 10.0 and v["price_to_sales"] == 2.5 and v["fcf_yield"] == 0.05 and v["earnings_yield"] == 0.05
    assert v["peg"] == 2.0 and v["dividend_yield"] == pytest.approx(0.02)
    neg = market.valuation_metrics({**info, "trailingEps": -1.0, "ebitda": -5.0}, 100.0, None)
    assert neg["pe_trailing"] is None and neg["ev_to_ebitda"] is None and neg["dividend_yield"] is None   # undefined, not 0 or negative


def test_returns_and_currency_labels():
    bars = [[f"2025-12-{d:02d}", None, None, None, 100.0, 100.0, 1] for d in range(1, 31)] + [["2026-01-02", None, None, None, 110.0, 111.0, 1]]
    r = market.returns(bars)
    assert r["1d"] == pytest.approx(0.1) and r["ytd"] == pytest.approx(0.1) and "1y" not in r
    assert market.quote_currency("BP.L") == "GBp" and market.quote_currency("SHOP.TO") == "CAD" and market.quote_currency("EURUSD=X") == "USD"


def test_build_writes_prices_quotes_dashboard_and_never_shrinks_history(tmp_path, client):
    docs = tmp_path / "docs"
    docs.mkdir()
    meta = market.build(docs, None, ["AAA"], "quotes", client=client)
    assert meta["quotes"] > 30 and (docs / "market/prices/AAA.json").exists()
    q = json.loads((docs / "market/quotes.json").read_text())["quotes"]["AAA"]
    assert q["price_type"].startswith("end-of-day") and q["change"] == pytest.approx(0.1) and q["returns"]["1m"] > 0
    dash = json.loads((docs / "market/dashboard.json").read_text())
    assert len(dash["countries"]) == 30 and len({c["iso3"] for c in dash["countries"]}) == 30
    assert all("proxy" in b for b in dash["benchmarks"])                              # proxies are labelled
    before = (docs / "market/prices/AAA.json").read_text()
    short = {"ok": True, "retrieved_at": "t", "fields": [], "bars": json.loads(before)["bars"][-10:], "dividends": [], "splits": []}
    assert market.store_prices(docs, "AAA", short) == "kept"                          # truncated download: history kept
    assert market.store_prices(docs, "AAA", {"ok": False, "retrieved_at": "t", "bars": [], "dividends": [], "splits": []}) == "kept"
    assert (docs / "market/prices/AAA.json").read_text() == before


def test_profiles_and_news(tmp_path):
    clk = Clock()
    c = yahoo.YahooClient(cache_dir=tmp_path / "c", ticker_factory=FakeTicker, clock=clk, sleep=clk.sleep, tries=1)
    docs = tmp_path / "docs"
    (docs / "market/prices").mkdir(parents=True)
    (docs / "market/prices/FAKE.json").write_text(json.dumps({"bars": [["2026-12-09", 1, 1, 1, 100.0, 100.0, 1]], "dividends": [], "splits": []}))
    r = market.build_profiles(docs, ["FAKE"], c, 5, date(2026, 12, 10))
    assert r["written"] == 1
    p = json.loads((docs / "market/profiles/FAKE.json").read_text())
    assert p["valuation"]["pe_trailing"] == 20.0 and p["parts_status"]["info"]["ok"] and p["source"].startswith("Yahoo")
    assert market.build_news(docs) == 1


# ---------------------------------------------------------------- calendar
ROWS = [{"Event": "CPI YoY", "Region": "US", "Event Time": "2026-12-11T13:30:00", "For": "Nov", "Actual": None, "Expected": "2.9%", "Last": "3.0%"},
        {"Event": "BoJ Interest Rate Decision", "Region": "JP", "Event Time": "2026-12-18T03:00:00Z", "For": None, "Actual": None, "Expected": 0.75, "Last": 0.5},
        {"Event": "Unemployment Rate", "Region": "DE", "Event Time": "2026-12-01T09:00:00", "For": "Nov", "Actual": "6.4%", "Expected": "6.2%", "Last": "6.3%"},
        {"Event": "Something", "Region": "ZZ", "Event Time": "2026-12-01T09:00:00"}]


class FakeCal:
    def __init__(self, rows):
        self.rows = rows

    def economic_events(self, start, end, limit=250):
        return {"ok": True, "data": self.rows, "retrieved_at": "2026-12-10T12:00:00Z"} if self.rows is not None else {"ok": False, "error": "down"}


def test_calendar_merge_timezones_surprise_and_post_release(tmp_path):
    docs = tmp_path / "docs"
    (docs / "history").mkdir(parents=True)
    r = ce.update(docs, client=FakeCal(ROWS), today=date(2026, 12, 10))
    assert r["fetch_ok"] and r["new_events"] == 3                                     # unknown region ignored
    cal = json.loads((docs / "calendar.json").read_text())["events"]
    cpi = next(e for e in cal if e["event"] == "CPI YoY")
    assert cpi["local_time"] == "2026-12-11 08:30 EST" and cpi["importance"] == 3 and cpi["facts"]["consensus"] == 2.9
    de = next(e for e in cal if e["iso3"] == "DEU")
    assert de["assessment"]["vs_consensus"] == "miss" and de["assessment"]["direction"] == "deteriorated"   # higher unemployment
    assert de["local_time"].endswith("CET") and de["assessment"]["surprise"] == pytest.approx(0.2)
    rows2 = [dict(ROWS[0], Actual="3.1%")] + ROWS[1:]
    r2 = ce.update(docs, client=FakeCal(rows2), today=date(2026, 12, 11))
    assert r2["new_releases"] == 1
    cpi = next(e for e in json.loads((docs / "calendar.json").read_text())["events"] if e["event"] == "CPI YoY")
    assert cpi["assessment"]["vs_consensus"] == "above consensus" and cpi["assessment"]["direction"] == "higher"
    assert "hawkish" in cpi["interpretation"] and cpi["affected_sectors"] == ["*"]
    store = json.loads((docs / "history/econ_events.json").read_text())
    e = next(v for v in store["events"].values() if v["event"] == "CPI YoY")
    assert [x[1] for x in e["facts"]["actual"]] == [3.1] and e["facts"]["consensus"][0][1] == 2.9 and e["released_first_seen"]


def test_calendar_outage_keeps_store(tmp_path):
    docs = tmp_path / "docs"
    (docs / "history").mkdir(parents=True)
    ce.update(docs, client=FakeCal(ROWS), today=date(2026, 12, 10))
    before = (docs / "history/econ_events.json").read_text()
    r = ce.update(docs, client=FakeCal(None), today=date(2026, 12, 10))
    assert r["fetch_ok"] is False and (docs / "history/econ_events.json").read_text() == before


def test_parse_number_and_classify():
    assert ce.parse_number("-1.5K") == -1500 and ce.parse_number("3.2%") == 3.2 and ce.parse_number("n/a") is None and ce.parse_number(None) is None
    assert ce.classify("Fed Interest Rate Decision")[0] == "central bank" and ce.classify("Core CPI MoM")[0] == "core inflation"
    assert ce.classify("Initial Jobless Claims")[1] == -1


# ---------------------------------------------------------------- 30 economies
def test_economies_dashboard_all_30_no_duplicates(tmp_path):
    docs = tmp_path / "docs"
    shutil.copytree(ROOT / "docs/research", docs / "research")
    shutil.copy(ROOT / "docs/data.json", docs / "data.json")
    r = economies.build(docs, date(2026, 12, 10))
    d = json.loads((docs / "economies.json").read_text())
    isos = [e["iso3"] for e in d["economies"]]
    assert r["economies"] == 30 and len(set(isos)) == 30 and set(isos) == set(gd.ECONOMIES)
    usa = next(e for e in d["economies"] if e["iso3"] == "USA")
    assert usa["production_model"]["scored"] and usa["gdp_growth"]["source"].startswith("IMF") and usa["gdp_growth"]["status"]
    swe = next(e for e in d["economies"] if e["iso3"] == "SWE")
    assert swe["production_model"]["scored"] is False and swe["production_model"]["note"]      # labelled, not invented
    assert "pmi" in swe["unavailable"] and swe["latest_observation"]
    assert all(e["equity"] is None for e in d["economies"])                            # no market file yet -> None, not 0


# ---------------------------------------------------------------- workflows / privacy
def test_workflows_share_lock_and_guard_privacy():
    wfs = {p.stem: yaml.safe_load(p.read_text()) for p in (ROOT / ".github/workflows").glob("*.yml")}
    for name in ("update", "earnings", "market", "research"):
        assert wfs[name]["concurrency"]["group"] == "update-data", name
    m = wfs["market"]
    assert m[True]["schedule"] and "workflow_dispatch" in m[True]
    assert m["jobs"]["market"]["timeout-minutes"] <= 45
    runs = "\n".join(s.get("run", "") for s in m["jobs"]["market"]["steps"])
    assert "compass.privacy" in runs and "secrets." not in runs
    d = wfs["deploy"]
    assert d["concurrency"]["group"] == "deploy" and "workflow_run" in d[True]
    druns = "\n".join(s.get("run", "") for s in d["jobs"]["deploy"]["steps"])
    assert "compass.privacy" in druns and "pages deploy" in druns


def test_privacy_guard(monkeypatch):
    from compass import privacy
    assert privacy.check(pages_status=404)["private"] is True
    r = privacy.check(pages_status=200)
    assert r["private"] is False and "GitHub Pages" in r["reason"]
    assert privacy.check(pages_status=None)["private"] is False                        # unknown is treated as not private


# ---------------------------------------------------------------- Phase 7 completion: intraday, distributions, news, earnings calendar
class FakeCalendars:
    def get_earnings_calendar(self, start=None, end=None, limit=250):
        return pd.DataFrame({"Symbol": ["AAA", "ZZZZ"], "Company": ["Triple A", "Not in universe"], "Event Start Date": [pd.Timestamp("2026-12-15T21:00:00")] * 2,
                             "Timing": ["AMC", "BMO"], "EPS Estimate": [1.1, 2.0], "Reported EPS": [np.nan, np.nan], "Marketcap": [5e9, 1e9]})

    def get_economic_events_calendar(self, start=None, end=None, limit=250):
        return pd.DataFrame()


def test_dividend_growth_and_market_state():
    from datetime import datetime, timezone
    divs = [[f"{y}-0{q}-15", 0.5 * (1.1 ** (y - 2019))] for y in range(2019, 2027) for q in (3, 6, 9)]
    g = market.dividend_growth(divs, date(2026, 12, 10))
    assert g["growth_1y"] == pytest.approx(0.1) and g["cagr_5y"] == pytest.approx(0.1) and g["annual"][-1][0] == 2025   # 2026 incomplete: excluded
    assert market.dividend_growth([], date(2026, 12, 10))["growth_1y"] is None
    now = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)
    assert market.market_state("2026-12-10T14:45:00Z", now) == "trading (delayed)" and market.market_state("2026-12-09T20:55:00Z", now) == "closed"


def test_intraday_and_capital_gains(tmp_path):
    clk = Clock()

    def dl(syms, **k):
        if k.get("interval") == "5m":
            idx = pd.date_range("2026-12-10 14:30", periods=6, freq="5min", tz="UTC")
            return pd.DataFrame({(s, "Close"): pd.Series([10.0, 10.1, 10.2, 10.3, np.nan, np.nan], index=idx) for s in syms})
        f = frame(syms, days=30)
        for s in syms:
            f[(s, "Capital Gains")] = 0.0
            f.loc[f.index[10], (s, "Capital Gains")] = 0.75
        return f
    c = yahoo.YahooClient(cache_dir=tmp_path / "c", download=dl, clock=clk, sleep=clk.sleep)
    it = c.intraday(["SPY"])
    assert it["SPY"] == {"last": 10.3, "time_utc": "2026-12-10T14:45:00Z"}                    # NaN tail ignored
    h = c.history(["VTI"])
    assert h["VTI"]["capital_gains"][0][1] == 0.75
    docs = tmp_path / "docs"
    market.build(docs, None, ["SPY", "VTI"], "quotes", client=c)
    q = json.loads((docs / "market/quotes.json").read_text())["quotes"]["SPY"]
    assert q["intraday_last"] == 10.3 and "delayed" in q["intraday_type"] and q["market_state"] in ("closed", "trading (delayed)")
    assert json.loads((docs / "market/prices/VTI.json").read_text())["capital_gains"] == [[h["VTI"]["capital_gains"][0][0], 0.75]]


def test_news_tagging_market_news_and_earnings_calendar(tmp_path):
    clk = Clock()
    c = yahoo.YahooClient(cache_dir=tmp_path / "c", ticker_factory=FakeTicker, calendars=FakeCalendars, clock=clk, sleep=clk.sleep, tries=1)
    docs = tmp_path / "docs"
    (docs / "market/profiles").mkdir(parents=True)
    (docs / "market/profiles/AAA.json").write_text(json.dumps({"info": {"sector": "Technology", "country": "Japan"},
                                                               "news": [{"id": "c1", "title": "Company story", "published": "2026-12-09T10:00:00Z", "url": "u1"}]}))
    n = market.build_news(docs, c)
    items = json.loads((docs / "market/news.json").read_text())["items"]
    co = next(i for i in items if i["id"] == "c1")
    assert (co["sector"], co["economy"], co["kind"]) == ("Technology", "JPN", "company")
    assert any(i["kind"] == "market" for i in items) and n == len(items)
    k = market.build_earnings_calendar(docs, c, {"companies": [{"ticker": "AAA", "yahoo": "AAA"}]}, date(2026, 12, 10))
    e = json.loads((docs / "market/earnings_calendar.json").read_text())["items"]
    assert k == 1 and e[0]["symbol"] == "AAA" and e[0]["eps_estimate"] == 1.1 and e[0]["eps_actual"] is None    # universe filter; NaN -> None
