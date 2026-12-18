"""Industry-relative factors, factor interactions, industry-specific weights and non-linear models (research only).

Question: does judging a stock against its INDUSTRY PEERS, and combining signals (rather than one factor at a time),
predict peer-relative returns better than uniform universe-wide factors?

Design (all point-in-time; decision at month end t; S&P 500 members from the validated Johnbrick panel):
  * industry = Fama-French 12 from the issuer's SEC SIC code (current SIC from EDGAR submissions: NOT point-in-time,
    a stated limitation; SIC changes for large issuers are rare)
  * features = existing factors + cash conversion, accrual / cash-flow trends, capex, net leverage, interest cover,
    EV-based value, shareholder yield, SBC, margin trend; each as a percentile rank inside its industry
  * label = 3-month forward return minus the industry mean (peer-relative), as a cross-sectional rank
  * T1 industry-relative vs universe-wide ranks (paired IC difference)
  * T2 pre-registered interactions: Fama-MacBeth rank regression y ~ a + b + a*b; the a*b coefficient is the test
    (BY-corrected within the family); then an exploratory all-pairs scan that must replicate in both halves
  * T3 industry-specific factor weights (trailing ICs per industry, shrunk to the universe) vs uniform weights
  * T4 gradient boosting, walk-forward with embargo: depth-1 (additive, no interactions) vs depth-3 (interactions)
    vs depth-3 + macro regimes; the difference between them is the value of interactions, out of sample
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import store
from . import study as ST

EXTRA_ITEMS = ["operating_income", "da", "interest_expense", "cash", "debt_combined", "dividends", "buybacks", "sbc"]
FF12 = [("NoDur", [(100, 999), (2000, 2399), (2700, 2749), (2770, 2799), (3100, 3199), (3940, 3989)]),
        ("Durbl", [(2500, 2519), (2590, 2599), (3630, 3659), (3710, 3711), (3714, 3714), (3716, 3716), (3750, 3751),
                   (3792, 3792), (3900, 3939), (3990, 3999)]),
        ("Manuf", [(2520, 2589), (2600, 2699), (2750, 2769), (3000, 3099), (3200, 3569), (3580, 3629), (3700, 3709),
                   (3712, 3713), (3715, 3715), (3717, 3749), (3752, 3791), (3793, 3799), (3830, 3839), (3860, 3899)]),
        ("Enrgy", [(1200, 1399), (2900, 2999)]), ("Chems", [(2800, 2829), (2840, 2899)]),
        ("BusEq", [(3570, 3579), (3660, 3692), (3694, 3699), (3810, 3829), (7370, 7379)]),
        ("Telcm", [(4800, 4899)]), ("Utils", [(4900, 4949)]), ("Shops", [(5000, 5999), (7200, 7299), (7600, 7699)]),
        ("Hlth", [(2830, 2839), (3693, 3693), (3840, 3859), (8000, 8099)]), ("Money", [(6000, 6999)])]


def ff12(sic) -> str | None:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return None
    for name, rng in FF12:
        if any(a <= s <= b for a, b in rng):
            return name
    return "Other"


def sic_codes(ciks: list[int]) -> dict[int, dict]:
    """EDGAR submissions -> {cik: {sic, desc}}; cached; failures are not cached"""
    import time
    import requests
    from .sec import sec_headers
    p = store.path("sec", "sic.json.gz")
    have = {int(k): v for k, v in (store.read(p) if p.exists() else {}).items()}
    todo = [c for c in ciks if c not in have]
    for i, c in enumerate(todo):
        try:
            r = requests.get(f"https://data.sec.gov/submissions/CIK{int(c):010d}.json", headers=sec_headers(), timeout=30)
            if r.status_code == 200:
                j = r.json()
                have[c] = {"sic": j.get("sic"), "desc": j.get("sicDescription")}
        except requests.RequestException:
            pass
        time.sleep(0.15)
        if i % 100 == 99:
            store.write(p, {str(k): v for k, v in have.items()})
    store.write(p, {str(k): v for k, v in have.items()})
    return have


def industries(cmap: dict, labels: list[str]) -> pd.Series:
    """label -> FF12 industry from the issuer's (last) CIK"""
    ciks = {l: int(v["cik"]) for l, v in cmap.items() if l in labels and v.get("cik")}
    sic = sic_codes(sorted(set(ciks.values())))
    return pd.Series({l: ff12(sic.get(c, {}).get("sic")) for l, c in ciks.items()}).reindex(labels)


