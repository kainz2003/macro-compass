"""Research-only forward tests of two frozen industry candidates, kept apart from the v3/v4 forward test:

  bank-fragility-v1      FDIC Call Report fragility composite inside S&P 500 commercial banks and thrifts
  biopharma-goodwill-v1  goodwill / total assets inside S&P 500 pharmaceutical and biotech companies

Run:  python -m compass.hist.fwd_industry record | track
Files: claude/forward_test_industry/<candidate>/spec.json (never edited), picks_YYYY-MM.json (never overwritten),
       claude/forward_test_industry/tracking_latest.json.
The existing `python -m compass.hist forward ...` commands and claude/forward_test/ are not touched; frozen v4 lists
are read only, for comparison. Nothing here feeds production ranking, portfolios or orders.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import banks as BK
from . import industry as IN
from . import postv4 as PV
from . import specialist as SP

FWD = Path("claude/forward_test_industry")
V4_DIR = Path("claude/forward_test/research-v4")
BANK, BIO = "bank-fragility-v1", "biopharma-goodwill-v1"
Q, H, COST_BP, BORROW_BP, MIN_MONTHS = 1 / 3, 6, 10.0, 30.0, 24
# identity corrections for the biopharma universe: the shared ticker->CIK map gives label AGN (Watson -> Actavis ->
# Allergan plc) the CIK of Allergan Inc (850693), a different company that stopped filing in 2015
ID_OVERRIDE = {"AGN": [884629, 1578845]}
MAX_AGE_DAYS = 550                                     # a balance-sheet value older than this (period end) is missing


# ---------------------------------------------------------------- signals (frozen definitions)
def fresh(t: pd.Timestamp, end: str) -> bool:
    """a balance-sheet value is usable at t only if its period ended at most MAX_AGE_DAYS before t"""
    return (t - pd.Timestamp(end)).days <= MAX_AGE_DAYS


def bank_scores(P: dict, raw: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """SELL_FRAGILITY (higher = less fragile = BUY side) on core banks (commercial + thrift), exactly as in
    INDUSTRY_ALPHA.md section 3; FDIC quarter usable from quarter end + 60 days."""
    raw = BK.download() if raw is None else raw
    d = BK._prep(raw)
    labs = {l for l in BK.RULES if l in P["members"].columns}
    leads = BK.lead_charters(d, P["members"], labels=labs)
    sg = BK.signals(BK.label_panel(d, leads))
    me, cols = P["me"], P["uni"].columns
    M = {k: IN.pit_quarterly(sg, k, me).reindex(columns=cols) for k in list(BK.SIGNS) + ["ASSET"]}
    typ = sg.groupby("label")["type"].last()
    core = [c for c in typ.index if typ[c] in ("commercial", "thrift")]
    mask = P["uni"] & pd.DataFrame(True, index=me, columns=core).reindex(columns=cols, fill_value=False) & M["ASSET"].notna()
    C = BK.composites(M, mask)
    qmap = IN.pit_quarterly(sg.assign(qd=sg["q"].map(pd.Timestamp.toordinal).astype(float)), "qd", me).reindex(columns=cols)
    return C["SELL_FRAGILITY"], mask, {"fdic_quarter_ordinal": qmap, "raw": M}


def bio_scores(P: dict, F: dict, cached_only: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """-(goodwill / total assets), ranked inside biopharma (SIC 2834/2835/2836), as in INDUSTRY_ALPHA.md section 8,
    with two data corrections fixed before freezing: own-company filings only (ID_OVERRIDE) and values older than
    MAX_AGE_DAYS treated as missing. A company with no goodwill fact is not scored (as tested)."""
    from . import sec as S
    mask, _ = SP.universe(P, F, "biopharma")
    me, cols = P["me"], P["uni"].columns
    gw = pd.DataFrame(np.nan, index=me, columns=cols)
    at = gw.copy()
    for lab in cols[mask.any()]:
        v = P["cmap"].get(lab) or {}
        chain = ID_OVERRIDE.get(lab) or ([x["cik"] for x in v.get("predecessors", [])] + ([v["cik"]] if v.get("cik") else []))
        docs = [S.store.read(S.store.path("sec", f"{int(c):010d}.json.gz")) if cached_only else S.fetch(int(c)) for c in chain]
        for t in me[mask[lab].values]:
            r = S.pit_chain(docs, str(t.date()), ["goodwill", "assets"])
            ok = lambda k: k in r and fresh(t, r[k]["end"])  # noqa: E731
            if ok("assets") and r["assets"]["value"] > 0:
                at.at[t, lab] = r["assets"]["value"]
                if ok("goodwill"):
                    gw.at[t, lab] = r["goodwill"]["value"]
    raw = gw / at
    score = (-raw).where(mask).rank(axis=1, pct=True)
    return score, mask & raw.notna(), {"goodwill": gw, "assets": at, "goodwill_assets": raw}


# ---------------------------------------------------------------- lists
def _list(cand: str, t: pd.Timestamp, score: pd.Series, extra: dict) -> dict:
    s = score.dropna().sort_values(ascending=False)
    k = max(int(round(len(s) * Q)), 1)
    return {"candidate": cand, "as_of": str(t.date()), "n": int(len(s)), "buy": sorted(s.index[:k]), "sell": sorted(s.index[-k:]),
            "scores": {a: round(float(b), 4) for a, b in s.items()}, **extra}


def lists_at(cand: str, t: pd.Timestamp, sc: pd.DataFrame, mask: pd.DataFrame, meta: dict, P: dict) -> dict:
    row = sc.loc[t].where(mask.loc[t])
    if cand == BANK:
        q = meta["fdic_quarter_ordinal"].loc[t, row.dropna().index]
        sic = PV.sic_by_label(P)
        banks_now = [l for l in P["uni"].columns[P["uni"].loc[t].values] if 6020 <= (sic.get(l) or 0) <= 6036]
        extra = {"fdic_quarter_used": {a: str(date.fromordinal(int(b))) for a, b in q.dropna().items()},
                 "coverage_gap_unmapped_bank_members": sorted(set(banks_now) - set(BK.RULES))}
    else:
        extra = {"goodwill_assets": {a: round(float(meta["goodwill_assets"].at[t, a]), 4) for a in row.dropna().index},
                 "unscored_members": sorted(set(mask.columns[(SP.universe(P, meta["F"], "biopharma")[0].loc[t]).values]) - set(row.dropna().index))}
    late = (pd.Timestamp(date.today()) - t).days > 40
    extra |= {"recorded_on": date.today().isoformat(), "recorded_late": late,
              "note": "recorded more than 40 days after as_of: SEC data are filtered by filing date, but FDIC values are as now "
                      "published (amendments included)" if late else "recorded in real time"}
    return _list(cand, t, row, extra)


def _scores(cand: str, P: dict, F: dict):
    if cand == BANK:
        return bank_scores(P)
    sc, m, meta = bio_scores(P, F)
    meta["F"] = F
    return sc, m, meta


def record(P: dict, F: dict) -> dict:
    """write a list for every month end after each candidate's data_through that has none; never overwrites"""
    out = {}
    for cand in (BANK, BIO):
        d = FWD / cand
        spec = json.loads((d / "spec.json").read_text())
        todo = [t for t in P["me"][P["me"] > pd.Timestamp(spec["data_through"])] if not (d / f"picks_{t:%Y-%m}.json").exists()]
        if not todo:
            continue
        sc, m, meta = _scores(cand, P, F)
        for t in todo:
            p = d / f"picks_{t:%Y-%m}.json"
            p.write_text(json.dumps(lists_at(cand, t, sc, m, meta, P), indent=1))
            out.setdefault(cand, []).append(str(p))
    return out


