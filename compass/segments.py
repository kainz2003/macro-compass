"""Business segments (SEC XBRL) and sum-of-the-parts valuation.

PARSING: the same annual-report XBRL instance the geography pipeline already downloads (fetchers.fetch_geo_filings,
point-in-time by filing date) is parsed for single-dimension facts on the business-segment axis
(us-gaap StatementBusinessSegmentsAxis, ifrs-full SegmentsAxis) for the latest fiscal year: revenue (the
geography revenue concepts) and operating income (OperatingIncomeLoss). Segments are reconciled to consolidated
revenue (geo.reconcile, 1.5% tolerance); unreconciled sets are kept but flagged.
SOTP: each segment is valued with a peer multiple of the archetype its name maps to (keyword map; otherwise the
company's own archetype): EV/EBIT = peer EV/EBITDA x 1.2 when the segment reports operating income (assumption: D&A
~ 17% of EBITDA), else peer EV/revenue. Corporate costs and eliminations (consolidated operating income minus the sum
of segment operating income) are capitalised at the company's own multiple. Equity = sum - net debt - minorities.
An assumption-heavy cross-check, shown beside the consolidated valuation, never replacing it.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date

from . import geo

AXES = {"StatementBusinessSegmentsAxis", "SegmentsAxis"}
OPINC = ("OperatingIncomeLoss", "SegmentReportingInformationOperatingIncomeLoss", "ProfitLoss")
KEYWORDS = [(r"bank|lending|deposit|consumer banking|wealth|asset management|capital markets", "bank"),
            (r"insur|reinsur|underwrit|life|annuit|property and casualty", "insurer"),
            (r"cloud|software|internet|digital|services|platform|advertis|search", "software"),
            (r"semiconductor|chip|data center|compute", "semiconductors"),
            (r"oil|gas|upstream|exploration|downstream|refin|chemical", "energy_upstream"),
            (r"pharma|biopharma|medical|diagnostic|health|device", "pharma"),
            (r"real estate|propert|reit", "reit"), (r"utilit|electric|power|water", "utility"),
            (r"retail|stores|restaurant|consumer|beverage|food", "consumer"),
            (r"aerospace|defen[cs]e|industrial|machinery|automation|transport", "industrial")]


def _local(t):
    return t.split("}")[-1]


def parse_business(xml_bytes: bytes, revenue_concepts: list[str]) -> dict:
    root = ET.fromstring(xml_bytes)
    X, XD = "{http://www.xbrl.org/2003/instance}", "{http://xbrl.org/2006/xbrldi}"
    ctx = {}
    for c in root.iter(X + "context"):
        p = c.find(X + "period")
        s, e = p.find(X + "startDate"), p.find(X + "endDate")
        if s is None or e is None:
            continue
        dims = [(m.get("dimension", "").split(":")[-1], (m.text or "").strip()) for m in c.iter(XD + "explicitMember")]
        ctx[c.get("id")] = (s.text.strip(), e.text.strip(), dims, bool(list(c.iter(XD + "typedMember"))))
    rev, opi, tot_rev, tot_op = {}, {}, {}, {}
    for el in root:
        n, cref = _local(el.tag), el.get("contextRef")
        if cref not in ctx or el.text is None or (n not in revenue_concepts and n not in OPINC):
            continue
        s, e, dims, typed = ctx[cref]
        if not 350 <= (date.fromisoformat(e) - date.fromisoformat(s)).days <= 380:
            continue
        try:
            v = float(el.text.strip())
        except ValueError:
            continue
        if not dims and not typed:
            (tot_rev if n in revenue_concepts else tot_op).setdefault((n, e), v)
        elif len(dims) == 1 and not typed and dims[0][0] in AXES:
            (rev if n in revenue_concepts else opi).setdefault((n, e), {}).setdefault(dims[0][1], v)
    if not rev:
        return {"status": "no_business_segments"}
    end = max(k[1] for k in rev)
    key = max((k for k in rev if k[1] == end), key=lambda k: (len(rev[k]), -revenue_concepts.index(k[0])))
    members = rev[key]
    total = tot_rev.get(key)
    chosen, ok = geo.reconcile(members, total)
    op = next((opi[k] for k in opi if k[1] == end), {})
    op_total = next((v for k, v in tot_op.items() if k[1] == end and k[0] == "OperatingIncomeLoss"), None)
    segs = [{"member": m, "name": label(m), "revenue": members[m], "operating_income": op.get(m), "share": members[m] / (total if ok and total else sum(members[x] for x in chosen))}
            for m in sorted(chosen, key=lambda x: -members[x])]
    return {"status": "ok", "fy_end": end, "concept": key[0], "total_revenue": total, "reconciled": ok, "consolidated_operating_income": op_total, "segments": segs}


def label(member: str) -> str:
    m = member.split(":")[-1]
    m = re.sub(r"(Segment)?Member$", "", m)
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m).strip()


def archetype_for(name: str, default: str) -> str:
    n = name.lower()
    for rx, a in KEYWORDS:
        if re.search(rx, n):
            return a
    return default


def sotp(business: dict | None, own_arch: str, peers: dict, net_debt: float | None, minority: float | None, shares: float | None) -> dict:
    if not business or business.get("status") != "ok" or len(business.get("segments", [])) < 2:
        return {"status": "not_applicable", "reason": "fewer than two reported business segments"}
    if not shares or net_debt is None:
        return {"status": "not_applicable", "reason": "net debt or share count missing"}
    rows, ev = [], 0.0
    for s in business["segments"]:
        a = archetype_for(s["name"], own_arch)
        pm = peers.get(a) or peers.get(own_arch) or {}
        if s.get("operating_income") is not None and s["operating_income"] > 0 and pm.get("ev_ebitda"):
            mult, basis, v = pm["ev_ebitda"] * 1.2, "EV/EBIT (peer EV/EBITDA x 1.2)", s["operating_income"] * pm["ev_ebitda"] * 1.2
        elif pm.get("ev_rev"):
            mult, basis, v = pm["ev_rev"], "EV/revenue", s["revenue"] * pm["ev_rev"]
        else:
            rows.append({**s, "archetype": a, "value": None, "basis": "no peer multiple"})
            continue
        rows.append({**s, "archetype": a, "multiple": mult, "basis": basis, "value": v})
        ev += v
    seg_op = sum(s["operating_income"] for s in business["segments"] if s.get("operating_income") is not None)
    corp = None
    own = peers.get(own_arch) or {}
    if business.get("consolidated_operating_income") is not None and seg_op and own.get("ev_ebitda"):
        corp = (business["consolidated_operating_income"] - seg_op) * own["ev_ebitda"] * 1.2
        ev += corp
    valued = [r for r in rows if r["value"] is not None]
    if len(valued) < 2:
        return {"status": "not_applicable", "reason": "peer multiples missing for the segments", "segments": rows}
    eq = ev - net_debt - (minority or 0)
    return {"status": "ok", "segments": rows, "corporate_and_eliminations": corp, "enterprise_value": ev, "equity_value": eq, "value_per_share": eq / shares,
            "fy_end": business["fy_end"], "reconciled": business["reconciled"], "kind": "model output (assumption-heavy cross-check)", "method": __doc__.split("SOTP:")[1].strip()}