def pit_extra(cmap: dict, tickers: list[str], me: pd.DatetimeIndex) -> pd.DataFrame:
    from . import sec as S
    p = store.path("study", "pit_extra.pkl.gz")
    if p.exists():
        t = pd.read_pickle(p)
        if set(tickers) <= set(t.attrs.get("tickers", [])) and (t.empty or t["date"].max() >= me.max()):
            return t
    rows = []
    for tk in tickers:
        v = cmap.get(tk, {})
        chain = [x["cik"] for x in v.get("predecessors", [])] + ([v["cik"]] if v.get("cik") else [])
        if not chain or not all(S.store.path("sec", f"{int(c):010d}.json.gz").exists() for c in chain):
            continue
        docs = [S.fetch(c) for c in chain]
        for d in me:
            for item, rec in S.pit_chain(docs, str(d.date()), EXTRA_ITEMS).items():
                rows.append((d, tk, item, rec["value"]))
    t = pd.DataFrame(rows, columns=["date", "ticker", "item", "value"])
    t.attrs["tickers"] = list(tickers)
    pd.to_pickle(t, p)
    return t


def extra_features(pt: pd.DataFrame, px: pd.DataFrame, f: dict, me: pd.DatetimeIndex) -> dict:
    """new features; sign convention: higher = hypothesised better"""
    val = {k: g.pivot(index="date", columns="ticker", values="value").reindex(me) for k, g in pd.concat([pt, px]).groupby("item")}
    e = pd.DataFrame(index=me)
    g = lambda k: val.get(k, e).reindex(columns=f["_mcap"].columns)  # noqa: E731
    A = g("assets").where(g("assets") > 0)
    ni, ocf, capex, rev = g("net_income"), g("ocf"), g("capex").abs(), g("revenue")
    oi, da = g("operating_income"), g("da").abs()
    debt, cash, mcap = g("debt_combined"), g("cash"), f["_mcap"]          # debt_combined is sparse: missing stays missing
    liab = g("liabilities")
    fin = f["sy"].isna() & f["ey"].notna()                                  # NONFIN_ONLY masking marks financials
    pos = lambda x: x.where(x > 0)  # noqa: E731
    out = {"fcf_conv": ((ocf - capex) / pos(ni)).clip(-3, 3), "ocf_conv": (ocf / pos(ni)).clip(-3, 5),
           "d_accruals": f["accruals"] - f["accruals"].shift(12), "d_ocf": (ocf - ocf.shift(12)) / A,
           "capex_growth": -(capex / pos(capex.shift(12)) - 1).clip(-1, 5), "capex_da": -(capex / pos(da)).clip(0, 10),
           "net_lev": -(debt - cash) / A, "cash_assets": cash / A, "int_cover": np.log1p((oi / pos(g("interest_expense"))).clip(0, 100)),
           "ebit_ev": (oi / pos(mcap + liab - cash)).where(~fin),            # EV proxy: total liabilities, non-financials
           "sh_yield": g("dividends").abs().add(g("buybacks").abs(), fill_value=0) / mcap,   # missing only if both missing
           "sbc": -(g("sbc").abs() / pos(rev)).clip(0, 1), "d_margin": (oi / pos(rev)) - (oi / pos(rev)).shift(12)}
    return out


