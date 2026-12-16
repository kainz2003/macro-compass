"""Free global data collection for the research layer (30 economies, ~1,000 companies).

Runs in GitHub Actions (`factor-research`, stage `global`); every source is free. FRED and OpenFIGI keys are read from
the environment (FRED_API_KEY, OPENFIGI_API_KEY) and are never written to an output, a log line or a URL that is
logged. Outputs (docs/research/global/) hold derived facts, provenance and coverage only; the raw ETF holdings file
and raw API payloads stay in the Actions cache.

Sources and what each can and cannot do (checked December 2026):
  IMF WEO DataMapper   annual GDP growth, CPI inflation, unemployment incl. forecasts, all 30 incl. Taiwan; one
                       edition at a time (no vintage API); free reuse with attribution.
  World Bank WDI       annual actuals (revised), CC BY 4.0; no Taiwan; no vintages.
  OECD SDMX CLI        monthly leading indicators for OECD members + key partners; revised history only.
  BIS WS_CBPOL         central-bank policy rates (no Singapore: the MAS manages an exchange-rate band).
  FRED / ALFRED        not called by this stage: used by the daily update (production FRED series) and by the
                       stocks/factors/separation stages (ALFRED first releases). Only its key's presence is recorded.
  Yahoo Finance        country ETF prices as equity-market proxies (USD, unofficial endpoint).
  iShares ACWI CSV     today's holdings: a starting universe only, NOT historical membership.
  OpenFIGI (key)       ticker + MIC -> FIGI / composite FIGI / share-class FIGI (duplicate and share-class detection).
  GLEIF                LEI and legal / headquarters address (domicile) by exact legal-name match only.
  SEC company_tickers  CIK for SEC registrants (US companies and foreign private issuers with US listings).
Missing values stay missing; nothing is interpolated or estimated.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path

from . import config, fetchers, globaldata as gd
from .stockresearch import month_end

log = logging.getLogger("compass")

ETF30 = {c[0]: c[3] for c in config.COUNTRIES} | {"SWE": "EWD", "DNK": "EDEN", "NOR": "ENOR", "BEL": "EWK", "POL": "EPOL",
                                                    "ISR": "EIS", "CHL": "ECH", "TWN": "EWT", "SGP": "EWS", "THA": "THD"}
ISO2 = {"USA": "US", "CAN": "CA", "MEX": "MX", "BRA": "BR", "CHL": "CL", "GBR": "GB", "DEU": "DE", "FRA": "FR", "ITA": "IT", "ESP": "ES",
        "NLD": "NL", "BEL": "BE", "CHE": "CH", "SWE": "SE", "DNK": "DK", "NOR": "NO", "POL": "PL", "TUR": "TR", "ISR": "IL", "SAU": "SA",
        "ZAF": "ZA", "JPN": "JP", "CHN": "CN", "IND": "IN", "KOR": "KR", "TWN": "TW", "AUS": "AU", "IDN": "ID", "SGP": "SG", "THA": "TH"}
LOCATION_ISO3 = {"United States": "USA", "Canada": "CAN", "Mexico": "MEX", "Brazil": "BRA", "Chile": "CHL", "United Kingdom": "GBR",
                 "Germany": "DEU", "France": "FRA", "Italy": "ITA", "Spain": "ESP", "Netherlands": "NLD", "Belgium": "BEL",
                 "Switzerland": "CHE", "Sweden": "SWE", "Denmark": "DNK", "Norway": "NOR", "Poland": "POL", "Turkey": "TUR",
                 "Israel": "ISR", "Saudi Arabia": "SAU", "South Africa": "ZAF", "Japan": "JPN", "China": "CHN", "India": "IND",
                 "Korea (South)": "KOR", "Korea": "KOR", "Taiwan": "TWN", "Australia": "AUS", "Indonesia": "IDN", "Singapore": "SGP",
                 "Thailand": "THA"}
# exchange name fragment (as printed in iShares files) -> (MIC, Yahoo suffix)
EXCHANGES = [("nasdaq omx helsinki", "XHEL", None), ("wiener boerse", "XWBO", None), ("new zealand exchange", "XNZE", None),
             ("irish stock exchange", "XDUB", None), ("bursa malaysia", "XKLS", None), ("philippine stock exchange", "XPHS", None),
             ("kuwait stock exchange", "XKUW", None), ("athens exchange", "XATH", None), ("abu dhabi securities exchange", "XADS", None),
             ("qatar exchange", "DSMD", None), ("dubai financial market", "XDFM", None), ("egyptian exchange", "XCAI", None),
             ("bse ltd", "XBOM", None), ("bolsa de valores de colombia", "XBOG", None), ("prague stock exchange", "XPRA", None),
             ("budapest stock exchange", "XBUD", None),
             ("copenhagen", "XCSE", ".CO"), ("stockholm", "XSTO", ".ST"), ("oslo", "XOSL", ".OL"), ("helsinki", None, None),
             ("omx", None, None),            # a Nordic venue without a city name is ambiguous: left unresolved, never guessed
             ("nasdaq", "XNAS", ""), ("nyse euronext - euronext paris", "XPAR", ".PA"), ("euronext paris", "XPAR", ".PA"),
             ("euronext brussels", "XBRU", ".BR"), ("euronext amsterdam", "XAMS", ".AS"), ("nyse", "XNYS", ""), ("cboe", "BATS", ""),
             ("toronto", "XTSE", ".TO"), ("mexic", "XMEX", ".MX"), ("xbsp", "BVMF", ".SA"), ("b3", "BVMF", ".SA"), ("santiago", "XSGO", ".SN"),
             ("london", "XLON", ".L"), ("xetra", "XETR", ".DE"), ("borsa italiana", "XMIL", ".MI"), ("madrid", "XMAD", ".MC"),
             ("six swiss", "XSWX", ".SW"), ("warsaw", "XWAR", ".WA"), ("istanbul", "XIST", ".IS"), ("tel aviv", "XTAE", ".TA"),
             ("saudi", "XSAU", ".SR"), ("johannesburg", "XJSE", ".JO"), ("tokyo", "XTKS", ".T"), ("shanghai", "XSHG", ".SS"),
             ("shenzhen", "XSHE", ".SZ"), ("hong kong", "XHKG", ".HK"), ("national stock exchange of india", "XNSE", ".NS"),
             ("kosdaq", "XKOS", ".KQ"), ("korea exchange", "XKRX", ".KS"), ("taiwan stock", "XTAI", ".TW"), ("gretai", "ROCO", ".TWO"),
             ("asx", "XASX", ".AX"), ("indonesia", "XIDX", ".JK"), ("singapore", "XSES", ".SI"), ("thailand", "XBKK", ".BK")]
ACWI_CSV = "https://www.ishares.com/us/products/239600/ishares-msci-acwi-etf/latest-holdings.csv"
KEY_RE = re.compile(r"(api_key|apikey|api_token|x-openfigi-apikey)([\"']?\s*[:=]\s*[\"']?)[^&\s'\",}]+", re.I)


def redact(text: str) -> str:
    """Strip anything that looks like a credential from a message before it is logged or stored."""
    out = KEY_RE.sub(r"\1\2REDACTED", str(text))
    for k in ("FRED_API_KEY", "OPENFIGI_API_KEY"):
        v = os.environ.get(k)
        if v and len(v) >= 6:
            out = out.replace(v, "REDACTED")
    return out


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


# ------------------------------------------------------------------ macro
def _status_annual(year: int, today: date) -> str:
    return "forecast" if year > today.year else "estimate" if year >= today.year - 1 else "actual (revised)"


def imf_series(get=fetchers._get, today: date | None = None) -> dict:
    today = today or date.today()
    out, vintage = {}, None
    for ind, label, unit in (("NGDP_RPCH", "real GDP growth", "% y/y"), ("PCPIPCH", "CPI inflation", "% y/y"), ("LUR", "unemployment rate", "%"),
                             ("GGXCNL_NGDP", "general government net lending/borrowing", "% of GDP"),
                             ("GGXWDG_NGDP", "general government gross debt", "% of GDP"), ("BCA_NGDPD", "current account balance", "% of GDP")):
        r = get(f"https://www.imf.org/external/datamapper/api/v1/{ind}")
        vals = (r.json().get("values", {}).get(ind, {}) if r else {})
        for iso in gd.ECONOMIES:
            s = vals.get(iso) or {}
            obs = [[str(y), float(v), _status_annual(int(y), today)] for y, v in sorted(s.items()) if v is not None]
            if obs:
                out[f"IMF:{ind}:{iso}"] = {"iso3": iso, "dimension": {"NGDP_RPCH": "growth", "PCPIPCH": "inflation", "LUR": "labour", "GGXCNL_NGDP": "fiscal",
                                                                         "GGXWDG_NGDP": "debt", "BCA_NGDPD": "external"}[ind],
                                           "indicator": label, "unit": unit, "frequency": "A", "source": "IMF WEO DataMapper", "obs": obs}
    r = get("https://www.imf.org/external/datamapper/api/v1/indicators")
    if r:
        try:
            vintage = r.json()["indicators"]["NGDP_RPCH"].get("source")
        except Exception:  # noqa: BLE001
            pass
    for v in out.values():
        v["vintage"] = vintage
    return out


def worldbank_series(get=fetchers._get, start: int = 1990) -> dict:
    out = {}
    isos = ";".join(gd.ECONOMIES)
    for ind, dim, label, unit in (("NY.GDP.MKTP.KD.ZG", "growth", "real GDP growth", "% y/y"), ("FP.CPI.TOTL.ZG", "inflation", "CPI inflation", "% y/y"),
                                  ("SL.UEM.TOTL.ZS", "labour", "unemployment rate (ILO modelled)", "%")):
        r = get(f"https://api.worldbank.org/v2/country/{isos}/indicator/{ind}", params={"format": "json", "per_page": 20000, "date": f"{start}:{date.today().year}"})
        try:
            rows = r.json()[1] if r else []
        except Exception:  # noqa: BLE001
            rows = []
        by = {}
        for x in rows or []:
            if x.get("value") is None:
                continue
            by.setdefault(x["countryiso3code"], []).append([x["date"], float(x["value"]), "actual (revised)"])
        for iso, obs in by.items():
            out[f"WB:{ind}:{iso}"] = {"iso3": iso, "dimension": dim, "indicator": label, "unit": unit, "frequency": "A",
                                      "source": "World Bank WDI (CC BY 4.0)", "obs": sorted(obs)}
    return out


def oecd_cli_series(fetch=fetchers.fetch_oecd_cli, start: str = "1990-01") -> dict:
    out = {}
    for iso, s in (fetch(start=start) or {}).items():
        if iso in gd.ECONOMIES and len(s):
            out[f"OECD:CLI:{iso}"] = {"iso3": iso, "dimension": "leading", "indicator": "composite leading indicator (amplitude adjusted)",
                                      "unit": "index, 100 = trend", "frequency": "M", "source": "OECD SDMX (revised history)",
                                      "obs": [[str(p), float(v), "observation (revised)"] for p, v in s.items()]}
    return out


def bis_policy_series(get=fetchers._get, start: str = "2000-01") -> dict:
    out = {}
    for iso, cc in ISO2.items():
        r = get(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/M.{cc}", params={"format": "csv", "startPeriod": start}, tries=1)
        if not r:
            continue
        try:
            rows = list(csv.DictReader(io.StringIO(r.text)))
            obs = [[x["TIME_PERIOD"], float(x["OBS_VALUE"]), "observation"] for x in rows if x.get("OBS_VALUE") not in (None, "", "NaN")]
        except Exception:  # noqa: BLE001
            obs = []
        if obs:
            out[f"BIS:CBPOL:{iso}"] = {"iso3": iso, "dimension": "monetary", "indicator": "central bank policy rate", "unit": "% p.a.",
                                       "frequency": "M", "source": "BIS WS_CBPOL", "obs": obs}
    return out


def equity_series(fetch=fetchers.fetch_prices) -> dict:
    """Monthly closes: 30 country ETFs (YF:ETF:ISO), global index ETFs (YFI:ETF:GLOBAL) and US sector ETFs
    (YFS:ETF:SECTOR) for the equity forecasting engine (compass/equity_forecast.py)."""
    from .equity_forecast import INDEX_ETFS
    out = {}
    sect = {etf: code for code, _, etf in config.SECTORS}
    px = fetch(sorted(set(ETF30.values()) | set(INDEX_ETFS) | set(sect)), period="max")
    for etf in list(INDEX_ETFS) + list(sect):
        if px is None or etf not in getattr(px, "columns", []):
            continue
        d = px[etf].dropna()
        if d.empty:
            continue
        m = month_end(d.to_frame("x"), d.index.max())["x"]
        key = f"YFI:{etf}:GLOBAL" if etf in INDEX_ETFS else f"YFS:{etf}:{sect[etf]}"
        out[key] = {"iso3": None, "dimension": "equity_index" if etf in INDEX_ETFS else "equity_sector",
                    "indicator": f"{etf} month-end adjusted close (USD)", "unit": "USD", "frequency": "M", "source": "Yahoo Finance (unofficial)",
                    "obs": [[str(x.date()), round(float(v), 4), "market observation"] for x, v in m.items()]}
    for iso, etf in ETF30.items():
        if px is None or etf not in getattr(px, "columns", []):
            continue
        d = px[etf].dropna()
        m = month_end(d.to_frame("x"), d.index.max())["x"]     # an incomplete final month is not a month-end
        out[f"YF:{etf}:{iso}"] = {"iso3": iso, "dimension": "equity", "indicator": f"{etf} month-end adjusted close (USD)", "unit": "USD",
                                  "frequency": "M", "source": "Yahoo Finance (unofficial)", "proxy": True,
                                  "proxy_note": "US-listed iShares country ETF in USD: includes currency moves; a proxy for the local market",
                                  "obs": [[str(d.date()), round(float(v), 4), "market observation"] for d, v in m.items()]}
    return out


DIMENSIONS = ("growth", "inflation", "labour", "leading", "equity", "monetary")


def coverage_by_economy(series: dict, today: date | None = None) -> list[dict]:
    """Per economy and dimension: best available source, last observation, status and an overall confidence."""
    today = today or date.today()
    pref = {"growth": ["IMF", "WB"], "inflation": ["IMF", "WB"], "labour": ["IMF", "WB"], "leading": ["OECD"], "equity": ["YF"], "monetary": ["BIS"]}
    rows = []
    for iso, meta in gd.ECONOMIES.items():
        dims = {}
        for d in DIMENSIONS:
            cands = [(k, v) for k, v in series.items() if v["iso3"] == iso and v["dimension"] == d]
            cands.sort(key=lambda kv: pref[d].index(kv[0].split(":")[0]) if kv[0].split(":")[0] in pref[d] else 9)
            if not cands:
                dims[d] = {"available": False, "source": None, "reason": _gap_reason(iso, d)}
                continue
            k, v = cands[0]
            actual = [o for o in v["obs"] if "forecast" not in o[2]]
            lastp = actual[-1][0] if actual else None
            stale = _stale(lastp, v["frequency"], today)
            dims[d] = {"available": True, "series": k, "source": v["source"], "first": v["obs"][0][0], "last_actual": lastp,
                       "has_forecast": any("forecast" in o[2] for o in v["obs"]), "proxy": bool(v.get("proxy")), "stale": stale,
                       "alternatives": [c[0] for c in cands[1:]]}
        n = sum(x["available"] for x in dims.values())
        fresh = sum(x["available"] and not x["stale"] for x in dims.values())
        conf = "high" if fresh >= 5 else "medium" if fresh >= 3 else "low"
        rows.append({"iso3": iso, "name": meta[0], "production": iso in {c[0] for c in config.COUNTRIES}, "dimensions": dims,
                     "available": n, "fresh": fresh, "of": len(DIMENSIONS), "confidence": conf})
    return rows


def _gap_reason(iso, d):
    if d == "leading":
        return "no OECD composite leading indicator for this economy" if iso in ("SAU", "TWN", "SGP", "THA") else "not returned by the OECD API in this run"
    if d == "monetary" and iso == "SGP":
        return "MAS targets the exchange rate; there is no policy rate"
    if d in ("growth", "inflation", "labour") and iso == "TWN":
        return "Taiwan is not in World Bank WDI; IMF WEO not returned in this run"
    return "not returned by the free sources in this run"


def _stale(period: str | None, freq: str, today: date) -> bool:
    if not period:
        return True
    try:
        if freq == "A":
            return int(period[:4]) < today.year - 2
        y, m = int(period[:4]), int(period[5:7])
        return (today.year - y) * 12 + today.month - m > 6
    except ValueError:
        return True


# ------------------------------------------------------------------ company universe
def parse_holdings(text: str) -> tuple[dict, list[dict]]:
    """iShares 'latest-holdings.csv': a preamble (fund, as-of date) then a header row starting with 'Ticker'."""
    lines = text.splitlines()
    meta = {}
    for ln in lines[:12]:
        if "as of" in ln.lower():
            m = re.search(r'"([A-Za-z]{3} \d{1,2}, \d{4})"', ln)
            if m:
                meta["as_of"] = datetime.strptime(m.group(1), "%b %d, %Y").date().isoformat()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("Ticker,")), None)
    if start is None:
        return meta, []
    rows = list(csv.DictReader(io.StringIO("\n".join(lines[start:]))))
    out = []
    for r in rows:
        if (r.get("Asset Class") or "").strip() != "Equity":
            continue
        try:
            w = float((r.get("Weight (%)") or "").replace(",", ""))
        except ValueError:
            continue
        out.append({"ticker": (r.get("Ticker") or "").strip(), "name": " ".join((r.get("Name") or "").split()),
                    "sector": (r.get("Sector") or "").strip(), "location": (r.get("Location") or "").strip(),
                    "exchange": (r.get("Exchange") or "").strip(), "currency": (r.get("Market Currency") or r.get("Currency") or "").strip(), "_w": w})
    return meta, out


def exchange_info(name: str, location: str | None = None) -> tuple[str | None, str | None]:
    n = (name or "").lower()
    if "nasdaq omx nordic" in n:
        # The issuer marks the regional venue and gives its country on the same row.
        # Use that combination only where it identifies the operating MIC unambiguously.
        nordic_mics = {"sweden": "XSTO", "denmark": "XCSE", "finland": "XHEL"}
        return nordic_mics.get((location or "").strip().lower()), None
    for frag, mic, suf in EXCHANGES:
        if frag in n:
            return mic, suf     # (None, None) for venues deliberately left unresolved
    return None, None


def yahoo_symbol(ticker: str, mic: str | None, suffix: str | None) -> str | None:
    if suffix is None:
        return None
    t = ticker.replace(" ", "-").replace("/", "-")
    if mic == "XHKG":
        t = t.zfill(4)
    if mic == "XLON":
        t = t.rstrip(".")
    return t + suffix


def select_universe(holdings: list[dict], counts: dict[str, int]) -> tuple[list[dict], dict]:
    """Largest holdings by fund weight within each of the 30 economies, up to its planning count. Weights are used for
    ranking only and are not published."""
    by = {}
    excluded = {}
    for h in holdings:
        iso = LOCATION_ISO3.get(h["location"])
        if iso is None:
            excluded[h["location"] or "blank"] = excluded.get(h["location"] or "blank", 0) + 1
            continue
        by.setdefault(iso, []).append(h)
    out = []
    for iso, hs in by.items():
        for rank, h in enumerate(sorted(hs, key=lambda x: -x["_w"])[:counts.get(iso, 0)], 1):
            mic, suf = exchange_info(h["exchange"])
            out.append({"ticker": h["ticker"], "name": h["name"], "index_country": iso, "sector_gics": h["sector"], "exchange": h["exchange"],
                        "mic": mic, "trading_currency": h["currency"], "yahoo": yahoo_symbol(h["ticker"], mic, suf), "rank_in_economy": rank})
    return out, {"outside_30_economies": excluded, "in_30": {k: len(v) for k, v in by.items()}}


def openfigi_map(rows: list[dict], post=None, key: str | None = None, pause: float | None = None) -> dict:
    """TICKER + MIC -> FIGI identifiers. With a key: 100 jobs/request, 250 requests/min; without: 10 and 25."""
    import requests
    post = post or requests.post
    key = key if key is not None else os.environ.get("OPENFIGI_API_KEY")
    per = 100 if key else 10
    pause = pause if pause is not None else (0.25 if key else 2.5)
    hdr = {"Content-Type": "application/json", **({"X-OPENFIGI-APIKEY": key} if key else {})}
    jobs = [r for r in rows if r.get("mic")]
    out, errors = {}, 0
    for i in range(0, len(jobs), per):
        chunk = jobs[i:i + per]
        body = [{"idType": "TICKER", "idValue": r["ticker"], "micCode": r["mic"], "marketSecDes": "Equity"} for r in chunk]
        try:
            resp = post("https://api.openfigi.com/v3/mapping", data=json.dumps(body), headers=hdr, timeout=60)
            res = resp.json() if resp.status_code == 200 else None
            if res is None:
                log.warning("OpenFIGI HTTP %s (401 = key rejected, 429 = rate limit)", resp.status_code)
        except Exception as e:  # noqa: BLE001
            log.warning("OpenFIGI request failed: %s", redact(e))
            res = None
        if res is None:
            errors += 1
            continue
        for r, x in zip(chunk, res):
            d = (x.get("data") or [None])[0] if isinstance(x, dict) else None
            if d:
                out[(r["ticker"], r["mic"])] = {"figi": d.get("figi"), "composite_figi": d.get("compositeFIGI"),
                                                "share_class_figi": d.get("shareClassFIGI"), "security_type": d.get("securityType"),
                                                "figi_name": d.get("name"), "exch_code": d.get("exchCode")}
        time.sleep(pause)
    return {"map": out, "errors": errors, "keyed": bool(key)}


def norm_name(n: str) -> str:
    n = re.sub(r"\b(class [a-z]|cl [a-z]|adr|units?|reg|ord|ltd|limited|inc|corp|corporation|plc|ag|sa|nv|se|spa|asa|ab|co|company|holdings?|group|the)\b", " ", (n or "").lower())
    return re.sub(r"[^a-z0-9]", "", n)


def gleif_domicile(rows: list[dict], get=fetchers._get, limit: int | None = None) -> dict:
    """Exact normalised-name match against GLEIF legal names, accepted only when the LEI's legal or HQ country is the
    index country; otherwise domicile stays unknown. Returns {(ticker, mic): {...}}."""
    out = {}
    for r in rows[:limit] if limit else rows:
        q = re.sub(r"\b(CLASS [A-Z]|ADR|UNITS?)\b", "", r["name"]).strip()
        resp = get("https://api.gleif.org/api/v1/lei-records", params={"filter[entity.legalName]": q, "page[size]": 5}, tries=1)
        try:
            recs = resp.json().get("data", []) if resp else []
        except Exception:  # noqa: BLE001
            recs = []
        for x in recs:
            e = x.get("attributes", {}).get("entity", {})
            ln = (e.get("legalName") or {}).get("name", "")
            la, hq = (e.get("legalAddress") or {}).get("country"), (e.get("headquartersAddress") or {}).get("country")
            if norm_name(ln) == norm_name(r["name"]) and ISO2.get(r["index_country"]) in (la, hq):
                out[(r["ticker"], r.get("mic"))] = {"lei": x.get("id"), "legal_name": ln, "domicile_iso2": la, "hq_iso2": hq, "match": "exact-name+country"}
                break
        time.sleep(0.2)
    return out


def sec_ciks(get=fetchers._get) -> dict:
    ua = {"User-Agent": os.environ.get("SEC_USER_AGENT") or fetchers.UA["User-Agent"]}
    r = get(fetchers.SEC_TICKERS_URL, headers=ua)
    try:
        return {v["ticker"].upper(): int(v["cik_str"]) for v in (r.json() if r else {}).values()}
    except Exception:  # noqa: BLE001
        return {}


def build_universe(selected: list[dict], figi: dict, lei: dict, ciks: dict, production: list[dict], price_ok: set) -> dict:
    """Company identity vs listing identity kept separate; duplicates (same share-class FIGI, or the same issuer through a
    production ADR) are counted once. Coverage figures describe exactly what was resolved."""
    from . import securities as sm
    master = sm.SecurityMaster()
    companies, seen_sc = {}, {}
    dup = []
    for r in selected:
        f = figi.get((r["ticker"], r.get("mic"))) or {}
        g = lei.get((r["ticker"], r.get("mic"))) or {}
        cik = ciks.get(r["ticker"].upper()) if r.get("mic") in ("XNYS", "XNAS", "BATS") else None
        sc = f.get("share_class_figi")
        if sc and sc in seen_sc:
            dup.append({"kind": "same share-class FIGI", "a": seen_sc[sc], "b": r["ticker"]})
            continue
        if sc:
            seen_sc[sc] = r["ticker"]
        try:
            iss = master.add_issuer(r["name"], lei=g.get("lei"), cik=cik, country=r["index_country"])
            master.add_listing(iss, r["ticker"], r.get("mic") or "XXXX", r.get("trading_currency") or "XXX",
                               provider_symbols={k: v for k, v in {"yahoo": r.get("yahoo"), "figi": f.get("figi")}.items() if v})
        except sm.MasterError as e:
            dup.append({"kind": "rejected", "ticker": r["ticker"], "reason": str(e)})
            continue
        companies[iss.issuer_id] = {"issuer_id": iss.issuer_id, "name": r["name"], "ticker": r["ticker"], "mic": r.get("mic"),
                                    "index_country": r["index_country"], "domicile_iso2": g.get("domicile_iso2"), "hq_iso2": g.get("hq_iso2"),
                                    "trading_currency": r.get("trading_currency"), "sector_gics": r.get("sector_gics"),
                                    "figi": f.get("figi"), "composite_figi": f.get("composite_figi"), "share_class_figi": sc,
                                    "lei": g.get("lei"), "cik": cik, "yahoo": r.get("yahoo"),
                                    "revenue_geography": None,  # not available from free sources outside SEC 10-K segments
                                    "has_price": bool(r.get("yahoo") and r["yahoo"] in price_ok),
                                    "sec_filer": cik is not None}
    # production US-listed names that are ADRs of companies already in the set (name match within the same index country)
    by_name = {(norm_name(c["name"]), c["index_country"]): c for c in companies.values()}
    adr_links = []
    for s in production:
        for (nm, iso), c in by_name.items():
            if nm and nm == norm_name(s.get("name") or "") and c["mic"] not in ("XNYS", "XNAS"):
                adr_links.append({"us_ticker": s["ticker"], "home_ticker": c["ticker"], "home_mic": c["mic"], "match": "normalised name"})
    dup += [d for d in master.duplicates() if d["kind"] != "possible_duplicate_issuer_name"]
    C = list(companies.values())
    cov = {"identified": len(C), "valid_identifiers": sum(1 for c in C if c["figi"]),
           "with_lei": sum(1 for c in C if c["lei"]), "price_coverage": sum(c["has_price"] for c in C),
           "fundamental_coverage": sum(c["sec_filer"] for c in C),
           "filing_date_coverage": sum(c["sec_filer"] for c in C),
           "valuation_coverage": sum(1 for c in C if c["ticker"] in {p["ticker"] for p in production if p.get("val_status") == "valued"}),
           "backtest_ready": sum(1 for c in C if c["sec_filer"] and c["has_price"]),
           "notes": {"fundamental_coverage": "SEC XBRL filers only; no free as-reported source for non-US statements",
                     "backtest_ready": "price history plus filing-dated fundamentals; still survivorship-biased (today's constituents)"}}
    return {"companies": C, "duplicates": dup, "adr_links": adr_links, "coverage": cov}


# ------------------------------------------------------------------ orchestration
def collect(out: Path, cache: Path, *, get=fetchers._get, post=None, fetch_cli=fetchers.fetch_oecd_cli,
            fetch_px=fetchers.fetch_prices, today: date | None = None, gleif_limit: int | None = None) -> dict:
    today = today or date.today()
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    stamp, steps = now(), {}

    def step(name, fn):
        t0 = time.time()
        try:
            res = fn()
            steps[name] = {"ok": True, "n": len(res) if hasattr(res, "__len__") else None, "seconds": round(time.time() - t0, 1), "retrieved_at": now()}
            return res
        except Exception as e:  # noqa: BLE001
            log.exception("global step %s failed", name)
            steps[name] = {"ok": False, "error": redact(e)[:300], "retrieved_at": now()}
            return {}

    series = {}
    series |= step("imf", lambda: imf_series(get, today))
    series |= step("worldbank", lambda: worldbank_series(get))
    series |= step("oecd_cli", lambda: oecd_cli_series(fetch_cli))
    series |= step("bis_policy", lambda: bis_policy_series(get))
    series |= step("equity_etfs", lambda: equity_series(fetch_px))
    for v in series.values():
        v["retrieved_at"] = stamp
    # append-only vintages for each series, only when the payload changed (so a revision is visible as a new vintage)
    vs = gd.VintageStore(out / "vintages")
    nv = 0
    for k, v in series.items():
        import pandas as pd
        s = pd.Series({o[0]: o[1] for o in v["obs"]}, dtype=float)
        prev = vs.as_of(k.replace(":", "_"), today.isoformat())
        if prev is None or not prev.round(8).equals(s.sort_index().round(8)):
            nv += vs.save(k.replace(":", "_"), today.isoformat(), s.sort_index())
    cov = coverage_by_economy(series, today)
    # company universe
    text = None
    r = step("acwi_holdings", lambda: get(ACWI_CSV, headers={"User-Agent": fetchers.UA["User-Agent"]}, timeout=60) or {})
    if r:
        text = r.text
        (cache / f"acwi_holdings_{today.isoformat()}.csv").write_text(text)   # raw file: cache only, never published
    hmeta, holdings = parse_holdings(text) if text else ({}, [])
    alloc = gd.allocation()["counts"]
    selected, sel_meta = select_universe(holdings, alloc)
    figi = step("openfigi", lambda: openfigi_map(selected, post)) or {"map": {}, "errors": None, "keyed": bool(os.environ.get("OPENFIGI_API_KEY"))}
    lei = step("gleif", lambda: gleif_domicile(selected, get, gleif_limit))
    ciks = step("sec_tickers", lambda: sec_ciks(get))
    syms = sorted({x["yahoo"] for x in selected if x.get("yahoo")})
    pxok = step("prices_check", lambda: set(getattr(fetch_px(syms, period="1mo"), "columns", [])) if syms else set())
    prod = json.loads((out.parent.parent / "data.json").read_text()).get("stocks", []) if (out.parent.parent / "data.json").exists() else []
    uni = build_universe(selected, figi.get("map", {}), lei or {}, ciks or {}, prod, pxok or set())
    meta = {"generated": stamp, "label": "research", "steps": steps, "vintages_written": nv,
            "holdings_as_of": hmeta.get("as_of"), "holdings_source": "iShares MSCI ACWI ETF holdings file (today's constituents only)",
            "universe_warning": "Current ETF constituents are not historical index membership; never use them as the universe for dates before holdings_as_of.",
            "openfigi_keyed": figi.get("keyed"), "openfigi_failed_requests": figi.get("errors"), "openfigi_mapped": len(figi.get("map", {})),
            "fred_keyed_in_environment": bool(os.environ.get("FRED_API_KEY")),   # FRED is used by the daily update and the stocks/factors stages, not here
            "licensing": {"IMF": "free reuse with attribution", "World Bank": "CC BY 4.0", "OECD": "free reuse with attribution", "BIS": "free reuse with attribution (BIS terms)",
                          "Yahoo": "unofficial; prices not redistributed, only derived monthly closes of ETFs", "iShares": "holdings file not republished; only identifiers derived from it",
                          "OpenFIGI": "FIGI is an open standard; identifiers may be shown", "GLEIF": "CC0"}}
    _write(out / "macro_panel.json", {"meta": meta, "series": series})
    _write(out / "macro_coverage.json", {"meta": meta, "economies": cov})
    _write(out / "universe.json", {"meta": meta | {"selection": sel_meta, "allocation": alloc, "selection_rule": gd.SELECTION_RULE},
                                   **uni})
    return {"series": len(series), "economies": len(cov), "universe": uni["coverage"], "steps": steps}


def _write(p: Path, doc: dict) -> None:
    txt = json.dumps(doc, separators=(",", ":"), default=str)
    if redact(txt) != txt:
        raise RuntimeError(f"refusing to write {p.name}: content matches a credential pattern")
    tmp = p.with_suffix(".tmp")
    tmp.write_text(txt)
    tmp.replace(p)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Collect free global macro and company-universe data (research layer)")
    ap.add_argument("--out", type=Path, default=Path("docs/research/global"))
    ap.add_argument("--cache", type=Path, default=Path("research/cache/global"))
    ap.add_argument("--gleif-limit", type=int, default=None)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    res = collect(a.out, a.cache, gleif_limit=a.gleif_limit)
    print(json.dumps({"series": res["series"], "economies": res["economies"], "universe": res["universe"]}, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
