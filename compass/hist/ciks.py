"""Resolve index members to SEC CIKs, including issuers that no longer exist.

Current constituents carry their CIK in Wikipedia's table. Former members are resolved by COMPANY NAME through
EDGAR's entity search (efts.sec.gov search-index), never by today's ticker map: tickers are reused (a removed
member's symbol may now belong to another issuer). Each match records the method and a name-similarity score;
anything not acceptable() stays unresolved and is reported, not guessed.
"""
from __future__ import annotations

import os
import re
import time

from . import store

SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
XBRL_START = "2009-07-01"        # first XBRL filings (large accelerated filers); all filers from mid-2011
IDX_URL = "https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/xbrl.idx"
PERIODIC = {"10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "20-F", "40-F"}
# legal-form words ignored when comparing names; "group", "holdings", "lp" and "llc" are deliberately NOT ignored: they
# separate a parent ("American Airlines Group") from its subsidiaries ("AMERICAN AIRLINES INC", "AIMCO PROPERTIES LP")
_STOP = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "the",
         "sa", "nv", "de", "new", "cl", "class", "a", "b", "&", "and", "of"}


def sec_headers() -> dict:
    """SEC refuses automated clients without a contact (HTTP 403 for the repository's default User-Agent), so the
    research downloader requires SEC_USER_AGENT, e.g. "Name you@example.com"."""
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua or "@" not in ua:
        raise RuntimeError("set SEC_USER_AGENT to 'name contact@email' (SEC rejects clients without a contact)")
    return {"User-Agent": ua}


def tokens(name: str | None) -> set[str]:
    s = re.sub(r"\(.*?\)|/[a-z]{2,3}/|/[a-z]{2,3}$|//.*$", " ", (name or "").lower().strip())  # "(AA)", "/CT/", "/CA", "//"
    s = re.sub(r"[^a-z0-9& ]", " ", s.replace("'", "").replace(".com", " com"))
    return {w for w in s.split() if w not in _STOP}


def acceptable(want: str | None, cand: str | None) -> float:
    """Similarity if the names are acceptably close, else 0: Jaccard >= 0.75, or every word of the wanted name inside
    the candidate's name with Jaccard >= 0.5 ("Interpublic Group" ~ "INTERPUBLIC GROUP OF COMPANIES"). A candidate
    that merely shares most words is refused ("First Republic Bank" !~ "Bank First Corp")."""
    sc = similarity(want, cand)
    return sc if sc >= 0.75 or (tokens(want) <= tokens(cand) and sc >= 0.5) else 0.0


def similarity(a: str | None, b: str | None) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def search(name: str, session=None) -> list[dict]:
    import requests
    from .. import config
    r = None
    for i in range(4):                       # SEC throttles bursts (403/429): back off; never read a refusal as "no match"
        try:
            r = (session or requests).get(SEARCH_URL, params={"keysTyped": name}, headers=sec_headers(), timeout=30)
        except requests.RequestException:
            r = None
        time.sleep(config.SEC["pause"])
        if r is not None and r.status_code == 200:
            break
        time.sleep(5 * (i + 1))
    if r is None or r.status_code != 200:
        raise RuntimeError(f"EDGAR entity search failed for {name!r}: HTTP {getattr(r, 'status_code', 'error')}")
    return [{"cik": int(h["_id"]), "entity": h["_source"].get("entity"), "rank": h["_source"].get("rank", 0)}
            for h in r.json().get("hits", {}).get("hits", []) if str(h.get("_id", "")).isdigit()]


def candidates(name: str, session=None) -> list[dict]:
    """EDGAR's entity index is a type-ahead on stored names ("AES CORP"), so a full legal name ("AES Corporation")
    can miss: query the name, then its core words without legal suffixes, then the first core word; union of hits."""
    core = [w for w in re.sub(r"\(.*?\)", " ", name).replace(",", " ").split() if w.lower().strip(".") not in _STOP]
    plain = re.sub(r"'s\b|[^A-Za-z0-9& ]", " ", " ".join(core)).split()
    queries = list(dict.fromkeys(q for q in (name, " ".join(core), core[0] if core else None, plain[0] if plain else None) if q))
    seen, out = set(), []
    for q in queries:
        for h in search(q, session):
            if h["cik"] not in seen:
                seen.add(h["cik"])
                out.append(h)
        if any(similarity(name, h["entity"]) >= 0.99 for h in out):
            break
    return out


