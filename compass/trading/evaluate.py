"""Strategy evaluation. Results are labelled by `kind` ('paper', 'backtest'); kinds are never pooled.

Metrics from a daily equity curve and the fill history (average-cost round trips):
total and benchmark-relative return, Sharpe, Sortino, information ratio (vs benchmark), maximum drawdown, win rate,
average win / loss, profit factor, turnover, trading costs, average exposure; optional breakdowns by strategy, regime
and sector when trades carry those tags.
"""
from __future__ import annotations

import math


def _rets(curve: list[list]) -> list[float]:
    return [curve[i][1] / curve[i - 1][1] - 1 for i in range(1, len(curve)) if curve[i - 1][1]]


def round_trips(fills: list[dict]) -> list[dict]:
    """realised P&L per closing fill on average cost (fees included)"""
    pos, out = {}, []
    for f in sorted(fills, key=lambda x: x["time"]):
        q, c = pos.get(f["symbol"], (0.0, 0.0))
        if f["side"] == "BUY":
            pos[f["symbol"]] = (q + f["quantity"], c + f["quantity"] * f["price"] + f["commission"])
        elif q > 0:
            avg = c / q
            sold = min(q, f["quantity"])
            pnl = sold * (f["price"] - avg) - f["commission"]
            out.append({"symbol": f["symbol"], "pnl": pnl, "return": pnl / (sold * avg) if avg else None, "time": f["time"], **{k: f.get(k) for k in ("strategy", "regime", "sector")}})
            pos[f["symbol"]] = (q - sold, c - sold * avg)
    return out


def metrics(curve: list[list], fills: list[dict], benchmark: list[list] | None = None, kind: str = "paper") -> dict:
    r = _rets(curve)
    out = {"kind": kind, "days": len(curve), "start": curve[0][0] if curve else None, "end": curve[-1][0] if curve else None}
    if len(r) < 2:
        return out | {"insufficient": "needs at least three daily equity observations"}
    m = sum(r) / len(r)
    sd = math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))
    dn = math.sqrt(sum(min(0, x) ** 2 for x in r) / len(r))
    peak, mdd, g = 1.0, 0.0, 1.0
    for x in r:
        g *= 1 + x
        peak = max(peak, g)
        mdd = min(mdd, g / peak - 1)
    trips = round_trips(fills)
    wins, losses = [t["pnl"] for t in trips if t["pnl"] > 0], [t["pnl"] for t in trips if t["pnl"] <= 0]
    traded = sum(f["quantity"] * f["price"] for f in fills)
    avg_eq = sum(e for _, e in curve) / len(curve)
    out |= {"total_return": curve[-1][1] / curve[0][1] - 1, "sharpe": m / sd * math.sqrt(252) if sd else None, "sortino": m / dn * math.sqrt(252) if dn else None,
            "volatility": sd * math.sqrt(252), "max_drawdown": mdd, "trades": len(fills), "round_trips": len(trips),
            "win_rate": len(wins) / len(trips) if trips else None, "avg_win": sum(wins) / len(wins) if wins else None, "avg_loss": sum(losses) / len(losses) if losses else None,
            "profit_factor": sum(wins) / -sum(losses) if losses and sum(losses) < 0 else None, "turnover": traded / avg_eq if avg_eq else None,
            "costs": sum(f["commission"] for f in fills), "note": "annualised with 252 trading days; short samples make these statistics unreliable"}
    if benchmark and len(benchmark) > 2:
        bm = dict(benchmark)
        common = [d for d, _ in curve if d in bm]
        if len(common) > 3:
            pr = [curve[i][1] / curve[i - 1][1] - 1 for i in range(1, len(curve)) if curve[i][0] in bm and curve[i - 1][0] in bm]
            br = [bm[curve[i][0]] / bm[curve[i - 1][0]] - 1 for i in range(1, len(curve)) if curve[i][0] in bm and curve[i - 1][0] in bm]
            act = [a - b for a, b in zip(pr, br)]
            ma = sum(act) / len(act)
            te = math.sqrt(sum((x - ma) ** 2 for x in act) / (len(act) - 1)) if len(act) > 1 else 0
            out |= {"benchmark_return": bm[common[-1]] / bm[common[0]] - 1, "information_ratio": ma / te * math.sqrt(252) if te else None}
            out["relative_return"] = out["total_return"] - out["benchmark_return"]
    for key in ("strategy", "regime", "sector"):
        groups = {}
        for t in trips:
            if t.get(key):
                groups.setdefault(t[key], []).append(t["pnl"])
        if groups:
            out[f"by_{key}"] = {k: {"trades": len(v), "pnl": sum(v), "win_rate": sum(1 for x in v if x > 0) / len(v)} for k, v in groups.items()}
    return out