# ---------------------------------------------------------------- tracking (new observations only)
def _v4_scores(t: str) -> dict:
    p = V4_DIR / f"picks_{t[:7]}.json"
    return {k: v["score"] for k, v in json.loads(p.read_text())["detail"].items()} if p.exists() else {}


def credit_stress(me: pd.DatetimeIndex) -> pd.Series:
    """known at month end t: BAA-10y spread (FRED, known the next business day) up over the last 6 months"""
    from . import macro as MC
    b = MC.load()["baa10y"]
    out = {}
    for t in me:
        x = b[b["known_from"] <= t]
        if len(x):
            now = x["value"].iloc[-1]
            past = x[x["period"] <= t - pd.DateOffset(months=6)]["value"]
            out[t] = bool(now - past.iloc[-1] > 0) if len(past) else np.nan
    return pd.Series(out)


def track(P: dict) -> dict:
    rets = P["rets"]
    res = {"generated": date.today().isoformat(), "rule": f"statistics only after {MIN_MONTHS} forward months; "
           "only lists formed after the freeze count as out-of-sample evidence"}
    for cand in (BANK, BIO):
        files = sorted((FWD / cand).glob("picks_*.json"))
        L = [json.loads(f.read_text()) for f in files]
        if not L:
            res[cand] = {"lists": 0}
            continue
        idx = pd.DatetimeIndex([pd.Timestamp(x["as_of"]) for x in L])
        me = rets.index[rets.index >= idx.min()]
        cols = sorted({a for x in L for a in x["scores"]})
        sc = pd.DataFrame(np.nan, index=me, columns=cols)
        v4 = sc.copy()
        for x in L:
            t = pd.Timestamp(x["as_of"])
            sc.loc[t, list(x["scores"])] = list(x["scores"].values())
            vs = _v4_scores(x["as_of"])
            v4.loc[t, [a for a in x["scores"] if a in vs]] = [vs[a] for a in x["scores"] if a in vs]
        r = rets.reindex(index=me, columns=cols)
        mask = sc.notna()
        per_list = {}
        for x in L:
            t = pd.Timestamp(x["as_of"])
            f = {h: IN.forward(r, h).loc[t] if t in r.index else None for h in (1, 3, 6)}
            avail = int((r.index > t).sum())
            row = {}
            for h in (1, 3, 6):
                if avail < h:
                    continue
                y = f[h]
                b, s_, a = y.reindex(x["buy"]).mean(), y.reindex(x["sell"]).mean(), y.reindex(list(x["scores"])).mean()
                row[f"{h}m"] = {"buy": round(float(b), 4), "sell": round(float(s_), 4), "industry": round(float(a), 4),
                                "buy_rel": round(float(b - a), 4), "sell_rel": round(float(s_ - a), 4), "buy_minus_sell": round(float(b - s_), 4)}
            per_list[x["as_of"]] = row or {"note": "no month completed yet"}
        out = {"lists": len(L), "first": L[0]["as_of"], "last": L[-1]["as_of"], "per_list": per_list}
        for nm, s in (("candidate", sc), ("v4_same_universe", v4.rank(axis=1, pct=True))):
            c = IN.cohort_returns(s, mask & s.notna(), r, H, Q, min_n=4)
            if not c:
                continue
            df = IN.ls_series(c, COST_BP, BORROW_BP)
            n = int(df["ls_net"].notna().sum())
            out[nm] = {"months": n, "monthly_ls_net": {str(k.date()): round(float(v), 4) for k, v in df["ls_net"].dropna().items()},
                       "monthly_buy_rel": {str(k.date()): round(float(v), 4) for k, v in df["buy_ex"].dropna().items()},
                       "monthly_sell_rel": {str(k.date()): round(float(v), 4) for k, v in df["sell_ex"].dropna().items()}}
            if len(L) >= MIN_MONTHS and n >= MIN_MONTHS:
                out[nm] |= {k: IN.stats(df[k], H) for k in ("ls_net", "buy_ex", "sell_ex")}
            if nm == "candidate":
                bench, sell = df["bench"], df["sell_ex"]
                down = bench < 0
                out[nm]["downside"] = {"months_industry_down": int(down.sum()),
                                       "sell_rel_when_industry_down": float(sell[down].mean()) if down.any() else None,
                                       "ls_when_industry_down": float(df["ls_net"][down].mean()) if down.any() else None}
                if cand == BANK:
                    st = credit_stress(df.index - pd.offsets.MonthEnd(1)).reindex(df.index - pd.offsets.MonthEnd(1))
                    st.index = df.index
                    out[nm]["by_credit_state"] = {k: {"months": int((st == v).sum()), "ls_net_mean": float(df["ls_net"][st == v].mean()) if (st == v).any() else None}
                                                  for k, v in (("spread_widening", True), ("spread_narrowing", False))}
                    out[nm]["overlay_avoid_sell_minus_industry"] = float((-(sell) * Q / (1 - Q)).mean())
        # monthly cross-sectional incremental test vs v4 (next-month return rank on both ranks)
        y = IN.forward(r, 1).rank(axis=1, pct=True)
        a, b = sc.rank(axis=1, pct=True), v4.rank(axis=1, pct=True)
        coef = []
        for t in sc.index:
            ok = a.loc[t].notna() & b.loc[t].notna() & y.loc[t].notna()
            if ok.sum() >= 8:
                X = np.column_stack([np.ones(ok.sum()), b.loc[t][ok] - 0.5, a.loc[t][ok] - 0.5])
                coef.append((t, np.linalg.lstsq(X, y.loc[t][ok].values, rcond=None)[0][2]))
        if coef:
            cs = pd.Series(dict(coef))
            out["fm_candidate_given_v4"] = {"months": len(cs), "mean": float(cs.mean()),
                                            "nw_t": IN.I.summ(cs, 1)["nw_t"] if len(L) >= MIN_MONTHS and len(cs) >= MIN_MONTHS else None}
        res[cand] = out
    (FWD / "tracking_latest.json").write_text(json.dumps(res, indent=1, default=str))
    return res


def load():
    from . import candidate as CD
    from . import membership as M
    from . import run
    P = run.build_jb(M.build())
    return P, CD.features(P)


def main(argv=None) -> int:
    act = (argv or sys.argv[1:] or ["record"])[0]
    if act == "record":
        P, F = load()
        print(json.dumps(record(P, F), indent=1))
    elif act == "track":
        from . import membership as M
        from . import run
        print(json.dumps(track(run.build_jb(M.build())), indent=1, default=str)[:4000])
    else:
        raise SystemExit("usage: python -m compass.hist.fwd_industry record|track")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