def best_match(name: str, hits: list[dict], intervals: list | None = None, facts=None) -> dict | None:
    """Best name match; with `intervals` and a `facts(cik)` loader, only an issuer whose XBRL filings overlap a
    membership interval is accepted, which separates same-name issuers (AETNA /CT/ vs /PA/) and rejects
    today's holder of an old name. Issuers with no Company Facts at all (pre-XBRL) are accepted on the name only and
    marked so."""
    scored = [dict(h, score=round(acceptable(name, h["entity"]), 3)) for h in hits]
    scored = sorted((h for h in scored if h["score"] > 0), key=lambda h: (h["score"], h["rank"] or 0), reverse=True)
    if not scored or not intervals or facts is None:
        return scored[0] if scored else None
    from datetime import date
    pre_xbrl, ok = None, []
    for h in scored:
        d = facts(h["cik"])
        if d.get("status") != "ok" or not d.get("first_filed"):
            pre_xbrl = pre_xbrl or dict(h, check="no XBRL facts: name match only")
            continue
        for s0, e0 in intervals:
            # a member files while it is a member: first filing before the interval ends, last one after it starts
            # (a spin-off that inherited the name and only began filing after the removal is rejected)
            if d["first_filed"] < (e0 or "9999") and d["last_filed"] > (s0 or "2009-01-01"):
                # removed member: prefer the issuer that stopped filing closest to the removal (acquired companies stop
                # filing then; a namesake that kept filing for years is the weaker match)
                gap = abs((date.fromisoformat(d["last_filed"]) - date.fromisoformat(e0)).days) if e0 else 0
                ok.append((gap, -h["score"], dict(h, check=f"filings {d['first_filed']}..{d['last_filed']} overlap membership")))
                break
    if ok:
        return min(ok, key=lambda x: (x[0], x[1]))[2]
    # a name match without XBRL filings is accepted only for a member that left before XBRL existed; later on it is
    # usually a same-name subsidiary (e.g. "CHESAPEAKE ENERGY LOUISIANA LLC")
    return pre_xbrl if pre_xbrl and all(e0 and e0 < XBRL_START for _, e0 in intervals) else None


def name_index(force: bool = False, session=None) -> dict:
    """{cik: {name_at_filing_time: [first_filed, last_filed]}} from EDGAR's quarterly XBRL filing indexes (10-K/10-Q
    and similar periodic forms only). Names are as filed AT THE TIME, so renamed issuers (Yahoo -> Altaba, Chesapeake
    -> Expand Energy) are found under their old names. Past quarters are cached for good; the current one is refreshed."""
    import requests
    from datetime import date
    from .. import config
    p = store.path("sec", "xbrl_names.json.gz")
    idx = (None if force else store.read(p)) or {"quarters": [], "names": {}}
    today = date.today()
    cur_q = f"{today.year}Q{(today.month - 1) // 3 + 1}"
    for y in range(2009, today.year + 1):
        for q in range(1, 5):
            key = f"{y}Q{q}"
            if key > cur_q or (key in idx["quarters"] and key != cur_q):
                continue
            r = None
            for i in range(4):
                try:
                    r = (session or requests).get(IDX_URL.format(y=y, q=q), headers=sec_headers(), timeout=60)
                except requests.RequestException:
                    r = None
                time.sleep(config.SEC["pause"])
                if r is not None and r.status_code in (200, 404):
                    break
                time.sleep(5 * (i + 1))
            if r is None or r.status_code != 200:
                if r is not None and r.status_code == 404:
                    continue
                raise RuntimeError(f"EDGAR XBRL index {key} unavailable: HTTP {getattr(r, 'status_code', 'error')}")
            for line in r.text.splitlines():
                parts = line.split("|")
                if len(parts) != 5 or parts[2] not in PERIODIC or not parts[0].isdigit():
                    continue
                cik, name, d = parts[0], parts[1].strip(), parts[3]
                span = idx["names"].setdefault(cik, {}).setdefault(name, [d, d])
                span[0], span[1] = min(span[0], d), max(span[1], d)
            if key != cur_q:
                idx["quarters"].append(key)
    store.write(p, idx)
    return idx


def match_history(name: str, intervals: list, idx: dict) -> dict | None:
    """Best issuer whose filing-time name is acceptable() for `name` while it was filing during a
    membership interval; for a removed member, the issuer that stopped filing closest to the removal wins."""
    from datetime import date
    want = tokens(name)
    if not want:
        return None
    best = None
    for cik, names in idx["names"].items():
        for nm, (f0, f1) in names.items():
            if not want & tokens(nm):
                continue
            sc = acceptable(name, nm)
            if not sc:
                continue
            for s0, e0 in intervals:
                if f0 < (e0 or "9999") and f1 > (s0 or "2009-01-01"):
                    allf = [d for v in names.values() for d in v]
                    last = max(allf)
                    gap = abs((date.fromisoformat(last) - date.fromisoformat(e0)).days) if e0 else 0
                    cand = (-sc, gap, {"cik": int(cik), "entity": nm, "score": round(sc, 3),
                                       "check": f"filed as {nm!r} {f0}..{f1}; issuer last filed {last}"})
                    if best is None or cand[:2] < best[:2]:
                        best = cand
                    break
    return best[2] if best else None


