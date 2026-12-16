"""Investment universe: a persisted, source-traceable security master over every security Macro Compass has
discovered, with data-coverage tiers, so research covers the broad market while the paper portfolio trades a small
controlled ETF subset (compass/autopilot/config.py UNIVERSE, unchanged).

    python -m compass.universe build      # from the repository's current sources (no network)
    python -m compass.universe ingest     # repeatable ingestion of new sources (network; GitHub Actions)

Sources (each record keeps its provenance):
  production   config.UNIVERSE + docs/data.json: the scored research names (verification, scores, confidence)
  acwi         docs/research/global/universe.json: iShares MSCI ACWI holdings selection + OpenFIGI / GLEIF / SEC CIK
  ishares:<F>  data/universe/sources/ishares_<F>.csv: further iShares holdings files (ITOT, IEFA, IEMG, XCS_CA)
  sec          data/universe/sources/sec_company_tickers_exchange.json: every SEC-registered ticker with its CIK

Identity: tickers are NOT unique (the same code trades on several venues). A listing is keyed by its share-class FIGI,
else ISIN, else (MIC, ticker); its permanent security_id is minted once and kept in docs/universe/security_master.json
with every key it has been seen under, so a later identifier upgrade never changes the id.
Tiers (each a separate flag; `tier` = highest level with every lower level met):
  1 discovered  2 identifier validated (FIGI, CIK or check-digit-valid ISIN)  3 price history  4 fundamentals
  5 research-ready (scored, verification not anomalous, confidence not low)  6 backtest-ready (filing-dated
  fundamentals + prices; still survivorship-biased: current constituents only)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .securities import MIC_COUNTRY, cik_norm, isin_valid

OUT = Path("docs/universe")
SOURCES = Path("data/universe/sources")
US_MICS = {"XNYS", "XNAS", "BATS", "ARCX", "XASE"}
EXCHANGE_NAMES = {"XNYS": "New York Stock Exchange", "XNAS": "Nasdaq", "BATS": "Cboe BZX", "ARCX": "NYSE Arca", "XASE": "NYSE American",
                  "XTSE": "Toronto Stock Exchange", "XLON": "London Stock Exchange", "XETR": "Xetra", "XFRA": "Frankfurt", "XPAR": "Euronext Paris",
                  "XAMS": "Euronext Amsterdam", "XBRU": "Euronext Brussels", "XMIL": "Borsa Italiana", "XMAD": "Bolsa de Madrid", "XSWX": "SIX Swiss",
                  "XSTO": "Nasdaq Stockholm", "XCSE": "Nasdaq Copenhagen", "XHEL": "Nasdaq Helsinki", "XOSL": "Oslo Bors", "XTKS": "Tokyo Stock Exchange",
                  "XKRX": "Korea Exchange", "XSHG": "Shanghai", "XSHE": "Shenzhen", "XHKG": "Hong Kong", "XNSE": "NSE India", "XBOM": "BSE India",
                  "XASX": "ASX", "XTAI": "Taiwan Stock Exchange", "XSES": "Singapore", "XJSE": "Johannesburg", "BVMF": "B3", "XMEX": "Bolsa Mexicana",
                  "XSAU": "Saudi Exchange", "XTAE": "Tel Aviv", "XWAR": "Warsaw", "XIST": "Borsa Istanbul", "XSGO": "Santiago", "XBKK": "Thailand",
                  "XIDX": "Indonesia", "XKLS": "Bursa Malaysia", "XWBO": "Vienna", "XDUB": "Euronext Dublin",
                  "XNZE": "NZX", "XPHS": "Philippine Stock Exchange", "XKUW": "Kuwait Stock Exchange", "XATH": "Euronext Athens",
                  "XADS": "Abu Dhabi Securities Exchange", "DSMD": "Qatar Stock Exchange", "XDFM": "Dubai Financial Market",
                  "XCAI": "Egyptian Exchange", "XBOG": "Bolsa de Valores de Colombia", "XPRA": "Prague Stock Exchange", "XBUD": "Budapest Stock Exchange"}
COUNTRY_NAME_ISO3 = {"United States": "USA", "Canada": "CAN", "United Kingdom": "GBR", "Ireland": "IRL", "China": "CHN", "France": "FRA",
                     "Netherlands": "NLD", "Germany": "DEU", "Switzerland": "CHE", "Japan": "JPN", "Taiwan": "TWN", "Denmark": "DNK",
                     "Brazil": "BRA", "Argentina": "ARG", "Uruguay": "URY", "Singapore": "SGP", "Italy": "ITA", "Spain": "ESP", "Australia": "AUS",
                     "Korea": "KOR", "South Korea": "KOR", "India": "IND", "Hong Kong": "HKG", "Israel": "ISR", "Bermuda": "BMU", "Luxembourg": "LUX"}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# single-venue markets: when a holdings file gives no exchange, the MIC is inferred (and labelled as inferred)
SINGLE_VENUE = {"SWE": "XSTO", "DNK": "XCSE", "NOR": "XOSL", "FIN": "XHEL", "CHE": "XSWX", "KOR": "XKRX", "AUS": "XASX", "TWN": "XTAI",
                "SGP": "XSES", "ZAF": "XJSE", "BRA": "BVMF", "MEX": "XMEX", "SAU": "XSAU", "ISR": "XTAE", "POL": "XWAR", "TUR": "XIST",
                "CHL": "XSGO", "THA": "XBKK", "IDN": "XIDX", "MYS": "XKLS", "AUT": "XWBO", "ITA": "XMIL", "ESP": "XMAD", "HKG": "XHKG"}


def keys_of(r: dict) -> list[str]:
    k = []
    if r.get("share_class_figi"):
        k.append("SCFIGI:" + r["share_class_figi"])
    if r.get("isin") and isin_valid(r["isin"]):
        k.append("ISIN:" + r["isin"])
    if r.get("mic") and r.get("ticker"):
        k.append(f"LST:{r['mic']}:{r['ticker'].upper()}")
    elif r.get("ticker") and r.get("country_listing") == "USA":
        k.append(f"USLST:{r['ticker'].upper()}")          # US consolidated ticker: unique at a point in time, venue unresolved
    return k


class Registry:
    """permanent ids: once minted, a security_id never changes; every key it was seen under resolves to it"""

    def __init__(self, path: Path):
        self.path = Path(path)
        d = json.loads(self.path.read_text()) if self.path.exists() else {"ids": {}}
        self.ids = d["ids"]                              # security_id -> {"keys": [...], "first_seen": ts}
        self.alias = {k: sid for sid, v in self.ids.items() for k in v["keys"]}

    def resolve(self, keys: list[str], ts: str) -> str:
        hit = [self.alias[k] for k in keys if k in self.alias]
        if hit:
            sid = hit[0]
            if len(set(hit)) > 1:                        # two ids now known to be one security: keep the oldest, record the merge
                self.ids[sid].setdefault("merged", []).extend(sorted(set(hit) - {sid}))
        else:
            sid = "MC" + hashlib.sha1(keys[0].encode()).hexdigest()[:10].upper()
            self.ids[sid] = {"keys": [], "first_seen": ts}
        for k in keys:
            if k not in self.ids[sid]["keys"]:
                self.ids[sid]["keys"].append(k)
            self.alias[k] = sid
        return sid

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"note": "permanent security ids; never edit or delete entries", "ids": self.ids}, indent=0, sort_keys=True))


# ------------------------------------------------------------------ source adapters (all return listing dicts)
def from_acwi(u: dict) -> list[dict]:
    out = []
    for c in u.get("companies", []):
        mic, inferred = c.get("mic"), False
        if not mic and SINGLE_VENUE.get(c.get("index_country")):
            mic, inferred = SINGLE_VENUE[c["index_country"]], True
        out.append({"ticker": c["ticker"], "name": c["name"], "mic": mic, "mic_inferred": inferred, "isin": None, "figi": c.get("figi"),
                    "share_class_figi": c.get("share_class_figi"), "lei": c.get("lei"), "cik": cik_norm(c["cik"]) if c.get("cik") else None,
                    "country_listing": MIC_COUNTRY.get(mic or ""), "index_country": c.get("index_country"),
                    "country_incorporation": c.get("domicile_iso2"), "trading_currency": c.get("trading_currency"), "sector": c.get("sector_gics"),
                    "industry": None, "security_type": "common (per index holdings)", "status": "active",
                    "has_price": bool(c.get("has_price")), "sec_filer": bool(c.get("sec_filer")), "yahoo": c.get("yahoo"),
                    "issuer_id": c.get("issuer_id"), "source": "acwi"})
    return out


def from_production(stocks: list[dict], acwi_by_us_ticker: dict) -> list[dict]:
    out = []
    for s in stocks:
        a = acwi_by_us_ticker.get(s["ticker"])
        foreign = (s.get("country") or "United States") != "United States"
        out.append({"ticker": s["ticker"], "name": s.get("name"), "mic": (a or {}).get("mic"), "isin": None, "figi": (a or {}).get("figi"),
                    "share_class_figi": (a or {}).get("share_class_figi"), "cik": (a or {}).get("cik"), "lei": (a or {}).get("lei"),
                    "country_listing": "USA", "index_country": (a or {}).get("index_country"),
                    "country_incorporation": None, "hq_country": COUNTRY_NAME_ISO3.get(s.get("country"), s.get("country")),
                    "trading_currency": "USD", "sector": s.get("sector"), "industry": s.get("industry"),
                    "security_type": "US listing of a foreign issuer (ADR or ordinary; unverified)" if foreign and not a else "common",
                    "status": "active", "has_price": True, "sec_filer": bool((a or {}).get("sec_filer")), "yahoo": s["ticker"], "source": "production",
                    "production": s})
    return out


def parse_ishares(text: str, fund: str) -> list[dict]:
    """iShares / BlackRock holdings CSV (optional preamble, then the CSV header); equities only."""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        try:
            first = next(csv.reader([line]))[0].strip().lstrip("\ufeff")
        except (csv.Error, IndexError):
            continue
        if first == "Ticker":
            start = i
            break
    if start is None:
        return []
    out = []
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:]))):
        if (r.get("Asset Class") or "").strip() != "Equity" or not r.get("Ticker"):
            continue
        from .globalcollect import exchange_info
        mic, _ = exchange_info(r.get("Exchange") or "", r.get("Location") or "")
        out.append({"ticker": r["Ticker"].strip(), "name": (r.get("Name") or "").strip(), "mic": mic, "isin": (r.get("ISIN") or "").strip() or None,
                    "country_listing": MIC_COUNTRY.get(mic or ""), "index_country": None, "country_incorporation": None,
                    "trading_currency": (r.get("Market Currency") or r.get("Currency") or "").strip() or None, "sector": (r.get("Sector") or "").strip() or None,
                    "industry": None, "security_type": "common (per fund holdings)", "status": "active", "has_price": False, "sec_filer": False,
                    "location": (r.get("Location") or "").strip(), "source": f"ishares:{fund}"})
    return out


def parse_sec_exchange(j: dict) -> list[dict]:
    """SEC company_tickers_exchange.json: fields [cik, name, ticker, exchange]; OTC excluded"""
    f = j["fields"]
    mic = {"NYSE": "XNYS", "Nasdaq": "XNAS", "CBOE": "BATS"}
    out = []
    for row in j["data"]:
        r = dict(zip(f, row))
        if r.get("exchange") not in mic:
            continue
        out.append({"ticker": r["ticker"], "name": r["name"], "mic": mic[r["exchange"]], "cik": cik_norm(r["cik"]), "country_listing": "USA",
                    "security_type": "SEC-registered listing (type unverified: may be a fund, preferred or warrant)", "status": "active",
                    "has_price": False, "sec_filer": True, "trading_currency": "USD", "source": "sec"})
    return out


# ------------------------------------------------------------------ build
def tiers(r: dict) -> dict:
    p = r.get("production") or {}
    v = (p.get("verification") or {}).get("status")
    flags = {"discovered": True,
             "identifier_validated": bool(r.get("figi") or r.get("cik") or (r.get("isin") and isin_valid(r["isin"]))),
             "price": bool(r.get("has_price")),
             "fundamentals": bool(r.get("financial_statements")),
             "research_ready": bool(p and p.get("score") is not None and v != "anomalous" and p.get("confidence_v2") not in (None, "low")),
             "backtest_ready": bool(r.get("historical_prices") and r.get("point_in_time_fundamentals") and r.get("point_in_time_universe"))}
    order = ["discovered", "identifier_validated", "price", "fundamentals", "research_ready", "backtest_ready"]
    t = 0
    for i, k in enumerate(order):
        if flags[k]:
            t = i + 1
        else:
            break
    lim = []
    if r.get("mic_inferred"):
        lim.append("exchange inferred from the listing country (holdings file gave none)")
    if not r.get("mic") and r.get("country_listing") == "USA":
        lim.append("US listing; exact exchange not resolved")
    if not flags["identifier_validated"]:
        lim.append("no validated identifier (FIGI / CIK / ISIN): ticker mapping unconfirmed")
    if not flags["price"]:
        lim.append("no price history stored")
    if not flags["fundamentals"]:
        lim.append("no financial statements from a free as-reported source")
    if v == "anomalous":
        lim.append("financial data failed verification (anomalous)")
    if flags["backtest_ready"]:
        lim.append("backtests survivorship-biased: current constituents only")
    return {"flags": flags, "tier": t, "limitations": lim}


def build(root: Path = Path("."), out: Path | None = None) -> dict:
    out = Path(out or root / OUT)
    ts = _now()
    u = json.loads((root / "docs/research/global/universe.json").read_text())
    d = json.loads((root / "docs/data.json").read_text())
    acwi = from_acwi(u)
    acwi_us = {r["ticker"]: r for r in acwi if r["mic"] in US_MICS}
    rows = acwi + from_production(d["stocks"], acwi_us)
    src = Path(root) / SOURCES
    for p in sorted(src.glob("ishares_*.csv")) if src.exists() else []:
        rows += parse_ishares(p.read_text(encoding="utf-8-sig"), p.stem.split("_", 1)[1].upper())
    if (src / "sec_company_tickers_exchange.json").exists():
        rows += parse_sec_exchange(json.loads((src / "sec_company_tickers_exchange.json").read_text()))
    reg = Registry(out / "security_master_ids.json")
    master, rejected = {}, []
    for r in rows:
        ks = keys_of(r)
        if not ks:
            rejected.append({"ticker": r.get("ticker"), "name": r.get("name"), "source": r["source"], "reason": "no exchange (MIC) and no ISIN / FIGI: cannot identify the listing"})
            continue
        sid = reg.resolve(ks, ts)
        m = master.get(sid)
        if m is None:
            master[sid] = {**{k: v for k, v in r.items() if k != "production"}, "security_id": sid, "sources": [r["source"]],
                           "exchange": EXCHANGE_NAMES.get(r.get("mic") or ""), "primary_listing": None, "related": [], "last_verified": ts}
            if r.get("production"):
                master[sid]["production"] = r["production"]
        else:                                            # same listing from another source: fill gaps, keep provenance
            m["sources"] = sorted(set(m["sources"]) | {r["source"]})
            for k, v in r.items():
                if k == "production":
                    m["production"] = v
                elif m.get(k) in (None, "", False) and v not in (None, ""):
                    m[k] = v
    # primary listing + ADR / home relations (existing ADR links from the ACWI build, by normalised name)
    by_tm = {(m["ticker"], m.get("mic")): sid for sid, m in master.items()}
    for link in u.get("adr_links", []):
        us = next((sid for sid, m in master.items() if m["ticker"] == link["us_ticker"] and m.get("source") == "production"), None)
        home = by_tm.get((link["home_ticker"], link["home_mic"]))
        if us and home:
            master[us]["security_type"] = "ADR / US listing (home listing on " + link["home_mic"] + ")"
            master[us]["related"].append({"rel": "home_listing", "security_id": home})
            master[home]["related"].append({"rel": "us_listing", "security_id": us})
    for sid, m in master.items():
        m["primary_listing"] = not any(x["rel"] == "home_listing" for x in m["related"])
        m["coverage"] = tiers(m)
    reg.save()
    secs = sorted(master.values(), key=lambda m: (m.get("country_listing") or "~", m["ticker"]))
    out.mkdir(parents=True, exist_ok=True)
    (out / "security_master.json").write_text(json.dumps({"generated": ts, "count": len(secs), "rejected": rejected,
                                                         "securities": [{k: v for k, v in m.items() if k != "production"} for m in secs]}, default=str))
    (out / "screener.json").write_text(json.dumps({"generated": ts, "rows": [screener_row(m) for m in secs]}, separators=(",", ":")))
    rep = report(secs, u, d, rejected)
    (out / "coverage.json").write_text(json.dumps(rep, indent=1, default=str))
    return rep


def screener_row(m: dict) -> dict:
    p = m.get("production") or {}
    return {"id": m["security_id"], "t": m["ticker"], "n": m.get("name"), "c": m.get("country_listing"), "hq": m.get("hq_country") or m.get("index_country"),
            "x": m.get("mic"), "s": m.get("sector"), "i": m.get("industry"), "ty": m.get("security_type"), "tier": m["coverage"]["tier"],
            "mcap": p.get("mcap"), "q": p.get("s_quality"), "v": p.get("s_value"), "m": p.get("s_momentum"), "sf": p.get("v2_balance"),
            "conf": p.get("confidence_v2"), "ver": (p.get("verification") or {}).get("status"), "lim": m["coverage"]["limitations"],
            "prod": bool(p), "src": m["sources"]}


def report(secs: list[dict], u: dict, d: dict, rejected: list) -> dict:
    C = lambda f: dict(Counter(f(m) or "unknown" for m in secs).most_common())
    fl = lambda k: sum(m["coverage"]["flags"][k] for m in secs)
    alloc = u.get("meta", {}).get("allocation") or {}
    acwi_t = [c["ticker"] for c in u["companies"]]
    prod = {s["ticker"] for s in d["stocks"]}
    acwi_us = {c["ticker"] for c in u["companies"] if c.get("mic") in US_MICS}
    return {"generated": _now(), "total_securities": len(secs), "rejected_unidentifiable": len(rejected),
            "by_country_of_listing": C(lambda m: m.get("country_listing")), "by_exchange": C(lambda m: m.get("mic")),
            "by_sector": C(lambda m: m.get("sector")), "by_security_type": C(lambda m: m.get("security_type")), "by_status": C(lambda m: m.get("status")),
            "tiers": {k: fl(k) for k in ("discovered", "identifier_validated", "price", "fundamentals", "research_ready", "backtest_ready")},
            "by_highest_tier": C(lambda m: str(m["coverage"]["tier"])),
            "reconciliation": {
                "acwi_planned_allocation": sum(alloc.values()),
                "acwi_selected_before_identity_checks": len(u["companies"]) + sum(1 for x in u.get("duplicates", []) if x.get("kind") == "rejected"),
                "acwi_companies_kept": len(u["companies"]),
                "acwi_rejected_in_build": [x for x in u.get("duplicates", []) if x.get("kind") == "rejected"],
                "acwi_tickers_on_more_than_one_exchange": sorted(t for t, n in Counter(acwi_t).items() if n > 1),
                "production_stocks": len(prod),
                "production_matched_to_acwi_us_listing": len(prod & acwi_us),
                "production_not_in_acwi_us_listings": sorted(prod - acwi_us),
                "adr_links_to_home_listings": len(u.get("adr_links", [])),
                "note": "'991' in config.py is an approximate comment, not a count; the ACWI build kept 990 of its planned selection."}}


# ------------------------------------------------------------------ ingestion (network)
ISHARES_FUNDS = {  # broad, free, daily holdings files: the repeatable way to discover listings by market
    "ITOT": "https://www.ishares.com/us/products/239724/ishares-core-s-p-total-u-s-stock-market-etf/latest-holdings.csv",
    "IEFA": "https://www.ishares.com/us/products/244049/ishares-core-msci-eafe-etf/latest-holdings.csv",
    "IEMG": "https://www.ishares.com/us/products/244050/ishares-core-msci-emerging-markets-etf/latest-holdings.csv",
    "XCS_CA": "https://www.blackrock.com/ca/investors/en/products/239852/ishares-sptsx-small-cap-index-etf/1464253357814.ajax?fileType=csv&fileName=XCS_holdings&dataType=fund",
}
SEC_EXCHANGE_URL = "https://www.sec.gov/files/company_tickers_exchange.json"


def ingest(root: Path = Path("."), get=None) -> dict:
    """download holdings / ticker files into data/universe/sources (raw inputs, git-ignored), then `build` again"""
    import os
    import requests
    get = get or (lambda url, **kw: requests.get(url, timeout=120, **kw))
    src = Path(root) / SOURCES
    src.mkdir(parents=True, exist_ok=True)
    res = {}
    for f, url in ISHARES_FUNDS.items():
        if not url:
            res[f] = "skipped: no verified URL"
            continue
        try:
            r = get(url, headers={"User-Agent": "Mozilla/5.0 (macro-compass research)"})
            r.raise_for_status()
            n = len(parse_ishares(r.text, f))
            if n == 0:
                res[f] = "failed: no equity rows parsed (format changed?)"
                continue
            (src / f"ishares_{f.lower()}.csv").write_text(r.text, encoding="utf-8")
            res[f] = f"ok: {n} equity rows"
        except Exception as e:  # noqa: BLE001
            res[f] = f"failed: {type(e).__name__}"
    try:
        r = get(SEC_EXCHANGE_URL, headers={"User-Agent": os.environ.get("SEC_USER_AGENT") or config.SEC["user_agent"]})
        r.raise_for_status()
        (src / "sec_company_tickers_exchange.json").write_text(r.text)
        res["sec"] = f"ok: {len(parse_sec_exchange(r.json()))} listings on NYSE / Nasdaq / Cboe"
    except Exception as e:  # noqa: BLE001
        res["sec"] = f"failed: {type(e).__name__}"
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "ingest"])
    a = ap.parse_args(argv)
    if a.cmd == "ingest":
        print(json.dumps(ingest(), indent=1))
    rep = build()
    print(json.dumps({k: rep[k] for k in ("total_securities", "tiers", "rejected_unidentifiable")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
