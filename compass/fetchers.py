"""Data fetchers. Every fetcher fails soft: it returns what it got and logs what it missed,
so one dead endpoint degrades the dashboard instead of breaking the build."""
from __future__ import annotations

import io
import json
import logging
import os
import re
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
            # exception text can echo the full URL including query parameters: strip credentials before logging
            msg = re.sub(r"(api_key|apikey|api_token)=[^&\s]+", r"\1=REDACTED", str(e), flags=re.I)
            log.warning("request failed (%s/%s) %s: %s", i + 1, tries, url, msg)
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
             "sharesOutstanding", "forwardEps", "currency", "financialCurrency", "quoteType",
             "industry",
             # Phase 6A: same request, extra fields (provider fallbacks; unverified unless matched by SEC)
             "revenueGrowth", "earningsGrowth", "freeCashflow", "operatingCashflow", "totalCash", "totalDebt",
             "ebitda", "totalRevenue", "priceToBook", "bookValue", "returnOnAssets", "profitMargins",
             "enterpriseValue", "beta", "dividendYield", "payoutRatio", "trailingEps"]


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
                doc = r.json()
                out[t] = {"cik": cik, "retrieved_at": utcnow(), **verify.extract_sec_metrics(doc)}
                try:                                       # Phase 6A: dated financials from the same document
                    from . import financials
                    out[t]["financials"] = financials.extract(doc)
                except Exception as e:  # noqa: BLE001
                    out[t]["financials"] = {"status": "parse_failed", "reason": str(e)[:200]}
            except Exception as e:  # noqa: BLE001
                out[t] = {"status": "parse_failed", "cik": cik, "eligible": False, "reason": str(e)[:200]}
        time.sleep(config.SEC["pause"])
    log.info("SEC: %d/%d tickers eligible", sum(1 for v in out.values() if v.get("eligible")), len(tickers))
    return out


# ---------------------------------------------------------------- SEC geographic revenue (XBRL instances)
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SEC_ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"


def _pick_instance(names: list[str]) -> str | None:
    """XBRL instance in a filing folder: inline-XBRL extract (*_htm.xml) first, else a plain instance."""
    htm = [n for n in names if n.endswith("_htm.xml")]
    if htm:
        return htm[0]
    skip = ("_cal.xml", "_def.xml", "_lab.xml", "_pre.xml", "FilingSummary.xml", "MetaLinks.json")
    xml = [n for n in names if n.endswith(".xml") and not n.endswith(skip)]
    return xml[0] if xml else None