# ---------------------------------------------------------------- industry-relative transforms
def ind_rank(x: pd.DataFrame, ind: pd.Series, mask: pd.DataFrame, min_n: int = 6) -> pd.DataFrame:
    """percentile rank within industry, centred to [-0.5, 0.5]; industries with < min_n valid names -> missing"""
    x = x.reindex_like(mask).where(mask)
    out = pd.DataFrame(np.nan, index=x.index, columns=x.columns)
    for gname, cols in ind.dropna().groupby(ind.dropna()).groups.items():
        sub = x[list(cols)]
        n = sub.notna().sum(axis=1)
        r = (sub.rank(axis=1) - 0.5).div(n, axis=0) - 0.5
        out[list(cols)] = r.where(n >= min_n, axis=0)
    return out


def uni_rank(x: pd.DataFrame, mask: pd.DataFrame) -> pd.DataFrame:
    x = x.reindex_like(mask).where(mask)
    n = x.notna().sum(axis=1)
    return (x.rank(axis=1) - 0.5).div(n, axis=0) - 0.5


def ind_relative(lab: pd.DataFrame, ind: pd.Series, min_n: int = 6) -> pd.DataFrame:
    out = pd.DataFrame(np.nan, index=lab.index, columns=lab.columns)
    for gname, cols in ind.dropna().groupby(ind.dropna()).groups.items():
        sub = lab[list(cols)]
        n = sub.notna().sum(axis=1)
        out[list(cols)] = sub.sub(sub.mean(axis=1), axis=0).where(n >= min_n, axis=0)
    return out


# ---------------------------------------------------------------- statistics
def ic(score: pd.DataFrame, lab: pd.DataFrame, start: str, min_n: int = 100) -> pd.Series:
    from ..research import ic_series
    return ic_series(score, lab, min_n=min_n).loc[start:]


def summ(s: pd.Series, lag: int) -> dict:
    s = s.dropna()
    t = ST.nw_t(s, lag)
    return {"months": len(s), "mean": float(s.mean()) if len(s) else None, "nw_t": t, "p": ST.p_two_sided(t)}


def fm_interaction(a: pd.DataFrame, b: pd.DataFrame, y: pd.DataFrame, start: str, min_n: int = 100) -> pd.DataFrame:
    """monthly cross-sectional OLS of y (centred rank within the month) on a, b, a*b (centred ranks); coefficient series"""
    a, b, y = (x.loc[start:] for x in (a, b, y))
    A, B, Y = a.values, b.values.astype(float), y.reindex_like(a).values
    rows, idx = [], []
    for i in range(len(a)):
        ok = ~(np.isnan(A[i]) | np.isnan(B[i]) | np.isnan(Y[i]))
        n = ok.sum()
        if n < min_n:
            continue
        yr = (pd.Series(Y[i, ok]).rank().values - 0.5) / n - 0.5
        u, v = A[i, ok], B[i, ok]
        X = np.column_stack([np.ones(n), u, v, u * v])
        rows.append(np.linalg.lstsq(X, yr, rcond=None)[0][1:])
        idx.append(a.index[i])
    return pd.DataFrame(rows, index=idx, columns=["a", "b", "ab"])


def by_q(p: dict) -> dict:
    return ST.by({k: v for k, v in p.items() if v is not None})


