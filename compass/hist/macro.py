"""Point-in-time macro state and regimes for Phase D decision dates. Research only.

Availability rule: a value is used on decision date t only if it was published strictly before t.
  * revised series (CPI, core CPI, payrolls, unemployment, industrial production, NFCI): the complete ALFRED
    VINTAGE as of t - 1 day (realtime_start = realtime_end = t - 1), so levels, changes and growth rates are all
    computed within the one vintage an investor could see (first-release levels mix vintages: a benchmark revision
    would leak into a 3-month payroll change). NFCI vintages start 2011-05: missing before.
  * market series that are not revised (Treasury yields, fed funds, Baa spread, VIX, 10y breakeven): FRED latest;
    known_from = observation date + 1 business day (H.15 and similar publish the next day).
Regimes are PRE-SPECIFIED binary splits, not fitted.
"""
from __future__ import annotations

import json
import os
import time

import numpy as np
import pandas as pd

from . import store

REVISED = {"cpi": "CPIAUCSL", "core_cpi": "CPILFESL", "payems": "PAYEMS", "unrate": "UNRATE", "indpro": "INDPRO", "nfci": "NFCI"}
MARKET = {"dgs10": "DGS10", "dgs2": "DGS2", "dgs3mo": "DGS3MO", "dff": "DFF", "baa10y": "BAA10Y", "vix": "VIXCLS", "t10yie": "T10YIE"}
START = "1995-01-01"
PAUSE = 0.6


def _key() -> str:
    k = os.environ.get("FRED_API_KEY")
    if not k:
        raise RuntimeError("FRED_API_KEY not set")
    return k


def load(force: bool = False, get=None) -> dict[str, pd.DataFrame]:
    """{name: DataFrame[period, value, known_from]} cached in HIST_DIR/macro (raw FRED data, not committed)"""
    from .. import pit
    get = get or pit._http
    out = {}
    for name, sid in {**REVISED, **MARKET}.items():
        p = store.path("macro", f"{sid}.json.gz")
        rows = None if force or not store.fresh(p, 7) else store.read(p)
        if rows is None:
            if name in REVISED:
                rows = [[per, first, known] for per, first, known, _ in pit.load_alfred(sid, _key(), get=get, start=START)]
            else:
                obs = json.loads(get(pit.FRED_OBS, {"series_id": sid, "api_key": _key(), "file_type": "json",
                                                    "observation_start": START}) or "{}").get("observations", [])
                rows = [[o["date"], float(o["value"]), str((pd.Timestamp(o["date"]) + pd.offsets.BDay(1)).date())]
                        for o in obs if o.get("value") not in (".", "", None)]
            store.write(p, rows)
        df = pd.DataFrame(rows, columns=["period", "value", "known_from"])
        df["period"], df["known_from"] = pd.to_datetime(df["period"]), pd.to_datetime(df["known_from"])
        out[name] = df.sort_values("period").reset_index(drop=True)
    return out


def vintages(dates: pd.DatetimeIndex, force: bool = False, get=None, years: int = 3) -> dict[str, dict]:
    """{name: {decision date: DataFrame[period, value]}}: the whole series exactly as ALFRED showed it on t - 1 day
    (realtime_start = realtime_end = t - 1). One request per series and date, cached."""
    from .. import pit
    get = get or pit._http
    out = {}
    for name, sid in REVISED.items():
        p = store.path("macro", f"{sid}.vintages.json.gz")
        cache = {} if force else {k: r for k, r in (store.read(p) or {}).items() if r}   # failures are never cached
        first = None
        for i, t in enumerate(dates):
            k = str(t.date())
            if k in cache:
                continue
            if first is None:
                vd = json.loads(get(pit.FRED_OBS.replace("observations", "vintagedates"), {"series_id": sid, "api_key": _key(), "file_type": "json"}) or "{}")
                first = (vd.get("vintage_dates") or ["9999-12-31"])[0]
            if str((t - pd.Timedelta(days=1)).date()) < first:      # no vintage existed yet: missing, not requested
                continue
            v = str((t - pd.Timedelta(days=1)).date())
            params = {"series_id": sid, "api_key": _key(), "file_type": "json", "realtime_start": v, "realtime_end": v,
                      "observation_start": str((t - pd.DateOffset(years=years)).date())}
            for attempt in range(4):                     # FRED allows 120 requests/minute; 429 -> None from pit._http
                time.sleep(PAUSE * (1 + 10 * attempt))
                txt = get(pit.FRED_OBS, params)
                if txt:
                    break
            obs = json.loads(txt or "{}").get("observations", [])
            rows = [[o["date"], float(o["value"])] for o in obs if o.get("value") not in (".", "", None)]
            if rows:
                cache[k] = rows
            if i % 25 == 0:
                store.write(p, cache)
        store.write(p, cache)
        out[name] = {pd.Timestamp(k): pd.DataFrame(r, columns=["period", "value"]).assign(period=lambda d: pd.to_datetime(d["period"]))
                     for k, r in cache.items() if r}
    return out


def as_of(df: pd.DataFrame, t: pd.Timestamp, lag_periods: int = 0) -> float:
    """value of the latest period known strictly before t, shifted back lag_periods periods (each also known)"""
    k = df[df["known_from"] < t]
    if len(k) <= lag_periods:
        return np.nan
    return float(k["value"].iloc[-1 - lag_periods])


