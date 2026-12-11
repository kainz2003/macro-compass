"""Point-in-time macro and financial data store (docs/research/pit/macro.json).

Every observation keeps when it became known, so forecasts and backtests can ask "what was known on date t?".

DATA MODEL (per series)
  meta: id, label, source, frequency, unit, publication_lag_days, vintage_method, retrieved_at, provenance URL
  obs:  [[period, value, known_from, latest_value]]
        period      the observation period (YYYY-MM-DD; month and week series use their first day / week end)
        value       the FIRST published value (ALFRED output_type=4) where vintages exist, else the observed value
        known_from  date the value became public: ALFRED's first realtime_start, or period end + publication lag
        latest      today's (revised) value; differs from `value` when the series was revised
VINTAGE METHODS
  alfred_first   US series with ALFRED vintages: first release and its publication date (intermediate revisions are
                 not stored: a backtest using `value` at `known_from` sees exactly the first print, never a later
                 revision; conservative and look-ahead free)
  market         daily market series that are not revised (yields, spreads): known the next business day
  lagged_latest  sources without vintages in this store (ECB, FRED-only series): today's value, released after the
                 documented publication lag. Revisions are NOT captured: flagged in every output.
SOURCES: FRED / ALFRED (free API key FRED_API_KEY, already a repository secret), ECB Data Portal (SDMX CSV, no key).
  ISM PMI is licensed and not on FRED: the Philadelphia Fed manufacturing activity index is used as a labelled proxy.
  Statistics Canada (WDS REST, keyless), ONS (website CSV generator, keyless) and BIS effective exchange rates
  (SDMX CSV, keyless) are wired; their vintages build forward from the first collection (no free archives).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import logging
import os
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .history import read_json, write_json_atomic

log = logging.getLogger("compass")
FRED_OBS = "https://api.stlouisfed.org/fred/series/observations"
ECB_URL = "https://data-api.ecb.europa.eu/service/data/{flow}/{key}?format=csvdata&startPeriod={start}"

# id: (label, source, frequency, unit, publication lag in days after period end, vintage method, theme)
SERIES = {
    "CPILFESL": ("US core CPI (index)", "alfred", "M", "index", 14, "alfred_first", "inflation"),
    "PCEPILFE": ("US core PCE prices (index)", "alfred", "M", "index", 30, "alfred_first", "inflation"),
    "INDPRO": ("US industrial production (index)", "alfred", "M", "index", 16, "alfred_first", "growth"),
    "RSAFS": ("US retail and food services sales ($m)", "alfred", "M", "USD m", 15, "alfred_first", "growth"),
    "PAYEMS": ("US nonfarm payrolls (000s)", "alfred", "M", "thousands", 5, "alfred_first", "labour"),
    "UNRATE": ("US unemployment rate", "alfred", "M", "%", 5, "alfred_first", "labour"),
    "GACDFSA": ("Philadelphia Fed manufacturing activity (PMI proxy)", "alfred", "M", "diffusion", 0, "alfred_first", "growth"),
    "UMCSENT": ("University of Michigan consumer sentiment", "alfred", "M", "index", 0, "alfred_first", "growth"),
    "BUSLOANS": ("US commercial and industrial loans ($bn)", "alfred", "M", "USD bn", 10, "alfred_first", "credit"),
    "BAMLH0A0HYM2": ("US high-yield OAS", "fred", "D", "%", 1, "market", "credit"),
    "DGS3MO": ("US 3-month Treasury yield", "fred", "D", "%", 1, "market", "rates"),
    "DGS2": ("US 2-year Treasury yield", "fred", "D", "%", 1, "market", "rates"),
    "DGS10": ("US 10-year Treasury yield", "fred", "D", "%", 1, "market", "rates"),
    "T10YIE": ("US 10-year breakeven inflation", "fred", "D", "%", 1, "market", "inflation"),
    "DFII10": ("US 10-year real yield (TIPS)", "fred", "D", "%", 1, "market", "rates"),
    "WALCL": ("Federal Reserve total assets ($m)", "fred", "W", "USD m", 1, "lagged_latest", "liquidity"),
    "WRESBAL": ("US bank reserve balances ($bn)", "fred", "W", "USD bn", 1, "lagged_latest", "liquidity"),
    "RRPONTSYD": ("Fed overnight reverse repo ($bn)", "fred", "D", "USD bn", 1, "market", "liquidity"),
    "WTREGEN": ("US Treasury General Account ($m)", "fred", "W", "USD m", 1, "lagged_latest", "liquidity"),
    "M2SL": ("US M2 money stock ($bn)", "alfred", "M", "USD bn", 25, "alfred_first", "liquidity"),
    "NFCI": ("Chicago Fed financial conditions index", "fred", "W", "index", 5, "lagged_latest", "credit"),
    "THREEFYTP10": ("US 10-year term premium (Kim-Wright model, Federal Reserve Board)", "fred", "D", "%", 1, "lagged_latest", "rates"),
    "A191RL1Q225SBEA": ("US real GDP growth (% q/q annualised, advance estimate)", "alfred", "Q", "%", 30, "alfred_first", "growth"),
    "DCOILWTICO": ("WTI crude oil ($/bbl)", "fred", "D", "USD", 1, "market", "commodities"),
    "CES0500000003": ("US average hourly earnings, private ($)", "alfred", "M", "USD", 5, "alfred_first", "labour"),
    "DRTSCILM": ("US banks tightening C&I lending standards (net %, SLOOS)", "fred", "Q", "%", 35, "lagged_latest", "credit"),
    "BAMLC0A0CM": ("US investment-grade OAS", "fred", "D", "%", 1, "market", "credit"),
    "FYFSGDA188S": ("US federal surplus/deficit (% GDP)", "fred", "A", "% GDP", 120, "lagged_latest", "fiscal"),
    "GFDEGDQ188S": ("US federal debt (% GDP)", "fred", "Q", "% GDP", 90, "lagged_latest", "fiscal"),
    "A091RC1Q027SBEA": ("US federal interest payments ($bn, SAAR)", "alfred", "Q", "USD bn", 30, "alfred_first", "fiscal"),
    "USREC": ("NBER US recession indicator (1 = recession)", "fred", "M", "0/1", 365, "lagged_latest", "growth"),
    "DTWEXBGS": ("US broad trade-weighted dollar", "fred", "D", "index", 1, "market", "fx"),
    "GOLDAMGBD228NLBM": ("Gold price, London (USD/oz)", "fred", "D", "USD", 1, "market", "commodities"),
    "STATCAN:v41690973": ("Canada CPI, all items (index)", "statcan", "M", "index", 20, "lagged_latest", "inflation"),
    "STATCAN:v108785713": ("Canada CPI-trim (core), % y/y", "statcan", "M", "%", 20, "lagged_latest", "inflation"),
    "STATCAN:v108785714": ("Canada CPI-median (core), % y/y", "statcan", "M", "%", 20, "lagged_latest", "inflation"),
    "STATCAN:v2062815": ("Canada unemployment rate (LFS)", "statcan", "M", "%", 8, "lagged_latest", "labour"),
    "STATCAN:v65201210": ("Canada GDP at basic prices, monthly (C$m chained)", "statcan", "M", "CAD m", 60, "lagged_latest", "growth"),
    "ONS:D7G7:mm23": ("UK CPI annual rate", "ons", "M", "%", 17, "lagged_latest", "inflation"),
    "ONS:L55O:mm23": ("UK CPIH annual rate", "ons", "M", "%", 17, "lagged_latest", "inflation"),
    "ONS:MGSX:lms": ("UK unemployment rate (16+, LFS)", "ons", "M", "%", 45, "lagged_latest", "labour"),
    "BIS:REER:US": ("US real effective exchange rate (BIS broad)", "bis", "M", "index", 20, "lagged_latest", "fx"),
    "BIS:REER:XM": ("Euro area REER (BIS broad)", "bis", "M", "index", 20, "lagged_latest", "fx"),
    "BIS:REER:GB": ("UK REER (BIS broad)", "bis", "M", "index", 20, "lagged_latest", "fx"),
    "BIS:REER:CA": ("Canada REER (BIS broad)", "bis", "M", "index", 20, "lagged_latest", "fx"),
    "BIS:REER:JP": ("Japan REER (BIS broad)", "bis", "M", "index", 20, "lagged_latest", "fx"),
    "BIS:REER:CN": ("China REER (BIS broad)", "bis", "M", "index", 20, "lagged_latest", "fx"),
    "ECB:ICP.M.U2.N.XEF000.4.ANR": ("Euro area core HICP (ex energy, food), % y/y", "ecb", "M", "%", 17, "lagged_latest", "inflation"),
    "ECB:YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y": ("Euro area AAA 10-year spot yield", "ecb", "D", "%", 1, "market", "rates"),
    "ECB:YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y": ("Euro area AAA 2-year spot yield", "ecb", "D", "%", 1, "market", "rates"),
    "ECB:ILM.W.U2.C.T000000.Z5.Z01": ("Eurosystem total assets (EUR m)", "ecb", "W", "EUR m", 2, "lagged_latest", "liquidity"),
    "ECB:BSI.M.U2.Y.V.M30.X.I.U2.2300.Z01.A": ("Euro area M3, % y/y", "ecb", "M", "%", 28, "lagged_latest", "liquidity"),
}


def _period_end(period: str, freq: str) -> date:
    d = date.fromisoformat(period[:10])
    if freq == "M":
        nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        return nxt - timedelta(days=1)
    if freq == "Q":
        m = ((d.month - 1) // 3) * 3 + 3
        return date(d.year + (m == 12 and False), m % 12 + 1, 1) - timedelta(days=1) if m < 12 else date(d.year, 12, 31)
    if freq == "A":
        return date(d.year, 12, 31)
    return d


def known_from(period: str, freq: str, lag_days: int) -> str:
    return (_period_end(period, freq) + timedelta(days=lag_days)).isoformat()


# ------------------------------------------------------------------ loaders (network; mocked in tests)
def _http(url: str, params: dict | None = None, timeout: int = 60) -> str | None:
    from .fetchers import _get
    r = _get(url, params=params, timeout=timeout)
    return r.text if r is not None else None


def load_alfred(sid: str, key: str, get=_http, start: str = "1990-01-01") -> list[list]:
    """first releases (output_type=4) joined with latest values; [[period, first, known_from, latest]]"""
    first = json.loads(get(FRED_OBS, {"series_id": sid, "api_key": key, "file_type": "json", "output_type": 4, "observation_start": start,
                                      "realtime_start": "1776-07-04", "realtime_end": "9999-12-31"}) or "{}").get("observations", [])
    latest = json.loads(get(FRED_OBS, {"series_id": sid, "api_key": key, "file_type": "json", "observation_start": start}) or "{}").get("observations", [])
    lv = {o["date"]: float(o["value"]) for o in latest if o.get("value") not in (".", None, "")}
    out = []
    for o in first:
        if o.get("value") in (".", None, ""):
            continue
        out.append([o["date"], float(o["value"]), o["realtime_start"], lv.get(o["date"])])
    return out


def load_fred(sid: str, key: str | None, freq: str, lag: int, get=_http, start: str = "1990-01-01") -> list[list]:
    if key:
        obs = json.loads(get(FRED_OBS, {"series_id": sid, "api_key": key, "file_type": "json", "observation_start": start}) or "{}").get("observations", [])
        rows = [(o["date"], o["value"]) for o in obs]
    else:                                                       # keyless CSV fallback (same data, no vintages)
        txt = get("https://fred.stlouisfed.org/graph/fredgraph.csv", {"id": sid, "cosd": start}) or ""
        rows = [(r[0], r[1]) for r in csv.reader(io.StringIO(txt)) if r and r[0][:1].isdigit()]
    out = []
    for d, v in rows:
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        out.append([d, x, known_from(d, freq, lag), x])
    return out


def load_ecb(sid: str, freq: str, lag: int, get=_http, start: str = "1999-01") -> list[list]:
    flow, key = sid.split(":", 1)[1].split(".", 1)
    txt = get(ECB_URL.format(flow=flow, key=key, start=start)) or ""
    out = []
    for r in csv.DictReader(io.StringIO(txt)):
        p, v = r.get("TIME_PERIOD"), r.get("OBS_VALUE")
        if not p or v in (None, "", "NaN"):
            continue
        per = p + "-01" if len(p) == 7 else p if len(p) == 10 else None
        if per is None and "-W" in p:                           # ISO week -> Friday of that week
            y, w = p.split("-W")
            per = date.fromisocalendar(int(y), int(w), 5).isoformat()
        if per is None:
            continue
        out.append([per, float(v), known_from(per, freq, lag), float(v)])
    return out


STATCAN_URL = "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromVectorsAndLatestNPeriods"
ONS_URL = "https://www.ons.gov.uk/generator?format=csv&uri=/{path}"
ONS_PATHS = {"D7G7": "economy/inflationandpriceindices/timeseries/d7g7/mm23", "L55O": "economy/inflationandpriceindices/timeseries/l55o/mm23",
             "MGSX": "employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms"}


def load_statcan(sid: str, freq: str, lag: int, post=None, n: int = 240) -> list[list]:
    """Statistics Canada WDS (keyless). Uses the release time StatCan reports as `known_from` when present."""
    import requests
    vid = int(sid.split(":v")[1])
    if post is None:
        r = requests.post(STATCAN_URL, json=[{"vectorId": vid, "latestN": n}], timeout=60)
        r.raise_for_status()
        js = r.json()
    else:
        js = post(STATCAN_URL, [{"vectorId": vid, "latestN": n}])
    pts = ((js or [{}])[0].get("object") or {}).get("vectorDataPoint") or []
    out = []
    for p in pts:
        if p.get("value") is None:
            continue
        per = p["refPer"][:10]
        kf = (p.get("releaseTime") or "")[:10] or known_from(per, freq, lag)
        out.append([per, float(p["value"]), kf, float(p["value"])])
    return out


def load_ons(sid: str, freq: str, lag: int, get=_http) -> list[list]:
    """ONS time series via the website CSV generator (keyless). Monthly rows look like "2025 JAN"."""
    cdid = sid.split(":")[1]
    txt = get(ONS_URL.format(path=ONS_PATHS[cdid])) or ""
    mon = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}
    out = []
    for r in csv.reader(io.StringIO(txt)):
        if len(r) < 2:
            continue
        k = r[0].strip().strip('"').split()
        if len(k) == 2 and k[0].isdigit() and k[1] in mon:
            try:
                v = float(r[1])
            except ValueError:
                continue
            per = f"{k[0]}-{mon[k[1]]:02d}-01"
            out.append([per, v, known_from(per, freq, lag), v])
    return out


def load_bis_reer(sid: str, freq: str, lag: int, get=_http) -> list[list]:
    cc = sid.split(":")[2]
    txt = get(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.R.B.{cc}", {"format": "csv", "startPeriod": "1994-01"}) or ""
    out = []
    for r in csv.DictReader(io.StringIO(txt)):
        p, v = r.get("TIME_PERIOD"), r.get("OBS_VALUE")
        if p and v not in (None, "", "NaN"):
            per = p[:7] + "-01"
            out.append([per, float(v), known_from(per, freq, lag), float(v)])
    return out


def build(docs: Path, get=_http, key: str | None = None, now: str | None = None, post=None) -> dict:
    key = key if key is not None else os.environ.get("FRED_API_KEY")
    now = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    path = Path(docs) / "research/pit/macro.json"
    prev = (read_json(path, None) or {}).get("series", {})
    out, status = {}, {}
    for sid, (label, src, freq, unit, lag, method, theme) in SERIES.items():
        try:
            if src == "alfred" and key:
                obs = load_alfred(sid, key, get)
            elif src == "ecb":
                obs = load_ecb(sid, freq, lag, get)
            elif src == "statcan":
                obs = load_statcan(sid, freq, lag, post)
            elif src == "ons":
                obs = load_ons(sid, freq, lag, get)
            elif src == "bis":
                obs = load_bis_reer(sid, freq, lag, get)
            else:
                obs = load_fred(sid, key, freq, lag, get)
                if src == "alfred":
                    method = "lagged_latest"                    # no key: vintages unavailable, flagged
            if not obs:
                raise ValueError("no observations")
            # a vintage once recorded is never rewritten: keep earlier first-release values and dates
            old = {o[0]: o for o in (prev.get(sid) or {}).get("obs", [])}
            obs = [[o[0], old[o[0]][1], old[o[0]][2], o[3]] if o[0] in old and method != "market" else o for o in obs]
            out[sid] = {"id": sid, "label": label, "source": src, "frequency": freq, "unit": unit, "publication_lag_days": lag, "vintage_method": method,
                        "theme": theme, "retrieved_at": now, "obs": obs}
            status[sid] = {"ok": True, "obs": len(obs), "last": obs[-1][0]}
        except Exception as e:  # noqa: BLE001 - one failed series never blocks the others; the previous copy is kept
            if sid in prev:
                out[sid] = prev[sid] | {"stale": True}
            status[sid] = {"ok": False, "error": str(e)[:120], "kept_previous": sid in prev}
    write_json_atomic(path, {"meta": {"generated": now, "method": __doc__.strip(), "status": status}, "series": out})
    return {"ok": sum(1 for s in status.values() if s["ok"]), "failed": [k for k, s in status.items() if not s["ok"]]}


# ------------------------------------------------------------------ point-in-time queries
class PIT:
    def __init__(self, store: dict):
        self.s = store.get("series", {})
        self._idx = {}

    def has(self, sid: str) -> bool:
        return sid in self.s and bool(self.s[sid]["obs"])

    def known(self, sid: str, asof: str) -> list[tuple[str, float]]:
        """all (period, value) observations public on `asof`, using first-release values (never later revisions)"""
        if sid not in self._idx:
            obs = sorted(self.s[sid]["obs"], key=lambda o: o[2])
            self._idx[sid] = ([o[2] for o in obs], obs)
        keys, obs = self._idx[sid]
        got = obs[:bisect_right(keys, asof)]
        return sorted(((o[0], o[1]) for o in got), key=lambda x: x[0])

    def last(self, sid: str, asof: str) -> tuple[str, float] | None:
        k = self.known(sid, asof)
        return k[-1] if k else None

    def yoy(self, sid: str, asof: str) -> float | None:
        """latest year-on-year % change known at `asof` (monthly series), both points as first published"""
        k = dict(self.known(sid, asof))
        if not k:
            return None
        p = max(k)
        y0 = f"{int(p[:4]) - 1}{p[4:]}"
        return (k[p] / k[y0] - 1) * 100 if k.get(y0) else None

    def change(self, sid: str, asof: str, days: int) -> float | None:
        k = self.known(sid, asof)
        if not k:
            return None
        cut = (date.fromisoformat(k[-1][0]) - timedelta(days=days)).isoformat()
        base = [v for p, v in k if p <= cut]
        return k[-1][1] - base[-1] if base else None


def monitor(store: dict, asof: str | None = None) -> dict:
    """latest point-in-time readings for the regime, liquidity and credit dashboards"""
    asof = asof or date.today().isoformat()
    P = PIT(store)
    g = lambda s: P.last(s, asof)[1] if P.has(s) and P.last(s, asof) else None  # noqa: E731
    out = {"asof": asof}
    if P.has("CPILFESL"):
        out["core_cpi_yoy"] = P.yoy("CPILFESL", asof)
    if P.has("PCEPILFE"):
        out["core_pce_yoy"] = P.yoy("PCEPILFE", asof)
    for s, k in (("INDPRO", "industrial_production_yoy"), ("RSAFS", "retail_sales_yoy"), ("PAYEMS", "payrolls_yoy"), ("BUSLOANS", "ci_loans_yoy"), ("M2SL", "m2_yoy")):
        if P.has(s):
            out[k] = P.yoy(s, asof)
    if g("DGS10") is not None and g("DGS3MO") is not None:
        out["curve_10y_3m"] = g("DGS10") - g("DGS3MO")
    if g("DGS10") is not None and g("DGS2") is not None:
        out["curve_10y_2y"] = g("DGS10") - g("DGS2")
    for s, k in (("BAMLH0A0HYM2", "hy_oas"), ("T10YIE", "breakeven_10y"), ("DFII10", "real_10y"), ("GACDFSA", "philly_fed"), ("NFCI", "nfci"), ("UNRATE", "unemployment")):
        if g(s) is not None:
            out[k] = g(s)
    if P.has("BAMLH0A0HYM2"):
        out["hy_oas_change_3m"] = P.change("BAMLH0A0HYM2", asof, 91)
        # Fed net liquidity (USD bn): assets - reverse repo - TGA.
    # Only calculate when all three observations are known as of this date.
    liquidity_series = ("WALCL", "RRPONTSYD", "WTREGEN")

    if all(P.has(s) for s in liquidity_series):
        w, r, t = (g(s) for s in liquidity_series)

        if all(v is not None for v in (w, r, t)):
            out["net_liquidity_bn"] = w / 1000 - r - t / 1000

        w0, r0, t0 = (
            P.change(s, asof, 91)
            for s in liquidity_series
        )

        if all(v is not None for v in (w0, r0, t0)):
            out["net_liquidity_change_3m_bn"] = (
                w0 / 1000 - r0 - t0 / 1000
            )

    for s, k in (
        ("ECB:ICP.M.U2.N.XEF000.4.ANR", "ea_core_hicp_yoy"),
        ("ECB:BSI.M.U2.Y.V.M30.X.I.U2.2300.Z01.A", "ea_m3_yoy"),
    ):
        if g(s) is not None:
            out[k] = g(s)

    a = g("ECB:YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y")
    b = g("ECB:YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y")

    if a is not None and b is not None:
        out["ea_curve_10y_2y"] = a - b

    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Refresh the point-in-time macro store (FRED/ALFRED, ECB)")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs)))


if __name__ == "__main__":
    main()
