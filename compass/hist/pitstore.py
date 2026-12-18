"""Point-in-time macro store (research infrastructure).

Reconstructs what was publicly known about a macro series on any date.

Raw layer, one parquet per series in HIST_DIR/pitstore/<SID>.parquet, never transformed. One row per
(observation, vintage period) as ALFRED serves it:
    obs_date, value (NaN = published as missing), realtime_start, realtime_end, release_number, available_from,
    availability_basis, uncertain
plus <SID>.meta.json: provider, title, units, frequency, seasonal adjustment, FRED last_updated, notes (start),
retrieval timestamp, number of vintages, kind, conventions, and detected methodology flags.

Availability conventions:
  * kind 'vintage' (revised statistics): available_from = ALFRED realtime_start + 1 business day. ALFRED gives a date,
    not a release timestamp (most US releases are 08:30 ET on that date), so the next business day is used
    conservatively. Observations present in the first ALFRED vintage but much older than it were back-filled when
    ALFRED started tracking the series: they are known only from that vintage date (never earlier), and flagged
    uncertain = True because the true original release is not in the archive.
  * kind 'firstonly' (indexes re-estimated over their whole history every week, e.g. NFCI: millions of vintage rows):
    the first published value of each observation (available_from = its vintage date + 1 business day) and the
    current value as a separate row available only from the retrieval date, so it can never enter a historical view.
    As-of views give the newest observation correctly; older observations show first releases, not the revised path
    an investor would have seen (documented approximation).
  * kind 'market' (series ALFRED does not version: daily market prices, rates, spreads, survey indexes):
    available_from = observation date + lag business days (default 1), basis 'convention', uncertain = True when
    the series is known to be revised (e.g. NFCI re-estimation).
Time zone: dates are US Eastern calendar dates as FRED reports them; no intraday timing is claimed.

Queries:
    asof(sid, t)          -> Series obs_date -> latest value known at t (the vintage an investor saw at t)
    first_release(sid)    -> DataFrame obs_date -> first value and its available_from
    latest_known(sid, t)  -> (obs_date, value, available_from) of the newest observation known at t
    panel(sids, dates)    -> date x series matrix of latest_known values (raw levels only)
Transforms (growth rates, z-scores) belong to the callers and must be computed from these as-of views.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import store

FRED_OBS = "https://api.stlouisfed.org/fred/series/observations"
FRED_SERIES = "https://api.stlouisfed.org/fred/series"
BD = pd.offsets.BDay(1)
BACKFILL_DAYS = 400                        # obs older than this at its first vintage date was back-filled by ALFRED

# sid: (kind, lag business days for 'market', revised-by-design flag for 'market')
CATALOG = {
    # growth and activity (revised statistics)
    "GDPC1": ("vintage",), "GDP": ("vintage",), "INDPRO": ("vintage",), "PAYEMS": ("vintage",), "UNRATE": ("vintage",),
    "RSAFS": ("vintage",), "HOUST": ("vintage",), "PI": ("vintage",), "PCEC96": ("vintage",), "OPHNFB": ("vintage",),
    "CES0500000003": ("vintage",), "PNFI": ("vintage",), "ICSA": ("vintage",), "NEWORDER": ("vintage",),
    # inflation and expectations
    "CPIAUCSL": ("vintage",), "CPILFESL": ("vintage",), "PCEPI": ("vintage",), "PCEPILFE": ("vintage",),
    "MICH": ("vintage",), "UMCSENT": ("vintage",), "T10YIE": ("market", 1, False), "T5YIE": ("market", 1, False),
    "RECPROUSM156N": ("vintage",),
    # credit and lending
    "BAA10Y": ("market", 1, False), "BAMLH0A0HYM2": ("market", 1, False), "BAMLC0A0CM": ("market", 1, False),
    "BAMLH0A3HYC": ("market", 1, False), "DRTSCILM": ("vintage",), "DRTSCIS": ("vintage",), "DRSDCILM": ("vintage",),
    "BUSLOANS": ("vintage",), "M2SL": ("vintage",),
    # financial conditions and liquidity
    # weekly indexes re-estimated over their whole history: full vintages are millions of rows and FRED times out on
    # first-release requests; stored as current vintage, flagged uncertain (look-ahead risk). Strict first releases
    # since 2011 for NFCI are in macro.load() (ALFRED vintages).
    "NFCI": ("market", 7, True), "ANFCI": ("market", 7, True), "STLFSI4": ("market", 7, True), "WALCL": ("vintage",), "WRESBAL": ("vintage",),
    "DCPF3M": ("market", 1, False), "DCPF1M": ("market", 1, False), "SOFR": ("market", 1, False),
    "OBFR": ("market", 1, False), "EFFR": ("market", 1, False), "VIXCLS": ("market", 1, False),
    # rates
    "DGS10": ("market", 1, False), "DGS2": ("market", 1, False), "DGS3MO": ("market", 1, False), "DFF": ("market", 1, False),
    "DFII10": ("market", 1, False), "DCOILWTICO": ("market", 1, False),
}


def _key() -> str:
    from . import macro as MC
    return MC._key()


def _get(url: str, params: dict) -> dict:
    from .. import pit
    for i in range(4):
        txt = pit._http(url, params)
        if txt:
            d = json.loads(txt)
            if "error_code" not in d:
                return d
            if d.get("error_code") == 400:
                raise ValueError(d.get("error_message", "")[:200])
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"FRED request failed for {params.get('series_id')}")


def fetch_raw(sid: str, start: str = "1970-01-01", output_type: int = 1, current_only: bool = False) -> tuple[pd.DataFrame, dict]:
    """every (observation, vintage period) ALFRED holds for the series (output_type 4: first releases only); paginated.
    current_only: the current vintage only (daily market series exceed ALFRED's vintage-date cap -> HTTP 400)"""
    rows, off = [], 0
    base = {"series_id": sid, "api_key": _key(), "file_type": "json", "observation_start": start,
            "realtime_start": "1776-07-04", "realtime_end": "9999-12-31", "output_type": output_type, "limit": 100000}
    if current_only:
        base = {k: v for k, v in base.items() if k not in ("realtime_start", "realtime_end", "output_type")}
    while True:
        d = _get(FRED_OBS, dict(base, offset=off))
        obs = d.get("observations", [])
        rows += obs
        if len(obs) < 100000:
            break
        off += 100000
    meta = (_get(FRED_SERIES, {"series_id": sid, "api_key": _key(), "file_type": "json"}).get("seriess") or [{}])[0]
    df = pd.DataFrame(rows, columns=["date", "value", "realtime_start", "realtime_end"])
    df = df.rename(columns={"date": "obs_date"})
    df["value"] = pd.to_numeric(df["value"].replace(".", np.nan), errors="coerce")
    for c in ("obs_date", "realtime_start"):
        df[c] = pd.to_datetime(df[c])
    df["realtime_end"] = pd.to_datetime(df["realtime_end"].replace("9999-12-31", "2262-04-11"))
    return df, meta


def build(df: pd.DataFrame, sid: str, kind: str, lag: int = 1, revised: bool = False) -> pd.DataFrame:
    """add release_number, available_from, availability_basis, uncertain (pure function; tested)"""
    df = df.sort_values(["obs_date", "realtime_start"]).reset_index(drop=True)
    df["release_number"] = df.groupby("obs_date").cumcount() + 1
    if kind == "vintage":
        first_vintage = df["realtime_start"].min()
        df["available_from"] = df["realtime_start"] + BD
        back = (df["release_number"] == 1) & (df["realtime_start"] == first_vintage) & \
               ((df["realtime_start"] - df["obs_date"]).dt.days > BACKFILL_DAYS)
        df["availability_basis"] = np.where(back, "alfred_first_vintage_backfill", "alfred_vintage_date+1bd")
        df["uncertain"] = back
    else:
        # market data: one value per observation is kept (the latest), known from obs_date + lag business days
        df = df.sort_values("realtime_start").groupby("obs_date", as_index=False).last()
        df["release_number"] = 1
        df["available_from"] = df["obs_date"] + pd.offsets.BDay(lag)
        df["availability_basis"] = f"convention:obs+{lag}bd"
        df["uncertain"] = bool(revised)
    df.insert(0, "series", sid)
    return df[["series", "obs_date", "value", "realtime_start", "realtime_end", "release_number", "available_from",
               "availability_basis", "uncertain"]]


def _flags(df: pd.DataFrame) -> dict:
    """methodology hints: re-basing (first release vs current value differ by a near-constant factor), vintage span"""
    out = {}
    if df["release_number"].max() > 1:
        first = df[df["release_number"] == 1].set_index("obs_date")["value"]
        last = df.sort_values("realtime_start").groupby("obs_date")["value"].last()
        r = np.log((last / first).where((first > 0) & (last > 0))).dropna()
        if len(r) > 24:
            out["median_abs_log_revision"] = float(r.abs().median())
            jumps = r.diff().abs()
            out["rebase_suspect_dates"] = [str(x.date()) for x in jumps[jumps > 0.03].index[:20]]
    return out


def path(sid: str):
    return store.path("pitstore", f"{sid}.parquet")


def ingest(sid: str, start: str = "1970-01-01", force: bool = False, max_age_days: int = 7) -> dict:
    p, pm = path(sid), store.path("pitstore", f"{sid}.meta.json")
    if not force and p.exists() and store.fresh(p, max_age_days):
        return json.loads(pm.read_text())
    kind, *rest = CATALOG.get(sid, ("vintage",))
    if kind == "firstonly":
        raw, m = fetch_raw(sid, start, output_type=4)
        cur = pd.DataFrame(_get(FRED_OBS, {"series_id": sid, "api_key": _key(), "file_type": "json", "observation_start": start}).get("observations", []))
        cur = pd.DataFrame({"obs_date": pd.to_datetime(cur["date"]), "value": pd.to_numeric(cur["value"].replace(".", np.nan), errors="coerce"),
                            "realtime_start": pd.Timestamp(datetime.now(timezone.utc).date()), "realtime_end": pd.Timestamp("2262-04-11")})
        raw = pd.concat([raw, cur], ignore_index=True)
        df = build(raw, sid, "vintage")
        df["availability_basis"] = np.where(df["release_number"] == 1, "alfred_first_release+1bd", "current_vintage_at_retrieval")
    else:
        raw, m = fetch_raw(sid, start, current_only=(kind == "market"))
        df = build(raw, sid, kind, *(rest or []))
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p, index=False)
    meta = {"series": sid, "provider": "FRED/ALFRED (St. Louis Fed)", "title": m.get("title"), "units": m.get("units"),
            "frequency": m.get("frequency_short"), "seasonal_adjustment": m.get("seasonal_adjustment_short"),
            "fred_last_updated": m.get("last_updated"), "observation_start": m.get("observation_start"),
            "notes_start": (m.get("notes") or "")[:400], "retrieved_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "kind": kind, "rows": len(df), "vintages": int(raw["realtime_start"].nunique()),
            "first_vintage": str(raw["realtime_start"].min().date()) if len(raw) else None,
            "obs_range": [str(df["obs_date"].min().date()), str(df["obs_date"].max().date())] if len(df) else None,
            "uncertain_rows": int(df["uncertain"].sum()), "missing_values": int(df["value"].isna().sum()), **_flags(df)}
    pm.write_text(json.dumps(meta, indent=1))
    return meta


