"""Does the production stock ranking separate future winners from losers? (research only; production untouched)

Production stock-v1 (scoring.score_stocks) = regime 0.30 + momentum 0.25 + quality 0.20 + value 0.15 + analyst 0.10.
Reconstructed point-in-time with stockresearch.v1_partial (the same partial reconstruction used in
docs/research/stock_research.md): forward P/E -> SEC trailing earnings yield, analyst factor dropped (no dated history),
D/E dropped (no dated debt), regime tilt from the ALFRED first-release phase. Sector = production sector code mapped
from the issuer's CURRENT SEC SIC code (production uses today's Yahoo sector: neither is point-in-time).
Universe = Johnbrick S&P 500 members on each date (survivorship-free); delisted names earn their terminal return and
then cash; unresolved exits are stressed at -30% / -100%.

Question answered: are stocks ranked BUY (top quintile / top 10) more likely to outperform stocks ranked SELL (bottom
quintile / bottom 10) over the next 1, 3, 6, 12, 24 and 36 months?
Statistics per horizon: mean top / bottom / spread, share of formation months with spread > 0, Newey-West t
(lag h-1; overlapping windows), rank IC, and P(buy beats sell) = mean over months of the Mann-Whitney probability
that a random buy-ranked stock beats a random sell-ranked stock (0.5 = no skill).

Momentum sizing (long-only, after costs) on a 1996+ price panel: top-quintile 12-1 momentum vs equal weight, with
the pre-specified crash controls from macro_lab E1 (bear state = equal-weight universe 24-month return < 0 -> hold the
benchmark; volatility scaling of the active tilt).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import store
from . import study as ST

HORIZONS = (1, 3, 6, 12, 24, 36)


def sector_code(sic) -> str | None:
    """production sector code (config.SECTORS) from SIC; approximate GICS mapping"""
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return None
    R = lambda *r: any(a <= s <= b for a, b in r)  # noqa: E731
    if s == 6798 or R((6500, 6553)):
        return "REIT"
    if R((6000, 6799)):
        return "FINL"
    if R((1300, 1399), (2900, 2999), (4610, 4619)):
        return "ENRG"
    if R((4900, 4949), (4960, 4961)):
        return "UTIL"
    if R((2830, 2836), (3841, 3851), (8000, 8099), (8731, 8734), (5122, 5122)):
        return "HLTH"
    if R((4800, 4899), (2710, 2749), (7810, 7829), (7370, 7370), (7374, 7374)):
        return "COMM"
    if R((3570, 3579), (3660, 3679), (3825, 3829), (7371, 7373), (7375, 7379), (3695, 3695), (3577, 3577)):
        return "TECH"
    if R((2000, 2199), (2840, 2844), (5400, 5499), (5140, 5149), (5912, 5912), (5331, 5331), (5399, 5399)):
        return "STAP"
    if R((1000, 1299), (1400, 1499), (2600, 2699), (2800, 2829), (2850, 2899), (3200, 3399), (2400, 2499)):
        return "MATL"
    if R((5200, 5999), (7000, 7099), (5812, 5813), (3711, 3711), (3714, 3714), (3716, 3716), (2300, 2399),
         (3140, 3149), (7900, 7999), (2500, 2599), (1520, 1531), (3630, 3651), (4400, 4499), (3940, 3949), (8200, 8299)):
        return "DISC"
    return "INDU"


def stress_rets(rets: pd.DataFrame, delist: dict, mode: str) -> pd.DataFrame:
    """terminal month of an exit without a verified value (delist value None): last price, -30% or -100%"""
    if mode == "last_price":
        return rets
    r = rets.copy()
    for t, (d, v) in delist.items():
        if v is not None or t not in r:
            continue
        m = pd.Timestamp(d) + pd.offsets.MonthEnd(0)
        if m in r.index and pd.notna(r.at[m, t]):
            r.at[m, t] = -1.0 if mode == "minus_100" else (1 + r.at[m, t]) * 0.7 - 1
    return r


def month_mom(adj: pd.DataFrame, me: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DataFrame]:
    """production definitions on month-end total-return levels: 12-1 (t-12 -> t-1) and 6-month"""
    m = adj.ffill(limit=5).reindex(me)
    return m.shift(1) / m.shift(12) - 1, m / m.shift(6) - 1


def v1_scores(P: dict, start: str = "2011-07-01") -> dict:
    from .. import research_data as rd
    from ..stockresearch import v1_partial
    from . import interact as I
    me, uni = P["me"], P["uni"]
    pt = ST.pit_table(P["cmap"], P["ever"], me)
    f = ST.fundamental_factors(pt, P["close"], P["adj"], me)
    px = I.pit_extra(P["cmap"], P["ever"], me)
    val = {k: g.pivot(index="date", columns="ticker", values="value").reindex(me) for k, g in pd.concat([pt, px]).groupby("item")}
    g = lambda k: val[k].reindex(columns=uni.columns)  # noqa: E731
    eq = g("equity")
    roe = g("net_income") / eq.where(eq > 0)
    opm = g("operating_income") / g("revenue").where(g("revenue") > 0)
    ey = f["ey"].reindex(columns=uni.columns)
    m12, m6 = month_mom(P["adj"].reindex(columns=uni.columns), me)
    ciks = {l: int(v["cik"]) for l, v in P["cmap"].items() if v.get("cik")}
    sic = I.sic_codes(sorted(set(ciks.values())))
    sector = pd.Series({l: sector_code(sic.get(c, {}).get("sic")) for l, c in ciks.items()})
    mm = rd.load_macro(store.root() / "alfred", me, me.to_period("M"))
    ms = rd.macro_state(*mm) if mm else None
    out = {k: pd.DataFrame(np.nan, index=me, columns=uni.columns) for k in ("v1", "regime", "momentum", "quality", "value", "v1_no_regime")}
    phases = {}
    from .. import config
    for t in me[me >= pd.Timestamp(start)]:
        cols = uni.columns[uni.loc[t]]
        cols = [c for c in cols if c in sector.index and sector[c]]
        df = pd.DataFrame({"sector": sector[cols], "roe": roe.loc[t, cols], "op_margin": opm.loc[t, cols], "ey": ey.loc[t, cols],
                           "mom_12_1": m12.loc[t, cols], "mom_6m": m6.loc[t, cols]})
        phase = infl = None
        p = t.to_period("M")
        if ms is not None and p in ms.index and isinstance(ms.at[p, "phase"], str):
            phase, infl = ms.at[p, "phase"], ms.at[p, "infl_dir"]
        phases[str(t.date())] = phase
        s, parts, cov = v1_partial(df, phase, infl, with_parts=True)
        out["v1"].loc[t, cols] = s.values
        for k in ("regime", "momentum", "quality", "value"):
            out[k].loc[t, cols] = pd.Series(parts[k]).reindex(cols).values
        from .. import scoring
        w = {k: v for k, v in config.STOCK_WEIGHTS.items() if k not in ("analyst", "regime")}
        out["v1_no_regime"].loc[t, cols] = scoring.combine({k: parts[k] for k in w}, w)[0].reindex(cols).values
    return {"scores": out, "sector": sector, "phases": phases}


# ---------------------------------------------------------------- buy vs sell evaluation
def _auc(top: np.ndarray, bot: np.ndarray) -> float:
    a = np.concatenate([top, bot])
    r = pd.Series(a).rank().values[: len(top)]
    return float((r.sum() - len(top) * (len(top) + 1) / 2) / (len(top) * len(bot)))


def buy_sell(score: pd.DataFrame, lab: pd.DataFrame, start: str, h: int, q: float = 0.2, n_top: int = 10, min_n: int = 100) -> dict:
    rows = []
    for t in score.loc[start:].index:
        s, y = score.loc[t], lab.loc[t]
        ok = s.notna() & y.notna()
        if ok.sum() < min_n:
            continue
        s, y = s[ok], y[ok]
        hi, lo = y[s >= s.quantile(1 - q)], y[s <= s.quantile(q)]
        srt = s.sort_values()
        t10, b10 = y[srt.index[-n_top:]], y[srt.index[:n_top]]
        rows.append((t, hi.mean(), lo.mean(), y.mean(), _auc(hi.values, lo.values), t10.mean() - b10.mean(),
                     s.rank().corr(y.rank())))
    if not rows:
        return {}
    D = pd.DataFrame(rows, columns=["t", "top", "bot", "all", "auc", "spread10", "ic"]).set_index("t")
    sp = D["top"] - D["bot"]
    lag = max(h - 1, 1)
    st = lambda x: {"mean": float(x.mean()), "nw_t": ST.nw_t(x, lag)}  # noqa: E731
    return {"formation_months": len(D), "independent_periods": round(len(D) / h, 1),
            "top_mean": float(D["top"].mean()), "bottom_mean": float(D["bot"].mean()), "universe_mean": float(D["all"].mean()),
            "spread_q": st(sp), "spread_q_annualised": float((1 + sp.mean()) ** (12 / h) - 1) if sp.mean() > -1 else None,
            "top_minus_universe": st(D["top"] - D["all"]), "universe_minus_bottom": st(D["all"] - D["bot"]),
            "share_months_spread_pos": float((sp > 0).mean()), "p_buy_beats_sell": st(D["auc"] - 0.5) | {"level": float(D["auc"].mean())},
            "spread_top10_bottom10": st(D["spread10"]), "rank_ic": st(D["ic"]),
            "first_half_spread": float(sp.iloc[: len(sp) // 2].mean()), "second_half_spread": float(sp.iloc[len(sp) // 2:].mean())}


def evaluate(scores: dict, P: dict, start: str, ind: pd.Series | None = None) -> dict:
    from . import interact as I
    out = {}
    for mode in ("last_price", "minus_100"):
        r = stress_rets(P["rets"], P["delist"], mode)
        for h in HORIZONS:
            fwd = ST.forward_returns(r, P["delist"], h).reindex(index=P["me"], columns=P["uni"].columns)
            labs = {"raw": fwd}
            if ind is not None and mode == "last_price":
                labs["industry_relative"] = I.ind_relative(fwd.where(P["uni"]), ind)
            for ln, lab in labs.items():
                for k, s in scores.items():
                    out.setdefault(mode, {}).setdefault(ln, {}).setdefault(k, {})[f"{h}m"] = buy_sell(s, lab, start, h)
    return out


# ---------------------------------------------------------------- long price panel (1996+) and momentum sizing
def long_panel(start: str = "1995-12-01") -> dict:
    from . import panel as PN
    from . import xsource as X
    p = store.path("study", f"long_panel_{start[:4]}.pkl")
    if p.exists():
        return pd.read_pickle(p)
    jm = X.jb_membership()
    live = jm[(jm.end.isna()) | (jm.end > start)]
    labels = set(live.ticker)
    px = X.jb_panel(start="1994-01-01", labels=labels)
    adj = px["adj"]
    me = PN.month_ends(adj.loc[start:])
    me = me[me < adj.index.max().to_period("M").to_timestamp()]                     # complete months only
    members = X.jb_mask(live, me).reindex(columns=sorted(labels), fill_value=False)
    end = adj.index.max()
    last = adj.apply(lambda s: s.last_valid_index())
    delist = {t: (str(d.date()), None) for t, d in last.items() if d is not None and (end - d).days > 10}
    nt = px["no_trade"].reindex(index=me, columns=members.columns, fill_value=False)
    uni = ST.universe(members, adj, delist) & ~nt
    out = {"adj": adj, "me": me, "uni": uni, "members": members, "delist": delist, "rets": PN.monthly_returns(adj, me)}
    pd.to_pickle(out, p)
    return out


def momentum_sizing(L: dict, start: str = "1997-01-01", q: float = 0.2) -> dict:
    from ..btaudit import cost_runs, simulate_pit
    me, uni, rets, delist = L["me"], L["uni"], L["rets"], L["delist"]
    m12, _ = month_mom(L["adj"].reindex(columns=uni.columns), me)
    m12 = m12.where(uni)
    dates = [d for d in me if d >= pd.Timestamp(start) and m12.loc[d].notna().sum() >= 100]
    ew_ret = rets.where(uni.shift(1).fillna(False).astype(bool)).mean(axis=1)            # EW universe held from t-1
    bear = ((1 + ew_ret).rolling(24).apply(np.prod, raw=True) - 1) < 0                   # known at t (returns to t)
    bench = {d: {t: 1 / uni.loc[d].sum() for t in uni.columns[uni.loc[d]]} for d in dates}
    top = {}
    for d in dates:
        s = m12.loc[d].dropna()
        hi = s[s >= s.quantile(1 - q)].index
        top[d] = {t: 1 / len(hi) for t in hi}
    R = rets.loc[(rets.index >= dates[0]) & (rets.index <= dates[-1] + pd.offsets.MonthEnd(1))]
    sim = lambda W, mode="last_price": simulate_pit(W, R, delist, mode, 0.0)  # noqa: E731
    base_top, base_b = sim(top), sim(bench)
    tilt_ret = (base_top["returns"]["gross"] - base_b["returns"]["gross"])
    vol6 = tilt_ret.rolling(6).std()
    target = vol6.expanding(24).median()
    strategies = {"benchmark_ew": bench, "momentum_top_quintile": top}
    W_bear, W_vol = {}, {}
    nxt = {d: R.index[R.index > d][0] if (R.index > d).any() else None for d in dates}
    for d in dates:
        W_bear[d] = bench[d] if bool(bear.get(d, False)) else top[d]
        k = 1.0
        if pd.notna(vol6.get(d)) and pd.notna(target.get(d)) and vol6[d] > 0:
            k = float(min(1.0, target[d] / vol6[d]))
        W_vol[d] = {t: (1 - k) * bench[d].get(t, 0) + k * top[d].get(t, 0) for t in set(bench[d]) | set(top[d])}
    strategies |= {"momentum_bear_off": W_bear, "momentum_vol_scaled": W_vol}
    out = {"bear_share": float(np.mean([bool(bear.get(d, False)) for d in dates])), "period": [str(dates[0].date()), str(dates[-1].date())]}
    for mode in ("last_price", "minus_30", "minus_100"):
        res = {}
        gb = sim(bench, mode)["returns"]["gross"]
        for k, W in strategies.items():
            s = sim(W, mode)
            g = s["returns"]["gross"]
            ex = g - gb
            res[k] = {"metrics": s["metrics"], "avg_turnover": float(s["returns"]["turnover"].mean()),
                      "costs": cost_runs(g, s["returns"]["turnover"]), "excess_ann": float(ex.mean() * 12),
                      "excess_ci95": ST.block_bootstrap_ci(ex) if k != "benchmark_ew" else None,
                      "info_ratio": float(ex.mean() / ex.std() * math.sqrt(12)) if ex.std() > 0 else None,
                      "by_period": {p: float(ex.loc[a:b].mean() * 12) for p, (a, b) in
                                    {"1997-2002": ("1997", "2002"), "2003-2008": ("2003", "2008"), "2009-2015": ("2009", "2015"),
                                     "2016-2026": ("2016", "2026")}.items()},
                      "worst_12m_excess": float((1 + ex).rolling(12).apply(np.prod, raw=True).min() - 1)}
        out[mode] = res
    return out
