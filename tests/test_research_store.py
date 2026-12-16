"""Research dataset store: provenance, checksums, never-overwrite, failure recording (offline, canned responses)."""
import hashlib
import io
import json
import zipfile

from compass import research_store as R


class Resp:
    def __init__(self, body=b"", js=None, text=None, headers=None, status=200):
        self.content, self._js, self.text, self.headers, self.status_code = body, js, text or "", headers or {}, status

    def json(self): return self._js

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class Sess:
    def __init__(self, routes): self.routes, self.calls = routes, []

    def get(self, url, **kw):
        self.calls.append(url)
        for k, v in self.routes.items():
            if k in url:
                return v(url) if callable(v) else v
        return Resp(status=403)


def test_osap_checksums_never_overwrite_and_changed_upstream(tmp_path):
    body = b"signalname,port,date,ret\nAccruals,LS,2024-12,0.4\n"
    tree = [{"type": "file", "path": "Portfolios/PredictorLSretWide.csv", "lfs": {"sha256": hashlib.sha256(body).hexdigest()}},
            {"type": "file", "path": "Firm/signals.parquet"}]
    s = Sess({"/tree/": Resp(js=tree), "/resolve/": Resp(body)})
    r = R.fetch_osap(tmp_path, s, releases=["2021.04"])
    assert [x["event"] for x in r] == ["downloaded"] and not any("Firm/" in c for c in s.calls), r  # no firm-level data
    assert R.fetch_osap(tmp_path, s, releases=["2021.04"])[0]["event"] == "unchanged"
    new = body + b"Accruals,LS,2025-01,0.1\n"
    tree[0]["lfs"]["sha256"] = hashlib.sha256(new).hexdigest()
    s2 = Sess({"/tree/": Resp(js=tree), "/resolve/": Resp(new)})
    assert R.fetch_osap(tmp_path, s2, releases=["2021.04"])[0]["event"] == "changed_upstream"
    assert (tmp_path / "open_source_asset_pricing/raw/2021.04/Portfolios/PredictorLSretWide.csv").read_bytes() == body
    assert R.verify(tmp_path)["open_source_asset_pricing"] == {"files": 2, "bad": []}


def test_checksum_mismatch_is_not_stored(tmp_path):
    tree = [{"type": "file", "path": "Portfolios/x.csv", "lfs": {"sha256": "0" * 64}}]
    r = R.fetch_osap(tmp_path, Sess({"/tree/": Resp(js=tree), "/resolve/": Resp(b"data")}), releases=["2026.10"])
    assert r[0]["event"] == "checksum_mismatch" and not (tmp_path / "open_source_asset_pricing/raw/2026.10/Portfolios/x.csv").exists()


def test_blocked_source_is_recorded_as_failed(tmp_path):
    r = R.fetch_jkp(tmp_path, Sess({}), regions=["usa"])
    assert r[0]["event"] == "failed" and "403" in r[0]["reason"]
    assert json.loads((tmp_path / "jkp_global_factors/manifest.jsonl").read_text())["event"] == "failed"


def test_sec_latest_quarters_and_insider_purchases_point_in_time(tmp_path):
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("SUBMISSION.tsv", "ACCESSION_NUMBER\tFILING_DATE\tISSUERCIK\tISSUERTRADINGSYMBOL\tDOCUMENT_TYPE\nA1\t05-NOV-2024\t1\tXYZ\t4\nA2\t06-NOV-2024\t2\tABC\t4\n")
        f.writestr("NONDERIV_TRANS.tsv", "ACCESSION_NUMBER\tTRANS_CODE\tTRANS_DATE\tTRANS_SHARES\tTRANS_PRICEPERSHARE\nA1\tP\t01-NOV-2024\t1000\t10\nA2\tS\t01-NOV-2024\t5\t9\n")
    html = '<a href="/files/structureddata/data/insider-transactions-data-sets/2024q3_form345.zip">x</a><a href="/files/structureddata/data/insider-transactions-data-sets/2024q4_form345.zip">y</a>'
    s = Sess({"insider-transactions-data-sets/2024q": Resp(z.getvalue()), "insider-transactions-data-sets": Resp(text=html), "form-13f": Resp(text="")})
    r = R.fetch_sec(tmp_path, s, n_form345=1, pause=0)
    assert r[0]["event"] == "downloaded" and r[0]["period"] == "2024Q4" and r[1]["event"] == "failed"   # 13F page had no links
    p = R.insider_purchases(tmp_path / "sec_filings" / r[0]["file"])
    assert p == [{"accession": "A1", "filing_date": "05-NOV-2024", "issuer_cik": "1", "ticker": "XYZ", "trans_date": "01-NOV-2024",
                  "shares": "1000", "price": "10", "form": "4"}]


def test_dbnomics_coverage_reports_misses_without_guessing(tmp_path):
    def route(url):
        if "WB/WDI" in url:
            return Resp(js={"series": {"docs": [{"period": ["2022", "2023", "2024"], "value": [1.9, "NA", 2.8], "indexed_at": "2026-12-01", "dataset_name": "WDI"}]}})
        return Resp(js={"series": {"docs": []}})
    R.fetch_dbnomics(tmp_path, Sess({"db.nomics": route}), mapping=[("wb", "WB/WDI/A-NY.GDP.MKTP.KD.ZG-USA"), ("bis", "BIS/WS_CBPOL/M.XX")])
    cov = json.loads(next((tmp_path / "dbnomics/raw").rglob("coverage.json")).read_text())
    assert cov[0]["found"] and cov[0]["n_obs"] == 2 and cov[0]["last"] == "2024" and cov[1]["found"] is False
