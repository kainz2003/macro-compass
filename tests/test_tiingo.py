"""Tiingo provider: auth handling, real-time normalisation, batching, caching, budget caps, symbols, timestamps,
EOD / intraday / corporate actions and cross-check compatibility. Fake HTTP session (no network, no key needed)."""
import json

import pytest

from compass import providers as P
from compass import tiingo_budget as TB


class R:
    def __init__(self, code, data):
        self.status_code, self._d = code, data
        self.content = json.dumps(data).encode()

    def json(self):
        return self._d


class S:
    def __init__(self, handler):
        self.calls, self.h = [], handler

    def get(self, url, params=None, timeout=None, headers=None):
        assert headers["Authorization"].startswith("Token ") and "sekret" not in url and "sekret" not in json.dumps(params)
        self.calls.append((url, params))
        return self.h(url, params or {})


RT = [{"ticker": "aapl", "timestamp": "2026-12-14T15:30:01.123456789-05:00", "tngoLast": 250.1, "last": 250.12, "bidPrice": 250.1,
       "askPrice": 250.14, "bidSize": 100, "askSize": 200, "open": 249.0, "high": 251.0, "low": 248.5, "prevClose": 248.0, "volume": 1.2e7},
      {"ticker": "spy", "timestamp": "2026-12-14T20:30:01+00:00", "tngoLast": 705.0, "bidPrice": None, "askPrice": None, "volume": 5e7}]


@pytest.fixture
def T(tmp_path, monkeypatch):
    monkeypatch.setenv("TIINGO_API_KEY", "sekret")
    clock = {"t": 1_800_000_000.0}
    b = TB.Budget(tmp_path / "tg", now=lambda: clock["t"])
    monkeypatch.setattr(TB, "BUDGET", b)
    t = P.REGISTRY["tiingo"]
    t._clock, t._b = clock, b
    return t


def test_realtime_batched_normalised_and_cached(T):
    s = S(lambda url, p: R(200, RT))
    q = T.realtime(["AAPL", "spy", "SHOP.TO", "^GSPC"], session=s)
    assert len(s.calls) == 1 and s.calls[0][0].endswith("/tiingo/equity/intraday") and s.calls[0][1]["tickers"] == "aapl,spy"
    a = q["AAPL"]
    assert a["price"] == 250.1 and a["bid"] == 250.1 and a["ask"] == 250.14 and a["bid_size"] == 100 and a["ask_size"] == 200
    assert a["spread"] == pytest.approx(0.04) and a["spread_bps"] == pytest.approx(0.04 / 250.12 * 1e4)
    assert a["time_utc"] == "2026-12-14T20:30:01.123456Z" and a["data_type"] == "real-time" and a["volume"] == 1.2e7
    assert q["SPY"]["spread"] is None and q["SPY"]["price"] == 705.0                     # bid/ask may be null: never invented
    assert q["SHOP.TO"]["data_type"] == "unavailable" and q["^GSPC"]["data_type"] == "unavailable"
    T.realtime(["AAPL", "SPY"], session=s)
    assert len(s.calls) == 1                                                              # served from the cache (dedup)
    T._clock["t"] += T.RT_TTL + 1
    T.realtime(["AAPL", "SPY"], session=s)
    assert len(s.calls) == 2


def test_budget_caps_429_and_symbols(T, monkeypatch):
    T._b.caps.update(hour=2)
    s = S(lambda url, p: R(200, RT))
    T.realtime(["AAPL"], session=s)
    T._clock["t"] += 100
    T.realtime(["MSFT"], session=s)
    T._clock["t"] += 100
    q = T.realtime(["QQQ"], session=s)
    assert len(s.calls) == 2 and "hourly cap" in q["QQQ"]["reason"]
    T._clock["t"] += 3600
    s429 = S(lambda url, p: R(429, {}))
    assert "429" in T.realtime(["IWM"], session=s429)["IWM"]["reason"]
    assert "paused" in T.realtime(["IWM"], session=s429)["IWM"]["reason"] and len(s429.calls) == 1
    T._clock["t"] += 3600
    T._b.caps.update(hour=45, symbols_month=2)
    assert "unique-symbol cap" in T.realtime(["XLE", "XLF", "XLK"], session=s)["XLE"]["reason"]
    rep = T._b.report()
    assert rep["errors_month"] == {"429": 1} and "/" in rep["hour"]


def test_auth_failure_is_reported_not_raised(T):
    q = T.realtime(["AAPL"], session=S(lambda url, p: R(401, {"detail": "invalid token"})))
    assert q["AAPL"]["data_type"] == "unavailable" and "401" in q["AAPL"]["reason"]


def test_missing_key(monkeypatch):
    monkeypatch.delenv("TIINGO_API_KEY", raising=False)
    with pytest.raises(P.ProviderUnavailable):
        P.REGISTRY["tiingo"].daily("AAPL", "2026-01-01")


def test_symbols_and_timestamps():
    sym = P.TiingoProvider.symbol
    assert sym("BRK.B") == "brk-b" and sym("aapl") == "aapl" and sym("RY.TO") is None and sym("7203.T") is None and sym("CL=F") is None
    assert P.norm_ts(1_765_000_000) == "2025-12-06T05:46:40Z" and P.norm_ts(1_765_000_000_000) == "2025-12-06T05:46:40Z"
    assert P.norm_ts("2026-12-14T10:00:00") == "2026-12-14T10:00:00Z" and P.norm_ts("bad") is None


def test_eod_actions_intraday_and_crosscheck_compat(T, monkeypatch):
    eod = [{"date": "2026-12-10T00:00:00.000Z", "open": 1, "high": 2, "low": 1, "close": 2, "volume": 10, "adjClose": 2, "splitFactor": 1.0, "divCash": 0.0},
           {"date": "2026-12-11T00:00:00.000Z", "open": 1, "high": 2, "low": 1, "close": 1, "volume": 10, "adjClose": 1, "splitFactor": 2.0, "divCash": 0.25}]
    bars = [{"date": "2026-12-11T14:35:00.000Z", "open": 1, "high": 1, "low": 1, "close": 1, "volume": 5}]

    def h(url, p):
        if "/tiingo/daily/" in url:
            return R(200, eod)
        if url.endswith("/tiingo/equity/intraday/aapl/prices"):
            return R(404, {})                                                          # consolidated history not entitled
        return R(200, bars)
    s = S(h)
    d = T.daily("AAPL", "2026-12-01", session=s)
    assert d[1]["split_factor"] == 2.0 and d[0]["date"] == "2026-12-10" and {"date", "close", "adj_close", "split_factor", "dividend"} <= set(d[0])
    acts = T.corporate_actions("AAPL", "2026-12-01")                                    # cached EOD response, no new request
    assert acts == [{"date": "2026-12-11", "type": "split", "ratio": 2.0}, {"date": "2026-12-11", "type": "dividend", "amount": 0.25}]
    ib = T.intraday("AAPL", "2026-12-11", session=s)
    assert ib[0]["feed"] == "IEX" and ib[0]["time_utc"] == "2026-12-11T14:35:00Z"
    assert sum(1 for u, _ in s.calls if "/tiingo/daily/" in u) == 1
    from compass.autopilot import crosscheck as X
    import requests
    monkeypatch.setattr(requests, "get", s.get)
    rows, errs = X.fetch(["AAPL"], "2026-12-11", provider=T)                            # existing EOD cross-check path still works
    assert rows["AAPL"][-1]["close"] == 1 and not errs
