"""Delisted / removed S&P 500 member prices from Tiingo, validated per series. Research only.

Findings that shape this module (2026-12-18):
  * Tiingo keeps delisted listings (TWTR to 2022-10-28, SIVBQ on PINK, BBBYQ, YHOO, CELG, AET...), but
  * a reused ticker returns the CURRENT holder's series for the old dates (GENZ -> a VanEck ETF since 2008: its 2011
    "Genzyme" closes are ~$32 on ~10k shares), and some delisted histories start at 2016-01-04 (BRCM, HAR, LLTC).
So no series is used unless the listing name matches the member's name and the series covers the membership window.
Anything that fails is reported as a gap, never patched.

Budget: Tiingo Starter limits are shared with the production paper cycle, which FAILS CLOSED without Tiingo.
This module uses its own Budget state (HIST_DIR/tiingo_budget) with low caps and refuses to run inside the
production cron windows (21:40, 01:10, 12:20 UTC on weekdays, +-40 min). Raw Tiingo data stays in HIST_DIR (not in
git: licence).
"""
from __future__ import annotations

import csv
import os
import time
from datetime import date, datetime, timedelta, timezone

from . import store
from .ciks import acceptable

BASE = "https://api.tiingo.com"
CAPS = {"hour": int(os.environ.get("HIST_TIINGO_MAX_HOUR", 30)), "day": int(os.environ.get("HIST_TIINGO_MAX_DAY", 400)),
        "symbols_month": int(os.environ.get("HIST_TIINGO_MAX_SYMBOLS", 300)), "bytes_month": 300 << 20}
PROD_WINDOWS_UTC = ((21, 40), (1, 10), (12, 20))   # paper-portfolio.yml cron (weekdays)
QUIET_MIN = 40
# post-delisting tickers that are not the plain 'Q' form; still name-validated like any candidate
ALIASES = {"FRC": ["FRCB"]}
MASTER_URL = "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip"


def in_prod_window(now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    for h, m in PROD_WINDOWS_UTC:
        for day in (-1, 0, 1):
            t = now.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=day)
            # main run Mon-Fri; recoveries Tue-Sat (UTC): treat any weekday-ish day as active, Sunday never
            if t.weekday() == 6 or (h == 21 and t.weekday() == 5):
                continue
            if abs((now - t).total_seconds()) <= QUIET_MIN * 60:
                return True
    return False


def budget():
    from ..tiingo_budget import Budget
    b = Budget(state_dir=store.path("tiingo_budget", "x").parent)
    b.caps = dict(CAPS)
    return b


# ---------------------------------------------------------------- listing master (public file, no API request)
def master(force: bool = False, session=None) -> dict:
    """{TICKER: [{exchange, start, end}]} for USD stocks, from Tiingo's public supported_tickers file"""
    p = store.path("prices", "master.json.gz")
    if not force and store.fresh(p, 7):
        return store.read(p)
    import io
    import zipfile

    import requests
    r = (session or requests).get(MASTER_URL, timeout=120)
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    out: dict = {}
    for row in csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode())):
        if row["assetType"] == "Stock" and row["priceCurrency"] == "USD" and row["startDate"]:
            out.setdefault(row["ticker"].upper(), []).append({"exchange": row["exchange"], "start": row["startDate"], "end": row["endDate"]})
    store.write(p, out)
    return out


def window(ivs: list, start: str = "2009-01-01") -> tuple[str, str | None]:
    """research window of a ticker: first membership day on/after start .. last removal (None = still a member)"""
    s = max(start, min((a or "1900-01-01") for a, _ in ivs))
    ends = [e for _, e in ivs]
    return s, (None if None in ends else max(ends))


def candidates(ticker: str, ivs: list, mst: dict, start: str = "2009-01-01") -> list[str]:
    """Tiingo tickers worth requesting: the ticker itself, then the bankruptcy 'Q' form (SIVB -> SIVBQ), when the
    master lists a listing overlapping the window. An empty list means Tiingo has no candidate (reported as a gap)."""
    s, e = window(ivs, start)
    base = ticker.upper().replace(".", "-")
    out = []
    for t in (base, base + "Q", *ALIASES.get(base, [])):
        if any(x["start"] <= (e or "9999") and (x["end"] or "9999") >= s for x in mst.get(t, [])):
            out.append(t)
    return out


# ---------------------------------------------------------------- API (budgeted)
class Client:
    def __init__(self, session=None, bud=None, sleep=time.sleep, clock=None):
        import requests
        self.s = session or requests
        self.b = bud or budget()
        self.sleep = sleep
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def get(self, path: str, params: dict | None, symbol: str):
        if in_prod_window(self.clock()):
            raise Paused("production Tiingo window")
        why = self.b.allow([symbol])
        if why:
            raise Paused(why)
        key = os.environ.get("TIINGO_API_KEY")
        if not key:
            raise RuntimeError("TIINGO_API_KEY not set")
        r = self.s.get(BASE + path, params=params, timeout=60, headers={"Authorization": f"Token {key}"})
        self.b.record([symbol], len(r.content or b""), r.status_code)
        if r.status_code == 404:
            return None
        if r.status_code == 429:
            self.b.backoff()
            raise Paused("HTTP 429")
        if r.status_code != 200:
            raise RuntimeError(f"tiingo HTTP {r.status_code}")
        return r.json()


class Paused(Exception):
    """budget, rate limit or production window: stop and resume later (nothing is half-written)"""


