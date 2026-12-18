"""Research candidate model v3 built from the Phase D conclusions, its backtest against the S&P 500, and a frozen
forward test (research only: nothing here feeds production ranking, expected returns, risk limits or execution).

Rules score (each input = percentile rank WITHIN its Fama-French-12 industry, centred; higher = better):
  earnings quality   d_accruals (accruals improving vs a year ago), accruals, fcf_conv (FCF / earnings)
  capital discipline issuance (less dilution), sh_yield (dividends + buybacks / market cap)
  profitability      gpa (gross profit / assets; works within industry, not across)
  combinations       cheap_x_capex_cut  = max(value rank, 0) x capex-cut rank  (cheap firms cutting capex)
                     fcf_x_accrual_gain = max(FCF-yield rank, 0) x accrual-improvement rank
  momentum           12-1 momentum, DROPPED in bear states (equal-weight universe 24-month return < 0)
  excluded           regime tilt (harmful at 24-36 months), stand-alone valuation ratios (no predictive power),
                     leverage (worked with the wrong sign in 2011-2026: treated as regime-specific, not used)
  score = mean of the available component ranks (>= 4 required)
ML score: additive gradient boosting (depth 1) on the industry-relative feature ranks, walk-forward (yearly refits,
  3-month embargo), from 2016. Blend = average of the rules rank and the ML rank (ML missing -> rules only).
Overlay (optional): 50% equity / 50% T-bills when US credit stress is high (Baa - 10y z > 1, known at the month end).

HONESTY: the rule set was chosen after looking at 2011-2026 data, so the full-period backtest is IN-SAMPLE for signal
choice. `honest_split` repeats the selection using 2011-07..2018-12 only and tests 2019+; the ML score is walk-forward.
The only clean test is the frozen forward test (`freeze` / `track`).
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import interact as I
from . import rankbt as RB
from . import store
from . import study as ST

VERSION = "research-v3"
RULES = ["d_accruals", "accruals", "fcf_conv", "issuance", "sh_yield", "gpa", "cheap_x_capex_cut", "fcf_x_accrual_gain", "mom_12_1"]
FWD_DIR = Path("claude/forward_test")


def features(P: dict) -> dict:
    me, uni = P["me"], P["uni"]
    pt = ST.pit_table(P["cmap"], P["ever"], me)
    raw = ST.price_factors(P["adj"], me) | ST.fundamental_factors(pt, P["close"], P["adj"], me)
    raw = {k: v.reindex(columns=uni.columns) for k, v in raw.items()}
    px = I.pit_extra(P["cmap"], P["ever"], me)
    raw |= {k: v.reindex(columns=uni.columns) for k, v in I.extra_features(pt, px, raw, me).items()}
    mcap = raw.pop("_mcap")
    ind = I.industries(P["cmap"], list(uni.columns))
    mask = uni & ind.reindex(uni.columns).notna().values[None, :]
    R = {k: I.ind_rank(v, ind, mask) for k, v in raw.items()}
    R["cheap_x_capex_cut"] = I.ind_rank(R["bm"].clip(lower=0) * R["capex_growth"], ind, mask)
    R["fcf_x_accrual_gain"] = I.ind_rank(R["fcfy"].clip(lower=0) * R["d_accruals"], ind, mask)
    ew = P["rets"].where(uni.shift(1).fillna(False).astype(bool)).mean(axis=1)
    bear = ((1 + ew).rolling(24).apply(np.prod, raw=True) - 1) < 0
    return {"R": R, "ind": ind, "mask": mask, "mcap": mcap.where(mask), "bear": bear}


def rules_score(F: dict, comps: list | None = None, signs: dict | None = None) -> pd.DataFrame:
    comps = comps or RULES
    R, bear = F["R"], F["bear"]
    parts = []
    for c in comps:
        x = R[c] * (signs or {}).get(c, 1)
        if c in ("mom_12_1", "mom_6_1"):
            off = bear.reindex(x.index).fillna(False).astype(bool)
            x = x.mask(off, axis=0)
        parts.append(x)
    n = sum(p.notna().astype(int) for p in parts)
    s = sum(p.fillna(0) for p in parts) / n.replace(0, np.nan)
    return s.where(n >= min(4, len(comps)))


def ml_score(F: dict, P: dict, first_test: str = "2016-01-01") -> pd.DataFrame:
    keys = [k for k in F["R"] if not k.startswith("_") and k not in ("cheap_x_capex_cut", "fcf_x_accrual_gain")
            and F["R"][k].loc["2011-07":].notna().sum(axis=1).median() >= 150]
    fwd = ST.forward_returns(P["rets"], P["delist"], 3).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    y = I.ind_relative(fwd, F["ind"])
    pred, info = I.gbm_walk_forward({k: F["R"][k] for k in keys}, y.rank(axis=1, pct=True) - 0.5, F["mask"], None, first_test, 1, 3)
    return pred.where(F["mask"])


def blend(rules: pd.DataFrame, ml: pd.DataFrame) -> pd.DataFrame:
    a = rules.rank(axis=1, pct=True)
    b = ml.rank(axis=1, pct=True)
    return ((a + b) / 2).where(b.notna(), a)


# ---------------------------------------------------------------- benchmark and statistics
def sp500_tr(me: pd.DatetimeIndex) -> pd.Series:
    """S&P 500 total-return index (Yahoo ^SP500TR), monthly returns aligned to the panel's month ends; cached"""
    p = store.path("study", "sp500tr.pkl")
    if p.exists() and store.fresh(p, 7):
        s = pd.read_pickle(p)
    else:
        import yfinance as yf
        h = yf.Ticker("^SP500TR").history(period="max", auto_adjust=False)["Close"]
        h.index = pd.to_datetime(h.index).tz_localize(None)
        s = h
        pd.to_pickle(s, p)
    m = s.resample("ME").last()
    r = m.pct_change()
    r.index = r.index.to_period("M")
    return pd.Series(r.reindex(me.to_period("M")).values, index=me)


