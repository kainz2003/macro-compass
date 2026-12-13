"""Cross-asset intelligence (docs/cross_asset.json): bonds, credit, FX, commodities, gold and equities, on one footing.

Every row labels its measures: observed (market prices and yields), historical percentile (vs the series' own last
10 years), estimate (carry, real yields, decomposition) or model output (equity expected returns, sensitivities).
INPUTS: point-in-time store (Treasury yields, breakevens, TIPS, IG/HY OAS, dollar, gold, oil, BIS REER), BIS policy
rates (macro panel), market prices (docs/market/prices: SPY, EFA, EEM, IEF, TLT, LQD, HYG, TIP, DBC, GLD, UUP and FX
pairs), equity forecasts (docs/equity_forecasts.json) and US growth phases (OECD CLI, 2-month publication lag).
YIELD-CURVE DECOMPOSITION: level = mean(3m, 2y, 10y), slope = 10y - 3m, curvature = 2 x 2y - 3m - 10y (a standard
three-point approximation; not a fitted Nelson-Siegel term structure, and no term-premium estimate).
FX: carry = policy-rate differential vs the US (BIS); valuation = real effective exchange rate vs its 10-year mean
(positive = expensive). Capital-flow data are not available from a free, consistent source.
REGIME PERFORMANCE: mean monthly return (annualised) of each asset by the US CLI phase known at the start of the month.
Historical association, not causation.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .forecast import growth_phase, monthly
from .history import read_json, write_json_atomic

ASSETS = {"SPY": ("US equities", "equity"), "EFA": ("Developed ex-US equities", "equity"), "EEM": ("Emerging-market equities", "equity"),
          "IEF": ("US Treasuries 7-10y", "government bonds"), "TLT": ("US Treasuries 20y+", "government bonds"), "TIP": ("US TIPS", "inflation-linked"),
          "LQD": ("US investment-grade credit", "credit"), "HYG": ("US high-yield credit", "credit"), "DBC": ("Broad commodities", "commodities"),
          "GLD": ("Gold", "real assets"), "UUP": ("US dollar index", "fx")}


def pctile(series: list[float], x: float) -> float | None:
    s = [v for v in series if v is not None]
    return sum(1 for v in s if v < x) / len(s) if len(s) >= 24 and x is not None else None


def _monthly_last(pts: list[tuple[str, float]]) -> dict[str, float]:
    out = {}
    for p, v in pts:
        out[p[:7]] = v
    return out


def rates_block(P, asof: str) -> dict:
    if P is None:
        return {"available": False, "reason": "point-in-time store missing"}
    m = {s: _monthly_last(P.known(s, asof)) for s in ("DGS3MO", "DGS2", "DGS10", "DFII10", "T10YIE", "THREEFYTP10") if P.has(s)}
    if not all(k in m for k in ("DGS3MO", "DGS2", "DGS10")):
        return {"available": False, "reason": "Treasury yields not in the store"}
    months = sorted(set(m["DGS3MO"]) & set(m["DGS2"]) & set(m["DGS10"]))
    lvl = [(m["DGS3MO"][k] + m["DGS2"][k] + m["DGS10"][k]) / 3 for k in months]
    slope = [m["DGS10"][k] - m["DGS3MO"][k] for k in months]
    curv = [2 * m["DGS2"][k] - m["DGS3MO"][k] - m["DGS10"][k] for k in months]
    h = slice(-120, None)
    out = {"available": True, "as_of": months[-1], "y10": m["DGS10"][months[-1]], "y2": m["DGS2"][months[-1]], "y3m": m["DGS3MO"][months[-1]],
           "level": lvl[-1], "slope_10y_3m": slope[-1], "curvature": curv[-1],
           "level_pct_10y": pctile(lvl[h], lvl[-1]), "slope_pct_10y": pctile(slope[h], slope[-1]), "curvature_pct_10y": pctile(curv[h], curv[-1]),
           "y10_change_3m": m["DGS10"][months[-1]] - m["DGS10"][months[-4]] if len(months) > 4 else None,
           "method": "three-point decomposition; no term-premium model"}
    if "THREEFYTP10" in m:
        tk = sorted(m["THREEFYTP10"])
        tp = m["THREEFYTP10"][tk[-1]]
        out.update(term_premium_10y=tp, expected_path_10y=out["y10"] - tp, term_premium_pct_10y=pctile([m["THREEFYTP10"][k] for k in tk][-120:], tp),
                   term_premium_note="MODEL OUTPUT (Kim-Wright affine model via FRED; revised history). 10y yield = expected short-rate path + term premium.")
    if "DFII10" in m:
        rk = sorted(m["DFII10"])
        out["real_10y"] = m["DFII10"][rk[-1]]
        out["real_10y_pct_10y"] = pctile([m["DFII10"][k] for k in rk][-120:], out["real_10y"])
    if "T10YIE" in m:
        bk = sorted(m["T10YIE"])
        out["breakeven_10y"] = m["T10YIE"][bk[-1]]
        out["breakeven_pct_10y"] = pctile([m["T10YIE"][k] for k in bk][-120:], out["breakeven_10y"])
    return out


def credit_block(P, asof: str) -> dict:
    out = {}
    for sid, name in (("BAMLC0A0CM", "investment grade"), ("BAMLH0A0HYM2", "high yield")):
        if P is None or not P.has(sid):
            continue
        ser = _monthly_last(P.known(sid, asof))
        ks = sorted(ser)
        v = ser[ks[-1]]
        out[name] = {"oas": v, "as_of": ks[-1], "pct_10y": pctile([ser[k] for k in ks][-120:], v), "pct_full": pctile([ser[k] for k in ks], v),
                     "change_3m": v - ser[ks[-4]] if len(ks) > 4 else None, "carry": v,
                     "reading": "tight (expensive)" if (pctile([ser[k] for k in ks][-120:], v) or 0.5) < 0.2 else "wide (cheap)" if (pctile([ser[k] for k in ks][-120:], v) or 0.5) > 0.8 else "near its 10-year middle"}
    if "investment grade" in out and "high yield" in out:
        out["hy_minus_ig"] = out["high yield"]["oas"] - out["investment grade"]["oas"]
    return out or {"available": False, "reason": "spreads not in the point-in-time store"}


def fx_block(panel: dict, P, asof: str) -> list[dict]:
    from .macro_intel import POLICY_FX
    us = monthly(panel, "BIS:CBPOL:USA")
    usr = us[-1][1] if us else None
    reer = {"USA": "US", "CAN": "CA", "GBR": "GB", "JPN": "JP", "CHN": "CN"}
    rows = []
    for iso, ccy in POLICY_FX.items():
        pol = monthly(panel, f"BIS:CBPOL:{iso}")
        row = {"currency": ccy, "iso3": iso, "policy_rate": pol[-1][1] if pol else None}
        row["carry_vs_usd"] = row["policy_rate"] - usr if row["policy_rate"] is not None and usr is not None and iso != "USA" else None
        cc = reer.get(iso)
        if P is not None and cc and P.has(f"BIS:REER:{cc}"):
            k = P.known(f"BIS:REER:{cc}", asof)
            vals = [v for _, v in k][-120:]
            if len(vals) >= 60:
                row["reer_vs_10y_mean"] = vals[-1] / float(np.mean(vals)) - 1
                row["reer_as_of"] = k[-1][0]
        rows.append(row)
    if P is not None and P.has("BIS:REER:XM"):
        k = P.known("BIS:REER:XM", asof)
        vals = [v for _, v in k][-120:]
        rows.append({"currency": "EUR", "iso3": "EUR", "reer_vs_10y_mean": vals[-1] / float(np.mean(vals)) - 1 if len(vals) >= 60 else None})
    return rows


def price_frame(docs: Path, syms) -> pd.DataFrame:
    cols = {}
    for s in syms:
        f = read_json(Path(docs) / "market/prices" / f"{s.replace('^', '_').replace('=', '_')}.json", None)
        if not f:
            continue
        ser = pd.Series({b[0]: (b[5] if len(b) > 5 and b[5] else b[4]) for b in f.get("bars", []) if b[4]})
        if len(ser):
            ser.index = pd.to_datetime(ser.index)
            cols[s] = ser.resample("ME").last()
    return pd.DataFrame(cols)


def asset_rows(M: pd.DataFrame, phases: dict[str, str]) -> tuple[list[dict], dict]:
    rows = []
    R = np.log(M).diff()
    for s in M.columns:
        p = M[s].dropna()
        if len(p) < 14:
            continue
        r = R[s].dropna()
        row = {"symbol": s, "name": ASSETS.get(s, (s,))[0], "class": ASSETS.get(s, (s, "other"))[1],
               "momentum_12_1": float(np.log(p.iloc[-2] / p.iloc[-13])), "vol_12m": float(r[-12:].std() * math.sqrt(12)),
               "drawdown_from_peak": float(p.iloc[-1] / p.max() - 1), "as_of": str(p.index[-1].date())}
        by = {}
        for t, v in r.items():
            ph = phases.get((t - pd.offsets.MonthBegin(1)).strftime("%Y-%m"))
            if ph:
                by.setdefault(ph, []).append(v)
        row["by_regime"] = {k: {"annualised": float(np.mean(v) * 12), "months": len(v)} for k, v in by.items() if len(v) >= 6}
        rows.append(row)
    corr = R.dropna(how="all").iloc[-60:].corr(min_periods=24)
    return rows, {"assets": list(corr.columns), "matrix": [[None if not np.isfinite(x) else round(float(x), 3) for x in r] for r in corr.to_numpy()], "months": int(min(60, len(R)))}


def phases_from_cli(panel: dict, iso: str = "USA", lag: int = 2) -> dict[str, str]:
    cli = monthly(panel, f"OECD:CLI:{iso}")
    out = {}
    for i in range(7, len(cli)):
        g = growth_phase(cli[: i + 1])
        y, m = int(cli[i][0][:4]), int(cli[i][0][5:7]) + lag
        out[f"{y + (m - 1) // 12}-{(m - 1) % 12 + 1:02d}"] = g["phase"]           # known `lag` months after the reference month
    return out


def build(docs: Path, today: str | None = None) -> dict:
    docs = Path(docs)
    today = today or date.today().isoformat()
    panel = read_json(docs / "research/global/macro_panel.json", None) or {}
    store = read_json(docs / "research/pit/macro.json", None)
    from .pit import PIT
    P = PIT(store) if store else None
    M = price_frame(docs, ASSETS)
    phases = phases_from_cli(panel)
    rows, corr = asset_rows(M, phases) if not M.empty else ([], None)
    eq = read_json(docs / "equity_forecasts.json", None) or {}
    gold = None
    if P is not None and P.has("GOLDAMGBD228NLBM") and P.has("DFII10"):
        g, ry = _monthly_last(P.known("GOLDAMGBD228NLBM", today)), _monthly_last(P.known("DFII10", today))
        ks = sorted(set(g) & set(ry))[-121:]
        if len(ks) > 40:
            dg = np.diff(np.log([g[k] for k in ks]))
            dr = np.diff([ry[k] for k in ks])
            b = float(np.polyfit(dr, dg, 1)[0])
            gold = {"price": g[ks[-1]], "beta_to_real_yield_change": b, "months": len(dg),
                    "reading": f"historically gold moved {b * 100:+.1f}% per +1pp in the 10-year real yield (association, not causation)"}
    rb, cb = rates_block(P, today), credit_block(P, today)
    out = {"meta": {"generated": today, "method": __doc__.strip()}, "rates": rb, "credit": cb, "fx": fx_block(panel, P, today),
           "forward_expected": forward_returns(rb, cb, docs),
           "assets": rows, "correlation": corr, "gold": gold, "equity_risk_premium": eq.get("us_equity_risk_premium"),
           "equity_expected": {k: {"expected_12m": v.get("expected_12m"), "basis": v.get("basis")} for k, v in ((eq.get("markets") or {}).get("assets") or {}).items()},
           "equity_expected_note": "historical baseline (research): an expanding historical mean, not a forward-looking estimate; see forward_expected",
           "diversification": diversification(M) if not M.empty else None}
    write_json_atomic(docs / "cross_asset.json", json.loads(json.dumps(out, default=float)))
    return {"assets": len(rows), "rates": out["rates"].get("available", True), "fx": len(out["fx"])}


# building-block assumptions (stated, not fitted): long-run real earnings growth and credit losses
REAL_GROWTH = {"SPY": 0.015, "EFA": 0.010, "EEM": 0.020}
CREDIT_LOSS = {"investment grade": 0.002, "high yield": 0.021}      # IG ~0.2%/yr; HY 3.5% default x 60% loss


def _trailing_yield(docs: Path, sym: str) -> tuple[float, str] | None:
    d = read_json(Path(docs) / "market/prices" / f"{sym}.json", None)
    if not d or not d.get("bars"):
        return None
    last = d["bars"][-1]
    cut = f"{int(last[0][:4]) - 1}{last[0][4:]}"
    dv = sum(a for x, a in d.get("dividends", []) if x > cut)
    return (dv / last[4], last[0]) if last[4] and dv > 0 else None


def forward_returns(rates: dict, credit: dict, docs: Path) -> dict:
    """FORWARD-LOOKING expected returns (about 10 years, nominal USD, a year) from today's yields and stated assumptions.
    Not historical averages: cash and bonds use current yields (observed), credit adds spread minus expected losses,
    equities use trailing distribution yield + long-run real growth + market inflation expectations (no valuation
    mean-reversion term). Historical and regime-conditioned returns are reported separately as research."""
    rows = []
    if not rates.get("available"):
        return {"available": False, "reason": "needs the point-in-time rates store (DGS3MO, DGS10, T10YIE)", "rows": []}
    y10, y3m, be, real = rates.get("y10"), rates.get("y3m"), rates.get("breakeven_10y"), rates.get("real_10y")
    infl = (be or 2.0) / 100
    rows.append({"asset": "US T-bills (cash)", "symbol": "BIL", "expected": y3m / 100, "kind": "observed", "components": {"3-month yield": y3m / 100},
                 "note": "today's yield; the 10-year path of short rates is uncertain"})
    rows.append({"asset": "US Treasuries (10-year)", "symbol": "IEF", "expected": y10 / 100, "kind": "observed", "components": {"10-year yield": y10 / 100},
                 "note": "yield to maturity approximates the 10-year return of a held bond"})
    if real is not None:
        rows.append({"asset": "US TIPS (10-year)", "symbol": "TIP", "expected": real / 100 + infl, "kind": "observed + market inflation expectation",
                     "components": {"real yield": real / 100, "breakeven inflation": infl}, "note": "real yield plus breakeven inflation"})
    for name, sym in (("investment grade", "LQD"), ("high yield", "HYG")):
        c = credit.get(name)
        if c:
            rows.append({"asset": f"US {name} credit", "symbol": sym, "expected": y10 / 100 + c["oas"] / 100 - CREDIT_LOSS[name], "kind": "estimate",
                         "components": {"Treasury yield": y10 / 100, "spread": c["oas"] / 100, "expected credit losses": -CREDIT_LOSS[name]},
                         "note": "spread minus long-run average default losses (assumption); duration mismatch with the 10-year yield ignored"})
    for sym, name in (("SPY", "US equities"), ("EFA", "Developed ex-US equities"), ("EEM", "Emerging-market equities")):
        dy = _trailing_yield(docs, sym)
        if dy:
            rows.append({"asset": name, "symbol": sym, "expected": dy[0] + REAL_GROWTH[sym] + infl, "kind": "model (building blocks)",
                         "components": {"distribution yield (trailing 12m)": dy[0], "real earnings growth (assumption)": REAL_GROWTH[sym], "inflation (breakeven)": infl},
                         "note": "no valuation mean-reversion term; non-US returns in USD exclude any currency view", "as_of": dy[1]})
        else:
            rows.append({"asset": name, "symbol": sym, "expected": None, "kind": "unavailable", "note": f"no stored distribution history for {sym}"})
    rows.append({"asset": "Gold", "symbol": "GLD", "expected": infl, "kind": "assumption", "components": {"inflation (breakeven)": infl},
                 "note": "no yield; long-run real return assumed zero (low confidence)"})
    return {"available": True, "horizon": "about 10 years, annualised, nominal USD", "as_of": rates.get("as_of"), "rows": rows,
            "method": forward_returns.__doc__.strip()}


def diversification(M: pd.DataFrame) -> dict | None:
    R = np.log(M).diff().dropna(how="any").iloc[-60:]
    if len(R) < 24 or R.shape[1] < 3:
        return None
    w = np.ones(R.shape[1]) / R.shape[1]
    C = R.cov().to_numpy() * 12
    pv = math.sqrt(float(w @ C @ w))
    return {"equal_weight_vol": pv, "avg_asset_vol": float(np.mean(np.sqrt(np.diag(C)))), "diversification_ratio": float(np.mean(np.sqrt(np.diag(C)))) / pv if pv else None,
            "assets": list(R.columns), "months": len(R)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Cross-asset intelligence (no network)")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs)))


if __name__ == "__main__":
    main()
