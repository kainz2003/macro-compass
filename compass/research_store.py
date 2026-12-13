"""Free research datasets for strategy VALIDATION (not trading inputs), stored with full provenance.

    python -m compass.research_store fetch [osap|jkp|sec|dbnomics|all] [--root data/research]
    python -m compass.research_store verify [--root data/research]

Layout per dataset:  data/research/<dataset>/raw/<release>/...       original files, never modified
                     data/research/<dataset>/processed/<release>/... derived tables (re-creatable)
                     data/research/<dataset>/manifest.jsonl          append-only: url, retrieved_at, release, sha256, bytes
                     data/research/<dataset>/DATASET.md              licence, citation, dictionary, point-in-time notes
Never overwrite: a file already stored for a release is kept; if upstream bytes differ, the new copy goes to
raw/<release>__changed-<date>/ and the manifest records `changed_upstream`. Raw and processed folders are git-ignored:
JKP is CC BY-NC 4.0 and the repository is public; manifests and DATASET.md are small and committed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("data/research")

DATASETS = {
    "open_source_asset_pricing": {
        "title": "Open Source Cross-Sectional Asset Pricing (Chen and Zimmermann)",
        "source": "https://huggingface.co/datasets/OpenSourceAP/CrossSection (official releases; www.openassetpricing.com)",
        "releases": ["Data-Release-2026.10", "2021.04"],      # latest documented + the release matching the 2021 FEDS paper
        "licence": "Free for research with citation (see openassetpricing.com); underlying CRSP/Compustat not redistributed",
        "citation": "Chen, A. Y., and T. Zimmermann (2022). Open Source Cross-Sectional Asset Pricing. Critical Finance Review 11(2), 207-264.",
        "pit": "Portfolio returns built from CRSP/Compustat with standard publication lags; survivorship-free (delisting returns). "
               "Monthly long-short returns are NOT investable: before costs, include microcaps/shorts, rebalanced at month-end.",
    },
    "jkp_global_factors": {
        "title": "Global Factor Data (Jensen, Kelly and Pedersen)",
        "source": "https://jkpfactors.com (files on jkpfactors-data.s3.amazonaws.com/public/)",
        "regions": ["usa", "world", "developed", "emerging"],
        "licence": "CC BY-NC 4.0: non-commercial use with attribution. Do not use in a commercial or public product without review.",
        "citation": "Jensen, T. I., B. Kelly, and L. H. Pedersen (2023). Is There a Replication Crisis in Finance? Journal of Finance 78(5), 2465-2518.",
        "pit": "Factor returns from survivorship-free stock data with characteristic lags; capped value weights (vw_cap). "
               "Not investable (before costs; long-short). The latest file is re-estimated each update: history can change between releases.",
    },
    "sec_filings": {
        "title": "SEC Insider Transactions (Forms 3/4/5) and Form 13F Data Sets",
        "source": "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets ; .../form-13f-data-sets",
        "licence": "US government work (public domain); SEC fair-access rules: <=10 requests/s and a declared User-Agent (SEC_USER_AGENT)",
        "citation": "U.S. Securities and Exchange Commission, Division of Economic and Risk Analysis, structured data sets.",
        "pit": "Point-in-time by FILING_DATE (insider trades are due within 2 business days; 13F within 45 days of quarter end). "
               "Amendments are separate filings. Covers delisted issuers, but returns for them need a price source that is not free.",
    },
    "dbnomics": {
        "title": "DBnomics coverage assessment (vs IMF DataMapper, World Bank WDI, OECD CLI, BIS policy rates)",
        "source": "https://api.db.nomics.world/v22",
        "licence": "DBnomics redistributes provider data as-is; each provider's own terms apply (IMF, World Bank CC BY 4.0, OECD, BIS)",
        "citation": "DBnomics (CEPREMAP), https://db.nomics.world",
        "pit": "DBnomics keeps IMF WEO by release (dataset per vintage) where the provider publishes vintages; other series are latest-revised.",
    },
}

# our current macro inputs -> DBnomics series ids (checked by `fetch dbnomics`; a miss is reported, never guessed)
DBNOMICS_MAP = [
    ("IMF DataMapper NGDP_RPCH (USA)", "IMF/WEO:latest/USA.NGDP_RPCH.pcent_change"),
    ("IMF DataMapper PCPIPCH (USA)", "IMF/WEO:latest/USA.PCPIPCH.pcent_change"),
    ("IMF DataMapper LUR (USA)", "IMF/WEO:latest/USA.LUR.pcent_total_labor_force"),
    ("World Bank NY.GDP.MKTP.KD.ZG (USA)", "WB/WDI/A-NY.GDP.MKTP.KD.ZG-USA"),
    ("World Bank FP.CPI.TOTL.ZG (USA)", "WB/WDI/A-FP.CPI.TOTL.ZG-USA"),
    ("World Bank SL.UEM.TOTL.ZS (USA)", "WB/WDI/A-SL.UEM.TOTL.ZS-USA"),
    ("BIS WS_CBPOL policy rate (US)", "BIS/WS_CBPOL/M.US"),
    ("OECD CLI (USA, amplitude adjusted)", "OECD/DSD_STES@DF_CLI/USA.M.LI...AA...H"),
]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Store:
    def __init__(self, root: Path, name: str):
        self.dir, self.name = Path(root) / name, name
        (self.dir / "raw").mkdir(parents=True, exist_ok=True)
        self.manifest = self.dir / "manifest.jsonl"

    def log(self, rec: dict) -> None:
        with self.manifest.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"dataset": self.name, "logged_at": _now(), **rec}, sort_keys=True) + "\n")

    def entries(self) -> list[dict]:
        return [json.loads(x) for x in self.manifest.read_text().splitlines() if x.strip()] if self.manifest.exists() else []

    def save(self, release: str, relpath: str, content: bytes, url: str, expected_sha256: str | None = None, **meta) -> dict:
        sha = hashlib.sha256(content).hexdigest()
        if expected_sha256 and sha != expected_sha256:
            rec = {"event": "checksum_mismatch", "release": release, "file": relpath, "url": url, "sha256": sha, "expected": expected_sha256}
            self.log(rec)
            return rec
        dest = self.dir / "raw" / release / relpath
        event = "downloaded"
        if dest.exists():
            if sha256_file(dest) == sha:
                rec = {"event": "unchanged", "release": release, "file": relpath, "url": url, "sha256": sha, "bytes": len(content)}
                self.log(rec)
                return rec
            dest = self.dir / "raw" / f"{release}__changed-{_now()[:10]}" / relpath   # never overwrite a stored release
            event = "changed_upstream"
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(content)
        tmp.replace(dest)
        rec = {"event": event, "release": release, "file": str(dest.relative_to(self.dir)), "url": url, "sha256": sha,
               "bytes": len(content), "retrieved_at": _now(), **meta}
        self.log(rec)
        return rec

    def fail(self, release: str, url: str, reason: str) -> dict:
        rec = {"event": "failed", "release": release, "url": url, "reason": reason[:300]}
        self.log(rec)
        return rec


def _session():
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = os.environ.get("SEC_USER_AGENT") or "macro-compass research (set SEC_USER_AGENT to 'name email')"
    return s


def _get(sess, url, **kw):
    r = sess.get(url, timeout=kw.pop("timeout", 120), **kw)
    r.raise_for_status()
    return r


# ---------------------------------------------------------------- Open Source Asset Pricing (portfolio returns only)
def fetch_osap(root: Path, sess=None, releases=None, max_files: int | None = None) -> list[dict]:
    st, sess, out = Store(root, "open_source_asset_pricing"), sess or _session(), []
    base = "https://huggingface.co/api/datasets/OpenSourceAP/CrossSection/tree"
    for rel in releases or DATASETS["open_source_asset_pricing"]["releases"]:
        try:
            tree = _get(sess, f"{base}/{rel}", params={"recursive": "true"}).json()
        except Exception as e:  # noqa: BLE001
            out.append(st.fail(rel, f"{base}/{rel}", f"{type(e).__name__}: {e}"))
            continue
        # portfolio returns and documentation only: firm-level signal files are large and need CRSP to be complete
        files = [f for f in tree if f.get("type") == "file" and (f["path"].startswith("Portfolios/") or re.search(r"(?i)(signaldoc|documentation|readme)", f["path"]))]
        for f in files[:max_files]:
            url = f"https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/{rel}/{f['path']}"
            try:
                out.append(st.save(rel, f["path"], _get(sess, url).content, url, expected_sha256=(f.get("lfs") or {}).get("sha256") or (f.get("lfs") or {}).get("oid")))
            except Exception as e:  # noqa: BLE001
                out.append(st.fail(rel, url, f"{type(e).__name__}: {e}"))
    return out


# ---------------------------------------------------------------- JKP global factors (factor returns, monthly)
def fetch_jkp(root: Path, sess=None, regions=None, weighting="vw_cap") -> list[dict]:
    st, sess, out = Store(root, "jkp_global_factors"), sess or _session(), []
    for reg in regions or DATASETS["jkp_global_factors"]["regions"]:
        name = f"[{reg}]_[all_factors]_[monthly]_[{weighting}].zip"
        url = "https://jkpfactors-data.s3.amazonaws.com/public/" + name.replace("[", "%5B").replace("]", "%5D")
        try:
            r = _get(sess, url)
            rel = "s3-" + (r.headers.get("Last-Modified") and datetime.strptime(r.headers["Last-Modified"], "%a, %d %b %Y %H:%M:%S %Z").strftime("%Y-%m-%d") or _now()[:10])
            out.append(st.save(rel, name, r.content, url, etag=r.headers.get("ETag"), last_modified=r.headers.get("Last-Modified")))
        except Exception as e:  # noqa: BLE001
            out.append(st.fail("latest", url, f"{type(e).__name__}: {e}"))
    return out


# ---------------------------------------------------------------- SEC Forms 3/4/5 and 13F structured data sets
SEC_PAGES = {"form345": "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets",
             "form13f": "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"}


def fetch_sec(root: Path, sess=None, n_form345: int = 8, n_form13f: int = 2, pause: float = 0.2) -> list[dict]:
    """latest n quarterly zip files of each (13F quarters are ~100 MB+ each, so few by default)"""
    st, sess, out = Store(root, "sec_filings"), sess or _session(), []
    for kind, page in SEC_PAGES.items():
        try:
            html = _get(sess, page).text
        except Exception as e:  # noqa: BLE001
            out.append(st.fail(kind, page, f"{type(e).__name__}: {e}"))
            continue
        links = list(dict.fromkeys(re.findall(r'href="([^"]+\.zip)"', html)))
        links = sorted(links, key=lambda u: _sec_period(u), reverse=True)[: n_form345 if kind == "form345" else n_form13f]
        if not links:
            out.append(st.fail(kind, page, "no .zip links found on the index page (layout changed?)"))
        for href in links:
            url = href if href.startswith("http") else "https://www.sec.gov" + href
            try:
                out.append(st.save(kind, url.rsplit("/", 1)[-1], _get(sess, url, timeout=600).content, url, period=_sec_period(url)))
            except Exception as e:  # noqa: BLE001
                out.append(st.fail(kind, url, f"{type(e).__name__}: {e}"))
            time.sleep(pause)
    return out


def _sec_period(u: str) -> str:
    m = re.search(r"(\d{4})q(\d)", u)
    if m:
        return f"{m[1]}Q{m[2]}"
    m = re.search(r"(\d{2})([a-z]{3})(\d{4})", u)            # 13F names like 01dec2024-28feb2025_form13f.zip
    months = "janfebmaraprmayjunjulaugsepoctnovdec"
    return f"{m[3]}-{months.index(m[2]) // 3 + 1:02d}-{m[1]}" if m and m[2] in months else u


def insider_purchases(zip_path: Path) -> "list[dict]":
    """open-market purchases (transaction code P) from one Form 3/4/5 quarterly zip, keyed by FILING_DATE (point in time)"""
    import csv
    import io
    import zipfile
    with zipfile.ZipFile(zip_path) as z:
        names = {n.upper().rsplit("/", 1)[-1]: n for n in z.namelist()}
        sub = {r["ACCESSION_NUMBER"]: r for r in csv.DictReader(io.TextIOWrapper(z.open(names["SUBMISSION.TSV"]), "utf-8"), delimiter="\t")}
        out = []
        for r in csv.DictReader(io.TextIOWrapper(z.open(names["NONDERIV_TRANS.TSV"]), "utf-8"), delimiter="\t"):
            if r.get("TRANS_CODE") != "P":
                continue
            s = sub.get(r["ACCESSION_NUMBER"], {})
            out.append({"accession": r["ACCESSION_NUMBER"], "filing_date": s.get("FILING_DATE"), "issuer_cik": s.get("ISSUERCIK"),
                        "ticker": s.get("ISSUERTRADINGSYMBOL"), "trans_date": r.get("TRANS_DATE"), "shares": r.get("TRANS_SHARES"),
                        "price": r.get("TRANS_PRICEPERSHARE"), "form": s.get("DOCUMENT_TYPE")})
        return out


# ---------------------------------------------------------------- DBnomics coverage assessment
def fetch_dbnomics(root: Path, sess=None, mapping=None) -> list[dict]:
    st, sess, out = Store(root, "dbnomics"), sess or _session(), []
    rows = []
    for label, sid in mapping or DBNOMICS_MAP:
        url = f"https://api.db.nomics.world/v22/series/{sid}"
        try:
            j = _get(sess, url, params={"observations": 1, "format": "json"}).json()
            docs = (j.get("series") or {}).get("docs") or []
            if not docs:
                rows.append({"ours": label, "dbnomics_id": sid, "found": False})
                continue
            d = docs[0]
            per = [p for p, v in zip(d.get("period", []), d.get("value", [])) if v not in (None, "NA")]
            rows.append({"ours": label, "dbnomics_id": sid, "found": True, "first": per[0] if per else None, "last": per[-1] if per else None,
                         "n_obs": len(per), "indexed_at": d.get("indexed_at"), "dataset_name": d.get("dataset_name")})
        except Exception as e:  # noqa: BLE001
            rows.append({"ours": label, "dbnomics_id": sid, "found": None, "error": f"{type(e).__name__}"})
    rel = _now()[:10]
    out.append(st.save(rel, "coverage.json", json.dumps(rows, indent=1).encode(), "https://api.db.nomics.world/v22/series/..."))
    return out


def verify(root: Path) -> dict:
    """re-hash every stored raw file against its manifest entry"""
    res = {}
    for name in DATASETS:
        st = Store(root, name)
        bad, n = [], 0
        for e in st.entries():
            if e["event"] in ("downloaded", "changed_upstream"):
                p = st.dir / e["file"]
                n += 1
                if not p.exists() or sha256_file(p) != e["sha256"]:
                    bad.append(e["file"])
        res[name] = {"files": n, "bad": bad}
    return res


def write_docs(root: Path) -> None:
    for name, m in DATASETS.items():
        st = Store(root, name)
        p = st.dir / "DATASET.md"
        if not p.exists():
            p.write_text(f"# {m['title']}\n\n- Source: {m['source']}\n- Licence: {m['licence']}\n- Citation: {m['citation']}\n"
                         f"- Point-in-time, survivorship and revisions: {m['pit']}\n\nRaw files: `raw/<release>/` (never modified). "
                         f"Manifest: `manifest.jsonl` (url, release, retrieved_at, sha256, bytes). Data dictionary: see the provider "
                         f"documentation files stored with each release.\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "verify"])
    ap.add_argument("what", nargs="?", default="all", choices=["osap", "jkp", "sec", "dbnomics", "all"])
    ap.add_argument("--root", type=Path, default=ROOT)
    a = ap.parse_args(argv)
    write_docs(a.root)
    if a.cmd == "verify":
        r = verify(a.root)
        print(json.dumps(r, indent=1))
        return 1 if any(v["bad"] for v in r.values()) else 0
    fns = {"osap": fetch_osap, "jkp": fetch_jkp, "sec": fetch_sec, "dbnomics": fetch_dbnomics}
    res = {k: f(a.root) for k, f in fns.items() if a.what in (k, "all")}
    summ = {k: {e: sum(1 for r in v if r["event"] == e) for e in {r["event"] for r in v}} for k, v in res.items()}
    print(json.dumps(summ, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
