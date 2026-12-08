"""Phase 3: geographic revenue, exposure model, history archive and the JS analysis core."""
import json
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

import build_data
from compass import config, geo, history
from tests.mock_data import mock_all, mock_geo

ROOT = Path(build_data.__file__).parent
NODE = shutil.which("node")

# ------------------------------------------------------------------ XBRL fixture
XML = """<?xml version="1.0"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
  xmlns:us-gaap="http://fasb.org/us-gaap/2024" xmlns:dei="http://xbrl.sec.gov/dei/2024"
  xmlns:srt="http://fasb.org/srt/2024" xmlns:country="http://xbrl.sec.gov/country/2024" xmlns:acme="http://acme.com/2025">
  {contexts}
  <dei:DocumentPeriodEndDate contextRef="FY25">2025-12-31</dei:DocumentPeriodEndDate>
  {facts}
</xbrli:xbrl>"""


def ctx(cid, start, end, member=None, axis="srt:StatementGeographicalAxis", extra=None):
    seg = ""
    if member:
        dims = f'<xbrldi:explicitMember dimension="{axis}">{member}</xbrldi:explicitMember>'
        if extra:
            dims += f'<xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">{extra}</xbrldi:explicitMember>'
        seg = f"<xbrli:segment>{dims}</xbrli:segment>"
    return (f'<xbrli:context id="{cid}"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>{seg}'
            f'</xbrli:entity><xbrli:period><xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}'
            f'</xbrli:endDate></xbrli:period></xbrli:context>')


def instance(total=1000.0, drop_us=False):
    cs = [ctx("FY25", "2025-01-01", "2025-12-31"), ctx("FY24", "2024-01-01", "2024-12-31"),
          ctx("Q4", "2025-10-01", "2025-12-31", "country:US"),
          ctx("US25", "2025-01-01", "2025-12-31", "country:US"), ctx("NONUS25", "2025-01-01", "2025-12-31", "us-gaap:NonUsMember"),
          ctx("CN25", "2025-01-01", "2025-12-31", "acme:GreaterChinaMember"), ctx("EU25", "2025-01-01", "2025-12-31", "srt:EuropeMember"),
          ctx("TW25", "2025-01-01", "2025-12-31", "country:TW"),
          ctx("US24", "2024-01-01", "2024-12-31", "country:US"),
          ctx("USPROD", "2025-01-01", "2025-12-31", "country:US", extra="acme:WidgetsMember")]
    f = [("Revenues", "FY25", total), ("Revenues", "FY24", 900), ("Revenues", "US24", 500), ("Revenues", "Q4", 140),
         ("Revenues", "NONUS25", 450), ("Revenues", "CN25", 200), ("Revenues", "EU25", 150), ("Revenues", "TW25", 100),
         ("Revenues", "USPROD", 300)]
    if not drop_us:
        f.append(("Revenues", "US25", 550))
    facts = "".join(f'<us-gaap:{n} contextRef="{c}" unitRef="usd" decimals="-6">{v}</us-gaap:{n}>' for n, c, v in f)
    return XML.format(contexts="".join(cs), facts=facts).encode()


# ------------------------------------------------------------------ parsing & reconciliation
def test_parse_instance_picks_fiscal_year_and_avoids_double_counting_subtotals():
    r = geo.parse_instance(instance())
    assert r["status"] == "ok" and r["fy_end"] == "2025-12-31" and r["concept"] == "Revenues"
    assert r["total_revenue"] == 1000 and r["reconciled"] is True
    members = {s["member"]: s["share"] for s in r["segments"]}
    # US 550 + China 200 + Europe 150 + Taiwan 100 = 1000; the Non-US subtotal (450) is left out
    assert members == {"country:US": 0.55, "acme:GreaterChinaMember": 0.2, "srt:EuropeMember": 0.15, "country:TW": 0.1}
    assert "us-gaap:NonUsMember" in r["unused_members"]      # recorded, not silently dropped
    assert abs(sum(members.values()) - 1) < 1e-9             # quarter, prior year and 2-axis facts ignored


