"""Paper-trading strategy research: walk-forward evaluation, attribution, costs and rejection analysis.

WALK-FORWARD (no parameter is chosen on the data used to evaluate it)
  Folds: train on `train_years`, test on the following `test_years`, roll forward. In each fold every candidate
  (strategy x top-N x sizing) is backtested on the TRAINING window only; the candidate with the best training
  Sharpe is then run, unchanged, on the TEST window. The out-of-sample record is the concatenation of test windows.
  Passive benchmarks (equal weight of the universe; a named benchmark asset) are run on the same test windows.
STRATEGIES (signals use only prices up to the rebalance date; execution is next period with costs)
  momentum    highest 12-1 month return            low_vol      lowest 12-month volatility
  trend       assets above their 10-month average  combo        average rank of momentum and low volatility
SIZING  equal weight, or inverse volatility (normalised). The live engine's ten-order daily ceiling is applied.
COSTS   half-spread + square-root market impact: cost = spread/2 + k * sigma_daily * sqrt(order value / ADV)
        (k = 1, a standard rule of thumb); without ADV, the fixed slippage only. IBKR-style commissions on top.
ATTRIBUTION  leave-one-signal-out for the combo strategy (OOS Sharpe with and without each signal); performance by
  regime and sector when tag functions are supplied; trade rejections and blockers from the paper journal.
All results are labelled kind='backtest' (walk-forward) and never pooled with paper results.
"""
from __future__ import annotations

import math
from collections import Counter

from . import backtest
from .evaluate import metrics

STRATEGIES = ("momentum", "low_vol", "trend", "combo")


def _monthly(hist: list) -> list[float]:
    return [v for _, v in hist]


def _scores(name: str, hist: dict) -> dict[str, float]:
    out = {}
    for s, h in hist.items():
        p = _monthly(h)
        if len(p) < 13:
            continue
        r = [math.log(p[i] / p[i - 1]) for i in range(len(p) - 12, len(p))]
        mu = sum(r) / len(r)
        vol = math.sqrt(sum((x - mu) ** 2 for x in r) / (len(r) - 1))
        mom = math.log(p[-2] / p[-13])
        if name == "momentum":
            out[s] = mom
        elif name == "low_vol":
            out[s] = -vol
        elif name == "trend":
            out[s] = 1.0 if p[-1] > sum(p[-10:]) / 10 else -1.0
        elif name in ("combo", "combo_no_momentum", "combo_no_low_vol"):
            out[s] = {"mom": mom, "vol": -vol}
    if name.startswith("combo"):
        keys = list(out)
        rank = lambda k: {s: i for i, s in enumerate(sorted(keys, key=lambda x: out[x][k]))}  # noqa: E731
        rm, rv = rank("mom"), rank("vol")
        use_m, use_v = name != "combo_no_momentum", name != "combo_no_low_vol"
        out = {s: (rm[s] if use_m else 0) + (rv[s] if use_v else 0) for s in keys}
    return out


def make_signal(name: str, top: int, sizing: str, every: int = 1):
    state = {"n": 0}

    def signal(d, hist):
        state["n"] += 1
        if (state["n"] - 1) % every:
            return None
        sc = _scores(name, hist)
        if not sc:
            return None
        pick = [s for s, _ in sorted(sc.items(), key=lambda kv: -kv[1])[:top]]
        if name == "trend":
            pick = [s for s in pick if sc[s] > 0]
        if not pick:
            return {}
        if sizing == "inverse_vol":
            iv = {}
            for s in pick:
                p = _monthly(hist[s])[-13:]
                r = [math.log(p[i] / p[i - 1]) for i in range(1, len(p))]
                m = sum(r) / len(r)
                iv[s] = 1 / max(1e-4, math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)))
            tot = sum(iv.values())
            return {s: 0.98 * v / tot for s, v in iv.items()}
        return {s: 0.98 / len(pick) for s in pick}
    return signal


def sqrt_impact_cost(adv: dict[str, float] | None = None, vol_daily: dict[str, float] | None = None, spread_bps: float = 10.0, k: float = 1.0):
    def f(sym, qty, price, date):
        c = spread_bps / 2e4
        a, v = (adv or {}).get(sym), (vol_daily or {}).get(sym)
        if a and v:
            c += k * v * math.sqrt(abs(qty) * price / a)
        return c
    return f


def _slice(prices: dict, start: str, end: str) -> dict:
    return {s: [(d, v) for d, v in obs if d <= end] for s, obs in prices.items()}


def _run(prices, sig, start, end, **kw):
    r = backtest.run(_slice(prices, start, end), sig, start, **kw)
    return r


def candidates(tops=(3, 5, 8), sizings=("equal", "inverse_vol")):
    return [(n, t, z) for n in STRATEGIES for t in tops for z in sizings]


