"""Live connectivity check for every free data source (one small request each). Run from GitHub Actions
(workflow `connectivity`, manual): the development sandbox cannot reach these hosts, so this is how live access is
verified. Prints a JSON report and writes it to the path given (an Actions artifact; never committed). Keys are read
from the environment and never printed."""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

CHECKS = {
    "FRED (API key)": ("GET", "https://api.stlouisfed.org/fred/series/observations", {"series_id": "DGS10", "file_type": "json", "limit": 1, "sort_order": "desc"}, "FRED_API_KEY"),
    "ALFRED vintages": ("GET", "https://api.stlouisfed.org/fred/series/observations", {"series_id": "PAYEMS", "file_type": "json", "output_type": 4, "realtime_start": "1776-07-04", "realtime_end": "9999-12-31", "observation_start": "2025-01-01"}, "FRED_API_KEY"),
    "FRED keyless CSV": ("GET", "https://fred.stlouisfed.org/graph/fredgraph.csv", {"id": "DGS10", "cosd": "2025-01-01"}, None),
    "ECB data portal": ("GET", "https://data-api.ecb.europa.eu/service/data/ICP/M.U2.N.XEF000.4.ANR", {"format": "csvdata", "lastNObservations": 1}, None),
    "Statistics Canada WDS": ("POST", "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromVectorsAndLatestNPeriods", [{"vectorId": 41690973, "latestN": 1}], None),
    "ONS": ("GET", "https://www.ons.gov.uk/generator", {"format": "csv", "uri": "/economy/inflationandpriceindices/timeseries/d7g7/mm23"}, None),
    "BIS (policy rates, EER)": ("GET", "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.R.B.US", {"format": "csv", "startPeriod": "2025-01"}, None),
    "OECD (CLI)": ("GET", "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,4.1/USA.M.LI...AA...H", {"startPeriod": "2025-01", "format": "csvfile"}, None),
    "IMF DataMapper": ("GET", "https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/USA", None, None),
    "World Bank": ("GET", "https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.KD.ZG", {"format": "json", "per_page": 1}, None),
    "SEC EDGAR": ("GET", "https://data.sec.gov/submissions/CIK0000320193.json", None, None),
    "Kenneth French library": ("HEAD", "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/49_Industry_Portfolios_CSV.zip", None, None),
    "Yahoo chart (unofficial)": ("GET", "https://query1.finance.yahoo.com/v8/finance/chart/SPY", {"range": "1d", "interval": "1d"}, None),
    "Federal Reserve RSS": ("GET", "https://www.federalreserve.gov/feeds/press_all.xml", None, None),
}


def check(session=None) -> dict:
    import requests
    s = session or requests.Session()
    ua = {"User-Agent": os.environ.get("SEC_USER_AGENT") or "macro-compass connectivity check (contact in repository)"}
    out = {}
    for name, (method, url, params, keyvar) in CHECKS.items():
        if keyvar and not os.environ.get(keyvar):
            out[name] = {"ok": False, "status": "skipped", "reason": f"{keyvar} not set"}
            continue
        p = dict(params or {}) if isinstance(params, dict) else params
        if keyvar:
            p["api_key"] = os.environ[keyvar]
        t0 = time.time()
        try:
            if method == "POST":
                r = s.post(url, json=p, headers=ua, timeout=30)
            elif method == "HEAD":
                r = s.head(url, headers=ua, timeout=30, allow_redirects=True)
            else:
                r = s.get(url, params=p, headers=ua, timeout=30)
            out[name] = {"ok": 200 <= r.status_code < 300, "status": r.status_code, "seconds": round(time.time() - t0, 2), "bytes": len(r.content or b"")}
        except Exception as e:  # noqa: BLE001
            out[name] = {"ok": False, "status": "error", "reason": type(e).__name__}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("connectivity.json"))
    rep = check()
    a = ap.parse_args()
    a.out.write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    print(f"{sum(1 for v in rep.values() if v['ok'])}/{len(rep)} sources reachable")


if __name__ == "__main__":
    main()
