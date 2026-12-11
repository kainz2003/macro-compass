"""Central Yahoo Finance (yfinance) client: one place for request pacing, retries, caching, logging and source metadata.

Every Yahoo call in the platform goes through `CLIENT` (fetchers.fetch_earnings_yf, fetchers.fetch_fundamentals and
compass.market use it), so the same symbol is not requested twice within a cache TTL, no two requests are closer than
`min_interval` seconds, and failures are retried with backoff and then reported instead of raised.

Data are Yahoo's: unofficial, delayed or end-of-day, not verified. yfinance's own notice: the Yahoo Finance API is
intended for personal use only. Values are labelled `source: "Yahoo Finance"` with a retrieval timestamp; they never
replace SEC-verified statements.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

log = logging.getLogger("compass.yahoo")
SOURCE = "Yahoo Finance (via yfinance; unofficial, delayed/end-of-day, not verified)"
TTL = {"history": 3 * 3600, "quote": 15 * 60, "profile": 20 * 3600, "news": 2 * 3600, "options": 6 * 3600, "calendar": 3600,
       "earnings": 6 * 3600}


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def num(v):
    """float or None. NaN/inf/garbage -> None; never 0."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def frame_records(df, limit: int | None = None, index_name: str | None = None) -> list[dict]:
    """DataFrame -> JSON-safe records (timestamps ISO, NaN -> None)."""
    if df is None or getattr(df, "empty", True):
        return []
    d = df.reset_index() if index_name or not isinstance(df.index, pd.RangeIndex) else df
    out = []
    for r in d.head(limit).to_dict("records") if limit else d.to_dict("records"):
        rec = {}
        for k, v in r.items():
            if isinstance(v, (pd.Timestamp, datetime)):
                rec[str(k)] = pd.Timestamp(v).isoformat()
            elif isinstance(v, (int, float)) or hasattr(v, "item"):
                rec[str(k)] = num(v) if not isinstance(v, bool) else bool(v)
            elif v is None or (isinstance(v, float) and math.isnan(v)):
                rec[str(k)] = None
            else:
                rec[str(k)] = str(v)
        out.append(rec)
    return out