def test_unreconciled_segments_are_flagged_not_forced():
    r = geo.parse_instance(instance(total=2000.0))
    assert r["reconciled"] is False and "do not reconcile" in r["note"]
    chosen, ok = geo.reconcile({"country:US": 60.0, "country:JP": 20.0}, None)
    assert ok is False and set(chosen) == {"country:US", "country:JP"}


def test_no_geographic_segments():
    xml = XML.format(contexts=ctx("FY25", "2025-01-01", "2025-12-31"),
                     facts='<us-gaap:Revenues contextRef="FY25" unitRef="usd">5</us-gaap:Revenues>').encode()
    assert geo.parse_instance(xml)["status"] == "no_geographic_segments"


def test_member_mapping_types():
    assert geo.map_member("country:JP") == {"label": "Japan", "countries": ["JPN"], "mapping": "country"}
    assert geo.map_member("country:TW")["mapping"] == "uncovered"
    assert geo.map_member("srt:EuropeMember")["countries"] == ["GBR", "DEU", "FRA", "ITA", "ESP", "NLD", "CHE"]
    assert geo.map_member("aapl:GreaterChinaMember") == {"label": "Greater China", "countries": ["CHN"], "mapping": "inferred"}
    assert geo.map_member("mcd:InternationalOperatedMarketsMember")["mapping"] == "unmapped"


# ------------------------------------------------------------------ exposure model
SCORES = {"USA": 60.0, "CHN": 40.0, "GBR": 50.0, "DEU": 52.0, "FRA": 48.0, "ITA": 45.0, "ESP": 55.0, "NLD": 50.0, "CHE": 50.0}


def test_exposure_formula_contributions_and_coverage():
    f = geo.parse_instance(instance())
    e = geo.exposure(f, SCORES)
    # mapped: US .55*60 + China .2*40 + Europe .15*50 (mean of 7) ; Taiwan .10 uncovered
    assert e["coverage"] == pytest.approx(0.9) and e["unattributed"] == pytest.approx(0.1)
    assert e["alignment"] == pytest.approx((0.55 * 60 + 0.2 * 40 + 0.15 * 50) / 0.9, abs=0.01)
    contribs = [r["contribution"] for r in e["regions"] if r["contribution"] is not None]
    assert sum(contribs) == pytest.approx(e["alignment"] - 50, abs=0.02)
    assert e["stance"] == "neutral" and e["confidence"] == "medium"    # 35% from region/inferred > 30%
    assert e["filed"] is None or isinstance(e["filed"], str)


def test_exposure_stance_and_confidence_thresholds():
    seg = {"status": "ok", "segments": [{"member": "country:US", "share": 0.9}, {"member": "country:JP", "share": 0.1}]}
    e = geo.exposure(seg, {"USA": 60.0, "JPN": 50.0})
    assert e["alignment"] == pytest.approx(59.0) and e["stance"] == "supportive" and e["confidence"] == "high"
    e = geo.exposure(seg, {"USA": 40.0, "JPN": 50.0})
    assert e["stance"] == "challenging"
    low = {"status": "ok", "segments": [{"member": "country:US", "share": 0.3}, {"member": "x:SomewhereMember", "share": 0.7}]}
    assert geo.exposure(low, {"USA": 50.0})["confidence"] == "low"


def test_no_exposure_is_never_imputed_from_headquarters():
    assert geo.exposure(None, SCORES) == {"status": "unavailable", "reason": "no annual report with geographic revenue segments"}
    assert geo.exposure({"status": "no_geographic_segments"}, SCORES)["status"] == "unavailable"
    only_unmapped = {"status": "ok", "segments": [{"member": "x:InternationalMember", "share": 1.0}]}
    assert geo.exposure(only_unmapped, SCORES)["status"] == "unavailable"


def test_filing_as_of_prevents_look_ahead():
    fil = mock_geo()["AAPL"]["filings"]
    assert geo.filing_as_of(fil, "2026-10-29")["accession"] == "demo-aapl-2025"
    assert geo.filing_as_of(fil, "2026-10-30")["accession"] == "demo-aapl-2026"
    assert geo.filing_as_of(fil, "2025-01-01") is None


