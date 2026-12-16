"""Tiingo request budget, usage monitoring and response cache (shared by every Tiingo call in Python).

Starter-plan limits (Tiingo pricing, Dec 2026): 50 requests/hour, 1,000/day, 500 unique symbols/month, 1 GB/month.
Soft caps leave headroom for the paper portfolio's scheduled EOD cross-check (~50 requests a day):
    TIINGO_MAX_HOUR (45), TIINGO_MAX_DAY (900), TIINGO_MAX_SYMBOLS (450), TIINGO_MAX_BYTES (900 MB).
A request that would exceed a cap is refused before it is sent (callers fall back to Yahoo, labelled). An HTTP 429
blocks further requests until the next hour.

State and cache live OUTSIDE the repository (Tiingo data may not be redistributed): TIINGO_STATE_DIR, default
~/.cache/macro-compass/tiingo. usage.json holds counters and symbol names only; cache.json holds raw responses for
their TTL and is pruned on write. In GitHub Actions the directory is the runner's temporary home: nothing is committed.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

LIMITS = {"hour": 50, "day": 1000, "symbols_month": 500, "bytes_month": 1 << 30}


def _cap(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Budget:
    def __init__(self, state_dir: Path | None = None, now=time.time):
        self.dir = Path(state_dir or os.environ.get("TIINGO_STATE_DIR") or Path.home() / ".cache/macro-compass/tiingo")
        self.now = now
        self.caps = {"hour": _cap("TIINGO_MAX_HOUR", 45), "day": _cap("TIINGO_MAX_DAY", 900),
                     "symbols_month": _cap("TIINGO_MAX_SYMBOLS", 450), "bytes_month": _cap("TIINGO_MAX_BYTES", 900 << 20)}
        self._cache: dict | None = None

    # ---- usage
    def _keys(self):
        t = datetime.fromtimestamp(self.now(), timezone.utc)
        return t.strftime("%Y-%m-%dT%H"), t.strftime("%Y-%m-%d"), t.strftime("%Y-%m")

    def load(self) -> dict:
        p = self.dir / "usage.json"
        try:
            u = json.loads(p.read_text())
        except (OSError, ValueError):
            u = {}
        h, d, m = self._keys()
        if u.get("hour_key") != h:
            u.update(hour_key=h, hour=0)
        if u.get("day_key") != d:
            u.update(day_key=d, day=0)
        if u.get("month_key") != m:
            u.update(month_key=m, symbols=[], bytes=0, errors={})
        u.setdefault("errors", {})
        return u

    def save(self, u: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / "usage.json.tmp"
        tmp.write_text(json.dumps(u, indent=1))
        tmp.replace(self.dir / "usage.json")

    def allow(self, symbols: list[str]) -> str | None:
        """None if the request may be sent, else the reason it is refused"""
        u = self.load()
        if u.get("blocked_hour") == u["hour_key"]:
            return "HTTP 429 received this hour: paused until the next hour"
        if u["hour"] + 1 > self.caps["hour"]:
            return f"hourly cap {self.caps['hour']} reached (plan limit {LIMITS['hour']})"
        if u["day"] + 1 > self.caps["day"]:
            return f"daily cap {self.caps['day']} reached (plan limit {LIMITS['day']})"
        new = set(symbols) - set(u["symbols"])
        if len(u["symbols"]) + len(new) > self.caps["symbols_month"]:
            return f"monthly unique-symbol cap {self.caps['symbols_month']} would be exceeded by {len(new)} new symbol(s) (plan limit {LIMITS['symbols_month']})"
        if u["bytes"] > self.caps["bytes_month"]:
            return f"monthly bandwidth cap {self.caps['bytes_month'] >> 20} MB reached"
        return None

    def record(self, symbols: list[str], nbytes: int, status: int) -> None:
        u = self.load()
        u["hour"] += 1
        u["day"] += 1
        u["bytes"] += int(nbytes or 0)
        if status == 200:
            u["symbols"] = sorted(set(u["symbols"]) | set(symbols))
        else:
            u["errors"][str(status)] = u["errors"].get(str(status), 0) + 1
        u["last_request_utc"] = datetime.fromtimestamp(self.now(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.save(u)

    def backoff(self) -> None:
        u = self.load()
        u["blocked_hour"] = u["hour_key"]
        self.save(u)

    def report(self) -> dict:
        u = self.load()
        return {"hour": f"{u['hour']}/{self.caps['hour']}", "day": f"{u['day']}/{self.caps['day']}",
                "unique_symbols_month": f"{len(u['symbols'])}/{self.caps['symbols_month']}", "mb_month": round(u["bytes"] / 2 ** 20, 2),
                "errors_month": u["errors"], "last_request_utc": u.get("last_request_utc"), "plan_limits": LIMITS, "state_dir": str(self.dir)}

    # ---- response cache (deduplicates identical requests inside their TTL)
    def _c(self) -> dict:
        if self._cache is None:
            try:
                self._cache = json.loads((self.dir / "cache.json").read_text())
            except (OSError, ValueError):
                self._cache = {}
        return self._cache

    def cache_get(self, key: str, ttl: int):
        e = self._c().get(key)
        return e if e and self.now() - e["at"] < ttl else None

    def cache_put(self, key: str, data) -> None:
        c = self._c()
        now = self.now()
        c[key] = {"at": now, "data": data}
        for k in [k for k, v in c.items() if now - v["at"] > 6 * 3600]:
            del c[k]
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "cache.json").write_text(json.dumps(c))


BUDGET = Budget()