class YahooClient:
    def __init__(self, cache_dir: str | Path | None = None, min_interval: float = 0.35, tries: int = 3,
                 ticker_factory=None, download=None, calendars=None, clock=time.monotonic, sleep=time.sleep):
        self.cache_dir = Path(cache_dir or os.environ.get("YAHOO_CACHE_DIR") or "research/cache/yahoo")
        self.min_interval, self.tries = min_interval, tries
        self._ticker, self._download, self._calendars = ticker_factory, download, calendars
        self.clock, self.sleep = clock, sleep
        self._last = -1e9
        self._lock = threading.Lock()
        self.stats = {"requests": 0, "cache_hits": 0, "retries": 0, "failures": 0}

    # ---------------------------------------------------------------- plumbing
    def _yf(self):
        import yfinance as yf
        return yf

    def ticker(self, symbol: str):
        return (self._ticker or self._yf().Ticker)(symbol)

    def _pace(self):
        with self._lock:
            wait = self.min_interval - (self.clock() - self._last)
            if wait > 0:
                self.sleep(wait)
            self._last = self.clock()

    def _key(self, kind: str, ident: str) -> Path:
        h = hashlib.sha1(ident.encode()).hexdigest()[:16]
        return self.cache_dir / kind / f"{h}.json"

    def cached(self, kind: str, ident: str, fn, ttl: int | None = None):
        """Return fn() through the on-disk cache and the pacer, with retries. Returns
        {"ok": bool, "data": ..., "retrieved_at": iso, "source": SOURCE, "cached": bool, "error": str|None}.
        A failure never overwrites a cached good value; it returns the stale value labelled stale, if one exists."""
        ttl = TTL.get(kind, 3600) if ttl is None else ttl
        p = self._key(kind, ident)
        old = None
        if p.exists():
            try:
                old = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                old = None
        if old and old.get("ok") and time.time() - old.get("_ts", 0) < ttl:
            self.stats["cache_hits"] += 1
            return old | {"cached": True}
        err = None
        for i in range(self.tries):
            self._pace()
            self.stats["requests"] += 1
            try:
                data = fn()
                res = {"ok": True, "data": data, "retrieved_at": utcnow(), "source": SOURCE, "cached": False, "error": None,
                       "_ts": time.time()}
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_suffix(".tmp")
                tmp.write_text(json.dumps(res, default=str), encoding="utf-8")
                tmp.replace(p)
                return res
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {str(e)[:160]}"
                if i + 1 < self.tries:
                    self.stats["retries"] += 1
                    self.sleep(1.5 * (i + 1))
        self.stats["failures"] += 1
        log.warning("Yahoo %s %s failed after %d tries: %s", kind, ident, self.tries, err)
        if old and old.get("ok"):
            return old | {"cached": True, "stale": True, "error": err}
        return {"ok": False, "data": None, "retrieved_at": utcnow(), "source": SOURCE, "cached": False, "error": err}

    # ---------------------------------------------------------------- prices
    def history(self, symbols: list[str], period: str = "5y", interval: str = "1d", chunk: int = 50) -> dict[str, dict]:
        """Daily OHLCV, adjusted close, dividends and splits per symbol (batched yf.download). Close is split-adjusted
        (Yahoo convention); Adj Close also adjusts for dividends. Missing bars are absent, never zero."""
        dl = self._download or self._yf().download
        out: dict[str, dict] = {}
        for i in range(0, len(symbols), chunk):
            batch = symbols[i:i + chunk]
            res = self.cached("history", f"{period}:{interval}:{','.join(batch)}",
                              lambda b=batch: _split_download(dl(b, period=period, interval=interval, group_by="ticker", auto_adjust=False,
                                                                 actions=True, threads=False, progress=False), b))
            for s in batch:
                d = (res.get("data") or {}).get(s)
                out[s] = {"ok": bool(d and d.get("bars")), "retrieved_at": res["retrieved_at"], "source": SOURCE,
                          "stale": bool(res.get("stale")), "error": None if d and d.get("bars") else (res.get("error") or "no bars"),
                          **(d or {"bars": [], "dividends": [], "splits": [], "capital_gains": []})}
        return out

    def intraday(self, symbols: list[str], chunk: int = 50) -> dict[str, dict]:
        """Latest 5-minute bar per symbol (Yahoo intraday is delayed, typically ~15 minutes for most exchanges).
        Returns {sym: {"last", "time_utc"}}; symbols without an intraday bar today are absent."""
        dl = self._download or self._yf().download
        out = {}
        for i in range(0, len(symbols), chunk):
            batch = symbols[i:i + chunk]
            res = self.cached("quote", f"intraday:{','.join(batch)}",
                              lambda b=batch: _last_bars(dl(b, period="1d", interval="5m", group_by="ticker", auto_adjust=False,
                                                            actions=False, threads=False, progress=False, prepost=False), b))
            out.update(res.get("data") or {})
        return out

    # ---------------------------------------------------------------- one symbol
    def profile(self, symbol: str) -> dict:
        """Everything Yahoo offers for one security, each part fetched and labelled independently."""
        def info():
            t = self.ticker(symbol)
            i = t.get_info() or {}
            keep = ("longName", "shortName", "quoteType", "currency", "financialCurrency", "exchange", "fullExchangeName", "marketState",
                    "sector", "industry", "country", "website", "longBusinessSummary", "fullTimeEmployees", "marketCap", "enterpriseValue",
                    "sharesOutstanding", "floatShares", "trailingPE", "forwardPE", "pegRatio", "trailingPegRatio", "priceToBook",
                    "priceToSalesTrailing12Months", "enterpriseToEbitda", "enterpriseToRevenue", "trailingEps", "forwardEps",
                    "dividendRate", "dividendYield", "trailingAnnualDividendRate", "exDividendDate", "payoutRatio", "beta",
                    "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "totalRevenue", "grossProfits", "ebitda", "operatingCashflow", "freeCashflow",
                    "totalDebt", "totalCash", "netIncomeToCommon", "grossMargins", "operatingMargins", "profitMargins", "returnOnEquity",
                    "returnOnAssets", "revenueGrowth", "earningsGrowth", "recommendationKey", "recommendationMean", "numberOfAnalystOpinions",
                    "targetMeanPrice", "targetHighPrice", "targetLowPrice", "targetMedianPrice", "heldPercentInsiders",
                    "heldPercentInstitutions", "totalAssets", "fundFamily", "category", "netExpenseRatio", "annualReportExpenseRatio",
                    "ytdReturn", "threeYearAverageReturn", "fiveYearAverageReturn", "regularMarketTime")
            return {k: (num(i[k]) if isinstance(i.get(k), (int, float)) else i[k]) for k in keep if i.get(k) is not None}

        def frames(*names, limit=None):
            def f():
                t = self.ticker(symbol)
                return {n: frame_records(getattr(t, n, None), limit) for n in names}
            return f

        def options():
            t = self.ticker(symbol)
            exps = list(t.options or [])
            if not exps:
                return {"expirations": []}
            ch = t.option_chain(exps[0])
            cols = ["contractSymbol", "strike", "lastPrice", "bid", "ask", "volume", "openInterest", "impliedVolatility", "inTheMoney"]
            pick = lambda df: frame_records(df[[c for c in cols if c in df.columns]]) if df is not None else []  # noqa: E731
            return {"expirations": exps, "nearest": exps[0], "calls": pick(ch.calls), "puts": pick(ch.puts)}

        def fund():
            t = self.ticker(symbol)
            fd = t.funds_data
            out = {}
            for n in ("top_holdings", "sector_weightings", "asset_classes", "fund_overview", "fund_operations", "equity_holdings"):
                try:
                    v = getattr(fd, n)
                    out[n] = frame_records(v) if hasattr(v, "to_dict") and hasattr(v, "columns") else \
                        {str(k): (num(x) if isinstance(x, (int, float)) else str(x)) for k, x in dict(v or {}).items()}
                except Exception as e:  # noqa: BLE001 - one unavailable part does not hide the rest
                    out[n] = {"unavailable": str(e)[:80]}
            return out

        def news():
            t = self.ticker(symbol)
            return [normalise_news(n, symbol) for n in (t.get_news(count=20) or [])]

        parts = {
            "info": self.cached("profile", f"info:{symbol}", info),
            "analyst": self.cached("profile", f"analyst:{symbol}", frames("recommendations_summary", "analyst_price_targets", "earnings_estimate",
                                                                           "revenue_estimate", "eps_trend", "eps_revisions", "growth_estimates")),
            "upgrades": self.cached("profile", f"upg:{symbol}", frames("upgrades_downgrades", limit=40)),
            "earnings": self.cached("earnings", f"earn:{symbol}", frames("earnings_dates", "earnings_history")),
            "holders": self.cached("profile", f"hold:{symbol}", frames("major_holders", "institutional_holders", "mutualfund_holders",
                                                                         "insider_transactions", "insider_roster_holders", limit=25)),
            "statements": self.cached("profile", f"stm:{symbol}", frames("income_stmt", "quarterly_income_stmt", "balance_sheet",
                                                                           "quarterly_balance_sheet", "cashflow", "quarterly_cashflow")),
            "options": self.cached("options", f"opt:{symbol}", options),
            "news": self.cached("news", f"news:{symbol}", news),
        }
        qt = ((parts["info"].get("data") or {}).get("quoteType") or "").upper()
        if qt in ("ETF", "MUTUALFUND"):
            parts["fund"] = self.cached("profile", f"fund:{symbol}", fund)
        return {"symbol": symbol, "source": SOURCE, "parts": parts}

    # ---------------------------------------------------------------- calendars
    def economic_events(self, start: str, end: str, limit: int = 250) -> dict:
        def f():
            cal = (self._calendars or self._yf().Calendars)()
            return frame_records(cal.get_economic_events_calendar(start=start, end=end, limit=limit))
        return self.cached("calendar", f"econ:{start}:{end}", f)

    def earnings_calendar(self, start: str, end: str, limit: int = 250) -> dict:
        def f():
            cal = (self._calendars or self._yf().Calendars)()
            return frame_records(cal.get_earnings_calendar(start=start, end=end, limit=limit))
        return self.cached("calendar", f"earn:{start}:{end}", f)


