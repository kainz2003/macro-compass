"""Point-in-time market data for the autopilot: only bars that were final at the decision time are visible.

A daily bar dated D is FINAL when the file was retrieved after the New York close on D (16:00 America/New_York plus
15 minutes). Intraday runs therefore never treat a partial bar as a close. All prices are Yahoo Finance end-of-day or
delayed (never real-time) and are labelled as such.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
SOURCE = "Yahoo Finance (via yfinance; unofficial); daily bars end-of-day, intraday quotes delayed ~15 minutes"


def close_utc(d: str) -> datetime:
    return datetime.combine(datetime.fromisoformat(d).date(), time(16, 15), NY).astimezone(timezone.utc)


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class PriceBook:
    """bars as known at `now` (UTC); optionally capped at `asof_date` for historical replays"""

    def __init__(self, docs: Path, symbols: list[str], now: datetime, asof_date: str | None = None):
        self.now, self.bars, self.div, self.meta, self.splits = now, {}, {}, {}, {}
        for s in symbols:
            p = Path(docs) / "market/prices" / f"{s.replace('/', '_')}.json"
            if not p.exists():
                continue
            d = json.loads(p.read_text())
            got = _ts(d.get("retrieved_at") or "1970-01-01T00:00:00Z")
            known_at = now if asof_date else min(got, now)      # replays: the file was retrieved after the replayed day
            rows = [b for b in d.get("bars", []) if b[4] is not None and close_utc(b[0]) <= known_at and (asof_date is None or b[0] <= asof_date)]
            # an open is usable once the session started; keep the partial bar separately for execution at the open only
            part = [b for b in d.get("bars", []) if b[1] is not None and close_utc(b[0]) > known_at and b[0] <= known_at.astimezone(NY).date().isoformat()
                    and datetime.combine(datetime.fromisoformat(b[0]).date(), time(9, 35), NY).astimezone(timezone.utc) <= known_at
                    and (asof_date is None or b[0] <= asof_date)]
            self.bars[s] = rows
            self.div[s] = [x for x in d.get("dividends", []) if rows and x[0] <= rows[-1][0]]
            self.splits[s] = [(x[0], float(x[1])) for x in d.get("splits", []) if rows and x[0] <= rows[-1][0]]
            self.meta[s] = {"retrieved_at": d.get("retrieved_at"), "partial_open": part[-1] if part else None}

    def has(self, s: str) -> bool:
        return bool(self.bars.get(s))

    def last_date(self, s: str) -> str | None:
        return self.bars[s][-1][0] if self.has(s) else None

    def close(self, s: str, d: str | None = None) -> float | None:
        rows = self.bars.get(s) or []
        if d is None:
            return rows[-1][4] if rows else None
        for b in reversed(rows):
            if b[0] <= d:
                return b[4]
        return None

    def open_after(self, s: str, d: str) -> tuple[str, float] | None:
        """first session open strictly after date d (final bar, or today's started session)"""
        for b in self.bars.get(s) or []:
            if b[0] > d and b[1]:
                return b[0], float(b[1])
        po = (self.meta.get(s) or {}).get("partial_open")
        if po and po[0] > d:
            return po[0], float(po[1])
        return None

    def closes(self, s: str, n: int | None = None) -> list[tuple[str, float]]:
        rows = [(b[0], b[4]) for b in self.bars.get(s) or []]
        return rows[-n:] if n else rows

    def total_return_index(self, s: str) -> list[tuple[str, float]]:
        """close with dividends reinvested on the ex-date (from the stored dividend events)"""
        divs = dict(self.div.get(s) or [])
        out, idx, prev = [], 1.0, None
        for d, c in self.closes(s):
            if prev:
                idx *= (c + divs.get(d, 0.0)) / prev
            out.append((d, idx))
            prev = c
        return out

    def adv_value(self, s: str, n: int = 20) -> float | None:
        rows = (self.bars.get(s) or [])[-n:]
        v = [b[4] * b[6] for b in rows if b[6]]
        return sum(v) / len(v) if v else None

    def dividends_between(self, s: str, after: str, upto: str) -> list[tuple[str, float]]:
        return [(d, a) for d, a in self.div.get(s, []) if after < d <= upto]

    def vol(self, s: str, n: int = 63) -> float | None:
        c = [x for _, x in self.closes(s, n + 1)]
        if len(c) < n // 2:
            return None
        r = [math.log(b / a) for a, b in zip(c, c[1:]) if a and b]
        m = sum(r) / len(r)
        return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1) * 252)


def trading_days_between(a: str, b: str) -> int:
    """NYSE sessions strictly after a, up to and including b (holidays and weekends excluded)"""
    from .sessions import sessions_between
    return len(sessions_between(a, b))


def freshness(docs: Path, now: datetime) -> list[dict]:
    """last update, source and status of every input the autopilot uses"""
    def gen(path, *keys):
        try:
            d = json.loads((Path(docs) / path).read_text())
            for k in keys:
                d = d.get(k) if isinstance(d, dict) else None
            return d
        except Exception:  # noqa: BLE001
            return None
    rows = [("Market quotes", "market/quotes.json", ("meta", "generated"), "Yahoo Finance (delayed / end-of-day)", 1),
            ("News", "news.json", ("meta", "generated"), "RSS + Yahoo news", 1),
            ("Macro forecasts", "forecasts.json", ("meta", "generated"), "IMF / OECD / BIS (revised)", 3),
            ("Point-in-time macro", "research/pit/macro.json", ("meta", "generated"), "FRED / ALFRED / ECB / StatCan / ONS / BIS", 3),
            ("Equity forecasts", "equity_forecasts.json", ("meta", "generated"), "model (validated) or baseline", 7),
            ("Model governance", "research/governance.json", ("generated",), "walk-forward tests", 35),
            ("Signal research", "research/signal_research.json", ("generated",), "walk-forward tests", 35)]
    out = []
    for name, path, keys, src, max_age in rows:
        g = gen(path, *keys)
        age = None
        if g:
            try:
                age = (now - _ts(g if "T" in g else g + "T00:00:00Z")).total_seconds() / 86400
            except ValueError:
                age = None
        out.append({"input": name, "last_update": g, "source": src, "age_days": None if age is None else round(age, 2),
                    "status": "missing" if g is None else "stale" if age is not None and age > max_age else "fresh"})
    return out
