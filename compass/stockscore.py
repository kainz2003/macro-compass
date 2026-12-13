"""Phase 6A: industry-aware stock scoring (model stock-v2, research status).

Pipeline per company
  1. Archetype   Yahoo industry -> archetype (config.ARCHETYPE_INDUSTRIES); unmapped industries fall back to the
                 sector default with low classification confidence.
  2. Lifecycle   specialist classes first (financial institution, REIT, commodity, regulated/infrastructure), then
                 rules on revenue growth, operating margin, free-cash-flow margin and earnings variability, with the
                 reason and a confidence level (inputs missing or close to a threshold lower it).
  3. Metrics     the archetype's metric set (config.ARCHETYPES), computed by metrics.compute from filings first.
  4. Peer score  robust z = direction x (x - median) / (1.4826 MAD), clipped at +-2.5, mapped 50 + 20 z (the
                 production mapping). Peers = narrowest level with >= min_peers usable values among: Yahoo industry,
                 archetype, sector, universe - but never broader than the metric's scope (bank capital ratios are only
                 compared with banks). If the narrow industry group has 3-4 members its z is blended in with weight
                 n / (n + 5). With no comparable peers the metric is scored on absolute terms only (lower confidence).
  5. Absolute    each metric's anchors map its raw value to 0..100 (e.g. ROE 0% -> 0, 18% -> 100). Factor score =
                 (1 - a) x mean peer score + a x mean absolute score, a per factor (config.STOCK_V2.abs_blend), so the
                 best company in a weak peer group is not scored as strong.
  6. Composite   archetype factor weights (quality, growth, momentum, valuation, balance sheet, industry operating);
                 factors without data are dropped and the rest re-weighted (same rule as production). Contributions =
                 weight share x (factor score - 50), so they sum to score - 50.
  7. Confidence  mean of factor-weight coverage, share of metrics from filings (verified/reported), peer adequacy and
                 classification confidence.
Weights are set from industry economics (reasons in config.ARCHETYPES), versioned in config.STOCK_V2, never fitted to
returns. The production stock score is untouched; this model is shown beside it.
"""
from __future__ import annotations

import math

import numpy as np

from . import config
from .metrics import CATALOG, INFORMATIONAL, UNAVAILABLE

FACTOR_LABEL = {"quality": "Quality", "growth": "Growth", "momentum": "Momentum", "valuation": "Valuation",
                "balance": "Balance sheet", "operating": "Industry operating"}
SPECIALIST = {"bank": "Financial institution", "insurer": "Financial institution", "financial_services": "Financial institution",
              "reit": "Real estate (REIT)", "mining": "Asset-heavy / commodity", "energy_upstream": "Asset-heavy / commodity",
              "utility": "Regulated / infrastructure", "energy_midstream": "Regulated / infrastructure"}
CYCLICAL_ARCHETYPES = {"semiconductors", "chemicals"}
CYCLICAL_INDUSTRIES = {"Auto Manufacturers", "Auto Parts", "Farm & Heavy Construction Machinery", "Specialty Industrial Machinery",
                       "Airlines", "Residential Construction", "Trucking", "Building Products & Equipment"}
SCOPE_LEVELS = {"archetype": 2, "sector": 3, "universe": 4}   # number of levels allowed: industry, archetype, sector, universe
LEVELS = ["industry", "archetype", "sector", "universe"]
USABLE = {"verified", "reported", "approximate", "unverified", "estimate"}
FROM_FILINGS = {"verified", "reported", "approximate"}


# ------------------------------------------------------------------ classification
_IND2ARCH = {ind: a for a, inds in config.ARCHETYPE_INDUSTRIES.items() for ind in inds}


def archetype(industry: str | None, sector: str | None) -> dict:
    if industry and industry.startswith("REIT"):
        return {"id": "reit", "confidence": "high", "reason": f"Yahoo industry '{industry}'"}
    if industry in _IND2ARCH:
        return {"id": _IND2ARCH[industry], "confidence": "high", "reason": f"Yahoo industry '{industry}'"}
    a = config.SECTOR_DEFAULT_ARCHETYPE.get(sector or "", "industrials")
    return {"id": a, "confidence": "low", "reason": f"industry '{industry or 'unknown'}' not mapped: sector default for {sector}"}


