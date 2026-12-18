"""Post-v4 research programme (research only; frozen v3/v4 and their forward tests are never touched).

One evaluation harness for every new signal: coverage, IC (two halves), incremental value over the v4 blend
(Fama-MacBeth on v4 rank + signal rank), BUY-side and SELL-side effects inside the v4 lists, and use as an
exclusion filter. Every primary test is registered for multiple-testing control (Holm, BH).
Sign convention for every signal: higher = hypothesised better.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import interact as I
from . import store
from . import study as ST

MORE = ["receivables", "inventory", "cost_of_revenue", "eps_diluted", "payables", "rnd", "goodwill", "nonaccrual_loans",
        "loans", "provision", "net_charge_offs", "cet1_ratio", "tier1_ratio", "claims", "acquisition_costs",
        "other_underwriting_expense", "investment_income", "rpo", "shares_diluted", "net_income"]
REGISTRY: list[dict] = []


# ---------------------------------------------------------------- data (cached, built from existing caches only)
def pit_more(P: dict) -> pd.DataFrame:
    """point-in-time values of MORE items (+ '_filed' = days since the latest filing that changed net income)"""
    from . import sec as S
    p = store.path("study", "pit_more.pkl.gz")
    me = P["me"]
    if p.exists():
        t = pd.read_pickle(p)
        if t["date"].max() >= me.max():
            return t
    rows = []
    for tk in P["ever"]:
        v = P["cmap"].get(tk, {})
        chain = [x["cik"] for x in v.get("predecessors", [])] + ([v["cik"]] if v.get("cik") else [])
        if not chain or not all(S.store.path("sec", f"{int(c):010d}.json.gz").exists() for c in chain):
            continue
        docs = [S.fetch(c) for c in chain]
        for d in me:
            for item, rec in S.pit_chain(docs, str(d.date()), MORE).items():
                rows.append((d, tk, item, rec["value"]))
                if item == "net_income" and rec.get("filed"):
                    rows.append((d, tk, "_filed_age", float((d - pd.Timestamp(rec["filed"])).days)))
    t = pd.DataFrame(rows, columns=["date", "ticker", "item", "value"])
    pd.to_pickle(t, p)
    return t


def dollar_volume(P: dict) -> pd.DataFrame:
    """median daily dollar volume over the 63 trading days to each month end (split-adjusted close x volume)"""
    p = store.path("study", "dvol.pkl.gz")
    if p.exists():
        d = pd.read_pickle(p)
        if d.index.max() >= P["me"].max():
            return d
    from .xsource import jb_dir
    df = pd.read_parquet(jb_dir() / "prices.parquet", columns=["date", "ticker", "close", "volume"])
    df = df[df.ticker.isin(P["uni"].columns)]
    dv = (df["close"] * df["volume"]).where(df["volume"] > 0)
    w = df.assign(dv=dv).pivot(index="date", columns="ticker", values="dv").sort_index()
    w.index = pd.to_datetime(w.index)
    m = w.rolling(63, min_periods=40).median()
    out = m.reindex(P["me"], method="ffill").reindex(columns=P["uni"].columns)
    pd.to_pickle(out, p)
    return out


def wide(t: pd.DataFrame, me, cols) -> dict:
    return {k: g.pivot_table(index="date", columns="ticker", values="value", aggfunc="last").reindex(index=me, columns=cols)
            for k, g in t.groupby("item")}


# ---------------------------------------------------------------- evaluation harness
def _rank(x: pd.DataFrame) -> pd.DataFrame:
    return x.rank(axis=1, pct=True)


def fm_incremental(base: pd.DataFrame, sig: pd.DataFrame, y: pd.DataFrame, start: str, min_n: int) -> pd.Series:
    """monthly OLS of rank(y) on [1, rank(base), rank(sig)]; returns the signal coefficient series"""
    out = {}
    for d in y.index[y.index >= pd.Timestamp(start)]:
        j = pd.concat([base.loc[d], sig.loc[d], y.loc[d]], axis=1, keys=["b", "s", "y"]).dropna()
        if len(j) < min_n:
            continue
        r = j.rank(pct=True) - 0.5
        X = np.column_stack([np.ones(len(r)), r["b"], r["s"]])
        out[d] = np.linalg.lstsq(X, r["y"].values, rcond=None)[0][2]
    return pd.Series(out, dtype=float)


def _inside(score: pd.DataFrame, sig: pd.DataFrame, r1: pd.DataFrame, mask: pd.DataFrame, start: str, side: str,
            q: float = 0.2) -> pd.Series:
    """inside the v4 BUY (or SELL) list: next-month return of the signal's better half minus its worse half"""
    out = {}
    for d in score.index[score.index >= pd.Timestamp(start)]:
        s = score.loc[d].where(mask.loc[d]).dropna()
        if len(s) < 100:
            continue
        L = s[s >= s.quantile(1 - q)].index if side == "buy" else s[s <= s.quantile(q)].index
        j = pd.concat([sig.loc[d, L], r1.loc[d, L]], axis=1, keys=["s", "r"]).dropna()
        if len(j) < 10:
            continue
        m = j["s"].median()
        out[d] = j.loc[j["s"] > m, "r"].mean() - j.loc[j["s"] <= m, "r"].mean()
    return pd.Series(out, dtype=float)