# ------------------------------------------------------------------ build integration
def _inputs():
    imf, cli, fred, px, fund = mock_all()
    meta = {k: {"attempted_at": "2026-12-07T11:20:00Z", "retrieved_at": "2026-12-07T11:21:00Z"}
            for k in ("imf", "oecd_cli", "fred", "prices", "fundamentals")}
    meta["geo"] = {"cache": mock_geo()}
    return {**imf, "vintage": "World Economic Outlook (October 2026)"}, cli, fred, px, fund, meta


def test_live_build_writes_archive_to_given_dir_only(tmp_path, monkeypatch):
    monkeypatch.setattr(build_data, "gather", lambda demo, skip: _inputs())
    before = sorted(p.name for p in (ROOT / "docs").iterdir())
    out, hdir = tmp_path / "data.json", tmp_path / "hist"
    assert build_data.main(["--out", str(out), "--history-dir", str(hdir)]) == 0
    d = json.loads(out.read_text())
    a = next(s for s in d["stocks"] if s["ticker"] == "AAPL")
    assert a["geo"]["status"] == "ok" and a["geo"]["accession"] == "demo-aapl-2026"
    assert a["industry_etf"] == config.INDUSTRY_MAP[a["industry"]] and "tpe" in a
    assert next(s for s in d["stocks"] if s["ticker"] == "MSFT")["geo"]["status"] == "unavailable"
    assert d["meta"]["methodology"]["exposure"] == config.EXPOSURE
    idx = json.loads((hdir / "index.json").read_text())
    day = d["meta"]["generated"][:10]
    assert idx["dates"] == [day] and (hdir / f"snapshots/{day[:4]}/{day}.json").exists()
    for f in ("timeseries.json", "geo.json", "prices_weekly.json", "macro_series.json"):
        assert (hdir / f).exists(), f
    assert sorted(p.name for p in (ROOT / "docs").iterdir()) == before          # live docs/ untouched
    assert (tmp_path / "backtest.json").exists()                               # written beside --out


def test_demo_build_does_not_archive_by_default(tmp_path):
    assert build_data.main(["--demo", "--out", str(tmp_path / "d.json"), "--history-dir", str(tmp_path / "h")]) == 0
    assert not (tmp_path / "h").exists()


def test_archive_failure_keeps_new_dataset(tmp_path, monkeypatch):
    monkeypatch.setattr(build_data, "gather", lambda demo, skip: _inputs())
    monkeypatch.setattr(build_data.history, "archive", lambda *a, **k: 1 / 0)
    out = tmp_path / "data.json"
    assert build_data.main(["--out", str(out), "--history-dir", str(tmp_path / "h")]) == 0
    assert json.loads(out.read_text())["meta"]["demo"] is False


def test_failed_validation_writes_no_snapshot(tmp_path, monkeypatch):
    imf, cli, fred, px, fund, meta = _inputs()
    monkeypatch.setattr(build_data, "gather", lambda demo, skip: (imf, cli, fred, px.iloc[:, :5], fund, meta))
    assert build_data.main(["--out", str(tmp_path / "d.json"), "--history-dir", str(tmp_path / "h")]) == 1
    assert not (tmp_path / "h").exists()


# ------------------------------------------------------------------ archive mechanics
def _data(day, bump=0.0):
    rows = lambda key, ids: [{key: i, "score": 50.0 + bump, "rank": 1} for i in ids]  # noqa: E731
    return {"meta": {"generated": day + "T11:00Z", "sources": {}, "price_asof": day}, "regime": {"us_phase": "Expansion"},
            "countries": [{**r, "phase": "Expansion"} for r in rows("iso3", ["USA", "JPN"])],
            "sectors": rows("code", ["TECH"]), "industries": rows("etf", ["SMH"]),
            "stocks": [{"ticker": "AAA", "name": "A", "score": 60.0 + bump, "verification": {"status": "partial", "raw": {"price": 10}},
                        "geo": {"accession": "x", "alignment": 52.0}}]}


def test_snapshot_is_columnar_and_preserves_inputs(tmp_path):
    history.archive(_data("2026-12-01"), tmp_path)
    snap = json.loads((tmp_path / "snapshots/2026/2026-12-01.json").read_text())
    assert snap["kind"] == "archived" and snap["stocks"]["fields"] == history.STOCK_FIELDS
    row = dict(zip(snap["stocks"]["fields"], snap["stocks"]["rows"][0]))
    assert row["score"] == 60.0 and row["vstatus"] == "partial" and row["raw_price"] == 10 and row["geo_alignment"] == 52.0


