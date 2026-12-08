"""Explainable country analysis, built only from the scored data.

For each economy: factor contributions to the composite, indicator-level direction of change, change
versus the previous archived snapshot, industry and asset-class implications of its regime, and
coverage/confidence. Where an input is missing the direction is reported as unknown, never guessed.

Contribution of factor k (score points):  w_k * (s_k - 50) / sum(w over available factors)
These sum to (composite - 50) up to rounding and clipping, matching the stock-profile explanation.
"""
from __future__ import annotations

from . import config

FACTOR_LABEL = {"growth": "Growth", "inflation": "Inflation", "labor": "Labour", "lead": "Leading indicators",
                "market": "Equity market"}
THRESH = {"gdp": 0.2, "cpi": 0.1, "unemp": 0.1, "cli": 0.05}


def _num(x):
    return x if isinstance(x, (int, float)) and x == x else None


def _dir(delta, thresh, higher_is_better=True):
    if delta is None:
        return None
    if abs(delta) <= thresh:
        return "stable"
    return "improving" if (delta > 0) == higher_is_better else "deteriorating"


def contributions(c: dict) -> list[dict]:
    w = config.COUNTRY_WEIGHTS
    avail = {k: _num(c.get(f"s_{k}")) for k in w}
    wsum = sum(w[k] for k, v in avail.items() if v is not None)
    out = []
    for k, v in avail.items():
        pts = round(w[k] * (v - 50) / wsum, 2) if (v is not None and wsum) else None
        out.append({"factor": k, "label": FACTOR_LABEL[k], "weight": w[k], "score": round(v, 1) if v is not None else None,
                    "points": pts})
    return sorted(out, key=lambda r: (r["points"] is None, -(r["points"] or 0)))


def indicators(c: dict, iso: str, year: int) -> list[dict]:
    g = lambda k: _num(c.get(k))  # noqa: E731
    tgt = config.INFLATION_TARGET.get(iso)
    rows = []

    def add(name, value, unit, change, basis, direction, source):
        rows.append({"indicator": name, "value": None if value is None else round(value, 3), "unit": unit,
                     "change": None if change is None else round(change, 3), "change_basis": basis,
                     "direction": direction, "source": source})

    gc, gn, gt = g("gdp_cur"), g("gdp_next"), g("gdp_trend")
    acc = gn - gc if (gn is not None and gc is not None) else None
    add(f"Real GDP growth {year + 1}F", gn, "%", acc, f"vs {year} estimate", _dir(acc, THRESH["gdp"]), "IMF WEO")
    gap = gn - gt if (gn is not None and gt is not None) else None
    add("Growth vs own 10-year trend", gap, "pp", None, None,
        None if gap is None else ("above trend" if gap > THRESH["gdp"] else "below trend" if gap < -THRESH["gdp"] else "at trend"),
        "IMF WEO")
    cc, cn = g("cpi_cur"), g("cpi_next")
    dev = None
    if cc is not None and cn is not None and tgt is not None:
        dev = abs(cc - tgt) - abs(cn - tgt)          # positive = moving towards target
    add(f"CPI inflation {year + 1}F (target {tgt})", cn, "%", None if cn is None or cc is None else cn - cc,
        f"vs {year} estimate", _dir(dev, THRESH["cpi"]), "IMF WEO")
    uc, un = g("unemp_cur"), g("unemp_next")
    du = un - uc if (un is not None and uc is not None) else None
    add(f"Unemployment {year + 1}F", un, "%", du, f"vs {year} estimate", _dir(du, THRESH["unemp"], higher_is_better=False), "IMF WEO")
    cli, c3 = g("cli"), g("cli_3m")
    add(f"OECD leading indicator ({c.get('cli_asof') or 'n/a'})", cli, "index", c3, "3-month change",
        _dir(c3, THRESH["cli"]), "OECD CLI")
    tr, m12 = g("etf_trend"), g("etf_12_1")
    add(f"{c.get('etf')} vs 200-day average", tr, "ratio-1", m12, "12-1m return",
        None if tr is None else ("improving" if tr > 0 else "deteriorating"), "Yahoo Finance")
    return rows


def vs_previous(c: dict, prev: dict | None, prev_date: str | None) -> dict:
    if not prev:
        return {"available": False, "note": "no earlier archived snapshot to compare with"}
    d = lambda k: (round(c[k] - prev[k], 2) if _num(c.get(k)) is not None and _num(prev.get(k)) is not None else None)  # noqa: E731
    return {"available": True, "date": prev_date, "score": d("score"), "rank": d("rank"),
            "phase_from": prev.get("phase"), "phase_to": c.get("phase"), "phase_changed": prev.get("phase") != c.get("phase"),
            "factors": {k: d(f"s_{k}") for k in config.COUNTRY_WEIGHTS}}


def implications(c: dict) -> dict:
    tilts = c.get("tilts") or {}
    idir = int(c.get("infl_dir") or 0)
    inds = []
    for name, etf, sec, beta in config.INDUSTRIES:
        fit = tilts.get(sec, 0) + 0.5 * beta * idir
        inds.append({"etf": etf, "name": name, "sector": sec, "fit": round(fit, 2)})
    inds.sort(key=lambda r: (-r["fit"], r["etf"]))
    ac = config.ASSET_CLASS_BY_QUADRANT.get(c.get("quadrant") or "")
    return {"sectors_favoured": [k for k, v in sorted(tilts.items(), key=lambda kv: -kv[1]) if v > 0.5],
            "sectors_avoid": [k for k, v in sorted(tilts.items(), key=lambda kv: kv[1]) if v < -0.5],
            "industries_best": inds[:4], "industries_worst": inds[-4:][::-1],
            "asset_classes": ac, "basis": "phase and inflation-direction tilts; asset classes from the quadrant framework"}


def explain_country(c: dict, iso: str, year: int, prev: dict | None = None, prev_date: str | None = None) -> dict:
    con = contributions(c)
    ind = indicators(c, iso, year)
    missing_f = [r["label"] for r in con if r["points"] is None]
    missing_i = [r["indicator"] for r in ind if r["value"] is None]
    cov = _num(c.get("coverage")) or 0
    conf = "high" if cov >= 0.9 and len(missing_i) <= 1 else "medium" if cov >= 0.6 else "low"
    pos = [r for r in con if (r["points"] or 0) > 0]
    neg = [r for r in con if (r["points"] or 0) < 0]
    up = [r["indicator"] for r in ind if r["direction"] == "improving"]
    dn = [r["indicator"] for r in ind if r["direction"] == "deteriorating"]
    parts = [f"Composite {c.get('score', 0):.0f} (#{int(c['rank'])})" if _num(c.get("score")) is not None else "No composite score"]
    if pos:
        parts.append(f"largest support: {pos[0]['label'].lower()} ({pos[0]['points']:+.1f} pts)")
    if neg:
        parts.append(f"largest drag: {neg[-1]['label'].lower()} ({neg[-1]['points']:+.1f} pts)")
    summary = "; ".join(parts) + "."
    if up or dn:
        summary += f" Improving: {len(up)} indicator{'s' if len(up) != 1 else ''}; deteriorating: {len(dn)}."
    if missing_f:
        summary += f" Not scored: {', '.join(missing_f)} (no data)."
    return {"summary": summary, "contributions": con, "indicators": ind, "improving": up, "deteriorating": dn,
            "vs_previous": vs_previous(c, prev, prev_date), "implications": implications(c),
            "coverage": round(cov, 3), "confidence": conf, "missing_factors": missing_f, "missing_indicators": missing_i}
