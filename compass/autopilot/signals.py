"""Pre-registered autopilot signals and their walk-forward evidence (no parameter is fitted on future data).

SIGNALS (cross-sectional, computed from closes known at the decision date)
  momentum_12_1   log(P[t-21] / P[t-252])                 trend_200    log(P[t] / 200-day average)
  low_vol         minus 63-day realised volatility        reversal_36  minus log(P[t] / 36-month average)
  carry           trailing 12-month distributions / price
EVIDENCE  At each decision date D, for every signal: rank IC between the signal and the next 21-trading-day return
  relative to the cross-sectional mean, sampled every 21 trading days, using ONLY windows whose outcome was known by D.
  Posterior IC = mean IC x tau^2 / (tau^2 + se^2) with prior IC ~ N(0, tau^2), tau = 0.05 (shrinks weak evidence
  to zero). A signal drives VALIDATED tilts only if it has >= 36 samples, posterior IC > 0, t >= 2, and it is not
  locked by model governance (a rejection in signal research or in the autopilot's own registry).
  Every candidate also feeds the small, labelled RESEARCH sleeve (equal weights): its purpose is live out-of-sample
  evidence, never a claim of skill.
"""
from __future__ import annotations

import math

import numpy as np

SIGNALS = ("momentum_12_1", "trend_200", "low_vol", "reversal_36", "carry")
# the signal-research names that test the same idea on the country panel (a lock there applies here)
RESEARCH_ALIAS = {"momentum_12_1": "momentum_12_1", "low_vol": "low_vol_12", "reversal_36": "reversal_60", "carry": "carry"}
HORIZON = 21


def values_at(closes: dict[str, list[tuple[str, float]]], divs: dict[str, list], i_end: dict[str, int]) -> dict[str, dict[str, float]]:
    """signal values per asset using closes[: i_end + 1] only"""
    out = {k: {} for k in SIGNALS}
    for s, rows in closes.items():
        e = i_end.get(s)
        if e is None or e < 0:
            continue
        c = np.array([x for _, x in rows[: e + 1]], float)
        if len(c) < 64:
            continue
        r = np.diff(np.log(c[-64:]))
        out["low_vol"][s] = -float(r.std(ddof=1) * math.sqrt(252))
        if len(c) >= 200:
            out["trend_200"][s] = float(math.log(c[-1] / c[-200:].mean()))
        if len(c) >= 253:
            out["momentum_12_1"][s] = float(math.log(c[-22] / c[-253]))
        if len(c) >= 756:
            out["reversal_36"][s] = -float(math.log(c[-1] / c[-756:].mean()))
        d_end = rows[e][0]
        d_start = rows[max(0, e - 252)][0]
        dv = sum(a for d, a in divs.get(s, []) if d_start < d <= d_end)
        if e >= 252:
            out["carry"][s] = float(dv / c[-1])
    return out


def _rank_ic(x: dict, y: dict) -> float | None:
    k = [s for s in x if s in y]
    if len(k) < 5:
        return None
    a = np.argsort(np.argsort([x[s] for s in k]))
    b = np.argsort(np.argsort([y[s] for s in k]))
    if a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def evidence(closes: dict[str, list[tuple[str, float]]], divs: dict, dates: list[str], decision_date: str, tau: float = 0.05) -> dict:
    """walk-forward IC evidence for every signal, using outcomes known on decision_date"""
    pos = {s: {d: i for i, (d, _) in enumerate(rows)} for s, rows in closes.items()}
    ds = [d for d in dates if d <= decision_date]
    samples = {k: [] for k in SIGNALS}
    for j in range(len(ds) - 1 - HORIZON, 0, -HORIZON):          # sample dates whose 21-day outcome is known by D
        d0, d1 = ds[j], ds[j + HORIZON]
        ie = {s: pos[s].get(d0) for s in closes}
        fwd = {}
        for s in closes:
            a, b = pos[s].get(d0), pos[s].get(d1)
            if a is not None and b is not None:
                fwd[s] = math.log(closes[s][b][1] / closes[s][a][1])
        if len(fwd) < 5:
            continue
        mu = float(np.mean(list(fwd.values())))
        rel = {s: v - mu for s, v in fwd.items()}
        vals = values_at(closes, divs, {s: i for s, i in ie.items() if i is not None})
        for k in SIGNALS:
            ic = _rank_ic(vals[k], rel)
            if ic is not None:
                samples[k].append((d0, ic))
    out = {}
    for k, xs in samples.items():
        ics = np.array([v for _, v in xs])
        n = len(ics)
        if n < 3:
            out[k] = {"samples": n, "mean_ic": None, "posterior_ic": 0.0, "t": None}
            continue
        m, sd = float(ics.mean()), float(ics.std(ddof=1)) or 1e-9
        se = sd / math.sqrt(n)
        out[k] = {"samples": n, "mean_ic": m, "t": m / se, "posterior_ic": m * tau ** 2 / (tau ** 2 + se ** 2),
                  "first": xs[-1][0], "last": xs[0][0]}
    return out


def zscores(vals: dict[str, float]) -> dict[str, float]:
    if len(vals) < 3:
        return {}
    v = np.array(list(vals.values()))
    sd = v.std() or 1.0
    return {s: float(np.clip((x - v.mean()) / sd, -3, 3)) for s, x in vals.items()}


def validated(ev: dict, locked: set[str], min_samples: int = 36) -> dict[str, float]:
    """signal -> posterior IC used for validated tilts (zero for anything not passing every condition)"""
    out = {}
    for k, e in ev.items():
        ok = e["samples"] >= min_samples and (e.get("t") or 0) >= 2 and e["posterior_ic"] > 0 and k not in locked
        out[k] = e["posterior_ic"] if ok else 0.0
    return out
