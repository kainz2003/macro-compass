"""NYSE trading sessions: weekends, exchange holidays (with weekend observance), Good Friday, one-off closures and
early (13:00) closes, following NYSE holiday practice:
  * a holiday on Saturday is observed on Friday, EXCEPT New Year's Day (no Friday closure in the old year);
  * a holiday on Sunday is observed on Monday;
  * Juneteenth from 2022; early close at 13:00 New York on July 3 (when a session and July 4 is a weekday), the day
    after Thanksgiving and December 24 (when a session).
Ad hoc closures (national days of mourning, weather) are listed explicitly and must be added when announced.
The schedule itself runs in UTC; session closes are converted with zoneinfo, so daylight-saving changes are handled.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
AD_HOC_CLOSED = {"2012-10-29": "Hurricane Sandy", "2012-10-30": "Hurricane Sandy", "2018-12-05": "National day of mourning (G. H. W. Bush)",
                 "2025-01-09": "National day of mourning (J. Carter)"}


def _easter(y: int) -> date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mo = (h + l - 7 * m + 114) // 31
    return date(y, mo, (h + l - 7 * m + 114) % 31 + 1)


def _nth(y, m, wd, n):          # n-th weekday (0=Mon) of a month; n=-1 last
    if n > 0:
        d = date(y, m, 1)
        return d + timedelta(days=(wd - d.weekday()) % 7 + 7 * (n - 1))
    d = date(y, m + 1, 1) - timedelta(days=1) if m < 12 else date(y, 12, 31)
    return d - timedelta(days=(d.weekday() - wd) % 7)


def _observed(d: date, new_year: bool = False) -> date | None:
    if d.weekday() == 5:
        return None if new_year else d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


@lru_cache(maxsize=64)
def holidays(y: int) -> dict[str, str]:
    h = {}
    for d, name in ((_observed(date(y, 1, 1), True), "New Year's Day"), (_nth(y, 1, 0, 3), "Martin Luther King Jr. Day"),
                    (_nth(y, 2, 0, 3), "Washington's Birthday"), (_easter(y) - timedelta(days=2), "Good Friday"),
                    (_nth(y, 5, 0, -1), "Memorial Day"), (_observed(date(y, 6, 19)) if y >= 2022 else None, "Juneteenth"),
                    (_observed(date(y, 7, 4)), "Independence Day"), (_nth(y, 9, 0, 1), "Labor Day"),
                    (_nth(y, 11, 3, 4), "Thanksgiving Day"), (_observed(date(y, 12, 25)), "Christmas Day")):
        if d:
            h[d.isoformat()] = name
    for k, v in AD_HOC_CLOSED.items():
        if k.startswith(str(y)):
            h[k] = v
    return h


def is_session(d: date | str) -> bool:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d.weekday() < 5 and d.isoformat() not in holidays(d.year)


def early_close(d: date | str) -> bool:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    if not is_session(d):
        return False
    tg = _nth(d.year, 11, 3, 4)
    return d == tg + timedelta(days=1) or (d.month, d.day) == (12, 24) or ((d.month, d.day) == (7, 3) and date(d.year, 7, 4).weekday() not in (5, 6))


def close_time_utc(d: date | str) -> datetime:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return datetime.combine(d, time(13, 0) if early_close(d) else time(16, 0), NY).astimezone(timezone.utc)


def sessions_between(a: str, b: str) -> list[str]:
    """sessions strictly after a, up to and including b"""
    d, end, out = date.fromisoformat(a) + timedelta(days=1), date.fromisoformat(b), []
    while d <= end:
        if is_session(d):
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def last_completed_session(now: datetime, settle_minutes: int = 15) -> str:
    """most recent session whose close (+ settle time for final bars) is at or before `now`"""
    d = now.astimezone(NY).date()
    while True:
        if is_session(d) and close_time_utc(d) + timedelta(minutes=settle_minutes) <= now:
            return d.isoformat()
        d -= timedelta(days=1)
