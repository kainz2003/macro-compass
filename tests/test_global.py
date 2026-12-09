"""Phase 6B Part 4/5: security master, provider adapters, allocation, normalisation, macro regimes, vintages, OOS tests."""
import numpy as np
import pandas as pd
import pytest

from compass import config, globaldata as g, providers as pv, securities as sm


# ------------------------------------------------------------------ identifiers
def test_identifier_check_digits():
    assert sm.isin_valid("US0378331005")            # Apple
    assert sm.isin_valid("GB0002634946")            # BAE Systems
    assert not sm.isin_valid("US0378331006") and not sm.isin_valid("US037833100") and not sm.isin_valid(None)
    assert sm.lei_valid("HWUPKR0MPOU8FGXBT394")     # Apple Inc. LEI
    assert not sm.lei_valid("HWUPKR0MPOU8FGXBT395")
    assert sm.cik_norm("320193") == "0000320193" and sm.cik_norm("x") is None
    assert sm.mic_valid("XNAS") and not sm.mic_valid("NASDAQ")


def _master():
    m = sm.SecurityMaster()
    tsm = m.add_issuer("Taiwan Semiconductor", country="TWN", accounting="Taiwan-IFRS")
    home = m.add_listing(tsm, "2330", "XTAI", "TWD", isin="TW0002330008", start="1994-09-05")
    m.add_listing(tsm, "TSM", "XNYS", "USD", type="adr", adr_ratio=5.0, underlying_listing_id=home.listing_id, start="1997-10-09")
    old = m.add_issuer("OldCo", country="USA", cik=111)
    m.add_listing(old, "ABC", "XNYS", "USD", start="2001-01-02", end="2009-06-30", delisting_reason="bankruptcy")
    new = m.add_issuer("NewCo", country="USA", cik=222)
    m.add_listing(new, "ABC", "XNYS", "USD", start="2015-03-02")
    return m, tsm, old, new


def test_point_in_time_resolution_handles_ticker_reuse_and_delistings():
    m, tsm, old, new = _master()
    assert m.resolve("ABC", "2005-01-03").issuer_id == old.issuer_id
    assert m.resolve("ABC", "2012-01-03") is None                    # gap: nobody carried the ticker
    assert m.resolve("ABC", "2020-01-02").issuer_id == new.issuer_id
    mem05 = {x.ticker for x in m.members("2005-01-03")}
    assert "ABC" in mem05                                            # delisted company is in the historical universe
    assert "ABC" not in {x.ticker for x in m.members("2010-01-04")}
    assert m.history(old.issuer_id)[0]["reason"] == "bankruptcy"


def test_adr_and_home_listing_count_once():
    m, tsm, *_ = _master()
    live = [x for x in m.members("2020-01-02") if x.issuer_id == tsm.issuer_id]
    assert len(live) == 1 and live[0].type == "primary"
    assert len([x for x in m.members("2020-01-02", one_per_issuer=False) if x.issuer_id == tsm.issuer_id]) == 2
    assert m.validate() == []


def test_duplicate_detection_and_validation():
    m, *_ = _master()
    a = m.add_issuer("Dup Holdings Inc", country="GBR")
    b = m.add_issuer("Dup Holdings PLC", country="GBR")
    m.add_listing(a, "DUP", "XLON", "GBP", isin="GB0002634946")
    m.add_listing(b, "DUP2", "XLON", "GBP", isin="GB0002634946")
    m.add_listing(a, "ZZ", "XNYS", "USD", type="adr")
    kinds = {d["kind"] for d in m.duplicates()}
    assert {"isin_on_two_issuers", "possible_duplicate_issuer_name", "adr_without_underlying"} <= kinds
    c = m.add_issuer("Clash", country="USA")
    m.add_listing(c, "ABC", "XNYS", "USD", start="2008-01-02")      # overlaps OldCo's ABC
    assert "overlapping_ticker_use" in {d["kind"] for d in m.duplicates()}
    with pytest.raises(sm.MasterError):
        m.add_listing(c, "X", "XNYS", "USD", isin="US0378331006")
    with pytest.raises(sm.MasterError):
        m.add_listing(c, "X", "NYSE!", "USD")
    with pytest.raises(sm.MasterError):
        m.add_issuer("Bad", lei="HWUPKR0MPOU8FGXBT395")


def test_master_round_trip(tmp_path):
    m, *_ = _master()
    m.save(tmp_path / "m.json")
    m2 = sm.SecurityMaster.load(tmp_path / "m.json")
    assert m2.to_json() == m.to_json()
    seeded = sm.from_current_universe([{"ticker": "AAPL", "name": "Apple"}], {"AAPL": 320193})
    (iss,) = seeded.issuers.values()
    assert iss.cik == "0000320193" and list(seeded.listings.values())[0].start is None