def lifecycle(arch: dict, industry: str | None, m: dict) -> dict:
    v = lambda k: (m.get(k) or {}).get("value") if (m.get(k) or {}).get("status") in USABLE else None  # noqa: E731
    a = arch["id"]
    if a in SPECIALIST:
        return {"label": SPECIALIST[a], "confidence": "high" if arch["confidence"] == "high" else "medium",
                "reason": f"{config.ARCHETYPES[a]['label']}: specialist classification (generic growth/maturity rules do not apply)."}
    g, om, fm, ev = v("rev_growth"), v("op_margin"), v("fcf_margin"), v("earnings_variability")
    have = sum(x is not None for x in (g, om, fm, ev))
    pct = lambda x: "n/a" if x is None else f"{x:+.0%}"  # noqa: E731
    facts = f"revenue growth {pct(g)}, operating margin {pct(om)}, FCF margin {pct(fm)}, earnings variability {'n/a' if ev is None else f'{ev:.2f}'}"
    near = False
    if g is not None and g >= 0.25 and (om is None or om < 0.05 or (fm is not None and fm < 0)):
        lab, why = "Early-stage / high-growth", "revenue growth >= 25% with thin or negative profitability"
        near = abs(g - 0.25) < 0.03
    elif g is not None and om is not None and g >= 0.12 and om >= 0.05:
        lab, why = "Growth", "revenue growth >= 12% and operating margin >= 5%"
        near = abs(g - 0.12) < 0.03 or abs(om - 0.05) < 0.02
    elif (a in CYCLICAL_ARCHETYPES or industry in CYCLICAL_INDUSTRIES) and (ev is None or ev >= 0.4):
        lab, why = "Cyclical", "cyclical industry" + ("" if ev is None else " with variable earnings (variability >= 0.4)")
        near = ev is not None and abs(ev - 0.4) < 0.1
    elif ev is not None and ev >= 0.6:
        lab, why = "Cyclical", "earnings variability >= 0.6"
        near = abs(ev - 0.6) < 0.1
    elif om is not None and om >= 0:
        lab, why = "Mature", "growth below 12% with positive operating margin"
        near = g is not None and abs(g - 0.12) < 0.03
    else:
        lab, why = "Mature", "no growth or profitability rule applies (losses or missing data)"
        have = min(have, 1)
    conf = "low" if have <= 1 or arch["confidence"] == "low" else ("medium" if near or have == 2 else "high")
    return {"label": lab, "confidence": conf, "reason": f"{why} ({facts})."}


# ------------------------------------------------------------------ normalisation
def robust_z(vals: np.ndarray, x: float, direction: int, clip: float) -> float:
    """Direction-adjusted robust z of x within vals (finite values define centre and scale; +/-inf ranks extreme)."""
    fin = vals[np.isfinite(vals)]
    if math.isinf(x):
        return float(np.clip(direction * np.sign(x) * clip, -clip, clip))
    if len(fin) == 0:
        return 0.0
    med = np.median(fin)
    scale = 1.4826 * np.median(np.abs(fin - med))
    if scale <= 0:
        scale = np.mean(np.abs(fin - med)) * 1.2533
    if scale <= 0:
        return 0.0
    return float(np.clip(direction * (x - med) / scale, -clip, clip))


def percentile(vals: np.ndarray, x: float, direction: int) -> float:
    """Share of peers the company beats (ties count half), 0..100, direction-adjusted."""
    v = vals * direction
    xv = x * direction
    return float(100 * ((v < xv).sum() + 0.5 * (v == xv).sum() - 0.5) / max(1, len(v) - 1)) if len(v) > 1 else 50.0


def absolute(mid: str, x: float) -> float | None:
    a = CATALOG[mid]["anchors"]
    if not a:
        return None
    poor, good = a
    if math.isinf(x):
        return 0.0 if (good - poor) * x < 0 else 100.0
    return float(np.clip(100 * (x - poor) / (good - poor), 0, 100))


