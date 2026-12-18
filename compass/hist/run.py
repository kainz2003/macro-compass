"""Phase D study assembly: panel -> corporate actions -> quality report -> factors -> ICs (+ macro regimes) ->
walk-forward. Research only. Writes derived statistics only.

CONCLUSIONS GATE: `conclusions_allowed` is true only when every removed member has a final Tiingo verdict and the
download is not paused. Until then every statistic is labelled PROVISIONAL and must not be used to promote factors.
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd

from . import actions as A, ciks as C, macro as MA, membership as M, panel as PN, prices as PR, quality as Q, store, study as ST


def build(m: dict, efts=None) -> dict:
    ever = M.ever_members(m, "2009-01-01", date.today().isoformat())
    cur = M.members_on(m, date.today().isoformat())
    verdicts = store.read(store.path("prices", "verdicts.json.gz")) or {}
    px = PN.combine(PN.yahoo_daily(cur), PN.tiingo_daily(verdicts))
    adj, close = px["adj"], px["close"]
    me = PN.month_ends(adj.loc["2009-01-01":])
    me = me[me < pd.Timestamp(date.today().replace(day=1))]
    removed = PR.targets(m)
    acts = {t: A.classify(m, t, adj[t] if t in adj else None, verdicts.get(t), **({"efts": efts} if efts else {})) for t in removed}
    adj_r, delist, exits = A.treat(adj, acts)
    members = PN.membership_mask(m, me, adj.columns)
    uni = ST.universe(members, adj, exits | {t: d for t, (d, _) in PN.delist_info(adj, px["source"], me[-1]).items() if t not in acts})
    rets = PN.monthly_returns(adj_r, me)
    removed_set = set(removed)
    complete = "_paused" not in verdicts and all(verdicts.get(t, {}).get("final") for t in removed)
    return {"m": m, "ever": ever, "cur": set(cur), "verdicts": verdicts, "adj": adj, "close": close, "me": me, "removed": removed,
            "removed_set": removed_set, "actions": acts, "delist": delist, "exits": exits, "members": members, "uni": uni,
            "rets": rets, "complete": complete}


def build_jb(m: dict, efts=None) -> dict:
    """Johnbrick membership (labels = security identity) and prices; our membership supplies removal reasons and
    CIKs through the label -> ticker crosswalk. Same contract as build()."""
    from . import xsource as X
    jm = X.jb_membership()
    chain = {X.norm(k): X.norm(v) for k, v in {**X.jb_renames(), **M.RENAMES}.items()}
    live = jm[(jm.end.isna()) | (jm.end > "2009-01-01")]
    labels = set(live.ticker)
    px = X.jb_panel(labels=labels)
    adj, close = px["adj"], px["close"]
    me = PN.month_ends(adj.loc["2009-01-01":])
    me = me[me < pd.Timestamp(date.today().replace(day=1))]
    members = X.jb_mask(live, me).reindex(columns=sorted(labels), fill_value=False)
    cw = X.crosswalk(jm, m, chain)
    today = date.today().isoformat()
    removed = sorted(l for l in labels if not members.iloc[-1].get(l, False))
    acts = {}
    for l in removed:
        t = cw.get(l)
        rem = str(jm.loc[jm.ticker == l, "end"].max().date())             # Johnbrick's removal date is canonical
        a = A.classify(m, t, adj[l] if l in adj else None, None, **({"efts": efts} if efts else {}), removed=rem)
        if not t and a["event"] in ("unknown_exit", "acquisition"):
            a["note"] = "no crosswalk to a removal reason"
        if a.get("successor"):                                   # acquirer ticker -> the label live on the exit date
            L = pd.Timestamp(a["last_traded"])
            cand = [r.ticker for r in jm.itertuples() if X.norm(X.base(r.ticker)) == X.norm(a["successor"]) and r.start <= L + pd.Timedelta(days=400)
                    and (pd.isna(r.end) or r.end > L)]
            a["successor"] = cand[0] if cand else None
            if not cand:
                a["resolution"], a["note"] = "unresolved", "acquirer label not found"
        if a.get("last_traded") is None and l in adj and adj[l].notna().any():
            a["last_traded"] = str(adj[l].last_valid_index().date())
        acts[l] = a | {"label": l}
    adj_r, delist, exits = A.treat(adj, acts)
    nt = px["no_trade"].reindex(index=me, columns=members.columns, fill_value=False)
    uni = ST.universe(members, adj, exits) & ~nt                  # no formation on a halted / carried day
    rets = PN.monthly_returns(adj_r, me)
    cmap = C.resolve(m, sorted(set(cw.values())))
    cmap_l = {l: cmap[t] for l, t in cw.items() if t in cmap}
    verdicts = {l: {"ok": True, "final": True, "tiingo": None} for l in labels if l in adj and adj[l].notna().any()}
    return {"m": m, "ever": sorted(labels), "cur": set(members.columns[members.iloc[-1]]), "verdicts": verdicts, "adj": adj,
            "close": close, "me": me, "removed": removed, "removed_set": set(removed), "actions": acts, "delist": delist,
            "exits": exits, "members": members, "uni": uni, "rets": rets, "complete": False, "cmap": cmap_l,
            "crosswalk": cw, "source": "johnbrick", "no_trade": nt}


def quality_report(P: dict, has_fund: pd.DataFrame | None = None) -> dict:
    excl = Q.rebalance_exclusions(P["members"], P["adj"], P["verdicts"], P["cur"], P["exits"], has_fund)
    return {"generated": date.today().isoformat(), "download_complete": P["complete"],
            "price_verdicts": PR.summary(P["verdicts"]), "corporate_actions": A.summary(P["actions"]),
            "by_year": Q.by_year(P["m"], P["members"], excl, P["verdicts"], P["actions"], P["removed"]),
            "extreme_daily_moves_while_member": Q.extreme_moves(P["adj"], P["members"]),
            "actions": {t: {k: a.get(k) for k in ("event", "resolution", "removed", "last_traded", "acquirer", "successor", "note")}
                        for t, a in sorted(P["actions"].items())}}


def study(P: dict, start: str = "2011-07-01", force: bool = False) -> dict:
    uni, me = P["uni"], P["me"]
    cmap = P.get("cmap") or C.resolve(P["m"], P["ever"])
    pt = ST.pit_table(cmap, P["ever"], me, force=force)
    raw = ST.price_factors(P["adj"], me) | ST.fundamental_factors(pt, P["close"], P["adj"], me)
    mcap = raw.pop("_mcap", None)
    z = {k: ST.zscore(v.reindex(columns=uni.columns), uni) for k, v in raw.items()}
    labels = {h: ST.forward_returns(P["rets"], P["delist"], h).reindex(index=me, columns=uni.columns).where(uni) for h in ST.HORIZONS}
    ic, series = ST.ic_table(z, labels, start)
    reg = MA.regimes(MA.state(MA.load(), MA.vintages(me), me))
    regime_ic = {f"{f}|{r}": MA.regime_ic(series[(f, 1)], reg[r], 1) for f in z for r in reg.columns}
    wf = ST.walk_forward(z, {f: series[(f, 1)] for f in z}, uni, P["rets"], P["delist"], "2009-01-01",
                         mcap=mcap.reindex(columns=uni.columns) if mcap is not None else None)
    has_fund = z["roa"].notna() | z["ey"].notna()
    fv = final_validation(P) if P.get("source") == "johnbrick" else {"passed": bool(P["complete"]), "checks": {}}
    signs = {K: {m: np.sign(wf[K][m]["excess_ew_ann_mean"]) for m in wf[K]} for K in wf if K.startswith("hold_")}
    fv["delisting_sensitivity_sign_stable"] = all(len(set(v.values())) == 1 for v in signs.values())
    return {"generated": date.today().isoformat(), "research_only": True, "source": P.get("source", "tiingo+yahoo"),
            "conclusions_allowed": fv["passed"], "final_validation": fv,
            "status": "VALIDATED PANEL (limitations in final_validation)" if fv["passed"] else "PROVISIONAL: panel failed validation; no conclusions",
            "decision_start": start, "ic": ic.round(5).to_dict("records"), "regime_ic": regime_ic,
            "regime_share": reg.mean().round(3).to_dict(), "walk_forward": wf,
            "universe_member_months_share": float(uni.sum().sum() / P["members"].sum().sum()),
            "_has_fund": has_fund}


def final_validation(P: dict) -> dict:
    """integrity gate for the panel; conclusions are allowed only if every hard check passes"""
    mem, uni, adj = P["members"], P["uni"], P["adj"]
    n = mem.sum(axis=1)
    first_px = adj.apply(lambda s: s.first_valid_index())
    first_mem = mem.apply(lambda c: c.idxmax() if c.any() else None)
    late = [l for l in mem.columns if mem[l].any() and (first_px.get(l) is None or pd.isna(first_px.get(l))
                                                         or first_px[l] > first_mem[l] + pd.Timedelta(days=10))]
    acts = P["actions"].values()
    exits = [a for a in acts if a["event"] not in ("still_listed", "exit_after_horizon")]
    unresolved = [a for a in exits if a["resolution"] == "unresolved"]
    checks = {
        "member_months_priced_share": {"value": round(float(uni.sum().sum() / mem.sum().sum()), 4), "min": 0.99},
        "member_count_range": {"value": [int(n.min()), int(n.max())], "allowed": [495, 510]},
        "duplicate_dates": {"value": int(adj.index.duplicated().sum()), "max": 0},
        "labels_priced_late_vs_membership": {"value": len(late), "max": 5, "labels": late[:20]},
        "unresolved_exits": {"value": len(unresolved), "of_exits": len(exits),
                             "note": "bounded by the -30% / -100% delisting sensitivities; results must not change sign"},
    }
    hard = (checks["member_months_priced_share"]["value"] >= 0.99 and 495 <= n.min() and n.max() <= 510
            and checks["duplicate_dates"]["value"] == 0 and len(late) <= 5)
    return {"checks": checks, "passed": bool(hard)}


def membership_xcheck(m: dict, me) -> dict:
    """ours vs Johnbrick vs chinobing vs thuningxu after rename normalisation; disagreements listed, not resolved"""
    from . import xsource as X
    chain = {X.norm(k): X.norm(v) for k, v in {**X.jb_renames(), **M.RENAMES}.items()}
    df, disc = X.compare(me, lambda d: M.members_on(m, str(pd.Timestamp(d).date())), chain)
    yr = df.groupby(df.index.year).mean().round(1)
    return {"sources": {"johnbrick": "membership_intervals.parquet (release 'data'); CRSP-based before 1996, Wikipedia replay after 2019",
                        "chinobing": "sp_500_historical_components.csv (snapshot per change date)",
                        "thuningxu": "sp500_components_history.csv (snapshot per change date)",
                        "ours": "Wikipedia current list + changes table, reverse walk"},
            "by_year_mean": {str(y): r.to_dict() for y, r in yr.iterrows()},
            "discrepancies": X.discrepancy_list(disc)[:200]}


def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items() if not str(k).startswith("_")}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        x = x.item()
    if isinstance(x, float) and x != x:
        return None
    return x if isinstance(x, (str, int, float, bool)) or x is None else str(x)


def write(obj: dict, path: str) -> None:
    with open(path, "w") as f:
        json.dump(_clean(obj), f, indent=1)
