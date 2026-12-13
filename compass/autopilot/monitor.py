"""Market monitor: what moved, relative to each instrument's own volatility (docs/autopilot/monitor.json).

Thresholds are volatility-scaled, not fixed percentages: a move is flagged when |1-day log return| exceeds
`z_move` (2.5) times its 63-day daily standard deviation; volume when above 2x its 20-day average; realised volatility
when its 21-day level is in the top decile of the past year; correlations when the 63-day correlation moved more than
0.4 from the 252-day level; breadth from the share of equity ETFs above their 50-day average. Every row carries its
date, provider and price type (end-of-day bars or delayed intraday quotes; never real-time).
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np

from ..history import clean, read_json, write_json_atomic
from . import config as C
from .data import SOURCE

PAIRS = [("SPY", "IEF", "equities vs Treasuries"), ("SPY", "GLD", "equities vs gold"), ("SPY", "UUP", "equities vs the US dollar"), ("SPY", "HYG", "equities vs high yield")]
Z_MOVE, VOL_X = 2.5, 2.0


def _lr(c):
    return np.diff(np.log(np.array(c, float)))


def build(docs: Path, pb, D: str, now: datetime, cfg: dict, write_to: Path | None = None) -> dict:
    syms = [s for s in C.symbols(cfg) if pb.has(s)]
    rows, flags = [], []
    for s in syms:
        cl = [x for _, x in pb.closes(s)]
        if len(cl) < 70 or pb.last_date(s) != D:
            continue
        r = _lr(cl)
        sd = float(r[-64:-1].std(ddof=1)) or 1e-9
        z = float(r[-1] / sd)
        bars = pb.bars[s]
        vols = [b[6] for b in bars[-21:-1] if b[6]]
        vr = bars[-1][6] / (sum(vols) / len(vols)) if vols and bars[-1][6] else None
        rv21 = float(r[-21:].std(ddof=1) * math.sqrt(252))
        hist = [float(r[i - 21:i].std(ddof=1) * math.sqrt(252)) for i in range(max(21, len(r) - 252), len(r) + 1)]
        rv_pct = float(np.mean([h <= rv21 for h in hist])) if hist else None
        row = {"symbol": s, "class": C.UNIVERSE.get(s, ("benchmark",))[0], "close": cl[-1], "prev_close": cl[-2], "date": D,
               "change_1d": cl[-1] / cl[-2] - 1, "change_1w": cl[-1] / cl[-6] - 1, "change_1m": cl[-1] / cl[-22] - 1, "z_1d": z,
               "volume_ratio": vr, "realised_vol_21d": rv21, "rv_percentile_1y": rv_pct, "price_type": "end-of-day close", "provider": "Yahoo Finance"}
        rows.append(row)
        if abs(z) >= Z_MOVE:
            flags.append({"kind": "move", "symbol": s, "text": f"{s} {row['change_1d']:+.1%} ({z:+.1f}σ vs its 3-month volatility)", "severity": abs(z)})
        if vr and vr >= VOL_X:
            flags.append({"kind": "volume", "symbol": s, "text": f"{s} volume {vr:.1f}x its 20-day average", "severity": vr})
        if rv_pct is not None and rv_pct >= 0.9 and rv21 > 0:
            flags.append({"kind": "volatility", "symbol": s, "text": f"{s} 21-day realised volatility {rv21:.0%} (top decile of the past year)", "severity": 2 + rv_pct})
    # correlations
    corr = []
    for a, b, lab in PAIRS:
        if not (pb.has(a) and pb.has(b)):
            continue
        ca, cb = dict(pb.closes(a, 260)), dict(pb.closes(b, 260))
        ds = sorted(set(ca) & set(cb))
        if len(ds) < 120:
            continue
        ra, rb = _lr([ca[d] for d in ds]), _lr([cb[d] for d in ds])
        c63, c252 = float(np.corrcoef(ra[-63:], rb[-63:])[0, 1]), float(np.corrcoef(ra, rb)[0, 1])
        corr.append({"pair": f"{a}/{b}", "label": lab, "corr_63d": c63, "corr_252d": c252})
        if abs(c63 - c252) >= 0.4:
            flags.append({"kind": "correlation", "symbol": f"{a}/{b}", "text": f"{lab}: 3-month correlation {c63:+.2f} vs 1-year {c252:+.2f}", "severity": 3})
    # breadth and rotation
    eq = [s for s in C.UNIVERSE if C.UNIVERSE[s][0] == "equity" and pb.has(s) and len(pb.closes(s)) >= 56]
    def above(k):
        n = 0
        for s in eq:
            c = [x for _, x in pb.closes(s)][: len(pb.closes(s)) - k]
            n += c[-1] > sum(c[-50:]) / 50
        return n / len(eq) if eq else None
    breadth, breadth_5 = above(0), above(5)
    if breadth is not None and breadth_5 is not None and breadth - breadth_5 <= -0.25:
        flags.append({"kind": "breadth", "symbol": "equities", "text": f"breadth deteriorated: {breadth:.0%} of equity ETFs above their 50-day average (was {breadth_5:.0%} a week ago)", "severity": 3})
    sectors = sorted([r for r in rows if C.UNIVERSE.get(r["symbol"], (None, None, None, None))[3]], key=lambda r: -r["change_1w"])
    rotation = {"leaders": [(r["symbol"], r["change_1w"]) for r in sectors[:3]], "laggards": [(r["symbol"], r["change_1w"]) for r in sectors[-3:]]}
    # rates, credit, volatility from the quote file (delayed) and the point-in-time store
    q = (read_json(Path(docs) / "market/quotes.json", None) or {}).get("quotes") or {}
    macro = {}
    for k, lab in (("^TNX", "US 10-year yield"), ("^IRX", "US 3-month bill"), ("^VIX", "VIX"), ("CL=F", "WTI crude"), ("GC=F", "Gold futures")):
        if q.get(k):
            macro[lab] = {"last": q[k].get("last"), "change_1d": q[k].get("change_pct"), "as_of": q[k].get("bar_date"), "type": q[k].get("price_type")}
    if macro.get("VIX") and macro["VIX"]["change_1d"] and macro["VIX"]["change_1d"] > 0.15:
        flags.append({"kind": "implied volatility", "symbol": "^VIX", "text": f"VIX {macro['VIX']['last']:.1f} ({macro['VIX']['change_1d']:+.0%})", "severity": 3})
    ca = read_json(Path(docs) / "cross_asset.json", None) or {}
    hy = ((ca.get("credit") or {}).get("high yield") or {})
    if hy.get("change_3m") is not None and hy["change_3m"] > 0.75:
        flags.append({"kind": "credit", "symbol": "HY OAS", "text": f"high-yield spreads {hy['oas']:.2f}% ({hy['change_3m']:+.2f}pp over 3 months)", "severity": 3})
    rt = ca.get("rates") or {}
    if rt.get("y10_change_3m") is not None and abs(rt["y10_change_3m"]) > 0.5:
        flags.append({"kind": "curve", "symbol": "UST 10y", "text": f"10-year Treasury yield {rt['y10']:.2f}% ({rt['y10_change_3m']:+.2f}pp over 3 months)", "severity": 2.5})
    # news: important, deduplicated stories (the news pipeline assigns ids, importance and affected economies/sectors)
    nw = (read_json(Path(docs) / "news.json", None) or {}).get("items") or []
    seen, news = set(), []
    for n in sorted(nw, key=lambda x: (-(x.get("importance") or 0), x.get("published") or ""), reverse=False):
        key = (n.get("title") or "")[:60].lower()
        if key in seen or (n.get("importance") or 0) < 2:
            continue
        seen.add(key)
        news.append({k: n.get(k) for k in ("title", "publisher", "published", "url", "summary", "economies", "sectors", "categories", "importance")} |
                    {"implication": (n.get("impact") or {}).get("rationale"), "direction": (n.get("impact") or {}).get("direction"), "confidence": (n.get("impact") or {}).get("confidence")})
        if len(news) >= 12:
            break
    flags.sort(key=lambda f: -f["severity"])
    bench = next((r for r in rows if r["symbol"] == cfg["benchmarks"]["primary"]), None)
    heads = ([f"global equities (ACWI) {bench['change_1d']:+.1%} ({bench['z_1d']:+.1f}σ)"] if bench else []) + [f["text"] for f in flags[:5]]
    out = {"generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "market_date": D, "source": SOURCE, "price_type": "end-of-day daily bars; intraday quotes delayed, never real-time",
           "thresholds": {"z_move": Z_MOVE, "volume_x": VOL_X, "rv_percentile": 0.9, "correlation_shift": 0.4, "breadth_drop": 0.25},
           "instruments": rows, "flags": flags, "correlations": corr, "breadth_50d": breadth, "breadth_50d_week_ago": breadth_5, "rotation": rotation,
           "macro_quotes": macro, "news": news, "headlines": heads}
    if write_to:
        write_json_atomic(write_to, clean(out))
    return out
