"""Events & Earnings pipeline: provider retries and failures, append-only stores, SEC vs Yahoo, TTM, valuation
snapshots on verified statements only, licence-safe website data, and the workflow's configuration."""
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from compass import config, earnings as er, fetchers, financials

ROOT = Path(__file__).parent.parent
TODAY = date(2026, 12, 10)


# ---------------------------------------------------------------- fakes
class FakeTicker:
    """Mimics the yfinance.Ticker attributes the adapter reads."""
    def __init__(self, sym, rev=100.0, eps_actual=1.2, fail_times=0, calls=None):
        self.sym, self._rev, self._eps = sym, rev, eps_actual
        if calls is not None:
            calls[sym] = calls.get(sym, 0) + 1
            if calls[sym] <= fail_times:
                raise ConnectionError("simulated Yahoo outage")
        q = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31"])
        a = pd.to_datetime(["2025-12-31", "2024-12-31", "2023-12-31"])
        self.quarterly_income_stmt = pd.DataFrame({d: {"Total Revenue": rev, "Net Income": rev / 10, "Diluted EPS": np.nan} for d in q})
        self.quarterly_balance_sheet = pd.DataFrame({d: {"Total Assets": 1000.0, "Stockholders Equity": 400.0} for d in q})
        self.quarterly_cashflow = pd.DataFrame({d: {"Operating Cash Flow": rev / 5} for d in q})
        self.income_stmt = pd.DataFrame({d: {"Total Revenue": 400.0, "Net Income": 40.0} for d in a})
        self.balance_sheet = pd.DataFrame()
        self.cashflow = pd.DataFrame()
        self.calendar = {"Earnings Date": [date(2026, 12, 18)], "Earnings Average": 1.3, "Revenue Average": 110.0}

    def get_earnings_dates(self, limit=8):
        idx = pd.to_datetime(["2026-12-18", "2026-12-08", "2026-09-08"]).tz_localize("America/New_York")
        return pd.DataFrame({"EPS Estimate": [1.3, 1.1, 1.0], "Reported EPS": [np.nan, self._eps, 1.05],
                             "Surprise(%)": [np.nan, 9.09, 5.0]}, index=idx)