def predecessors(cik: int, names: list[str], first_filed: str, idx: dict) -> list[dict]:
    """Earlier registrants of the same business: an issuer whose filing-time name is acceptable() for one of `names`
    and whose LAST periodic filing falls within a year before / four months after the successor's first filing
    (holding-company reorganisations, re-domiciles: Old Cigna -> Cigna Group, Walt Disney 2019, BlackRock 2024)."""
    from datetime import date, timedelta
    f = date.fromisoformat(first_filed)
    lo, hi = (f - timedelta(days=365)).isoformat(), (f + timedelta(days=120)).isoformat()
    out = []
    for c, nms in idx["names"].items():
        if int(c) == int(cik):
            continue
        last = max(d for v in nms.values() for d in v)
        if not (lo <= last <= hi):
            continue
        # either name may be the longer one here ("The Cigna Group" <- "CIGNA CORP"): the tight filing window is the guard
        best = max(((max(acceptable(n, nm), acceptable(nm, n)), nm) for nm in nms for n in names if n), default=(0, None))
        if best[0]:
            out.append({"cik": int(c), "entity": best[1], "score": round(best[0], 3), "last_filed": last})
    return sorted(out, key=lambda x: (-x["score"], x["last_filed"]))[:1]


def resolve(membership: dict, tickers: list[str] | None = None, session=None) -> dict:
    """{ticker: {cik, name, method, score, entity}} cached; unresolved tickers get cik None and a reason."""
    p = store.path("membership", "ciks.json.gz")
    cache = store.read(p) or {}
    cur = {c["ticker"]: c for c in membership.get("current", [])}
    idx = None
    for t in tickers or sorted(membership["intervals"]):
        if t in cache and cache[t].get("cik") and cache[t].get("method") != "edgar entity search":
            continue
        name = membership["names"].get(t)
        # a current member's CIK is trusted only for the interval that is still open; an older, closed interval of the
        # same ticker could be another issuer, so those are resolved by name as well
        open_now = any(e is None for _, e in membership["intervals"].get(t, []))
        if t in cur and cur[t].get("cik") and open_now:
            cache[t] = {"cik": cur[t]["cik"], "name": name, "method": "wikipedia current list", "score": 1.0}
            continue
        if not name:
            cache[t] = {"cik": None, "name": None, "method": None, "reason": "no company name in the changes table"}
            continue
        from . import sec
        ivs = membership["intervals"].get(t) or []
        m, method = None, None
        if any((e or "9999") > XBRL_START for _, e in ivs):
            idx = idx if idx is not None else name_index(session=session)
            m, method = match_history(name, ivs, idx), "edgar xbrl filing-time names"
        if not m:
            m, method = best_match(name, candidates(name, session), ivs, lambda c: sec.fetch(c, session=session)), "edgar entity search"
        cache[t] = ({"cik": m["cik"], "name": name, "entity": m["entity"], "method": method, "score": m["score"], "check": m.get("check")}
                    if m else {"cik": None, "name": name, "method": "xbrl names + entity search",
                               "reason": "no acceptably named issuer filing during membership"})
    store.write(p, cache)
    return cache


def link_predecessors(membership: dict, tickers: list[str], facts, session=None) -> dict:
    """Add `predecessors` to resolved tickers whose registrant began filing well after their membership (and XBRL)
    began; `facts(cik)` loads a slim Company Facts document. Cached with the CIK map."""
    from datetime import date, timedelta
    p = store.path("membership", "ciks.json.gz")
    cache = store.read(p) or {}
    idx = None
    for t in tickers:
        v = cache.get(t) or {}
        if not v.get("cik") or "predecessors" in v:
            continue
        d = facts(v["cik"])
        ivs = membership["intervals"].get(t) or []
        start = max(min((s0 or "2009-01-01") for s0, _ in ivs) if ivs else "2009-01-01", "2009-10-01")
        late = (date.fromisoformat(start) + timedelta(days=150)).isoformat()
        if d.get("status") != "ok" or not d.get("first_filed") or d["first_filed"] <= late:
            v["predecessors"] = []
            continue
        idx = idx if idx is not None else name_index(session=session)
        v["predecessors"] = predecessors(v["cik"], [v.get("name"), d.get("entity")], d["first_filed"], idx)
    store.write(p, cache)
    return cache