def fetch_geo(ciks: dict[str, int], cache: dict, today: str, meta: dict | None = None) -> dict:
    """Update the geographic-revenue cache {ticker: {cik, checked_at, annual_index, filings}}.

    1. At most every GEO["recheck_days"], ask EDGAR for each company's latest annual reports (cheap).
    2. Download XBRL instances not yet cached, latest report first across all companies, capped at
       GEO["max_new_per_run"] per run so a cold start fills in over a few daily runs.
    Each filing keeps accession, form, filing date, acceptance time and period end, so later analyses can
    select the exposure that had been published by any given date."""
    from datetime import date as _date

    from . import geo
    headers = {"User-Agent": os.environ.get("SEC_USER_AGENT") or config.SEC["user_agent"],
               "Accept-Encoding": "gzip, deflate"}
    cfg = config.GEO
    stats = {"checked": 0, "new_filings": 0, "failed": [], "pending": 0}
    if meta is not None:
        meta["stats"] = stats
    for t, cik in sorted(ciks.items()):
        ent = cache.setdefault(t, {"cik": cik, "filings": []})
        ent["cik"] = cik
        last = ent.get("checked_at")
        if last and (_date.fromisoformat(today) - _date.fromisoformat(last[:10])).days < cfg["recheck_days"]:
            continue
        r = _get(SEC_SUBMISSIONS_URL.format(cik=cik), headers=headers, tries=2)
        time.sleep(config.SEC["pause"])
        if not r:
            stats["failed"].append(t)
            continue
        try:
            rec = r.json()["filings"]["recent"]
            rows = [dict(zip(rec.keys(), vals)) for vals in zip(*rec.values())]
        except Exception:  # noqa: BLE001
            stats["failed"].append(t)
            continue
        stats["checked"] += 1
        ent["annual_index"] = [{"accession": x["accessionNumber"], "form": x.get("form"), "filed": x.get("filingDate"),
                                "accepted": x.get("acceptanceDateTime"), "period_end": x.get("reportDate")}
                               for x in rows if x.get("form") in cfg["annual_forms"]][: cfg["max_filings"]]
        ent["checked_at"] = today
    queue = []
    for t, ent in cache.items():
        have = {f["accession"] for f in ent.get("filings", [])}
        for pos, x in enumerate(ent.get("annual_index", [])):
            if x["accession"] not in have:
                queue.append((pos, t, x))
    queue.sort(key=lambda q: (q[0], q[1]))
    stats["pending"] = max(0, len(queue) - cfg["max_new_per_run"])
    for pos, t, x in queue[: cfg["max_new_per_run"]]:
        ent, cik = cache[t], cache[t]["cik"]
        base = SEC_ARCHIVE_URL.format(cik=cik, acc=x["accession"].replace("-", ""))
        idx = _get(base + "index.json", headers=headers, tries=2)
        time.sleep(config.SEC["pause"])
        if not idx:
            stats["failed"].append(t)
            continue
        name = _pick_instance([i["name"] for i in idx.json().get("directory", {}).get("item", [])])
        rec_out = {**x, "source": base + name if name else base}
        if not name:
            rec_out["status"] = "no_xbrl_instance"
        else:
            doc = _get(base + name, headers=headers, tries=2, timeout=90)
            time.sleep(config.SEC["pause"])
            if not doc:
                stats["failed"].append(t)
                continue                          # retried next run; nothing cached
            try:
                rec_out.update(geo.parse_instance(doc.content))
                try:
                    from . import segments
                    rec_out["business"] = segments.parse_business(doc.content, list(config.GEO["concepts"]))
                except Exception as e:  # noqa: BLE001 - geography stays valid if segment parsing fails
                    rec_out["business"] = {"status": "parse_failed", "reason": str(e)[:120]}
            except Exception as e:  # noqa: BLE001
                rec_out.update(status="parse_failed", reason=str(e)[:200])
        ent.setdefault("filings", []).append(rec_out)
        ent["filings"].sort(key=lambda f: f.get("filed") or "", reverse=True)
        stats["new_filings"] += 1
    log.info("SEC geography: %d companies checked, %d new filings, %d pending, %d failures",
             stats["checked"], stats["new_filings"], stats["pending"], len(stats["failed"]))
    return cache


# ---------------------------------------------------------------- country ETF sector weights (materiality)
def fetch_sector_weights(etfs: list[str]) -> dict[str, dict[str, float]]:
    """{etf: {sector_code: weight}} from Yahoo fund data; fails soft per ETF (missing ETFs simply absent)."""
    import yfinance as yf
    out = {}
    for t in etfs:
        try:
            sw = yf.Ticker(t).funds_data.sector_weightings or {}
            w = {config.YF_FUND_SECTOR[k]: float(v) for k, v in sw.items() if k in config.YF_FUND_SECTOR and v is not None}
            if w and sum(w.values()) > 0.5:
                out[t] = w
        except Exception as e:  # noqa: BLE001
            log.warning("sector weights failed %s: %s", t, e)
        time.sleep(0.2)
    log.info("country ETF sector weights: %d/%d", len(out), len(etfs))
    return out


