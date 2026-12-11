"""Investment thesis, invalidation conditions and research memory (model output, rule-based and auditable).

build()   composes a thesis for one company from the shared intelligence layer: the valuation (scenario values,
          market-implied expectations, expected returns, confidence), the quality assessment and the macro scenario
          sector directions (docs/scenarios.json). Every point names the data it rests on. Invalidation conditions are
          measurable (metric, comparison, threshold) so they can be re-checked automatically on every run.
remember() research memory: docs/history/research_memory.json keeps one snapshot per company per change. On each run
          the new thesis is compared with the last snapshot: what changed (stance, value, quality, implied growth) and
          which prior invalidation conditions are now met. Nothing is overwritten; snapshots are appended.
The paper-trading decision engine reads the same theses (compass/trading/decision.py), so research and simulated
decisions never disagree about the facts.
"""
from __future__ import annotations

import json
from pathlib import Path

from .history import read_json, write_json_atomic

KIND = "model output (rule-based from valuation, quality and scenario data; not investment advice)"


def _sector_macro(sector: str | None, scenarios: list[dict]) -> list[str]:
    out = []
    for s in scenarios:
        d = (s.get("sectors") or {}).get(sector)
        if d and abs(d) >= 2:
            out.append(f"{'benefits strongly' if d > 0 else 'hurt strongly'} in the '{s['label']}' scenario ({s.get('mechanism', '')})")
    return out


def context(docs: Path) -> dict:
    """shared intelligence the theses draw on: sector expected returns and fundamentals, company news, earnings dates"""
    eq = read_json(Path(docs) / "equity_forecasts.json", None) or {}
    news = read_json(Path(docs) / "news.json", None) or {}
    cal = read_json(Path(docs) / "market/earnings_calendar.json", None) or {}
    by_co = {}
    for n in news.get("items", []):
        for c in n.get("companies", []):
            by_co.setdefault(c, []).append(n)
    return {"sectors": (eq.get("sectors") or {}).get("assets", {}), "sector_model_used": ((eq.get("sectors") or {}).get("backtest") or {}).get("model_used"),
            "news": by_co, "earnings": {r["symbol"]: r["date"] for r in cal.get("items", []) if r.get("symbol") and r.get("date")}}


