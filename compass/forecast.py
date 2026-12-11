"""Macro forecasting engine, regime detection, forecast vintages and accuracy tracking.

Inputs (all already collected by the pipeline; nothing new is fetched): docs/research/global/macro_panel.json
  IMF WEO annual real GDP growth, CPI inflation and unemployment (actuals plus IMF estimates/forecasts = consensus),
  BIS monthly central-bank policy rates, OECD monthly composite leading indicators (CLI, 100 = trend) and the monthly
  country-ETF closes; docs/market/prices (HYG, IEF) for US credit conditions when present.

MODELS (chosen for robustness on short annual samples; no machine learning: there is too little data to justify it)
  naive      random walk: the last observation (the baseline every model must beat)
  mean10     10-year mean (long-run anchor)
  ar1        AR(1) by OLS on up to 30 years, persistence clipped to |b| <= 0.95, iterated for multi-step horizons
  ses        simple exponential smoothing, alpha chosen on in-sample one-step errors
  ensemble   equal-weight mean of ar1, mean10 and ses (forecast combination is more reliable than any single model)
  cli_bridge GDP only: annual growth regressed on the annual mean CLI gap from 100 and its change (leading-indicator
             nowcast for target years with CLI readings); the CLI history is revised, so its backtest is optimistic
  monthly    policy rates and CLI: naive, AR(1) on monthly changes (momentum), CLI mean reversion to 100, ensemble;
             horizons 1, 3, 6, 12 and 24 months
VALIDATION  rolling-origin backtests that refit at every origin on data up to that origin only (no look-ahead in the
  model fit; data revisions remain, which flatters every model equally). Reported: MAE, RMSE, directional accuracy,
  Theil's U (RMSE / naive RMSE; < 1 beats the baseline) and the coverage of 80% intervals built only from errors
  available before each origin (calibration). The primary forecast is the candidate with the lowest backtest RMSE
  among {ensemble, naive}: a model that does not beat the baseline is not preferred. cli_bridge is shown as a separate
  nowcast and never selected, because its backtest is optimistic.
VINTAGES    every run appends its forecasts (and the IMF consensus) to docs/history/forecast_vintages.json; when actuals
  arrive, live out-of-sample errors are computed from vintages made before the target period ended.
REGIMES     growth cycle from the OECD CLI (level vs 100 and 3-month change: expansion, slowdown, contraction,
  recovery: the OECD's own phase convention); inflation regime from CPI level and direction (disinflation, reflation,
  stagflation, deflationary pressure, stable); policy liquidity from the 6-month policy-rate change; US credit stress
  from high-yield vs Treasury ETF returns. Supporting and contradictory indicators, confidence, invalidation and
  historical analogues (nearest past months on standardised features) are reported with their limitations.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import numpy as np

from .history import read_json, write_json_atomic

VARS = {"NGDP_RPCH": ("real GDP growth", "% y/y"), "PCPIPCH": ("CPI inflation", "% y/y"), "LUR": ("unemployment rate", "%")}
MONTHLY_H = [1, 3, 6, 12, 24]
ANNUAL_H = 3
MIN_ANNUAL = 15
INFL_TARGET = 2.0


# ------------------------------------------------------------------ models (pure functions on numpy arrays)
def m_naive(y: np.ndarray, h: int) -> list[float]:
    return [float(y[-1])] * h


def m_mean10(y: np.ndarray, h: int) -> list[float]:
    return [float(np.mean(y[-10:]))] * h


def ar1_fit(y: np.ndarray, window: int = 30) -> tuple[float, float]:
    z = y[-window:]
    if len(z) < 5:
        return float(np.mean(z)), 0.0
    x, t = z[:-1], z[1:]
    b = float(np.cov(x, t, ddof=1)[0, 1] / np.var(x, ddof=1)) if np.var(x) > 0 else 0.0
    b = float(np.clip(b, -0.95, 0.95))
    return float(np.mean(t) - b * np.mean(x)), b


def m_ar1(y: np.ndarray, h: int) -> list[float]:
    a, b = ar1_fit(y)
    out, last = [], float(y[-1])
    for _ in range(h):
        last = a + b * last
        out.append(last)
    return out


def m_ses(y: np.ndarray, h: int) -> list[float]:
    best = None
    for al in np.arange(0.1, 0.95, 0.1):
        lv, sse = y[0], 0.0
        for v in y[1:]:
            sse += (v - lv) ** 2
            lv = al * v + (1 - al) * lv
        if best is None or sse < best[0]:
            best = (sse, lv)
    return [float(best[1])] * h


def m_ensemble(y: np.ndarray, h: int) -> list[float]:
    return list(np.mean([m_ar1(y, h), m_mean10(y, h), m_ses(y, h)], axis=0))


ANNUAL_MODELS = {"naive": m_naive, "mean10": m_mean10, "ar1": m_ar1, "ses": m_ses, "ensemble": m_ensemble}


def m_ar1_diff(y: np.ndarray, h: int, window: int = 120) -> list[float]:
    d = np.diff(y[-window - 1:])
    if len(d) < 6:
        return m_naive(y, h)
    c, phi = ar1_fit(d, window)
    out, last, dl = [], float(y[-1]), float(d[-1])
    for _ in range(h):
        dl = c + phi * dl
        last += dl
        out.append(last)
    return out


def m_revert100(y: np.ndarray, h: int, window: int = 240) -> list[float]:
    z = y[-window:] - 100.0
    phi = float(np.clip(np.dot(z[:-1], z[1:]) / np.dot(z[:-1], z[:-1]), 0, 0.995)) if np.dot(z[:-1], z[:-1]) > 0 else 0.0
    return [100.0 + float(z[-1]) * phi ** k for k in range(1, h + 1)]


def monthly_models(kind: str) -> dict:
    ms = {"naive": m_naive, "ar1_diff": m_ar1_diff}
    if kind == "cli":
        ms["revert100"] = m_revert100
        ms["ensemble"] = lambda y, h: list(np.mean([m_ar1_diff(y, h), m_revert100(y, h)], axis=0))
    else:
        ms["ensemble"] = lambda y, h: list(np.mean([m_ar1_diff(y, h), m_naive(y, h)], axis=0))
    return ms


# ------------------------------------------------------------------ evaluation
def stats(errs: list[float], dirs: list[bool], naive_rmse: float | None) -> dict:
    if not errs:
        return {"n": 0}
    e = np.asarray(errs)
    rmse = float(np.sqrt(np.mean(e ** 2)))
    return {"n": len(errs), "mae": float(np.mean(np.abs(e))), "rmse": rmse, "bias": float(np.mean(e)),
            "directional_accuracy": float(np.mean(dirs)) if dirs else None, "theil_u": rmse / naive_rmse if naive_rmse else None}


def backtest(y: np.ndarray, models: dict, horizons: list[int], origins: range, extra: dict | None = None) -> dict:
    """Rolling origin: at origin o the models see y[:o] only and forecast y[o + h - 1]. extra: {name: f(o, h) -> value}."""
    H = max(horizons)
    rec = {m: {h: [] for h in horizons} for m in list(models) + list(extra or {})}
    for o in origins:
        if o + min(horizons) - 1 >= len(y):
            break
        hist = y[:o]
        paths = {m: f(hist, H) for m, f in models.items()}
        for m, f in (extra or {}).items():
            paths[m] = [f(o, h) for h in range(1, H + 1)]
        for h in horizons:
            k = o + h - 1
            if k >= len(y):
                continue
            for m, p in paths.items():
                if p[h - 1] is not None and not math.isnan(p[h - 1]):
                    rec[m][h].append((o, float(p[h - 1]), float(y[k]), float(hist[-1])))
    out = {}
    for h in horizons:
        nv = [(f - a) for _, f, a, _ in rec["naive"][h]]
        nr = float(np.sqrt(np.mean(np.square(nv)))) if nv else None
        out[h] = {}
        for m in rec:
            r = rec[m][h]
            dirs = [np.sign(f - l) == np.sign(a - l) for _, f, a, l in r if a != l]
            out[h][m] = stats([f - a for _, f, a, _ in r], dirs, nr) | {"errors": [round(f - a, 4) for _, f, a, _ in r], "origins": [o for o, *_ in r]}
    return out


def interval(errors: list[float], level: float = 0.8) -> tuple[float, float] | None:
    if len(errors) < 8:
        return None
    lo, hi = np.quantile(errors, [(1 - level) / 2, 1 - (1 - level) / 2])
    return float(lo), float(hi)


def coverage(errors: list[float], level: float = 0.8) -> float | None:
    """share of errors inside the interval built from the errors before them (honest calibration)"""
    hits = []
    for i in range(8, len(errors)):
        iv = interval(errors[:i], level)
        hits.append(iv[0] <= errors[i] <= iv[1])
    return float(np.mean(hits)) if len(hits) >= 5 else None


# ------------------------------------------------------------------ panel access
def annual(panel: dict, key: str) -> tuple[list[tuple[int, float]], dict[int, float]]:
    """(actuals [(year, value)], IMF estimates/forecasts {year: value})"""
    s = (panel.get("series") or {}).get(key)
    if not s:
        return [], {}
    act, cons = [], {}
    for y, v, flag in s["obs"]:
        if v is None:
            continue
        (act.append((int(y), float(v))) if str(flag).startswith("actual") else cons.__setitem__(int(y), float(v)))
    return act, cons


def monthly(panel: dict, key: str) -> list[tuple[str, float]]:
    s = (panel.get("series") or {}).get(key)
    return [(o[0][:7], float(o[1])) for o in (s or {}).get("obs", []) if o[1] is not None]


def add_months(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7]) + k
    y += (m - 1) // 12
    return f"{y:04d}-{(m - 1) % 12 + 1:02d}"


# ------------------------------------------------------------------ forecasts
def cli_bridge(gdp: list[tuple[int, float]], cli: list[tuple[str, float]]):
    """returns (predict(year) -> value|None, info) fitted on years with both a GDP actual and 12 CLI months"""
    by = {}
    for ym, v in cli:
        by.setdefault(int(ym[:4]), []).append(v)
    mean = {y: float(np.mean(v)) for y, v in by.items()}
    full = {y for y, v in by.items() if len(v) == 12}

    def feats(y):
        return (mean[y] - 100.0, mean[y] - mean[y - 1]) if y in mean and y - 1 in mean else None

    def fit(years):
        rows = [(feats(y), g) for y, g in gdp if y in years and y in full and feats(y)]
        if len(rows) < 10:
            return None
        X = np.array([[1, a, b] for (a, b), _ in rows])
        beta, *_ = np.linalg.lstsq(X, np.array([g for _, g in rows]), rcond=None)
        return beta

    def predict(y, upto=None):
        yrs = {g for g, _ in gdp if upto is None or g < upto}
        beta = fit(yrs)
        f = feats(y)
        return None if beta is None or f is None else float(beta @ np.array([1, *f]))
    return predict, {"months_in_latest_year": len(by.get(max(by), [])) if by else 0, "latest_cli": cli[-1] if cli else None}


def _paired(bth: dict, years: list[int], h: int) -> dict | None:
    """ensemble and naive errors on the same origins, keyed by target year: the input for model governance (DM tests)"""
    if "ensemble" not in bth or "naive" not in bth:
        return None
    e = dict(zip(bth["ensemble"]["origins"], bth["ensemble"]["errors"]))
    nv = dict(zip(bth["naive"]["origins"], bth["naive"]["errors"]))
    common = sorted(set(e) & set(nv))
    return {"target_years": [years[o + h - 1] for o in common], "ensemble": [e[o] for o in common], "naive": [nv[o] for o in common]}


def forecast_annual(panel: dict, iso: str, code: str) -> dict | None:
    act, cons = annual(panel, f"IMF:{code}:{iso}")
    if len(act) < MIN_ANNUAL:
        return None
    years, y = [a for a, _ in act], np.array([v for _, v in act])
    last = years[-1]
    n = len(y)
    origins = range(max(10, n - 25), n)
    extra, predict = {}, None
    cli = monthly(panel, f"OECD:CLI:{iso}") if code == "NGDP_RPCH" else []
    if cli:
        predict, cinfo = cli_bridge(act, cli)
        extra["cli_bridge"] = lambda o, h: predict(years[o + h - 1], upto=years[o]) if o + h - 1 < n else None
    bt = backtest(y, ANNUAL_MODELS, list(range(1, ANNUAL_H + 1)), origins, extra)
    paths = {m: f(y, ANNUAL_H) for m, f in ANNUAL_MODELS.items()}
    if predict:
        paths["cli_bridge"] = [predict(last + h) for h in range(1, ANNUAL_H + 1)]
    out = []
    for h in range(1, ANNUAL_H + 1):
        # cli_bridge is reported but never selected: its backtest uses revised, full-year CLI data and is optimistic
        cand = [m for m in ("ensemble", "naive") if m in bt[h] and bt[h][m].get("n", 0) >= 5 and paths.get(m) and paths[m][h - 1] is not None]
        prim = min(cand, key=lambda m: bt[h][m]["rmse"]) if cand else "ensemble"
        iv = interval(bt[h][prim]["errors"]) if prim in bt[h] else None
        val = paths[prim][h - 1]
        out.append({"target": last + h, "horizon_years": h, "primary_model": prim, "value": round(val, 3),
                    "interval80": [round(val - iv[1], 3), round(val - iv[0], 3)] if iv else None,
                    "models": {m: (round(p[h - 1], 3) if p[h - 1] is not None else None) for m, p in paths.items()},
                    "consensus_imf": cons.get(last + h),
                    "backtest": {m: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items() if k not in ("errors", "origins")} for m, s in bt[h].items()},
                    "paired_errors": _paired(bt[h], years, h),
                    "coverage80": coverage(bt[h][prim]["errors"]) if prim in bt[h] else None,
                    "beats_naive": bool(bt[h].get(prim, {}).get("theil_u") is not None and bt[h][prim]["theil_u"] < 1) if prim != "naive" else False})
    return {"indicator": VARS[code][0], "unit": VARS[code][1], "last_actual": [last, float(y[-1])], "history": act[-15:], "forecasts": out,
            "source": "IMF WEO DataMapper actuals; consensus = IMF estimates/forecasts"}


def forecast_monthly(panel: dict, key: str, kind: str) -> dict | None:
    s = monthly(panel, key)
    if len(s) < 60:
        return None
    y = np.array([v for _, v in s])
    ms = monthly_models(kind)
    n = len(y)
    bt = backtest(y, ms, MONTHLY_H, range(max(36, n - 120), n))
    paths = {m: f(y, max(MONTHLY_H)) for m, f in ms.items()}
    out = []
    for h in MONTHLY_H:
        cand = [m for m in ("ensemble", "naive") if bt[h][m].get("n", 0) >= 10]
        prim = min(cand, key=lambda m: bt[h][m]["rmse"]) if cand else "naive"
        iv = interval(bt[h][prim]["errors"])
        v = paths[prim][h - 1]
        out.append({"target": add_months(s[-1][0], h), "horizon_months": h, "primary_model": prim, "value": round(v, 3),
                    "interval80": [round(v - iv[1], 3), round(v - iv[0], 3)] if iv else None, "models": {m: round(p[h - 1], 3) for m, p in paths.items()},
                    "backtest": {m: {k: (round(x, 4) if isinstance(x, float) else x) for k, x in st.items() if k not in ("errors", "origins")} for m, st in bt[h].items()},
                    "coverage80": coverage(bt[h][prim]["errors"]), "beats_naive": prim != "naive"})
    return {"last": list(s[-1]), "history": s[-36:], "forecasts": out}


# ------------------------------------------------------------------ regimes and analogues
def growth_phase(cli: list[tuple[str, float]]) -> dict | None:
    if len(cli) < 7:
        return None
    lv, d3, d6 = cli[-1][1], cli[-1][1] - cli[-4][1], cli[-1][1] - cli[-7][1]
    phase = ("expansion" if d3 >= 0 else "slowdown") if lv >= 100 else ("recovery" if d3 >= 0 else "contraction")
    agree = (d3 >= 0) == (d6 >= 0)
    # confidence rises with distance from trend, the size of the 3-month move and agreement of the 3- and 6-month slopes
    conf = min(0.95, 0.3 + min(abs(lv - 100), 1.5) / 1.5 * 0.35 + min(abs(d3), 0.5) / 0.5 * 0.25 + (0.1 if agree else -0.1))
    return {"phase": phase, "cli": round(lv, 2), "cli_3m_change": round(d3, 3), "cli_6m_change": round(d6, 3), "as_of": cli[-1][0],
            "confidence": round(max(0.1, conf), 2),
            "invalidation": f"phase changes if the CLI {'falls below' if lv >= 100 else 'rises above'} 100 or its 3-month change turns {'negative' if d3 >= 0 else 'positive'}",
            "method": "OECD CLI (amplitude adjusted, 100 = trend): level vs 100 and 3-month change"}


def inflation_regime(cpi_act: list[tuple[int, float]], cpi_cons: dict[int, float], phase: str | None) -> dict | None:
    pts = sorted(list(cpi_act) + [(y, v) for y, v in cpi_cons.items() if y not in dict(cpi_act)])
    yr = date.today().year
    cur = next((v for y, v in reversed(pts) if y <= yr), None)
    prev = next((v for y, v in reversed(pts) if y <= yr - 1), None)
    if cur is None or prev is None:
        return None
    rising = cur - prev > 0.3
    falling = cur - prev < -0.3
    weak = phase in ("slowdown", "contraction")
    if cur < 1.0 and not rising:
        reg = "deflationary pressure"
    elif cur > 4.0 and (rising or cur > 6.0) and weak:
        reg = "stagflation risk"
    elif falling and cur > INFL_TARGET:
        reg = "disinflation"
    elif rising and phase in ("recovery", "expansion"):
        reg = "reflation"
    elif rising:
        reg = "rising inflation"
    else:
        reg = "stable inflation"
    return {"regime": reg, "cpi_current_year": cur, "cpi_previous_year": prev, "target": INFL_TARGET,
            "basis": "IMF annual CPI (current year is an IMF estimate)", "invalidation": "changes if the IMF current-year CPI estimate moves by more than 0.3pp against the direction"}


def liquidity(rates: list[tuple[str, float]]) -> dict | None:
    if len(rates) < 7:
        return None
    ch6 = rates[-1][1] - rates[-7][1]
    reg = "policy easing (liquidity expansion)" if ch6 <= -0.25 else "policy tightening (liquidity contraction)" if ch6 >= 0.25 else "policy on hold"
    return {"regime": reg, "policy_rate": rates[-1][1], "change_6m": round(ch6, 3), "as_of": rates[-1][0], "source": "BIS central-bank policy rates"}


def credit_stress(docs: Path) -> dict | None:
    def ser(s):
        f = read_json(Path(docs) / "market/prices" / f"{s}.json", None)
        return [(b[0], b[5] if len(b) > 5 and b[5] is not None else b[4]) for b in (f or {}).get("bars", []) if b[4] is not None]
    h, i = ser("HYG"), ser("IEF")
    if len(h) < 70 or len(i) < 70:
        return {"status": "unavailable", "reason": "high-yield and Treasury ETF history not available yet (next daily market-data run)"}
    rh, ri = h[-1][1] / h[-64][1] - 1, i[-1][1] / i[-64][1] - 1
    diff = rh - ri
    return {"status": "stress" if diff < -0.03 else "watch" if diff < -0.01 else "calm", "hy_minus_treasury_3m": round(diff, 4),
            "as_of": h[-1][0], "method": "3-month total return of HYG minus IEF (a widening-spread proxy; not an OAS measure)"}


def analogues(panel: dict, iso: str, k: int = 3) -> dict | None:
    cli, rates = dict(monthly(panel, f"OECD:CLI:{iso}")), dict(monthly(panel, f"BIS:CBPOL:{iso}"))
    cpi_act, cpi_cons = annual(panel, f"IMF:PCPIPCH:{iso}")
    cpi = dict(cpi_act) | {y: v for y, v in cpi_cons.items() if y not in dict(cpi_act)}
    eq = {o[0][:7]: o[1] for o in ((panel.get("series") or {}).get(next((x for x in panel.get("series", {}) if x.startswith("YF:") and x.endswith(":" + iso)), ""), {}) or {}).get("obs", [])}
    months = sorted(m for m in cli if m in rates and int(m[:4]) in cpi and add_months(m, -12) in cli and add_months(m, -12) in rates)
    if len(months) < 120:
        return None
    F = np.array([[cli[m], cli[m] - cli[add_months(m, -6)] if add_months(m, -6) in cli else 0, cpi[int(m[:4])], rates[m], rates[m] - rates[add_months(m, -12)]] for m in months])
    mu, sd = F.mean(0), F.std(0)
    sd[sd == 0] = 1
    Z = (F - mu) / sd
    cur = Z[-1]
    d = np.sqrt(((Z - cur) ** 2).sum(1))
    picks = []
    for j in np.argsort(d):
        m = months[j]
        if m >= add_months(months[-1], -24) or add_months(m, 12) not in cli:
            continue
        if any(abs((int(m[:4]) * 12 + int(m[5:])) - (int(p[:4]) * 12 + int(p[5:]))) < 24 for p, _ in picks):
            continue
        picks.append((m, float(d[j])))
        if len(picks) == k:
            break
    rows = []
    for m, dist in picks:
        m12 = add_months(m, 12)
        rows.append({"month": m, "distance": round(dist, 2), "cli": cli[m], "cpi": cpi[int(m[:4])], "policy_rate": rates[m],
                     "next_12m_cli_change": round(cli[m12] - cli[m], 2), "next_12m_equity_return_usd": round(eq[m12] / eq[m] - 1, 4) if m in eq and m12 in eq else None})
    return {"current": {"month": months[-1], "cli": cli[months[-1]], "cpi": cpi[int(months[-1][:4])], "policy_rate": rates[months[-1]]}, "analogues": rows,
            "features": ["CLI level", "CLI 6-month change", "CPI (annual)", "policy rate", "policy-rate 12-month change"],
            "limitations": "nearest neighbours on five standardised features; small samples, structural change and revised data mean analogues illustrate, they do not predict"}


def regimes(panel: dict, docs: Path, iso: str) -> dict:
    cli = monthly(panel, f"OECD:CLI:{iso}")
    g = growth_phase(cli)
    cpi_act, cpi_cons = annual(panel, f"IMF:PCPIPCH:{iso}")
    inf = inflation_regime(cpi_act, cpi_cons, g["phase"] if g else None)
    liq = liquidity(monthly(panel, f"BIS:CBPOL:{iso}"))
    gdp_act, gdp_cons = annual(panel, f"IMF:NGDP_RPCH:{iso}")
    sup, con = [], []
    if g:
        yr = date.today().year
        nxt, now = gdp_cons.get(yr + 1), gdp_cons.get(yr)
        if nxt is not None and now is not None:
            (sup if (nxt >= now) == (g["phase"] in ("expansion", "recovery")) else con).append(f"IMF GDP growth {now:.1f}% ({yr}) -> {nxt:.1f}% ({yr + 1})")
        if liq:
            (sup if ("easing" in liq["regime"]) == (g["phase"] in ("recovery", "expansion")) or "hold" in liq["regime"] else con).append(f"{liq['regime']} ({liq['change_6m']:+.2f}pp in 6 months)")
    out = {"growth": g, "inflation": inf, "liquidity": liq, "supporting": sup, "contradicting": con}
    if iso == "USA":
        out["credit"] = credit_stress(docs)
    return out


# ------------------------------------------------------------------ vintages and live accuracy
def record_vintage(path: Path, vintage: str, rows: list[list]) -> int:
    """rows: [iso, variable, target, horizon, model, value]; one set per vintage date (same-day reruns replace)."""
    store = read_json(path, None) or {"meta": {}, "rows": []}
    older = [r for r in store["rows"] if r[0] != vintage]
    if older:
        last = max(r[0] for r in older)
        if sorted(map(tuple, (r[1:] for r in older if r[0] == last))) == sorted(map(tuple, rows)):
            return 0                     # nothing changed since the last vintage (no new data): do not store a duplicate
    store["rows"] = older + [[vintage, *r] for r in rows]
    store["meta"] = {"columns": ["vintage", "iso3", "variable", "target", "horizon", "model", "value"], "updated": vintage,
                     "note": "append-only forecast vintages (a new vintage only when the forecasts changed); evaluated against actuals when they arrive"}
    write_json_atomic(path, store)
    return len(rows)


def live_accuracy(store: dict | None, panel: dict) -> dict:
    """errors of vintages made before their target period ended, against today's actuals"""
    acts = {}
    for key in (panel.get("series") or {}):
        p = key.split(":")
        if p[0] == "IMF" and p[1] in VARS:
            acts.update({(p[2], p[1], str(y)): v for y, v in annual(panel, key)[0]})
        elif p[0] in ("BIS", "OECD"):
            acts.update({(p[2], p[1], m): v for m, v in monthly(panel, key)})
    agg = {}
    for vint, iso, var, target, hz, model, value in (store or {}).get("rows", []):
        a = acts.get((iso, var, str(target)))
        ends = f"{target}-12-31" if len(str(target)) == 4 else f"{target}-28"
        if a is None or value is None or vint > ends:
            continue
        agg.setdefault((var, model), []).append(value - a)
    return {f"{v}|{m}": {"n": len(e), "mae": round(float(np.mean(np.abs(e))), 4), "rmse": round(float(np.sqrt(np.mean(np.square(e)))), 4)} for (v, m), e in agg.items()}