def companyfacts(years=4, rev=400.0, last_q_filed="2026-11-01"):
    def flows(tag, v):
        rows = [{"start": f"{2022 + i}-01-01", "end": f"{2022 + i}-12-31", "val": v, "form": "10-K", "filed": f"{2023 + i}-02-15",
                 "accn": f"A{i}"} for i in range(years)]
        rows += [{"start": "2026-01-01", "end": "2026-09-30", "val": v * 0.8, "form": "10-Q", "filed": last_q_filed, "accn": "Q3"},
                 {"start": "2025-01-01", "end": "2025-09-30", "val": v * 0.75, "form": "10-Q", "filed": last_q_filed, "accn": "Q3"}]
        return {"units": {"USD": rows}}

    def inst(tag, v):
        ends = ["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]
        filed = ["2026-02-15", "2026-05-01", "2026-08-01", last_q_filed]
        return {"units": {"USD": [{"end": e, "val": v, "form": "10-Q", "filed": f, "accn": e} for e, f in zip(ends, filed)]}}
    g = {"Revenues": flows("Revenues", rev), "NetIncomeLoss": flows("NetIncomeLoss", rev / 10),
         "NetCashProvidedByUsedInOperatingActivities": flows("ocf", rev / 5),
         "Assets": inst("Assets", 1000.0), "Liabilities": inst("Liabilities", 600.0), "StockholdersEquity": inst("StockholdersEquity", 400.0)}
    return {"facts": {"us-gaap": g}}


def sec_fetch_factory(docs: dict, failed=()):
    def f(tickers):
        out = {}
        for t in tickers:
            if t in failed:
                out[t] = {"status": "fetch_failed", "eligible": False, "reason": "simulated"}
            elif t in docs:
                out[t] = {"cik": 1, "retrieved_at": "2026-12-10T22:45:00Z", "status": "ok",
                          "financials": financials.extract(docs[t], TODAY)}
            else:
                out[t] = {"status": "no_cik", "eligible": False}
        return out
    return f


def yahoo_factory(**kw):
    fail = kw.pop("fail", ())

    def f(symbols):
        out = fetchers.fetch_earnings_yf([s for s in symbols if s not in fail], ticker=lambda s: FakeTicker(s, **kw), pause=0, sleep=lambda *_: None)
        out |= {s: {"status": "fetch_failed", "reason": "simulated"} for s in symbols if s in fail}
        return out
    return f


UNIVERSE = {"companies": [
    {"issuer_id": "1", "ticker": "AAPL", "yahoo": "AAPL", "mic": "XNAS", "index_country": "USA", "sec_filer": True, "name": "APPLE"},
    {"issuer_id": "2", "ticker": "ZZZ", "yahoo": "ZZZ", "mic": "XNYS", "index_country": "USA", "sec_filer": True, "name": "ZED CORP"},
    {"issuer_id": "3", "ticker": "SAP", "yahoo": "SAP.DE", "mic": "XETR", "index_country": "DEU", "name": "SAP"},
    {"issuer_id": "4", "ticker": "7203", "yahoo": "7203.T", "mic": "XTKS", "index_country": "JPN", "name": "TOYOTA MOTOR CORP"}]}
DATA = {"stocks": [{"ticker": "AAPL", "name": "Apple", "val_conf": "medium"}]}


@pytest.fixture
def env(tmp_path):
    docs, priv = tmp_path / "docs", tmp_path / "private"
    (docs / "history").mkdir(parents=True)
    (docs / "companies").mkdir()
    return docs, priv


def run_collect(env, mode="sample", limit=4, tickers=(), yahoo=None, sec=None):
    docs, priv = env
    return er.collect(UNIVERSE, DATA, docs, priv, mode, limit, list(tickers), TODAY,
                      yahoo_fetch=yahoo or yahoo_factory(), sec_fetch=sec or sec_fetch_factory({"AAPL": companyfacts(), "ZZZ": companyfacts(rev=200.0)}))


# ---------------------------------------------------------------- provider adapter
def test_adapter_maps_statements_and_never_zero_fills():
    r = fetchers.fetch_earnings_yf(["AAPL"], ticker=lambda s: FakeTicker(s), pause=0, sleep=lambda *_: None)["AAPL"]
    assert r["status"] == "ok" and "Yahoo" in r["source"] and r["retrieved_at"]
    q = r["statements"]["quarterly"]
    assert q["revenue"]["2026-09-30"] == 100.0 and "eps_diluted" not in q          # all-NaN row is absent, not 0
    assert r["calendar"]["next_earnings"] == ["2026-12-18"]
    assert r["earnings_history"][0]["eps_actual"] is None                           # not yet reported: None, not 0


def test_adapter_retries_then_fails_soft():
    calls = {}
    ok = fetchers.fetch_earnings_yf(["A"], ticker=lambda s: FakeTicker(s, fail_times=2, calls=calls), tries=3, pause=0, sleep=lambda *_: None)
    assert ok["A"]["status"] == "ok" and calls["A"] == 3
    calls = {}
    bad = fetchers.fetch_earnings_yf(["B"], ticker=lambda s: FakeTicker(s, fail_times=9, calls=calls), tries=3, pause=0, sleep=lambda *_: None)
    assert bad["B"] == {"status": "fetch_failed", "reason": "simulated Yahoo outage"} and calls["B"] == 3


# ---------------------------------------------------------------- collect
def test_collect_sample_us_and_international(env):
    docs, priv = env
    rep = run_collect(env)
    assert rep["scope"] == 4 and rep["yahoo"] == {"ok": 4} and rep["sec"] == {"ok": 2}
    assert {x["ticker"] for x in rep["new_yahoo_reports"]} == {"AAPL", "ZZZ", "SAP", "7203"}
    assert rep["production_new_filings"] == ["AAPL"] and rep["rebuild"] is True
    uarch = json.loads((docs / "history/fundamentals_universe.json").read_text())
    assert set(uarch["companies"]) == {"ZZZ"}                                      # production history stays with the build
    y = json.loads((priv / "yahoo.json").read_text())
    assert y["symbols"]["SAP.DE"]["reconciliation"]["status"] == "no official source"   # Yahoo-only: never "verified"
    assert y["symbols"]["AAPL"]["reconciliation"]["status"] == "reconciled"             # 400 vs 400 for FY2025
    assert y["symbols"]["7203.T"]["ttm_yahoo"]["revenue"]["value"] == 400.0              # four consecutive quarters
    snaps = json.loads((docs / "history/earnings_snapshots.json").read_text())["companies"]
    assert snaps["AAPL"][0]["source"].startswith("SEC") and snaps["AAPL"][0]["latest_filed"] == "2026-11-01"
    assert not list(docs.rglob("*yahoo*"))                                         # nothing Yahoo under the published folder


def test_yahoo_mismatch_is_flagged(env):
    docs, priv = env
    run_collect(env, sec=sec_fetch_factory({"AAPL": companyfacts(rev=300.0), "ZZZ": companyfacts()}))
    y = json.loads((priv / "yahoo.json").read_text())
    assert y["symbols"]["AAPL"]["reconciliation"]["status"] == "mismatch"


def test_history_is_append_only_and_restatements_are_added(env):
    docs, priv = env
    run_collect(env)
    run_collect(env, yahoo=yahoo_factory(rev=105.0), sec=sec_fetch_factory({"AAPL": companyfacts(last_q_filed="2026-12-05"), "ZZZ": companyfacts(rev=200.0)}))
    y = json.loads((priv / "yahoo.json").read_text())
    s = y["symbols"]["AAPL"]["statements"]["quarterly"]["revenue"]["2026-09-30"]
    assert [v for _, v in s] == [100.0, 105.0]                                     # original kept, revision appended
    snaps = json.loads((docs / "history/earnings_snapshots.json").read_text())["companies"]["AAPL"]
    assert [x["latest_filed"] for x in snaps] == ["2026-11-01", "2026-12-05"]
    before = (docs / "history/earnings_snapshots.json").read_text()
    rep = run_collect(env, yahoo=yahoo_factory(rev=105.0), sec=sec_fetch_factory({"AAPL": companyfacts(last_q_filed="2026-12-05"), "ZZZ": companyfacts(rev=200.0)}))
    assert rep["new_official_filings"] == [] and rep["rebuild"] is False
    assert (docs / "history/earnings_snapshots.json").read_text() == before        # unchanged content: file not rewritten


def test_provider_failure_does_not_touch_stored_data(env):
    docs, priv = env
    run_collect(env)
    y0 = json.loads((priv / "yahoo.json").read_text())["symbols"]["SAP.DE"]
    s0 = (docs / "history/earnings_snapshots.json").read_text()
    rep = run_collect(env, yahoo=yahoo_factory(fail=("SAP.DE", "AAPL", "ZZZ", "7203.T")), sec=sec_fetch_factory({}, failed=("AAPL", "ZZZ")))
    assert rep["yahoo"] == {"fetch_failed": 4} and len(rep["failures"]) == 6
    y1 = json.loads((priv / "yahoo.json").read_text())["symbols"]["SAP.DE"]
    assert {k: v for k, v in y1.items() if k != "reconciliation"} == {k: v for k, v in y0.items() if k != "reconciliation"}
    assert (docs / "history/earnings_snapshots.json").read_text() == s0


def test_corrupt_store_stops_the_run_untouched(env):
    docs, priv = env
    p = docs / "history/earnings_snapshots.json"
    p.write_text("{broken", encoding="utf-8")
    with pytest.raises(er.StoreError):
        run_collect(env)
    assert p.read_text() == "{broken" and not (priv / "yahoo.json").exists()


def test_due_scope_prioritises_upcoming_and_is_capped(env):
    store = {"symbols": {"AAPL": {"calendar": [["t", "2026-12-12"]], "last_checked": "2026-12-09"},
                         "ZZZ": {"calendar": [["t", "2027-02-01"]], "last_checked": "2026-12-09"},
                         "SAP.DE": {"calendar": [], "last_checked": "2026-11-30"}}}
    sel = [c["ticker"] for c in er.select_scope(UNIVERSE, {"AAPL"}, "due", 10, [], store, TODAY)]
    assert sel == ["AAPL", "7203", "SAP"]                    # upcoming, never checked, stale; ZZZ checked yesterday is skipped
    assert len(er.select_scope(UNIVERSE, set(), "due", 2, [], store, TODAY)) == 2
    assert [c["ticker"] for c in er.select_scope(UNIVERSE, set(), "tickers", 0, ["7203.T", "zzz"], store, TODAY)] == ["ZZZ", "7203"]


# ---------------------------------------------------------------- finalize
def _prod_files(docs, val=150.0, status="valued", history=True):
    (docs / "companies/index.json").write_text(json.dumps({"companies": {"AAPL": {"val_status": status, "value_per_share": val,
                                                                                    "upside": 0.1, "method": "dcf_fcff"}}}))
    if history:
        f = financials.extract(companyfacts(), TODAY)
        (docs / "history/fundamentals.json").write_text(json.dumps({"companies": {"AAPL": {"currency": "USD", "history": f["history"]}}}))


def test_valuation_snapshots_need_verified_statements_and_never_overwrite(env):
    docs, priv = env
    run_collect(env)
    _prod_files(docs, history=False)
    r = er.finalize(UNIVERSE, DATA, docs, priv, TODAY)
    assert r["valuations_appended"] == 0 and r["valuations_skipped"] == 1          # no verified statements: no snapshot
    _prod_files(docs)
    er.finalize(UNIVERSE, DATA, docs, priv, TODAY)
    _prod_files(docs, val=999.0)
    er.finalize(UNIVERSE, DATA, docs, priv, TODAY)                                 # same day: first snapshot stands
    v = json.loads((docs / "history/valuations.json").read_text())["companies"]["AAPL"]
    assert [x["value_per_share"] for x in v] == [150.0]
    _prod_files(docs, val=165.0)
    er.finalize(UNIVERSE, DATA, docs, priv, date(2026, 12, 11))
    v = json.loads((docs / "history/valuations.json").read_text())["companies"]["AAPL"]
    assert [x["value_per_share"] for x in v] == [150.0, 165.0]
    ev = json.loads((docs / "events.json").read_text())
    assert ev["valuation_changes"][0]["change"] == pytest.approx(0.1)
    _prod_files(docs, val=None, status="insufficient_data")
    er.finalize(UNIVERSE, DATA, docs, priv, date(2026, 12, 12))
    assert len(json.loads((docs / "history/valuations.json").read_text())["companies"]["AAPL"]) == 2   # invalid: not recorded


def test_events_file_withholds_yahoo_and_contains_no_secrets(env, monkeypatch):
    docs, priv = env
    monkeypatch.setenv("SEC_USER_AGENT", "Secret Person secret@example.com")
    monkeypatch.setitem(config.EARNINGS, "publish_yahoo_fields", False)     # the withholding mechanism for a public deployment
    run_collect(env, sec=sec_fetch_factory({"AAPL": companyfacts(last_q_filed="2026-12-05"), "ZZZ": companyfacts(last_q_filed="2026-12-04")}))
    _prod_files(docs)
    er.finalize(UNIVERSE, DATA, docs, priv, TODAY)
    pub = json.loads((docs / "events.json").read_text())
    priv_doc = json.loads((priv / "events_private.json").read_text())
    assert pub["surprises"] == {"status": "withheld", "reason": "licence"} and pub["upcoming_yahoo"]["status"] == "withheld"
    assert pub["meta"]["yahoo_fields_published"] is False and "Yahoo" not in json.dumps(pub["recent_filings"])
    s = next(x for x in priv_doc["surprises"] if x["ticker"] == "AAPL")
    assert s["eps_actual"] == 1.2 and s["eps_surprise_pct"] == 9.09 and s["source"] == "Yahoo (unverified)"
    assert {x["ticker"] for x in pub["recent_filings"]} == {"AAPL", "ZZZ"} and pub["recent_filings"][0]["verification"] == "SEC (official)"
    assert pub["thesis_changes"]["status"] == "not_available"
    for p in list(docs.rglob("*.json")) + list(priv.rglob("*.json")):
        assert "secret@example.com" not in p.read_text()


def test_expected_next_report_from_sec_cadence():
    f = financials.extract(companyfacts(), TODAY)
    ex = er.expected_next_report(f["history"])
    assert ex["basis"].startswith("estimate") and ex["date"] > "2026-12-30"
    assert er.expected_next_report(None) is None


def test_yahoo_ttm_requires_four_consecutive_quarters():
    s = {"statements": {"quarterly": {"revenue": {"2026-09-30": [["t", 1.0]], "2026-06-30": [["t", 1.0]], "2025-12-31": [["t", 1.0]],
                                                  "2025-09-30": [["t", 1.0]]}}}}
    assert er.yahoo_ttm(s) == {}                                                  # a missing quarter: no TTM


# ---------------------------------------------------------------- workflow
def test_workflow_configuration():
    wf = yaml.safe_load((ROOT / ".github/workflows/earnings.yml").read_text())
    on = wf[True]
    cron = on["schedule"][0]["cron"].split()
    assert cron[4] == "1-5"                                                       # weekdays only
    assert set(on["workflow_dispatch"]["inputs"]) == {"scope", "limit", "tickers", "commit"}
    assert on["workflow_dispatch"]["inputs"]["scope"]["default"] == "sample" and on["workflow_dispatch"]["inputs"]["commit"]["default"] == "false"
    assert wf["concurrency"] == {"group": "update-data", "cancel-in-progress": False}
    upd = yaml.safe_load((ROOT / ".github/workflows/update.yml").read_text())
    assert upd["concurrency"]["group"] == "update-data"                           # same group as the other writer
    assert wf["permissions"] == {"contents": "write", "pages": "read"}            # pages: read only for the privacy guard
    job = wf["jobs"]["earnings"]
    assert job["timeout-minutes"] == 60
    steps = {s.get("name", ""): s for s in job["steps"]}
    run_text = "\n".join(s.get("run", "") for s in job["steps"])
    assert "${{ inputs.tickers }}" not in run_text and "secrets." not in run_text  # no input interpolation, no secret echo
    assert "research/cache/" in steps["Commit public outputs"]["run"] and steps["Commit public outputs"]["if"] == "env.DO_COMMIT == 'true'"
    assert steps["Rebuild production data (valuations) only if official new filings touch production companies"]["if"] == "steps.collect.outputs.rebuild == 'true'"
    # Phase 7: the site is private (Cloudflare Access), so Yahoo fields are published to it - but only behind the privacy
    # guard, which refuses to run while GitHub Pages could expose docs/ publicly
    assert config.EARNINGS["publish_yahoo_fields"] is True
    assert any("compass.privacy" in s.get("run", "") for s in job["steps"])


def test_events_file_includes_yahoo_on_private_site(env, monkeypatch):
    docs, priv = env
    monkeypatch.setitem(config.EARNINGS, "publish_yahoo_fields", True)
    run_collect(env)
    _prod_files(docs)
    er.finalize(UNIVERSE, DATA, docs, priv, TODAY)
    pub = json.loads((docs / "events.json").read_text())
    assert pub["meta"]["yahoo_fields_published"] is True
    s = next(x for x in pub["surprises"] if x["ticker"] == "AAPL")
    assert s["source"] == "Yahoo (unverified)" and s["eps_actual"] == 1.2           # labelled, never "SEC-verified"