def enrich(th: dict, t: str, V: dict, Q: dict, sector: str | None, scenarios: list[dict], ctx: dict | None) -> dict:
    """evidence, counterarguments, catalysts, risks, scenario analysis and a confidence assessment (all rule-based)"""
    ctx = ctx or {}
    sup, con, cat, risk = [], [], [], []
    er, mi, sc = V.get("expected_returns") or {}, V.get("market_implied") or {}, V.get("scenarios") or {}
    dims = {k: v for k, v in (Q.get("dimensions") or {}).items() if v is not None}
    if er.get("base") is not None:
        (sup if er["base"] > 0.08 else con).append(f"base-case expected return {er['base']:.1%} a year (valuation model)")
    if er.get("bear") is not None and er["bear"] < -0.05:
        con.append(f"bear case implies {er['bear']:.1%} a year: meaningful downside if the pessimistic assumptions hold")
    if mi.get("implied") is not None and mi.get("model") is not None:
        gap = mi["implied"] - mi["model"]
        (con if gap > 0.03 else sup if gap < -0.03 else sup).append(f"the price implies {mi['driver']} of {mi['implied']:.1%} vs {mi['model']:.1%} modelled"
                                                                   + (" (market already expects more)" if gap > 0.03 else " (low expectations embedded)" if gap < -0.03 else ""))
    for k, v in dims.items():
        if v >= 0.75:
            sup.append(f"strong {k} ({v:.2f}, SEC data)")
        elif v <= 0.35:
            con.append(f"weak {k} ({v:.2f}, SEC data)")
            risk.append(f"{k} is a measured weakness")
    sv = (ctx.get("sectors") or {}).get(sector) or {}
    if sv.get("expected_12m") is not None:
        txt = f"sector {sector} expected 12-month return {sv['expected_12m']:.1%} ({'validated model' if ctx.get('sector_model_used') else 'historical baseline'})"
        (sup if sv["expected_12m"] > 0.07 else con).append(txt)
    fu = sv.get("fundamentals") or {}
    if fu.get("eps_revision_30d") is not None:
        (sup if fu["eps_revision_30d"] > 0 else con).append(f"sector EPS revisions {fu['eps_revision_30d']:+.1%} in 30 days (consensus, Yahoo)")
    for s_ in scenarios:
        d = (s_.get("sectors") or {}).get(sector)
        if d is not None and d <= -2:
            risk.append(f"{s_['label']}: sector hit hard ({s_.get('mechanism', '')})")
    nx = (ctx.get("earnings") or {}).get(t)
    if nx:
        cat.append(f"next earnings report {nx[:10]} (Yahoo calendar)")
    for n in (ctx.get("news") or {}).get(t, [])[:5]:
        if n.get("importance", 1) >= 2:
            (cat if (n.get("impact") or {}).get("direction") != "negative" else risk).append(f"news {(n.get('published') or '')[:10]}: {n['title'][:120]}")
    if V.get("price") and sc.get("bull") and V["price"] > sc.get("base", 0):
        con.append("price already above the base-case value")
    scen = [{"case": k, "value": sc.get(k), "annual_return": er.get(k)} for k in ("bear", "base", "bull") if sc.get(k) is not None]
    conf_pts = {"high": 2, "medium": 1, "low": 0}.get((V.get("confidence") or {}).get("label"), 0) + {"high": 2, "moderate": 1, "low": 0}.get(Q.get("label"), 0) \
        + (1 if len(sup) > len(con) else 0) - (1 if len(con) >= len(sup) + 2 else 0)
    conf = "high" if conf_pts >= 4 else "medium" if conf_pts >= 2 else "low"
    change = []
    if V.get("price") and sc.get("base") and er.get("horizon_years"):
        hz = er["horizon_years"]
        p_hurdle = sc["base"] / (1.04 ** hz)                                  # price at which the base return falls to 4% a year
        p_attr = sc["base"] / (1.12 ** hz)
        change.append(f"a price above ${p_hurdle:,.2f} would cut the base-case return below 4% a year (model)")
        if V["price"] > p_attr:
            change.append(f"a price below ${p_attr:,.2f} would lift the base-case return above 12% a year (model)")
    change += [f"evidence that {x}" for x in [c.get("text") for c in th.get("invalidation", [])] if x][:4]
    sens = [f"{s_['label']}: sector direction {'+' if s_['sectors'].get(sector, 0) > 0 else '−'}{abs(s_['sectors'].get(sector, 0))}" for s_ in scenarios if (s_.get("sectors") or {}).get(sector)]
    sup, con, cat, risk = sup[:8], con[:8], cat[:5], risk[:6]                    # bounded: memory stores every material change
    th.update(supporting_evidence=sup, counterarguments=con or ["no measured counterargument; qualitative risks are not assessed"], catalysts=cat, risks=risk,
              scenario_analysis=scen, confidence_assessment={"label": conf, "basis": "valuation confidence + measured quality + balance of evidence vs counterarguments"},
              evidence_that_would_change=change, macro_sensitivity=sens[:9],
              labels={"observed": "price, reported (SEC) financials, news headlines, earnings dates", "estimates": "consensus (Yahoo) revisions and growth",
                      "model": "valuation scenarios, expected returns, market-implied growth, quality scores, sector expected returns",
                      "interpretation": "stance, supporting evidence, counterarguments, risks (rule-based)"},
              basis_note="never generated from news sentiment alone: news only adds catalysts and risks")
    return th


def build(t: str, valuation: dict | None, quality: dict | None, sector: str | None, scenarios: list[dict], ctx: dict | None = None) -> dict:
    V, Q = valuation or {}, quality or {}
    pts, inval = [], []
    if V.get("status") != "valued":
        return {"ticker": t, "stance": "no view", "points": [f"No valuation: {V.get('reason', 'not valued')}"], "invalidation": [], "kind": KIND}
    er, sc, mi = V.get("expected_returns") or {}, V.get("scenarios") or {}, V.get("market_implied") or {}
    conf = (V.get("confidence") or {}).get("label")
    base_er = er.get("base")
    pts.append(f"Valuation ({V['method'].replace('_', ' ')}): base ${sc.get('base', 0):,.2f} vs price ${V['price']:,.2f}; bear ${sc.get('bear') or 0:,.2f}, bull ${sc.get('bull') or 0:,.2f}; model confidence {conf}.")
    if base_er is not None:
        pts.append(f"Base-case expected return {base_er:.1%} a year over {er.get('horizon_years')} years (bear {er.get('bear') if er.get('bear') is None else format(er['bear'], '.1%')}) if the price converged to the model value.")
    if mi.get("implied") is not None and mi.get("model") is not None:
        pts.append(f"Market-implied {mi['driver']}: {mi['implied']:.1%} vs {mi['model']:.1%} assumed by the model.")
        inval.append({"metric": "market_implied_gap", "op": ">", "threshold": 0.05, "current": mi["implied"] - mi["model"],
                      "text": f"the price comes to imply {mi['driver']} more than 5pp above the model's assumption"})
    dims = {k: v for k, v in (Q.get("dimensions") or {}).items() if v is not None}
    if Q.get("label") and dims:
        best, worst = max(dims, key=dims.get), min(dims, key=dims.get)
        pts.append(f"Quality {Q['label']} ({Q['overall']:.2f}): strongest {best} ({dims[best]:.2f}), weakest {worst} ({dims[worst]:.2f}); qualitative moat factors not assessed.")
        inval.append({"metric": "quality_overall", "op": "<", "threshold": round(max(0.0, Q["overall"] - 0.15), 3), "current": Q["overall"],
                      "text": "the measured quality score falls by more than 0.15"})
    if sc.get("bull"):
        inval.append({"metric": "price_vs_bull", "op": ">", "threshold": 1.0, "current": V["price"] / sc["bull"], "text": "the price exceeds the bull-case value"})
    if sc.get("bear"):
        inval.append({"metric": "value_change", "op": "<", "threshold": -0.2, "current": 0.0, "text": "the base value is cut by more than 20% from this thesis"})
    inval.append({"metric": "confidence", "op": "==", "threshold": "low", "current": conf, "text": "valuation confidence drops to low"})
    pts.extend("Macro: " + m for m in _sector_macro(sector, scenarios))
    q_ok = (Q.get("overall") or 0) >= 0.55
    if base_er is None:
        stance = "no view"
    elif base_er >= 0.12 and conf != "low" and (q_ok or Q.get("label") is None):
        stance = "attractive"
    elif base_er <= -0.05:
        stance = "unattractive"
    else:
        stance = "neutral"
    th = {"ticker": t, "stance": stance, "points": pts, "invalidation": inval, "base_value": sc.get("base"), "price": V.get("price"),
          "quality": Q.get("overall"), "implied": mi.get("implied"), "confidence": conf, "kind": KIND}
    return enrich(th, t, V, Q, sector, scenarios, ctx)


