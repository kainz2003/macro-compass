"""Point-in-time history archive under docs/history/ (served by GitHub Pages).

  index.json                    snapshot dates, archive start, file pattern
  snapshots/YYYY/YYYY-MM-DD.json compact columnar copy of what the pipeline published that day:
                                scores, regimes, factor inputs (as used and as reported), verification,
                                provisional flags, geographic alignment, source timestamps
  timeseries.json               one row per snapshot date of country/sector/industry/stock scores and
                                country phases, for trend charts without loading every snapshot
  geo.json                      geographic revenue by annual filing (filing + acceptance dates), append-only
  prices_weekly.json            weekly adjusted closes (rebuilt each run; used for charts and for the
                                partial reconstruction of pre-archive dates)
  macro_series.json             OECD CLI monthly history, latest revised vintage (reconstruction only)

Snapshots are written only after docs/data.json passed validation, so the archive holds exactly what
the site showed. Every file is replaced atomically.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

import pandas as pd

from . import config

log = logging.getLogger("compass")

COUNTRY_FIELDS = ["iso3", "score", "rank", "coverage", "phase", "quadrant", "infl_dir", "s_growth", "s_inflation",
                  "s_labor", "s_lead", "s_market", "gdp_cur", "gdp_next", "cpi_cur", "cpi_next", "unemp_cur",
                  "unemp_next", "cli", "cli_3m", "cli_asof", "etf_6m", "etf_12_1"]
SECTOR_FIELDS = ["code", "score", "rank", "tilt", "s_regime", "s_momentum", "s_trend", "mom_6m", "mom_12_1", "trend"]
INDUSTRY_FIELDS = ["etf", "sector", "score", "rank", "tilt", "mom_6m", "mom_12_1", "trend"]
STOCK_FIELDS_V2 = ["score_v2", "rank_v2", "archetype", "lifecycle", "confidence_v2"]
STOCK_FIELDS = ["ticker", "name", "sector", "industry_etf", "country", "score", "rank", "coverage", "s_regime",
                "s_momentum", "s_quality", "s_value", "s_analyst", "mcap", "tpe", "fpe", "roe", "op_margin",
                "upside", "rec", "mom_12_1", "mom_6m", "provisional", "vstatus", "excluded", "flags",
                "raw_price", "raw_fpe", "raw_feps", "raw_roe", "raw_op_margin", "raw_de", "raw_target",
                "n_analysts", "fund_retrieved_at", "sec_period_end", "sec_filed",
                "geo_accession", "geo_filed", "geo_alignment", "geo_coverage", "geo_stance"] + STOCK_FIELDS_V2


def write_json_atomic(path: Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(obj, fh, separators=(",", ":"), allow_nan=False)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def clean(o):
    """Recursively replace NaN/inf with None and numpy scalars with Python numbers (strict JSON)."""
    import math
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):
        o = o.item()
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    return o


def read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def columnar(rows: list[dict], fields: list[str]) -> dict:
    return {"fields": fields, "rows": [[r.get(f) for f in fields] for r in rows]}


def _stock_row(s: dict) -> dict:
    v = s.get("verification") or {}
    raw = v.get("raw") or {}
    sec = v.get("sec") or {}
    roe = ((v.get("reported") or {}).get("roe") or {})
    geo = s.get("geo") or {}
    return {**s, "vstatus": v.get("status"), "excluded": v.get("excluded_from_score") or [],
            "flags": v.get("flags") or [], "raw_price": raw.get("price"), "raw_fpe": raw.get("forward_pe"),
            "raw_feps": raw.get("forward_eps"), "raw_roe": raw.get("roe"), "raw_op_margin": raw.get("op_margin"),
            "raw_de": raw.get("debt_to_equity"), "raw_target": raw.get("target_price"),
            "n_analysts": raw.get("analyst_count"), "fund_retrieved_at": raw.get("retrieved_at"),
            "sec_period_end": sec.get("latest_period_end"), "sec_filed": roe.get("filed"),
            "geo_accession": geo.get("accession"), "geo_filed": geo.get("filed"),
            "geo_alignment": geo.get("alignment"), "geo_coverage": geo.get("coverage"),
            "geo_stance": geo.get("stance")}


def make_snapshot(data: dict, day: str) -> dict:
    m = data["meta"]
    src = {k: {"retrieved_at": v.get("retrieved_at"), "latest_observation": v.get("latest_observation"),
               "coverage_pct": v.get("coverage_pct"), "freshness": (v.get("freshness") or {}).get("status")}
           for k, v in (m.get("sources") or {}).items()}
    if m.get("imf_vintage"):
        src.setdefault("imf", {})["vintage"] = m["imf_vintage"]
    sec = (m.get("verification") or {}).get("sec_source") or {}
    src["sec_companyfacts"] = {"retrieved_at": sec.get("retrieved_at"), "latest_filing": sec.get("latest_filing"),
                               "coverage_pct": sec.get("coverage_pct")}
    rec = data.get("recommendations") or {}
    pfs = (data.get("portfolio") or {}).get("portfolios") or {}
    recs = {"industries": [[r["etf"], r["rank"], r["score"], r["conviction"], r["level"]] for r in rec.get("industries", [])],
            "opportunities": [[o["id"], o["proxy"], o["rank"], o["score"], o["conviction"], o["level"]]
                              for o in rec.get("opportunities", []) if o.get("top10")],
            "fields": {"industries": ["etf", "rank", "score", "conviction", "level"],
                       "opportunities": ["id", "proxy", "rank", "score", "conviction", "level"]}} if rec else None
    ports = {k: {"w": {p["proxy"]: p["weight"] for p in v["positions"]}, "cash": v["cash"]} for k, v in pfs.items()} or None
    return {"schema": config.HISTORY["schema"], "kind": "archived", "date": day, "generated": m.get("generated"),
            "model_version": (m.get("model") or {}).get("version"),
            "stock_model_v2": (((m.get("stock_model") or {}).get("research")) or {}).get("version"), "weights_hash": (m.get("model") or {}).get("weights_hash"),
            "recommendations": recs, "portfolios": ports,
            "research_portfolio": ({"model": (data["allocation"].get("model") or {}), "w": {p["proxy"]: p["weight"] for p in data["allocation"]["portfolio"]["positions"]},
                                    "cash": data["allocation"]["portfolio"]["cash"], "equity": data["allocation"]["risk_appetite"]["equity"]}
                                   if data.get("allocation") else None),
            "price_asof": m.get("price_asof"), "sources": src, "regime": data.get("regime"),
            "countries": columnar(data["countries"], COUNTRY_FIELDS),
            "sectors": columnar(data["sectors"], SECTOR_FIELDS),
            "industries": columnar(data["industries"], INDUSTRY_FIELDS),
            "stocks": columnar([_stock_row(s) for s in data["stocks"]], STOCK_FIELDS)}


def update_timeseries(ts: dict, data: dict, day: str) -> dict:
    """Append (or replace) the row for `day`; series stay aligned with ts['dates']."""
    ts = ts or {}
    dates = ts.setdefault("dates", [])
    groups = {"countries": {c["iso3"]: c.get("score") for c in data["countries"]},
              "phases": {c["iso3"]: c.get("phase") for c in data["countries"]},
              "sectors": {s["code"]: s.get("score") for s in data["sectors"]},
              "industries": {i["etf"]: i.get("score") for i in data["industries"]},
              "stocks": {s["ticker"]: s.get("score") for s in data["stocks"]}}
    if day in dates:
        i = dates.index(day)
    else:
        dates.append(day)
        order = sorted(range(len(dates)), key=lambda j: dates[j])
        ts["dates"] = [dates[j] for j in order]
        for g in groups:
            for k, arr in ts.setdefault(g, {}).items():
                arr.append(None)
                ts[g][k] = [arr[j] for j in order]
        i = ts["dates"].index(day)
    n = len(ts["dates"])
    for g, vals in groups.items():
        store = ts.setdefault(g, {})
        for k, v in vals.items():
            arr = store.setdefault(k, [None] * n)
            arr.extend([None] * (n - len(arr)))
            arr[i] = round(v, 1) if isinstance(v, float) else v
    return ts


def weekly_prices(px: pd.DataFrame) -> dict:
    if px is None or px.empty:
        return {"dates": [], "series": {}}
    w = px.ffill().resample("W-FRI").last()
    # Stamp each week with the date of its last actual close (a partial week is NOT dated forward to Friday).
    actual = px.index.to_series().resample("W-FRI").last()
    w.index = pd.DatetimeIndex(actual.reindex(w.index).values)
    w = w.loc[w.index.notna()]
    series = {}
    for t in w.columns:
        col = w[t]
        series[t] = [None if pd.isna(v) else float(f"{v:.5g}") for v in col.values]
    return {"asof": str(px.index[-1].date()), "frequency": "weekly (last close of each week, adjusted)",
            "dates": [d.strftime("%Y-%m-%d") for d in w.index], "series": series}


def macro_series(cli: dict, retrieved_at: str | None) -> dict:
    out = {}
    for iso, s in (cli or {}).items():
        s = s.dropna()
        if len(s):
            out[iso] = {"start": str(s.index[0]), "values": [round(float(v), 3) for v in s.values]}
    return {"note": "OECD composite leading indicator, latest revised vintage as retrieved; not as first "
                    "published, so it is used only for clearly labelled partial reconstruction.",
            "retrieved_at": retrieved_at, "cli": out}


def archive(data: dict, history_dir: Path, px: pd.DataFrame | None = None, cli: dict | None = None,
            geo_cache: dict | None = None) -> dict:
    """Write today's snapshot and refresh the supporting files. Returns a short status dict."""
    h = Path(history_dir)
    day = data["meta"]["generated"][:10]
    snap_rel = f"snapshots/{day[:4]}/{day}.json"
    write_json_atomic(h / snap_rel, make_snapshot(data, day))
    write_json_atomic(h / "timeseries.json", update_timeseries(read_json(h / "timeseries.json", {}), data, day))
    if geo_cache is not None:
        write_json_atomic(h / "geo.json", {"schema": 1, "updated": data["meta"]["generated"],
                                           "companies": geo_cache})
    if px is not None:
        write_json_atomic(h / "prices_weekly.json", weekly_prices(px))
    if cli is not None:
        ret = ((data["meta"].get("sources") or {}).get("oecd_cli") or {}).get("retrieved_at")
        write_json_atomic(h / "macro_series.json", macro_series(cli, ret))
    idx = read_json(h / "index.json", {})
    dates = sorted(set(idx.get("dates", [])) | {day})
    idx = {"schema": config.HISTORY["schema"], "first": dates[0], "last": dates[-1], "count": len(dates),
           "dates": dates, "pattern": "snapshots/{yyyy}/{date}.json",
           "note": "Snapshots are the pipeline's published output on each date (genuine point-in-time). "
                   "Dates before 'first' can only be partially reconstructed."}
    write_json_atomic(h / "index.json", idx)
    return {"snapshot": snap_rel, "count": len(dates), "first": dates[0]}