def _filter(score, sig, r1, mask, start, cut=0.1, q=0.2) -> dict:
    """v4 BUY list minus names in the signal's worst decile ('danger'); danger names vs the universe"""
    diff, dang, n_ex = {}, {}, []
    for d in score.index[score.index >= pd.Timestamp(start)]:
        s = score.loc[d].where(mask.loc[d]).dropna()
        if len(s) < 100:
            continue
        g = sig.loc[d].where(mask.loc[d]).dropna()
        bad = g[g <= g.quantile(cut)].index if len(g) >= 30 else pd.Index([])
        B = s[s >= s.quantile(1 - q)].index
        keep = B.difference(bad)
        rb, rk = r1.loc[d, B].mean(), r1.loc[d, keep].mean()
        diff[d], n_ex = rk - rb, n_ex + [len(B) - len(keep)]
        if len(bad):
            dang[d] = r1.loc[d, bad].mean() - r1.loc[d, s.index].mean()
    a, b = pd.Series(diff, dtype=float), pd.Series(dang, dtype=float)
    return {"buy_ex_danger_minus_buy_ann": float(a.mean() * 12), "t": I.summ(a, 0)["nw_t"], "avg_buys_removed": float(np.mean(n_ex)) if n_ex else 0.0,
            "danger_minus_universe_ann": float(b.mean() * 12), "danger_t": I.summ(b, 0)["nw_t"]}


def evaluate(name: str, raw: pd.DataFrame, B: dict, scope: pd.DataFrame | None = None, family: str = "", primary: bool = True,
             rank_within: str = "industry") -> dict:
    """B: {'F','v4','y3','r1'}; raw: signal (higher = better); scope: optional boolean subset (industry-specific)"""
    F = B["F"]
    mask = F["mask"] if scope is None else (F["mask"] & scope.reindex_like(F["mask"]).fillna(False).astype(bool))
    x = raw.reindex_like(mask).where(mask)
    sig = I.ind_rank(x, F["ind"], mask) if rank_within == "industry" else _rank(x)
    n = sig.notna().sum(axis=1)
    min_n = 100 if scope is None else 12
    ok = n[n >= min_n]
    res = {"family": family, "coverage_median_names_2016": float(n.loc["2016":].median()),
           "first_month": str(ok.index[0].date()) if len(ok) else None, "months_usable": int(len(ok))}
    if len(ok) < 24:
        res["verdict"] = "insufficient coverage"
        return res
    y3 = B["y3"].where(mask)
    ic_all = I.ic(sig, y3, "2011-07-01", min_n)
    res["ic_3m"] = I.summ(ic_all, 2)
    res["ic_3m_2011_2018"] = I.summ(ic_all.loc[:"2018-12"], 2) if len(ic_all.loc[:"2018-12"]) > 12 else None
    res["ic_3m_2019_2026"] = I.summ(ic_all.loc["2019-01":], 2) if len(ic_all.loc["2019-01":]) > 12 else None
    inc = fm_incremental(B["v4"].where(mask), sig, y3, "2016-01-01", min_n)
    res["incremental_over_v4"] = I.summ(inc, 2) | {"months": int(len(inc))}
    if scope is None:
        res["inside_buy_better_half_minus_worse_ann"] = I.summ(_inside(B["v4"], sig, B["r1"], mask, "2016-01-01", "buy") * 12, 0)
        res["inside_sell_better_half_minus_worse_ann"] = I.summ(_inside(B["v4"], sig, B["r1"], mask, "2016-01-01", "sell") * 12, 0)
        res["as_filter"] = _filter(B["v4"], sig, B["r1"], mask, "2016-01-01")
    t = res["incremental_over_v4"].get("nw_t")
    if primary and t is not None and np.isfinite(t):
        from scipy.stats import norm
        REGISTRY.append({"test": f"{name}: incremental over v4", "t": float(t), "p": float(2 * norm.sf(abs(t)))})
    return res


