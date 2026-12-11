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


def build(t: str, valuation: dict | None, quality: dict | None, sector: str | None, scenarios: list[dict]) -> dict:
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
    if Q.get("label"):
        dims = {k: v for k, v in (Q.get("dimensions") or {}).items() if v is not None}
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
    return {"ticker": t, "stance": stance, "points": pts, "invalidation": inval, "base_value": sc.get("base"), "price": V.get("price"),
            "quality": Q.get("overall"), "implied": mi.get("implied"), "confidence": conf, "kind": KIND}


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
    cur = {"market_implied_gap": next((c["current"] for c in new.get("invalidation", []) if c["metric"] == "market_implied_gap"), None),
           "quality_overall": new.get("quality"), "confidence": new.get("confidence"),
           "price_vs_bull": next((c["current"] for c in new.get("invalidation", []) if c["metric"] == "price_vs_bull"), None), "value_change": dv}
    for c in prior.get("invalidation", []):
        if _met(c, cur.get(c["metric"])):
            met.append(c["text"])
    return {"changes": changes, "invalidated_by": met, "needs_review": bool(met) or any(x.startswith("stance") for x in changes)}


def remember(path: Path, theses: dict, date: str, keep: int = 60, write: bool = True) -> dict:
    """Append a snapshot when a company's thesis changed; return per-company change reports for this run.
    write=False computes the reports without touching the file (used before the build is validated)."""
    store = read_json(path, None) or {"meta": {}, "companies": {}}
    reports = {}
    for t, th in theses.items():
        hist = store["companies"].setdefault(t, [])
        last = hist[-1]["thesis"] if hist else None
        rep = evaluate(last, th) if last else {"changes": ["first thesis"], "invalidated_by": [], "needs_review": False}
        reports[t] = rep
        if not last or rep["changes"] or rep["invalidated_by"]:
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
