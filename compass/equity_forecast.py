"""Equity-market and sector expected returns, risk and out-of-sample validation (docs/equity_forecasts.json).

UNIVERSES
  markets  30 country ETFs (macro panel, monthly since 1993-2012; USD, so currency is included) plus global index
           ETFs when the panel carries them (ACWI, EFA, EEM, VGK, QQQ...): US, Europe, Canada, Japan, China, EM, world.
  sectors  11 GICS-style sectors. Backtest: Kenneth French 49 US industries aggregated to sectors (1926+, CRSP-based,
           survivorship-free, not investable; book-to-market known from July of each year). Current values: the same
           data plus sector-ETF risk measures, and sector fundamentals from Yahoo analyst data where available.
MODEL (pre-specified; nothing is tuned on the evaluation period)
  baseline   expanding historical mean of 12-month log returns per asset, shrunk 50% to the cross-asset mean
  signals    12-1 momentum, 5-year reversal (log price vs its 60-month average), 12-month volatility, and where available
             book-to-market (sectors) and macro: OECD CLI 3-month change (2-month publication lag) and 6-month
             policy-rate change (1-month lag) for markets
  ridge      pooled ridge regression of (12-month forward log return - baseline) on signals standardised with the
             training sample; penalty fixed at 0.1 x training rows; refitted every 12 months on targets fully realised
             before the forecast date (no overlap leakage)
  forecast   baseline + ridge adjustment. If the walk-forward test does not show positive out-of-sample R^2 AND a
             rank-IC t-stat above 2, the published expected return is the baseline (the model is shown, not used).
EVALUATION (walk-forward, every month from the first date with 10 years of training data)
  OOS R^2 vs the baseline (Campbell-Thompson), mean monthly rank IC with a t-stat on non-overlapping annual samples,
  top-minus-bottom tercile 12-month return spread, directional hit rate vs the baseline; momentum-only IC as a
  simple benchmark. Overlapping 12-month targets inflate the number of observations: only the annual-sample t-stats
  are used for decisions.
RISK  EWMA volatility (lambda 0.94, monthly, annualised), historical 5% quantile and CVaR of 12-month returns, 10-year
  maximum drawdown, macro sensitivities (OLS betas of monthly returns on CLI and policy-rate changes; sectors: on
  first-release US industrial production and CPI changes when the point-in-time store is present).
NOT AVAILABLE without licensed data: country-level P/E histories and consensus earnings (so no country ERP or
  earnings-revision signal). The US equity risk premium uses the S&P 500 forward earnings yield from Yahoo when
  present, minus the point-in-time 10-year real yield.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .history import read_json, write_json_atomic

REGIONS = {"USA": "United States", "CAN": "Canada", "JPN": "Japan", "CHN": "China", "GBR": "Europe", "DEU": "Europe", "FRA": "Europe", "ITA": "Europe",
           "ESP": "Europe", "NLD": "Europe", "CHE": "Europe", "SWE": "Europe", "DNK": "Europe", "NOR": "Europe", "BEL": "Europe", "POL": "Emerging",
           "TUR": "Emerging", "ZAF": "Emerging", "BRA": "Emerging", "MEX": "Emerging", "CHL": "Emerging", "IND": "Emerging", "IDN": "Emerging",
           "KOR": "Emerging", "TWN": "Emerging", "THA": "Emerging", "SAU": "Emerging", "ISR": "Developed other", "AUS": "Developed other", "SGP": "Developed other"}
INDEX_ETFS = {"ACWI": "World (MSCI ACWI)", "URTH": "Developed world (MSCI World)", "EFA": "Developed ex-US (EAFE)", "VGK": "Europe (FTSE Developed Europe)",
              "EEM": "Emerging markets (MSCI EM)", "QQQ": "Nasdaq 100", "IWM": "US small caps (Russell 2000)", "FXI": "China large caps"}
LAMBDA = 0.1
MIN_TRAIN_MONTHS = 120


# ------------------------------------------------------------------ features
def prices_frame(series: dict[str, list]) -> pd.DataFrame:
    cols = {}
    for k, obs in series.items():
        s = pd.Series({pd.Period(o[0][:7], "M"): float(o[1]) for o in obs if o[1] is not None and o[1] > 0})
        if len(s):
            cols[k] = s[~s.index.duplicated(keep="last")]
    return pd.DataFrame(cols).sort_index()


def base_features(P: pd.DataFrame) -> dict[str, pd.DataFrame]:
    lp = np.log(P)
    return {"mom_12_1": lp.shift(1) - lp.shift(12),
            "rev_60": lp - np.log(P.rolling(60, min_periods=60).mean()),
            "vol_12": lp.diff().rolling(12, min_periods=12).std() * math.sqrt(12)}


def forward(P: pd.DataFrame, h: int = 12) -> pd.DataFrame:
    return np.log(P.shift(-h) / P)


def baseline_frame(P: pd.DataFrame, h: int = 12, shrink: float = 0.5) -> pd.DataFrame:
    """at month t: expanding mean of h-month log returns REALISED by t (ending at or before t)"""
    past = np.log(P / P.shift(h))                       # return ending at t: known at t
    own = past.expanding(min_periods=36).mean()
    pooled = past.stack().groupby(level=0).mean().expanding(min_periods=36).mean()
    return own.mul(1 - shrink).add(pooled * shrink, axis=0)


def lag_frame(df: pd.DataFrame, months: int) -> pd.DataFrame:
    return df.shift(months)


# ------------------------------------------------------------------ model
def _ridge(X: np.ndarray, y: np.ndarray, lam: float) -> np.ndarray:
    k = X.shape[1]
    return np.linalg.solve(X.T @ X + lam * np.eye(k), X.T @ y)


def _stack(feats: dict[str, pd.DataFrame], months, assets) -> pd.DataFrame:
    return pd.DataFrame({n: f.reindex(index=months, columns=assets).stack(future_stack=True) for n, f in feats.items()})


def fit(feats: dict[str, pd.DataFrame], target: pd.DataFrame, base: pd.DataFrame, months) -> dict | None:
    """ridge on rows (s, asset) for s in months with complete data"""
    names = list(feats)
    X = _stack(feats, months, target.columns)
    y = (target - base).reindex(index=months).stack(future_stack=True)
    d = X.join(y.rename("y")).dropna()
    if len(d) < 60:
        return None
    mu, sd = d[names].mean(), d[names].std().replace(0, 1)
    Z = ((d[names] - mu) / sd).to_numpy()
    beta = _ridge(Z, d["y"].to_numpy(), LAMBDA * len(d))
    return {"names": names, "mu": mu, "sd": sd, "beta": beta, "n": len(d)}


def predict(m: dict, feats: dict[str, pd.DataFrame], t, assets) -> pd.Series:
    x = pd.DataFrame({n: feats[n].reindex(columns=assets).loc[t] if t in feats[n].index else pd.Series(np.nan, index=assets) for n in m["names"]})
    return ((x - m["mu"]) / m["sd"]).to_numpy() @ m["beta"] if len(x) else pd.Series(dtype=float), x


def walk_forward(P: pd.DataFrame, feats: dict[str, pd.DataFrame], h: int = 12, refit: int = 12, min_train: int = MIN_TRAIN_MONTHS) -> dict:
    fwd, base = forward(P, h), baseline_frame(P, h)
    months = list(P.index)
    first = months[0] + min_train + h
    preds, model, last_fit = {}, None, None
    for t in months:
        if t < first:
            continue
        if model is None or (t - last_fit).n >= refit:
            train = [s for s in months if s + h <= t]                         # targets fully realised by t
            model = fit(feats, fwd, base, train)
            last_fit = t
        if model is None:
            continue
        adj, _ = predict(model, feats, t, P.columns)
        preds[t] = pd.Series(adj, index=P.columns) + base.loc[t]
    pred = pd.DataFrame(preds).T
    return {"pred": pred, "base": base.reindex(pred.index), "actual": fwd.reindex(pred.index)}


def evaluate(wf: dict, feats: dict[str, pd.DataFrame], h: int = 12) -> dict:
    pred, base, act = wf["pred"], wf["base"], wf["actual"]
    m = pred.notna() & base.notna() & act.notna()
    if m.to_numpy().sum() < 50:
        return {"insufficient": "fewer than 50 realised out-of-sample forecasts"}
    e_m, e_b = (act - pred)[m], (act - base)[m]
    r2 = 1 - np.nansum(e_m.to_numpy() ** 2) / np.nansum(e_b.to_numpy() ** 2)
    ics, mics, spreads, hits = {}, {}, [], []
    mom = feats["mom_12_1"].reindex(index=pred.index, columns=pred.columns)
    for t in pred.index:
        ok = m.loc[t]
        if ok.sum() < 5:
            continue
        p, a = pred.loc[t][ok], act.loc[t][ok]
        ics[t] = p.rank().corr(a.rank())
        mm = mom.loc[t][ok]
        if mm.notna().sum() >= 5:
            mics[t] = mm.rank().corr(a.rank())
        q = p.rank(pct=True)
        spreads.append(a[q > 2 / 3].mean() - a[q <= 1 / 3].mean())
        hits.extend(list(np.sign(p - base.loc[t][ok]) == np.sign(a - base.loc[t][ok])))
    ic = pd.Series(ics)
    annual = ic[[t for t in ic.index if t.month == 12]]                  # non-overlapping 12-month targets
    t_ic = annual.mean() / annual.std() * math.sqrt(len(annual)) if len(annual) > 2 and annual.std() > 0 else None
    mic = pd.Series(mics)
    mann = mic[[t for t in mic.index if t.month == 12]]
    sp = pd.Series(spreads)
    return {"period": [str(pred.index[0]), str(pred.index[-1])], "forecasts": int(m.to_numpy().sum()), "oos_r2_vs_baseline": float(r2),
            "mean_rank_ic": float(ic.mean()), "ic_t_annual": None if t_ic is None else float(t_ic), "annual_samples": int(len(annual)),
            "momentum_only_ic": float(mic.mean()) if len(mic) else None, "momentum_only_ic_t_annual": float(mann.mean() / mann.std() * math.sqrt(len(mann))) if len(mann) > 2 and mann.std() > 0 else None,
            "tercile_spread_12m": float(sp.mean()), "hit_rate_vs_baseline": float(np.mean(hits)) if hits else None,
            "model_used": bool(r2 > 0 and t_ic is not None and t_ic > 2)}


# ------------------------------------------------------------------ risk
def risk_block(P: pd.Series) -> dict:
    p = P.dropna()
    if len(p) < 37:
        return {}
    r = np.log(p).diff().dropna()
    w = 0.94 ** np.arange(len(r))[::-1]
    ewma = math.sqrt(float(np.sum(w * (r - r.mean()) ** 2) / w.sum()) * 12)
    r12 = np.log(p / p.shift(12)).dropna()
    q5 = float(np.quantile(r12, 0.05))
    tail = r12[r12 <= q5]
    last10 = p[-120:]
    dd = float((last10 / last10.cummax() - 1).min())
    return {"vol_ewma": ewma, "var5_12m": math.exp(q5) - 1, "cvar5_12m": math.exp(float(tail.mean())) - 1 if len(tail) else None,
            "max_drawdown_10y": dd, "momentum_12_1": float(np.log(p.iloc[-2] / p.iloc[-13])) if len(p) > 13 else None}


def sensitivities(P: pd.Series, drivers: dict[str, pd.Series], months: int = 120) -> list[dict]:
    r = np.log(P).diff()
    X = pd.DataFrame({k: v for k, v in drivers.items()}).reindex(r.index)
    d = X.join(r.rename("r")).dropna().iloc[-months:]
    if len(d) < 36 or not len(X.columns):
        return []
    A = np.column_stack([np.ones(len(d)), d[list(X.columns)].to_numpy()])
    beta, *_ = np.linalg.lstsq(A, d["r"].to_numpy(), rcond=None)
    res = d["r"].to_numpy() - A @ beta
    cov = np.linalg.pinv(A.T @ A) * (res @ res) / max(1, len(d) - A.shape[1])
    se = np.sqrt(np.diag(cov))
    return [{"driver": k, "beta": float(beta[i + 1]), "t": float(beta[i + 1] / se[i + 1]) if se[i + 1] > 0 else None, "months": len(d)} for i, k in enumerate(X.columns)]


# ------------------------------------------------------------------ universes
def market_inputs(panel: dict) -> tuple[pd.DataFrame, dict, dict, dict]:
    S = panel.get("series", {})
    px, names = {}, {}
    for k, v in S.items():
        p = k.split(":")
        if p[0] == "YF" and len(p) == 3:
            px[p[2]] = v["obs"]
            names[p[2]] = f"{p[1]} ({REGIONS.get(p[2], '')})"
        elif p[0] == "YFI":
            px[p[1]] = v["obs"]
            names[p[1]] = INDEX_ETFS.get(p[1], p[1])
    P = prices_frame(px)
    feats = base_features(P)
    cli = prices_frame({iso: S[f"OECD:CLI:{iso}"]["obs"] for iso in P.columns if f"OECD:CLI:{iso}" in S})
    pol = prices_frame({iso: S[f"BIS:CBPOL:{iso}"]["obs"] for iso in P.columns if f"BIS:CBPOL:{iso}" in S})
    macro = {}
    if not cli.empty:
        macro["cli_chg_3"] = lag_frame(cli.diff(3), 2).reindex(index=P.index, columns=P.columns)
    if not pol.empty:
        macro["policy_chg_6"] = lag_frame(pol.diff(6), 1).reindex(index=P.index, columns=P.columns)
    drivers = {"cli": cli, "policy": pol}
    return P, feats | macro, names, drivers


SECTOR_OF_F49 = None


def sector_inputs(french: dict) -> tuple[pd.DataFrame, dict]:
    from .research_data import F49_SECTOR
    rets = french["returns"]
    cols = {}
    for sec in sorted(set(F49_SECTOR.values())):
        inds = [c for c in rets.columns if F49_SECTOR.get(c) == sec]
        if inds:
            cols[sec] = rets[inds].mean(axis=1)                       # equal weight across industries in the sector
    R = pd.DataFrame(cols)
    P = (1 + R.fillna(0)).cumprod()
    feats = base_features(P)
    bm = french.get("bm_annual")
    if bm is not None:
        sb = pd.DataFrame({sec: bm[[c for c in bm.columns if F49_SECTOR.get(c) == sec]].median(axis=1) for sec in P.columns})
        rows = {}
        for t in P.index:                                             # BE/ME for year y is public from July of y
            y = t.year if t.month >= 7 else t.year - 1
            yp = pd.Period(str(y), "Y")
            if yp in sb.index:
                rows[t] = np.log(sb.loc[yp].clip(lower=1e-6))
        feats["log_bm"] = pd.DataFrame(rows).T.reindex(P.index)
    return P, feats


def sector_fundamentals(docs: Path, stocks: list[dict]) -> dict:
    """median analyst revisions, expected EPS growth and revenue growth per sector (Yahoo, unverified), plus breadth"""
    out = {}
    for sec in sorted({s.get("sector") for s in stocks if s.get("sector")}):
        mem = [s for s in stocks if s.get("sector") == sec]
        rev, eg, rg = [], [], []
        for s in mem:
            pr = read_json(Path(docs) / "market/profiles" / f"{s['ticker'].replace('^', '_').replace('=', '_')}.json", None)
            if not pr:
                continue
            tr = (pr.get("analyst") or {}).get("eps_trend") or []
            nxt = next((x for x in tr if "+1y" in str(x.get("period", ""))), None)
            cur = next((x for x in tr if str(x.get("period", "")) == "0y"), None)
            if nxt and nxt.get("current") and nxt.get("30daysAgo"):
                rev.append(nxt["current"] / nxt["30daysAgo"] - 1)
            if nxt and cur and nxt.get("current") and cur.get("current") and cur["current"] > 0:
                eg.append(nxt["current"] / cur["current"] - 1)
            g = (pr.get("info") or {}).get("revenueGrowth")
            if isinstance(g, (int, float)):
                rg.append(g)
        mom = [s["mom_6m"] for s in mem if isinstance(s.get("mom_6m"), (int, float))]
        med = lambda a: float(np.median(a)) if a else None  # noqa: E731
        out[sec] = {"constituents": len(mem), "eps_revision_30d": med(rev), "eps_revision_n": len(rev), "expected_eps_growth_next_year": med(eg),
                    "revenue_growth_ttm": med(rg), "breadth_positive_6m": (sum(1 for x in mom if x > 0) / len(mom)) if mom else None,
                    "source": "Yahoo analyst consensus (unverified) and Macro Compass stock universe; medians"}
    return out


def us_erp(docs: Path, pit_store: dict | None) -> dict | None:
    pr = read_json(Path(docs) / "market/profiles/SPY.json", None) or read_json(Path(docs) / "market/profiles/_GSPC.json", None)
    fpe = ((pr or {}).get("info") or {}).get("forwardPE")
    if not fpe or not pit_store:
        return {"available": False, "reason": "needs the S&P 500 forward P/E (Yahoo profile) and the 10-year real yield (point-in-time store)"}
    from .pit import PIT
    ry = PIT(pit_store).last("DFII10", date.today().isoformat())
    if not ry:
        return {"available": False, "reason": "10-year real yield not in the point-in-time store"}
    return {"available": True, "forward_earnings_yield": 1 / fpe, "real_10y": ry[1] / 100, "erp": 1 / fpe - ry[1] / 100,
            "method": "forward earnings yield minus 10-year TIPS yield (a common, simple ERP proxy)"}


# ------------------------------------------------------------------ assembly
def current(P: pd.DataFrame, feats: dict, ev: dict, h: int = 12) -> dict:
    fwd, base = forward(P, h), baseline_frame(P, h)
    t = P.index[-1]
    train = [s for s in P.index if s + h <= t]
    m = fit(feats, fwd, base, train)
    out = {}
    for a in P.columns:
        b = base[a].get(t)
        if b is None or not np.isfinite(b):
            continue
        row = {"baseline_12m": math.exp(b) - 1, "as_of": str(t)}
        if m:
            x = pd.Series({n: feats[n][a].get(t) if a in feats[n].columns else np.nan for n in m["names"]})
            if x.notna().all():
                z = ((x - m["mu"]) / m["sd"]).to_numpy()
                contrib = z * m["beta"]
                row["model_12m"] = math.exp(b + float(contrib.sum())) - 1
                row["contributions"] = {n: float(c) for n, c in zip(m["names"], contrib)}
                row["signals"] = {n: float(v) for n, v in x.items()}
        used = ev.get("model_used") and "model_12m" in row
        row["expected_12m"] = row["model_12m"] if used else row["baseline_12m"]
        row["basis"] = "model (passed the out-of-sample test)" if used else "baseline (model not validated out of sample)"
        row.update(risk_block(P[a]))
        out[a] = row
    return out


def build(docs: Path, french_cache: Path | None = None, today: str | None = None) -> dict:
    docs = Path(docs)
    panel = read_json(docs / "research/global/macro_panel.json", None) or {}
    pit_store = read_json(docs / "research/pit/macro.json", None)
    res = {"meta": {"generated": today or date.today().isoformat(), "model": "equity-forecast-1.0.0", "method": __doc__.strip(), "horizon_months": 12,
                    "kinds": {"baseline_12m": "historical-mean baseline", "model_12m": "model estimate", "expected_12m": "published estimate (model only if validated)",
                              "vol_ewma/var/cvar/drawdown": "observed-data risk measures", "fundamentals": "consensus (Yahoo, unverified)"}}}
    P, feats, names, drivers = market_inputs(panel)
    if not P.empty:
        wf = walk_forward(P, feats)
        ev = evaluate(wf, feats)
        cur = current(P, feats, ev)
        for a, row in cur.items():
            row["name"] = names.get(a, a)
            row["region"] = REGIONS.get(a, "Index")
            dv = {k: v[a].diff(3).shift(2 if k == "cli" else 1) for k, v in drivers.items() if a in getattr(v, "columns", [])}
            row["macro_sensitivity"] = sensitivities(P[a], dv)
        res["markets"] = {"backtest": ev, "assets": cur}
    data = read_json(docs / "data.json", None) or {}
    fr = None
    if french_cache:
        try:
            from .research_data import french_dataset
            fr = french_dataset(Path(french_cache))
        except Exception as e:  # noqa: BLE001 - the sector backtest is optional (needs the French download)
            res["sectors_note"] = f"French industry data unavailable: {str(e)[:100]}"
    if fr is not None:
        SP, sfe = sector_inputs(fr)
        wf = walk_forward(SP, sfe)
        ev = evaluate(wf, sfe)
        cur = current(SP, sfe, ev)
        fund = sector_fundamentals(docs, data.get("stocks", []))
        if pit_store:
            from .pit import PIT
            Pp = PIT(pit_store)
            yo = {}
            for sid in ("INDPRO", "CPILFESL"):
                if Pp.has(sid):
                    yo[sid] = pd.Series({t: Pp.yoy(sid, (t.to_timestamp(how="end")).date().isoformat()) for t in SP.index[-240:]}, dtype=float)
            drv = {("ip_yoy_chg_3m" if k == "INDPRO" else "core_cpi_yoy_chg_3m"): v.diff(3) for k, v in yo.items()}
        else:
            drv = {}
        names = {c: n for c, n, _ in __import__("compass.config", fromlist=["SECTORS"]).SECTORS}
        for a, row in cur.items():
            row["name"] = names.get(a, a)
            row["fundamentals"] = fund.get(a)
            row["macro_sensitivity"] = sensitivities(SP[a], drv) if drv else []
        res["sectors"] = {"backtest": ev, "assets": cur, "data": "Kenneth French 49 industries -> sectors (equal weight across industries)"}
    else:
        prev = (read_json(docs / "equity_forecasts.json", None) or {}).get("sectors") or {}
        fund = sector_fundamentals(docs, data.get("stocks", [])) if data.get("stocks") else {}
        if prev.get("assets"):                  # keep the last research-run sector model; refresh fundamentals only
            for a, row in prev["assets"].items():
                row["fundamentals"] = fund.get(a, row.get("fundamentals"))
            res["sectors"] = prev | {"carried_from": prev.get("carried_from") or (read_json(docs / "equity_forecasts.json", None) or {}).get("meta", {}).get("generated")}
        else:
            res["sectors"] = {"backtest": {"insufficient": "French industry history not available in this run (the research workflow provides it)"}, "assets": {},
                              "fundamentals": fund}
    res["us_equity_risk_premium"] = us_erp(docs, pit_store)
    def fin(o):                                          # NaN / inf -> null (missing, never zero); numpy scalars -> float
        if isinstance(o, dict):
            return {str(k): fin(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [fin(v) for v in o]
        if isinstance(o, (bool, np.bool_)):
            return bool(o)
        if isinstance(o, (int, float, np.floating, np.integer)):
            return float(o) if math.isfinite(float(o)) else None
        return o
    write_json_atomic(docs / "equity_forecasts.json", fin(res))
    return {"markets": len((res.get("markets") or {}).get("assets", {})), "sectors": len((res.get("sectors") or {}).get("assets", {})),
            "markets_model_used": (res.get("markets") or {}).get("backtest", {}).get("model_used"),
            "sectors_model_used": (res.get("sectors") or {}).get("backtest", {}).get("model_used")}


def main() -> None:
    ap = argparse.ArgumentParser(description="Equity-market and sector expected returns with walk-forward validation")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--french-cache", type=Path, default=None, help="research cache with the Kenneth French files (research.yml)")
    a = ap.parse_args()
    print(json.dumps(build(a.docs, a.french_cache)))


if __name__ == "__main__":
    main()
