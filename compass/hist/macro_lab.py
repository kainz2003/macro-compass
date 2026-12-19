"""Macro-to-market transmission experiments (research only; nothing feeds production).

Data (long history, monthly, decision at month end t):
  * market series that are not revised: Moody's Baa / Aaa, 10y Treasury (GS10, 1953+), 3m bill (TB3MS, 1934+);
    monthly averages are complete at month end -> usable at t
  * revised series: ALFRED FIRST RELEASES (INDPRO 1927+, CPI 1972+, UNRATE 1960+), each usable only from its first
    publication date (< t). First-release levels change index base over time (IP 1927 = 106.0, today ~6.6; CPI
    rebased 1988): any growth window that crosses a monthly log move > 0.2 is set missing, never bridged.
  * Kenneth French library: 49 industries (value weighted), FF5 (1963+), momentum UMD (1927+): CRSP-based,
    survivorship-free, before costs, not investable as such.

Experiments (all rules PRE-SPECIFIED from the literature or fixed thresholds; no parameter search):
  E1 momentum: raw UMD vs volatility-scaled (Barroso & Santa-Clara) vs bear-state switch (Daniel & Moskowitz) vs
     credit-stress switch; by sub-period (pre/post publication)
  E2 factor timing: regime-conditional factor weights (expanding window, shrunk to the unconditional mean) vs
     unconditional mean weights vs equal weight, FF5 + UMD, 1983+ out of sample
  E3 market exposure: macro risk-off rules (credit stress, inverted curve, rising unemployment) vs trend vs
     volatility targeting, each compared with a CONSTANT-MIX portfolio holding the same average equity weight
  E4 macro -> industry: rolling industry sensitivities to lagged macro CHANGES -> industry forecast ranks; IC vs
     industry momentum and the incremental IC after controlling for momentum
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import store

MONTH = pd.offsets.MonthEnd(0)


def _me(s: pd.Series) -> pd.Series:
    s.index = pd.to_datetime(s.index) + MONTH
    return s


def first_release_panel(rows: list, ends: pd.DatetimeIndex, max_jump: float = 0.2) -> pd.DataFrame:
    """[[period, first, known_from, latest]] -> per decision date: latest known period's level, 12m and 3m log
    growth within first releases (missing if a base break lies in the window)"""
    df = pd.DataFrame(rows, columns=["period", "v", "known", "latest"])
    df["period"], df["known"] = pd.to_datetime(df["period"]), pd.to_datetime(df["known"])
    df = df.sort_values("period").set_index("period")
    lv = np.log(df["v"].where(df["v"] > 0))
    jump = lv.diff().abs() > max_jump
    out = []
    for t in ends:
        k = df[df["known"] < t]
        if k.empty:
            out.append((np.nan, np.nan, np.nan)); continue
        p = k.index[-1]
        def g(m):
            q = p - pd.DateOffset(months=m)
            if q not in k.index or jump.loc[(jump.index > q) & (jump.index <= p)].any():
                return np.nan
            return float(lv.loc[p] - lv.loc[q])
        out.append((float(k["v"].iloc[-1]), g(12), g(3)))
    return pd.DataFrame(out, index=ends, columns=["level", "g12", "g3"])


def load_panel() -> dict:
    raw = store.read(store.path("macro", "long_monthly.json.gz"))
    s = {k: _me(pd.Series({r[0]: r[1] for r in raw[k]})) for k in ("BAA", "AAA", "GS10", "TB3MS")}
    fr = store.root() / "french"
    from .. import research_data as rd
    def monthly(name):
        d = rd.french(name, fr)
        k = next(k for k, v in d.items() if v.index.freqstr.startswith("M") and ("Value Weighted" in k or "Weighted" not in k))
        x = d[k].replace([-99.99, -999.0], np.nan) / 100
        x.index = x.index.to_timestamp(how="end").normalize()
        x.columns = [c.strip() for c in x.columns]
        return x
    ind, f3, f5, umd = (monthly(n) for n in ("49_Industry_Portfolios", "F-F_Research_Data_Factors",
                                              "F-F_Research_Data_5_Factors_2x3", "F-F_Momentum_Factor"))
    ends = f3.index
    M = pd.DataFrame(index=ends)
    M["credit"] = (s["BAA"] - s["GS10"]).reindex(ends)
    M["credit_baa_aaa"] = (s["BAA"] - s["AAA"]).reindex(ends)
    M["curve"] = (s["GS10"] - s["TB3MS"]).reindex(ends)
    M["gs10"] = s["GS10"].reindex(ends)
    for k, name in (("INDPRO_first", "ip"), ("CPIAUCSL_first", "cpi"), ("UNRATE_first", "unrate")):
        p = first_release_panel(raw[k], ends)
        if name == "unrate":
            M["unrate"] = p["level"]
        else:
            M[f"{name}_g12"], M[f"{name}_g3"] = p["g12"], p["g3"]
    M["sahm"] = M["unrate"].rolling(3).mean() - M["unrate"].rolling(3).mean().rolling(12).min().shift(1)
    apply_ip_correction(M)
    return {"macro": M, "ind": ind, "f3": f3, "f5": f5, "umd": umd.iloc[:, 0].rename("UMD")}


def apply_ip_correction(M: pd.DataFrame) -> None:
    """DATA CORRECTION 2026-12-19 (ledgered, not a trial; claude/zero_trial_v1/IP_CORRECTION.md).
    The first-release INDPRO growth mixed vintages (each level from its own first release, so a 12m change spans
    re-basings). Replace ip_g12/ip_g3 with as-published growth: both ends from the same ALFRED vintage known at the
    decision date (pitstore.growth_asof, log). The old values are kept as ip_g12_legacy / ip_g3_legacy."""
    from . import pitstore
    M["ip_g12_legacy"], M["ip_g3_legacy"] = M["ip_g12"], M["ip_g3"]
    try:
        v = pitstore.load("INDPRO")
    except Exception as e:  # never fall back silently to the mixed-vintage series
        raise RuntimeError("as-published INDPRO vintages missing: run pitstore.ingest('INDPRO')") from e
    for col, mo in (("ip_g12", 12), ("ip_g3", 3)):
        M[col] = [pitstore.growth_asof(v, t, months=mo) for t in M.index]
    M.attrs["ip_source"] = "ALFRED as-published (same-vintage) growth; legacy columns retained"


# ---------------------------------------------------------------- statistics
def stats(r: pd.Series, rf: pd.Series | None = None) -> dict:
    r = r.dropna()
    if len(r) < 24:
        return {"months": len(r)}
    ex = r - (rf.reindex(r.index).fillna(0) if rf is not None else 0)
    nav = (1 + r).cumprod()
    dd = nav / nav.cummax() - 1
    down = ex[ex < 0]
    q = r.quantile(0.05)
    cagr = float(nav.iloc[-1] ** (12 / len(r)) - 1)
    mdd = float(dd.min())
    return {"months": len(r), "cagr": cagr, "vol": float(r.std() * math.sqrt(12)),
            "sharpe": float(ex.mean() / ex.std() * math.sqrt(12)) if ex.std() > 0 else None,
            "sortino": float(ex.mean() * 12 / (down.std() * math.sqrt(12))) if len(down) > 2 else None,
            "max_dd": mdd, "calmar": cagr / abs(mdd) if mdd < 0 else None, "cvar_5": float(r[r <= q].mean()),
            "worst": float(r.min()), "skew": float(r.skew())}


def boot_diff(a: pd.Series, b: pd.Series, f, n: int = 1000, block: int = 12, seed: int = 3) -> tuple[float, float]:
    """block-bootstrap 90% CI of f(a) - f(b) on aligned months"""
    x = pd.concat([a, b], axis=1).dropna().values
    rng = np.random.default_rng(seed)
    nb = math.ceil(len(x) / block)
    d = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + block) % len(x) for s in rng.integers(0, len(x), nb)])[: len(x)]
        d.append(f(x[idx, 0]) - f(x[idx, 1]))
    return float(np.quantile(d, 0.05)), float(np.quantile(d, 0.95))


def _sh(x):
    return x.mean() / x.std() * math.sqrt(12) if x.std() > 0 else 0.0


def _mdd(x):
    n = np.cumprod(1 + x)
    return float((n / np.maximum.accumulate(n) - 1).min())


PERIODS = {"1927-1963": ("1927-01", "1963-12"), "1964-2001": ("1964-01", "2001-12"), "2002-2026": ("2002-01", "2026-12"),
           "2009-2026": ("2009-01", "2026-12")}


def by_period(series: dict, rf: pd.Series) -> dict:
    return {p: {k: stats(v.loc[a:b], rf) for k, v in series.items()} for p, (a, b) in PERIODS.items()}


# ---------------------------------------------------------------- E1 momentum
def e1_momentum(P: dict) -> dict:
    u, mkt, rf, M = P["umd"], P["f3"]["Mkt-RF"], P["f3"]["RF"], P["macro"]
    vol6 = u.rolling(6).std().shift(1) * math.sqrt(12)                       # known at t-1 close
    w_vol = (0.12 / vol6).clip(upper=2.0)
    bear = ((1 + mkt + rf).rolling(24).apply(np.prod, raw=True) - 1).shift(1) < 0
    mvar = mkt.rolling(6).var().shift(1)
    hi_var = mvar > mvar.expanding(60).median()
    cs = M["credit_baa_aaa"].shift(1)                                     # Baa-Aaa: available 1926+
    stress = cs > cs.rolling(60).median()
    out = {"raw": u, "vol_scaled": w_vol * u, "bear_off": u.where(~bear, 0.0), "bear_hivol_off": u.where(~(bear & hi_var), 0.0),
           "credit_stress_off": u.where(~stress.fillna(False), 0.0)}
    res = {"by_period": by_period(out, None)}
    # crash anatomy: momentum in 'rebound' months (bear state and market up this month)
    reb = bear & (mkt > 0)
    res["rebound_months"] = {"n": int(reb.sum()), "umd_mean_rebound": float(u[reb].mean()), "umd_mean_other": float(u[~reb].mean())}
    for k in ("vol_scaled", "bear_off", "credit_stress_off"):
        a, b = out[k].loc["2002":], out["raw"].loc["2002":]
        res[f"post2002_{k}_minus_raw"] = {"sharpe_ci90": boot_diff(a, b, _sh), "maxdd_ci90": boot_diff(a, b, _mdd)}
    res["share_off"] = {"bear": float(bear.mean()), "credit_stress": float(stress.mean())}
    return res


# ---------------------------------------------------------------- E2 factor timing
REGIMES = {"credit_widening": lambda M: (M["credit"] - M["credit"].shift(12)) > 0,
           "curve_inverted": lambda M: M["curve"] < 0,
           "growth_falling": lambda M: (M["ip_g12"] - M["ip_g12"].shift(6)) < 0,
           "inflation_rising": lambda M: (M["cpi_g12"] - M["cpi_g12"].shift(6)) > 0,
           "unemployment_rising": lambda M: M["sahm"] >= 0.3}


def e2_factor_timing(P: dict, start: str = "1983-01", shrink: float = 0.5, min_obs: int = 120) -> dict:
    F = pd.concat([P["f5"][["SMB", "HML", "RMW", "CMA"]], P["umd"]], axis=1).dropna()
    M = P["macro"].reindex(F.index)
    R = {k: f(M).astype(float).where(M.notna().any(axis=1)) for k, f in REGIMES.items()}
    out = {}
    def run(state):
        rets = []
        for i, t in enumerate(F.index):
            if t < pd.Timestamp(start):
                continue
            past = F.iloc[:i]                                      # returns through t-1 (weights set at t-1 close)
            if len(past) < min_obs:
                continue
            mu = past.mean()
            if state is not None:
                s_now = state.shift(1).iloc[i]
                if pd.notna(s_now):
                    same = past[state.shift(1).iloc[:i] == s_now]
                    if len(same) >= 36:
                        mu = shrink * mu + (1 - shrink) * same.mean()
            w = (mu.clip(lower=0) / past.var())
            w = w / w.sum() if w.sum() > 0 else pd.Series(1 / F.shape[1], F.columns)
            rets.append((t, float((w * F.iloc[i]).sum())))
        return pd.Series(dict(rets))
    ew = F.loc[start:].mean(axis=1)
    base = run(None)
    out["equal_weight"] = stats(ew)
    out["unconditional_mean_var"] = stats(base)
    for k, st in R.items():
        r = run(st)
        out[f"timed_{k}"] = stats(r) | {"sharpe_minus_uncond_ci90": boot_diff(r, base, _sh)}
    # descriptive: conditional factor means by regime, whole sample (NOT a test)
    desc = {}
    for k, st in R.items():
        s = st.shift(1).reindex(F.index)
        desc[k] = {"share": float(s.mean()), **{f: {"in": float(F.loc[s == 1, f].mean() * 12), "out": float(F.loc[s == 0, f].mean() * 12)} for f in F.columns}}
    out["descriptive_annual_means_by_regime"] = desc
    return out


# ---------------------------------------------------------------- E3 market exposure
def e3_exposure(P: dict, start: str = "1954-01") -> dict:
    mkt, rf, M = P["f3"]["Mkt-RF"], P["f3"]["RF"], P["macro"]
    r_m = (mkt + rf).loc[start:]
    rf_ = rf.loc[start:]
    Ms = M.shift(1).reindex(r_m.index)                                       # known at t-1 close
    cz = (Ms["credit"] - Ms["credit"].rolling(36).mean()) / Ms["credit"].rolling(36).std()
    price = (1 + r_m).cumprod()
    trend = (price.shift(1) > price.shift(1).rolling(10).mean())
    vol12 = mkt.rolling(12).std().shift(1).reindex(r_m.index) * math.sqrt(12)
    rules = {"credit_stress": (cz > 1).map({True: 0.5, False: 1.0}),
             "curve_inverted": (Ms["curve"] < 0).map({True: 0.5, False: 1.0}),
             "unemployment_rising": (Ms["sahm"] >= 0.3).map({True: 0.5, False: 1.0}),
             "macro_any2": ((cz > 1).astype(int) + (Ms["curve"] < 0).astype(int) + (Ms["sahm"] >= 0.3).astype(int) >= 2).map({True: 0.5, False: 1.0}),
             "trend_10m": trend.map({True: 1.0, False: 0.5}),
             "vol_target_15": (0.15 / vol12).clip(upper=1.0)}
    res = {"buy_and_hold": stats(r_m, rf_)}
    for k, w in rules.items():
        w = w.reindex(r_m.index).ffill().fillna(1.0)
        strat = w * r_m + (1 - w) * rf_
        cm = w.mean() * r_m + (1 - w.mean()) * rf_
        res[k] = {"avg_exposure": float(w.mean()), "switches_per_year": float((w.diff().abs() > 0).sum() / len(w) * 12),
                  "cost_drag_10bp_per_switch_pct_yr": float(w.diff().abs().sum() / len(w) * 12 * 0.10), "strategy": stats(strat, rf_), "constant_mix": stats(cm, rf_),
                  "sharpe_minus_constmix_ci90": boot_diff(strat - rf_, cm - rf_, _sh),
                  "maxdd_minus_constmix_ci90": boot_diff(strat, cm, _mdd),
                  "post1990": {"strategy": stats(strat.loc["1990":], rf_), "constant_mix": stats(cm.loc["1990":], rf_)}}
    return res


# ---------------------------------------------------------------- E4 macro -> industry
def e4_industry(P: dict, start: str = "1975-01", window: int = 120) -> dict:
    from ..research import ic_series
    ind, mkt, rf, M = P["ind"], P["f3"]["Mkt-RF"], P["f3"]["RF"], P["macro"]
    rel = ind.sub(mkt + rf, axis=0)                                           # industry minus market
    X = pd.DataFrame({"d_credit": M["credit"].diff(3), "d_curve": M["curve"].diff(3), "d_gs10": M["gs10"].diff(3),
                      "d_ip": M["ip_g12"].diff(3), "d_cpi": M["cpi_g12"].diff(3)}).reindex(rel.index)
    Xl = X.shift(1)                                                           # macro known at t-1 explains return in t
    fc = pd.DataFrame(index=rel.index, columns=rel.columns, dtype=float)
    for i, t in enumerate(rel.index):
        if t < pd.Timestamp(start) or i < window + 2:
            continue
        xs, ys = Xl.iloc[i - window:i], rel.iloc[i - window:i]
        ok = xs.notna().all(axis=1)
        if ok.sum() < 60 or X.iloc[i - 1].isna().any():
            continue
        A = np.column_stack([np.ones(ok.sum()), xs[ok].values])
        x_now = X.iloc[i - 1].values                                          # latest macro change, known at t-1
        for c in rel.columns:
            y = ys[c][ok]
            if y.notna().sum() < 60:
                continue
            m = y.notna().values
            b = np.linalg.lstsq(A[m], y.values[m], rcond=None)[0]
            fc.at[t, c] = float(b[1:] @ x_now)                                 # macro part only (no intercept)
    mom = (1 + rel).rolling(11).apply(np.prod, raw=True).shift(2) - 1         # 12-1 relative momentum, known at t-1
    lab = rel                                                                  # return in month t
    ic_macro = ic_series(fc, lab, min_n=30).loc[start:]
    ic_mom = ic_series(mom.where(fc.notna()), lab, min_n=30).loc[start:]
    # incremental: macro forecast residualised on momentum, cross-sectionally
    resid = fc.copy()
    for t in fc.index:
        a, b = fc.loc[t], mom.loc[t]
        ok = a.notna() & b.notna()
        if ok.sum() > 10:
            ra, rb = a[ok].rank(), b[ok].rank()
            beta = np.cov(ra, rb)[0, 1] / rb.var()
            resid.loc[t, ok] = ra - beta * rb
    ic_inc = ic_series(resid, lab, min_n=30).loc[start:]
    from .study import nw_t
    def s(ic):
        return {"months": int(ic.notna().sum()), "mean_ic": float(ic.mean()), "nw_t": nw_t(ic, 1),
                "post2002_mean_ic": float(ic.loc["2002":].mean()), "post2002_t": nw_t(ic.loc["2002":], 1)}
    q = {}
    for name, sc in (("macro", fc), ("momentum", mom.where(fc.notna()))):
        r = []
        for t in sc.index:
            x = sc.loc[t].dropna()
            if len(x) >= 30:
                hi, lo = x[x >= x.quantile(0.8)].index, x[x <= x.quantile(0.2)].index
                r.append((t, float(lab.loc[t, hi].mean() - lab.loc[t, lo].mean())))
        q[name] = stats(pd.Series(dict(r)))
    return {"ic_macro": s(ic_macro), "ic_momentum": s(ic_mom), "ic_macro_beyond_momentum": s(ic_inc), "q5_minus_q1": q}


def run_all(out: str | None = "claude/phase_d_macro_lab.json") -> dict:
    """all experiments; writes derived statistics only (no vendor rows)"""
    import json
    P = load_panel()
    res = {"generated": pd.Timestamp.now(tz="UTC").isoformat(), "research_only": True,
           "data": "Kenneth French library (CRSP-based, before costs) + FRED market series + ALFRED first releases",
           "E1_momentum": e1_momentum(P), "E2_factor_timing": e2_factor_timing(P), "E3_exposure": e3_exposure(P),
           "E4_industry": e4_industry(P), "E5_international": e5_international(P)}
    if out:
        with open(out, "w") as f:
            json.dump(res, f, indent=1, default=lambda x: None if isinstance(x, float) and not math.isfinite(x) else str(x))
    return res


# ---------------------------------------------------------------- E5 out-of-sample: non-US markets, unrevised inputs
INTL = {"GBR": "^FTSE", "DEU": "^GDAXI", "JPN": "^N225", "CAN": "^GSPTSE", "AUS": "^AORD", "FRA": "^FCHI",
        "CHE": "^SSMI", "NLD": "^AEX", "ESP": "^IBEX", "SWE": "^OMX", "KOR": "^KS11", "ITA": "FTSEMIB.MI"}
ISO2 = {"GBR": "GB", "DEU": "DE", "JPN": "JP", "CAN": "CA", "AUS": "AU", "FRA": "FR", "CHE": "CH", "NLD": "NL", "ESP": "ES",
        "SWE": "SE", "KOR": "KR", "ITA": "IT"}


def intl_data(force: bool = False) -> dict:
    """index month-end closes (Yahoo, price index; DAX is a total-return index) and OECD 10y / 3m rates (FRED;
    market interest rates are not revised). Cached in HIST_DIR/macro/intl.pkl"""
    import json as _j
    p = store.path("macro", "intl.pkl")
    if p.exists() and not force:
        return pd.read_pickle(p)
    import yfinance as yf
    from .. import pit
    from .macro import _key
    out = {}
    for cc, sym in INTL.items():
        h = yf.Ticker(sym).history(period="max", interval="1d", auto_adjust=False)
        if h.empty:
            continue
        c = h["Close"]
        c.index = pd.to_datetime(c.index).tz_localize(None)
        px = c.resample("ME").last()
        rates = {}
        c2 = ISO2[cc]
        for k, sid in (("y10", f"IRLTLT01{c2}M156N"), ("r3", f"IR3TIB01{c2}M156N")):
            obs = _j.loads(pit._http(pit.FRED_OBS, {"series_id": sid, "api_key": _key(), "file_type": "json"}) or "{}").get("observations", [])
            s = pd.Series({pd.Timestamp(o["date"]) + MONTH: float(o["value"]) for o in obs if o.get("value") not in (".", "", None)})
            rates[k] = s
        out[cc] = {"symbol": sym, "px": px, **rates}
    pd.to_pickle(out, p)
    return out


def e5_international(P: dict, D: dict | None = None, min_months: int = 180) -> dict:
    """E3 rules that need no revised data, applied to each non-US market (monthly averages of rates are known at the
    month end; the decision for month t+1 uses data to t):
      curve_inverted (local 10y - 3m < 0) -> half equity; credit_stress (US Baa-10y z > 1, a global risk proxy);
      trend_10m (local index below its 10-month average); each vs a constant mix with the same average exposure.
    Cash earns the local 3-month rate. Unemployment rules are NOT tested: non-US unemployment is revised and has no
    vintage archive here (that would repeat the look-ahead of the earlier OECD CLI study)."""
    D = D or intl_data()
    M = P["macro"]
    cz = (M["credit"] - M["credit"].rolling(36).mean()) / M["credit"].rolling(36).std()
    res, agg = {}, {}
    for cc, d in D.items():
        px = d["px"].dropna()
        r = px.pct_change().dropna()
        cash = (d.get("r3", pd.Series(dtype=float)).reindex(r.index).ffill() / 1200).shift(1)
        if r.size < min_months or cash.notna().sum() < min_months:
            res[cc] = {"months": int(r.size), "note": "too short or no local short rate"}
            continue
        ok = cash.notna()
        r, cash = r[ok], cash[ok]
        curve = (d["y10"] - d["r3"]).reindex(r.index).shift(1)
        sig = {"curve_inverted": (curve < 0), "credit_stress": (cz.reindex(r.index).shift(1) > 1),
               "trend_10m": (px.shift(1) < px.shift(1).rolling(10).mean()).reindex(r.index)}
        sig["curve_or_credit"] = sig["curve_inverted"] | sig["credit_stress"]
        rr = {"start": str(r.index[0].date()), "months": int(r.size), "buy_and_hold": stats(r, cash)}
        for k, s in sig.items():
            w = s.map({True: 0.5, False: 1.0}).astype(float).fillna(1.0)
            strat = w * r + (1 - w) * cash
            cm = w.mean() * r + (1 - w.mean()) * cash
            a, b = stats(strat, cash), stats(cm, cash)
            rr[k] = {"avg_exposure": float(w.mean()), "share_risk_off": float((w < 1).mean()), "strategy": a, "constant_mix": b,
                     "d_sharpe": (a["sharpe"] or 0) - (b["sharpe"] or 0), "d_maxdd": a["max_dd"] - b["max_dd"],
                     "d_cvar5": a["cvar_5"] - b["cvar_5"]}
            agg.setdefault(k, []).append((rr[k]["d_sharpe"], rr[k]["d_maxdd"], rr[k]["d_cvar5"]))
        res[cc] = rr
    summary = {k: {"markets": len(v), "sharpe_better": int(sum(x[0] > 0 for x in v)), "maxdd_better": int(sum(x[1] > 0 for x in v)),
                   "cvar_better": int(sum(x[2] > 0 for x in v)), "median_d_sharpe": float(np.median([x[0] for x in v])),
                   "median_d_maxdd_pp": float(np.median([x[1] for x in v]) * 100)} for k, v in agg.items()}
    return {"summary": summary, "markets": res}
