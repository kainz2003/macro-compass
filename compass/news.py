"""Central news intelligence service: one enriched feed (docs/news.json) for every page and the paper-trading engine.

SOURCES (free, publicly offered feeds or the existing Yahoo collection; headlines, links and the feed's own short
summary only: no article bodies are fetched, no paywall is touched)
  Yahoo Finance company and market news (docs/market/news.json, collected by compass.market)
  RSS: Federal Reserve, ECB, Bank of England, Bank of Canada press releases; SEC press releases; BBC Business; CNBC.
  Bloomberg, Reuters and the FT are not used: they require licences.
PIPELINE
  normalise -> deduplicate syndicated stories (same URL, or headline token overlap >= 0.8 within 72 hours; the
  earliest copy is kept and the others are listed as syndications) -> link entities (universe companies by ticker or
  exact cleaned name, economies by country names, demonyms and central banks, sectors from linked companies and a
  keyword lexicon) -> classify (15 categories, keyword rules) -> themes (named transmission chains with beneficiaries,
  losers, supply chains, commodity, currency and rate implications) -> importance (1-3) -> impact
  (positive / negative / mixed / uncertain, with confidence and the rule that produced it).
Impact labels describe the reported development for the linked entities. They are rule output, not price forecasts:
sentiment does not reliably translate into price direction, and the trading engine never trades on news alone.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from .history import clean, read_json, write_json_atomic

FEEDS = {
    "Federal Reserve": ("https://www.federalreserve.gov/feeds/press_all.xml", "USA"),
    "European Central Bank": ("https://www.ecb.europa.eu/rss/press.html", "EUR"),
    "Bank of England": ("https://www.bankofengland.co.uk/rss/news", "GBR"),
    "Bank of Canada": ("https://www.bankofcanada.ca/content_type/press-releases/feed/", "CAN"),
    "US SEC": ("https://www.sec.gov/news/pressreleases.rss", "USA"),
    "BBC Business": ("https://feeds.bbci.co.uk/news/business/rss.xml", None),
    "CNBC": ("https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114", None),
}
OFFICIAL = {"Federal Reserve", "European Central Bank", "Bank of England", "Bank of Canada", "US SEC"}

CATEGORIES = {
    "monetary policy": r"\b(rate (cut|hike|decision)|interest rates?|central bank|federal reserve|fed\b|fomc|ecb|bank of (england|canada|japan)|boj|pboc|monetary policy|basis points|quantitative)",
    "inflation": r"\b(inflation|cpi|consumer prices|pce|price index|deflation|disinflation)",
    "growth": r"\b(gdp|recession|economic growth|economy (grew|shrank|contracted)|slowdown|pmi|output)",
    "employment": r"\b(jobs?|payrolls?|unemployment|jobless|labou?r market|hiring|layoffs?|wages?)",
    "fiscal policy": r"\b(budget|deficit|fiscal|tax (cut|bill|reform|hike)|stimulus|treasury issuance|debt ceiling|government spending)",
    "geopolitics": r"\b(war|military|sanctions?|conflict|missile|invasion|election|geopolitic|ceasefire|nato)",
    "trade": r"\b(tariffs?|trade (war|deal|talks|deficit)|exports?|imports?|export controls?|wto)",
    "regulation": r"\b(regulat\w+|antitrust|lawsuit|fine[sd]?\b|probe|investigation|sec charges|ruling|approval|fda)",
    "corporate earnings": r"\b(earnings|quarterly results|revenue|profit|guidance|eps|beats?|miss(es|ed)?|outlook)",
    "mergers and acquisitions": r"\b(acquir\w+|acquisition|merger|takeover|buyout|deal to buy|bid for|spin-?off)",
    "commodities": r"\b(oil|crude|opec|natural gas|lng|gold|copper|silver|aluminium|aluminum|wheat|corn|iron ore|lithium|commodit)",
    "technology": r"\b(ai\b|artificial intelligence|semiconductors?|chips?|cloud|software|data cent(er|re)s?|nvidia|quantum)",
    "financial stability": r"\b(bank (run|failure|collapse|stress)|systemic|bailout|liquidity crisis|contagion|stress test)",
    "credit": r"\b(bonds?|yields?|credit (rating|spread)|downgrade|default|high-yield|junk|debt (sale|issuance)|moody|fitch|s&p global ratings)",
    "supply chains": r"\b(supply chain|shortage|shipping|freight|port (strike|closure)|logistics|rare earths?|bottleneck)",
}
SECTOR_WORDS = {
    "TECH": r"\b(semiconductors?|chips?|software|cloud|ai\b|data cent(er|re)s?)", "ENRG": r"\b(oil|crude|opec|natural gas|lng|refin\w+|drilling)",
    "FINL": r"\b(banks?|lenders?|insurers?|asset managers?|brokerage)", "HLTH": r"\b(pharma\w*|drugmakers?|biotech|fda|vaccines?|hospital)",
    "MATL": r"\b(copper|iron ore|steel|aluminium|aluminum|lithium|mining|miners?|chemicals?|gold)", "INDU": r"\b(airlines?|defen[cs]e|aerospace|railroads?|machinery|shipping)",
    "DISC": r"\b(retail(ers)?|automakers?|cars?|ev\b|consumer spending|restaurants?|travel)", "STAP": r"\b(food prices|grocer\w*|beverages?|household products)",
    "UTIL": r"\b(utilit(y|ies)|power grid|electricity prices)", "REIT": r"\b(real estate|property market|reits?|housing|mortgage rates?)",
    "COMM": r"\b(telecoms?|media|streaming|social media|advertising)",
}
ECON_WORDS = {
    "USA": ["united states", "u.s.", "us economy", "american", "federal reserve", "fed ", "washington", "wall street", "fomc"],
    "CAN": ["canada", "canadian", "bank of canada", "ottawa"], "MEX": ["mexico", "mexican", "banxico"], "BRA": ["brazil", "brazilian"],
    "CHL": ["chile", "chilean"], "GBR": ["britain", "british", "united kingdom", "u.k.", "bank of england", "london"],
    "DEU": ["germany", "german", "bundesbank", "berlin"], "FRA": ["france", "french", "paris"], "ITA": ["italy", "italian", "rome"],
    "ESP": ["spain", "spanish", "madrid"], "NLD": ["netherlands", "dutch"], "BEL": ["belgium", "belgian"], "CHE": ["switzerland", "swiss", "snb"],
    "SWE": ["sweden", "swedish", "riksbank"], "DNK": ["denmark", "danish"], "NOR": ["norway", "norwegian", "norges bank"],
    "POL": ["poland", "polish"], "TUR": ["turkey", "turkish", "türkiye"], "ISR": ["israel", "israeli"], "SAU": ["saudi"],
    "ZAF": ["south africa", "south african"], "JPN": ["japan", "japanese", "bank of japan", "boj", "tokyo"], "CHN": ["china", "chinese", "beijing", "pboc"],
    "IND": ["india", "indian", "rbi", "new delhi"], "KOR": ["south korea", "korean", "seoul"], "TWN": ["taiwan", "taiwanese", "tsmc"],
    "AUS": ["australia", "australian", "rba"], "IDN": ["indonesia", "indonesian"], "SGP": ["singapore"], "THA": ["thailand", "thai"],
    "EUR": ["euro zone", "eurozone", "euro area", "ecb", "european central bank"],
}
EURO = ["DEU", "FRA", "ITA", "ESP", "NLD", "BEL"]
THEMES = [
    {"id": "chip_export_controls", "label": "Semiconductor export controls", "all": [r"\b(chips?|semiconductors?)", r"\b(export (controls?|restrictions?|ban)|restrict\w* exports?)"],
     "sectors": ["TECH"], "economies": ["USA", "CHN", "TWN", "KOR", "NLD", "JPN"], "losers": "chip designers and equipment makers with China revenue",
     "beneficiaries": "domestic suppliers in the restricting country and non-restricted competitors", "supply_chain": "lithography, memory, advanced packaging, foundry capacity",
     "currency": None, "rates": None, "commodity": None, "horizons": {"immediate": "semiconductor shares reprice on revenue at risk", "medium": "lost China sales, rerouted orders", "long": "parallel supply chains, higher capex"}},
    {"id": "oil_supply", "label": "Oil supply shock", "all": [r"\b(oil|crude|opec)", r"\b(cut|disrupt\w*|attack|sanction\w*|surge|spike|output)"],
     "sectors": ["ENRG", "INDU", "DISC"], "economies": ["SAU", "NOR", "CAN", "USA", "IND", "JPN", "DEU"], "beneficiaries": "oil producers, oil-exporting economies' currencies",
     "losers": "airlines, transport, energy-intensive industry, oil importers", "supply_chain": "refining, shipping, petrochemicals", "commodity": "oil up",
     "currency": "NOK, CAD, SAR-linked assets up; JPY, INR, TRY pressured", "rates": "headline inflation up; central banks less able to cut",
     "horizons": {"immediate": "energy stocks and breakevens rise", "medium": "margin squeeze for fuel users; inflation prints higher", "long": "demand destruction, investment in alternatives"}},
    {"id": "rate_cut", "label": "Policy rate cut", "all": [r"\b(cuts?|lower\w*|reduc\w*)", r"\b(interest rates?|policy rate|benchmark rate|basis points|rate cut)"],
     "sectors": ["REIT", "UTIL", "FINL"], "economies": [], "beneficiaries": "rate-sensitive equities, long-duration bonds, borrowers", "losers": "bank net interest margins, the cutting economy's currency",
     "supply_chain": None, "commodity": None, "currency": "the cutting economy's currency tends to weaken", "rates": "front-end yields fall; curve steepens",
     "horizons": {"immediate": "bonds rally, currency softens", "medium": "credit growth and housing activity improve", "long": "depends on whether inflation stays anchored"}},
    {"id": "rate_hike", "label": "Policy rate hike", "all": [r"\b(rais\w*|hik\w*|increas\w*)", r"\b(interest rates?|policy rate|benchmark rate|basis points|rate hike)"],
     "sectors": ["REIT", "UTIL", "FINL", "TECH"], "economies": [], "beneficiaries": "bank margins, the hiking economy's currency, savers", "losers": "long-duration equities, housing, leveraged borrowers",
     "supply_chain": None, "commodity": None, "currency": "the hiking economy's currency tends to strengthen", "rates": "front-end yields rise; curve flattens",
     "horizons": {"immediate": "bond yields up, growth stocks down", "medium": "slower credit and housing", "long": "lower inflation at the cost of growth"}},
    {"id": "tariffs", "label": "Tariffs / trade barriers", "all": [r"\b(tariffs?|trade war|import duties|levies)"],
     "sectors": ["INDU", "DISC", "TECH", "MATL"], "economies": ["USA", "CHN", "MEX", "CAN"], "beneficiaries": "protected domestic producers", "losers": "importers, exporters to the tariffing market, consumers",
     "supply_chain": "cross-border manufacturing (autos, electronics, steel)", "commodity": None, "currency": "targeted economies' currencies weaken", "rates": "goods inflation up in the tariffing economy",
     "horizons": {"immediate": "exporter shares fall", "medium": "margin pressure, rerouted trade", "long": "supply-chain relocation"}},
    {"id": "bank_stress", "label": "Banking stress", "all": [r"\b(banks?|lenders?)", r"\b(run|failure|collapse|deposit outflows?|bailout|rescue|stress)"],
     "sectors": ["FINL", "REIT"], "economies": [], "beneficiaries": "large, well-capitalised banks (deposit inflows), Treasuries", "losers": "regional banks, commercial real estate, credit-dependent borrowers",
     "supply_chain": None, "commodity": "gold up (safe haven)", "currency": "safe havens (USD, CHF, JPY) up", "rates": "rate-cut expectations rise",
     "horizons": {"immediate": "bank shares and credit spreads widen", "medium": "tighter lending standards", "long": "regulatory tightening"}},
    {"id": "ai_capex", "label": "AI / data-centre investment", "all": [r"\b(ai\b|artificial intelligence|data cent(er|re)s?)", r"\b(invest\w*|capex|spending|build\w*|orders?)"],
     "sectors": ["TECH", "UTIL", "INDU"], "economies": ["USA", "TWN", "KOR"], "beneficiaries": "GPU, memory and networking suppliers, power and grid equipment, utilities",
     "losers": "companies whose business AI substitutes; cash-flow of heavy spenders", "supply_chain": "GPUs, HBM memory, advanced packaging, power equipment", "commodity": "copper, power demand up",
     "currency": None, "rates": None, "horizons": {"immediate": "supplier shares rise", "medium": "order backlogs, power demand", "long": "returns on capex decide whether the cycle lasts"}},
    {"id": "china_stimulus", "label": "Chinese stimulus", "all": [r"\b(china|chinese|beijing|pboc)", r"\b(stimulus|easing|support measures|rate cut)"],
     "sectors": ["MATL", "INDU", "DISC"], "economies": ["CHN", "AUS", "CHL", "BRA", "KOR", "DEU"], "beneficiaries": "metals miners, commodity exporters, luxury and capital-goods exporters to China",
     "losers": None, "supply_chain": "iron ore, copper, machinery", "commodity": "industrial metals up", "currency": "AUD, CLP, BRL tend to strengthen", "rates": None,
     "horizons": {"immediate": "metals and China-exposed equities rally", "medium": "depends on credit transmission", "long": "property-sector deleveraging limits the effect"}},
]
POS = r"\b(beats?|beat expectations|surges?|soars?|jumps?|record (high|profit)|upgrades?|raises? (guidance|outlook)|approv\w+|rebounds?|strong(er)?|growth accelerat\w+)"
NEG = r"\b(miss(es|ed)?|plunges?|slumps?|falls?|fell|tumbl\w+|sank|slid|drops?|cuts? (guidance|outlook|jobs)|downgrades?|warns?|recall\w*|lawsuit|probe|fined?|sanctions?|layoffs?|weak(er)?|default\w*|bankrupt\w*)"
CAT_WEIGHT = {"monetary policy": 3, "inflation": 3, "financial stability": 3, "geopolitics": 2, "trade": 2, "growth": 2, "employment": 2, "credit": 2,
              "fiscal policy": 2, "commodities": 2, "mergers and acquisitions": 1, "corporate earnings": 1, "regulation": 1, "technology": 1, "supply chains": 2}
# single-word company names that are ordinary English words are not matched by name (only by ticker)
COMMON = set("""target visa block match gap ball progressive general southern eaton apple amazon oracle shell total next square snap meta
alphabet ford chubb lowe best deere waste fair crown corning sun first global union american national public universal standard
international united energy capital trust state equity realty alliance pioneer power summit""".split())
SUFFIX = re.compile(r"\b(inc|corp|corporation|co|company|plc|ltd|limited|holdings?|group|sa|ag|nv|se|the|class [a-c])\b\.?", re.I)


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_rss(xml: str, publisher: str, retrieved: str) -> list[dict]:
    out = []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return out
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        g = {c.tag.split("}")[-1]: (c.text or "").strip() for c in it}
        link = g.get("link") or next((c.get("href") for c in it if c.tag.split("}")[-1] == "link" and c.get("href")), "")
        title = re.sub(r"\s+", " ", g.get("title", "")).strip()
        if not title or not link:
            continue
        pub = g.get("pubDate") or g.get("published") or g.get("updated") or g.get("date")
        try:
            ts = (parsedate_to_datetime(pub) if pub and "," in pub else datetime.fromisoformat(pub.replace("Z", "+00:00"))).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if pub else None
        except (TypeError, ValueError):
            ts = None
        summ = re.sub(r"<[^>]+>", " ", g.get("description") or g.get("summary") or "")
        out.append({"title": title, "url": link, "publisher": publisher, "published": ts, "retrieved": retrieved,
                    "summary": re.sub(r"\s+", " ", summ).strip()[:300] or None, "source_kind": "official" if publisher in OFFICIAL else "media", "related": []})
    return out


def fetch_feeds(fetch, retrieved: str) -> tuple[list[dict], dict]:
    items, status = [], {}
    for pub, (url, _) in FEEDS.items():
        try:
            got = parse_rss(fetch(url), pub, retrieved)
            items += got
            status[pub] = {"ok": True, "items": len(got)}
        except Exception as e:  # noqa: BLE001 - one feed failing never stops the others
            status[pub] = {"ok": False, "error": str(e)[:120]}
    return items, status


def _tokens(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 2}


def dedupe(items: list[dict]) -> list[dict]:
    items = sorted(items, key=lambda n: n.get("published") or "9999")
    kept: list[dict] = []
    for n in items:
        tk = _tokens(n["title"])
        dup = None
        for k in kept[-300:]:
            if n["url"] == k["url"]:
                dup = k
                break
            kt = k["_tk"]
            if tk and kt and len(tk & kt) / len(tk | kt) >= 0.8:
                t1, t2 = n.get("published"), k.get("published")
                if not t1 or not t2 or abs((datetime.fromisoformat(t1[:19]) - datetime.fromisoformat(t2[:19])).total_seconds()) <= 72 * 3600:
                    dup = k
                    break
        if dup:
            if n["url"] != dup["url"]:
                dup.setdefault("syndications", []).append({"publisher": n.get("publisher"), "url": n["url"]})
            dup["related"] = sorted(set(dup.get("related") or []) | set(n.get("related") or []))
        else:
            kept.append({**n, "_tk": tk})
    for k in kept:
        k.pop("_tk", None)
    return kept


def entity_index(universe: dict | None, stocks: list[dict]) -> dict:
    from . import config
    sec_code = {name: code for code, name, _ in config.SECTORS}
    names, sector_of, industry_of = {}, {}, {}
    for c in (universe or {}).get("companies", []):
        sym = c.get("yahoo") or c.get("ticker")
        if not sym:
            continue
        sector_of[sym] = sec_code.get(c.get("sector_gics"))
        nm = SUFFIX.sub("", (c.get("name") or "").lower()).strip(" .,&")
        if len(nm) >= 5 and len(nm.split()) <= 4 and not (len(nm.split()) == 1 and nm in COMMON):
            names[nm] = sym
    for s in stocks or []:
        sector_of.setdefault(s["ticker"], s.get("sector"))
        industry_of[s["ticker"]] = s.get("industry")
        nm = SUFFIX.sub("", (s.get("name") or "").lower()).strip(" .,&")
        if len(nm) >= 5 and not (len(nm.split()) == 1 and nm in COMMON):
            names.setdefault(nm, s["ticker"])
    pat = re.compile(r"\b(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")\b", re.I) if names else None
    return {"names": names, "pattern": pat, "sector": sector_of, "industry": industry_of}


def enrich(n: dict, idx: dict) -> dict:
    text = f"{n['title']} {n.get('summary') or ''}"
    low = text.lower()
    cos = set(n.get("related") or [])
    if idx.get("pattern"):
        cos |= {idx["names"][m.group(0).lower()] for m in idx["pattern"].finditer(text) if m.group(0)[0].isupper()}   # proper-noun matches only
    cats = [c for c, rx in CATEGORIES.items() if re.search(rx, low)]
    themes = [t for t in THEMES if all(re.search(rx, low) for rx in t["all"])]
    econ = {iso for iso, ws in ECON_WORDS.items() if any(w in f" {low} " for w in ws)}
    if re.search(r"\bU\.?S\.?\b|\bUSA\b", text):            # "US" in capitals (case-sensitive: never the pronoun)
        econ.add("USA")
    if FEEDS.get(n.get("publisher"), (None, None))[1]:
        econ.add(FEEDS[n["publisher"]][1])
    if n.get("economy"):
        econ.add(n["economy"])
    if "EUR" in econ:
        econ |= set(EURO)
    sectors = {idx["sector"].get(c) for c in cos if idx["sector"].get(c)} | {s for s, rx in SECTOR_WORDS.items() if re.search(rx, low)}
    for t in themes:
        sectors |= set(t["sectors"])
    pos, neg = bool(re.search(POS, low)), bool(re.search(NEG, low))
    impact = "mixed" if pos and neg else "positive" if pos else "negative" if neg else "uncertain"
    rule = "positive and negative keywords" if pos and neg else ("keyword rule: " + (re.search(POS, low) or re.search(NEG, low)).group(0)) if (pos or neg) else "no directional keyword"
    conf = "low" if impact == "uncertain" or not cats else "medium" if (pos != neg) else "low"
    imp = max([CAT_WEIGHT.get(c, 1) for c in cats] or [1])
    if n.get("source_kind") == "official" and set(cats) & {"monetary policy", "financial stability", "regulation"}:
        imp = 3
    imp = min(3, imp + (1 if len(n.get("syndications") or []) >= 2 else 0)) if cats else 1
    direct = sorted(cos)
    indirect = sorted({c for c, s in idx["sector"].items() if s in {x for t in themes for x in t["sectors"]}} - set(direct))[:25] if themes else []
    return {**n, "id": n.get("id") or hashlib.sha1(n["url"].encode()).hexdigest()[:16], "categories": cats or ["other"],
            "companies": direct, "indirect_companies": indirect, "sectors": sorted(sectors), "economies": sorted(econ),
            "industries": sorted({idx["industry"].get(c) for c in direct if idx["industry"].get(c)}),
            "themes": [{k: t[k] for k in ("id", "label", "beneficiaries", "losers", "supply_chain", "commodity", "currency", "rates", "horizons")} for t in themes],
            "importance": imp, "impact": {"direction": impact, "confidence": conf, "rationale": rule,
                                          "note": "describes the reported development for the linked entities; not a price forecast"}}


def build(docs: Path, fetch=None, universe: dict | None = None, stocks: list[dict] | None = None, now: str | None = None, keep_days: int = 14,
          max_items: int = 600) -> dict:
    docs = Path(docs)
    now = now or utcnow()
    raw = (read_json(docs / "market/news.json", None) or {}).get("items", [])
    items = [{"title": r.get("title"), "url": r.get("url") or r.get("link"), "publisher": r.get("publisher"), "published": r.get("published"),
              "retrieved": now, "summary": (r.get("summary") or None) and str(r["summary"])[:300], "related": r.get("related") or [],
              "economy": r.get("economy"), "source_kind": "media", "origin": "Yahoo Finance"} for r in raw if r.get("title") and (r.get("url") or r.get("link"))]
    status = {"Yahoo Finance": {"ok": True, "items": len(items)}}
    if fetch:
        rss, st = fetch_feeds(fetch, now)
        items += rss
        status.update(st)
    prev = (read_json(docs / "news.json", None) or {}).get("items", [])
    cutoff = (datetime.fromisoformat(now.replace("Z", "+00:00")) - timedelta(days=keep_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    pool = [p for p in prev if (p.get("published") or p.get("retrieved") or "") >= cutoff] + items       # keep recent history across runs
    idx = entity_index(universe, stocks or [])
    out = [enrich(n, idx) for n in dedupe(pool) if (n.get("published") or now) >= cutoff]
    out.sort(key=lambda n: (n.get("published") or ""), reverse=True)
    out = out[:max_items]
    by_theme = {}
    for n in out:
        for t in n["themes"]:
            by_theme.setdefault(t["id"], {"label": t["label"], "count": 0, "latest": None})
            by_theme[t["id"]]["count"] += 1
            by_theme[t["id"]]["latest"] = max(by_theme[t["id"]]["latest"] or "", n.get("published") or "")
    write_json_atomic(docs / "news.json", clean({"meta": {"generated": now, "sources": status, "method": __doc__.strip(), "window_days": keep_days},
                                                 "themes": by_theme, "items": out}))
    return {"items": len(out), "sources": {k: v.get("items", 0) if v.get("ok") else "failed" for k, v in status.items()}}


def http_fetch(url: str) -> str:
    import requests
    r = requests.get(url, headers={"user-agent": "macro-compass/1.0 (private research; RSS reader)"}, timeout=20)
    r.raise_for_status()
    return r.text


def main() -> None:
    ap = argparse.ArgumentParser(description="Build docs/news.json (news intelligence) from Yahoo news and free RSS feeds")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--no-rss", action="store_true")
    a = ap.parse_args()
    uni = read_json(a.docs / "research/global/universe.json", None)
    stocks = (read_json(a.docs / "data.json", None) or {}).get("stocks", [])
    print(json.dumps(build(a.docs, None if a.no_rss else http_fetch, uni, stocks)))


if __name__ == "__main__":
    main()