# ---------------------------------------------------------------- portfolio (industry-neutral top quintile)
def portfolio(score: pd.DataFrame, ind: pd.Series, mask: pd.DataFrame, rets: pd.DataFrame, delist: dict,
              start: str, K: int = 3, q: float = 0.2) -> dict:
    """long the top quintile WITHIN each industry, equal weight, K-month staggered; vs equal-weight universe"""
    from ..btaudit import cost_runs, simulate_pit
    dates = [d for d in score.index if d >= pd.Timestamp(start) and score.loc[d].notna().sum() >= 100]
    top, bench = {}, {}
    for d in dates:
        s = score.loc[d][mask.loc[d].reindex(score.columns, fill_value=False)].dropna()
        pick = []
        for gname, idx in s.groupby(ind.reindex(s.index)).groups.items():
            x = s[idx]
            pick += list(x[x >= x.quantile(1 - q)].index)
        top[d] = {t: 1 / len(pick) for t in pick}
        m = mask.loc[d]
        bench[d] = {t: 1 / m.sum() for t in m.index[m]}
    if not dates:
        return {}
    R = rets.loc[(rets.index >= dates[0]) & (rets.index <= dates[-1] + pd.offsets.MonthEnd(1))]
    out = {}
    for mode in ("last_price", "minus_100"):
        sl = simulate_pit(ST._staggered(top, dates, K, delist), R, delist, mode, 0.0)
        sb = simulate_pit(ST._staggered(bench, dates, K, delist), R, delist, mode, 0.0)
        ex = sl["returns"]["gross"] - sb["returns"]["gross"]
        out[mode] = {"long": sl["metrics"], "benchmark_ew": sb["metrics"], "excess_ann": float(ex.mean() * 12),
                     "excess_ci95": ST.block_bootstrap_ci(ex), "tracking_error": float(ex.std() * math.sqrt(12)),
                     "info_ratio": float(ex.mean() / ex.std() * math.sqrt(12)) if ex.std() > 0 else None,
                     "costs": cost_runs(sl["returns"]["gross"], sl["returns"]["turnover"]),
                     "avg_turnover": float(sl["returns"]["turnover"].mean())}
    return out


# ---------------------------------------------------------------- T4 gradient boosting
def gbm_walk_forward(X: dict, y: pd.DataFrame, mask: pd.DataFrame, extra: pd.DataFrame | None, first_test: str,
                     depth: int, h: int = 3, seed: int = 1) -> tuple[pd.DataFrame, dict]:
    """annual refits; training labels must be realised before the test year starts (h-month embargo)"""
    import lightgbm as lgb
    names = list(X)
    dates = y.index
    long = []
    for t in dates:
        m = mask.loc[t]
        cols = m.index[m]
        df = pd.DataFrame({k: X[k].loc[t, cols] for k in names})
        if extra is not None:
            for c in extra.columns:
                df[c] = extra.loc[t, c]
        df["y"] = y.loc[t, cols]
        df["date"], df["ticker"] = t, cols
        long.append(df)
    D = pd.concat(long, ignore_index=True)
    feats = [c for c in D.columns if c not in ("y", "date", "ticker")]
    pred = pd.DataFrame(np.nan, index=dates, columns=mask.columns)
    gain = pd.Series(0.0, index=feats)
    pairs: dict = {}
    for yr in range(pd.Timestamp(first_test).year, dates[-1].year + 1):
        t0 = pd.Timestamp(f"{yr}-01-01")
        cut = t0 - pd.offsets.MonthEnd(h + 1)                       # label of month <= cut is known by t0
        tr = D[(D["date"] <= cut) & D["y"].notna()]
        te = D[(D["date"] >= t0) & (D["date"] < pd.Timestamp(f"{yr + 1}-01-01"))]
        if len(tr) < 20000 or te.empty:
            continue
        prm = {"objective": "regression", "learning_rate": 0.03, "max_depth": depth, "num_leaves": 2 ** depth,
               "min_data_in_leaf": 500, "bagging_fraction": 0.7, "bagging_freq": 1, "feature_fraction": 0.7,
               "lambda_l2": 5.0, "seed": seed, "verbose": -1, "num_threads": 2}
        booster = lgb.train(prm, lgb.Dataset(tr[feats], tr["y"]), num_boost_round=300)
        p = booster.predict(te[feats])
        for (d, tk), v in zip(zip(te["date"], te["ticker"]), p):
            pred.at[d, tk] = v
        gain += pd.Series(booster.feature_importance("gain"), index=feats)
        if depth > 1:
            for tree in booster.dump_model()["tree_info"]:
                _pairs(tree["tree_structure"], feats, pairs)
    top_pairs = sorted(pairs.items(), key=lambda kv: -kv[1])[:15]
    return pred, {"gain_share": (gain / gain.sum()).sort_values(ascending=False).round(4).head(15).to_dict(),
                  "top_parent_child_splits": [{"pair": list(k), "gain": round(v, 2)} for k, v in top_pairs]}