def _yoy(df, t, months=12, lag=0):
    k = df[df["known_from"] < t]
    if len(k) <= lag:
        return np.nan
    p = k["period"].iloc[-1 - lag]
    base = k[k["period"] == p - pd.DateOffset(months=months)]
    return float(k["value"].iloc[-1 - lag] / base["value"].iloc[0] - 1) if len(base) else np.nan


def _vyoy(v: pd.DataFrame | None, lag: int = 0, months: int = 12) -> float:
    if v is None or len(v) <= lag:
        return np.nan
    p, x = v["period"].iloc[-1 - lag], v["value"].iloc[-1 - lag]
    base = v.loc[v["period"] == p - pd.DateOffset(months=months), "value"]
    return float(x / base.iloc[0] - 1) if len(base) else np.nan


def state(series: dict[str, pd.DataFrame], vint: dict[str, dict], dates: pd.DatetimeIndex) -> pd.DataFrame:
    """macro state on each decision date; revised series from the vintage of t - 1, market series lagged a day"""
    rows = []
    for t in dates:
        V = {k: vint[k].get(t) for k in REVISED}
        r = {"infl_yoy": _vyoy(V["cpi"]), "infl_yoy_6m_ago": _vyoy(V["cpi"], 6), "core_yoy": _vyoy(V["core_cpi"]),
             "indpro_yoy": _vyoy(V["indpro"]), "indpro_yoy_6m_ago": _vyoy(V["indpro"], 6)}
        n = V["nfci"]
        r["nfci"] = float(n["value"].iloc[-1]) if n is not None and len(n) else np.nan
        r["nfci_13w_ago"] = float(n["value"].iloc[-14]) if n is not None and len(n) >= 14 else np.nan
        pv = V["payems"]
        r["payems_3m"] = float((pv["value"].iloc[-1] - pv["value"].iloc[-4]) / 3) if pv is not None and len(pv) >= 4 else np.nan
        uv = V["unrate"]["value"] if V["unrate"] is not None else pd.Series(dtype=float)
        r["sahm"] = float(uv.iloc[-3:].mean() - uv.iloc[-15:-3].rolling(3).mean().min()) if len(uv) >= 15 else np.nan
        s = {k: as_of(series[k], t) for k in MARKET}
        bk = series["baa10y"][series["baa10y"]["known_from"] < t]
        r["baa10y_5y_median"] = float(bk[bk["period"] >= t - pd.DateOffset(years=5)]["value"].median()) if len(bk) else np.nan
        r.update(s)
        r["curve_10y3m"] = s["dgs10"] - s["dgs3mo"]
        r["curve_10y2y"] = s["dgs10"] - s["dgs2"]
        r["real_policy"] = s["dff"] - 100 * r["infl_yoy"] if r["infl_yoy"] == r["infl_yoy"] else np.nan
        rows.append(r)
    return pd.DataFrame(rows, index=dates)


def regimes(st: pd.DataFrame) -> pd.DataFrame:
    """pre-specified binary regimes (NaN where an input is missing)"""
    def b(cond, *cols):
        ok = st[list(cols)].notna().all(axis=1)
        return cond.astype(float).where(ok)
    return pd.DataFrame({
        "inflation_rising": b(st.infl_yoy > st.infl_yoy_6m_ago, "infl_yoy", "infl_yoy_6m_ago"),
        "inflation_high": b(st.infl_yoy > 0.03, "infl_yoy"),
        "growth_rising": b(st.indpro_yoy > st.indpro_yoy_6m_ago, "indpro_yoy", "indpro_yoy_6m_ago"),
        "curve_inverted": b(st.curve_10y3m < 0, "curve_10y3m"),
        "credit_stress": b(st.baa10y > st.baa10y_5y_median, "baa10y", "baa10y_5y_median"),
        "labour_weakening": b(st.sahm >= 0.3, "sahm"),
        "fin_conditions_tightening": b(st.nfci > st.nfci_13w_ago, "nfci", "nfci_13w_ago"),
        "high_vol": b(st.vix > 25, "vix"),
        "restrictive_policy": b(st.real_policy > 0, "real_policy"),
    }, index=st.index)


def coverage(st: pd.DataFrame) -> dict:
    return {c: {"first": str(st[c].first_valid_index().date()) if st[c].notna().any() else None,
                "share": round(float(st[c].notna().mean()), 3)} for c in st.columns}


def regime_ic(ic: pd.Series, reg: pd.Series, lag: int) -> dict:
    """mean IC in / out of a regime and the difference; t uses Newey-West variances of each group (approximate:
    groups are not contiguous). Descriptive only."""
    from .study import nw_t
    x = pd.concat([ic, reg], axis=1, keys=["ic", "r"]).dropna()
    a, b = x.loc[x.r == 1, "ic"], x.loc[x.r == 0, "ic"]
    if len(a) < 24 or len(b) < 24:
        return {"n_in": len(a), "n_out": len(b), "note": "fewer than 24 months in a group"}
    ta, tb = nw_t(a, lag), nw_t(b, lag)
    sa, sb = abs(a.mean() / ta) if ta else np.nan, abs(b.mean() / tb) if tb else np.nan
    se = float(np.sqrt(sa ** 2 + sb ** 2))
    d = float(a.mean() - b.mean())
    return {"n_in": len(a), "n_out": len(b), "ic_in": float(a.mean()), "ic_out": float(b.mean()), "diff": d,
            "t_diff": d / se if se and se == se else None}
