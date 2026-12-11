"""Country macro intelligence (docs/macro_intel.json): comparison, momentum, surprises, recession risk, turning points,
vulnerability and central-bank reaction functions. Complements compass/forecast.py (forecasts, regimes, analogues).

All inputs are already collected: macro panel (IMF WEO incl. fiscal and current account, OECD CLI, BIS policy rates),
the point-in-time store (compass/pit.py) and the economic-calendar event store (docs/history/econ_events.json).
METHODS
  momentum     mean of standardised recent changes (each z-scored against its own 10-year history): CLI 3-month change,
               plus first-release US industrial production, retail sales and payroll growth changes; Canada monthly GDP.
  surprises    released events with consensus: surprise z (actual - consensus over the release's own history), signed by
               the release's polarity (higher is better / worse), exponentially weighted (30-day half-life, 120 days).
  recession    (a) US: logistic regression of an NBER recession starting within 12 months on the 10y-3m curve and the
               6-month change in the high-yield spread, refitted walk-forward; (b) all countries: pooled logistic of
               next-year negative IMF real GDP growth on the December CLI gap, its 6-month change and the 12-month
               policy-rate change, walk-forward by year. Both report the Brier skill score against the base rate; a
               model that does not beat the base rate is flagged and the base rate is shown beside it.
  turning pts  local CLI peaks/troughs (6-month window, alternating, at least 9 months apart; Bry-Boschan-style).
  vulnerability cross-country percentile of: current-account deficit, gross public debt, fiscal deficit, inflation and
               a negative real policy rate (IMF/BIS); coverage reported.
  reaction fn  descriptive Taylor-type regression of the policy rate on inflation and the CLI gap (monthly, 15 years);
               the "implied" rate is the fitted value. Correlation, not a causal model of the central bank.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from .forecast import annual, monthly
from .history import read_json, write_json_atomic

POLICY_FX = {"USA": "USD", "CAN": "CAD", "GBR": "GBP", "JPN": "JPY", "CHN": "CNY", "AUS": "AUD", "CHE": "CHF", "SWE": "SEK", "NOR": "NOK",
             "DNK": "DKK", "POL": "PLN", "BRA": "BRL", "MEX": "MXN", "IND": "INR", "KOR": "KRW", "IDN": "IDR", "ZAF": "ZAR", "TUR": "TRY",
             "CHL": "CLP", "ISR": "ILS", "SAU": "SAR", "SGP": "SGD", "THA": "THB", "TWN": "TWD"}


def _z_last(xs: list[float], window: int = 120) -> float | None:
    x = [v for v in xs if v is not None and np.isfinite(v)][-window:]
    if len(x) < 24:
        return None
    sd = float(np.std(x[:-1]))
    return (x[-1] - float(np.mean(x[:-1]))) / sd if sd > 0 else None


def momentum(panel: dict, iso: str, pit_obj=None, asof: str | None = None) -> dict:
    comps = []
    cli = monthly(panel, f"OECD:CLI:{iso}")
    if len(cli) > 30:
        ch = [cli[i][1] - cli[i - 3][1] for i in range(3, len(cli))]
        z = _z_last(ch)
        if z is not None:
            comps.append({"indicator": "OECD CLI, 3-month change", "z": z, "as_of": cli[-1][0]})
    if pit_obj is not None and asof:
        sids = {"USA": [("INDPRO", "industrial production y/y, 3-month change"), ("RSAFS", "retail sales y/y, 3-month change"), ("PAYEMS", "payrolls y/y, 3-month change")],
                "CAN": [("STATCAN:v65201210", "monthly GDP y/y, 3-month change")]}.get(iso, [])
        for sid, label in sids:
            if not pit_obj.has(sid):
                continue
            k = pit_obj.known(sid, asof)
            vals = dict(k)
            yo = []
            for p, v in k:
                y0 = f"{int(p[:4]) - 1}{p[4:]}"
                yo.append((v / vals[y0] - 1) * 100 if vals.get(y0) else None)
            ch = [yo[i] - yo[i - 3] if yo[i] is not None and yo[i - 3] is not None else None for i in range(3, len(yo))]
            z = _z_last(ch)
            if z is not None:
                comps.append({"indicator": label, "z": z, "as_of": k[-1][0], "vintage": "first release"})
    score = float(np.mean([c["z"] for c in comps])) if comps else None
    return {"score": score, "components": comps, "reading": None if score is None else "improving" if score > 0.5 else "deteriorating" if score < -0.5 else "stable"}


def surprise_index(events: dict, iso: str, asof: str, half_life: float = 30.0, window: int = 120) -> dict:
    from .calendar_events import assess
    now = datetime.fromisoformat(asof[:10])
    num = den = 0.0
    used = []
    for e in events.get("events", {}).values():
        if e.get("iso3") != iso or not e.get("polarity"):
            continue
        t = datetime.fromisoformat(e["time_utc"][:19].replace("Z", ""))
        age = (now - t).days
        if age < 0 or age > window:
            continue
        a = assess(e, events)
        z = a.get("surprise_z")
        if z is None:
            continue
        w = 0.5 ** (age / half_life)
        num += w * z * e["polarity"]
        den += w
        used.append({"event": e["event"], "date": e["time_utc"][:10], "z": z, "signed": z * e["polarity"]})
    return {"index": num / den if den else None, "events": len(used), "recent": sorted(used, key=lambda x: x["date"])[-6:],
            "method": "polarity-signed surprise z, 30-day half-life over 120 days"}


def _logit_fit(X: np.ndarray, y: np.ndarray, l2: float = 1.0, it: int = 50) -> np.ndarray:
    b = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ b))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None]) + l2 * np.eye(X.shape[1])
        g = X.T @ (y - p) - l2 * b
        b = b + np.linalg.solve(H, g)
    return b


def _brier(p, y):
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))


def pooled_recession(panel: dict, isos: list[str], first_test: int = 2005) -> dict:
    rows = []
    for iso in isos:
        cli = dict(monthly(panel, f"OECD:CLI:{iso}"))
        pol = dict(monthly(panel, f"BIS:CBPOL:{iso}"))
        act, cons = annual(panel, f"IMF:NGDP_RPCH:{iso}")
        g = dict(act)
        for y in range(1991, date.today().year + 1):
            dec, jun = f"{y}-12", f"{y}-06"
            if dec not in cli or jun not in cli:
                continue
            pr = pol.get(dec, None) - pol[f"{y - 1}-12"] if dec in pol and f"{y - 1}-12" in pol else 0.0
            rows.append({"iso": iso, "year": y, "x": [1.0, cli[dec] - 100, cli[dec] - cli[jun], pr], "y": (1.0 if g[y + 1] < 0 else 0.0) if y + 1 in g else None})
    test = [r for r in rows if r["y"] is not None and r["year"] >= first_test]
    preds = []
    for r in test:
        # a training row's target (growth in year q+1) is published in April of q+2: usable in December of r only if q <= r-2
        tr = [q for q in rows if q["y"] is not None and q["year"] <= r["year"] - 2]
        if len(tr) < 100:
            continue
        b = _logit_fit(np.array([q["x"] for q in tr]), np.array([q["y"] for q in tr]))
        base = float(np.mean([q["y"] for q in tr]))
        preds.append((1 / (1 + math.exp(-np.dot(b, r["x"]))), base, r["y"], r["iso"], r["year"]))
    ev = None
    if len(preds) >= 30:
        bm, bb = _brier([p[0] for p in preds], [p[2] for p in preds]), _brier([p[1] for p in preds], [p[2] for p in preds])
        ev = {"forecasts": len(preds), "brier_model": bm, "brier_base_rate": bb, "brier_skill": 1 - bm / bb if bb else None, "events": int(sum(p[2] for p in preds)),
              "predictions": [[iso, yr, round(p, 4), round(b, 4), int(y)] for p, b, y, iso, yr in preds]}
    full = [q for q in rows if q["y"] is not None]
    cur = {}
    if len(full) >= 100:
        b = _logit_fit(np.array([q["x"] for q in full]), np.array([q["y"] for q in full]))
        base = float(np.mean([q["y"] for q in full]))
        latest = {}
        for q in rows:
            if q["y"] is None:
                latest[q["iso"]] = q
        for iso, q in latest.items():
            cur[iso] = {"probability": 1 / (1 + math.exp(-np.dot(b, q["x"]))), "base_rate": base, "as_of_year": q["year"]}
    skill_ok = bool(ev and ev["brier_skill"] is not None and ev["brier_skill"] > 0)
    return {"evaluation": ev, "current": cur, "model_beats_base_rate": skill_ok,
            "target": "next calendar year's IMF real GDP growth below zero", "method": "pooled logistic, walk-forward by year"}


def us_recession(pit_obj, asof: str, first_test: str = "1995-01") -> dict | None:
    if pit_obj is None or not all(pit_obj.has(s) for s in ("DGS10", "DGS3MO", "USREC")):
        return None
    def mavg(sid):
        m = {}
        for p, v in pit_obj.known(sid, asof):
            m.setdefault(p[:7], []).append(v)
        return {k: float(np.mean(v)) for k, v in m.items()}
    t10, t3, rec = mavg("DGS10"), mavg("DGS3MO"), {p[:7]: v for p, v in pit_obj.known("USREC", "9999-12-31")}
    hy = mavg("BAMLH0A0HYM2") if pit_obj.has("BAMLH0A0HYM2") else {}
    months = sorted(set(t10) & set(t3))

    def add(m, k):
        y, mo = int(m[:4]), int(m[5:7]) + k
        return f"{y + (mo - 1) // 12}-{(mo - 1) % 12 + 1:02d}"
    rows = []
    for m in months:
        h6 = hy.get(m, None) - hy.get(add(m, -6), None) if m in hy and add(m, -6) in hy else 0.0
        fut = [rec.get(add(m, k)) for k in range(1, 13)]
        y = None if any(v is None for v in fut) or rec.get(m) == 1 else float(max(fut) == 1)
        rows.append((m, [1.0, t10[m] - t3[m], h6], y))
    preds = []
    for i, (m, x, y) in enumerate(rows):
        if m < first_test or y is None:
            continue
        tr = [r for r in rows[:i] if r[2] is not None and add(r[0], 12) < m]       # target known before m (NBER dates lag; conservative)
        if len(tr) < 120 or sum(r[2] for r in tr) < 3:
            continue
        b = _logit_fit(np.array([r[1] for r in tr]), np.array([r[2] for r in tr]))
        preds.append((1 / (1 + math.exp(-np.dot(b, x))), float(np.mean([r[2] for r in tr])), y))
    ev = None
    if len(preds) >= 60:
        bm, bb = _brier([p for p, _, _ in preds], [y for *_, y in preds]), _brier([b for _, b, _ in preds], [y for *_, y in preds])
        ev = {"forecasts": len(preds), "brier_model": bm, "brier_base_rate": bb, "brier_skill": 1 - bm / bb if bb else None}
    tr = [r for r in rows if r[2] is not None]
    if len(tr) < 120:
        return {"evaluation": ev, "current": None}
    b = _logit_fit(np.array([r[1] for r in tr]), np.array([r[2] for r in tr]))
    m, x, _ = rows[-1]
    return {"evaluation": ev, "current": {"probability_12m": 1 / (1 + math.exp(-np.dot(b, x))), "curve_10y_3m": x[1], "hy_change_6m": x[2], "as_of": m},
            "model_beats_base_rate": bool(ev and ev["brier_skill"] and ev["brier_skill"] > 0),
            "method": "logistic on the 10y-3m curve and 6-month HY OAS change; NBER recession dates (published with long lags)"}


def turning_points(cli: list[tuple[str, float]], w: int = 6, min_gap: int = 9) -> dict | None:
    if len(cli) < 2 * w + 3:
        return None
    v = [x for _, x in cli]
    pts = []
    for i in range(w, len(v) - w):
        seg = v[i - w:i + w + 1]
        kind = "peak" if v[i] == max(seg) else "trough" if v[i] == min(seg) else None
        if not kind:
            continue
        if pts and pts[-1][1] == kind:
            if (kind == "peak" and v[i] > v[pts[-1][0]]) or (kind == "trough" and v[i] < v[pts[-1][0]]):
                pts[-1] = (i, kind)
            continue
        if pts and i - pts[-1][0] < min_gap:
            continue
        pts.append((i, kind))
    last = pts[-1] if pts else None
    d3 = v[-1] - v[-4]
    forming = None
    if last and len(v) - 1 - last[0] >= min_gap:
        if last[1] == "trough" and d3 < 0 and max(v[last[0]:]) == max(v[-4:]):
            forming = "possible peak forming (CLI rolling over)"
        elif last[1] == "peak" and d3 > 0 and min(v[last[0]:]) == min(v[-4:]):
            forming = "possible trough forming (CLI turning up)"
    return {"points": [{"month": cli[i][0], "type": k, "cli": round(v[i], 2)} for i, k in pts[-8:]],
            "last": {"month": cli[last[0]][0], "type": last[1], "months_ago": len(v) - 1 - last[0]} if last else None, "signal": forming,
            "caveat": "turning points use revised CLI history; the latest months are provisional (a peak is confirmed only 6 months later)"}


def reaction_function(panel: dict, iso: str, years: int = 15) -> dict | None:
    pol = dict(monthly(panel, f"BIS:CBPOL:{iso}"))
    cli = dict(monthly(panel, f"OECD:CLI:{iso}"))
    act, cons = annual(panel, f"IMF:PCPIPCH:{iso}")
    cpi = dict(act) | {y: v for y, v in cons.items() if y not in dict(act)}
    ms = sorted(m for m in pol if m in cli and int(m[:4]) in cpi)[-years * 12:]
    if len(ms) < 60:
        return None
    X = np.array([[1.0, cpi[int(m[:4])], cli[m] - 100] for m in ms])
    y = np.array([pol[m] for m in ms])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    fit = X @ b
    r2 = 1 - float(np.sum((y - fit) ** 2) / np.sum((y - y.mean()) ** 2)) if np.var(y) > 0 else None
    return {"intercept": float(b[0]), "inflation_coef": float(b[1]), "cli_gap_coef": float(b[2]), "r2": r2, "months": len(ms), "period": [ms[0], ms[-1]],
            "policy_rate": float(y[-1]), "implied_rate": float(fit[-1]), "gap": float(y[-1] - fit[-1]),
            "reading": "policy tighter than its historical pattern" if y[-1] - fit[-1] > 0.5 else "policy looser than its historical pattern" if y[-1] - fit[-1] < -0.5 else "in line with its historical pattern",
            "caveat": "descriptive fit (annual CPI assigned to months); not a causal model of the central bank"}


def snapshot(panel: dict, iso: str) -> dict:
    yr = date.today().year
    out = {}
    for code, key in (("NGDP_RPCH", "gdp_growth"), ("PCPIPCH", "inflation"), ("LUR", "unemployment"), ("GGXCNL_NGDP", "fiscal_balance"),
                      ("GGXWDG_NGDP", "gross_debt"), ("BCA_NGDPD", "current_account")):
        act, cons = annual(panel, f"IMF:{code}:{iso}")
        allv = dict(act) | {y: v for y, v in cons.items() if y not in dict(act)}
        out[key] = allv.get(yr)
        out[key + "_next"] = allv.get(yr + 1)
    pol = monthly(panel, f"BIS:CBPOL:{iso}")
    out["policy_rate"] = pol[-1][1] if pol else None
    out["real_policy_rate"] = out["policy_rate"] - out["inflation"] if out["policy_rate"] is not None and out["inflation"] is not None else None
    return out


def vulnerability(snaps: dict) -> dict:
    keys = [("current_account", -1), ("gross_debt", 1), ("fiscal_balance", -1), ("inflation", 1), ("real_policy_rate", -1)]
    out = {}
    for iso, s in snaps.items():
        sc, used = [], []
        for k, sign in keys:
            vals = [x[k] for x in snaps.values() if x.get(k) is not None]
            if s.get(k) is None or len(vals) < 8:
                continue
            pct = sum(1 for v in vals if sign * v < sign * s[k]) / len(vals)
            sc.append(pct)
            used.append(k)
        out[iso] = {"score": round(100 * float(np.mean(sc)), 1) if len(sc) >= 3 else None, "components": used,
                    "method": "mean cross-country percentile (higher = more vulnerable)"}
    return out


def build(docs: Path, today: str | None = None) -> dict:
    docs = Path(docs)
    today = today or date.today().isoformat()
    panel = read_json(docs / "research/global/macro_panel.json", None) or {}
    store = read_json(docs / "research/pit/macro.json", None)
    events = read_json(docs / "history/econ_events.json", None) or {"events": {}}
    from .globaldata import ECONOMIES
    from .pit import PIT
    P = PIT(store) if store else None
    isos = list(ECONOMIES)
    snaps = {iso: snapshot(panel, iso) for iso in isos}
    vul = vulnerability(snaps)
    rec = pooled_recession(panel, isos)
    countries = {}
    for iso in isos:
        cli = monthly(panel, f"OECD:CLI:{iso}")
        countries[iso] = {"name": ECONOMIES[iso][0], "region": ECONOMIES[iso][1], "snapshot": snaps[iso], "momentum": momentum(panel, iso, P, today),
                          "surprises": surprise_index(events, iso, today), "turning_points": turning_points(cli) if cli else None,
                          "vulnerability": vul[iso], "reaction_function": reaction_function(panel, iso),
                          "recession_risk": rec["current"].get(iso)}
    from .model_governance import Registry
    if Registry(docs / "research/registry_log.jsonl").is_locked("pooled_recession_logit"):
        for c in countries.values():                       # governance rejected the model: publish the base rate, keep the model visible
            r = c.get("recession_risk")
            if r:
                c["recession_risk"] = {**r, "model_probability": r["probability"], "probability": r["base_rate"],
                                       "basis": "base rate: the model failed its governance gate (skill not stable across sample halves)"}
    us = us_recession(P, today) if P else None
    from .pit import monitor
    out = {"meta": {"generated": today, "method": __doc__.strip(), "kinds": {"snapshot": "observed data / IMF estimates", "momentum/surprises": "derived from observed data",
                                                                               "recession_risk/reaction_function": "model output", "vulnerability": "derived ranking"}},
           "countries": countries, "recession_model": {k: v for k, v in rec.items() if k != "current"}, "us_recession": us,
           "us_monitor": monitor(store, today) if store else None}
    write_json_atomic(docs / "macro_intel.json", json.loads(json.dumps(out, default=float)))
    return {"countries": len(countries), "recession_beats_base": rec["model_beats_base_rate"], "recession_eval": rec["evaluation"]}


def main() -> None:
    ap = argparse.ArgumentParser(description="Country macro intelligence (no network)")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs), default=str))


if __name__ == "__main__":
    main()
