"""Macro transmission engine (docs/transmission.json): macro shocks -> factor proxies -> asset classes -> sectors ->
companies; the browser applies the same factor shocks to the private portfolio (pf-core stressTest with its betas).

LINK 1  macro variable -> factor-proxy return per unit shock. Each link is either HISTORICAL (OLS slope of monthly
        factor-proxy returns on monthly changes of the macro variable over up to 15 years, used only if |t| >= 2 and
        n >= 60; range = slope +/- 1.645 standard errors) or an ASSUMPTION (documented default: duration arithmetic for
        rates and credit, judgement elsewhere; range = 50% to 150% of the point value). Labels say which.
LINK 2  factor -> asset classes and sectors: historical multi-factor betas of sector ETFs where prices exist, else the
        qualitative sector directions of docs/scenarios.json (marked).
LINK 3  sector -> companies: the companies in the affected sectors with their current thesis stance (no company-level
        beta is claimed).
All outputs are conditional "if the shock happens, the historical / assumed relationship implies" statements:
associations, not established causation. Ranges reflect estimation or assumption uncertainty only.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .model_governance import stability
from .history import read_json, write_json_atomic

MACRO = {
    "rates": ("10-year Treasury yield", "pp", "DGS10", "diff"),
    "inflation": ("10-year breakeven inflation", "pp", "T10YIE", "diff"),
    "credit": ("High-yield credit spread (OAS)", "pp", "BAMLH0A0HYM2", "diff"),
    "oil": ("WTI crude oil", "% change", "DCOILWTICO", "pct"),
    "usd": ("Broad US dollar", "% change", "DTWEXBGS", "pct"),
    "growth": ("US growth (real GDP, pp vs expectations)", "pp", None, None),
    "china": ("China growth (pp vs expectations)", "pp", None, None),
    "fiscal": ("Fiscal stress (term premium, pp)", "pp", None, None),
    "liquidity": ("Fed net liquidity", "% change", None, None),
}
# per unit of the macro variable (1pp or 1%), factor-proxy return. Duration arithmetic: IEF ~7.5y, HYG ~4y spread duration.
ASSUMED = {
    "rates": {"rates": -0.075, "market": -0.03, "usd": 0.02, "value": 0.01, "credit": -0.005},
    "inflation": {"inflation": 0.06, "rates": -0.04, "market": -0.03, "commodities": 0.05, "oil": 0.06},
    "credit": {"credit": -0.045, "market": -0.07, "rates": 0.01, "size": -0.02, "quality": 0.02, "growth": -0.02},
    "oil": {"oil": 0.01, "commodities": 0.004, "inflation": 0.0005, "market": -0.001},
    "usd": {"usd": 0.01, "commodities": -0.008, "market": -0.004},
    "growth": {"market": 0.07, "growth": 0.05, "credit": 0.02, "rates": -0.04, "commodities": 0.05, "oil": 0.07, "size": 0.02},
    "china": {"commodities": 0.04, "oil": 0.03, "market": 0.02, "usd": -0.005},
    "fiscal": {"rates": -0.075, "market": -0.03, "usd": -0.01},
    "liquidity": {"market": 0.003, "credit": 0.001, "momentum": 0.001},
}
FACTOR_LEGS = {"market": ["SPY"], "rates": ["IEF"], "commodities": ["DBC"], "usd": ["UUP"], "size": ["IWM", "SPY"], "value": ["IWD", "IWF"],
               "momentum": ["MTUM", "SPY"], "quality": ["QUAL", "SPY"], "inflation": ["TIP", "IEF"], "credit": ["HYG", "IEF"], "growth": ["XLY", "XLP"], "oil": ["CL=F"]}
ASSET_LOADINGS = {   # asset-class return per unit factor-proxy return (definitions, not estimates)
    "SPY": {"market": 1.0}, "EFA": {"market": 0.9, "usd": -0.5}, "EEM": {"market": 1.1, "usd": -0.8, "commodities": 0.2},
    "IEF": {"rates": 1.0}, "TLT": {"rates": 2.2}, "TIP": {"rates": 1.0, "inflation": 1.0}, "LQD": {"rates": 1.1, "credit": 0.35},
    "HYG": {"rates": 1.0, "credit": 1.0}, "DBC": {"commodities": 1.0}, "UUP": {"usd": 1.0}, "GLD": {"usd": -0.6, "inflation": 0.8},
}


def _monthly_factor_returns(docs: Path) -> pd.DataFrame:
    from .cross_asset import price_frame
    syms = sorted({s for v in FACTOR_LEGS.values() for s in v})
    M = price_frame(docs, syms)
    R = np.log(M).diff()
    out = {}
    for f, legs in FACTOR_LEGS.items():
        if all(l in R for l in legs):
            out[f] = R[legs[0]] - (R[legs[1]] if len(legs) > 1 else 0)
    return pd.DataFrame(out)


def historical_links(docs: Path, pit_store: dict | None, asof: str) -> dict:
    if not pit_store:
        return {}
    from .pit import PIT
    P = PIT(pit_store)
    F = _monthly_factor_returns(docs)
    if F.empty:
        return {}
    out = {}
    for var, (_, _, sid, how) in MACRO.items():
        if not sid or not P.has(sid):
            continue
        ser = {}
        for p, v in P.known(sid, asof):
            ser[p[:7]] = v
        x = pd.Series(ser)
        x.index = pd.to_datetime(x.index) + pd.offsets.MonthEnd(0)
        dx = (np.log(x).diff() * 100) if how == "pct" else x.diff()
        for f in F.columns:
            d = pd.concat([dx.rename("x"), F[f].rename("y")], axis=1).dropna().iloc[-180:]
            if len(d) < 60 or d["x"].std() == 0:
                continue
            b, a = np.polyfit(d["x"], d["y"], 1)
            res = d["y"] - (a + b * d["x"])
            se = math.sqrt(float(res @ res) / (len(d) - 2) / float(((d["x"] - d["x"].mean()) ** 2).sum()))
            if se > 0 and abs(b / se) >= 2:
                out.setdefault(var, {})[f] = {"beta": float(b), "range": [float(b - 1.645 * se), float(b + 1.645 * se)], "t": float(b / se),
                                              "months": len(d), "source": "historical", "stability": stability(d["y"].to_numpy(), d["x"].to_numpy(), 60)}
    return out


def links(hist: dict) -> dict:
    out = {}
    for var, row in ASSUMED.items():
        out[var] = {}
        for f, b in row.items():
            out[var][f] = {"beta": b, "range": sorted([0.5 * b, 1.5 * b]), "source": "assumption"}
        for f, h in (hist.get(var) or {}).items():
            if (h.get("stability") or {}).get("status") == "breakdown":   # the latest window contradicts the full sample: keep the prior, show both
                base = out[var].get(f) or {"beta": 0.0, "range": [0.0, 0.0], "source": "assumption"}
                out[var][f] = {**base, "range": sorted([min(base["range"][0], h["range"][0]), max(base["range"][1], h["range"][1])]),
                               "historical_rejected": h, "note": "historical estimate broke down in the latest 60 months; assumption kept, range widened"}
            else:
                out[var][f] = h                                 # history replaces the assumption where it is significant and stable
    return out


def sector_betas(docs: Path) -> dict:
    from . import config
    from .cross_asset import price_frame
    F = _monthly_factor_returns(docs)
    etfs = {etf: code for code, _, etf in config.SECTORS}
    S = price_frame(docs, etfs)
    out = {}
    if F.empty or S.empty:
        return out
    R = np.log(S).diff()
    cols = [c for c in ("market", "rates", "credit", "oil", "usd", "inflation", "growth") if c in F]
    for etf, code in etfs.items():
        if etf not in R:
            continue
        d = pd.concat([R[etf].rename("y"), F[cols]], axis=1).dropna().iloc[-120:]
        if len(d) < 48:
            continue
        X = np.column_stack([np.ones(len(d)), d[cols].to_numpy()])
        b, *_ = np.linalg.lstsq(X, d["y"].to_numpy(), rcond=None)
        out[code] = {"betas": {c: float(b[i + 1]) for i, c in enumerate(cols)}, "months": len(d), "source": "historical (sector ETF on factor proxies)"}
    return out


def build(docs: Path, today: str | None = None) -> dict:
    docs = Path(docs)
    today = today or date.today().isoformat()
    pit_store = read_json(docs / "research/pit/macro.json", None)
    hist = historical_links(docs, pit_store, today)
    L = links(hist)
    scen = (read_json(docs / "scenarios.json", None) or {}).get("scenarios", [])
    idx = (read_json(docs / "companies/index.json", None) or {}).get("companies", {})
    data = read_json(docs / "data.json", None) or {}
    sector_of = {s["ticker"]: s.get("sector") for s in data.get("stocks", [])}
    by_sector = {}
    for t, c in idx.items():
        sec = sector_of.get(t)
        if sec:
            by_sector.setdefault(sec, []).append({"ticker": t, "stance": c.get("stance"), "expected_base": c.get("expected_base")})
    out = {"meta": {"generated": today, "method": __doc__.strip()},
           "macro": {k: {"label": v[0], "unit": v[1]} for k, v in MACRO.items()}, "links": L,
           "asset_loadings": ASSET_LOADINGS, "sector_betas": sector_betas(docs),
           "sector_directions": {s["id"]: {"label": s["label"], "sectors": s.get("sectors", {})} for s in scen},
           "companies_by_sector": {k: sorted(v, key=lambda x: -(x["expected_base"] or -9))[:12] for k, v in by_sector.items()},
           "presets": {"inflation_shock": {"inflation": 1.0, "rates": 0.75, "oil": 15}, "rate_shock": {"rates": 1.0}, "recession": {"growth": -2.5, "credit": 2.0, "rates": -1.0, "oil": -25},
                       "credit_crisis": {"credit": 4.0, "growth": -2.0, "rates": -1.0}, "oil_shock": {"oil": 50, "inflation": 0.5}, "dollar_up": {"usd": 8},
                       "dollar_down": {"usd": -8}, "china_slowdown": {"china": -2.0, "oil": -10}, "fiscal_stress": {"fiscal": 0.75, "usd": -3},
                       "liquidity_expansion": {"liquidity": 10}, "liquidity_contraction": {"liquidity": -10}},
           "historical_links": sum(len(v) for v in hist.values())}
    write_json_atomic(docs / "transmission.json", json.loads(json.dumps(out, default=float)))
    return {"historical_links": out["historical_links"], "sectors_with_betas": len(out["sector_betas"])}


def propagate(L: dict, shocks: dict[str, float]) -> dict:
    """factor-proxy shocks (point, low, high) from macro shocks; mirrors the browser's computation (tested)."""
    out = {}
    for var, size in shocks.items():
        for f, l in (L.get(var) or {}).items():
            p, lo, hi = l["beta"] * size, l["range"][0] * size, l["range"][1] * size
            o = out.setdefault(f, [0.0, 0.0, 0.0])
            o[0] += p
            o[1] += min(lo, hi)
            o[2] += max(lo, hi)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Macro transmission maps (no network)")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs)))


if __name__ == "__main__":
    main()