def unpack(table: dict | None) -> list[dict]:
    if not table:
        return []
    return [dict(zip(table["fields"], r)) for r in table["rows"]]


def previous_snapshot(history_dir: Path, before: str) -> tuple[str | None, dict | None]:
    """Latest archived snapshot dated strictly before `before` (ISO date), or (None, None)."""
    idx = read_json(Path(history_dir) / "index.json", {})
    dates = [d for d in idx.get("dates", []) if d < before]
    if not dates:
        return None, None
    d = max(dates)
    return d, read_json(Path(history_dir) / f"snapshots/{d[:4]}/{d}.json", None)


def archive_fundamentals(history_dir: Path, companies: dict, generated: str) -> dict:
    """Merge today's dated SEC financial history into docs/history/fundamentals.json. Observations are only added,
    never removed or overwritten (financials.merge_history), so values as originally filed are preserved."""
    from .financials import merge_history
    p = Path(history_dir) / "fundamentals.json"
    cur = read_json(p, {"schema": 1, "companies": {},
                        "note": "SEC Company Facts values with filing dates (Phase 6A). Append-only; used for point-in-time scoring and Phase 6B."})
    for t, v in companies.items():
        old = cur["companies"].get(t) or {}
        cur["companies"][t] = {"currency": v.get("currency") or old.get("currency"), "history": merge_history(old.get("history"), v.get("history"))}
    cur["updated"] = generated
    write_json_atomic(p, cur)
    return {"companies": len(cur["companies"])}