# ------------------------------------------------------------------ build
def build(docs: Path, today: str | None = None) -> dict:
    docs = Path(docs)
    today = today or date.today().isoformat()
    panel = read_json(docs / "research/global/macro_panel.json", None) or {}
    from .globaldata import ECONOMIES
    from . import pit as pitmod
    pit_store = read_json(docs / "research/pit/macro.json", None)
    pit_mon = pitmod.monitor(pit_store, today) if pit_store else None
    econ, rows = {}, []
    for iso, meta in ECONOMIES.items():
        e = {"name": meta[0], "region": meta[1], "annual": {}, "monthly": {}}
        for code in VARS:
            f = forecast_annual(panel, iso, code)
            if f:
                e["annual"][code] = f
                for x in f["forecasts"]:
                    rows.append([iso, code, str(x["target"]), x["horizon_years"], "primary:" + x["primary_model"], x["value"]])
                    rows.append([iso, code, str(x["target"]), x["horizon_years"], "naive", x["models"]["naive"]])
                    if x["consensus_imf"] is not None:
                        rows.append([iso, code, str(x["target"]), x["horizon_years"], "imf_weo", x["consensus_imf"]])
        for key, kind in ((f"BIS:CBPOL:{iso}", "rate"), (f"OECD:CLI:{iso}", "cli")):
            f = forecast_monthly(panel, key, kind)
            if f:
                e["monthly"][key.split(":")[1]] = f
                for x in f["forecasts"]:
                    rows.append([iso, key.split(":")[1], x["target"], x["horizon_months"], "primary:" + x["primary_model"], x["value"]])
                    rows.append([iso, key.split(":")[1], x["target"], x["horizon_months"], "naive", x["models"]["naive"]])
        e["regime"] = regimes(panel, docs, iso)
        if iso == "USA" and pit_store:
            e["regime"]["pit_monitor"] = pit_mon
            hy = pit_mon.get("hy_oas_change_3m")
            if hy is not None:                         # point-in-time HY OAS beats the ETF proxy when available
                e["regime"]["credit"] = {"status": "stress" if hy > 1.0 else "watch" if hy > 0.4 else "calm", "hy_oas": pit_mon.get("hy_oas"),
                                         "hy_oas_change_3m": hy, "method": "ICE BofA US high-yield OAS (FRED), 3-month change in pp", "as_of": pit_mon["asof"]}
            if pit_mon.get("curve_10y_3m") is not None:
                (e["regime"]["contradicting"] if pit_mon["curve_10y_3m"] < 0 and (e["regime"].get("growth") or {}).get("phase") in ("expansion", "recovery")
                 else e["regime"]["supporting"]).append(f"10y-3m Treasury curve {pit_mon['curve_10y_3m']:+.2f}pp")
        e["analogues"] = analogues(panel, iso)
        if e["annual"] or e["monthly"] or e["regime"].get("growth"):
            econ[iso] = e
    vpath = docs / "history/forecast_vintages.json"
    stored = record_vintage(vpath, today, rows)
    summary = {}
    for code in VARS:
        for h in range(1, ANNUAL_H + 1):
            us = [x for e in econ.values() if code in e["annual"] for x in e["annual"][code]["forecasts"] if x["horizon_years"] == h]
            beats = [x for x in us if x["beats_naive"]]
            summary[f"{code}|h{h}"] = {"economies": len(us), "primary_beats_naive": len(beats),
                                       "median_theil_u_ensemble": float(np.median([x["backtest"]["ensemble"]["theil_u"] for x in us if x["backtest"].get("ensemble", {}).get("theil_u")])) if us else None}
    out = {"meta": {"generated": today, "model": "forecast-1.0.0", "method": __doc__.strip(), "panel_generated": (panel.get("meta") or {}).get("generated"),
                    "kinds": {"history": "observed data", "consensus_imf": "consensus (IMF WEO)", "value/models": "model estimates", "interval80": "model uncertainty (empirical backtest errors)"},
                    "not_covered": "core inflation, PMIs, retail sales, industrial production, credit growth and bond yields outside the US have no free, licence-compatible source wired in; euro-area aggregate not in the panel (member states are)"},
           "economies": econ, "backtest_summary": summary, "live_accuracy": live_accuracy(read_json(vpath, None), panel)}
    write_json_atomic(docs / "forecasts.json", out)
    return {"economies": len(econ), "vintage_rows": len(rows), "vintage_stored": stored > 0}


def main() -> None:
    ap = argparse.ArgumentParser(description="Macro forecasts, regimes and forecast tracking (reads the macro panel; no network)")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    a = ap.parse_args()
    print(json.dumps(build(a.docs)))


if __name__ == "__main__":
    main()
