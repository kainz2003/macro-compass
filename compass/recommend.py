"""Industry recommendations and country x industry opportunities.

INDUSTRY RECOMMENDATION SCORE (0-100)
  composite  existing industry score, unchanged: cycle fit 40%, momentum 35%, trend 25%
  geo_macro  cross-sectional score of the mean exposure-weighted macro alignment of the industry's
             constituents (reported geographic revenue); used only when >= RECOMMEND["min_geo_industries"]
             industries have it, otherwise dropped and the weight re-normalised
  score      0.8 * composite + 0.2 * geo_macro

OPPORTUNITY SCORE (country c, industry i)
  country_macro  c's composite macro score
  local_fit      cross-sectional score of  tilt_c[sector_i] + 0.5 * inflation_beta_i * inflation_direction_c
                 (c's own cycle phase and inflation direction, i's sector and inflation sensitivity)
  theme_price    mean of i's momentum and trend scores (the industry ETF, a global/US price signal)
  proxy_price    momentum/trend score of the instrument actually held (country-industry ETF if one exists,
                 the industry ETF for the US, otherwise the country's broad ETF)
  score          0.35 / 0.30 / 0.20 / 0.15 weighted, re-normalised over available parts. For broad-ETF ideas
                 the industry-specific parts (local_fit, theme_price) are shrunk towards 50 by
                 m = min(1, sector weight / 30%), because only that slice of the ETF carries the theme.
  Regional ETFs (EUFN) are one regional idea: member economies' macro scores and local fits are averaged.
  Eligibility: US x industry ETF, a dedicated country-industry ETF, or the industry's sector >= 10% of the
  country ETF (materiality, Yahoo fund sector weights). Without sector-weight data, broad-ETF combos are
  ineligible rather than assumed material.
  Top-10 diversity: one entry per proxy ETF, <= 2 per country, <= 3 per industry.

CONVICTION (sizing input, separate from the score)
  strength    = clip((score - 50) / 30, 0, 1)
  agreement   = share of component signals pointing the same way as the score
  reliability = share of components with data x (for opportunities) country score coverage
  conviction  = strength * (0.5 + 0.5 * agreement) * (0.5 + 0.5 * reliability)
  level: high >= 0.45, medium >= 0.20, low > 0, none = 0
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .scoring import TD_1M, TD_6M, TD_12M, _nanmean, num, ret, to_score, trend, z

IND = {etf: {"name": n, "sector": s, "beta": b} for n, etf, s, b in config.INDUSTRIES}
CNAME = {**{c[0]: c[2] for c in config.COUNTRIES}, **{v["code"]: v["label"] for v in config.REGIONAL_ETFS.values()}}
CETF = {c[0]: c[3] for c in config.COUNTRIES}


def conviction(score, signals: list[bool | None], reliability: float) -> tuple[float, float, str]:
    sig = [s for s in signals if s is not None]
    if score is None or not sig:
        return 0.0, 0.0, "none"
    up = score >= 50
    agree = sum(1 for s in sig if s == up) / len(sig)
    strength = float(np.clip((score - 50) / config.RECOMMEND["conviction_scale"], 0, 1))
    c = strength * (0.5 + 0.5 * agree) * (0.5 + 0.5 * reliability)
    lvl = "high" if c >= config.RECOMMEND["high"] else "medium" if c >= config.RECOMMEND["medium"] else "low" if c > 0 else "none"
    return round(c, 4), round(agree, 3), lvl


def _wavg(parts: dict, weights: dict):
    avail = {k: v for k, v in parts.items() if v is not None and not pd.isna(v)}
    if not avail:
        return None
    wsum = sum(weights[k] for k in avail)
    return sum(weights[k] * v for k, v in avail.items()) / wsum


def _s(x):
    return None if x is None or (isinstance(x, float) and pd.isna(x)) else x


def _f(x):
    return None if x is None or pd.isna(x) else float(x)


def industry_components(idf: pd.DataFrame) -> pd.DataFrame:
    """Recompute the existing industry sub-scores (same formulas as scoring.score_industries)."""
    out = pd.DataFrame(index=idf.index)
    out["regime"] = to_score(z(idf.tilt))
    out["momentum"] = to_score(_nanmean([z(idf.mom_12_1) * 0.6, z(idf.mom_6m) * 0.4], [0.6, 0.4]))
    out["trend_s"] = to_score(z(idf.trend))
    return out


def industry_geo(stocks: list[dict] | None) -> dict:
    agg: dict = {}
    for s in stocks or []:
        g = s.get("geo") or {}
        if s.get("industry_etf") and g.get("status") == "ok" and g.get("alignment") is not None:
            agg.setdefault(s["industry_etf"], []).append((s["ticker"], g["alignment"], g.get("coverage") or 0))
    return {k: {"alignment": round(sum(a * c for _, a, c in v) / max(1e-9, sum(c for _, _, c in v)), 2),
                "n": len(v), "tickers": [t for t, _, _ in v]} for k, v in agg.items()}


def industry_recs(idf: pd.DataFrame, stocks: list[dict] | None = None, phase_coverage: float = 1.0,
                  infl_dir: int = 0, regime_label: str | None = None) -> list[dict]:
    comp = industry_components(idf)
    geo = industry_geo(stocks)
    geo_s = pd.Series({k: v["alignment"] for k, v in geo.items()}, dtype=float)
    use_geo = len(geo_s) >= config.RECOMMEND["min_geo_industries"]
    geo_score = to_score(z(geo_s)) if use_geo else pd.Series(dtype=float)
    W = config.RECOMMEND["industry_weights"]
    rows = []
    for etf, r in idf.iterrows():
        meta = IND.get(etf, {"name": etf, "sector": r.get("sector"), "beta": 0})
        reg, mom, trs = _f(comp.loc[etf, "regime"]), _f(comp.loc[etf, "momentum"]), _f(comp.loc[etf, "trend_s"])
        gs = _f(geo_score.get(etf)) if use_geo else None
        score = _wavg({"composite": _f(r.score), "geo_macro": gs}, W)
        m12, m6, tr = _f(r.mom_12_1), _f(r.mom_6m), _f(r.trend)
        signals = [None if reg is None else reg > 50, None if m12 is None else m12 > 0, None if m6 is None else m6 > 0,
                   None if tr is None else tr > 0, None if gs is None else gs > 50]
        avail = sum(x is not None for x in (reg, mom, trs, gs))
        rel = avail / 4 * phase_coverage
        conv, agree, lvl = conviction(score, signals, rel)
        sup, risk = [], []
        if reg is not None and reg >= 60:
            sup.append(f"Cycle fit {reg:.0f}: sector tilt {r.tilt:+.2f} under current regimes" + (f" ({regime_label})" if regime_label else ""))
        if mom is not None and mom >= 60:
            sup.append(f"Momentum {mom:.0f}: 12-1m {m12:+.0%}, 6m {m6:+.0%}" if m12 is not None and m6 is not None else f"Momentum {mom:.0f}")
        if trs is not None and trs >= 60 and tr is not None:
            sup.append(f"Trend {trs:.0f}: {tr:+.0%} vs 200-day average")
        if gs is not None and gs >= 60:
            sup.append(f"Constituents' revenue sits in stronger economies (macro {geo[etf]['alignment']:.1f}, {geo[etf]['n']} companies)")
        if reg is not None and reg <= 40:
            risk.append(f"Cycle fit only {reg:.0f}: sector out of favour in the current phase mix")
        if mom is not None and mom <= 40:
            risk.append(f"Weak momentum ({mom:.0f})")
        if tr is not None and tr < 0:
            risk.append(f"Price {tr:.0%} below its 200-day average")
        if gs is not None and gs <= 40:
            risk.append("Constituents' revenue concentrated in weaker economies")
        if meta["beta"] < 0 and infl_dir >= 0:
            risk.append("Long-duration: vulnerable if inflation re-accelerates")
        if meta["beta"] > 0 and infl_dir < 0:
            risk.append("Inflation-linked: loses support while inflation is falling")
        if agree < 0.6:
            risk.append(f"Signals disagree ({agree:.0%} agreement)")
        if gs is None:
            risk.append("No geographic revenue data for constituents (component dropped)")
        rows.append({"etf": etf, "name": meta["name"], "sector": meta["sector"], "score": num(score),
                     "components": {"composite": num(_f(r.score)), "regime": num(reg), "momentum": num(mom), "trend": num(trs),
                                    "geo_macro": num(gs)},
                     "inputs": {"tilt": num(_f(r.tilt)), "mom_12_1": num(m12), "mom_6m": num(m6), "trend": num(tr),
                                "inflation_beta": meta["beta"], "geo": geo.get(etf)},
                     "conviction": conv, "agreement": agree, "reliability": round(rel, 3), "level": lvl,
                     "supports": sup, "risks": risk})
    rows.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0), x["etf"]))
    for i, x in enumerate(rows):
        x["rank"] = i + 1
    return rows


def _price_stats(px: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    have = [t for t in dict.fromkeys(tickers) if t in px.columns and px[t].notna().any()]
    if not have:
        return pd.DataFrame(columns=["m12", "m6", "tr"])
    p = px[have]
    return pd.DataFrame({"m12": ret(p, TD_12M, TD_1M), "m6": ret(p, TD_6M), "tr": trend(p)})


def opportunities(cdf: pd.DataFrame, idf: pd.DataFrame, px: pd.DataFrame, irecs: list[dict],
                  stocks: list[dict] | None = None, sector_weights: dict | None = None) -> list[dict]:
    """All country x industry combinations, scored; returns them ranked with the diversified top 10 flagged."""
    W = config.RECOMMEND["opportunity_weights"]
    irec = {r["etf"]: r for r in irecs}
    combos = []
    for iso, c in cdf.iterrows():
        tilts = c.get("tilts") or {}
        idir = int(c.get("infl_dir") or 0)
        for etf, meta in IND.items():
            if etf not in idf.index:
                continue
            spec = config.OPPORTUNITY_ETFS.get((iso, etf))
            proxy, ptype = (spec, "country-industry ETF") if spec else ((etf, "industry ETF") if iso == "USA"
                                                                       else (CETF[iso], "broad country ETF"))
            mat = (sector_weights or {}).get(CETF[iso], {}).get(meta["sector"]) if ptype == "broad country ETF" else None
            if ptype == "broad country ETF" and (mat is None or mat < config.RECOMMEND["min_materiality"]):
                continue
            combos.append({"iso3": iso, "etf": etf, "proxy": proxy, "proxy_type": ptype, "materiality": mat,
                           "fit_raw": tilts.get(meta["sector"], 0) + 0.5 * meta["beta"] * idir,
                           "country_macro": _f(c.get("score")), "coverage": _f(c.get("coverage")) or 0,
                           "phase": c.get("phase"), "quadrant": c.get("quadrant")})
    # regional ETFs: one idea per (region, industry), member economies equal-weighted
    for retf, reg in config.REGIONAL_ETFS.items():
        mem = [m for m in reg["members"] if m in cdf.index]
        if not mem:
            continue
        for etf in reg["industries"]:
            if etf not in idf.index:
                continue
            meta = IND[etf]
            fits = [(cdf.loc[m, "tilts"] or {}).get(meta["sector"], 0) + 0.5 * meta["beta"] * int(cdf.loc[m, "infl_dir"] or 0) for m in mem]
            scores = [_f(cdf.loc[m, "score"]) for m in mem if _f(cdf.loc[m, "score"]) is not None]
            phases = [cdf.loc[m, "phase"] for m in mem if cdf.loc[m, "phase"]]
            combos.append({"iso3": reg["code"], "etf": etf, "proxy": retf, "proxy_type": "regional industry ETF", "materiality": None,
                           "fit_raw": float(np.mean(fits)), "country_macro": float(np.mean(scores)) if scores else None,
                           "coverage": float(np.mean([_f(cdf.loc[m, "coverage"]) or 0 for m in mem])),
                           "phase": max(set(phases), key=phases.count) if phases else None, "quadrant": None})
    if not combos:
        return []
    df = pd.DataFrame(combos)
    df["local_fit"] = to_score(z(df.fit_raw))
    ps = _price_stats(px, df.proxy.unique().tolist())
    pscore = to_score(_nanmean([z(ps.m12) * 0.4, z(ps.m6) * 0.3, z(ps.tr) * 0.3], [0.4, 0.3, 0.3])) if len(ps) else pd.Series(dtype=float)
    # revenue evidence: constituents of industry i reporting country c as a segment
    ev: dict = {}
    for s in stocks or []:
        g = s.get("geo") or {}
        if s.get("industry_etf") and g.get("status") == "ok":
            for r in g.get("regions", []):
                if r.get("mapping") == "country" and r.get("countries"):
                    ev.setdefault((r["countries"][0], s["industry_etf"]), []).append((s["ticker"], r["share"]))
    out = []
    for _, r in df.iterrows():
        ir = irec.get(r.etf, {})
        comp = ir.get("components", {})
        theme = _wavg({"m": comp.get("momentum"), "t": comp.get("trend")}, {"m": 0.5, "t": 0.5})
        pp = _f(pscore.get(r.proxy)) if len(pscore) else None
        m = 1.0 if r.proxy_type != "broad country ETF" else min(1.0, (r.materiality or 0) / config.RECOMMEND["full_materiality"])
        shrink = lambda v: None if v is None else 50 + m * (v - 50)  # noqa: E731
        parts = {"country_macro": r.country_macro, "local_fit": shrink(_f(r.local_fit)), "theme_price": shrink(theme), "proxy_price": pp}
        score = _wavg(parts, W)
        e = ev.get((r.iso3, r.etf))
        share = round(float(np.mean([x[1] for x in e])), 4) if e else None
        sig = [None if parts["country_macro"] is None else parts["country_macro"] > 50, parts["local_fit"] > 50,
               None if theme is None else theme > 50, None if pp is None else pp > 50, None if share is None else share >= 0.10]
        rel = sum(v is not None for v in parts.values()) / 4 * r.coverage
        conv, agree, lvl = conviction(score, sig, rel)
        out.append({"id": f"{r.iso3}:{r.etf}", "iso3": r.iso3, "country": CNAME[r.iso3], "etf": r.etf, "industry": IND[r.etf]["name"],
                    "sector": IND[r.etf]["sector"], "label": f"{CNAME[r.iso3]} {IND[r.etf]['name'].lower()}", "proxy": r.proxy,
                    "proxy_type": r.proxy_type, "score": num(score), "components": {k: num(v) for k, v in parts.items()},
                    "inputs": {"fit_raw": num(r.fit_raw), "phase": _s(r.phase), "quadrant": _s(r.quadrant),
                               "materiality": num(_f(r.materiality)), "materiality_factor": round(m, 3),
                               "proxy_m12": num(_f(ps.m12.get(r.proxy))) if len(ps) else None,
                               "proxy_trend": num(_f(ps.tr.get(r.proxy))) if len(ps) else None,
                               "revenue_evidence": {"mean_share": share, "companies": [x[0] for x in e]} if e else None},
                    "conviction": conv, "agreement": agree, "reliability": round(rel, 3), "level": lvl})
    out.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0), x["id"]))
    used_proxy, per_c, per_i, top = set(), {}, {}, 0
    for i, o in enumerate(out):
        o["rank"] = i + 1
        ok = (o["proxy"] not in used_proxy and per_c.get(o["iso3"], 0) < config.RECOMMEND["max_per_country"]
              and per_i.get(o["etf"], 0) < config.RECOMMEND["max_per_industry"] and top < 10 and o["score"] is not None)
        o["top10"] = ok
        if ok:
            top += 1
            used_proxy.add(o["proxy"])
            per_c[o["iso3"]] = per_c.get(o["iso3"], 0) + 1
            per_i[o["etf"]] = per_i.get(o["etf"], 0) + 1
            o["why"] = _why_opp(o)
            o["risks"] = _risks_opp(o)
    return out


def _why_opp(o: dict) -> list[str]:
    c, i = o["components"], o["inputs"]
    w = []
    if c["country_macro"] is not None:
        w.append(f"{o['country']} macro score {c['country_macro']:.0f}" + (" (average of member economies)" if o["proxy_type"] == "regional industry ETF" else "") + f" ({i['phase'] or 'phase n/a'}"
                 + (f", {i['quadrant']}" if i["quadrant"] else "") + ")")
    w.append(f"{o['industry']} fits {o['country']}'s own cycle: local fit {c['local_fit']:.0f} "
             f"(sector tilt plus inflation sensitivity {i['fit_raw']:+.2f})")
    if c["theme_price"] is not None:
        w.append(f"Global {o['industry'].lower()} price signal {c['theme_price']:.0f}")
    if i.get("materiality") is not None:
        w.append(f"{config.SECTOR_NAME[o['sector']]} is {i['materiality']:.0%} of {o['proxy']}, so the theme is material in that market")
    if c["proxy_price"] is not None:
        w.append(f"Proxy {o['proxy']} momentum/trend score {c['proxy_price']:.0f}"
                 + (f" (12-1m {i['proxy_m12']:+.0%})" if i.get("proxy_m12") is not None else ""))
    ev = i.get("revenue_evidence")
    if ev:
        w.append(f"{len(ev['companies'])} constituent(s) report {ev['mean_share']:.0%} average revenue from {o['country']}")
    return w


def _risks_opp(o: dict) -> list[str]:
    c = o["components"]
    r = [f"{k.replace('_', ' ')} weak ({v:.0f})" for k, v in c.items() if v is not None and v < 45]
    if o["proxy_type"] == "broad country ETF":
        r.append(f"No {o['country']} {o['industry'].lower()} ETF: {o['proxy']} is broad-market "
                 f"({o['inputs'].get('materiality') or 0:.0%} {config.SECTOR_NAME[o['sector']].lower()}), so industry exposure is not isolated")
    if o["agreement"] < 0.6:
        r.append(f"Signals disagree ({o['agreement']:.0%} agreement)")
    if any(v is None for v in c.values()):
        r.append("Missing components: " + ", ".join(k for k, v in c.items() if v is None))
    return r
