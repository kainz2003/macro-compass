"""One command for the deep-dive studies (research only): production-ranking buy/sell backtest, momentum sizing,
insider trading, industry-relative factors and interactions. Writes derived statistics only to claude/."""
from __future__ import annotations

import json
import math

import pandas as pd


def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        try:
            return _clean(x.item())
        except (ValueError, AttributeError):
            return str(x)
    if hasattr(x, "isoformat"):
        return x.isoformat()
    return x


def _write(obj, path):
    with open(path, "w") as f:
        json.dump(_clean(obj), f, indent=1, default=str)


def run(P: dict, out_dir: str = "claude", parts=("rank", "momentum", "insider", "interact")) -> None:
    from collections import Counter
    from . import insider as N, interact as I, rankbt as RB, study as ST
    me, uni = P["me"], P["uni"]
    ind = I.industries(P["cmap"], list(uni.columns))
    if "rank" in parts:
        V = RB.v1_scores(P)
        _write({"research_only": True, "model": "production stock-v1, partial point-in-time reconstruction (stockresearch.v1_partial)",
                "phases": dict(Counter(V["phases"].values())), "sector_counts": V["sector"].value_counts().to_dict(),
                "evaluation": RB.evaluate(V["scores"], P, "2011-07-01", ind)}, f"{out_dir}/phase_d_rank_backtest.json")
    if "momentum" in parts:
        _write({"research_only": True, **RB.momentum_sizing(RB.long_panel())}, f"{out_dir}/phase_d_momentum_sizing.json")
    if "insider" in parts:
        N.download()
        df = N.load()
        pt = ST.pit_table(P["cmap"], P["ever"], me)
        mcap = ST.fundamental_factors(pt, P["close"], P["adj"], me)["_mcap"].reindex(columns=uni.columns)
        S = {k: v.where(uni) for k, v in N.signals(df, P["cmap"], list(uni.columns), me, mcap).items()}
        flags = {"cluster_buy_2plus": S["cluster_buy"] >= 2, "cluster_buy_3plus": S["cluster_buy"] >= 3,
                 "officer_buy_1plus": S["officer_buy"] >= 1, "officer_buy_2plus": S["officer_buy"] >= 2,
                 "net_sellers_3plus": S["net_buyers"] <= -3}
        flags = {k: v.astype(float).where(S["cluster_buy"].notna()) for k, v in flags.items()}
        res = {"research_only": True, "transactions": len(df), "flag_counts": {k: float(v.sum().sum()) for k, v in flags.items()},
               "events": {}, "rank": {}}
        for mode in ("last_price", "minus_100"):
            r = RB.stress_rets(P["rets"], P["delist"], mode)
            for h in RB.HORIZONS:
                fwd = ST.forward_returns(r, P["delist"], h).reindex(index=me, columns=uni.columns).where(uni)
                for ln, lab in {"raw": fwd, "industry_relative": I.ind_relative(fwd, ind)}.items():
                    for k, f in flags.items():
                        res["events"].setdefault(mode, {}).setdefault(ln, {}).setdefault(k, {})[f"{h}m"] = N.event_test(f, lab, "2009-06-30", h)
                    if mode == "last_price":
                        for k in ("net_buyers", "buy_value"):
                            res["rank"].setdefault(ln, {}).setdefault(k, {})[f"{h}m"] = RB.buy_sell(S[k], lab, "2009-06-30", h)
        _write(res, f"{out_dir}/phase_d_insider.json")
    if "interact" in parts:
        _write(I.run(P), f"{out_dir}/phase_d_interactions.json")