def score_all(rows: list[dict], metric_map: dict[str, dict]) -> dict[str, dict]:
    """rows: [{ticker, sector, industry}], metric_map: {ticker: metrics.compute output}. Returns {ticker: v2 record}."""
    S = config.STOCK_V2
    info = {}
    for r in rows:
        arch = archetype(r.get("industry"), r.get("sector"))
        info[r["ticker"]] = {"row": r, "arch": arch, "metrics": metric_map.get(r["ticker"], {})}
    # usable value table: metric -> ticker -> value, only for companies whose archetype uses the metric
    use = {}
    for t, d in info.items():
        for mid in config.ARCHETYPES[d["arch"]["id"]]["metrics"]:
            m = d["metrics"].get(mid)
            if m and m.get("status") in USABLE and m.get("value") is not None:
                use.setdefault(mid, {})[t] = m["value"]

    def group(t, level):
        r, a = info[t]["row"], info[t]["arch"]["id"]
        return {"industry": r.get("industry") or f"?{t}", "archetype": a, "sector": r.get("sector"), "universe": "all"}[level]

    out = {}
    for t, d in info.items():
        a = d["arch"]["id"]
        spec = config.ARCHETYPES[a]
        mrows, fac = [], {f: {"rel": [], "abs": [], "ids": []} for f in S["factors"]}
        peer_quality = []
        for mid in spec["metrics"]:
            c = CATALOG[mid]
            m = d["metrics"].get(mid) or {"value": None, "status": "missing"}
            rec = {"id": mid, "label": c["label"], "factor": c["factor"], "unit": c["unit"], "value": m.get("value"), "status": m.get("status"),
                   "source": m.get("source"), "basis": m.get("basis"), "period_end": m.get("period_end"), "filed": m.get("filed"), "note": m.get("note")}
            x = m.get("value")
            if m.get("status") in USABLE and x is not None:
                pool = use.get(mid, {})
                allowed = LEVELS[:SCOPE_LEVELS[c["scope"]]]
                cnt = {lv: [u for u in pool if group(u, lv) == group(t, lv)] for lv in allowed}
                lvl = next((lv for lv in allowed if len(cnt[lv]) >= S["min_peers"]), None)
                if lvl:
                    vals = np.array([pool[u] for u in cnt[lvl]], float)
                    z = robust_z(vals, x, c["direction"], S["z_clip"])
                    n0 = len(cnt["industry"])
                    if lvl != "industry" and n0 >= S["min_narrow"]:
                        w = n0 / (n0 + S["shrink_k"])
                        z = w * robust_z(np.array([pool[u] for u in cnt["industry"]], float), x, c["direction"], S["z_clip"]) + (1 - w) * z
                        rec["shrinkage"] = f"industry group of {n0} blended at weight {w:.2f}"
                    rec.update(peer_level=lvl, peer_n=len(cnt[lvl]), peer_pct=round(percentile(vals, x, c["direction"]), 1),
                               peer_median=float(np.median(vals[np.isfinite(vals)])) if np.isfinite(vals).any() else None,
                               relative=round(50 + 20 * z, 2))
                    peer_quality.append({"industry": 1.0, "archetype": 1.0, "sector": 0.7, "universe": 0.6}[lvl])
                else:
                    rec["peer_level"] = None
                    rec["note"] = ((rec.get("note") or "") + "; " if rec.get("note") else "") + \
                        f"fewer than {S['min_peers']} comparable companies at {allowed[-1]} level: absolute score only"
                    peer_quality.append(0.3)
                ab = absolute(mid, x)
                if ab is not None:
                    rec["absolute"] = round(ab, 2)
                f = c["factor"]
                if f in fac:
                    if "relative" in rec:
                        fac[f]["rel"].append(rec["relative"])
                    if ab is not None:
                        fac[f]["abs"].append(ab)
                    fac[f]["ids"].append(mid)
            mrows.append(rec)
        for mid in INFORMATIONAL:
            m = d["metrics"].get(mid)
            if m and m.get("value") is not None:
                mrows.append({"id": mid, "label": CATALOG[mid]["label"], "factor": None, "unit": CATALOG[mid]["unit"], "value": m["value"],
                              "status": m.get("status"), "source": m.get("source"), "period_end": m.get("period_end"), "filed": m.get("filed"),
                              "note": "informational, not scored"})
        factors = {}
        for f, v in fac.items():
            wt = spec["weights"].get(f, 0)
            if not wt or not v["ids"]:
                continue
            alpha = S["abs_blend"][f]
            rel = float(np.mean(v["rel"])) if v["rel"] else None
            ab = float(np.mean(v["abs"])) if v["abs"] else None
            sc = (1 - alpha) * rel + alpha * ab if (rel is not None and ab is not None) else (rel if rel is not None else ab)
            if sc is None:                          # e.g. momentum with no comparable peers and no absolute anchor
                continue
            factors[f] = {"score": round(sc, 2), "relative": None if rel is None else round(rel, 2), "absolute": None if ab is None else round(ab, 2),
                          "weight": wt, "metrics": v["ids"], "basis": "peer + absolute" if (rel is not None and ab is not None) else
                          ("peer only" if rel is not None else "absolute only (no comparable peers)")}
        wsum = sum(v["weight"] for v in factors.values())
        total_w = sum(w for w in spec["weights"].values())
        if wsum > 0:
            score = sum(v["weight"] * v["score"] for v in factors.values()) / wsum
            contrib = {f: round(v["weight"] / wsum * (v["score"] - 50), 2) for f, v in factors.items()}
        else:
            score, contrib = None, {}
        life = lifecycle(d["arch"], d["row"].get("industry"), d["metrics"])
        scored = [r for r in mrows if r.get("factor") and r.get("status") in USABLE and r.get("value") is not None]
        filings_share = (sum(r["status"] in FROM_FILINGS or r["source"] == "prices" for r in scored) / len(scored)) if scored else 0.0
        cover = wsum / total_w if total_w else 0.0
        peer_adequacy = float(np.mean(peer_quality)) if peer_quality else 0.0
        cls = {"high": 1.0, "medium": 0.7, "low": 0.4}
        comps = {"factor_coverage": round(cover, 3), "from_filings": round(filings_share, 3), "peer_adequacy": round(peer_adequacy, 3),
                 "classification": cls[d["arch"]["confidence"]] * 0.5 + cls[life["confidence"]] * 0.5}
        conf = float(np.mean(list(comps.values())))
        peers = sorted(u for u in info if info[u]["row"].get("industry") == d["row"].get("industry") and u != t) or \
            sorted(u for u in info if info[u]["arch"]["id"] == a and u != t)
        out[t] = {"score": None if score is None else round(score, 2), "archetype": a, "archetype_label": spec["label"],
                  "archetype_reason": d["arch"]["reason"], "archetype_confidence": d["arch"]["confidence"], "weights_rationale": spec["why"],
                  "peer_group": d["row"].get("industry") or spec["label"], "peers": peers[:12], "lifecycle": life,
                  "factors": factors, "contributions": contrib, "metrics": mrows, "coverage": round(cover, 3),
                  "confidence": {"score": round(conf, 3), "label": "high" if conf >= 0.75 else "medium" if conf >= 0.5 else "low", "components": comps},
                  "unavailable_metrics": UNAVAILABLE.get(a, [])}
        out[t]["why"] = explain(out[t])
    ranked = sorted((t for t in out if out[t]["score"] is not None), key=lambda t: -out[t]["score"])
    for i, t in enumerate(ranked):
        out[t]["rank"] = i + 1
        out[t]["universe_pct"] = round(100 * (len(ranked) - 1 - i) / max(1, len(ranked) - 1), 1)
    return out