def fetch(ticker: str, tiingo: str, client: Client, start: str = "2009-01-01") -> dict:
    """meta + daily rows for one candidate, cached forever (delisted history does not change; refresh with force)"""
    p = store.path("prices", f"{tiingo}.json.gz")
    doc = store.read(p)
    if doc is not None:
        return doc
    meta = client.get(f"/tiingo/daily/{tiingo.lower()}", None, tiingo) or {}
    rows = client.get(f"/tiingo/daily/{tiingo.lower()}/prices", {"startDate": start, "format": "json"}, tiingo) or []
    doc = {"tiingo": tiingo, "fetched": date.today().isoformat(),
           "meta": {k: meta.get(k) for k in ("ticker", "name", "startDate", "endDate", "exchangeCode")},
           "rows": [[x["date"][:10], x.get("close"), x.get("adjClose"), x.get("volume"), x.get("divCash", 0.0),
                     x.get("splitFactor", 1.0)] for x in rows]}
    store.write(p, doc)
    return doc


# ---------------------------------------------------------------- validation (pure)
def validate(doc: dict, name: str | None, ivs: list, start: str = "2009-01-01", today: str | None = None) -> dict:
    """verdict for one series against one member: ok / reasons. Never alters the data."""
    today = today or date.today().isoformat()
    s, e = window(ivs, start)
    rows = doc.get("rows") or []
    meta = doc.get("meta") or {}
    reasons, flags = [], []
    sim = acceptable(name, meta.get("name"))
    if not sim:
        reasons.append(f"name mismatch: member {name!r} vs listing {meta.get('name')!r}")
    if not rows:
        reasons.append("no price rows")
        return {"ok": False, "reasons": reasons, "flags": flags, "name_score": sim}
    first, last = rows[0][0], rows[-1][0]
    if _days(s, first) > 10:
        reasons.append(f"history starts {first}, window starts {s}")
    if e and _days(last, e) > 30:
        reasons.append(f"history ends {last}, removal {e}")
    gaps = [(a[0], b[0]) for a, b in zip(rows, rows[1:]) if s <= a[0] <= (e or today) and _days(a[0], b[0]) > 14]
    if gaps:
        flags.append(f"{len(gaps)} gaps > 14 days in window, first {gaps[0]}")
    # stale tail: identical close on zero / missing volume at the end (TWTR 2022-10-28 repeats the prior close)
    tail = 0
    for a, b in zip(reversed(rows[:-1]), reversed(rows)):
        if b[1] == a[1] and not b[3]:
            tail += 1
        else:
            break
    if tail:
        flags.append(f"stale tail: last {tail} rows repeat the prior close with no volume")
    delisted = bool(meta.get("endDate")) and meta["endDate"] < today
    return {"ok": not reasons, "reasons": reasons, "flags": flags, "name_score": round(sim, 3),
            "first": first, "last": last, "last_traded": rows[-1 - tail][0], "delisted": delisted}


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


# ---------------------------------------------------------------- run
def targets(m: dict, start: str = "2009-01-01") -> list[str]:
    """members removed on/after start that are not members today (the survivorship gap), sorted"""
    from .membership import members_on
    cur = set(members_on(m, date.today().isoformat()))
    return sorted(t for t, ivs in m["intervals"].items() if t not in cur and any(e and e > start for _, e in ivs))


def run(m: dict, tickers: list[str], client: Client | None = None, start: str = "2009-01-01", max_symbols: int | None = None) -> dict:
    """download + validate; resumable. Returns {ticker: verdict} and saves it as prices/verdicts.json.gz"""
    mst = master()
    vp = store.path("prices", "verdicts.json.gz")
    verdicts = store.read(vp) or {}
    client = client or Client()
    new = 0
    try:
        for t in tickers:
            if verdicts.get(t, {}).get("final") and (verdicts[t].get("ok") or verdicts[t].get("tried")):
                continue
            ivs = m["intervals"][t]
            cands = candidates(t, ivs, mst, start)
            if not cands:
                verdicts[t] = {"final": True, "ok": False, "reasons": ["no overlapping Tiingo listing (master file)"]}
                continue
            tried = []
            for c in cands:
                cached = store.path("prices", f"{c}.json.gz").exists()
                if not cached:
                    if max_symbols is not None and new >= max_symbols:
                        raise Paused("max_symbols for this run")
                    new += 1
                v = validate(fetch(t, c, client, start), m["names"].get(t), ivs, start) | {"tiingo": c}
                tried.append(v)
                if v["ok"]:
                    break
            best = next((v for v in tried if v["ok"]), tried[-1])
            verdicts[t] = best | {"final": True, "tried": [v["tiingo"] for v in tried]}
    except Paused as e:
        verdicts["_paused"] = {"reason": str(e), "at": datetime.now(timezone.utc).isoformat(timespec="minutes")}
    else:
        verdicts.pop("_paused", None)
    store.write(vp, verdicts)
    return verdicts


def summary(verdicts: dict) -> dict:
    v = {k: x for k, x in verdicts.items() if not k.startswith("_")}
    reasons: dict = {}
    for x in v.values():
        for r in x.get("reasons", []):
            k = r.split(":")[0] if ":" in r else r.split(" ")[0] + " " + r.split(" ")[1]
            reasons[k] = reasons.get(k, 0) + 1
    return {"done": len(v), "ok": sum(1 for x in v.values() if x.get("ok")),
            "ok_with_flags": sum(1 for x in v.values() if x.get("ok") and x.get("flags")),
            "failed_by_reason": reasons, "paused": verdicts.get("_paused")}
