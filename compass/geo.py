"""Geographic revenue exposure and exposure-weighted macro alignment.

Source: geographic segment revenue tagged in a company's annual report XBRL (10-K / 20-F / 40-F), on the
StatementGeographicalAxis (us-gaap / srt) or GeographicalAreasAxis (ifrs-full). Headquarters location is
never used as a substitute, and nothing is imputed: revenue that cannot be attributed to a covered
economy is reported as unattributed and lowers the coverage figure.

Exposure model (mirrored in docs/js/analysis.js; tests check both agree):
  share_r     reported revenue of segment r / total revenue (reconciled segments only)
  score_r     equal-weighted mean composite score of the covered economies mapped to r
              (a single country segment maps to that country; a region to its covered members)
  coverage    sum of share_r over segments with a score
  alignment   sum(share_r * score_r) / coverage            (50 = average of the 20 economies)
  contrib_r   share_r * (score_r - 50) / coverage            (sums to alignment - 50)
  stance      supportive >= 55, challenging <= 45, else neutral   (config.EXPOSURE)
  confidence  high: coverage >= 80% and broad/inferred regions <= 30% of revenue;
              medium: coverage >= 50%; otherwise low
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date
from itertools import combinations

from . import config

XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _ns(tag: str) -> str:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") else ""


# ------------------------------------------------------------------ XBRL instance parsing
def parse_instance(xml_bytes: bytes) -> dict:
    """Latest fiscal-year geographic revenue from an XBRL instance document."""
    root = ET.fromstring(xml_bytes)
    contexts = {}
    for c in root.iter(XBRLI + "context"):
        cid = c.get("id")
        period = c.find(XBRLI + "period")
        start, end = period.find(XBRLI + "startDate"), period.find(XBRLI + "endDate")
        if start is None or end is None:
            continue
        dims = [(m.get("dimension", ""), (m.text or "").strip()) for m in c.iter(XBRLDI + "explicitMember")]
        typed = list(c.iter(XBRLDI + "typedMember"))
        contexts[cid] = {"start": start.text.strip(), "end": end.text.strip(), "dims": dims, "typed": bool(typed)}

    doc_end = None
    for el in root:
        if _local(el.tag) == "DocumentPeriodEndDate" and el.text:
            doc_end = el.text.strip()
    axes = set(config.GEO["axes"])
    concepts = config.GEO["concepts"]
    totals, segs = {}, {}
    for el in root:
        name, cref = _local(el.tag), el.get("contextRef")
        if name not in concepts or cref not in contexts or el.text is None:
            continue
        ns = _ns(el.tag)
        if "us-gaap" not in ns and "ifrs" not in ns:
            continue
        ctx = contexts[cref]
        dur = (date.fromisoformat(ctx["end"]) - date.fromisoformat(ctx["start"])).days
        if not 350 <= dur <= 380:
            continue
        try:
            val = float(el.text.strip())
        except ValueError:
            continue
        key = (name, ctx["start"], ctx["end"])
        if not ctx["dims"] and not ctx["typed"]:
            totals.setdefault(key, val)
        elif len(ctx["dims"]) == 1 and not ctx["typed"] and ctx["dims"][0][0].split(":")[-1] in axes:
            segs.setdefault(key, {}).setdefault(ctx["dims"][0][1], val)

    if not segs:
        return {"status": "no_geographic_segments", "document_period_end": doc_end}
    # latest fiscal year, then the concept with the most geographic members
    latest_end = max(k[2] for k in segs)
    if doc_end and any(k[2] == doc_end for k in segs):
        latest_end = doc_end
    cands = [k for k in segs if k[2] == latest_end]
    key = max(cands, key=lambda k: (len(segs[k]), -concepts.index(k[0])))
    members = segs[key]
    total = totals.get(key)
    chosen, reconciled = reconcile(members, total)
    base = total if (total and reconciled) else sum(members[m] for m in chosen)
    out = {"status": "ok", "concept": key[0], "fy_start": key[1], "fy_end": key[2],
           "document_period_end": doc_end, "total_revenue": total, "reconciled": reconciled,
           "segments": [{"member": m, "value": members[m], "share": round(members[m] / base, 6) if base else None}
                        for m in sorted(chosen, key=lambda m: -members[m])],
           "unused_members": sorted(set(members) - set(chosen))}
    if not reconciled:
        out["note"] = ("geographic segments do not reconcile to total revenue; shares are of the segment sum"
                       if total else "no total revenue fact for the period; shares are of the segment sum")
    return out


def reconcile(members: dict[str, float], total: float | None) -> tuple[list[str], bool]:
    """Largest set of non-negative members whose sum matches total revenue within GEO['reconcile_tol'].

    Filers often tag both subtotals (e.g. Non-US) and their parts; picking a subset that adds up to the
    reported total avoids double counting. Falls back to ISO country members only, then to all members."""
    names = [m for m, v in members.items() if v is not None and v >= 0]
    if not total or total <= 0:
        return sorted(names), False
    tol = config.GEO["reconcile_tol"] * total
    names = sorted(names, key=lambda m: -members[m])[:16]
    for k in range(len(names), 0, -1):
        for combo in combinations(names, k):
            if abs(sum(members[m] for m in combo) - total) <= tol:
                return list(combo), True
    countries = [m for m in names if m.split(":")[0] == "country"]
    if countries and sum(members[m] for m in countries) <= total * (1 + config.GEO["reconcile_tol"]):
        return countries, False
    return names, False


# ------------------------------------------------------------------ member -> economies
def map_member(member: str) -> dict:
    """Map an XBRL geographic member to covered economies. Mapping types:
    country (ISO member), region (standard srt/us-gaap region), inferred (company-specific member
    matched by name), uncovered (an economy outside the 20), unmapped."""
    prefix, _, local = member.partition(":")
    if not local:
        prefix, local = "", member
    g = config.GEO
    if prefix == "country":
        iso3 = g["iso2"].get(local.upper())
        name = {c[0]: c[2] for c in config.COUNTRIES}.get(iso3, iso3)
        return ({"label": name, "countries": [iso3], "mapping": "country"} if iso3 else
                {"label": f"Other country ({local.upper()})", "countries": [], "mapping": "uncovered"})
    if prefix in ("srt", "us-gaap", "ifrs-full") and local in g["regions"]:
        label, cs = g["regions"][local]
        return {"label": label, "countries": list(cs), "mapping": "region"}
    key = re.sub(r"[^a-z]", "", local.lower().replace("member", ""))
    for kw, label, cs in g["keywords"]:
        if kw in key:
            return {"label": label, "countries": list(cs), "mapping": "inferred"}
    return {"label": local.replace("Member", ""), "countries": [], "mapping": "unmapped"}


# ------------------------------------------------------------------ exposure-weighted alignment
def exposure(filing: dict | None, country_scores: dict[str, float | None], cfg: dict | None = None) -> dict:
    cfg = {**config.EXPOSURE, **(cfg or {})}
    if not filing or filing.get("status") != "ok" or not filing.get("segments"):
        reason = "no annual report with geographic revenue segments" if not filing else \
            {"no_geographic_segments": "annual report has no geographic revenue segments in XBRL",
             "no_xbrl_instance": "no XBRL instance in the filing",
             "parse_failed": "filing could not be parsed"}.get(filing.get("status"), filing.get("status"))
        return {"status": "unavailable", "reason": reason}
    regions, cov, acc, broad = [], 0.0, 0.0, 0.0
    for s in filing["segments"]:
        m = map_member(s["member"])
        scores = [country_scores.get(c) for c in m["countries"]]
        scores = [x for x in scores if x is not None]
        score = sum(scores) / len(scores) if scores else None
        share = s.get("share") or 0.0
        if score is not None:
            cov += share
            acc += share * score
            if m["mapping"] in ("region", "inferred"):
                broad += share
        regions.append({"member": s["member"], "label": m["label"], "mapping": m["mapping"],
                        "countries": m["countries"], "share": round(share, 4),
                        "score": round(score, 2) if score is not None else None,
                        "countries_scored": len(scores)})
    if cov <= 0:
        return {"status": "unavailable", "reason": "no reported segment maps to a covered economy",
                "regions": regions, **_filing_ref(filing)}
    align = acc / cov
    for r in regions:
        r["contribution"] = round(r["share"] * (r["score"] - 50) / cov, 2) if r["score"] is not None else None
    stance = ("supportive" if align >= cfg["supportive"] else
              "challenging" if align <= cfg["challenging"] else "neutral")
    if cov >= cfg["high_coverage"] and broad <= cfg["max_broad_share_high"]:
        conf = "high"
    elif cov >= cfg["medium_coverage"]:
        conf = "medium"
    else:
        conf = "low"
    return {"status": "ok", "alignment": round(align, 2), "stance": stance, "coverage": round(cov, 4),
            "unattributed": round(max(0.0, 1 - cov), 4), "broad_share": round(broad, 4), "confidence": conf,
            "regions": regions, "reconciled": filing.get("reconciled"), **_filing_ref(filing)}


def _filing_ref(f: dict) -> dict:
    return {k: f.get(k) for k in ("accession", "form", "filed", "accepted", "period_end", "fy_end", "concept", "source")}


def filing_as_of(filings: list[dict], on: str) -> dict | None:
    """Latest filing published (filing date) on or before `on` (ISO date): no look-ahead."""
    ok = [f for f in filings or [] if f.get("filed") and f["filed"] <= on]
    return max(ok, key=lambda f: f["filed"]) if ok else None