def _fmt(rec):
    v, u = rec.get("value"), rec.get("unit")
    if v is None:
        return "n/a"
    if isinstance(v, float) and math.isinf(v):
        return "n.m. (negative EBITDA)"
    if u in ("ratio", "return"):
        return f"{v * 100:.1f}%"
    if u == "x":
        return f"{v:.1f}x"
    if u == "years":
        return f"{v:.1f} years"
    return f"{v:.3g}"


def explain(r: dict) -> str:
    if r["score"] is None:
        return "Not scored: no usable metric for this archetype."
    con = r["contributions"]
    best = max(con, key=con.get)
    worst = min(con, key=con.get)

    def detail(f, top=True):
        ms = [m for m in r["metrics"] if m.get("factor") == f and (m.get("relative") is not None or m.get("absolute") is not None)]
        if not ms:
            return ""
        k = (lambda m: m.get("relative") if m.get("relative") is not None else m.get("absolute"))
        m = max(ms, key=k) if top else min(ms, key=k)
        pct = f", {m['peer_pct']:.0f}th percentile of {m['peer_n']} {m['peer_level']} peers" if m.get("peer_pct") is not None else ", absolute basis"
        lab = m["label"] if m["label"][:4].isupper() else m["label"][0].lower() + m["label"][1:]
        return f" ({lab} {_fmt(m)}{pct})"
    s = f"{r['score']:.0f}/100 as a {r['archetype_label'].lower()} ({r['lifecycle']['label'].lower()}). "
    s += f"Strongest: {FACTOR_LABEL[best].lower()} {r['factors'][best]['score']:.0f}{detail(best)}"
    if worst != best:
        s += f"; weakest: {FACTOR_LABEL[worst].lower()} {r['factors'][worst]['score']:.0f}{detail(worst, False)}"
    s += f". Confidence {r['confidence']['label']}"
    flags = []
    if r["coverage"] < 0.8:
        flags.append(f"only {r['coverage']:.0%} of factor weight has data")
    if r["confidence"]["components"]["from_filings"] < 0.7:
        flags.append("several metrics come from unverified provider data")
    if r["confidence"]["components"]["peer_adequacy"] < 0.8:
        flags.append("small peer groups for some metrics")
    return s + (": " + "; ".join(flags) if flags else "") + "."