_CACHE: dict = {}


def load(sid: str) -> pd.DataFrame:
    if sid not in _CACHE:
        _CACHE[sid] = pd.read_parquet(path(sid))
    return _CACHE[sid]


def asof(sid: str | pd.DataFrame, t) -> pd.Series:
    """the series as an investor saw it at date t: per observation, the latest vintage available on or before t"""
    df = load(sid) if isinstance(sid, str) else sid
    t = pd.Timestamp(t)
    k = df[df["available_from"] <= t]
    if not len(k):
        return pd.Series(dtype=float)
    return k.sort_values("available_from").groupby("obs_date")["value"].last()


def first_release(sid: str | pd.DataFrame) -> pd.DataFrame:
    df = load(sid) if isinstance(sid, str) else sid
    f = df.sort_values("available_from").groupby("obs_date").first()
    return f[["value", "available_from", "availability_basis", "uncertain"]]


def latest_known(sid: str | pd.DataFrame, t) -> tuple:
    s = asof(sid, t).dropna()
    if not len(s):
        return (None, np.nan, None)
    df = load(sid) if isinstance(sid, str) else sid
    o = s.index[-1]
    av = df[(df["obs_date"] == o) & (df["available_from"] <= pd.Timestamp(t))]["available_from"].max()
    return (o, float(s.iloc[-1]), av)


def panel(sids: list[str], dates) -> pd.DataFrame:
    """date x series: value of the newest observation known at each date (no fill across missing observations)"""
    out = pd.DataFrame(index=pd.DatetimeIndex(dates), columns=sids, dtype=float)
    for sid in sids:
        df = load(sid)
        for t in out.index:
            out.at[t, sid] = latest_known(df, t)[1]
    return out


def growth_asof(sid: str | pd.DataFrame, t, months: int = 12, log: bool = True) -> float:
    """growth of the newest known observation over `months` earlier, both taken from the SAME vintage (as of t), so
    re-basing cannot leak in; NaN if the earlier observation is not in that vintage"""
    s = asof(sid, t).dropna()
    if not len(s):
        return np.nan
    o = s.index[-1]
    p = o - pd.DateOffset(months=months)
    if p not in s.index or s[p] <= 0 or s.iloc[-1] <= 0:
        return np.nan
    return float(np.log(s.iloc[-1] / s[p])) if log else float(s.iloc[-1] / s[p] - 1)