def _met(cond: dict, cur) -> bool:
    if cur is None:
        return False
    op, th = cond["op"], cond["threshold"]
    return (op == ">" and cur > th) or (op == "<" and cur < th) or (op == "==" and cur == th)


def evaluate(prior: dict, new: dict) -> dict:
    """What changed between two theses and which of the prior invalidation conditions the new data meets."""
    changes, met = [], []
    if prior.get("stance") != new.get("stance"):
        changes.append(f"stance {prior.get('stance')} -> {new.get('stance')}")
    pv, nv = prior.get("base_value"), new.get("base_value")
    dv = nv / pv - 1 if pv and nv else None
    if dv is not None and abs(dv) >= 0.10:
        changes.append(f"base value {dv:+.0%} (${pv:,.2f} -> ${nv:,.2f})")
    if prior.get("quality") is not None and new.get("quality") is not None and abs(new["quality"] - prior["quality"]) >= 0.05:
        changes.append(f"quality {prior['quality']:.2f} -> {new['quality']:.2f}")
    if prior.get("confidence") != new.get("confidence"):
        changes.append(f"confidence {prior.get('confidence')} -> {new.get('confidence')}")
    for k, label in (("counterarguments", "new counterargument"), ("risks", "new risk"), ("catalysts", "new catalyst")):
        for x in sorted(set(new.get(k) or []) - set(prior.get(k) or [])):
            if not x.startswith("no measured"):
                changes.append(f"{label}: {x}")
    cur = {"market_implied_gap": next((c["current"] for c in new.get("invalidation", []) if c["metric"] == "market_implied_gap"), None),
           "quality_overall": new.get("quality"), "confidence": new.get("confidence"),
           "price_vs_bull": next((c["current"] for c in new.get("invalidation", []) if c["metric"] == "price_vs_bull"), None), "value_change": dv}
    for c in prior.get("invalidation", []):
        if _met(c, cur.get(c["metric"])):
            met.append(c["text"])
    return {"changes": changes, "invalidated_by": met, "needs_review": bool(met) or any(x.startswith("stance") for x in changes)}


def remember(path: Path, theses: dict, date: str, keep: int = 24, write: bool = True) -> dict:
    """Append a snapshot when a company's thesis changed; return per-company change reports for this run.
    write=False computes the reports without touching the file (used before the build is validated)."""
    store = read_json(path, None) or {"meta": {}, "companies": {}}
    reports = {}
    for t, th in theses.items():
        hist = store["companies"].setdefault(t, [])
        last = hist[-1]["thesis"] if hist else None
        rep = evaluate(last, th) if last else {"changes": ["first thesis"], "invalidated_by": [], "needs_review": False}
        reports[t] = rep
        material = rep["invalidated_by"] or any(not c.startswith("new catalyst") for c in rep["changes"])   # catalysts alone do not snapshot
        if not last or material:
            if hist and hist[-1]["date"] == date:
                hist[-1] = {"date": date, "thesis": th, "review": rep}
            else:
                hist.append({"date": date, "thesis": th, "review": rep})
            del hist[:-keep]
    store["meta"] = {"updated": date, "kind": KIND, "note": "one snapshot per change; 'review' says what changed and which prior invalidation conditions were met"}
    if write:
        write_json_atomic(path, store)
    return reports


def load_scenarios(docs: Path) -> list[dict]:
    try:
        return json.loads((Path(docs) / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    except (OSError, ValueError, KeyError):
        return []