# ------------------------------------------------------------------ providers
def test_registry_requires_keys_from_environment(monkeypatch):
    for k in ("EODHD_API_KEY", "FMP_API_KEY", "WRDS_USERNAME"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(pv.ProviderUnavailable) as e:
        pv.select("prices_delisted")
    assert "EODHD_API_KEY" in str(e.value) and "FMP_API_KEY" in str(e.value)
    assert pv.select("fundamentals_us").name == "sec"
    st = pv.status()
    assert st["fundamentals_global"]["provider"] is None and st["identifiers_lei"]["provider"] == "gleif"
    monkeypatch.setenv("FMP_API_KEY", "dummy")
    assert pv.select("prices_delisted").name == "fmp"
    monkeypatch.setenv("EODHD_API_KEY", "dummy")
    assert pv.select("fundamentals_global").name == "eodhd"


def test_eodhd_adapter_normalises_and_never_fills(monkeypatch):
    monkeypatch.setenv("EODHD_API_KEY", "k")
    calls = []

    class R:
        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d

    def fake(url, params=None, timeout=None, **kw):
        calls.append((url, params))
        if "/eod/" in url:
            return R([{"date": "2024-01-02", "close": 10, "adjusted_close": 9.5}, {"date": "2024-01-03", "close": None, "adjusted_close": None},
                      {"date": "2024-01-04", "close": 11, "adjusted_close": 10.4}])
        if "exchange-symbol-list" in url:
            return R([{"Code": "OLD", "Name": "Old", "Isin": "", "Currency": "USD", "Exchange": "US", "Type": "Common Stock", "Country": "USA"}])
        return None

    monkeypatch.setattr(pv.fetchers, "_get", fake)
    p = pv.REGISTRY["eodhd"]
    df = p.prices("AAPL.US", "2024-01-01")
    assert list(df.index.strftime("%Y-%m-%d")) == ["2024-01-02", "2024-01-04"] and df["adj_close"].iloc[-1] == 10.4
    li = p.listings("US")
    assert li[0]["isin"] is None and calls[-1][1]["delisted"] == 1
    assert calls[0][1]["api_token"] == "k"
    with pytest.raises(pv.ProviderUnavailable):
        p.fundamentals("AAPL.US")                                     # request fails -> explicit error, not {}


def test_provider_documentation_lists_licences():
    md = pv.markdown()
    for n in ("eodhd", "fmp", "crsp", "sec", "yahoo", "gleif"):
        assert f"| {n} |" in md
    assert "written approval" in md


# ------------------------------------------------------------------ allocation, accounting, currency
def test_allocation_planning_and_measured():
    a = g.allocation()
    assert sum(a["counts"].values()) == 1000 and len(a["counts"]) == 30 and "planning" in a["basis"]
    assert {c[0] for c in config.COUNTRIES} <= set(g.ECONOMIES)       # production economies are a subset
    caps = {k: (40.0 if k == "USA" else 1.0) for k in g.ECONOMIES}
    m = g.allocation(caps)
    assert sum(m["counts"].values()) == 1000 and min(m["counts"].values()) >= g.MIN_PER_ECONOMY and m["counts"]["USA"] == 6 + round(820 * 40 / 69)
    part = g.allocation({"USA": 1.0, "JPN": 1.0})
    assert len(part["missing_caps"]) == 28


def test_ifrs_normalisation_flags_instead_of_assuming():
    f, i, log = g.normalise_ifrs({"ebitda": 100.0, "ocf": 80.0, "interest_paid_in_financing": True}, {"debt": 50.0}, "EU IFRS")
    assert f["ebitda"] == 100.0 and f["ocf"] == 80.0 and len(log) == 2       # not adjusted: inputs missing, flagged
    f, i, log = g.normalise_ifrs({"ebitda": 100.0, "lease_depreciation": 8.0, "lease_interest": 2.0, "ocf": 80.0,
                                  "interest_paid_in_financing": True, "interest_paid": 5.0}, {"debt": 50.0, "lease_liabilities": 20.0}, "IFRS")
    assert f["ebitda"] == 90.0 and f["ocf"] == 75.0 and i["debt_ex_leases"] == 30.0
    assert g.normalise_ifrs({"ebitda": 1.0}, {}, "US GAAP") == ({"ebitda": 1.0}, {}, [])


def test_currency_conversion_is_point_in_time():
    fx = {"EUR": pd.Series([1.10, 1.08, 1.12, 1.05], index=pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-29", "2024-04-30"]))}
    assert g.to_usd(100, "EUR", fx, "2024-03-30") == pytest.approx(112.0)    # last rate on/before, not the later 1.05
    assert g.to_usd(100, "EUR", fx, "2024-01-15") is None                     # nothing known yet
    assert g.to_usd(100, "EUR", fx, "2024-04-30", "average", "2024-01-31") == pytest.approx(100 * (1.08 + 1.12 + 1.05) / 3)
    assert g.to_usd(100, "JPY", fx, "2024-03-30") is None and g.to_usd(None, "USD", fx, "2024-03-30") is None


# ------------------------------------------------------------------ macro
def test_catalogue_covers_thirty_economies_and_marks_gaps():
    c = g.catalogue()
    assert len(c) == 30 and sum(r["production"] for r in c) == 20
    sgp = next(r for r in c if r["iso3"] == "SGP")
    assert "not a policy rate" in sgp["inputs"]["monetary"]


def test_known_value_respects_publication_lag():
    s = pd.Series([100.0, 101.0], index=pd.PeriodIndex(["2024-01", "2024-02"], freq="M"))
    assert g.known_value(s, "2024-03-05", 40) is None                         # Jan ends 31 Jan + 40d = 11 Mar
    assert g.known_value(s, "2024-03-12", 40) == (100.0, "2024-01-31")


def test_layered_regime():
    r = g.regime(g.RegimeInputs(cli_level=101, cli_change_3m=0.4, cpi_yoy=4.0, cpi_ref=2.0, policy_change_6m=0.5,
                                real_policy_rate=1.5, curve_2s10s=-0.3, credit_gap=12, drawdown=-0.05))
    assert r["core"].startswith("reflation") and r["cycle_phase"] == "expansion"
    assert r["monetary"] == "tightening (restrictive)" and r["financial"] == "stressed" and r["confidence"] == "high"
    empty = g.regime(g.RegimeInputs())
    assert empty["core"] is None and empty["monetary"] is None and empty["financial"] is None and empty["confidence"] == "low"


def test_regime_asof_uses_only_published_data():
    idx = pd.period_range("2023-01", "2024-06", freq="M")
    cli = pd.Series(np.r_[np.linspace(99, 101, 15), [100.0, 99.0, 98.0]], index=idx)   # turns down only in Apr-Jun 2024
    cpi = pd.Series(3.0, index=idx)
    a = g.regime_asof({"cli": cli, "cpi_yoy": cpi}, "2024-05-01", 2.0)
    b = g.regime_asof({"cli": cli, "cpi_yoy": cpi}, "2024-08-15", 2.0)
    assert a["core"].startswith("reflation") and b["core"].startswith("stagflation")


def test_vintage_store_is_append_only(tmp_path):
    vs = g.VintageStore(tmp_path)
    s1 = pd.Series({"2024-01": 1.0, "2024-02": 2.0})
    assert vs.save("CPI/USA", "2024-03-10", s1)
    assert not vs.save("CPI/USA", "2024-03-10", s1)                           # identical re-save: no-op
    with pytest.raises(ValueError):
        vs.save("CPI/USA", "2024-03-10", pd.Series({"2024-01": 1.1}))
    vs.save("CPI/USA", "2024-04-10", pd.Series({"2024-01": 1.1, "2024-02": 2.0, "2024-03": 3.0}))
    assert vs.as_of("CPI/USA", "2024-03-31")["2024-01"] == 1.0                # revision not visible before it was published
    assert vs.as_of("CPI/USA", "2024-04-30")["2024-01"] == 1.1
    assert vs.as_of("CPI/USA", "2024-03-01") is None and vs.first_vintage("CPI/USA") == "2024-03-10"


def test_oos_lead_test_detects_real_and_fake_signals():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2000-01-31", periods=300, freq="ME")
    x = pd.Series(rng.normal(size=300), index=idx)
    y = pd.Series(np.r_[rng.normal(size=3), 0.8 * x.values[:-3] + 0.5 * rng.normal(size=297)], index=idx)
    good = g.oos_lead_test(x, y, 3, "2010-01-01")
    assert good["status"] == "ok" and good["oos_r2"] > 0.3 and good["verdict"].startswith("adds")
    noise = g.oos_lead_test(pd.Series(rng.normal(size=300), index=idx), y, 3, "2010-01-01")
    assert noise["oos_r2"] < 0.05 and noise["verdict"].startswith("no reliable")
    assert g.oos_lead_test(x[:40], y[:40], 3, "2002-01-01")["status"] == "insufficient"


def test_coverage_report_names_blockers():
    m = sm.from_current_universe([{"ticker": "AAA", "name": "A"}, {"ticker": "BBB", "name": "B"}])
    rep = g.coverage(m, [{"ticker": "AAA", "price": 10.0}, {"ticker": "BBB", "price": None}],
                     {"AAA": {"fundamentals": {"x": 1}, "valuation": {"status": "valued"}}}, pv.status(), "2026-12-08")
    us = next(r for r in rep["economies"] if r["iso3"] == "USA")
    assert (us["members"], us["fundamentals"], us["prices"], us["valued"]) == (2, 1, 1, 1)
    jp = next(r for r in rep["economies"] if r["iso3"] == "JPN")
    assert jp["members"] == 0 and "EODHD_API_KEY" in jp["blocker"]
    assert rep["totals"]["target"] == 1000