# ---------------------------------------------------------------- Yahoo earnings + statements (Events & Earnings)
YF_STATEMENT_ROWS = {
    "income": {"revenue": ["Total Revenue", "Operating Revenue"], "operating_income": ["Operating Income"],
               "net_income": ["Net Income Common Stockholders", "Net Income"], "eps_diluted": ["Diluted EPS"]},
    "balance": {"assets": ["Total Assets"], "liabilities": ["Total Liabilities Net Minority Interest"],
                "equity": ["Stockholders Equity", "Common Stock Equity"], "cash": ["Cash And Cash Equivalents"], "total_debt": ["Total Debt"]},
    "cashflow": {"ocf": ["Operating Cash Flow"], "capex": ["Capital Expenditure"], "fcf": ["Free Cash Flow"]},
}


def _yf_frame(df) -> dict:
    """Statement DataFrame (rows = line items, columns = period ends) -> {item: {period_end: value}}. NaN is dropped,
    never turned into zero; an item Yahoo does not return is simply absent."""
    out: dict = {}
    if df is None or getattr(df, "empty", True):
        return out
    for group in YF_STATEMENT_ROWS.values():
        for item, rows in group.items():
            row = next((r for r in rows if r in df.index), None)
            if row is None:
                continue
            vals = {}
            for col, v in df.loc[row].items():
                try:
                    f = float(v)
                except (TypeError, ValueError):
                    continue
                if f == f:                                   # not NaN
                    vals[pd.Timestamp(col).date().isoformat()] = f
            if vals:
                out[item] = vals
    return out


def _num_or_none(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def fetch_earnings_yf(symbols: list[str], ticker=None, tries: int = 3, pause: float = 0.4, sleep=time.sleep) -> dict[str, dict]:
    """{symbol: earnings calendar, reported-vs-estimate history and quarterly/annual statements} from Yahoo (unofficial,
    unverified, no redistribution licence). Fails soft per symbol after `tries` attempts: status "fetch_failed" and
    nothing else, so a failed request can never overwrite stored data."""
    from .sources import utcnow
    if ticker is None:
        from .yahoo import CLIENT
        ticker = CLIENT.ticker                       # central client: shared pacing/cache conventions
    out = {}
    for s in symbols:
        last = None
        for i in range(tries):
            try:
                t = ticker(s)
                stm = {"quarterly": {}, "annual": {}}
                for kind, attrs in (("quarterly", ("quarterly_income_stmt", "quarterly_balance_sheet", "quarterly_cashflow")),
                                    ("annual", ("income_stmt", "balance_sheet", "cashflow"))):
                    for a in attrs:
                        stm[kind].update(_yf_frame(getattr(t, a, None)))
                cal = getattr(t, "calendar", None) or {}
                dates = [pd.Timestamp(d).date().isoformat() for d in (cal.get("Earnings Date") or []) if d is not None]
                hist = []
                eh = t.get_earnings_dates(limit=8)
                if eh is not None and not eh.empty:
                    for d, r in eh.iterrows():
                        hist.append({"date": pd.Timestamp(d).date().isoformat(), "eps_estimate": _num_or_none(r.get("EPS Estimate")),
                                     "eps_actual": _num_or_none(r.get("Reported EPS")), "surprise_pct": _num_or_none(r.get("Surprise(%)"))})
                if not stm["quarterly"] and not stm["annual"] and not hist and not dates:
                    raise ValueError("Yahoo returned no statements and no earnings data")
                out[s] = {"status": "ok", "source": "Yahoo Finance (unofficial; not verified)", "retrieved_at": utcnow(),
                          "calendar": {"next_earnings": dates, "eps_average": _num_or_none(cal.get("Earnings Average")),
                                       "revenue_average": _num_or_none(cal.get("Revenue Average"))},
                          "earnings_history": hist, "statements": stm}
                break
            except Exception as e:  # noqa: BLE001
                last = str(e)[:200]
                log.warning("Yahoo earnings %s attempt %d/%d failed: %s", s, i + 1, tries, last)
                sleep(2 * (i + 1))
        else:
            out[s] = {"status": "fetch_failed", "reason": last}
        sleep(pause)
    return out
