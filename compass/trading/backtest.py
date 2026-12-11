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
        universe_point_in_time: bool = False, cost_fn=None, max_orders_per_day: int = 10, tag_fn=None) -> dict:
    """cost_fn(symbol, quantity, price, date) -> slippage as a fraction of price (default: fixed slippage_bps).
    max_orders_per_day keeps the live engine's ceiling: the largest weight changes trade first, the rest wait.
    tag_fn(date, symbol) -> dict of labels (e.g. regime, sector) attached to fills for attribution."""
    dates = sorted({d for s in prices.values() for d, _ in s if d >= start})
    px = {s: dict(v) for s, v in prices.items()}
    pos, curve, fills, pending = {}, [], [], None
    for i, d in enumerate(dates):
        if pending is not None:                                   # execute yesterday's targets at today's close
            eq = cash + sum(q * px[s].get(d, 0) for s, q in pos.items())
            orders = []
            for s, w in pending.items():
                p = px.get(s, {}).get(d)
                if not p:
                    continue
                q = int(w * eq / p) - pos.get(s, 0)
                if q:
                    orders.append((s, q, p))
            orders.sort(key=lambda o: (o[1] > 0, -abs(o[1] * o[2])))          # sells first (free cash), then the largest changes
            done, left = 0, {}
            for s, q, p in orders:
                if done >= max_orders_per_day:
                    left[s] = pending[s]
                    continue
                sl = cost_fn(s, q, p, d) if cost_fn else slippage_bps / 1e4
                fp = p * (1 + sl if q > 0 else 1 - sl)
                com = ib_commission(q, fp)
                if q > 0 and q * fp + com > cash + 1e-6:                      # no leverage: buy what the cash allows
                    q = int(max(0.0, cash - com) / fp)
                    if q <= 0:
                        continue
                    com = ib_commission(q, fp)
                cash -= q * fp + com
                pos[s] = pos.get(s, 0) + q
                done += 1
                f = {"symbol": s, "side": "BUY" if q > 0 else "SELL", "quantity": abs(q), "price": fp, "commission": com, "slippage_cost": abs(q) * p * sl, "time": d}
                if tag_fn:
                    f.update(tag_fn(d, s) or {})
                fills.append(f)
            pending = left or None
        hist = {s: [(dd, v) for dd, v in prices[s] if dd <= d] for s in prices}
        tw = signal(d, hist)
        if tw is not None:
            pending = {s: w for s, w in tw.items() if w >= 0}
            pending.update({s: 0.0 for s in pos if s not in pending})
        curve.append([d, cash + sum(q * px[s].get(d, px[s].get(max([x for x in px[s] if x <= d], default=d), 0)) for s, q in pos.items())])
    out = metrics(curve, fills, kind="backtest")
    out["survivorship"] = "point-in-time universe supplied" if universe_point_in_time else "universe is today's list: results are biased upward (survivorship)"
    out["execution"] = f"next-period close with {'the supplied cost model' if cost_fn else f'{slippage_bps} bp slippage'} and IBKR-style commissions; at most {max_orders_per_day} orders per day"
    out["slippage_costs"] = sum(f.get("slippage_cost", 0) for f in fills)
    return {"metrics": out, "equity_curve": curve, "fills": fills}
