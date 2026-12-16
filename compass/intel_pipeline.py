"""Information -> investment pipeline: collect, de-duplicate into events, assess materiality, link to holdings and
theses, record what changed. Runs every ~10 minutes in the local desk loop (compass.trading.desk) and daily in the
market workflow; each run only processes items it has not seen (state file of seen item ids and event keys).

SOURCES (authorised, free; modular - add a collector returning `Item`s)
  sec_edgar    SEC EDGAR 'current filings' Atom feed (8-K, 10-Q, 10-K, 6-K, 20-F, 4, SC 13D): official company disclosures,
               matched to the security master by CIK. Needs SEC_USER_AGENT ("name email"), max 10 requests/second.
  news         docs/news.json, already collected by compass.news: Yahoo Finance headlines + central-bank / agency /
               media RSS feeds (Fed, ECB, BoE, BoJ, SEC, BLS ... as configured there). Headlines and links only.
  releases     docs/calendar.json: economic releases with published actuals (official statistics via the calendar).
  Bloomberg, FT, The Economist and other paywalled publishers have no licensed free API; they are not scraped. A licensed
  feed can be added as a collector returning Items with tier 2.

EVENTS    items are grouped by (affected entities, event type, normalised headline terms) within 72 hours; an event
          records every source, the number of INDEPENDENT publishers (corroboration) and its evidence class:
          'confirmed fact' (filing, official release, central bank), 'reported' (tier-2 newsroom), 'commentary'
          (opinion / analysis sites, or headline phrasing such as 'should you', 'could', 'why').
MATERIALITY  score = source tier + event type weight + corroboration + exposure (held > top-ranked > universe) +
          market reaction (|1-day move| in volatility units when prices are available), mapped to
          critical >= 7, high >= 5, moderate >= 3, low otherwise. Commentary alone is capped at 'low'. Materiality never
          creates a trade: high / critical events affecting held or top-ranked names open a THESIS REVIEW (research
          refresh: re-priced valuation, rank and score vs the last recorded thesis, recorded with its reason).
"""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

OFFICIAL = re.compile(r"federal reserve|\bfed\b|european central bank|\becb\b|bank of england|bank of japan|bank of canada|\bsec\b|"
                      r"bureau of labor|\bbls\b|\bbea\b|census bureau|statistics|treasury|eurostat|imf|oecd", re.I)
TIER2 = re.compile(r"reuters|associated press|\bap\b|bloomberg|financial times|wall street journal|\bwsj\b|cnbc|mt newswires|"
                   r"dow jones|barron|economist|nikkei|the guardian|bbc|cnn|marketwatch|investor's business daily|business wire|pr newswire|globenewswire", re.I)
COMMENTARY_PUB = re.compile(r"motley fool|zacks|24/7 wall|tikr|simply wall|trefis|gurufocus|insider monkey|seeking alpha|benzinga|investorplace|tipranks", re.I)
COMMENTARY_TXT = re.compile(r"\bshould you\b|\bcould\b|\bmight\b|\bwhy\b|\bis it time\b|\bbest stocks?\b|\bbuy now\b|\bprediction\b|\b\d+ reasons?\b|\?$", re.I)
TYPES = [("guidance", r"guidance|outlook|forecast cut|raises forecast|lowers", 3), ("earnings", r"earnings|results|quarter|revenue|eps|10-q|10-k|20-f|6-k", 2),
         ("m&a", r"acqui|merger|takeover|buyout|bid for|sc 13d|stake", 3), ("rating", r"downgrade|upgrade|price target", 1),
         ("legal/regulatory", r"lawsuit|probe|investigation|charges|fine|antitrust|recall|sec charges", 2),
         ("management", r"ceo|cfo|resign|appoint|steps down", 2), ("capital", r"dividend|buyback|repurchase|offering|debt|bond", 2),
         ("insider", r"\bform 4\b|insider", 1), ("monetary policy", r"rate decision|interest rate|policy rate|monetary policy|hike|cut rates|fomc|minutes", 3),
         ("economic release", r"cpi|inflation|payroll|employment|gdp|pmi|retail sales|jobless", 2),
         ("geopolitical", r"tariff|sanction|export control|war|conflict|embargo|election", 3), ("material event", r"8-k", 2)]
LEVELS = [(7, "critical"), (5, "high"), (3, "moderate"), (0, "low")]
SEC_FORMS = ["8-K", "10-Q", "10-K", "6-K", "20-F", "4", "SC 13D"]


@dataclass
class Item:
    id: str
    title: str
    url: str
    publisher: str
    published: str
    kind: str                                   # filing | news | official | release
    tickers: list = field(default_factory=list)
    sectors: list = field(default_factory=list)
    economies: list = field(default_factory=list)
    form: str | None = None