def multiple_testing(reg: list[dict]) -> dict:
    p = np.array([r["p"] for r in reg])
    m = len(p)
    if not m:
        return {}
    o = np.argsort(p)
    holm = np.minimum(1, np.maximum.accumulate((m - np.arange(m)) * p[o]))
    bh = np.minimum(1, np.minimum.accumulate(((m / np.arange(1, m + 1)) * p[o])[::-1])[::-1])
    out = {}
    for k, i in enumerate(o):
        out[reg[i]["test"]] = {"t": round(reg[i]["t"], 2), "p": float(p[i]), "holm": float(holm[k]), "bh_q": float(bh[k])}
    return {"hypotheses": m, "tests": out}


def base(P: dict, F: dict, v4: pd.DataFrame) -> dict:
    fwd3 = ST.forward_returns(P["rets"], P["delist"], 3).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    r1 = ST.forward_returns(P["rets"], P["delist"], 1).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    return {"F": F, "v4": v4, "y3": I.ind_relative(fwd3, F["ind"]), "r1": r1}


# ---------------------------------------------------------------- model variants (walk-forward, same scheme as v4)
def walk_forward(X: dict, F: dict, y: pd.DataFrame, objective: str = "regression", mono_sign: int = 1,
                 train_filter: pd.DataFrame | None = None, first_test: str = "2016-01-01", h: int = 3,
                 mono: dict | None = None) -> pd.DataFrame:
    """v4 scheme (yearly refits, h+1 month embargo, data from 2011-07); objective 'binary' for BUY/SELL event models;
    mono_sign = -1 flips the established signs (a model of the probability of a BAD outcome); train_filter restricts
    training rows (e.g. one size tercile) while predictions are made for the same subset"""
    from . import candidate as C
    feats = sorted(X)
    mask = F["mask"] if train_filter is None else (F["mask"] & train_filter.reindex_like(F["mask"]).fillna(False).astype(bool))
    D = C._long(X, mask, feats, y)
    prm = dict(C.V4_PARAMS, objective=objective)
    mono = C.MONO if mono is None else mono
    arr = np.full(mask.shape, np.nan)
    pos = {d: i for i, d in enumerate(mask.index)}
    for yr in range(pd.Timestamp(first_test).year, mask.index[-1].year + 1):
        t0 = pd.Timestamp(f"{yr}-01-01")
        tr = D[(D["date"] <= t0 - pd.offsets.MonthEnd(h + 1)) & (D["date"] >= pd.Timestamp("2011-07-01")) & D["y"].notna()]
        te = D[(D["date"] >= t0) & (D["date"] < pd.Timestamp(f"{yr + 1}-01-01"))]
        if len(tr) < 5000 or te.empty:
            continue
        import lightgbm as lgb
        p = dict(prm, monotone_constraints=[mono_sign * mono.get(f, 0) for f in feats], monotone_constraints_method="advanced")
        b = lgb.train(p, lgb.Dataset(tr[feats], tr["y"]), num_boost_round=C.V4_ROUNDS)
        arr[[pos[d] for d in te["date"]], te["col"].values] = b.predict(te[feats])
    return pd.DataFrame(arr, index=mask.index, columns=mask.columns).where(mask)


