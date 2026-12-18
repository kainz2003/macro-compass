"""SEC Company Facts for research: incremental download, slim filing-dated storage and point-in-time views.

STORAGE  one gzip file per CIK: entity name, SIC, and for every item in financials.ITEMS the rows of each candidate
         tag as [start, end, value, filed, form] (start None for balance-sheet instants). Every version is kept,
         including later restatements, so any past state can be rebuilt.
POINT IN TIME  pit(doc, asof) uses only rows filed STRICTLY BEFORE `asof` (Company Facts has the filing date but no
         acceptance time: a filing is usable from the next day). Flows are TTM via verify.ttm_flow on those rows
         (fiscal year + current YTD - prior-year YTD), so quarterly information enters as soon as the 10-Q is filed;
         instants are the latest period end known. Higher-priority tags win unless another tag, or all tags merged (companies
         switch tags, e.g. at ASC 606), reaches a more recent period; the tag(s) used are recorded.
LIMITS   XBRL starts in 2009 (large accelerated filers) and 2011 (all filers): earlier periods are absent, not zero.
         Companies that stopped filing before XBRL (e.g. Lehman Brothers, 2008) have no Company Facts at all.
         Duplicate dimensional facts are not in Company Facts (it holds undimensioned values only).
"""
from __future__ import annotations

import logging
import time

from . import store
from .ciks import sec_headers
from ..financials import ITEMS, MONEY, _rows
from ..verify import FORMS, _num, ttm_flow

log = logging.getLogger("compass")
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
# research-only additions to financials.ITEMS tag lists (production verify.TAGS is untouched): pre-2018 filers often
# tag product / service sales separately, and banks report interest and dividend income as their top line. Appended
# AFTER the production tags, so they are used only where those are absent or older.
EXTRA_TAGS = {"revenue": ["SalesRevenueGoodsNet", "SalesRevenueServicesNet", "InterestAndDividendIncomeOperating"]}
SLIM_VERSION = 2
REFRESH_DAYS = 30


def slim(doc: dict) -> dict:
    facts = doc.get("facts", {}) or {}
    gaap, dei = facts.get("us-gaap") or {}, facts.get("dei") or {}
    cur = _rows(gaap.get("Revenues") or gaap.get("Assets") or {}, MONEY, None)[0] or "USD"
    items = {}
    for item, (kind, ucls, tags) in ITEMS.items():
        tags = list(tags) + [t for t in EXTRA_TAGS.get(item, []) if t not in tags]
        per_tag = []
        for tag in tags:
            src, name = (dei, tag[4:]) if tag.startswith("dei:") else (gaap, tag)
            if name not in src:
                continue
            unit, rows = _rows(src[name], ucls, cur)
            keep = [[r.get("start") if kind == "flow" else None, r["end"], float(r["val"]), r["filed"], r.get("form")]
                    for r in rows if r.get("end") and r.get("filed") and r.get("form") in FORMS and _num(r.get("val")) is not None
                    and (bool(r.get("start")) == (kind == "flow"))]
            if keep:
                per_tag.append({"tag": tag, "unit": unit, "rows": keep})
        if per_tag:
            items[item] = {"kind": kind, "tags": per_tag}
    filed = [r[3] for v in items.values() for t in v["tags"] for r in t["rows"]]
    return {"cik": doc.get("cik"), "entity": doc.get("entityName"), "currency": cur, "slim_version": SLIM_VERSION,
            "ifrs": "ifrs-full" in facts and not gaap, "first_filed": min(filed, default=None),
            "last_filed": max(filed, default=None), "items": items}


def fetch(cik: int, force: bool = False, session=None) -> dict:
    """Slim document for a CIK from cache or SEC; {'status': 'not_found'} when SEC has no Company Facts (pre-XBRL)."""
    import requests
    from .. import config
    p = store.path("sec", f"{int(cik):010d}.json.gz")
    if not force and store.fresh(p, REFRESH_DAYS):
        d = store.read(p)
        if d.get("status") == "not_found" or d.get("slim_version") == SLIM_VERSION:
            return d
    r = None
    for i in range(3):
        try:
            r = (session or requests).get(FACTS_URL.format(cik=int(cik)), headers=sec_headers(), timeout=60)
        except requests.RequestException as e:
            log.warning("SEC facts %s attempt %s: %s", cik, i + 1, e)
            r = None
        time.sleep(config.SEC["pause"])
        if r is not None and r.status_code in (200, 404):
            break
        time.sleep(2 * (i + 1))
    if r is None or r.status_code not in (200, 404):
        raise RuntimeError(f"SEC Company Facts unavailable for CIK {cik}: HTTP {getattr(r, 'status_code', 'error')}")
    out = {"cik": int(cik), "status": "not_found"} if r.status_code == 404 else dict(slim(r.json()), status="ok")
    store.write(p, out)
    return out


def _dicts(rows):
    return [{"start": s, "end": e, "val": v, "filed": f, "form": fm} for s, e, v, f, fm in rows]


def pit(doc: dict, asof: str, items: list[str] | None = None) -> dict:
    """{item: {value, start, end, filed, tag, method}} as an investor could know it on `asof`."""
    out = {}
    for item, v in (doc.get("items") or {}).items():
        if items and item not in items:
            continue
        best = None
        merged = [r for t in v["tags"] for r in t["rows"] if r[3] < asof]
        cands = [(t["tag"], t["unit"], [r for r in t["rows"] if r[3] < asof]) for t in v["tags"]]   # priority order
        if len(v["tags"]) > 1:
            cands.append(("+".join(t["tag"] for t in v["tags"]), v["tags"][0]["unit"], merged))      # tag switch (e.g. ASC 606)
        for tag, unit, rows in cands:
            if not rows:
                continue
            if v["kind"] == "flow":
                x = ttm_flow(_dicts(rows))
                if not x:
                    continue
                rec = {"value": x["value"], "start": x["start"], "end": x["end"], "filed": x["filed"], "method": x["method"]}
            else:
                end = max(r[1] for r in rows)
                r = max((r for r in rows if r[1] == end), key=lambda r: r[3])   # latest version filed before asof
                rec = {"value": r[2], "end": r[1], "filed": r[3], "method": "latest period end"}
            if best is None or rec["end"] > best["end"]:          # a later tag/merge wins only with a more recent period
                best = dict(rec, tag=tag, unit=unit)
        if best:
            out[item] = best
    return out


def pit_chain(docs: list[dict], asof: str, items: list[str] | None = None) -> dict:
    """Point in time across a predecessor -> successor chain (an issuer that re-registered under a new CIK, e.g. a
    holding-company reorganisation): per item, the record with the most recent period known on `asof`."""
    out = {}
    for d in docs:
        if d and d.get("status") == "ok":
            for k, v in pit(d, asof, items).items():
                if k not in out or v["end"] > out[k]["end"]:
                    out[k] = dict(v, cik=d.get("cik"))
    return out


def pit_history(doc: dict, item: str, dates: list[str]) -> list[dict | None]:
    """The same item's point-in-time value on each date (None where nothing had been filed yet)."""
    return [pit(doc, d, [item]).get(item) for d in dates]