def tbill(me: pd.DatetimeIndex) -> pd.Series:
    raw = store.read(store.path("macro", "long_monthly.json.gz"))["TB3MS"]
    s = pd.Series({pd.Period(r[0][:7], "M"): r[1] for r in raw}) / 1200
    return pd.Series(s.reindex(me.to_period("M")).ffill().values, index=me).shift(1).fillna(0)   # rate known at t-1


def perf(r: pd.Series, rf: pd.Series, bench: pd.Series | None = None) -> dict:
    r = r.dropna()
    if len(r) < 12:
        return {"months": len(r)}
    rf = rf.reindex(r.index).fillna(0)
    ex = r - rf
    nav = (1 + r).cumprod()
    dd = nav / nav.cummax() - 1
    cagr = float(nav.iloc[-1] ** (12 / len(r)) - 1)
    out = {"months": len(r), "cagr": cagr, "vol": float(r.std() * math.sqrt(12)),
           "sharpe": float(ex.mean() / ex.std() * math.sqrt(12)),
           "sortino": float(ex.mean() * 12 / (ex[ex < 0].std() * math.sqrt(12))) if (ex < 0).sum() > 2 else None,
           "max_drawdown": float(dd.min()), "calmar": cagr / abs(float(dd.min())) if dd.min() < 0 else None,
           "worst_month": float(r.min()), "cvar_5": float(r[r <= r.quantile(0.05)].mean())}
    if bench is not None:
        b = bench.reindex(r.index)
        a = (r - b).dropna()
        cov = np.cov(r.loc[a.index] - rf.loc[a.index], b.loc[a.index] - rf.loc[a.index])
        out |= {"excess_vs_sp500_ann": float(a.mean() * 12), "excess_ci95": ST.block_bootstrap_ci(a),
                "tracking_error": float(a.std() * math.sqrt(12)), "info_ratio": float(a.mean() / a.std() * math.sqrt(12)),
                "beta": float(cov[0, 1] / cov[1, 1]), "months_beating_sp500": float((a > 0).mean())}
    return out