def _split_download(df, symbols: list[str]) -> dict:
    out = {}
    if df is None or getattr(df, "empty", True):
        return out
    multi = isinstance(df.columns, pd.MultiIndex)
    for s in symbols:
        try:
            d = df[s] if multi else df
        except KeyError:
            continue
        bars, divs, splits, cg = [], [], [], []
        for ts, r in d.iterrows():
            day = pd.Timestamp(ts).date().isoformat()
            c = num(r.get("Close"))
            if c is not None:
                bars.append([day, num(r.get("Open")), num(r.get("High")), num(r.get("Low")), c, num(r.get("Adj Close")), num(r.get("Volume"))])
            dv, sp, g = num(r.get("Dividends")), num(r.get("Stock Splits")), num(r.get("Capital Gains"))
            if dv:
                divs.append([day, dv])
            if sp:
                splits.append([day, sp])
            if g:
                cg.append([day, g])                      # fund capital-gains distributions (Yahoo reports them for ETFs/funds)
        if bars:
            out[s] = {"fields": ["date", "open", "high", "low", "close", "adjclose", "volume"], "bars": bars, "dividends": divs, "splits": splits,
                      "capital_gains": cg}
    return out


def _last_bars(df, symbols: list[str]) -> dict:
    out = {}
    if df is None or getattr(df, "empty", True):
        return out
    multi = isinstance(df.columns, pd.MultiIndex)
    for s in symbols:
        try:
            c = (df[s] if multi else df)["Close"].dropna()
        except KeyError:
            continue
        if len(c):
            t = pd.Timestamp(c.index[-1])
            t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
            out[s] = {"last": num(c.iloc[-1]), "time_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ")}
    return out


def normalise_news(n: dict, symbol: str | None = None) -> dict:
    """yfinance news item (old flat or new {"content": {...}} shape) -> one schema."""
    c = n.get("content") if isinstance(n.get("content"), dict) else n
    url = ((c.get("canonicalUrl") or {}).get("url") if isinstance(c.get("canonicalUrl"), dict) else None) or c.get("link") or \
        ((c.get("clickThroughUrl") or {}).get("url") if isinstance(c.get("clickThroughUrl"), dict) else None)
    pub = (c.get("provider") or {}).get("displayName") if isinstance(c.get("provider"), dict) else c.get("publisher")
    t = c.get("pubDate") or c.get("displayTime")
    if t is None and c.get("providerPublishTime"):
        t = datetime.fromtimestamp(int(c["providerPublishTime"]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": n.get("id") or c.get("uuid") or url, "title": c.get("title"), "publisher": pub, "published": t, "url": url,
            "symbol": symbol, "related": c.get("relatedTickers") or ([symbol] if symbol else []), "source": SOURCE}


CLIENT = YahooClient()
