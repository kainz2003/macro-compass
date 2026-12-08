"""Research datasets with explicit provenance and point-in-time availability.

Sources (each tagged in the coverage report):
  french     Kenneth R. French Data Library: 49 US industry portfolios (value-weighted monthly returns from
             1926, annual sum BE / sum ME), Fama-French 5 factors (1963+) and momentum (1927+).
             RECONSTRUCTED INDEX PROXIES: CRSP-based, survivorship-free (they include delisted firms), but
             not investable and before costs.
  alfred     ALFRED first releases (output_type=4) of US INDPRO and CPIAUCSL: each value is usable only from
             its first publication date. Needs FRED_API_KEY. Observations before the earliest archived
             vintage are NOT back-filled with revised data.
  fred_rev   FRED latest (revised) series. Exploratory only; never used for weight decisions.
  etf        This repository's weekly adjusted ETF closes (docs/history/prices_weekly.json): INVESTABLE, ~5y.
Downloads are cached under the cache directory and reused; nothing in docs/ is touched.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

log = logging.getLogger("compass")
FRENCH_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{name}_CSV.zip"
ALFRED_URL = "https://api.stlouisfed.org/fred/series/observations"

# French 49-industry abbreviations -> Macro Compass sector codes (for cycle tilts). "Other" stays unmapped.
F49_SECTOR = {
    "Agric": "STAP", "Food": "STAP", "Soda": "STAP", "Beer": "STAP", "Smoke": "STAP", "Hshld": "STAP",
    "Toys": "DISC", "Clths": "DISC", "Txtls": "DISC", "Autos": "DISC", "PerSv": "DISC", "Rtail": "DISC", "Meals": "DISC",
    "Fun": "COMM", "Books": "COMM", "Telcm": "COMM",
    "Hlth": "HLTH", "MedEq": "HLTH", "Drugs": "HLTH",
    "Chems": "MATL", "Rubbr": "MATL", "BldMt": "MATL", "Steel": "MATL", "Gold": "MATL", "Mines": "MATL",
    "Paper": "MATL", "Boxes": "MATL",
    "Cnstr": "INDU", "FabPr": "INDU", "Mach": "INDU", "ElcEq": "INDU", "Aero": "INDU", "Ships": "INDU", "Guns": "INDU",
    "BusSv": "INDU", "Trans": "INDU", "Whlsl": "INDU",
    "Coal": "ENRG", "Oil": "ENRG", "Util": "UTIL",
    "Hardw": "TECH", "Softw": "TECH", "Chips": "TECH", "LabEq": "TECH",
    "Banks": "FINL", "Insur": "FINL", "Fin": "FINL", "RlEst": "REIT",
}


def sha256(obj) -> str:
    b = obj if isinstance(obj, bytes) else json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(b).hexdigest()[:16]


# ------------------------------------------------------------------ Kenneth French library
def parse_french_csv(text: str) -> dict[str, pd.DataFrame]:
    """Split a French-library CSV into its sections. Monthly rows (YYYYMM) -> monthly PeriodIndex,
    annual rows (YYYY) -> annual PeriodIndex. -99.99 / -999 are missing."""
    sections, title, header, rows = {}, "main", None, []

    def flush():
        if header and rows:
            df = pd.DataFrame(rows, columns=["date"] + header).set_index("date")
            df = df.apply(pd.to_numeric, errors="coerce").replace([-99.99, -999.0, -999], np.nan)
            key = df.index[0]
            freq = "M" if len(key) == 6 else "Y"
            df.index = pd.PeriodIndex(df.index, freq=freq) if freq == "Y" else pd.PeriodIndex(
                [f"{d[:4]}-{d[4:]}" for d in df.index], freq="M")
            sections[title] = df
    for raw in text.splitlines():
        line = raw.strip()
        cells = [c.strip() for c in raw.split(",")]
        if cells and re.fullmatch(r"\d{4}(\d{2})?", cells[0] or ""):
            if header:
                rows.append([cells[0]] + cells[1:len(header) + 1])
            continue
        if line.startswith(",") and len(cells) >= 2 and any(cells[1:]):          # header row
            flush()
            header, rows = [c for c in cells[1:] if c], []
            continue
        if line and not line.startswith(","):
            flush()
            title, header, rows = line, None, []
    flush()
    return sections


def french(name: str, cache: Path) -> dict[str, pd.DataFrame]:
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    f = cache / f"{name}.csv"
    if not f.exists():
        from .fetchers import _get
        r = _get(FRENCH_URL.format(name=name), timeout=120)
        if not r:
            raise RuntimeError(f"French library file {name} unavailable")
        z = zipfile.ZipFile(io.BytesIO(r.content))
        f.write_text(z.read(z.namelist()[0]).decode("latin-1"))
    return parse_french_csv(f.read_text())


def french_dataset(cache: Path) -> dict:
    ind = french("49_Industry_Portfolios", cache)
    ret_key = next(k for k in ind if "Value Weighted Returns" in k and "Monthly" in k)
    bm_key = next((k for k in ind if "BE" in k and "ME" in k), None)
    rets = ind[ret_key] / 100.0
    rets.columns = [c.strip() for c in rets.columns]
    ff5 = french("F-F_Research_Data_5_Factors_2x3", cache)
    ff5m = next(v for v in ff5.values() if v.index.freqstr.startswith("M")) / 100.0
    mom = french("F-F_Momentum_Factor", cache)
    momm = next(v for v in mom.values() if v.index.freqstr.startswith("M")) / 100.0
    momm.columns = ["UMD"]
    factors = ff5m.join(momm, how="outer")
    bm = None
    if bm_key:
        bm = ind[bm_key]
        bm.columns = [c.strip() for c in bm.columns]
    return {"returns": rets, "bm_annual": bm, "factors": factors, "source": "french",
            "hash": sha256(rets.round(6).to_csv()), "investable": False}


# ------------------------------------------------------------------ ALFRED first releases
def alfred_first_release(series: str, cache: Path, api_key: str | None = None) -> pd.DataFrame | None:
    """Columns: obs (Period M), value, published (Timestamp of first release). None without an API key."""
    cache = Path(cache)
    f = cache / f"alfred_{series}_first.json"
    if f.exists():
        obs = json.loads(f.read_text())
    else:
        key = api_key or os.environ.get("FRED_API_KEY")
        if not key:
            return None
        from .fetchers import _get
        r = _get(ALFRED_URL, params={"series_id": series, "api_key": key, "file_type": "json", "output_type": 4,
                                     "realtime_start": "1776-07-04", "realtime_end": "9999-12-31"}, timeout=120)
        if not r:
            return None
        obs = r.json().get("observations", [])
        cache.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(obs))
    rows = [(o["date"], o["value"], o["realtime_start"]) for o in obs if o.get("value") not in (".", None)]
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=["date", "value", "published"])
    df["obs"] = pd.PeriodIndex(pd.to_datetime(df.date), freq="M")
    df["value"] = df.value.astype(float)
    df["published"] = pd.to_datetime(df.published)
    return df[["obs", "value", "published"]].sort_values("obs").reset_index(drop=True)


def yoy_as_of(fr: pd.DataFrame, month_ends: pd.DatetimeIndex) -> pd.Series:
    """Year-on-year % change known at each month end, from first-release values published by then
    (latest published observation vs the same month a year earlier, both first releases)."""
    out = {}
    pub = fr.published.values
    for t in month_ends:
        known = fr[pub <= np.datetime64(t)]
        if len(known) < 13:
            out[t] = np.nan
            continue
        last = known.iloc[-1]
        prev = known[known.obs == last.obs - 12]
        out[t] = (last.value / prev.value.iloc[0] - 1) * 100 if len(prev) else np.nan
    return pd.Series(out)


def regime_from_yoy(growth_yoy: pd.Series, infl_yoy: pd.Series, trend_months: int = 120) -> pd.DataFrame:
    """Production phase logic on a point-in-time activity proxy: level vs its own trailing 10-year median
    (stands in for CLI vs 100) and 3-month change (CLI 3m change); inflation direction from the 3-month change
    in CPI YoY with the production 0.15 band. Uses only values known at each date."""
    trend = growth_yoy.rolling(trend_months, min_periods=60).median()
    lvl = growth_yoy - trend
    chg = growth_yoy - growth_yoy.shift(3)
    phase = pd.Series(np.where(lvl.isna() | chg.isna(), None,
                               np.where(lvl < 0, np.where(chg > 0, "Recovery", "Contraction"),
                                        np.where(chg > 0, "Expansion", "Slowdown"))), index=growth_yoy.index)
    d = infl_yoy - infl_yoy.shift(3)
    idir = pd.Series(np.where(d.isna(), np.nan, np.where(d > 0.15, 1, np.where(d < -0.15, -1, 0))), index=infl_yoy.index)
    return pd.DataFrame({"phase": phase, "infl_dir": idir})


# ------------------------------------------------------------------ repository ETF panel (investable)
def etf_dataset(history_dir: Path) -> dict | None:
    p = Path(history_dir) / "prices_weekly.json"
    if not p.exists():
        return None
    P = json.loads(p.read_text())
    w = pd.DataFrame(P["series"], index=pd.to_datetime(P["dates"]))
    inds = [etf for _, etf, _, _ in config.INDUSTRIES if etf in w.columns]
    m = w[inds].resample("ME").last()
    rets = m.pct_change()
    rets.index = rets.index.to_period("M")
    sec = {etf: s for _, etf, s, _ in config.INDUSTRIES}
    bench = {}
    for b in ("SPY", "ACWI"):
        if b in w.columns:
            s = w[b].resample("ME").last().pct_change()
            s.index = s.index.to_period("M")
            bench[b] = s
    return {"returns": rets.iloc[1:], "sector": sec, "bm_annual": None, "factors": None, "benchmarks": bench,
            "source": "etf", "hash": sha256(rets.round(6).to_csv()), "investable": True}


# ------------------------------------------------------------------ coverage report
def coverage(name: str, obj, kind: str, pit: str, investable: bool, note: str = "") -> dict:
    if obj is None:
        return {"variable": name, "available": False, "kind": kind, "point_in_time": pit, "investable": investable, "note": note}
    if isinstance(obj, pd.DataFrame):
        idx = obj.dropna(how="all").index
        miss = float(obj.isna().to_numpy().mean())
    else:
        idx = obj.dropna().index
        miss = float(obj.isna().mean())
    return {"variable": name, "available": len(idx) > 0, "first": str(idx[0]) if len(idx) else None,
            "last": str(idx[-1]) if len(idx) else None, "observations": int(len(idx)), "missing_share": round(miss, 4),
            "kind": kind, "point_in_time": pit, "investable": investable, "note": note}