# ---------------------------------------------------------------- portfolio engine
def lists(score: pd.DataFrame, mask: pd.DataFrame, start: str, q: float = 0.2, buffer: float = 0.0,
          exclude: pd.DataFrame | None = None, side: str = "buy") -> dict:
    """{date: [names]}; buffer > 0: a held name stays while it is within the top q + buffer (cuts turnover);
    exclude: boolean frame of names that may not be bought (e.g. a danger filter)"""
    out, held = {}, set()
    for d in score.index[score.index >= pd.Timestamp(start)]:
        s = score.loc[d].where(mask.loc[d]).dropna()
        if len(s) < 30:
            continue
        r = s.rank(pct=True) if side == "buy" else 1 - s.rank(pct=True) + 1 / len(s)
        if exclude is not None:
            ex = exclude.loc[d].reindex(r.index).fillna(False).astype(bool)
            r = r.where(~ex)
        n_target = int(round(q * len(s)))
        order = list(r.dropna().sort_values(ascending=False).index)
        if buffer > 0:
            stay = [t for t in order if t in held and r[t] >= 1 - q - buffer][:n_target]   # held names inside the buffer
            cur = stay + [t for t in order if t not in set(stay)][:n_target - len(stay)]
        else:
            cur = order[:n_target]
        out[d], held = cur, set(cur)
    return out


def weights(L: dict, how: str = "equal", vol: pd.DataFrame | None = None, cap: float = 0.03) -> dict:
    W = {}
    for d, names in L.items():
        if not names:
            continue
        if how == "inv_vol" and vol is not None:
            v = vol.loc[d].reindex(names)
            w = (1 / v).where(v > 0)
            w = w.fillna(w.median() if w.notna().any() else 1.0)
            w = (w / w.sum()).clip(upper=cap)
            w = w / w.sum()
            W[d] = w.to_dict()
        else:
            W[d] = {t: 1 / len(names) for t in names}
    return W


def run_pf(W: dict, P: dict, mode: str = "last_price", cost_bp: float | pd.DataFrame = 0.0) -> pd.DataFrame:
    """monthly gross, turnover and net returns (net = gross - turnover x cost)"""
    from ..btaudit import simulate_pit
    dates = sorted(W)
    R = P["rets"].loc[(P["rets"].index >= dates[0]) & (P["rets"].index <= dates[-1] + pd.offsets.MonthEnd(1))]
    sim = simulate_pit(W, R, P["delist"], mode, 0.0)["returns"]
    out = pd.DataFrame({"gross": sim["gross"], "turnover": sim["turnover"].fillna(0)})
    out["net"] = out["gross"] - out["turnover"] * (cost_bp if np.isscalar(cost_bp) else 0) / 1e4
    return out


def summary(r: pd.Series, P: dict) -> dict:
    from . import candidate as C
    sp, rf = C.sp500_tr(P["me"]), C.tbill(P["me"])
    p = C.perf(r, rf, sp)
    ex = (r - rf.reindex(r.index).fillna(0))
    dd = ex[ex < 0]
    p["downside_dev"] = float(np.sqrt((dd ** 2).sum() / len(ex)) * np.sqrt(12)) if len(ex) else None
    return p


def yearly(series: dict, P: dict) -> dict:
    from . import candidate as C
    df = pd.DataFrame(series)
    df["sp500_tr"] = C.sp500_tr(P["me"]).reindex(df.index)
    return {str(y): {k: round(float((1 + g[k]).prod() - 1), 4) for k in df.columns} for y, g in df.groupby(df.index.year)}


