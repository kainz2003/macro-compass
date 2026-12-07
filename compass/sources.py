"""Source-level metadata: coverage, observation dates, freshness and output validation.

Retrieval timestamps (when we fetched) are kept separate from observation dates (the period
the data describes). Nothing here fabricates a date: unknown values stay None.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from . import config

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july",
                                       "august", "september", "october", "november", "december"], 1)}


class ValidationError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pct(n: int, d: int) -> float | None:
    return round(100.0 * n / d, 1) if d else None


def obs_date(v) -> date | None:
    """Observation date of an index value (Period -> period start, Timestamp -> date)."""
    if v is None:
        return None
    if isinstance(v, pd.Period):
        return v.start_time.date()
    try:
        return pd.Timestamp(v).date()
    except (TypeError, ValueError):
        return None


def last_obs(s: pd.Series | None) -> date | None:
    if s is None:
        return None
    s = s.dropna()
    return obs_date(s.index[-1]) if len(s) else None


def parse_vintage(label: str | None) -> date | None:
    """'World Economic Outlook (October 2026)' -> 2026-10-01. None if the label has no month/year."""
    if not label:
        return None
    m = re.search(r"(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{4})",
                  label, re.I)
    return date(int(m.group(2)), MONTHS[m.group(1).lower()], 1) if m else None


def classify(d: date | None, max_age: int, asof: date) -> tuple[str, int | None]:
    if d is None:
        return "missing", None
    age = (asof - d).days
    return ("stale" if age > max_age else "fresh"), age


def worst(statuses: list[str]) -> str:
    """fresh if all fresh; missing if all missing; stale if any stale; partial if some missing."""
    if not statuses:
        return "unknown"
    if all(x == "fresh" for x in statuses):
        return "fresh"
    if all(x == "missing" for x in statuses):
        return "missing"
    return "stale" if "stale" in statuses else "partial"


def _status(valid: int, requested: int) -> str:
    if requested and valid == requested:
        return "ok"
    return "partial" if valid else "failed"


def _base(label, requested, retrieved, valid, missing, attempted_at, retrieved_at):
    return {"label": label, "attempted_at": attempted_at,
            "retrieved_at": retrieved_at if retrieved else None,
            "requested": requested, "retrieved": retrieved, "valid": valid,
            "coverage_pct": pct(valid, requested), "missing": sorted(missing),
            "status": _status(valid, requested)}


# ------------------------------------------------------------------ per-source reports
def imf_report(imf: dict, year: int, asof: date, attempted_at=None, retrieved_at=None) -> dict:
    data, vintage = imf.get("data", {}), imf.get("vintage")
    isos = [c[0] for c in config.COUNTRIES]
    per_ind, valid_all = {}, None
    for ind in config.IMF_INDICATORS:
        vals = data.get(ind, {})
        ok = {i for i in isos if vals.get(i, {}).get(year) is not None and vals.get(i, {}).get(year + 1) is not None}
        per_ind[ind] = {"retrieved": sum(1 for i in isos if i in vals), "valid": len(ok),
                        "coverage_pct": pct(len(ok), len(isos)), "missing": sorted(set(isos) - ok)}
        valid_all = ok if valid_all is None else valid_all & ok
    valid_all = valid_all or set()
    retrieved = {i for v in data.values() for i in v}
    r = _base("IMF World Economic Outlook (DataMapper)", len(isos), len(retrieved & set(isos)), len(valid_all),
              set(isos) - valid_all, attempted_at, retrieved_at)
    vd = parse_vintage(vintage)
    fs, age = classify(vd, config.FRESHNESS["imf"]["max_age_days"], asof)
    r.update({"vintage": vintage, "vintage_date": vd.isoformat() if vd else None,
              "forecast_years": [year, year + 1], "indicators": per_ind,
              "latest_observation": None,  # WEO mixes actuals and projections; no observation date published
              "freshness": {"status": fs if vd else ("unknown" if vintage else "missing"),
                            "basis": "vintage", "age_days": age,
                            "max_age_days": config.FRESHNESS["imf"]["max_age_days"]}})
    return r


def oecd_report(cli: dict[str, pd.Series], asof: date, meta: dict | None = None,
                attempted_at=None, retrieved_at=None) -> dict:
    eligible = [c[0] for c in config.COUNTRIES if c[4]]
    ineligible = [c[0] for c in config.COUNTRIES if not c[4]]
    maxage = config.FRESHNESS["oecd_cli"]["max_age_days"]
    obs, fresh, stale = {}, {}, []
    for iso in eligible:
        d = last_obs(cli.get(iso))
        obs[iso] = d.strftime("%Y-%m") if d else None
        st, age = classify(d, maxage, asof)
        fresh[iso] = {"status": st, "age_days": age}
        if st == "stale":
            stale.append(iso)
    valid = [i for i in eligible if obs[i]]
    r = _base("OECD Composite Leading Indicator", len(eligible), sum(1 for i in eligible if i in cli), len(valid),
              set(eligible) - set(valid), attempted_at, retrieved_at)
    dates = [cli[i].dropna().index[-1] for i in valid]
    r.update({"eligible": eligible, "not_eligible": ineligible,
              "endpoint": {i: (meta or {}).get("source", {}).get(i) for i in valid},
              "latest_observation": max(dates).strftime("%Y-%m") if dates else None,
              "observations": obs,
              "freshness": {"status": worst([fresh[i]["status"] for i in eligible]) if eligible else "unknown",
                            "basis": "observation", "max_age_days": maxage, "stale": sorted(stale),
                            "by_country": fresh}})
    return r


def fred_report(fred: dict[str, pd.Series], asof: date, meta: dict | None = None,
                attempted_at=None, retrieved_at=None) -> dict:
    cfg = config.FRESHNESS["fred"]
    ids = list(config.FRED_SERIES)
    obs, by, stale = {}, {}, []
    for sid in ids:
        d = last_obs(fred.get(sid))
        freq = config.FRED_FREQUENCY.get(sid, "monthly")
        maxage = cfg.get("overrides", {}).get(sid, cfg[freq])
        st, age = classify(d, maxage, asof)
        obs[sid] = d.isoformat() if d else None
        by[sid] = {"status": st, "age_days": age, "frequency": freq, "max_age_days": maxage}
        if st == "stale":
            stale.append(sid)
    valid = [s for s in ids if obs[s]]
    r = _base("FRED (St. Louis Fed)", len(ids), sum(1 for s in ids if s in fred), len(valid),
              set(ids) - set(valid), attempted_at, retrieved_at)
    r.update({"endpoint": {s: (meta or {}).get("source", {}).get(s) for s in valid},
              "latest_observation": max(obs[s] for s in valid) if valid else None,
              "observations": obs,
              "freshness": {"status": worst([b["status"] for b in by.values()]), "basis": "observation",
                            "stale": sorted(stale), "by_series": by}})
    return r


def prices_report(px: pd.DataFrame, requested: list[str], asof: date,
                  attempted_at=None, retrieved_at=None) -> dict:
    have = [t for t in requested if t in px.columns and px[t].notna().any()]
    r = _base("Yahoo Finance prices (yfinance)", len(requested), sum(1 for t in requested if t in px.columns),
              len(have), set(requested) - set(have), attempted_at, retrieved_at)
    latest = obs_date(px.index[-1]) if len(px) and have else None
    maxage = config.FRESHNESS["prices"]["max_age_days"]
    lag = []
    if latest:
        for t in have:
            d = last_obs(px[t])
            if d and (latest - d).days > maxage:
                lag.append(t)
    st, age = classify(latest, maxage, asof)
    r.update({"latest_observation": latest.isoformat() if latest else None,
              "freshness": {"status": st, "basis": "observation", "age_days": age, "max_age_days": maxage,
                            "lagging_tickers": sorted(lag)}})
    return r


def is_valid_fundamental(rec) -> bool:
    return isinstance(rec, dict) and any(rec.get(k) is not None for k in config.FUNDAMENTAL_VALID_FIELDS)


def fundamentals_report(fund: dict[str, dict], requested: list[str], skipped: bool = False,
                        attempted_at=None, retrieved_at=None) -> dict:
    retrieved = [t for t in requested if t in fund]
    valid = [t for t in retrieved if is_valid_fundamental(fund[t])]
    r = _base("Yahoo Finance fundamentals (yfinance)", len(requested), len(retrieved), len(valid),
              set(requested) - set(valid), attempted_at, retrieved_at)
    r.update({"empty_or_invalid": sorted(set(retrieved) - set(valid)),
              "failed_requests": sorted(set(requested) - set(retrieved)),
              "skipped": skipped,
              "latest_observation": None,  # snapshot fields; Yahoo publishes no as-of date
              "freshness": {"status": "skipped" if skipped else ("fresh" if valid else "missing"),
                            "basis": "retrieval"}})
    if skipped:
        r["status"] = "skipped"
    return r


def build_sources(imf, cli, fred, px, fund, fetch_meta: dict, year: int, asof: date,
                  price_tickers: list[str], stock_tickers: list[str]) -> dict:
    fm = fetch_meta
    t = lambda k: fm.get(k, {})  # noqa: E731
    return {
        "imf": imf_report(imf, year, asof, t("imf").get("attempted_at"), t("imf").get("retrieved_at")),
        "oecd_cli": oecd_report(cli, asof, t("oecd_cli"), t("oecd_cli").get("attempted_at"),
                                t("oecd_cli").get("retrieved_at")),
        "fred": fred_report(fred, asof, t("fred"), t("fred").get("attempted_at"), t("fred").get("retrieved_at")),
        "prices": prices_report(px, price_tickers, asof, t("prices").get("attempted_at"),
                                t("prices").get("retrieved_at")),
        "fundamentals": fundamentals_report(fund, stock_tickers, t("fundamentals").get("skipped", False),
                                            t("fundamentals").get("attempted_at"),
                                            t("fundamentals").get("retrieved_at")),
    }


# ------------------------------------------------------------------ validation & atomic write
def _score_ok(v) -> bool:
    return v is None or (isinstance(v, (int, float)) and 0 <= v <= 100)


def validate(data: dict, rules: dict | None = None) -> list[str]:
    rules = {**config.VALIDATION, **(rules or {})}
    errs = []
    for k in ("meta", "regime", "us_macro", "countries", "sectors", "industries", "stocks"):
        if k not in data:
            errs.append(f"missing top-level key '{k}'")
    if errs:
        return errs
    if len(data["countries"]) != len(config.COUNTRIES):
        errs.append(f"expected {len(config.COUNTRIES)} countries, got {len(data['countries'])}")
    if len(data["sectors"]) != len(config.SECTORS):
        errs.append(f"expected {len(config.SECTORS)} sectors, got {len(data['sectors'])}")
    if not data["stocks"]:
        errs.append("no stocks scored")
    for grp in ("countries", "sectors", "industries", "stocks"):
        bad = [r.get("iso3") or r.get("code") or r.get("etf") or r.get("ticker")
               for r in data[grp] if not _score_ok(r.get("score"))]
        if bad:
            errs.append(f"{grp}: score outside 0-100 for {bad[:5]}")
    meta = data["meta"]
    if meta.get("demo"):
        return errs
    src = meta.get("sources", {})
    if not src:
        return errs + ["meta.sources missing"]
    if src["prices"]["valid"] < rules["min_prices"]:
        errs.append(f"prices: {src['prices']['valid']} tickers < minimum {rules['min_prices']}")
    gdp = src["imf"]["indicators"].get("NGDP_RPCH", {}).get("valid", 0)
    if gdp < rules["min_imf_countries"]:
        errs.append(f"imf: {gdp} countries with GDP forecasts < minimum {rules['min_imf_countries']}")
    if src["fred"]["valid"] < rules["min_fred_series"]:
        errs.append(f"fred: {src['fred']['valid']} series < minimum {rules['min_fred_series']}")
    if (src["oecd_cli"]["coverage_pct"] or 0) < rules["min_oecd_pct"]:
        errs.append(f"oecd_cli: coverage {src['oecd_cli']['coverage_pct']}% < minimum {rules['min_oecd_pct']}%")
    if rules["fail_on_stale"]:
        stale = [k for k, v in src.items() if v.get("freshness", {}).get("status") in ("stale", "partial")]
        if stale:
            errs.append(f"stale sources: {stale}")
    return errs


def write_atomic(data: dict, out: Path, rules: dict | None = None) -> None:
    """Serialise to a temp file beside `out`, re-read and validate it, then os.replace().
    On any failure the temp file is removed and the existing `out` is left untouched."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=".data.", suffix=".json.tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh, separators=(",", ":"), allow_nan=False)
            fh.flush()
            os.fsync(fh.fileno())
        errs = validate(json.loads(Path(tmp).read_text()), rules)
        if errs:
            raise ValidationError(errs)
        os.replace(tmp, out)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
