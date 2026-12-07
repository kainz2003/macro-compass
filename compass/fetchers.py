"""Data fetchers. Every fetcher fails soft: it returns what it got and logs what it missed,
so one dead endpoint degrades the dashboard instead of breaking the build."""
from __future__ import annotations

import io
import json
import logging
import os
import time

import pandas as pd
import requests

from . import config

log = logging.getLogger("compass")
UA = {"User-Agent": "macro-compass/1.0 (+https://github.com)"}


def _get(url: str, *, params=None, timeout=30, tries=3, headers=None) -> requests.Response | None:
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=headers or UA, timeout=timeout)
            if r.status_code == 200:
                return r
            log.warning("HTTP %s from %s", r.status_code, url)
        except requests.RequestException as e:
            log.warning("request failed (%s/%s) %s: %s", i + 1, tries, url, e)
        time.sleep(2 * (i + 1))
    return None


# ---------------------------------------------------------------- IMF WEO (DataMapper)
def fetch_imf() -> dict:
    """{indicator: {iso3: {year(int): value}}} plus the WEO vintage label."""
    out, vintage = {}, None
    isos = {c[0] for c in config.COUNTRIES}
    for ind in config.IMF_INDICATORS:
        r = _get(f"https://www.imf.org/external/datamapper/api/v1/{ind}")
        if not r:
            continue
        vals = r.json().get("values", {}).get(ind, {})
        out[ind] = {iso: {int(y): float(v) for y, v in s.items() if v is not None}
                    for iso, s in vals.items() if iso in isos}
        log.info("IMF %s: %d countries", ind, len(out[ind]))
    r = _get("https://www.imf.org/external/datamapper/api/v1/indicators")
    if r:
        try:
            vintage = r.json()["indicators"]["NGDP_RPCH"].get("source")
        except Exception:  # noqa: BLE001
            pass
    return {"data": out, "vintage": vintage}


# ---------------------------------------------------------------- OECD CLI (+ DBnomics fallback)
OECD_CLI_URL = ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI/"
                ".M.LI...AA...H")


def fetch_oecd_cli(start: str = "2023-01", meta: dict | None = None) -> dict[str, pd.Series]:
    """Amplitude-adjusted composite leading indicator (100 = long-term trend), monthly.
    If `meta` is given, records which endpoint served each country under meta["source"]."""
    series: dict[str, pd.Series] = {}
    src = meta.setdefault("source", {}) if meta is not None else {}
    r = _get(OECD_CLI_URL, params={"startPeriod": start, "dimensionAtObservation": "AllDimensions",
                                   "format": "csvfilewithlabels"}, timeout=60)
    if r:
        try:
            df = pd.read_csv(io.StringIO(r.text))
            df = df[["REF_AREA", "TIME_PERIOD", "OBS_VALUE"]].dropna()
            for iso, g in df.groupby("REF_AREA"):
                s = g.set_index(pd.PeriodIndex(g["TIME_PERIOD"], freq="M"))["OBS_VALUE"].sort_index()
                series[iso] = s.astype(float)
                src[iso] = "oecd"
        except Exception as e:  # noqa: BLE001
            log.warning("OECD CLI parse failed: %s", e)
    missing = [c[0] for c in config.COUNTRIES if c[4] and c[0] not in series]
    for iso in missing:
        s = _dbnomics_cli(iso)
        if s is not None:
            series[iso] = s
            src[iso] = "dbnomics"
    log.info("OECD CLI: %d countries", len(series))
    return series


def _dbnomics_cli(iso: str) -> pd.Series | None:
    dims = json.dumps({"REF_AREA": [iso], "MEASURE": ["LI"], "ADJUSTMENT": ["AA"], "METHODOLOGY": ["H"]})
    r = _get("https://api.db.nomics.world/v22/series/OECD/DSD_STES@DF_CLI",
             params={"dimensions": dims, "observations": 1}, tries=1)
    if not r:
        return None
    try:
        doc = r.json()["series"]["docs"][0]
        s = pd.Series(doc["value"], index=pd.PeriodIndex(doc["period"], freq="M")).replace("NA", None)
        return s.dropna().astype(float)
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- FRED
def fetch_fred(start: str = "2018-01-01", meta: dict | None = None) -> dict[str, pd.Series]:
    """If `meta` is given, records the endpoint used per series under meta["source"]."""
    key = os.environ.get("FRED_API_KEY")
    out = {}
    src = meta.setdefault("source", {}) if meta is not None else {}
    for sid in config.FRED_SERIES:
        s = None
        if key:
            r = _get("https://api.stlouisfed.org/fred/series/observations",
                     params={"series_id": sid, "api_key": key, "file_type": "json",
                             "observation_start": start})
            if r:
                obs = r.json().get("observations", [])
                s = pd.Series({o["date"]: o["value"] for o in obs})
                src[sid] = "api"
        if s is None:
            r = _get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": sid, "cosd": start})
            if r:
                df = pd.read_csv(io.StringIO(r.text))
                s = df.set_index(df.columns[0])[df.columns[1]]
                src[sid] = "csv"
        if s is not None:
            s = pd.to_numeric(s.replace(".", None), errors="coerce").dropna()
            s.index = pd.to_datetime(s.index)
            if s.empty:
                src.pop(sid, None)
                continue
            out[sid] = s
    log.info("FRED: %d/%d series", len(out), len(config.FRED_SERIES))
    return out