def portfolios(score: pd.DataFrame, P: dict, F: dict, start: str, end: str | None = None, q: float = 0.2,
               subset: pd.DataFrame | None = None, overlay: pd.Series | None = None) -> dict:
    """equal-weight BUY (top quintile) / SELL (bottom quintile), monthly rebalance, vs S&P 500 TR"""
    from ..btaudit import cost_runs, simulate_pit
    mask = F["mask"] if subset is None else (F["mask"] & subset)
    dates = [d for d in score.index if d >= pd.Timestamp(start) and (end is None or d <= pd.Timestamp(end))
             and score.loc[d].where(mask.loc[d]).notna().sum() >= 30]
    if not dates:
        return {}
    buy, sell, univ = {}, {}, {}
    for d in dates:
        s = score.loc[d].where(mask.loc[d]).dropna()
        hi, lo = s[s >= s.quantile(1 - q)].index, s[s <= s.quantile(q)].index
        buy[d], sell[d], univ[d] = ({t: 1 / len(x) for t in x} for x in (hi, lo, s.index))
    R = P["rets"].loc[(P["rets"].index >= dates[0]) & (P["rets"].index <= dates[-1] + pd.offsets.MonthEnd(1))]
    sp, rf = sp500_tr(P["me"]), tbill(P["me"])
    out = {"period": [str(dates[0].date()), str(dates[-1].date())], "avg_names_buy": float(np.mean([len(x) for x in buy.values()]))}
    for mode in ("last_price", "minus_100"):
        sims = {k: simulate_pit(W, R, P["delist"], mode, 0.0) for k, W in (("buy", buy), ("sell", sell), ("universe_ew", univ))}
        g = {k: v["returns"]["gross"] for k, v in sims.items()}
        idx = g["buy"].index
        res = {k: perf(v, rf, sp) for k, v in g.items()}
        res["sp500_tr"] = perf(sp.reindex(idx), rf)
        res["buy_minus_sell"] = perf(g["buy"] - g["sell"] + rf.reindex(idx), rf) | {
            "spread_ann": float((g["buy"] - g["sell"]).mean() * 12), "spread_ci95": ST.block_bootstrap_ci(g["buy"] - g["sell"]),
            "months_buy_beats_sell": float((g["buy"] > g["sell"]).mean())}
        to = sims["buy"]["returns"]["turnover"]
        res["buy_net"] = {f"{b}bp": perf(g["buy"] - to.reindex(idx).fillna(0) * b / 1e4, rf, sp) for b in (10, 25)}
        res["buy_avg_turnover"] = float(to.mean())
        if overlay is not None:
            w = overlay.reindex(idx).shift(1).fillna(1.0)               # decided at the previous month end
            net = g["buy"] - to.reindex(idx).fillna(0) * 10 / 1e4
            res["buy_net10_with_credit_overlay"] = perf(w * net + (1 - w) * rf.reindex(idx), rf, sp) | {"avg_equity": float(w.mean())}
            res["sp500_with_credit_overlay"] = perf(w * sp.reindex(idx) + (1 - w) * rf.reindex(idx), rf, sp)
        out[mode] = res
    return out


def credit_overlay(me: pd.DatetimeIndex) -> pd.Series:
    from . import macro_lab as L
    M = L.load_panel()["macro"]
    cz = (M["credit"] - M["credit"].rolling(36).mean()) / M["credit"].rolling(36).std()
    cz.index = cz.index.to_period("M")
    z = pd.Series(cz.reindex(me.to_period("M")).values, index=me)
    return (z > 1).map({True: 0.5, False: 1.0}).astype(float)