def test_archive_is_idempotent_per_day_and_orders_dates(tmp_path):
    history.archive(_data("2026-12-03"), tmp_path)
    history.archive(_data("2026-12-01", bump=5), tmp_path)        # back-filled earlier day
    history.archive(_data("2026-12-03", bump=1), tmp_path)        # same-day rerun replaces
    idx = json.loads((tmp_path / "index.json").read_text())
    ts = json.loads((tmp_path / "timeseries.json").read_text())
    assert idx["dates"] == ["2026-12-01", "2026-12-03"] and idx["first"] == "2026-12-01"
    assert ts["dates"] == ["2026-12-01", "2026-12-03"]
    assert ts["stocks"]["AAA"] == [65.0, 61.0] and ts["countries"]["USA"] == [55.0, 51.0]
    assert not list(tmp_path.glob(".*.tmp"))


def test_weekly_prices_are_point_in_time_closes():
    idx = pd.bdate_range("2026-01-05", periods=15)
    px = pd.DataFrame({"AAA": range(1, 16)}, index=idx, dtype=float)
    w = history.weekly_prices(px)
    assert w["dates"][:3] == ["2026-01-09", "2026-01-16", "2026-01-23"] and w["series"]["AAA"][:3] == [5.0, 10.0, 15.0]
    part = history.weekly_prices(px.iloc[:12])                     # ends Tuesday 2026-01-20
    assert part["dates"][-1] == "2026-01-20" and part["series"]["AAA"][-1] == 12.0   # never stamped 01-23


# ------------------------------------------------------------------ JS analysis core (Node)
def _node(script: str):
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_exposure_matches_python():
    meth = {"exposure": config.EXPOSURE, "geo_iso2": config.GEO["iso2"],
            "geo_regions": {k: list(v) for k, v in config.GEO["regions"].items()}, "geo_keywords": config.GEO["keywords"]}
    names = {c[0]: c[2] for c in config.COUNTRIES}
    filings = [geo.parse_instance(instance()), mock_geo()["CAT"]["filings"][0], mock_geo()["MCD"]["filings"][0]]
    js = _node(f"""const M=require('./docs/js/analysis.js');const f={json.dumps(filings)};
      console.log(JSON.stringify(f.map(x=>M.exposure(x,{json.dumps(SCORES)},{json.dumps(meth)},{json.dumps(names)}))))""")
    for f, j in zip(filings, js):
        p = geo.exposure(f, SCORES)
        for k in ("status", "alignment", "coverage", "stance", "confidence", "unattributed"):
            assert j.get(k) == p.get(k), (k, j.get(k), p.get(k))
        assert [r["contribution"] for r in j.get("regions", [])] == [r.get("contribution") for r in p.get("regions", [])]
        assert [r["mapping"] for r in j.get("regions", [])] == [r["mapping"] for r in p.get("regions", [])]


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_point_in_time_helpers_block_look_ahead():
    out = _node("""const M=require('./docs/js/analysis.js');
      const dates=['2026-01-02','2026-01-09','2026-01-16','2026-01-23'], v=[100,110,121,1000];
      const cli={start:'2026-01',values:[99,99.5,100.2,100.6,101]};
      console.log(JSON.stringify({
        snap:M.latestOnOrBefore(['2026-11-30','2026-12-07'],'2026-12-06'), none:M.latestOnOrBefore(['2026-11-30'],'2026-11-01'),
        filing:M.filingAsOf([{filed:'2026-02-01',a:1},{filed:'2026-03-01',a:2}],'2026-02-15').a,
        ret:M.weeklyReturn(dates,v,'2026-01-17',2,0),
        cliMonths:M.cliAsOf(cli,'2026-05-15').map(p=>p.month),early:M.cliAsOf(cli,'2026-05-14').length, phase:M.phaseFromCli(M.cliAsOf(cli,'2026-06-30'))}))""")
    assert out["snap"] == "2026-11-30" and out["none"] is None and out["filing"] == 1
    assert out["ret"] == pytest.approx(0.21)                     # 121/100 - 1; the 1000 print after the date is ignored
    assert out["cliMonths"] == ["2026-01", "2026-02", "2026-03"]  # March known 45 days after 31 Mar (15 May)
    assert out["early"] == 2                                      # ...and not a day earlier
    assert out["phase"] == "Expansion"


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_js_interpretation_rules():
    out = _node("""const M=require('./docs/js/analysis.js');
      const sup=M.interpret({exposure:{status:'ok',alignment:58,stance:'supportive',coverage:.9,confidence:'high'},sector:{tilt:1,rank:{rank:2,of:11}},industry:{rank:{rank:20,of:24}}});
      const one=M.interpret({sector:{tilt:-1}});
      const ch=M.interpret({exposure:{status:'ok',favourability:-0.6,coverage:.8},sector:{tilt:-0.8,rank:{rank:10,of:11}}});
      console.log(JSON.stringify([sup.stance,sup.score,sup.mixed,one.stance,ch.stance]))""")
    assert out == ["supportive", 2, True, "insufficient data", "challenging"]


