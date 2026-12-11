"""Point-in-time backtest harness on daily prices.

`signal(date, history)` receives only data dated on or before `date` (the harness slices it; there is no way to see
the future) and returns target weights. Orders execute at the NEXT day's close with the SimBroker cost model (one-day
lag: no same-close execution). Survivorship: the caller must supply the universe as it was at each date; using
today's constituents biases results upward, and the output says so. Results are labelled kind='backtest' and never
mixed with paper results.
"""
from __future__ import annotations

from .broker import ib_commission
from .evaluate import metrics


def run(prices: dict[str, list[tuple[str, float]]], signal, start: str, cash: float = 100_000.0, slippage_bps: float = 5.0,
        universe_point_in_time: bool = False) -> dict:
    dates = sorted({d for s in prices.values() for d, _ in s if d >= start})
    px = {s: dict(v) for s, v in prices.items()}
    pos, curve, fills, pending = {}, [], [], None
    for i, d in enumerate(dates):
        if pending is not None:                                   # execute yesterday's targets at today's close
            eq = cash + sum(q * px[s].get(d, 0) for s, q in pos.items())
            for s, w in sorted(pending.items(), key=lambda kv: kv[1] - (pos.get(kv[0], 0) * px[kv[0]].get(d, 0)) / eq if eq else 0):
                p = px.get(s, {}).get(d)
                if not p:
                    continue
                tgt = int(w * eq / p)
                q = tgt - pos.get(s, 0)
                if q == 0:
                    continue
                fp = p * (1 + slippage_bps / 1e4 if q > 0 else 1 - slippage_bps / 1e4)
                com = ib_commission(q, fp)
                cash -= q * fp + com
                pos[s] = tgt
                fills.append({"symbol": s, "side": "BUY" if q > 0 else "SELL", "quantity": abs(q), "price": fp, "commission": com, "time": d})
            pending = None
        hist = {s: [(dd, v) for dd, v in prices[s] if dd <= d] for s in prices}
        tw = signal(d, hist)
        if tw is not None:
            pending = {s: w for s, w in tw.items() if w >= 0}
            pending.update({s: 0.0 for s in pos if s not in pending})
        curve.append([d, cash + sum(q * px[s].get(d, px[s].get(max([x for x in px[s] if x <= d], default=d), 0)) for s, q in pos.items())])
    out = metrics(curve, fills, kind="backtest")
    out["survivorship"] = "point-in-time universe supplied" if universe_point_in_time else "universe is today's list: results are biased upward (survivorship)"
    out["execution"] = "next-day close with slippage and IBKR-style commissions"
    return {"metrics": out, "equity_curve": curve, "fills": fills}