def honest_split(F: dict, P: dict, cut: str = "2018-12-31", t_min: float = 2.0) -> tuple[list, dict, dict]:
    """select signals (and their signs) on 2011-07..cut only, from every feature and the two combinations"""
    fwd = ST.forward_returns(P["rets"], P["delist"], 3).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    y = I.ind_relative(fwd, F["ind"])
    lab_end = pd.Timestamp(cut) - pd.offsets.MonthEnd(3)                     # labels realised by the cut
    chosen, signs, stats_ = [], {}, {}
    for k, x in F["R"].items():
        ic = I.ic(x, y, "2011-07-01").loc[:lab_end]
        t = ST.nw_t(ic, 2)
        stats_[k] = {"ic": float(ic.mean()) if ic.notna().any() else None, "t": t}
        if t is not None and abs(t) >= t_min:
            chosen.append(k)
            signs[k] = 1 if t > 0 else -1
    return chosen, signs, stats_


def run(P: dict) -> dict:
    F = features(P)
    rules = rules_score(F)
    ml = ml_score(F, P)
    bl = blend(rules, ml)
    ov = credit_overlay(P["me"])
    mc = F["mcap"]
    size = mc.rank(axis=1, pct=True)
    terc = {"small_third": size <= 1 / 3, "mid_third": (size > 1 / 3) & (size <= 2 / 3), "large_third": size > 2 / 3}
    out = {"generated": date.today().isoformat(), "research_only": True, "version": VERSION, "rules": RULES,
           "note": "rule choice is in-sample (2011-2026); see honest_split and the forward test"}
    out["portfolios"] = {"rules_2011": portfolios(rules, P, F, "2011-07-01", overlay=ov),
                         "blend_2016": portfolios(bl, P, F, "2016-01-01", overlay=ov),
                         "ml_only_2016": portfolios(ml, P, F, "2016-01-01"),
                         "rules_2016": portfolios(rules, P, F, "2016-01-01", overlay=ov)}
    out["forward_horizons"] = {}
    for mode in ("last_price", "minus_100"):
        r = RB.stress_rets(P["rets"], P["delist"], mode)
        for h in RB.HORIZONS:
            fwd = ST.forward_returns(r, P["delist"], h).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
            for name, s, st in (("rules", rules, "2011-07-01"), ("blend", bl, "2016-01-01")):
                out["forward_horizons"].setdefault(mode, {}).setdefault(name, {})[f"{h}m"] = RB.buy_sell(s, fwd, st, h)
    out["size"] = {}
    for tn, sub in terc.items():
        out["size"][tn] = {"portfolio_blend_2016": portfolios(bl, P, F, "2016-01-01", subset=sub, q=0.3),
                           "portfolio_rules_2011": portfolios(rules, P, F, "2011-07-01", subset=sub, q=0.3)}
        fwd12 = ST.forward_returns(P["rets"], P["delist"], 12).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"] & sub)
        out["size"][tn]["rules_12m_buy_sell"] = RB.buy_sell(rules.where(sub), fwd12, "2011-07-01", 12, q=0.3, min_n=40)
        fwd3 = ST.forward_returns(P["rets"], P["delist"], 3).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"] & sub)
        out["size"][tn]["rules_3m_buy_sell"] = RB.buy_sell(rules.where(sub), fwd3, "2011-07-01", 3, q=0.3, min_n=40)
        out["size"][tn]["components_3m_ic"] = {c: I.summ(I.ic(F["R"][c].where(sub), fwd3, "2011-07-01", min_n=40), 2) for c in RULES}
    chosen, signs, st_ = honest_split(F, P)
    hs = rules_score(F, chosen, signs) if chosen else None
    out["honest_split"] = {"selected_on_2011_2018": {k: signs[k] for k in chosen}, "selection_stats": st_,
                           "test_2019_onward": portfolios(hs, P, F, "2019-01-01") if hs is not None else None,
                           "v3_rules_same_window": portfolios(rules, P, F, "2019-01-01")}
    out["_scores"] = {"rules": rules, "ml": ml, "blend": bl}
    return out