# ---------------------------------------------------------------- batch 1 signals (existing caches only)
def sic_by_label(P: dict) -> pd.Series:
    sic = {int(k): v for k, v in store.read(store.path("sec", "sic.json.gz")).items()}
    out = {}
    for t in P["uni"].columns:
        c = (P["cmap"].get(t) or {}).get("cik")
        s = (sic.get(int(c)) or {}).get("sic") if c else None
        out[t] = int(s) if s not in (None, "") else np.nan
    return pd.Series(out)


def scopes(P: dict, F: dict) -> dict:
    sic = sic_by_label(P)
    m = F["mask"]
    row = lambda cond: pd.DataFrame(np.repeat(cond.reindex(m.columns).fillna(False).values[None, :], len(m), 0),  # noqa: E731
                                    index=m.index, columns=m.columns)
    return {"banks": row(sic.between(6020, 6036) | sic.isin([6021, 6022, 6029, 6035, 6036, 6099, 6111, 6199])),
            "insurers": row(sic.between(6311, 6411)),
            "reits": row(sic.isin([6798])),
            "software": row(sic.between(7370, 7379)),
            "semis": row(sic.isin([3674, 3559])),
            "energy": row(sic.isin([1311, 1381, 1382, 1389, 2911, 4922, 4923, 5171, 5172, 4610, 4612, 4613]))}


def batch1_signals(P: dict, F: dict) -> dict:
    me, cols = P["me"], P["uni"].columns
    W = wide(pd.read_pickle(store.path("study", "pit_table.pkl.gz")), me, cols) | wide(pit_more(P), me, cols)
    px = P["close"].reindex(me, method="ffill").reindex(columns=cols)
    g = lambda k: W.get(k, pd.DataFrame(index=me, columns=cols, dtype=float))  # noqa: E731
    pos = lambda x: x.where(x > 0)  # noqa: E731
    rev, cogs, ar, inv, eps = pos(g("revenue")), pos(g("cost_of_revenue")), g("receivables"), g("inventory"), g("eps_diluted")
    yoy = lambda x: x / x.shift(12).where(x.shift(12) > 0) - 1  # noqa: E731
    dso, dio = ar / rev * 365, inv / cogs * 365
    deps = eps - eps.shift(3)
    S = {"dso_change": -(dso - dso.shift(12)), "dio_change": -(dio - dio.shift(12)),
         "receivables_vs_sales_growth": -(yoy(ar) - yoy(rev)), "inventory_vs_cogs_growth": -(yoy(inv) - yoy(cogs)),
         "earnings_surprise_price": deps / px.where(px > 0),
         "earnings_surprise_std": deps / deps.rolling(36, min_periods=18).std().where(lambda v: v > 0)}
    loans = pos(g("loans"))
    npl = g("nonaccrual_loans") / loans
    prem = pos(g("premiums"))
    lr = g("claims") / prem
    comb = (g("claims") + g("acquisition_costs").fillna(0) + g("other_underwriting_expense").fillna(0)) / prem
    IND = {"bank_npl_change": (-(npl - npl.shift(12)), "banks"), "bank_provision_to_loans": (-g("provision") / loans, "banks"),
           "bank_charge_offs_to_loans": (-g("net_charge_offs").abs() / loans, "banks"), "bank_cet1": (g("cet1_ratio"), "banks"),
           "ins_loss_ratio": (-lr, "insurers"), "ins_loss_ratio_change": (-(lr - lr.shift(12)), "insurers"),
           "ins_combined_ratio": (-comb, "insurers"),
           "sw_rpo_vs_revenue_growth": (yoy(g("rpo")) - yoy(rev), "software"), "sw_dso_change": (S["dso_change"], "software"),
           "semi_dio_change": (S["dio_change"], "semis"), "semi_inventory_vs_cogs": (S["inventory_vs_cogs_growth"], "semis")}
    return {"general": S, "industry": IND, "raw": {"dso": dso, "dio": dio, "npl": npl, "loss_ratio": lr}}