def _pairs(node: dict, feats: list, acc: dict, parent: str | None = None) -> None:
    if "split_feature" not in node:
        return
    f = feats[node["split_feature"]]
    if parent is not None and parent != f:
        k = tuple(sorted((parent, f)))
        acc[k] = acc.get(k, 0.0) + float(node.get("split_gain", 0.0))
    _pairs(node.get("left_child", {}), feats, acc, f)
    _pairs(node.get("right_child", {}), feats, acc, f)


# ---------------------------------------------------------------- the study
HYPOTHESES = {   # (a, b, expected sign of the a*b coefficient, rationale)
    "H1_earnings_backed_by_cash": ("ey", "fcf_conv", +1, "earnings yield matters more when earnings convert to free cash flow"),
    "H2_accrual_deterioration_x_weak_ocf": ("d_accruals", "d_ocf", +1, "rising accruals hurt most when operating cash flow is also weakening"),
    "H3_value_x_momentum": ("ebit_ev", "mom_12_1", +1, "cheap stocks with positive price momentum (not value traps)"),
    "H4_value_x_quality": ("ebit_ev", "gpa", +1, "cheap and profitable beats cheap and unprofitable"),
    "H5_capex_growth_x_fcf": ("capex_growth", "fcfy", +1, "capex expansion is penalised most when free cash flow is weak"),
    "H6_momentum_x_earnings_momentum": ("mom_12_1", "earn_mom", +1, "price momentum confirmed by fundamental momentum"),
    "H7_leverage_x_interest_cover": ("leverage", "int_cover", -1, "high leverage matters only when interest cover is thin"),
    "H8_issuance_x_accruals": ("issuance", "accruals", +1, "equity issuance plus aggressive accruals (earnings management before issuance)"),
}
AGREE = ["ebit_ev", "gpa", "mom_12_1", "accruals", "asset_growth", "issuance", "fcf_conv"]


