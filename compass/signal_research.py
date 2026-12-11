"""Pre-registered signal research with multiple-testing control (docs/research/signal_research.json).

Builds on compass/equity_forecast.py and keeps its rule: the historical-average baseline stays unless a signal proves
out-of-sample value. The candidate list below is fixed before evaluation; nothing is added after looking at results.

CROSS-SECTIONAL candidates (country markets, monthly, 12-month forward log returns):
  momentum_12_1, reversal_60 (negative of log price vs 60-month mean), low_vol_12, cli_momentum (CLI 3-month change,
  2-month lag), policy_easing (minus the 6-month policy-rate change, 1-month lag), carry (policy rate minus the US rate),
  real_rate (policy rate minus IMF CPI), and regime interactions (momentum and low_vol scored only in US expansion /
  only outside expansion).
TIME-SERIES candidates (needs the point-in-time store; equal-weight country basket and SPY, 12-month forward):
  curve_slope (10y - 3m), curve_change_6m, credit_change_3m (HY OAS), liquidity_change_3m (Fed net liquidity),
  inflation_surprise (first-release core-CPI y/y minus its own 12-month average). Fitted by expanding OLS.
TESTS per candidate
  expanding and rolling (10-year) windows; mean rank IC with a t-stat on NON-OVERLAPPING annual samples (time-series:
  OOS R^2 vs the expanding mean and the Clark-West-style t on annual samples); first-half vs second-half sign
  consistency; tercile long-short portfolio net of 10 bp per unit of turnover (Sharpe); IC by US growth phase;
  80% interval coverage for time-series forecasts (calibration).
MULTIPLE TESTING  Benjamini-Hochberg false-discovery control at 10% over every candidate x window tested. A signal is
  ACCEPTED only if it survives FDR, keeps its sign in both halves, and has a positive net Sharpe. Acceptance does not
  change the published forecasts automatically: it is a candidate for the next pre-registered model version.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import equity_forecast as ef
from .forecast import annual, monthly
from .history import read_json, write_json_atomic

CROSS = ["momentum_12_1", "reversal_60", "low_vol_12", "cli_momentum", "policy_easing", "carry", "real_rate",
         "momentum_in_expansion", "momentum_outside_expansion", "low_vol_in_expansion", "low_vol_outside_expansion"]
SERIES = ["curve_slope", "curve_change_6m", "credit_change_3m", "liquidity_change_3m", "inflation_surprise"]


def _norm_p(t: float | None) -> float | None:
    return None if t is None else math.erfc(abs(t) / math.sqrt(2))


def bh(pvals: dict[str, float | None], q: float = 0.10) -> set[str]:
    items = sorted([(p, k) for k, p in pvals.items() if p is not None])
    m, passed = len(items), set()
    kmax = 0
    for i, (p, _) in enumerate(items, 1):
        if p <= q * i / m:
            kmax = i
    for i, (p, k) in enumerate(items, 1):
        if i <= kmax:
            passed.add(k)
    return passed


def cross_features(panel: dict) -> tuple[pd.DataFrame, dict, dict]:
    P, feats, _, _ = ef.market_inputs(panel)
    S = panel.get("series", {})
    pol = ef.prices_frame({iso: S[f"BIS:CBPOL:{iso}"]["obs"] for iso in P.columns if f"BIS:CBPOL:{iso}" in S})
    pol = pol.reindex(index=P.index, columns=P.columns)
    cpi = {}
    for iso in P.columns:
        act, cons = annual(panel, f"IMF:PCPIPCH:{iso}")
        d = dict(act)
        cpi[iso] = pd.Series({t: d.get(t.year - 1) for t in P.index}, dtype=float)       # last completed year's CPI: known
    cpi = pd.DataFrame(cpi)
    us = pol["USA"] if "USA" in pol else None
    phases = {}
    from .cross_asset import phases_from_cli
    ph = phases_from_cli(panel)
    for t in P.index:
        phases[t] = ph.get(str(t))
    exp_mask = pd.Series({t: phases.get(t) == "expansion" for t in P.index})
    F = {"momentum_12_1": feats["mom_12_1"], "reversal_60": -feats["rev_60"], "low_vol_12": -feats["vol_12"]}
    if "cli_chg_3" in feats:
        F["cli_momentum"] = feats["cli_chg_3"]
    if "policy_chg_6" in feats:
        F["policy_easing"] = -feats["policy_chg_6"]
    if us is not None:
        F["carry"] = pol.shift(1).sub(us.shift(1), axis=0)
    F["real_rate"] = pol.shift(1) - cpi
    for base in ("momentum_12_1", "low_vol_12"):
        name = base.split("_12")[0] if base != "low_vol_12" else "low_vol"
        name = "momentum" if base == "momentum_12_1" else "low_vol"
        F[f"{name}_in_expansion"] = F[base].where(exp_mask, np.nan, axis=0)
        F[f"{name}_outside_expansion"] = F[base].where(~exp_mask, np.nan, axis=0)
    return P, F, phases


def cross_test(P: pd.DataFrame, X: pd.DataFrame, phases: dict, start: str, window: int | None = None, cost_bp: float = 10.0) -> dict:
    fwd = ef.forward(P, 12)
    r1 = np.log(P / P.shift(1)).shift(-1)                              # next month's return, for the traded portfolio
    ics, by_phase, ls, prev_w = {}, {}, [], None
    turnover = []
    for t in P.index:
        if str(t) < start or (window and False):
            continue
        x, y = X.loc[t], fwd.loc[t]
        ok = x.notna() & y.notna()
        if ok.sum() >= 8:
            ic = x[ok].rank().corr(y[ok].rank())
            ics[t] = ic
            by_phase.setdefault(phases.get(t) or "unknown", []).append(ic)
        ok1 = x.notna() & r1.loc[t].notna()
        if ok1.sum() >= 8:
            q = x[ok1].rank(pct=True)
            w = pd.Series(0.0, index=P.columns)
            w[q[q > 2 / 3].index] = 1 / max(1, (q > 2 / 3).sum())
            w[q[q <= 1 / 3].index] = -1 / max(1, (q <= 1 / 3).sum())
            to = float((w - prev_w).abs().sum()) if prev_w is not None else float(w.abs().sum())
            turnover.append(to)
            ls.append(float((w * r1.loc[t].fillna(0)).sum()) - to * cost_bp / 1e4)
            prev_w = w
    ic = pd.Series(ics)
    if len(ic) < 36:
        return {"insufficient": f"{len(ic)} months with enough markets"}
    ann = ic[[t for t in ic.index if t.month == 12]]
    t_ic = float(ann.mean() / ann.std() * math.sqrt(len(ann))) if len(ann) > 2 and ann.std() > 0 else None
    half = len(ic) // 2
    lsr = np.array(ls)
    return {"months": len(ic), "mean_ic": float(ic.mean()), "ic_t_annual": t_ic, "p_value": _norm_p(t_ic), "annual_samples": len(ann),
            "first_half_ic": float(ic.iloc[:half].mean()), "second_half_ic": float(ic.iloc[half:].mean()),
            "sign_consistent": bool(np.sign(ic.iloc[:half].mean()) == np.sign(ic.iloc[half:].mean()) != 0),
            "long_short_net_sharpe": float(lsr.mean() / lsr.std() * math.sqrt(12)) if len(lsr) > 24 and lsr.std() > 0 else None,
            "avg_monthly_turnover": float(np.mean(turnover)) if turnover else None,
            "ic_by_us_phase": {k: {"mean_ic": float(np.mean(v)), "months": len(v)} for k, v in by_phase.items() if len(v) >= 12}}


def rolling_ic(P: pd.DataFrame, X: pd.DataFrame, start: str, years: int = 10) -> dict:
    """IC within rolling 10-year windows (stability check): share of windows with a positive mean IC"""
    fwd = ef.forward(P, 12)
    ics = {}
    for t in P.index:
        if str(t) < start:
            continue
        ok = X.loc[t].notna() & fwd.loc[t].notna()
        if ok.sum() >= 8:
            ics[t] = X.loc[t][ok].rank().corr(fwd.loc[t][ok].rank())
    s = pd.Series(ics)
    if len(s) < years * 12:
        return {"insufficient": "shorter than one rolling window"}
    roll = s.rolling(years * 12).mean().dropna()
    return {"windows": len(roll), "share_positive": float((roll > 0).mean()), "min": float(roll.min()), "max": float(roll.max())}


def ts_features(pit_store: dict | None, months: pd.PeriodIndex) -> dict[str, pd.Series]:
    if not pit_store:
        return {}
    from .pit import PIT
    P = PIT(pit_store)
    out = {}
    def at(t):
        return (t.to_timestamp(how="end")).date().isoformat()
    if P.has("DGS10") and P.has("DGS3MO"):
        s = pd.Series({t: (P.last("DGS10", at(t)) or (0, np.nan))[1] - (P.last("DGS3MO", at(t)) or (0, np.nan))[1] for t in months})
        out["curve_slope"], out["curve_change_6m"] = s, s.diff(6)
    if P.has("BAMLH0A0HYM2"):
        out["credit_change_3m"] = -pd.Series({t: P.change("BAMLH0A0HYM2", at(t), 91) for t in months}, dtype=float)
    if all(P.has(x) for x in ("WALCL", "RRPONTSYD", "WTREGEN")):
        from .pit import monitor
        out["liquidity_change_3m"] = pd.Series({t: monitor(pit_store, at(t)).get("net_liquidity_change_3m_bn") for t in months}, dtype=float)
    if P.has("CPILFESL"):
        y = pd.Series({t: P.yoy("CPILFESL", at(t)) for t in months}, dtype=float)
        out["inflation_surprise"] = -(y - y.rolling(12).mean())                  # higher-than-trend core inflation = negative
    return out


def ts_test(target: pd.Series, x: pd.Series, start: str) -> dict:
    """expanding OLS of the 12-month forward return on x; OOS R^2 vs the expanding mean; 80% interval coverage"""
    d = pd.concat([x.rename("x"), target.rename("y")], axis=1)
    preds, base, act, cover = [], [], [], []
    for i, t in enumerate(d.index):
        if str(t) < start or pd.isna(d["y"].iloc[i]) or pd.isna(d["x"].iloc[i]):
            continue
        tr = d.iloc[: max(0, i - 11)].dropna()                         # targets realised before t
        if len(tr) < 60:
            continue
        b, a = np.polyfit(tr["x"], tr["y"], 1)
        f = a + b * d["x"].iloc[i]
        res = tr["y"] - (a + b * tr["x"])
        lo, hi = np.quantile(res, [0.1, 0.9])
        preds.append(f); base.append(tr["y"].mean()); act.append(d["y"].iloc[i]); cover.append(lo <= d["y"].iloc[i] - f <= hi)
    if len(preds) < 36:
        return {"insufficient": f"{len(preds)} forecasts"}
    p, b, a = map(np.array, (preds, base, act))
    r2 = 1 - np.sum((a - p) ** 2) / np.sum((a - b) ** 2)
    k = np.arange(len(p)) % 12 == 0                                    # non-overlapping annual samples
    cw = (a - b) ** 2 - ((a - p) ** 2 - (b - p) ** 2)
    t = float(cw[k].mean() / cw[k].std() * math.sqrt(k.sum())) if k.sum() > 2 and cw[k].std() > 0 else None
    half = len(p) // 2
    r2h = [1 - np.sum((a[s] - p[s]) ** 2) / np.sum((a[s] - b[s]) ** 2) for s in (slice(0, half), slice(half, None))]
    return {"forecasts": len(p), "oos_r2": float(r2), "cw_t_annual": t, "p_value": _norm_p(t) if t is not None and t > 0 else 1.0,
            "first_half_r2": float(r2h[0]), "second_half_r2": float(r2h[1]), "sign_consistent": bool(r2h[0] > 0 and r2h[1] > 0),
            "interval80_coverage": float(np.mean(cover))}


def build(docs: Path, today: str | None = None, start: str = "2004-01") -> dict:
    docs = Path(docs)
    panel = read_json(docs / "research/global/macro_panel.json", None) or {}
    pit_store = read_json(docs / "research/pit/macro.json", None)
    P, F, phases = cross_features(panel)
    data_end = f"{P.index[-1]}-01" if len(P.index) else None
    results, pv = {}, {}
    for name in CROSS:
        if name not in F:
            results[name] = {"status": "unavailable", "reason": "input series missing"}
            continue
        r = cross_test(P, F[name].reindex(index=P.index, columns=P.columns), phases, start)
        r["rolling_10y"] = rolling_ic(P, F[name].reindex(index=P.index, columns=P.columns), start)
        results[name] = {"type": "cross-sectional", **r}
        pv[name] = r.get("p_value") if (r.get("mean_ic") or 0) > 0 else 1.0
    tsf = ts_features(pit_store, P.index)
    basket = np.log(P / P.shift(-12) ** -1) if False else ef.forward(P, 12).mean(axis=1)
    spy = ef.forward(P[["USA"]], 12)["USA"] if "USA" in P else None
    for name in SERIES:
        if name not in tsf:
            results[name] = {"status": "unavailable", "reason": "needs the point-in-time store (daily run with FRED_API_KEY)"}
            continue
        for tgt, y in (("country_basket", basket), ("us_equities", spy)):
            if y is None:
                continue
            r = ts_test(y, tsf[name], start)
            results[f"{name}|{tgt}"] = {"type": "time-series", **r}
            pv[f"{name}|{tgt}"] = r.get("p_value")
    passed = bh(pv)
    from .model_governance import Registry
    reg = Registry(docs / "research/registry_log.jsonl")
    accepted = [k for k in passed if not reg.is_locked(f"signal:{k}") and results[k].get("sign_consistent") and ((results[k].get("long_short_net_sharpe") or 0) > 0 if results[k]["type"] == "cross-sectional" else (results[k].get("oos_r2") or 0) > 0)]
    for k, r in results.items():
        if "p_value" in r:
            r["survives_fdr"] = k in passed
            r["accepted"] = k in accepted
            if reg.is_locked(f"signal:{k}"):
                r["locked"] = "previously rejected: it cannot be accepted again unless it passes on data after its rejection (see governance)"
            t = r.get("ic_t_annual")
            if t is not None and t <= -2:
                r["note"] = "significant in the OPPOSITE direction to the pre-registered hypothesis: not accepted; a reversed signal would need its own pre-registration and fresh out-of-sample data"
    out = {"generated": today or date.today().isoformat(), "method": __doc__.strip(), "candidates_tested": len(pv), "fdr_q": 0.10,
           "accepted": accepted, "headline": (f"{len(accepted)} of {len(pv)} pre-registered candidates pass all tests" if accepted
                                              else f"none of the {len(pv)} pre-registered candidates passes all tests: the historical-average baseline stays"),
           "results": results, "data_end": data_end, "kind": "backtest (walk-forward, point-in-time where available)"}
    write_json_atomic(docs / "research/signal_research.json", json.loads(json.dumps(out, default=float)))
    return {"tested": len(pv), "accepted": accepted, "survive_fdr": sorted(passed)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Pre-registered signal research with FDR control")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs)))


if __name__ == "__main__":
    main()
