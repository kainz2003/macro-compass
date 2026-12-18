"""Historical S&P 500 membership rebuilt backwards from today's list and the dated changes table on Wikipedia.

METHOD  start from the current constituents; walk the changes newest -> oldest; before a change dated d the set is
        (set - added) | removed. Each ticker gets [start, end) intervals (end None = still a member).
LIMITS  Wikipedia's changes table is known to be incomplete (it lists ~420 changes since 1994, while S&P makes about
        20-25 a year). Missing records show up as member-count drift away from 500 (503-505 with dual share classes)
        going back in time, and as reverse-walk conflicts (removing a ticker that is not in the set). Both are
        reported in `quality`; a date range whose count drifts beyond tolerance must not be used as a clean
        survivorship-free universe. Ticker reuse (e.g. a symbol later given to another company) is not resolved here:
        names are kept so ciks.py can resolve the right issuer.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from io import StringIO

from . import store

CURRENT_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
CHANGES_URL = "https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500"
UA = {"User-Agent": "macro-compass-research/1.0 (historical research; python-requests)"}
COUNT_TOL = 8                 # |members - 503| beyond this flags a date as unreliable
# Ticker changes of the SAME issuer, which the changes table does not record (old -> new; chains are followed).
# Curated from the reverse-walk conflicts; extend it when `quality.conflicts` shows an "added ticker not a member".
RENAMES = {"FB": "META", "PCLN": "BKNG", "FLT": "CPAY", "RE": "EG", "CDAY": "DAY", "KORS": "CPRI", "DLPH": "APTV",
           "HRS": "LHX", "COG": "CTRA", "JEC": "J", "LUK": "JEF", "TSO": "ANDV", "WLP": "ANTM", "ANTM": "ELV",
           "IR": "TT"}


def _norm_ticker(t) -> str | None:
    if t is None or (isinstance(t, float) and t != t):
        return None
    t = re.sub(r"\[.*?\]", "", str(t)).strip().upper().replace(".", "-")
    return t or None


def _date(s) -> str | None:
    s = re.sub(r"\[.*?\]", "", str(s)).strip()
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def fetch_tables(session=None) -> tuple[list[dict], list[dict]]:
    import pandas as pd
    import requests
    get = (session or requests).get
    cur = pd.read_html(StringIO(get(CURRENT_URL, headers=UA, timeout=40).text))[0]
    current = [{"ticker": _norm_ticker(r["Symbol"]), "name": str(r["Security"]), "cik": int(r["CIK"]) if str(r["CIK"]).isdigit() else None,
                "sector": str(r["GICS Sector"]), "date_added": str(r.get("Date added") or "") or None}
               for _, r in cur.iterrows()]
    ch = max(pd.read_html(StringIO(get(CHANGES_URL, headers=UA, timeout=40).text)), key=len)
    ch.columns = [" ".join(dict.fromkeys(c)) if isinstance(c, tuple) else c for c in ch.columns]
    col = lambda *k: next(c for c in ch.columns if all(x.lower() in c.lower() for x in k))  # noqa: E731
    changes = []
    for _, r in ch.iterrows():
        d = _date(r[col("effective")])
        if not d:
            continue
        changes.append({"date": d, "added": _norm_ticker(r[col("added", "ticker")]), "added_name": _clean(r[col("added", "security")]),
                        "removed": _norm_ticker(r[col("removed", "ticker")]), "removed_name": _clean(r[col("removed", "security")]),
                        "reason": _clean(r[col("reason")])})
    return current, changes


def _clean(x):
    if x is None or (isinstance(x, float) and x != x):
        return None
    return re.sub(r"\[.*?\]", "", str(x)).strip() or None


def rebuild(current: list[dict], changes: list[dict], today: str | None = None) -> dict:
    """Pure function: membership intervals + quality report from the two tables."""
    today = today or date.today().isoformat()
    future = [c for c in changes if c["date"] > today]
    chg = sorted((c for c in changes if c["date"] <= today), key=lambda c: c["date"], reverse=True)
    members = {c["ticker"] for c in current if c["ticker"]}
    # undo announced-but-not-yet-effective changes that Wikipedia already applied to the current list
    for c in sorted(future, key=lambda c: c["date"], reverse=True):
        if c["added"]:
            members.discard(c["added"])
        if c["removed"]:
            members.add(c["removed"])
    names = {c["ticker"]: c["name"] for c in current if c["ticker"]}
    end: dict[str, str | None] = {t: None for t in members}
    intervals: dict[str, list] = {}
    conflicts, counts, aliases = [], [(today, len(members))], {}
    for c in chg:
        a, r, d = c["added"], c["removed"], c["date"]
        if a:
            t, seen = a, set()
            while t not in members and t in RENAMES and t not in seen:
                seen.add(t)
                t = RENAMES[t]
            if t != a and t in members:
                aliases.setdefault(t, []).append(a)
            if t in members:
                members.discard(t)
                intervals.setdefault(t, []).append([d, end.pop(t, None)])
            else:
                conflicts.append({"date": d, "issue": "added ticker not a member after the change", "ticker": a})
            names.setdefault(a, c.get("added_name"))
        if r:
            if r in members:
                conflicts.append({"date": d, "issue": "removed ticker already a member before the change", "ticker": r})
            members.add(r)
            end[r] = d
            names.setdefault(r, c.get("removed_name"))
        counts.append((d, len(members)))
    first = chg[-1]["date"] if chg else today
    for t in members:                                    # members before the oldest recorded change: start unknown
        intervals.setdefault(t, []).append([None, end.get(t)])
    for t in intervals:
        intervals[t].sort(key=lambda iv: iv[0] or "")
    bad = [(d, n) for d, n in counts if abs(n - 503) > COUNT_TOL]
    yearly = {}
    for d, n in counts:
        yearly.setdefault(d[:4], []).append(n)
    return {"as_of": today, "oldest_change": first, "n_changes_used": len(chg), "n_future_changes": len(future),
            "intervals": intervals, "names": names, "aliases": aliases,
            "quality": {"conflicts": conflicts, "count_min": min(n for _, n in counts), "count_max": max(n for _, n in counts),
                        "dates_outside_tolerance": len(bad), "first_bad_date": max((d for d, _ in bad), default=None),
                        "count_by_year": {y: [min(v), max(v)] for y, v in sorted(yearly.items())},
                        "changes_by_year": _per_year(chg)}}


def _per_year(chg):
    out = {}
    for c in chg:
        out[c["date"][:4]] = out.get(c["date"][:4], 0) + 1
    return dict(sorted(out.items()))


def members_on(m: dict, d: str) -> list[str]:
    """Tickers that were members on date d (start <= d < end); intervals with unknown start count from the oldest
    recorded change, and dates before that are refused rather than guessed."""
    if d < m["oldest_change"]:
        raise ValueError(f"{d} is before the oldest recorded change {m['oldest_change']}: membership unknown")
    return sorted(t for t, ivs in m["intervals"].items() if any((s or "") <= d and (e is None or d < e) for s, e in ivs))


def ever_members(m: dict, start: str, end: str) -> list[str]:
    return sorted(t for t, ivs in m["intervals"].items() if any((s or "") < end and (e is None or e > start) for s, e in ivs))


def build(force: bool = False) -> dict:
    p = store.path("membership", "sp500.json.gz")
    if not force and store.fresh(p, 7):
        return store.read(p)
    current, changes = fetch_tables()
    m = rebuild(current, changes)
    m["current"] = current
    m["changes"] = changes
    store.write(p, m)
    return m