# ---------------------------------------------------------------- conditional momentum
def market_states(P: dict, F: dict) -> pd.DataFrame:
    """decision-time market states from the equal-weight universe (known at t): bear = 24m return < 0 (v4 rule),
    rebound = bear and last 3m > 0 (Daniel-Moskowitz crash state), high_vol = 6m realised vol in the top third so far"""
    uni = P["uni"]
    ew = P["rets"].where(uni.shift(1).fillna(False).astype(bool)).mean(axis=1)
    r24 = (1 + ew).rolling(24).apply(np.prod, raw=True) - 1
    r3 = (1 + ew).rolling(3).apply(np.prod, raw=True) - 1
    v6 = ew.rolling(6).std()
    hv = v6 > v6.expanding(36).quantile(2 / 3)
    st = pd.DataFrame({"bear": r24 < 0, "rebound": (r24 < 0) & (r3 > 0), "high_vol": hv})
    return st.reindex(F["mask"].index).fillna(False)


def momentum_study(P: dict, F: dict, B: dict, dvol: pd.DataFrame, sue: pd.DataFrame) -> dict:
    R, mask = F["R"], F["mask"]
    mom = R["mom_12_1"]
    st = market_states(P, F)
    fwd3 = ST.forward_returns(P["rets"], P["delist"], 3).reindex(index=P["me"], columns=P["uni"].columns).where(mask)
    ic_ind = I.ic(mom, B["y3"], "2011-07-01")                     # within-industry momentum
    ic_raw = I.ic(I.uni_rank(ST.price_factors(P["adj"], P["me"])["mom_12_1"].reindex_like(mask), mask), fwd3, "2011-07-01")
    out = {"ic_by_state": {}}
    for nm, s in (("within_industry", ic_ind), ("total", ic_raw)):
        d = {"all": I.summ(s, 2)}
        for c in st.columns:
            on = st[c].reindex(s.index).astype(bool)
            d[c] = I.summ(s[on], 2)
            d[f"not_{c}"] = I.summ(s[~on], 2)
        out["ic_by_state"][nm] = d
    size = F["mcap"].rank(axis=1, pct=True)
    liq = I.uni_rank(dvol.reindex_like(mask).where(mask), mask)
    rawmom = ST.price_factors(P["adj"], P["me"])["mom_12_1"].reindex_like(mask).where(mask)
    ind_mom = rawmom.T.groupby(F["ind"].reindex(rawmom.columns)).transform("mean").T
    ind_mom_r = I.uni_rank(ind_mom, mask)
    sue_r = I.ind_rank(sue.reindex_like(mask).where(mask), F["ind"], mask)
    pairs = {"momentum_x_size": (mom, size, B["y3"]), "momentum_x_low_volatility": (mom, R["lowvol"], B["y3"]),
             "momentum_x_liquidity": (mom, liq, B["y3"]), "momentum_x_earnings_surprise": (mom, sue_r, B["y3"]),
             "momentum_x_industry_strength": (I.uni_rank(rawmom, mask), ind_mom_r, fwd3)}
    out["interactions"] = {}
    for k, (a, b, y) in pairs.items():
        c = I.fm_interaction(a - 0.5, b - 0.5, y, "2011-07-01")
        out["interactions"][k] = {"a": I.summ(c["a"], 2), "b": I.summ(c["b"], 2), "a_x_b": I.summ(c["ab"], 2),
                                  "a_x_b_2011_2018": I.summ(c["ab"].loc[:"2018-12"], 2), "a_x_b_2019_2026": I.summ(c["ab"].loc["2019-01":], 2)}
        t = out["interactions"][k]["a_x_b"]["nw_t"]
        if t is not None and np.isfinite(t):
            from scipy.stats import norm
            REGISTRY.append({"test": f"{k} (interaction)", "t": float(t), "p": float(2 * norm.sf(abs(t)))})
    out["industry_momentum_ic_total_return"] = I.summ(I.ic(ind_mom_r, fwd3, "2011-07-01"), 2)
    by_size = {}
    for nm, lo, hi in (("small_third", 0, 1 / 3), ("mid_third", 1 / 3, 2 / 3), ("large_third", 2 / 3, 1.01)):
        sub = (size > lo) & (size <= hi)
        by_size[nm] = I.summ(I.ic(mom.where(sub), B["y3"].where(sub), "2011-07-01", 40), 2)
    out["ic_by_size"] = by_size
    return out, st


