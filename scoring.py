"""Scoring: regimes, cycle phases, country / sector / industry / stock composites.

Every composite is a weighted mean of cross-sectional z-scores mapped to 0-100
(50 = average of the set, each 10 points ~ half a standard deviation). Missing
factors are dropped and the remaining weights re-normalised, and the coverage
of each score is reported so a thin score is visible as thin.
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

from . import config

TD_6M, TD_12M, TD_1M = 126, 252, 21


# ------------------------------------------------------------------ helpers
def z(s: pd.Series, clip: float = 2.5) -> pd.Series:
    s = pd.to_numeric(s, errors="coerce")
    if s.notna().sum() < 3 or s.std(ddof=0) == 0:
        return s * 0.0
    return ((s - s.mean()) / s.std(ddof=0)).clip(-clip, clip)


def z_within(df: pd.DataFrame, col: str, group: str) -> pd.Series:
    return df.groupby(group, group_keys=False)[col].apply(z)


def to_score(zs: pd.Series) -> pd.Series:
    return (50 + 20 * zs).clip(0, 100)


def combine(parts: dict[str, pd.Series], weights: dict[str, float]) -> tuple[pd.Series, pd.Series]:
    """Weighted mean of z-series, ignoring NaNs per row. Returns (score 0-100, coverage 0-1)."""
    df = pd.DataFrame(parts)
    w = pd.Series(weights)[df.columns]
    mask = df.notna()
    wsum = mask.mul(w, axis=1).sum(axis=1)
    comp = df.fillna(0).mul(w, axis=1).sum(axis=1) / wsum.replace(0, np.nan)
    return to_score(comp), wsum / w.sum()


def ret(px: pd.DataFrame, lag: int, skip: int = 0) -> pd.Series:
    if len(px) <= lag:
        return pd.Series(np.nan, index=px.columns)
    end = px.ffill().iloc[-1 - skip]
    start = px.ffill().iloc[-1 - lag]
    return end / start - 1


def trend(px: pd.DataFrame, n: int = 200) -> pd.Series:
    if len(px) < n:
        return pd.Series(np.nan, index=px.columns)
    p = px.ffill()
    return p.iloc[-1] / p.iloc[-n:].mean() - 1


def num(x):
    """JSON-safe float rounding."""
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, 4)


# ------------------------------------------------------------------ regimes
def phase_from_cli(level: float | None, chg3: float | None) -> str | None:
    if level is None or chg3 is None or pd.isna(level) or pd.isna(chg3):
        return None
    if level < 100:
        return "Recovery" if chg3 > 0 else "Contraction"
    return "Expansion" if chg3 > 0 else "Slowdown"


def phase_from_gdp(gap: float | None, accel: float | None) -> str | None:
    """Fallback when there is no CLI: growth vs own trend (gap) and next-year acceleration."""
    if gap is None or accel is None or pd.isna(gap) or pd.isna(accel):
        return None
    if gap < 0:
        return "Recovery" if accel > 0 else "Contraction"
    return "Expansion" if accel > 0 else "Slowdown"


def infl_direction(delta: float | None, band: float = 0.15) -> int:
    if delta is None or pd.isna(delta):
        return 0
    return 1 if delta > band else (-1 if delta < -band else 0)


def quadrant(growth_up: bool | None, infl_dir: int) -> str | None:
    if growth_up is None:
        return None
    if growth_up:
        return "Reflation" if infl_dir > 0 else "Goldilocks"
    return "Stagflation" if infl_dir > 0 else "Disinflationary slowdown"


def sector_tilts(phase: str | None, infl_dir: int) -> dict[str, float]:
    base = config.PHASE_TILTS.get(phase or "", {})
    return {c: base.get(c, 0) + config.INFLATION_TILT[c] * infl_dir for c, _, _ in config.SECTORS}


# ------------------------------------------------------------------ US macro panel (FRED)
def us_macro(fred: dict[str, pd.Series]) -> tuple[list[dict], dict]:
    rows, ctx = [], {}

    def add(id_, label, value, unit, signal, note, spark=None):
        rows.append({"id": id_, "label": label, "value": num(value), "unit": unit,
                     "signal": signal, "note": note, "spark": spark or []})

    def spark(s: pd.Series, n=24):
        s = s.resample("ME").last().dropna().iloc[-n:]
        return [num(v) for v in s.values]

    if "CPILFESL" in fred:
        c = fred["CPILFESL"].resample("ME").last().dropna()
        ann3 = ((c.iloc[-1] / c.iloc[-4]) ** 4 - 1) * 100
        yoy = (c.iloc[-1] / c.iloc[-13] - 1) * 100
        prior_ann3 = ((c.iloc[-4] / c.iloc[-7]) ** 4 - 1) * 100
        ctx["us_infl_delta"] = ann3 - prior_ann3
        sig = 1 if ann3 < 2.5 else (-1 if ann3 > 3.5 else 0)
        add("core_cpi", "Core CPI, 3m annualised", ann3, "%", sig,
            f"YoY {yoy:.1f}%; prior 3m {prior_ann3:.1f}%", spark((c.pct_change(12) * 100).dropna()))
    if "CPIAUCSL" in fred:
        c = fred["CPIAUCSL"].resample("ME").last().dropna()
        yoy = (c.pct_change(12) * 100).dropna()
        add("cpi", "Headline CPI, YoY", yoy.iloc[-1], "%",
            1 if yoy.iloc[-1] < 2.5 else (-1 if yoy.iloc[-1] > 3.5 else 0), "Fed target 2%", spark(yoy))
    if "UNRATE" in fred:
        u = fred["UNRATE"].resample("ME").last().dropna()
        sahm = u.rolling(3).mean().iloc[-1] - u.iloc[-13:-1].min()
        ctx["us_sahm"] = sahm
        add("unrate", "Unemployment rate", u.iloc[-1], "%",
            -1 if sahm >= 0.5 else (0 if sahm >= 0.3 else 1),
            f"Sahm gap {sahm:+.2f}pp (≥0.50 = recession signal)", spark(u))
    if "PAYEMS" in fred:
        p = fred["PAYEMS"].resample("ME").last().dropna().diff()
        avg3 = p.iloc[-3:].mean()
        add("payrolls", "Payrolls, 3m avg change", avg3, "k",
            1 if avg3 > 150 else (-1 if avg3 < 50 else 0), "Breakeven roughly 50-100k/month",
            spark(p.rolling(3).mean().dropna()))
    if "INDPRO" in fred:
        ip = fred["INDPRO"].resample("ME").last().dropna()
        yoy = (ip.pct_change(12) * 100).dropna()
        ctx["us_ip_accel"] = yoy.iloc[-1] - yoy.iloc[-4]
        add("indpro", "Industrial production, YoY", yoy.iloc[-1], "%",
            1 if yoy.iloc[-1] > 1 else (-1 if yoy.iloc[-1] < -1 else 0),
            f"3m change in YoY {ctx['us_ip_accel']:+.1f}pp", spark(yoy))
    if "ICSA" in fred:
        cl = fred["ICSA"].dropna()
        avg4, avg26 = cl.iloc[-4:].mean(), cl.iloc[-30:-26].mean() if len(cl) > 30 else np.nan
        chg = avg4 / avg26 - 1 if avg26 else np.nan
        add("claims", "Initial claims, 4wk avg", avg4 / 1000, "k",
            -1 if chg > 0.15 else (1 if chg < 0 else 0), f"{chg*100:+.0f}% vs 6 months ago", spark(cl / 1000))
    if "T10Y2Y" in fred:
        t = fred["T10Y2Y"].dropna()
        add("curve", "10y-2y Treasury spread", t.iloc[-1], "pp",
            -1 if t.iloc[-1] < 0 else (1 if t.iloc[-1] > 0.5 else 0),
            "Inverted = late cycle; re-steepening from inversion often precedes recession", spark(t))
    if "BAMLH0A0HYM2" in fred:
        h = fred["BAMLH0A0HYM2"].dropna()
        chg = h.iloc[-1] - h.iloc[-64] if len(h) > 64 else np.nan
        ctx["us_hy_chg"] = chg
        add("hy", "High-yield spread (OAS)", h.iloc[-1], "pp",
            1 if h.iloc[-1] < 3.5 else (-1 if h.iloc[-1] > 5 else 0), f"3m change {chg:+.2f}pp", spark(h))
    if "DFII10" in fred:
        r = fred["DFII10"].dropna()
        add("real10", "10y real yield", r.iloc[-1], "%",
            -1 if r.iloc[-1] > 2 else (1 if r.iloc[-1] < 1 else 0),
            "Above ~2% weighs on long-duration equities and gold", spark(r))
    if "DTWEXBGS" in fred:
        d = fred["DTWEXBGS"].dropna()
        chg = (d.iloc[-1] / d.iloc[-127] - 1) * 100 if len(d) > 127 else np.nan
        ctx["usd_6m"] = chg
        add("usd", "Broad dollar, 6m change", chg, "%", -1 if chg > 4 else (1 if chg < -2 else 0),
            "Weaker dollar favours EM and commodities", spark(d))
    if "DCOILWTICO" in fred:
        o = fred["DCOILWTICO"].dropna()
        chg = (o.iloc[-1] / o.iloc[-127] - 1) * 100 if len(o) > 127 else np.nan
        ctx["oil_6m"] = chg
        add("oil", "WTI crude", o.iloc[-1], "$", 0, f"6m change {chg:+.0f}%", spark(o))
    return rows, ctx


# ------------------------------------------------------------------ countries
def score_countries(imf: dict, cli: dict[str, pd.Series], px: pd.DataFrame,
                    us_ctx: dict, year: int | None = None) -> tuple[pd.DataFrame, dict]:
    year = year or date.today().year
    nxt = year + 1
    g = imf.get("NGDP_RPCH", {})
    p = imf.get("PCPIPCH", {})
    u = imf.get("LUR", {})

    rows = []
    for iso, iso_num, name, etf, _ in config.COUNTRIES:
        r = {"iso3": iso, "iso_num": iso_num, "name": name, "etf": etf}
        gs, ps, us = g.get(iso, {}), p.get(iso, {}), u.get(iso, {})
        r["gdp_cur"], r["gdp_next"] = gs.get(year), gs.get(nxt)
        hist = [v for y, v in gs.items() if year - 12 <= y <= year - 1 and y not in (2020, 2021)]
        r["gdp_trend"] = float(np.median(hist)) if len(hist) >= 5 else None
        r["cpi_cur"], r["cpi_next"] = ps.get(year), ps.get(nxt)
        r["unemp_cur"], r["unemp_next"] = us.get(year), us.get(nxt)
        s = cli.get(iso)
        if s is not None and len(s) >= 4:
            r["cli"], r["cli_3m"], r["cli_asof"] = float(s.iloc[-1]), float(s.iloc[-1] - s.iloc[-4]), str(s.index[-1])
            r["cli_hist"] = [num(v) for v in s.iloc[-24:].values]
        if etf in px:
            col = px[[etf]]
            r["etf_6m"], r["etf_12_1"] = ret(col, TD_6M)[etf], ret(col, TD_12M, TD_1M)[etf]
            r["etf_trend"] = trend(col)[etf]
        rows.append(r)
    df = pd.DataFrame(rows).set_index("iso3")
    for c in ["gdp_cur", "gdp_next", "gdp_trend", "cpi_cur", "cpi_next", "unemp_cur", "unemp_next",
              "cli", "cli_3m", "etf_6m", "etf_12_1", "etf_trend"]:
        if c not in df:
            df[c] = np.nan
        df[c] = pd.to_numeric(df[c], errors="coerce")

    tgt = pd.Series(config.INFLATION_TARGET)
    df["gdp_gap"] = df.gdp_next - df.gdp_trend
    df["gdp_accel"] = df.gdp_next - df.gdp_cur
    df["cpi_dev"] = (df.cpi_next - tgt).abs()
    df["cpi_delta"] = df.cpi_next - df.cpi_cur

    parts = {
        "growth": _nanmean([z(df.gdp_next) * 0.4, z(df.gdp_gap) * 0.35, z(df.gdp_accel) * 0.25], [0.4, 0.35, 0.25]),
        "inflation": _nanmean([-z(df.cpi_dev) * 0.6, -z(df.cpi_delta) * 0.4], [0.6, 0.4]),
        "labor": -z(df.unemp_next - df.unemp_cur),
        "lead": _nanmean([z(df.cli - 100) * 0.5, z(df.cli_3m) * 0.5], [0.5, 0.5]),
        "market": _nanmean([z(df.etf_12_1) * 0.5, z(df.etf_6m) * 0.3, z(df.etf_trend) * 0.2], [0.5, 0.3, 0.2]),
    }
    df["score"], df["coverage"] = combine(parts, config.COUNTRY_WEIGHTS)
    for k, v in parts.items():
        df[f"s_{k}"] = to_score(v)

    phases, quads, infl_dirs, tilts = [], [], [], []
    for iso, r in df.iterrows():
        ph = phase_from_cli(r.cli, r.cli_3m) or phase_from_gdp(r.gdp_gap, r.gdp_accel)
        delta = us_ctx.get("us_infl_delta") if iso == "USA" and "us_infl_delta" in us_ctx else r.cpi_delta
        idir = infl_direction(delta)
        gup = (r.cli_3m > 0) if pd.notna(r.cli_3m) else ((r.gdp_accel > 0) if pd.notna(r.gdp_accel) else None)
        phases.append(ph)
        quads.append(quadrant(gup, idir))
        infl_dirs.append(idir)
        tilts.append(sector_tilts(ph, idir))
    df["phase"], df["quadrant"], df["infl_dir"], df["tilts"] = phases, quads, infl_dirs, tilts
    df["rank"] = df.score.rank(ascending=False, method="first")

    # Global tilt: US carries 60% (sector ETFs and most of the universe are US-listed), rest 40%.
    us_t = df.loc["USA", "tilts"] if "USA" in df.index else {}
    others = [t for i, t in df.tilts.items() if i != "USA" and t]
    glob = {}
    for c, _, _ in config.SECTORS:
        o = np.mean([t[c] for t in others]) if others else 0
        glob[c] = 0.6 * us_t.get(c, 0) + 0.4 * o
    us_row = df.loc["USA"] if "USA" in df.index else None
    regime = {
        "us_phase": us_row.phase if us_row is not None else None,
        "us_quadrant": us_row.quadrant if us_row is not None else None,
        "us_infl_dir": int(us_row.infl_dir) if us_row is not None else 0,
        "global_tilts": glob,
        "global_infl_dir": int(np.sign(round(0.6 * (us_row.infl_dir if us_row is not None else 0)
                                             + 0.4 * df.infl_dir.drop("USA", errors="ignore").mean(), 2))),
        "phase_counts": df.phase.value_counts().to_dict(),
    }
    return df, regime


def _nanmean(series: list[pd.Series], weights: list[float]) -> pd.Series:
    """Weighted mean of already-weighted z parts, re-normalising when some are NaN."""
    num_ = sum(s.fillna(0) for s in series)
    den = sum(s.notna().astype(float) * w for s, w in zip(series, weights))
    return num_ / den.replace(0, np.nan)


# ------------------------------------------------------------------ sectors & industries
def score_sectors(px: pd.DataFrame, glob_tilts: dict) -> pd.DataFrame:
    rows = [{"code": c, "name": n, "etf": e, "tilt": glob_tilts.get(c, 0)} for c, n, e in config.SECTORS]
    df = pd.DataFrame(rows).set_index("code")
    etfs = [e for e in df.etf if e in px]
    bench = px["SPY"] if "SPY" in px else None
    m6, m12, tr = ret(px[etfs], TD_6M), ret(px[etfs], TD_12M, TD_1M), trend(px[etfs])
    df["mom_6m"], df["mom_12_1"], df["trend"] = df.etf.map(m6), df.etf.map(m12), df.etf.map(tr)
    if bench is not None:
        b6 = ret(px[["SPY"]], TD_6M)["SPY"]
        df["rel_6m"] = df.mom_6m - b6
    parts = {"regime": z(df.tilt), "momentum": _nanmean([z(df.mom_12_1) * 0.6, z(df.mom_6m) * 0.4], [0.6, 0.4]),
             "trend": z(df.trend)}
    df["score"], df["coverage"] = combine(parts, config.SECTOR_WEIGHTS)
    for k, v in parts.items():
        df[f"s_{k}"] = to_score(v)
    df["rank"] = df.score.rank(ascending=False, method="first")
    return df.sort_values("score", ascending=False)


def score_industries(px: pd.DataFrame, glob_tilts: dict, infl_dir: int) -> pd.DataFrame:
    rows = [{"name": n, "etf": e, "sector": s, "tilt": glob_tilts.get(s, 0) + 0.5 * b * infl_dir}
            for n, e, s, b in config.INDUSTRIES]
    df = pd.DataFrame(rows).set_index("etf")
    have = [e for e in df.index if e in px]
    df["mom_6m"], df["mom_12_1"], df["trend"] = ret(px[have], TD_6M), ret(px[have], TD_12M, TD_1M), trend(px[have])
    parts = {"regime": z(df.tilt), "momentum": _nanmean([z(df.mom_12_1) * 0.6, z(df.mom_6m) * 0.4], [0.6, 0.4]),
             "trend": z(df.trend)}
    df["score"], df["coverage"] = combine(parts, config.INDUSTRY_WEIGHTS)
    df["rank"] = df.score.rank(ascending=False, method="first")
    return df.sort_values("score", ascending=False)


# ------------------------------------------------------------------ stocks
def score_stocks(px: pd.DataFrame, fund: dict[str, dict], glob_tilts: dict) -> pd.DataFrame:
    rows = []
    for sec, ticks in config.UNIVERSE.items():
        for t in ticks:
            f = fund.get(t, {})
            code = config.YF_SECTOR.get(f.get("sector") or "", sec)
            price = f.get("currentPrice")
            if price is None and t in px:
                price = px[t].dropna().iloc[-1] if px[t].notna().any() else None
            tgt = f.get("targetMeanPrice")
            fpe = f.get("forwardPE")
            rows.append({
                "ticker": t, "name": f.get("shortName") or t, "sector": code,
                "country": f.get("country"), "mcap": f.get("marketCap"),
                "fpe": fpe if (fpe is not None and 0 < fpe < 200) else None,
                "fpe_neg": fpe is not None and fpe <= 0,
                "roe": f.get("returnOnEquity"), "op_margin": f.get("operatingMargins"),
                "de": f.get("debtToEquity"),
                "upside": (tgt / price - 1) if (tgt and price) else None,
                "rec": f.get("recommendationMean"), "n_analysts": f.get("numberOfAnalystOpinions"),
                "tilt": glob_tilts.get(code, 0),
            })
    df = pd.DataFrame(rows).set_index("ticker")
    df = df[~df.index.duplicated()]
    have = [t for t in df.index if t in px]
    df["mom_12_1"] = ret(px[have], TD_12M, TD_1M)
    df["mom_6m"] = ret(px[have], TD_6M)
    for c in ["roe", "op_margin", "de", "fpe", "upside", "rec", "mcap"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["roe_c"] = df.roe.clip(-0.5, 1.0)
    df["de_c"] = df.de.clip(0, 400)
    df["ey"] = 1 / df.fpe                      # earnings yield: higher = cheaper
    df.loc[df.fpe_neg, "ey"] = df.ey.min()     # loss-makers rank cheapest-last

    q = _nanmean([z_within(df, "roe_c", "sector") * 0.4, z_within(df, "op_margin", "sector") * 0.4,
                  -z_within(df, "de_c", "sector") * 0.2], [0.4, 0.4, 0.2])
    parts = {
        "regime": z(df.tilt),
        "momentum": _nanmean([z(df.mom_12_1) * 0.7, z(df.mom_6m) * 0.3], [0.7, 0.3]),
        "quality": q,
        "value": z_within(df, "ey", "sector"),
        "analyst": _nanmean([z(df.upside.clip(-0.5, 1.0)) * 0.6, -z(df.rec) * 0.4], [0.6, 0.4]),
    }
    df["score"], df["coverage"] = combine(parts, config.STOCK_WEIGHTS)
    for k, v in parts.items():
        df[f"s_{k}"] = to_score(v)
    df = df[df.mom_12_1.notna() | df.fpe.notna()]   # need at least price or fundamentals
    df["why"] = [_why(r) for _, r in df.iterrows()]
    df["rank"] = df.score.rank(ascending=False, method="first")
    return df.sort_values("score", ascending=False)


LABELS = {"regime": "sector tailwind", "momentum": "price momentum", "quality": "quality vs sector",
          "value": "cheap vs sector", "analyst": "analyst upside"}


def _why(r) -> str:
    subs = {k: r.get(f"s_{k}") for k in LABELS}
    subs = {k: v for k, v in subs.items() if v is not None and not pd.isna(v)}
    if not subs:
        return ""
    top = sorted(subs, key=subs.get, reverse=True)
    bits = []
    for k in top[:2]:
        if subs[k] < 55:
            continue
        if k == "momentum" and pd.notna(r.mom_12_1):
            bits.append(f"12-1m return {r.mom_12_1*100:+.0f}%")
        elif k == "value" and pd.notna(r.fpe):
            bits.append(f"fwd P/E {r.fpe:.0f}x, cheap vs sector")
        elif k == "analyst" and pd.notna(r.upside):
            bits.append(f"{r.upside*100:+.0f}% to consensus target")
        elif k == "quality" and pd.notna(r.roe):
            bits.append(f"ROE {r.roe*100:.0f}%")
        else:
            bits.append(LABELS[k])
    weak = top[-1]
    if subs[weak] < 40:
        bits.append(f"weak on {LABELS[weak]}")
    return " · ".join(bits)