def model_info() -> dict:
    from .metrics import catalog_doc
    S = config.STOCK_V2
    return {"id": "stock-v2", "version": S["version"], "effective": S["effective"], "status": S["status"],
            "method": __doc__.split("Pipeline per company")[1].split("Weights are set")[0].strip(),
            "settings": {k: S[k] for k in ("min_peers", "shrink_k", "min_narrow", "z_clip", "abs_blend")},
            "archetypes": {k: {"label": v["label"], "weights": v["weights"], "metrics": v["metrics"], "why": v["why"]} for k, v in config.ARCHETYPES.items()},
            "metrics": catalog_doc(), "unavailable": UNAVAILABLE,
            "note": "Research model shown beside the production stock score. It does not change recommendations, portfolios or backtests."}


# ------------------------------------------------------------------ entry points
def data_state(fin: dict | None, provider: dict | None, today: str) -> dict:
    """current / stale / archived_annual / provider_fallback / missing, with the reason."""
    from datetime import date
    if (fin or {}).get("status") == "ok":
        ends = [v.get("end") for v in (fin.get("ttm") or {}).values() if v.get("end")]
        last = max(ends) if ends else None
        if fin.get("source") == "archive":
            return {"state": "archived_annual", "latest_period": last, "reason": "today's SEC download failed: archived fiscal-year filings used"}
        age = (date.fromisoformat(today) - date.fromisoformat(last)).days if last else None
        if age is not None and age > config.VERIFICATION["sec_max_age_days"]:
            return {"state": "stale", "latest_period": last, "reason": f"latest SEC period ended {age} days ago"}
        return {"state": "current", "latest_period": last, "reason": "SEC filings (TTM)"}
    if provider and any(v is not None for v in provider.values()):
        return {"state": "provider_fallback", "latest_period": None,
                "reason": (fin or {}).get("reason") or "no SEC us-gaap facts (e.g. IFRS filer): unverified provider data, lower confidence"}
    return {"state": "missing", "latest_period": None, "reason": "no SEC or provider fundamentals"}