def walk_forward(prices: dict[str, list], first_test: str, last: str, train_years: int = 5, test_years: int = 1,
                 benchmark: str | None = None, cands=None, **kw) -> dict:
    cands = cands or candidates()
    y0, yN = int(first_test[:4]), int(last[:4])
    folds, oos_curve, oos_fills, bench_curve, ew_curve = [], [], [], [], []
    scale = scale_b = scale_e = 1.0
    for y in range(y0, yN + 1, test_years):
        tr_s, tr_e = f"{y - train_years}-01-01", f"{y - 1}-12-31"
        te_s, te_e = f"{y}-01-01", f"{y + test_years - 1}-12-31"
        best, best_sh = None, -1e9
        for c in cands:
            m = _run(prices, make_signal(*c), tr_s, tr_e, **kw)["metrics"]
            sh = m.get("sharpe")
            if sh is not None and sh > best_sh:
                best, best_sh = c, sh
        if best is None:
            continue
        r = _run(prices, make_signal(*best), te_s, te_e, **kw)
        e = _run(prices, make_signal("momentum", 10 ** 6, "equal"), te_s, te_e, **(kw | {"max_orders_per_day": 10 ** 6}))   # passive: all assets, equal weight
        if not r["equity_curve"]:
            continue
        folds.append({"years": [te_s[:4], te_e[:4]], "chosen": {"strategy": best[0], "top": best[1], "sizing": best[2]}, "train_sharpe": best_sh,
                      "test": r["metrics"] | {"window": [te_s, te_e]}})
        oos_curve += [[d, v / r["equity_curve"][0][1] * scale] for d, v in r["equity_curve"]]
        scale = oos_curve[-1][1]
        oos_fills += r["fills"]
        ew_curve += [[d, v / e["equity_curve"][0][1] * scale_e] for d, v in e["equity_curve"]] if e["equity_curve"] else []
        scale_e = ew_curve[-1][1] if ew_curve else scale_e
        if benchmark and benchmark in prices:
            b = [(d, v) for d, v in prices[benchmark] if te_s <= d <= te_e]
            if b:
                bench_curve += [[d, v / b[0][1] * scale_b] for d, v in b]
                scale_b = bench_curve[-1][1]
    oos = metrics(oos_curve, oos_fills, benchmark=bench_curve or None, kind="backtest") if len(oos_curve) > 2 else {"insufficient": "no test windows"}
    if folds:                       # each test window starts from the same capital: report turnover and costs per window
        oos["turnover"] = sum(f["test"].get("turnover") or 0 for f in folds) / len(folds)
        oos["costs"] = sum(f["test"].get("costs") or 0 for f in folds) / len(folds)
        oos["cost_note"] = "turnover and commissions are averages per test window (each starts with 100,000)"
    return {"folds": folds, "oos": oos, "equal_weight": metrics(ew_curve, [], kind="backtest") if len(ew_curve) > 2 else None,
            "benchmark": metrics(bench_curve, [], kind="backtest") if len(bench_curve) > 2 else None, "equity_curve": oos_curve,
            "method": __doc__.split("STRATEGIES")[0].strip()}


def signal_attribution(prices: dict, start: str, end: str, top: int = 5, **kw) -> dict:
    """leave-one-signal-out on the combo strategy over a fixed window (fixed parameters; nothing chosen here)"""
    out = {}
    for name in ("combo", "combo_no_momentum", "combo_no_low_vol"):
        m = _run(prices, make_signal(name, top, "equal"), start, end, **kw)["metrics"]
        out[name] = {k: m.get(k) for k in ("total_return", "sharpe", "max_drawdown", "turnover")}
    full = out["combo"].get("sharpe") or 0
    return {"runs": out, "contribution_to_sharpe": {"momentum": full - (out["combo_no_momentum"].get("sharpe") or 0),
                                                    "low_vol": full - (out["combo_no_low_vol"].get("sharpe") or 0)},
            "note": "difference in Sharpe when the signal is removed; interactions mean contributions need not add up"}


def rejection_analysis(journal_records: list[dict]) -> dict:
    """why trades did not happen: risk-check rejections and decision blockers from the paper journal"""
    cats = Counter()
    by_sym = Counter()
    for r in journal_records:
        if r["kind"] == "risk_rejection":
            for reason in r["data"].get("reasons", []):
                cats["risk: " + " ".join(reason.split(" (")[0].split()[:3])] += 1
            by_sym[r["data"].get("symbol")] += 1
        elif r["kind"] == "decision" and r["data"].get("action") == "NO_TRADE":
            for reason in (r["data"].get("reason") or "").split("; "):
                cats["blocked: " + reason.split(" (")[0][:40]] += 1
        elif r["kind"] == "halt":
            for reason in r["data"].get("reasons", []):
                cats["halt: " + reason.split(" (")[0][:40]] += 1
    orders = sum(1 for r in journal_records if r["kind"] == "order")
    return {"orders": orders, "reasons": dict(cats.most_common(20)), "most_rejected": dict(by_sym.most_common(10)),
            "note": "counts of reasons; one decision can carry several blockers"}


def main() -> None:
    """Walk-forward strategy research on the macro panel's country ETFs (monthly, USD) -> docs/research/strategy_research.json"""
    import argparse
    import json
    from datetime import date
    from pathlib import Path

    from ..history import read_json, write_json_atomic
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--first-test", default="2010-01-01")
    a = ap.parse_args()
    S = (read_json(a.docs / "research/global/macro_panel.json", None) or {}).get("series", {})
    px = {k.split(":")[1]: [(o[0], o[1]) for o in v["obs"] if o[1]] for k, v in S.items() if k.startswith("YF:")}
    last = max((o[-1][0] for o in px.values() if o), default=date.today().isoformat())
    wf = walk_forward(px, a.first_test, f"{int(last[:4]) - 1}-12-31", benchmark="SPY", slippage_bps=10)
    at = signal_attribution(px, a.first_test, last, slippage_bps=10)
    out = {"generated": date.today().isoformat(), "kind": "backtest (walk-forward)", "universe": "30 country ETFs, monthly, USD (today's list: mild survivorship)",
           "walk_forward": {k: wf[k] for k in ("folds", "oos", "equal_weight", "benchmark", "method")}, "equity_curve": wf["equity_curve"], "attribution": at}
    write_json_atomic(a.docs / "research/strategy_research.json", out)
    print(json.dumps({"oos_sharpe": wf["oos"].get("sharpe"), "benchmark_sharpe": (wf["benchmark"] or {}).get("sharpe")}, default=str))


if __name__ == "__main__":
    main()