# ---------------------------------------------------------------- research-v4: every conclusion inside the ML engine
V4 = "research-v4"
MONO = {"d_accruals": 1, "accruals": 1, "fcf_conv": 1, "issuance": 1, "sh_yield": 1, "gpa": 1, "cheap_x_capex_cut": 1,
        "fcf_x_accrual_gain": 1}                       # signs established in Phase D: the model may not reverse them
BEAR_OFF = ("mom_12_1", "mom_6_1", "hi52")             # momentum inputs are hidden in bear states
V4_PARAMS = {"objective": "regression", "learning_rate": 0.03, "max_depth": 2, "num_leaves": 4, "min_data_in_leaf": 500,
             "bagging_fraction": 0.7, "bagging_freq": 1, "feature_fraction": 0.7, "lambda_l2": 5.0, "seed": 1, "verbose": -1,
             "num_threads": 2}
V4_ROUNDS = 300


def v4_inputs(F: dict) -> dict:
    """industry-relative ranks of every feature and both combinations, size (market-cap percentile, centred: lets the
    model learn the size-dependent effects), momentum hidden in bear states; no macro-regime inputs"""
    need = 0.3 * F["mask"].loc["2011-07":].sum(axis=1).median()          # ~150 names in the S&P 500 panel
    X = {k: v for k, v in F["R"].items() if not k.startswith("_") and v.loc["2011-07":].notna().sum(axis=1).median() >= need}
    X["size"] = F["mcap"].rank(axis=1, pct=True) - 0.5
    off = F["bear"].reindex(F["mask"].index).fillna(False).astype(bool)
    for k in BEAR_OFF:
        if k in X:
            X[k] = X[k].mask(off, axis=0)
    return X


def _long(X: dict, mask: pd.DataFrame, feats: list, y: pd.DataFrame | None = None):
    M = mask.values
    ii, jj = np.nonzero(M)
    D = pd.DataFrame({k: X[k].reindex_like(mask).values[ii, jj] for k in feats})
    D["date"], D["col"] = mask.index.values[ii], jj
    if y is not None:
        D["y"] = y.reindex_like(mask).values[ii, jj]
    return D


def _train(D: pd.DataFrame, feats: list, params: dict = V4_PARAMS, rounds: int = V4_ROUNDS):
    import lightgbm as lgb
    prm = dict(params, monotone_constraints=[MONO.get(f, 0) for f in feats], monotone_constraints_method="advanced")
    return lgb.train(prm, lgb.Dataset(D[feats], D["y"]), num_boost_round=rounds)


def v4_walk_forward(F: dict, P: dict, first_test: str = "2016-01-01", h: int = 3) -> pd.DataFrame:
    X = v4_inputs(F)
    feats = sorted(X)
    fwd = ST.forward_returns(P["rets"], P["delist"], h).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    y = I.ind_relative(fwd, F["ind"]).rank(axis=1, pct=True) - 0.5
    D = _long(X, F["mask"], feats, y)
    arr = np.full(F["mask"].shape, np.nan)
    pos = {d: i for i, d in enumerate(F["mask"].index)}
    for yr in range(pd.Timestamp(first_test).year, F["mask"].index[-1].year + 1):
        t0 = pd.Timestamp(f"{yr}-01-01")
        cut = t0 - pd.offsets.MonthEnd(h + 1)
        tr = D[(D["date"] <= cut) & (D["date"] >= pd.Timestamp("2011-07-01")) & D["y"].notna()]
        te = D[(D["date"] >= t0) & (D["date"] < pd.Timestamp(f"{yr + 1}-01-01"))]
        if len(tr) < 20000 or te.empty:
            continue
        b = _train(tr, feats)
        arr[[pos[d] for d in te["date"]], te["col"].values] = b.predict(te[feats])
    return pd.DataFrame(arr, index=F["mask"].index, columns=F["mask"].columns).where(F["mask"])