def run(P: dict, start: str = "2011-07-01", h: int = 3, first_test: str = "2016-01-01") -> dict:
    from . import macro as MA
    uni, me = P["uni"], P["me"]
    pt = ST.pit_table(P["cmap"], P["ever"], me)
    raw = ST.price_factors(P["adj"], me) | ST.fundamental_factors(pt, P["close"], P["adj"], me)
    raw = {k: v.reindex(columns=uni.columns) for k, v in raw.items()}
    px = pit_extra(P["cmap"], P["ever"], me)
    raw |= {k: v.reindex(columns=uni.columns) for k, v in extra_features(pt, px, raw, me).items()}
    mcap = raw.pop("_mcap")
    ind = industries(P["cmap"], list(uni.columns))
    mask = uni & ind.reindex(uni.columns).notna().values[None, :]
    fwd = ST.forward_returns(P["rets"], P["delist"], h).reindex(index=me, columns=uni.columns).where(mask)
    y = ind_relative(fwd, ind)
    R_ind = {k: ind_rank(v, ind, mask) for k, v in raw.items()}
    R_uni = {k: uni_rank(v, mask) for k, v in raw.items()}
    lag = h - 1
    res = {"generated": pd.Timestamp.now(tz="UTC").isoformat(), "research_only": True, "horizon_months": h,
           "label": f"{h}-month forward return minus FF12 industry mean", "decision_start": start,
           "industry_counts_latest": ind[mask.iloc[-1].values].value_counts().to_dict(),
           "industry_unclassified_labels": int(ind.isna().sum())}
    # T1 industry-relative vs universe ranks
    t1, pv = {}, {}
    for k in raw:
        a, b = ic(R_ind[k], y, start), ic(R_uni[k], y, start)
        d = (a - b).dropna()
        t1[k] = {"ind_rel": summ(a, lag), "universe": summ(b, lag), "diff": summ(d, lag),
                 "universe_rank_vs_raw_return": summ(ic(R_uni[k], fwd, start), lag)}
        pv[k] = t1[k]["ind_rel"]["p"]
    q = by_q(pv)
    for k in t1:
        t1[k]["ind_rel"]["q_by"] = q.get(k)
    res["T1_industry_relative"] = t1
    # T2 interactions
    t2, pv = {}, {}
    for name, (a, b, sign, why) in HYPOTHESES.items():
        c = fm_interaction(R_ind[a], R_ind[b], y, start)
        s = summ(c["ab"], lag)
        t2[name] = {"a": a, "b": b, "expected_sign": sign, "why": why, "interaction": s,
                    "main_a": summ(c["a"], lag), "main_b": summ(c["b"], lag),
                    "first_half": summ(c["ab"].loc[:"2018-12"], lag), "second_half": summ(c["ab"].loc["2019-01":], lag)}
        pv[name] = s["p"]
    q = by_q(pv)
    for k in t2:
        t2[k]["interaction"]["q_by"] = q.get(k)
    # agreement count: how many independent signals are in the top vs bottom industry tercile
    up = sum((R_ind[k] > 1 / 6).astype(float).where(R_ind[k].notna()) for k in AGREE)
    dn = sum((R_ind[k] < -1 / 6).astype(float).where(R_ind[k].notna()) for k in AGREE)
    agree = (up - dn)
    eq = sum(R_ind[k] for k in AGREE) / len(AGREE)
    t2["H9_signal_agreement_count"] = {"signals": AGREE, "ic_count": summ(ic(agree, y, start), lag),
                                       "ic_equal_weight_rank_average": summ(ic(eq, y, start), lag),
                                       "count_minus_average": summ((ic(agree, y, start) - ic(eq, y, start)).dropna(), lag)}
    res["T2_interactions"] = t2
    # exploratory scan of all pairs (BY over all; must replicate with the same sign in both halves)
    keys = [k for k in raw if R_ind[k].loc[start:].notna().sum(axis=1).median() >= 150]
    scan, pv = {}, {}
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            c = fm_interaction(R_ind[a], R_ind[b], y, start)["ab"]
            s, s1, s2 = summ(c, lag), summ(c.loc[:"2018-12"], lag), summ(c.loc["2019-01":], lag)
            scan[f"{a}*{b}"] = {"mean": s["mean"], "t": s["nw_t"], "t_first": s1["nw_t"], "t_second": s2["nw_t"]}
            pv[f"{a}*{b}"] = s["p"]
    q = by_q(pv)
    for k in scan:
        scan[k]["q_by"] = q.get(k)
    rep = {k: v for k, v in scan.items() if v["t_first"] and v["t_second"] and np.sign(v["t_first"]) == np.sign(v["t_second"])
           and min(abs(v["t_first"]), abs(v["t_second"])) >= 1.5}
    res["T2b_pair_scan"] = {"pairs_tested": len(scan), "features": keys, "by_q_below_0_10": [k for k, v in scan.items() if (v["q_by"] or 1) < 0.10],
                            "replicated_both_halves_t_ge_1_5": dict(sorted(rep.items(), key=lambda kv: -abs(kv[1]["t"]))),
                            "top10_by_abs_t": dict(sorted(scan.items(), key=lambda kv: -abs(kv[1]["t"] or 0))[:10])}
    # regime conditioning of industry-relative ICs
    reg = MA.regimes(MA.state(MA.load(), MA.vintages(me), me))
    res["T2c_regime_conditional_ic"] = {}
    pv = {}
    for k in keys:
        s = ic(R_ind[k], y, start)
        for r in reg.columns:
            x = MA.regime_ic(s, reg[r], h)
            res["T2c_regime_conditional_ic"][f"{k}|{r}"] = x
            pv[f"{k}|{r}"] = ST.p_two_sided(x.get("t_diff"))
    q = by_q(pv)
    res["T2c_regime_by_q_below_0_10"] = [k for k, v in q.items() if v < 0.10]
    # T3 industry-specific vs uniform weights, walk-forward (weights from ICs whose labels are realised before t)
    base = [k for k in keys if not k.startswith("_")]
    icm = {k: (lambda R: R)(R_ind[k]) for k in base}
    lab_known = y.shift(h)                                        # label of t-h is realised at t
    ic_hist = {k: ic(icm[k].shift(h), lab_known, "2009-01-01", min_n=100) for k in base}
    ic_ind = {}
    for gname, cols in ind.dropna().groupby(ind.dropna()).groups.items():
        cols = list(cols)
        ic_ind[gname] = {k: ic(icm[k][cols].shift(h), lab_known[cols], "2009-01-01", min_n=6) for k in base}
    comp_u = pd.DataFrame(np.nan, index=me, columns=uni.columns)
    comp_i = comp_u.copy()
    for t in me[me >= pd.Timestamp(first_test)]:
        w_u = pd.Series({k: ic_hist[k].loc[:t].tail(60).mean() for k in base}).fillna(0)
        comp_u.loc[t] = sum(icm[k].loc[t].fillna(0) * w_u[k] for k in base)
        for gname, cols in ind.dropna().groupby(ind.dropna()).groups.items():
            cols = list(cols)
            w_g = pd.Series({k: ic_ind[gname][k].loc[:t].tail(60).mean() for k in base}).fillna(0)
            n = pd.Series({k: ic_ind[gname][k].loc[:t].tail(60).notna().sum() for k in base})
            lam = n / (n + 120.0)                                 # shrinkage toward the universe weight
            w = lam * w_g + (1 - lam) * w_u
            comp_i.loc[t, cols] = sum(icm[k].loc[t, cols].fillna(0) * w[k] for k in base)
    comp_u, comp_i = comp_u.where(mask), comp_i.where(mask)
    a, b = ic(comp_i, y, first_test), ic(comp_u, y, first_test)
    res["T3_industry_specific_weights"] = {"uniform_ic_weighted": summ(b, lag), "industry_specific_shrunk": summ(a, lag),
                                           "diff": summ((a - b).dropna(), lag), "shrinkage": "n/(n+120) toward universe IC weight, trailing 60 months"}
    # T4 gradient boosting: additive vs interactions vs interactions + regimes + industry
    X = {k: R_ind[k] for k in base}
    yr = y.rank(axis=1, pct=True) - 0.5
    regx = reg.reindex(me).astype(float)
    t4 = {}
    preds = {}
    for name, depth, extra in (("additive_depth1", 1, None), ("interactions_depth3", 3, None), ("interactions_plus_regimes", 3, regx)):
        p, info = gbm_walk_forward(X, yr, mask, extra, first_test, depth, h)
        preds[name] = p.where(mask)
        t4[name] = {"ic": summ(ic(preds[name], y, first_test), lag), **info}
    t4["linear_ic_weighted_composite"] = {"ic": summ(b, lag)}
    t4["interactions_minus_additive"] = summ((ic(preds["interactions_depth3"], y, first_test) - ic(preds["additive_depth1"], y, first_test)).dropna(), lag)
    t4["regimes_minus_interactions"] = summ((ic(preds["interactions_plus_regimes"], y, first_test) - ic(preds["interactions_depth3"], y, first_test)).dropna(), lag)
    t4["additive_minus_linear"] = summ((ic(preds["additive_depth1"], y, first_test) - b).dropna(), lag)
    res["T4_gbm"] = t4
    # portfolios (industry-neutral top quintile, 3-month staggered) for the main candidates
    res["portfolios"] = {k: portfolio(s, ind, mask, P["rets"], P["delist"], first_test, K=h)
                         for k, s in (("linear_composite", comp_u), ("industry_weights", comp_i), ("gbm_additive", preds["additive_depth1"]),
                                      ("gbm_interactions", preds["interactions_depth3"]), ("gbm_interactions_regimes", preds["interactions_plus_regimes"]),
                                      ("agreement_count", agree.where(mask)))}
    return res