def class_adjusted_mcap(F: dict, P: dict) -> pd.DataFrame:
    """company market cap split equally across its listed share classes (labels sharing a CIK on that date, e.g.
    GOOG/GOOGL, FOX/FOXA, NWS/NWSA): the SEC share count covers all classes, so each label otherwise carries the whole
    company. Approximation: class share counts are not in the cache; S&P float adjustment is not reproduced."""
    m = F["mcap"].where(F["mask"])
    cik = pd.Series({t: (P["cmap"].get(t) or {}).get("cik") for t in m.columns})
    n = m.notna().T.groupby(cik.reindex(m.columns).fillna(pd.Series(m.columns, index=m.columns))).transform("sum").T
    return m / n.where(n > 0)


def clean_mcap(m: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """point-in-time outlier screen: a month's cap > 3x away from the median of the previous six months is set
    missing (bad SEC share counts, e.g. AJG 2020-07 = 99.9% of the universe); never filled"""
    prior = m.shift(1).rolling(6, min_periods=3).median()
    bad = (np.log(m / prior).abs() > np.log(3)).fillna(False)
    return m.where(~bad), int(bad.sum().sum())


# ---------------------------------------------------------------- batch 3 (sec_sub / sec_extra caches from filings.py)
def _chain(P: dict, t: str) -> list[int]:
    v = P["cmap"].get(t) or {}
    return [int(x["cik"]) for x in v.get("predecessors", [])] + ([int(v["cik"])] if v.get("cik") else [])


def extra_pit(P: dict, tags: dict) -> dict:
    """tags: {name: (tag list, 'instant' | 'annual'[, pool])} -> wide month-end frames; pool=True merges the tags
    (renamed concepts, e.g. DeferredRevenueCurrent -> ContractWithCustomerLiabilityCurrent in 2018); a value is usable the day after it was
    filed; at each month end the record with the latest period end already filed is used (restatements of the same
    period replace earlier values only once filed)"""
    me, cols = P["me"], P["uni"].columns
    out = {k: pd.DataFrame(np.nan, index=me, columns=cols) for k in tags}
    docs = {}
    for t in cols:
        rows = {k: [] for k in tags}
        for c in _chain(P, t):
            p = store.path("sec_extra", f"{c:010d}.json.gz")
            if c not in docs:
                docs[c] = store.read(p) if p.exists() else {}
            items = docs[c].get("items", {})
            for k, spec in tags.items():
                tl, kind, pool = spec[0], spec[1], (spec[2] if len(spec) > 2 else False)
                for tag in tl:
                    for unit, rr in (items.get(tag) or {}).items():
                        for s, e, v, f, form in rr:
                            if kind == "annual":
                                if not s or not (330 <= (pd.Timestamp(e) - pd.Timestamp(s)).days <= 400):
                                    continue
                            elif s:
                                continue
                            rows[k].append((pd.Timestamp(f) + pd.Timedelta(days=1), pd.Timestamp(e), v))
                    if rows[k] and not pool:
                        break                                   # first tag with data wins (tags are ordered)
        for k, r in rows.items():
            if not r:
                continue
            d = pd.DataFrame(r, columns=["avail", "end", "v"]).sort_values(["avail", "end"])
            best, recs = None, []
            for a, e, v in d.itertuples(index=False):
                if best is None or e >= best[0]:
                    best = (e, v)
                recs.append((a, best[1], best[0]))
            s = pd.DataFrame(recs, columns=["avail", "v", "end"]).drop_duplicates("avail", keep="last").set_index("avail")
            j = s.reindex(s.index.union(me)).ffill().reindex(me)
            stale = (me.values - j["end"].values) > np.timedelta64(550, "D")       # older than ~18 months: missing
            out[k][t] = j["v"].where(~stale).values
    return out


def filing_events(P: dict) -> dict:
    """per label: dates of SEC comment letters (UPLOAD), responses (CORRESP), 8-K 4.02 / 4.01 / 2.02, NT filings"""
    ev = {}
    for t in P["uni"].columns:
        e = {"UPLOAD": [], "CORRESP": [], "4.02": [], "4.01": [], "2.02": [], "NT": []}
        for c in _chain(P, t):
            p = store.path("sec_sub", f"{c:010d}.json.gz")
            for r in (store.read(p).get("rows", []) if p.exists() else []):
                f, form, items = r["form"], r["filingDate"], str(r.get("items") or "")
                d = pd.Timestamp(form)
                if f in ("UPLOAD", "CORRESP"):
                    e[f].append(d)
                elif f.startswith("NT "):
                    e["NT"].append(d)
                elif f.startswith("8-K"):
                    for it in ("4.02", "4.01", "2.02"):
                        if it in items:
                            e[it].append((d, r.get("acceptanceDateTime")) if it == "2.02" else d)
        ev[t] = e
    return ev


def count_window(ev: dict, key: str, me, cols, months: int) -> pd.DataFrame:
    out = pd.DataFrame(0.0, index=me, columns=cols)
    for t in cols:
        ds = pd.DatetimeIndex(sorted(ev[t][key])) if ev[t][key] else None
        if ds is None:
            continue
        for d in me:
            out.at[d, t] = float(((ds < d) & (ds >= d - pd.DateOffset(months=months))).sum())
    return out


def announcement_reaction(P: dict, ev: dict) -> pd.DataFrame:
    """abnormal return (stock - equal-weight market) over trading days [t-1, t+1] around the latest earnings 8-K
    (item 2.02; accepted after 20:00 UTC -> t = next trading day), usable once t+1 is before the month end; NaN when
    the latest release is more than 100 days old"""
    adj = P["adj"]
    r = adj.pct_change(fill_method=None)
    ab = r.sub(r.mean(axis=1), axis=0)
    days = adj.index
    out = pd.DataFrame(np.nan, index=P["me"], columns=P["uni"].columns)
    for t in out.columns:
        evs = ev[t]["2.02"]
        if not evs or t not in ab:
            continue
        a = ab[t]
        car = []
        for d, acc in evs:
            i = days.searchsorted(d)
            if acc and len(acc) > 12 and int(acc[11:13]) >= 20:
                i += 1
            if i < 1 or i + 1 >= len(days):
                continue
            w = a.iloc[i - 1:i + 2]
            if w.notna().sum() == 3:
                car.append((days[i + 1], float(w.sum())))
        if not car:
            continue
        s = pd.Series(dict(car)).sort_index()
        s = s[~s.index.duplicated(keep="last")]
        j = s.reindex(s.index.union(out.index)).ffill().reindex(out.index)
        age = pd.Series(s.index, index=s.index).reindex(s.index.union(out.index)).ffill().reindex(out.index)
        out[t] = j.where((out.index - age).dt.days <= 100).values
    return out


def event_study(flag: pd.DataFrame, P: dict, F: dict, horizons=(1, 3, 6, 12)) -> dict:
    """flag: 1 in the month-end where a new event became known; abnormal = return - industry average (same horizon)"""
    res = {"events": int(flag.where(F["mask"]).sum().sum())}
    for h in horizons:
        fw = ST.forward_returns(P["rets"], P["delist"], h).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
        rel = I.ind_relative(fw, F["ind"])
        x = rel.where(flag.reindex_like(rel).fillna(0) > 0)
        per_month = x.mean(axis=1).dropna()
        res[f"{h}m"] = {"mean_abnormal": float(x.stack().mean()) if x.notna().any().any() else None,
                        "n": int(x.notna().sum().sum()), "nw_t_month_means": ST.nw_t(per_month, max(h - 1, 0)) if len(per_month) > 12 else None}
    return res