def calibrate(score: pd.DataFrame, P: dict, F: dict, h: int = 12, min_hist: int = 24) -> tuple[pd.DataFrame, dict, dict]:
    """expected h-month return vs the equal-weight universe for each score decile, from outcomes already realised at
    t (decision months <= t - h); returns per-stock expectations, OOS calibration statistics and the latest table"""
    fwd = ST.forward_returns(P["rets"], P["delist"], h).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    rel = fwd.sub(fwd.mean(axis=1), axis=0)
    dec = (score.rank(axis=1, pct=True) * 10).clip(upper=9.999).apply(np.floor)
    hist = []
    exp = pd.DataFrame(np.nan, index=score.index, columns=score.columns)
    months = [t for t in score.index if score.loc[t].notna().sum() >= 100]
    table = {}
    for i, t in enumerate(months):
        ok = [m for m in months if m <= t - pd.offsets.MonthEnd(h)]
        if len(ok) >= min_hist:
            H = pd.DataFrame({"d": dec.loc[ok].stack(), "r": rel.loc[ok].stack()}).dropna()
            g = H.groupby("d")["r"]
            table = pd.DataFrame({"mean": g.mean(), "p10": g.quantile(0.1), "p50": g.median(), "p90": g.quantile(0.9),
                                  "hit_rate": g.apply(lambda x: (x > 0).mean()), "n": g.size()})
            exp.loc[t] = dec.loc[t].map(table["mean"])
    e, r = exp.stack(), rel.stack()
    j = pd.concat([e, r], axis=1, keys=["e", "r"]).dropna()
    stats = {}
    if len(j) > 1000:
        slope = float(np.polyfit(j["e"], j["r"], 1)[0])
        by = j.groupby(pd.qcut(j["e"], 5, labels=False, duplicates="drop")).mean()
        stats = {"obs": len(j), "months": int(j.index.get_level_values(0).nunique()), "slope_realised_on_expected": slope,
                 "corr": float(j["e"].corr(j["r"])), "by_expected_quintile": {int(k): {"expected": float(v.e), "realised": float(v.r)} for k, v in by.iterrows()}}
    latest = {int(k): {c: float(v[c]) for c in table.columns} for k, v in table.iterrows()} if len(table) else {}
    return exp, stats, latest


def run_v4(P: dict, v3: dict | None = None) -> dict:
    F = features(P)
    rules = rules_score(F)
    ml4 = v4_walk_forward(F, P)
    bl4 = blend(rules, ml4)
    ov = credit_overlay(P["me"])
    size = F["mcap"].rank(axis=1, pct=True)
    terc = {"small_third": size <= 1 / 3, "mid_third": (size > 1 / 3) & (size <= 2 / 3), "large_third": size > 2 / 3}
    out = {"generated": date.today().isoformat(), "research_only": True, "version": V4,
           "design": {"inputs": "industry-relative ranks of all features + combinations + size; momentum hidden in bear states; no regime",
                      "monotone": MONO, "params": V4_PARAMS, "rounds": V4_ROUNDS, "blend": "mean of v3 rules percentile and v4 ML percentile"},
           "note": "ML is walk-forward (yearly refits, 3-month embargo); the input design and sign constraints use Phase D conclusions drawn on 2011-2026"}
    out["portfolios"] = {"v4_blend_2016": portfolios(bl4, P, F, "2016-01-01", overlay=ov), "v4_ml_only_2016": portfolios(ml4, P, F, "2016-01-01")}
    out["forward_horizons"] = {}
    for h in RB.HORIZONS:
        fwd = ST.forward_returns(P["rets"], P["delist"], h).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
        for name, sc in (("v4_blend", bl4), ("v4_ml", ml4)):
            out["forward_horizons"].setdefault(name, {})[f"{h}m"] = RB.buy_sell(sc, fwd, "2016-01-01", h)
    fwd3 = ST.forward_returns(P["rets"], P["delist"], 3).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    y3 = I.ind_relative(fwd3, F["ind"])
    out["ic_3m_industry_relative"] = {"v4_ml": I.summ(I.ic(ml4, y3, "2016-01-01"), 2), "v4_blend": I.summ(I.ic(bl4, y3, "2016-01-01"), 2),
                                      "v3_rules": I.summ(I.ic(rules, y3, "2016-01-01"), 2)}
    out["size"] = {tn: portfolios(bl4, P, F, "2016-01-01", subset=sub, q=0.3) for tn, sub in terc.items()}
    _, cal, table = calibrate(bl4, P, F)
    out["expected_return_calibration_12m"] = {"oos": cal, "latest_table_by_decile": table}
    out["_scores"] = {"ml4": ml4, "blend4": bl4, "rules": rules}
    return out


