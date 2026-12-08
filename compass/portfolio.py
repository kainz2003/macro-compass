"""Model portfolio construction (shared by the live model portfolio and the backtester).

Rules, in order:
 1. Candidates are ranked by recommendation score. Those below RECOMMEND["min_score"] or with zero
    conviction get no capital; their slots stay in cash.
 2. One position per instrument: candidates sharing a proxy ETF are merged (the best-ranked is kept), so
    correlated ideas held through the same ETF are not double counted.
 3. The top N remaining are selected.
 4. Weights:
      equal       1/N per selected position
      conviction  (1/N) * min(conviction / PORTFOLIO["full_conviction"], PORTFOLIO["max_slot_multiple"]),
                  then scaled down if the total exceeds 100%
    so weak signals leave part of their slot in cash and strong ones may overweight.
 5. Caps: position (25% for N<=5, 15% for N=10), country 40%, sector 40%. Weight cut by a cap goes to cash
    (not redistributed), which keeps the cap a hard limit.
Rebalancing (applied by the backtester): at each rebalance date positions move to target weights;
trades smaller than PORTFOLIO["rebalance_band"] of NAV are skipped.
"""
from __future__ import annotations

from . import config


def build(cands: list[dict], n: int, method: str = "conviction") -> dict:
    P, R = config.PORTFOLIO, config.RECOMMEND
    ranked = sorted([c for c in cands if c.get("score") is not None],
                    key=lambda c: (-c["score"], c.get("id") or c.get("etf")))
    chosen, seen, skipped = [], set(), []
    for c in ranked:
        key = c.get("proxy") or c.get("etf")
        if key in seen:
            skipped.append({"id": c.get("id") or c.get("etf"), "reason": f"same instrument as a higher-ranked idea ({key})"})
            continue
        if c["score"] < R["min_score"] or (c.get("conviction") or 0) <= 0:
            continue
        seen.add(key)
        chosen.append(c)
        if len(chosen) == n:
            break
    slot = 1.0 / n
    w = {}
    for c in chosen:
        key = c.get("proxy") or c.get("etf")
        if method == "equal":
            w[key] = slot
        else:
            w[key] = slot * min((c.get("conviction") or 0) / P["full_conviction"], P["max_slot_multiple"])
    tot = sum(w.values())
    if tot > 1:
        w = {k: v / tot for k, v in w.items()}
    cap = P["max_position"].get(n, min(P["max_position"].values()))
    capped = []
    for k in w:
        if w[k] > cap:
            capped.append(k)
            w[k] = cap
    info = {(c.get("proxy") or c.get("etf")): c for c in chosen}
    for field, lim in (("iso3", P["max_country"]), ("sector", P["max_sector"])):
        groups: dict = {}
        for k, c in info.items():
            g = c.get(field)
            if g:
                groups.setdefault(g, []).append(k)
        for g, ks in groups.items():
            s = sum(w[k] for k in ks)
            if s > lim:
                f = lim / s
                for k in ks:
                    w[k] *= f
                capped.append(f"{field}:{g}")
    positions = []
    for k, c in info.items():
        positions.append({"proxy": k, "id": c.get("id") or c.get("etf"), "label": c.get("label") or c.get("name"),
                          "iso3": c.get("iso3"), "sector": c.get("sector"), "etf": c.get("etf"), "score": c.get("score"),
                          "conviction": c.get("conviction"), "level": c.get("level"), "weight": round(w[k], 6)})
    positions.sort(key=lambda p: -p["weight"])
    invested = sum(p["weight"] for p in positions)
    expo = lambda f: {g: round(sum(p["weight"] for p in positions if p.get(f) == g), 6)  # noqa: E731
                      for g in sorted({p.get(f) for p in positions if p.get(f)})}
    return {"method": method, "n": n, "positions": positions, "cash": round(max(0.0, 1 - invested), 6),
            "invested": round(invested, 6), "by_country": expo("iso3"), "by_sector": expo("sector"),
            "capped": capped, "merged": skipped, "unfilled_slots": n - len(positions)}


def weights(pf: dict) -> dict[str, float]:
    return {p["proxy"]: p["weight"] for p in pf["positions"]}