# ---------------------------------------------------------------- Yahoo Finance
def fetch_prices(tickers: list[str], period: str = "2y") -> pd.DataFrame:
    import yfinance as yf
    frames = []
    for i in range(0, len(tickers), 80):
        chunk = tickers[i:i + 80]
        try:
            df = yf.download(chunk, period=period, auto_adjust=True, progress=False,
                             threads=True, group_by="column")["Close"]
            if isinstance(df, pd.Series):
                df = df.to_frame(chunk[0])
            frames.append(df)
        except Exception as e:  # noqa: BLE001
            log.warning("yfinance download failed for chunk %d: %s", i, e)
    if not frames:
        return pd.DataFrame()
    px = pd.concat(frames, axis=1)
    px = px.loc[:, ~px.columns.duplicated()].dropna(how="all", axis=1)
    log.info("prices: %d/%d tickers", px.shape[1], len(tickers))
    return px


INFO_KEYS = ["shortName", "sector", "country", "marketCap", "forwardPE", "trailingPE",
             "returnOnEquity", "operatingMargins", "grossMargins", "debtToEquity",
             "targetMeanPrice", "currentPrice", "recommendationMean", "numberOfAnalystOpinions",
             # raw inputs kept for Phase 2 verification
             "sharesOutstanding", "forwardEps", "currency", "financialCurrency", "quoteType"]


def fetch_fundamentals(tickers: list[str], pause: float = 0.25, meta: dict | None = None) -> dict[str, dict]:
    """{ticker: record}. A ticker whose call raised twice is absent; a call that returned an empty
    payload is stored as {} so it counts as retrieved-but-invalid, never as valid data.
    If `meta` is given, the UTC time each ticker's response arrived is recorded under
    meta["per_ticker_retrieved_at"]."""
    import yfinance as yf
    from .sources import utcnow
    out = {}
    stamps = meta.setdefault("per_ticker_retrieved_at", {}) if meta is not None else {}
    for t in tickers:
        for attempt in range(2):
            try:
                info = yf.Ticker(t).info or {}
                rec = {k: info.get(k) for k in INFO_KEYS}
                out[t] = rec if any(v is not None for v in rec.values()) else {}
                stamps[t] = utcnow()
                break
            except Exception as e:  # noqa: BLE001
                if attempt:
                    log.warning("fundamentals failed %s: %s", t, e)
                time.sleep(1.5)
        time.sleep(pause)
    log.info("fundamentals: %d/%d tickers returned a response", len(out), len(tickers))
    return out


# ---------------------------------------------------------------- SEC Company Facts (XBRL)
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"


def fetch_sec(tickers: list[str], meta: dict | None = None) -> dict[str, dict]:
    """{ticker: extracted SEC metrics}. Full Company Facts documents are parsed on arrival and
    discarded; only the TTM figures, periods, tags and filing dates are kept. Fails soft per ticker:
    status is "ok" / "not_eligible" / "no_cik" / "fetch_failed" / "parse_failed"."""
    from . import verify
    from .sources import utcnow
    headers = {"User-Agent": os.environ.get("SEC_USER_AGENT") or config.SEC["user_agent"],
               "Accept-Encoding": "gzip, deflate"}
    r = _get(SEC_TICKERS_URL, headers=headers)
    if not r:
        log.warning("SEC ticker map unavailable; skipping SEC verification")
        return {}
    try:
        ciks = {str(v["ticker"]).upper(): int(v["cik_str"]) for v in r.json().values()}
    except Exception as e:  # noqa: BLE001
        log.warning("SEC ticker map parse failed: %s", e)
        return {}
    out = {}
    for t in tickers:
        cik = ciks.get(t.upper().replace(".", "-"))
        if cik is None:
            out[t] = {"status": "no_cik", "eligible": False, "reason": "ticker not in SEC company list"}
            continue
        r = _get(SEC_FACTS_URL.format(cik=cik), headers=headers, tries=2, timeout=60)
        if not r:
            out[t] = {"status": "fetch_failed", "cik": cik, "eligible": False, "reason": "Company Facts request failed"}
        else:
            try:
                out[t] = {"cik": cik, "retrieved_at": utcnow(), **verify.extract_sec_metrics(r.json())}
            except Exception as e:  # noqa: BLE001
                out[t] = {"status": "parse_failed", "cik": cik, "eligible": False, "reason": str(e)[:200]}
        time.sleep(config.SEC["pause"])
    log.info("SEC: %d/%d tickers eligible", sum(1 for v in out.values() if v.get("eligible")), len(tickers))
    return out
