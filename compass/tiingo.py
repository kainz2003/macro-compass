"""Tiingo live checks for the owner's console (values are printed, never written to the repository).

  python -m compass.tiingo test                    authentication (/api/test) and rate-limit headers
  python -m compass.tiingo quote AAPL SPY MSFT     real-time consolidated top-of-book (one batched request)
  python -m compass.tiingo intraday AAPL [5min]    today's intraday bars (consolidated, IEX fallback)
  python -m compass.tiingo history AAPL 2026-01-01 EOD bars;   actions AAPL 2020-01-01  splits and dividends
  python -m compass.tiingo usage                   request / symbol / bandwidth budget
  python -m compass.tiingo smoke                   all of the above on AAPL, SPY, MSFT, QQQ (about 8 requests)
Needs TIINGO_API_KEY in the environment (PowerShell: $env:TIINGO_API_KEY = "..."; never in source files).
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta

from .autopilot.crosscheck import auth_check
from .providers import REGISTRY, ProviderUnavailable
from .tiingo_budget import BUDGET


def smoke() -> dict:
    T, out = REGISTRY["tiingo"], {}
    out["auth"] = auth_check()
    if not out["auth"].get("ok"):
        return out
    q = T.realtime(["AAPL", "SPY", "MSFT", "QQQ", "SHOP.TO"])
    out["realtime"] = {s: {k: v.get(k) for k in ("price", "bid", "ask", "spread", "bid_size", "ask_size", "volume", "time_utc", "data_type", "reason", "fields_returned")}
                       for s, v in q.items()}
    d0 = (date.today() - timedelta(days=10)).isoformat()
    out["eod_bars_AAPL"] = len(T.daily("AAPL", d0))
    out["intraday_bars_AAPL"] = len(T.intraday("AAPL", (date.today() - timedelta(days=3)).isoformat()))
    out["actions_AAPL_since_2020"] = T.corporate_actions("AAPL", "2020-01-01")[:3]
    out["cache_check_no_new_request"] = BUDGET.load()["hour"]
    T.realtime(["AAPL", "SPY", "MSFT", "QQQ"])
    out["cache_check_no_new_request"] = BUDGET.load()["hour"] == out["cache_check_no_new_request"]
    out["usage"] = BUDGET.report()
    return out


def main(argv=None) -> int:
    a = list(argv if argv is not None else sys.argv[1:]) or ["usage"]
    T = REGISTRY["tiingo"]
    try:
        if a[0] == "test":
            r = auth_check()
        elif a[0] == "quote":
            r = T.realtime(a[1:] or ["AAPL"])
        elif a[0] == "intraday":
            r = T.intraday(a[1], date.today().isoformat(), a[2] if len(a) > 2 else "5min")[-20:]
        elif a[0] == "history":
            r = T.daily(a[1], a[2] if len(a) > 2 else (date.today() - timedelta(days=30)).isoformat())
        elif a[0] == "actions":
            r = T.corporate_actions(a[1], a[2] if len(a) > 2 else "2015-01-01")
        elif a[0] == "smoke":
            r = smoke()
        else:
            r = BUDGET.report()
    except ProviderUnavailable as e:
        r = {"ok": False, "reason": "; ".join(e.tried)}
    print(json.dumps(r, indent=1, default=str))
    return 0 if not (isinstance(r, dict) and r.get("ok") is False) else 1


if __name__ == "__main__":
    raise SystemExit(main())