# ------------------------------------------------------------------ EDGAR fetcher (network mocked)
class _Resp:
    def __init__(self, js=None, content=b""):
        self._js, self.content = js, content

    def json(self):
        return self._js


def test_fetch_geo_queues_latest_first_caps_downloads_and_keeps_dates(monkeypatch):
    from compass import fetchers
    subs = {"filings": {"recent": {"accessionNumber": ["0001-26-1", "0001-26-2", "0001-25-1", "0001-24-1"],
                                   "form": ["10-Q", "10-K", "10-K", "10-K"],
                                   "filingDate": ["2026-11-01", "2026-02-10", "2025-02-11", "2024-02-12"],
                                   "acceptanceDateTime": ["x", "2026-02-10T16:01:00.000Z", "y", "z"],
                                   "reportDate": ["2026-09-30", "2025-12-31", "2024-12-31", "2023-12-31"]}}}
    calls = []

    def fake_get(url, **kw):
        calls.append(url)
        if "submissions" in url:
            return _Resp(subs)
        if url.endswith("index.json"):
            return _Resp({"directory": {"item": [{"name": "a_cal.xml"}, {"name": "acme-20251231_htm.xml"}]}})
        return _Resp(content=instance())
    monkeypatch.setattr(fetchers, "_get", fake_get)
    monkeypatch.setattr(fetchers.time, "sleep", lambda s: None)
    monkeypatch.setitem(config.GEO, "max_new_per_run", 3)
    meta = {}
    cache = fetchers.fetch_geo({"AAA": 1, "BBB": 2}, {}, "2026-12-07", meta)
    # 2 companies x 3 annual reports = 6 needed; cap 3 -> both latest reports first, then one older
    got = {t: [f["accession"] for f in e["filings"]] for t, e in cache.items()}
    assert got == {"AAA": ["0001-26-2", "0001-25-1"], "BBB": ["0001-26-2"]}
    f = cache["AAA"]["filings"][0]
    assert (f["filed"], f["accepted"], f["period_end"], f["form"]) == ("2026-02-10", "2026-02-10T16:01:00.000Z", "2025-12-31", "10-K")
    assert f["status"] == "ok" and f["source"].endswith("acme-20251231_htm.xml")
    assert meta["stats"]["pending"] == 3 and meta["stats"]["new_filings"] == 3
    # next run inside the recheck window: no submissions calls, the remaining queue is drained
    calls.clear()
    fetchers.fetch_geo({"AAA": 1, "BBB": 2}, cache, "2026-12-08", meta)
    assert not any("submissions" in c for c in calls)
    assert sum(len(e["filings"]) for e in cache.values()) == 6


def test_pick_instance():
    from compass.fetchers import _pick_instance
    assert _pick_instance(["x_lab.xml", "acme-20251231_htm.xml"]) == "acme-20251231_htm.xml"
    assert _pick_instance(["FilingSummary.xml", "acme-20151231.xml", "acme-20151231_pre.xml"]) == "acme-20151231.xml"
    assert _pick_instance(["R1.htm", "Financial_Report.xlsx"]) is None