# ---------------------------------------------------------------- frozen forward tests (versioned)
def vdir(version: str) -> Path:
    return FWD_DIR / version


def _x_at(F: dict, t, feats: list, version: str) -> pd.DataFrame:
    X = v4_inputs(F) if version == V4 else {k: F["R"][k] for k in feats}
    cols = F["mask"].columns[F["mask"].loc[t]]
    return pd.DataFrame({k: X[k].loc[t, cols] for k in feats})


def score_frozen(F: dict, version: str, t) -> pd.DataFrame:
    """scores on month t with a frozen spec and model only (no refitting)"""
    import lightgbm as lgb
    spec = json.loads((vdir(version) / "spec.json").read_text())
    bst = lgb.Booster(model_file=str(vdir(version) / "gbm.txt"))
    feats = spec["ml_features"]
    X = _x_at(F, t, feats, version)
    ml = pd.Series(bst.predict(X), index=X.index, name=t)
    rules = rules_score(F, spec["rules"]).loc[t]
    R1, M1 = rules.to_frame().T, ml.to_frame().T.reindex(columns=rules.index)
    assert list(R1.index) == list(M1.index), "rules and ML rows must align"
    sc = blend(R1, M1).iloc[0].dropna()
    out = pd.DataFrame({"score": sc, "rules": rules.reindex(sc.index), "ml": ml.reindex(sc.index)})
    if version == V4:
        contrib = pd.DataFrame(bst.predict(X, pred_contrib=True)[:, :-1], index=X.index, columns=feats)
        out["drivers_up"] = [", ".join(contrib.loc[t_].nlargest(3).index) for t_ in out.index]
        out["drivers_down"] = [", ".join(contrib.loc[t_].nsmallest(3).index) for t_ in out.index]
        table = spec.get("expected_return_12m_by_decile", {})
        dec = np.floor((out["score"].rank(pct=True) * 10).clip(upper=9.999)).astype(int)
        for c in ("mean", "p10", "p90", "hit_rate"):
            out[f"exp12m_{c}"] = dec.map(lambda d: (table.get(str(d)) or table.get(d) or {}).get(c))
    return out.sort_values("score", ascending=False)


def write_picks(version: str, t, sc: pd.DataFrame) -> Path:
    q_hi, q_lo = sc["score"].quantile(0.8), sc["score"].quantile(0.2)
    rows = {k: {c: (round(float(v), 4) if isinstance(v, (float, np.floating)) else v) for c, v in r.items() if not (isinstance(v, float) and math.isnan(v))}
            for k, r in sc.iterrows()}
    picks = {"as_of": str(t.date()), "version": version, "buy": sorted(sc.index[sc["score"] >= q_hi]),
             "sell": sorted(sc.index[sc["score"] <= q_lo]), "detail": rows}
    p = vdir(version) / f"picks_{t.strftime('%Y-%m')}.json"
    p.write_text(json.dumps(picks, indent=1))
    return p