def apply_caps(v: dict, verification_status: str | None) -> bool:
    """never high confidence on anomalous or materially incomplete financial data (audit, Dec 2026: 41 anomalous
    companies were labelled high): anomalous verification caps at low; factor coverage below 60% caps at medium"""
    comps = v["confidence"]["components"]
    caps = []
    if verification_status == "anomalous":
        comps["verification"] = 0.3
        caps.append(("low", "financial data failed verification (anomalous): confidence capped at low"))
    if comps.get("factor_coverage", 1) < 0.6:
        caps.append(("medium", "fewer than 60% of factor weights have usable inputs: confidence capped at medium"))
    if not caps:
        return False
    order = {"low": 0, "medium": 1, "high": 2}
    c = float(np.mean(list(comps.values())))
    lab = "high" if c >= 0.75 else "medium" if c >= 0.5 else "low"
    for cap, _ in caps:
        lab = min(lab, cap, key=order.get)
    v["confidence"].update(score=round(c, 3), label=lab, caps=[w for _, w in caps])
    return True


def build_live(rows: list[dict], fund_raw: dict, fund_scored: dict, sec_results: dict | None, vreports: dict,
               mom: dict[str, dict], histories: dict | None = None, today: str | None = None, inputs_out: dict | None = None) -> dict:
    """Live scores. fund_scored = Phase 2 screened provider values (anomalous already removed); histories = archived
    dated SEC history merged with today's download (so restated and original values are both known). When today's
    download failed but an archive exists, the archive is used (fiscal-year basis) and labelled."""
    from datetime import date
    from . import financials as fm
    from . import metrics as mt
    today = today or date.today().isoformat()
    mm, Is, states = {}, {}, {}
    for r in rows:
        t = r["ticker"]
        fin = dict(((sec_results or {}).get(t) or {}).get("financials") or {})
        h = (histories or {}).get(t)
        if fin.get("status") == "ok" and h:
            fin["history"] = h
        elif fin.get("status") != "ok" and h:
            fin = fm.from_history(h, today)
        I = mt.inputs_live(fund_scored.get(t) or {}, fund_raw.get(t) or {}, fin, vreports.get(t), mom.get(t) or {})
        mm[t], Is[t] = mt.compute(I), I
        states[t] = data_state(fin, fund_scored.get(t), today)
    if inputs_out is not None:
        inputs_out.update(Is)
    res = score_all(rows, mm)
    for t, v in res.items():
        v["data_state"] = states[t]
        if states[t]["state"] in ("provider_fallback", "archived_annual", "stale"):
            v["confidence"]["components"]["data_state"] = {"provider_fallback": 0.4, "archived_annual": 0.7, "stale": 0.7}[states[t]["state"]]
            c = float(np.mean(list(v["confidence"]["components"].values())))
            v["confidence"].update(score=round(c, 3), label="high" if c >= 0.75 else "medium" if c >= 0.5 else "low")
            v["why"] = explain(v)                       # keep the explanation consistent with the adjusted confidence
        # never high confidence on anomalous or materially incomplete financial data (audit, Dec 2026: 41 anomalous
        # companies were labelled high): anomalous verification caps at low, factor coverage below 60% caps at medium
        if apply_caps(v, ((vreports or {}).get(t) or {}).get("status")):
            v["why"] = explain(v)
        v["experimental"] = mt.experimental(Is[t], v["archetype"], today)
    return res


def build_pit(rows: list[dict], histories: dict, prices: dict[str, float], mom: dict[str, dict], asof: str,
              splits: dict | None = None) -> dict:
    """Historical scores on `asof`: only SEC values filed before that date, price-based momentum to that date, market
    cap from split-adjusted close x point-in-time shares outstanding. Provider fields and analyst estimates are flagged
    not_point_in_time and excluded. `prices` = split-adjusted (not dividend-adjusted) closes on `asof`."""
    from . import metrics as mt
    mm, Is = {}, {}
    for r in rows:
        t = r["ticker"]
        Is[t] = mt.inputs_pit(histories.get(t) or {}, asof, prices.get(t), mom.get(t) or {}, (splits or {}).get(t))
        mm[t] = mt.compute(Is[t])
    res = score_all(rows, mm)
    for t, v in res.items():
        v["as_of"] = asof
        v["point_in_time"] = True
        v["experimental"] = mt.experimental(Is[t], v["archetype"], asof)
    return res