def _iso(x) -> str:
    try:
        return datetime.fromisoformat(str(x).replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ collectors
def parse_edgar_atom(xml: str, cik_to_ticker: dict) -> list[Item]:
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in ET.fromstring(xml).findall("a:entry", ns):
        title = (e.findtext("a:title", "", ns) or "").strip()            # "8-K - APPLE INC (0000320193) (Filer)"
        m = re.match(r"(\S+(?: \S+)?) - (.+?) \((\d{10})\)", title)
        if not m:
            continue
        form, name, cik = m.group(1), m.group(2), str(int(m.group(3)))
        t = cik_to_ticker.get(cik)
        if not t:
            continue                                                       # outside the security master
        link = (e.find("a:link", ns).get("href") if e.find("a:link", ns) is not None else "")
        out.append(Item(id="sec:" + (e.findtext("a:id", "", ns) or link)[-60:], title=f"{form}: {name}", url=link, publisher="SEC EDGAR",
                        published=_iso(e.findtext("a:updated", "", ns)), kind="filing", tickers=[t], form=form))
    return out


def sec_edgar(docs: Path, get=None) -> tuple[list[Item], list[str]]:
    import os
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        return [], ["sec_edgar: SEC_USER_AGENT not set (SEC requires 'name email'); skipped"]
    sm = json.loads((Path(docs) / "universe/security_master.json").read_text())["securities"] if (Path(docs) / "universe/security_master.json").exists() else []
    cik = {str(int(r["cik"])): r["ticker"] for r in sm if r.get("cik") and str(r["cik"]).isdigit() and r.get("country_listing") in ("USA", None)}
    if get is None:
        import requests
        get = lambda url: requests.get(url, headers={"User-Agent": ua}, timeout=20)  # noqa: E731
    items, errs = [], []
    for f in SEC_FORMS:
        try:
            r = get(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={f.replace(' ', '+')}&count=100&output=atom")
            if r.status_code != 200:
                errs.append(f"sec_edgar {f}: HTTP {r.status_code}")
                continue
            items += [i for i in parse_edgar_atom(r.text, cik) if i.form == f or f == "4"]
        except Exception as e:  # noqa: BLE001
            errs.append(f"sec_edgar {f}: {type(e).__name__}")
    return items, errs


def news_items(docs: Path) -> list[Item]:
    p = Path(docs) / "news.json"
    if not p.exists():
        return []
    out = []
    for n in json.loads(p.read_text()).get("items", []):
        off = n.get("source_kind") in ("central_bank", "official", "agency") or bool(OFFICIAL.search(n.get("publisher") or ""))
        out.append(Item(id="news:" + str(n.get("id") or n.get("url")), title=n.get("title") or "", url=n.get("url") or "", publisher=n.get("publisher") or "",
                        published=_iso(n.get("published")), kind="official" if off else "news",
                        tickers=sorted(set(n.get("companies") or [])), sectors=n.get("sectors") or [], economies=n.get("economies") or []))
    return out


def release_items(docs: Path, today: str) -> list[Item]:
    p = Path(docs) / "calendar.json"
    if not p.exists():
        return []
    out = []
    for e in json.loads(p.read_text()).get("events", []):
        if e.get("actual") in (None, "") or str(e.get("date", ""))[:10] > today:
            continue
        out.append(Item(id=f"rel:{e.get('country')}:{e.get('event')}:{e.get('date')}", title=f"{e.get('event')} ({e.get('country')}): actual {e.get('actual')}"
                        + (f" vs forecast {e.get('forecast')}" if e.get("forecast") not in (None, "") else ""), url="", publisher="economic calendar (official release)",
                        published=_iso(e.get("date")), kind="release", economies=[e.get("country")] if e.get("country") else []))
    return out


# ------------------------------------------------------------------ events
def classify(it: Item) -> tuple[str, int]:
    text = f"{it.form or ''} {it.title}".lower()
    for name, rx, w in TYPES:
        if re.search(rx, text):
            return name, w
    return "other", 0


SPECULATION = re.compile(r"chatter|rumou?r|reportedly|sources say|people familiar|in talks|considering|weighs|exploring|speculat", re.I)


def evidence(it: Item) -> tuple[str, int]:
    if it.kind in ("filing", "official", "release"):
        return "confirmed fact", 3
    if SPECULATION.search(it.title):
        return "speculation (unconfirmed)", 0
    if COMMENTARY_PUB.search(it.publisher) or COMMENTARY_TXT.search(it.title):
        return "commentary", 0
    if TIER2.search(it.publisher):
        return "reported", 2
    return "reported (unverified outlet)", 1


def event_key(it: Item, typ: str) -> str:
    words = sorted(set(re.findall(r"[a-z]{5,}", it.title.lower())) - {"stock", "stocks", "shares", "market", "report", "today", "after", "about"})[:4]
    ents = sorted(set(it.tickers)) or sorted(set(it.economies)) or sorted(set(it.sectors))
    basis = [typ, ents] if ents and typ != "other" else [typ, ents, words]
    return hashlib.sha256(json.dumps(basis).encode()).hexdigest()[:16]


def build_events(items: list[Item], exposure: dict, moves: dict | None = None, window_h: int = 72) -> list[dict]:
    """exposure: {ticker: 'held' | 'ranked' | 'universe'}; moves: {ticker: 1-day move in volatility units}"""
    ev: dict[str, dict] = {}
    for it in sorted(items, key=lambda i: i.published):
        typ, tw = classify(it)
        cls, sw = evidence(it)
        k = event_key(it, typ)
        e = ev.get(k)
        if e and (datetime.fromisoformat(it.published[:19]) - datetime.fromisoformat(e["first_seen"][:19])) > timedelta(hours=window_h):
            k = k + ":" + it.published[:10]
            e = ev.get(k)
        if not e:
            e = ev[k] = {"event_key": k, "type": typ, "type_weight": tw, "headline": it.title, "first_seen": it.published, "last_seen": it.published,
                         "tickers": [], "sectors": [], "economies": [], "sources": [], "publishers": set(), "best_evidence": (cls, sw)}
        e["last_seen"] = max(e["last_seen"], it.published)
        for f in ("tickers", "sectors", "economies"):
            e[f] = sorted(set(e[f]) | set(getattr(it, f)))
        e["sources"].append({"publisher": it.publisher, "title": it.title, "url": it.url, "published": it.published, "kind": it.kind, "evidence": cls, "id": it.id})
        e["publishers"].add(it.publisher.lower())
        if sw > e["best_evidence"][1]:
            e["best_evidence"], e["headline"] = (cls, sw), it.title
    out = []
    for e in ev.values():
        cls, sw = e.pop("best_evidence")
        n = len(e.pop("publishers"))
        exp = max((3 if exposure.get(t) == "held" else 2 if exposure.get(t) == "ranked" else 1 if t in exposure else 0) for t in e["tickers"]) if e["tickers"] else (1 if e["economies"] or e["sectors"] else 0)
        mv = max((abs((moves or {}).get(t, 0.0)) for t in e["tickers"]), default=0.0)
        score = sw + e["type_weight"] + min(n - 1, 2) + exp + (2 if mv >= 3 else 1 if mv >= 2 else 0)
        level = next(name for th, name in LEVELS if score >= th)
        if cls == "commentary":
            level = "low"
        elif cls.startswith("speculation") and level in ("critical", "high"):
            level = "moderate"                                   # unconfirmed reports never rank above moderate
        if level == "critical" and exp < 2 and not (e["type"] in ("monetary policy", "economic release", "geopolitical") and e["economies"]):
            level = "high"                                       # critical needs a held / top-ranked name or a macro event with a named economy
        if exp == 0 and not e["economies"] and level in ("critical", "high"):
            level = "moderate"
        e.update(evidence=cls, independent_sources=n, corroborated=n >= 2 or sw >= 3, exposure=["none", "universe", "top-ranked", "held"][exp] if exp <= 3 else "held",
                 market_move_sigma=round(mv, 2) if mv else None, score=score, materiality=level,
                 why=f"{cls}; {typ}; {n} independent source(s); exposure: {['none', 'universe', 'top-ranked', 'held'][exp]}" + (f"; price move {mv:.1f} sd" if mv else ""),
                 action="thesis review" if level in ("critical", "high") and exp >= 2 else "monitor" if level != "low" else "none")
        out.append(e)
    return sorted(out, key=lambda e: (-e["score"], e["last_seen"]), reverse=False)


def price_moves(docs: Path, tickers: set) -> dict:
    import numpy as np
    out = {}
    for t in tickers:
        p = Path(docs) / "market/prices" / f"{t}.json"
        if not p.exists():
            continue
        c = [b[4] for b in json.loads(p.read_text()).get("bars", [])[-64:] if b[4]]
        if len(c) > 30:
            r = np.diff(np.log(c))
            sd = r[:-1].std()
            out[t] = float(r[-1] / sd) if sd > 0 else 0.0
    return out


# ------------------------------------------------------------------ thesis reviews (research refresh)
def thesis_review(docs: Path, state_dir: Path, tickers: list[str], reason: dict) -> list[dict]:
    """compare the current re-priced valuation / rank / score with the last recorded thesis snapshot; append the change"""
    R = json.loads((Path(docs) / "research/company_ranking.json").read_text()) if (Path(docs) / "research/company_ranking.json").exists() else {"rows": []}
    rows = {r["ticker"]: r for r in R["rows"]}
    hist = Path(state_dir) / "thesis_history.jsonl"
    last = {}
    if hist.exists():
        for ln in hist.read_text().splitlines():
            x = json.loads(ln)
            last[x["ticker"]] = x
    out = []
    for t in tickers:
        r = rows.get(t)
        snap = {"ticker": t, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "trigger": reason.get("event_key"), "trigger_headline": reason.get("headline"),
                "materiality": reason.get("materiality"), "rank": r and r.get("rank"), "score": r and r.get("score"), "value": r and r.get("value"),
                "price": r and r.get("price"), "er_base": r and r.get("er_base"), "level": r and r.get("level"), "valuation_date": r and r.get("valuation_date")}
        p = last.get(t)
        ch = {k: [p.get(k), snap[k]] for k in ("rank", "score", "value", "er_base", "level") if p and p.get(k) != snap[k]}
        snap["changes"] = ch
        snap["conclusion"] = ("first recorded thesis" if not p else "no change in valuation, rank or score: thesis stands; event noted" if not ch
                              else "thesis inputs changed: " + ", ".join(f"{k} {v[0]} -> {v[1]}" for k, v in ch.items()))
        snap["note"] = ("Valuations update when filings arrive (daily build); the event is linked so the next filing-driven "
                        "revaluation is attributed to it. No automatic overlay is applied from news.")
        with hist.open("a") as f:
            f.write(json.dumps(snap, default=str) + "\n")
        out.append(snap)
    return out


# ------------------------------------------------------------------ run
def run(docs: Path, state_dir: Path, held: dict | None = None, collect_sec: bool = True, sec_get=None, today: str | None = None) -> dict:
    docs, state_dir = Path(docs), Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    sp = state_dir / "intel_state.json"
    st = json.loads(sp.read_text()) if sp.exists() else {"seen": [], "events": {}, "runs": []}
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    errs, items = [], news_items(docs) + release_items(docs, today)
    health = {"news_items": len(items)}
    if collect_sec:
        si, se = sec_edgar(docs, sec_get)
        items += si
        errs += se
        health["sec_items"] = len(si)
    seen = set(st["seen"])
    new = [i for i in items if i.id not in seen]
    R = json.loads((docs / "research/company_ranking.json").read_text()) if (docs / "research/company_ranking.json").exists() else {"rows": []}
    exposure = {r["ticker"]: ("ranked" if (r.get("rank") or 999) <= 30 else "universe") for r in R["rows"]}
    exposure.update({t: "held" for t in (held or {})})
    evs = build_events(items, exposure, price_moves(docs, {t for i in new for t in i.tickers}))
    new_ids = {i.id for i in new}
    reviews = []
    rank = {lv: n for n, (_, lv) in enumerate(reversed(LEVELS))}
    for e in evs:
        prev = st["events"].get(e["event_key"])
        e["new"] = any(x["id"] in new_ids for x in e["sources"]) and (prev is None or rank[e["materiality"]] > rank.get(prev["materiality"], 0))
        if e["new"] and e["action"] == "thesis review":
            reviews += thesis_review(docs, state_dir, [t for t in e["tickers"] if exposure.get(t) in ("held", "ranked")], e)
    for e in evs:
        st["events"][e["event_key"]] = {"materiality": e["materiality"], "last_seen": e["last_seen"]}
    st["seen"] = sorted(seen | {i.id for i in items})[-20000:]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    st["runs"] = (st["runs"] + [{"at": now, "items": len(items), "new_items": len(new), "errors": errs}])[-200:]
    st["last_success"] = now if not errs else st.get("last_success")
    sp.write_text(json.dumps(st))
    res = {"generated": now, "method": __doc__.strip(), "health": {**health, "new_items": len(new), "errors": errs, "last_success": st.get("last_success"),
           "sources": {"sec_edgar": "on" if collect_sec else "off", "news": "docs/news.json", "releases": "docs/calendar.json"}},
           "counts": {lv: sum(1 for e in evs if e["materiality"] == lv) for _, lv in LEVELS},
           "events": [e for e in evs if e["materiality"] != "low"][:150] + [e for e in evs if e["materiality"] == "low"][:50], "thesis_reviews": reviews}
    return res


def main(argv=None) -> int:
    import argparse
    from .history import clean, write_json_atomic
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--state", type=Path, default=Path("paper/intel"))
    ap.add_argument("--no-sec", action="store_true")
    a = ap.parse_args(argv)
    r = run(a.docs, a.state, collect_sec=not a.no_sec)
    pub = dict(r, thesis_reviews=[{k: v for k, v in x.items()} for x in r["thesis_reviews"]])     # no holdings in public output: exposure 'held' only when the desk passes holdings
    write_json_atomic(a.docs / "research/intelligence.json", clean(pub))
    print(json.dumps({"counts": r["counts"], "health": r["health"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