def freeze_v4(P: dict, res: dict) -> dict:
    vd = vdir(V4)
    if (vd / "spec.json").exists():
        raise RuntimeError("research-v4 is already frozen; a changed model must be a new version")
    vd.mkdir(parents=True, exist_ok=True)
    F = features(P)
    asof = P["me"][-1]
    X = v4_inputs(F)
    feats = sorted(X)
    fwd = ST.forward_returns(P["rets"], P["delist"], 3).reindex(index=P["me"], columns=P["uni"].columns).where(F["mask"])
    y = I.ind_relative(fwd, F["ind"]).rank(axis=1, pct=True) - 0.5
    D = _long(X, F["mask"], feats, y)
    cut = asof - pd.offsets.MonthEnd(4)
    b = _train(D[(D["date"] <= cut) & (D["date"] >= pd.Timestamp("2011-07-01")) & D["y"].notna()], feats)
    b.save_model(str(vd / "gbm.txt"))
    spec = {"version": V4, "frozen_on": date.today().isoformat(), "data_through": str(asof.date()), "research_only": True,
            "rules": RULES, "ml_features": feats, "ml_params": V4_PARAMS, "ml_rounds": V4_ROUNDS, "monotone": MONO,
            "bear_off": list(BEAR_OFF), "ml_trained_on_labels_through": str(cut.date()),
            "blend": "mean of v3 rules percentile and v4 ML percentile", "buy": "top quintile", "sell": "bottom quintile",
            "expected_return_12m_by_decile": res["expected_return_calibration_12m"]["latest_table_by_decile"],
            "expected_return_note": "decile 9 = best; 12-month return vs the equal-weight S&P 500 member average, from walk-forward outcomes realised by the freeze date",
            "rule": "the spec may not be changed; a changed model is a new version with a new freeze date"}
    (vd / "spec.json").write_text(json.dumps(spec, indent=1))
    p = write_picks(V4, asof, score_frozen(F, V4, asof))
    return {"spec": str(vd / "spec.json"), "picks": str(p)}


def record(P: dict) -> dict:
    """score every month after each frozen version's data_through that has no list yet; never overwrites a list"""
    F = features(P)
    out = {}
    for vd in sorted(d for d in FWD_DIR.iterdir() if (d / "spec.json").exists()):
        spec = json.loads((vd / "spec.json").read_text())
        for t in P["me"][P["me"] > pd.Timestamp(spec["data_through"])]:
            if not (vd / f"picks_{t.strftime('%Y-%m')}.json").exists():
                out.setdefault(vd.name, []).append(str(write_picks(vd.name, t, score_frozen(F, vd.name, t))))
    return out


def track() -> dict:
    """realised returns of every frozen BUY / SELL list after its date (Yahoo adjusted closes; live tickers only;
    a name that stops trading is reported, not filled)"""
    import yfinance as yf
    out = {}
    for f in sorted(FWD_DIR.glob("*/picks_*.json")):
        p = json.loads(f.read_text())
        start = pd.Timestamp(p["as_of"])
        tick = sorted(set(p["buy"]) | set(p["sell"]) | {"^SP500TR"})
        px = yf.download([t.replace(".", "-") for t in tick], start=str(start.date()), auto_adjust=True, progress=False)["Close"]
        px = px[px.index >= start]
        key = f"{p['version']} {p['as_of']}"
        if len(px) < 2:
            out[key] = {"note": "no data after the list date yet"}
            continue
        r = px.ffill().iloc[-1] / px.bfill().iloc[0] - 1
        g = lambda L: [t.replace(".", "-") for t in L]  # noqa: E731
        out[key] = {"through": str(px.index[-1].date()), "buy": float(r.reindex(g(p["buy"])).mean()),
                    "sell": float(r.reindex(g(p["sell"])).mean()), "sp500_tr": float(r.get("^SP500TR")),
                    "missing": sorted(t for t in g(p["buy"] + p["sell"]) if pd.isna(r.get(t)))}
    return out
