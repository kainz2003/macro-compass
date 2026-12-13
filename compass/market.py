"""Private market data for the site, from Yahoo through compass.yahoo.CLIENT.

Outputs under docs/market/ (the deployed site sits behind Cloudflare Access; see ARCHITECTURE.md):
  prices/<SYM>.json  daily OHLCV, adjusted close, dividends, splits (5y); replaced only by a series that covers the stored
                     range (a failed or truncated download never shrinks history)
  quotes.json        last close, previous close, change, % change, bar date, currency, returns 1d..5y and YTD
  dashboard.json     indices, benchmarks (direct or labelled proxies), 30 country ETFs, sectors, FX, commodities, rates
  profiles/<SYM>.json  info, valuation metrics (one definition set), analysts, earnings, holders, statements, options, fund data, news
  news.json          de-duplicated news across profiles and market
  meta.json          freshness and request statistics

    python -m compass.market --scope daily        (prices + quotes + dashboard + rotating profiles + news + calendar)
    python -m compass.market --scope quotes       (prices/quotes/dashboard only: intraday-safe refresh)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config, globaldata as gd, history
from .yahoo import CLIENT, SOURCE, num, utcnow

log = logging.getLogger("compass.market")

INDICES = {"^GSPC": "S&P 500", "^NDX": "Nasdaq 100", "^DJI": "Dow Jones Industrial Average", "^RUT": "Russell 2000", "^GSPTSE": "S&P/TSX Composite",
           "^STOXX": "STOXX Europe 600", "^FTSE": "FTSE 100", "^GDAXI": "DAX", "^FCHI": "CAC 40", "^N225": "Nikkei 225", "^HSI": "Hang Seng",
           "000001.SS": "Shanghai Composite", "^BSESN": "BSE Sensex", "^KS11": "KOSPI", "^AXJO": "S&P/ASX 200", "^BVSP": "Bovespa", "^MXX": "IPC Mexico"}
# Total-return benchmarks for portfolio comparison. Where the index itself is not investable/total-return, an ETF stands in
# and is labelled as a proxy.
BENCHMARKS = {"SPY": ("S&P 500", "proxy: SPDR S&P 500 ETF (total return incl. dividends)"),
              "QQQ": ("Nasdaq 100", "proxy: Invesco QQQ ETF"),
              "URTH": ("MSCI World", "proxy: iShares MSCI World ETF"),
              "EXSA.DE": ("STOXX Europe 600", "proxy: iShares STOXX Europe 600 UCITS ETF (EUR)"),
              "XIC.TO": ("S&P/TSX Capped Composite", "proxy: iShares Core S&P/TSX Capped Composite ETF (CAD)"),
              "ACWI": ("MSCI ACWI", "proxy: iShares MSCI ACWI ETF"), "EFA": ("MSCI EAFE", "proxy: iShares MSCI EAFE ETF"),
              "EEM": ("MSCI Emerging Markets", "proxy: iShares MSCI Emerging Markets ETF"), "VGK": ("FTSE Developed Europe", "proxy: Vanguard FTSE Europe ETF")}
# style/macro factor proxies for portfolio factor exposures and scenario stress tests (docs/js/pf-core.mjs FACTORS)
FACTOR_PROXIES = {"IEF": "iShares 7-10 Year Treasury Bond ETF (rates)", "DBC": "Invesco DB Commodity Index (commodities)",
                  "UUP": "Invesco DB US Dollar Index Bullish (USD)", "IWM": "iShares Russell 2000 (small caps)",
                  "IWD": "iShares Russell 1000 Value", "IWF": "iShares Russell 1000 Growth", "MTUM": "iShares MSCI USA Momentum Factor",
                  "QUAL": "iShares MSCI USA Quality Factor", "TLT": "iShares 20+ Year Treasury Bond ETF", "HYG": "iShares iBoxx High Yield Corporate Bond",
                  "LQD": "iShares iBoxx Investment Grade Corporate Bond", "TIP": "iShares TIPS Bond ETF", "GLD": "SPDR Gold Shares"}
COMMODITIES = {"CL=F": "WTI crude oil", "BZ=F": "Brent crude", "NG=F": "Natural gas", "GC=F": "Gold", "SI=F": "Silver", "HG=F": "Copper"}
RATES = {"^IRX": "US 13-week T-bill", "^FVX": "US 5-year Treasury", "^TNX": "US 10-year Treasury", "^TYX": "US 30-year Treasury", "^VIX": "CBOE VIX"}
CCY = ["EUR", "GBP", "JPY", "CAD", "CHF", "AUD", "CNY", "INR", "KRW", "BRL", "MXN", "SEK", "DKK", "NOK", "PLN", "TRY", "ILS", "SAR",
       "ZAR", "TWD", "IDR", "SGD", "THB", "CLP", "HKD"]
COUNTRY_CCY = {iso: v[2] for iso, v in gd.ECONOMIES.items()}
# quote currency when Yahoo info is not fetched yet (minor units noted: GBp = pence, ZAc = cents, ILA = agorot)
SUFFIX_CCY = {".TO": "CAD", ".V": "CAD", ".L": "GBp", ".DE": "EUR", ".PA": "EUR", ".AS": "EUR", ".MI": "EUR", ".MC": "EUR", ".BR": "EUR",
              ".SW": "CHF", ".ST": "SEK", ".CO": "DKK", ".OL": "NOK", ".WA": "PLN", ".IS": "TRY", ".TA": "ILA", ".SR": "SAR", ".JO": "ZAc",
              ".T": "JPY", ".SS": "CNY", ".SZ": "CNY", ".HK": "HKD", ".NS": "INR", ".BO": "INR", ".KS": "KRW", ".KQ": "KRW", ".TW": "TWD",
              ".AX": "AUD", ".JK": "IDR", ".SI": "SGD", ".BK": "THB", ".SA": "BRL", ".MX": "MXN", ".SN": "CLP"}
RET_WINDOWS = {"1d": 1, "1w": 5, "1m": 21, "3m": 63, "6m": 126, "1y": 252, "3y": 756, "5y": 1260}


def safe(sym: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", sym)


def quote_currency(sym: str, info_ccy: str | None = None) -> str:
    if info_ccy:
        return info_ccy
    if sym.endswith("=X"):
        return "USD" if sym.endswith("USD=X") else sym[3:6]
    for suf, c in SUFFIX_CCY.items():
        if sym.endswith(suf):
            return c
    return "USD"


def returns(bars: list, col: int = 4) -> dict:
    """Simple returns over trading-day windows from the last bar (col 4 = close, col 5 = adjusted close), plus YTD."""
    closes = [(b[0], b[col] if b[col] is not None else b[4]) for b in bars if b[4] is not None]
    if len(closes) < 2:
        return {}
    last_d, last = closes[-1]
    out = {}
    for k, n in RET_WINDOWS.items():
        if len(closes) > n and closes[-1 - n][1]:
            out[k] = last / closes[-1 - n][1] - 1
    prev_year = [c for d, c in closes if d < f"{last_d[:4]}-01-01"]
    if prev_year and prev_year[-1]:
        out["ytd"] = last / prev_year[-1] - 1
    return out


def store_prices(docs: Path, sym: str, h: dict) -> str:
    """Write the series unless it would lose history. Returns 'written', 'kept' or 'unchanged'."""
    p = docs / "market/prices" / f"{safe(sym)}.json"
    new = {"symbol": sym, "source": SOURCE, "retrieved_at": h["retrieved_at"], "fields": h.get("fields"), "bars": h["bars"],
           "dividends": h.get("dividends", []), "splits": h.get("splits", []), "capital_gains": h.get("capital_gains", [])}
    if p.exists():
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            old = None
        if old and old.get("bars"):
            if not h.get("ok") or not new["bars"] or new["bars"][0][0] > old["bars"][0][0] or new["bars"][-1][0] < old["bars"][-1][0]:
                log.warning("prices %s: new series does not cover the stored range; kept the stored series", sym)
                return "kept"
            if old["bars"] == new["bars"] and all(old.get(k, []) == new[k] for k in ("dividends", "splits", "capital_gains")):
                return "unchanged"
    if not new["bars"]:
        return "kept"
    history.write_json_atomic(p, history.clean(new))
    return "written"


def dividend_growth(dividends: list, today: date | None = None) -> dict:
    """Calendar-year dividend totals (complete years only), 1-year growth and 5-year CAGR. None when not computable."""
    today = today or date.today()
    yrs: dict[int, float] = {}
    for d, v in dividends or []:
        y = int(d[:4])
        if y < today.year:
            yrs[y] = yrs.get(y, 0) + v
    ys = sorted(yrs)
    out = {"annual": [[y, round(yrs[y], 6)] for y in ys[-10:]], "growth_1y": None, "cagr_5y": None, "basis": "complete calendar years of paid dividends"}
    if len(ys) >= 2 and ys[-1] - ys[-2] == 1 and yrs[ys[-2]] > 0:
        out["growth_1y"] = yrs[ys[-1]] / yrs[ys[-2]] - 1
    if len(ys) >= 6 and ys[-1] - 5 in yrs and yrs[ys[-1] - 5] > 0:
        out["cagr_5y"] = (yrs[ys[-1]] / yrs[ys[-1] - 5]) ** (1 / 5) - 1
    return out


def market_state(time_utc: str | None, now: datetime | None = None) -> str:
    """'trading (delayed)' if the latest intraday bar is under 30 minutes old, else 'closed'. Derived, not reported."""
    if not time_utc:
        return "closed"
    now = now or datetime.now(timezone.utc)
    age = (now - datetime.fromisoformat(time_utc.replace("Z", "+00:00"))).total_seconds()
    return "trading (delayed)" if age < 1800 else "closed"


def valuation_metrics(info: dict, price: float | None, dividends: list) -> dict:
    """One definition set used everywhere (see ARCHITECTURE.md, Metric definitions). Components from Yahoo info;
    dividend yield from the trailing 12 months of paid dividends in the price history. Missing input -> None."""
    mcap = num(info.get("marketCap"))
    debt, cash = num(info.get("totalDebt")), num(info.get("totalCash"))
    rev, ebitda, fcf, ni = (num(info.get(k)) for k in ("totalRevenue", "ebitda", "freeCashflow", "netIncomeToCommon"))
    q_ccy, f_ccy = info.get("currency"), info.get("financialCurrency")
    ccy_note = None
    if q_ccy and f_ccy and q_ccy != f_ccy:          # statements in the reporting currency, market value in the quote currency
        from .fx import rate
        fx = rate(f_ccy, q_ccy)
        if fx:
            debt, cash, rev, ebitda, fcf, ni = (x * fx["rate"] if x is not None else None for x in (debt, cash, rev, ebitda, fcf, ni))
            ccy_note = f"statement items converted {f_ccy}->{q_ccy} at {fx['rate']:.6g} ({fx['date']}, {fx['source']})"
        else:
            debt = cash = rev = ebitda = fcf = ni = None
            ccy_note = f"statements in {f_ccy}, quote in {q_ccy}, no stored FX rate: statement-based ratios unavailable"
    # provider enterpriseValue is not used: for cross-currency listings it mixes units (e.g. a negative EV for TSMC)
    ev = mcap + debt - cash if None not in (mcap, debt, cash) else None
    eps_t, eps_f = num(info.get("trailingEps")), num(info.get("forwardEps"))
    pe = price / eps_t if price and eps_t and eps_t > 0 else None
    fpe = price / eps_f if price and eps_f and eps_f > 0 else None
    g = num(info.get("earningsGrowth"))
    cutoff = (date.today() - timedelta(days=365)).isoformat()
    ttm_div = sum(v for d, v in dividends if d >= cutoff) if dividends else None
    div = lambda a, b: a / b if a is not None and b not in (None, 0) else None  # noqa: E731
    return {"price": price, "market_cap": mcap, "enterprise_value": ev, "pe_trailing": pe, "pe_forward": fpe,
            "peg": div(pe, g * 100) if pe and g and g > 0 else None, "price_to_book": num(info.get("priceToBook")),
            "price_to_sales": div(mcap, rev), "ev_to_ebitda": div(ev, ebitda) if ebitda and ebitda > 0 else None, "ev_to_revenue": div(ev, rev),
            "earnings_yield": div(eps_t, price), "fcf_yield": div(fcf, mcap), "dividend_yield": div(ttm_div, price) if ttm_div else (0.0 if dividends == [] else None),
            "net_margin": div(ni, rev), "basis": "Yahoo components; definitions in ARCHITECTURE.md", "currency_note": ccy_note,
            "quote_currency": q_ccy, "reporting_currency": f_ccy}


def _autopilot_symbols() -> list[str]:
    """instruments of the autonomous paper portfolio (fetched in every scope: it values positions intraday)"""
    try:
        from .autopilot import config as ap
        return ap.symbols(ap.load())
    except Exception:  # noqa: BLE001 - market data must not fail because of the paper portfolio
        return []


def build(docs: Path, universe: dict | None, extra: list[str], scope: str, client=CLIENT, profile_cap: int = 60,
          today: date | None = None) -> dict:
    today = today or date.today()
    country_etfs = {iso: etf for iso, etf in gd_etf30().items()}
    sector_etfs = {c: e for c, _, e in config.SECTORS}
    fx = [f"{c}USD=X" for c in CCY]
    uni_syms = [c["yahoo"] for c in (universe or {}).get("companies", []) if c.get("yahoo")] if scope == "daily" else []
    syms = list(dict.fromkeys(list(INDICES) + list(BENCHMARKS) + list(FACTOR_PROXIES) + list(COMMODITIES) + list(RATES) + list(country_etfs.values()) +
                              list(sector_etfs.values()) + fx + [s.upper() for s in extra] + uni_syms + _autopilot_symbols()))
    hist = client.history(syms)
    st = {"written": 0, "kept": 0, "unchanged": 0}
    info_ccy = {}
    prof_dir = docs / "market/profiles"
    for s, h in hist.items():
        st[store_prices(docs, s, h)] += 1
    # intraday (delayed) for the dashboard instruments and portfolio symbols only: keeps request volume modest
    live = list(dict.fromkeys(list(INDICES) + list(BENCHMARKS) + list(COMMODITIES) + list(RATES) + fx + [s.upper() for s in extra]))
    intra = client.intraday(live) if hasattr(client, "intraday") else {}
    quotes = {}
    for s in syms:
        p = docs / "market/prices" / f"{safe(s)}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        b = d["bars"]
        if not b:
            continue
        pf = prof_dir / f"{safe(s)}.json"
        if pf.exists():
            info_ccy[s] = ((json.loads(pf.read_text(encoding="utf-8")).get("info") or {}).get("currency"))
        last, prev = b[-1], (b[-2] if len(b) > 1 else None)
        quotes[s] = {"last": last[4], "prev_close": prev[4] if prev else None, "change": last[4] - prev[4] if prev else None,
                     "change_pct": (last[4] / prev[4] - 1) if prev and prev[4] else None, "bar_date": last[0], "volume": last[6],
                     "currency": quote_currency(s, info_ccy.get(s)), "returns": returns(b), "returns_total": returns(b, 5),
                     "retrieved_at": d.get("retrieved_at"), "stale": not hist.get(s, {}).get("ok", False),
                     "price_type": "end-of-day close (delayed; not real-time)"}
        it = intra.get(s)
        if it and it.get("last") is not None:
            ref = last[4] if last[0] < it["time_utc"][:10] else (prev[4] if prev else None)
            quotes[s].update({"intraday_last": it["last"], "intraday_time_utc": it["time_utc"], "market_state": market_state(it["time_utc"]),
                              "intraday_change_pct": it["last"] / ref - 1 if ref else None,
                              "intraday_type": "intraday 5-minute bar, delayed (typically ~15 min); not real-time"})
        else:
            quotes[s]["market_state"] = "closed"
    group = lambda m: [{"symbol": k, "name": v if isinstance(v, str) else v[0], **({"proxy": v[1]} if not isinstance(v, str) else {}),  # noqa: E731
                        **{x: quotes.get(k, {}).get(x) for x in ("last", "change", "change_pct", "bar_date", "currency", "returns", "stale",
                                                                 "intraday_last", "intraday_time_utc", "intraday_change_pct", "market_state")}}
                       for k, v in m.items()]
    dash = {"meta": {"generated": utcnow(), "source": SOURCE, "price_type": "end-of-day / delayed; never real-time"},
            "indices": group(INDICES), "benchmarks": group(BENCHMARKS), "commodities": group(COMMODITIES), "rates": group(RATES),
            "countries": [{"iso3": iso, "etf": e, **{x: quotes.get(e, {}).get(x) for x in ("last", "change_pct", "bar_date", "returns", "stale")}}
                          for iso, e in country_etfs.items()],
            "sectors": [{"code": c, "etf": e, **{x: quotes.get(e, {}).get(x) for x in ("last", "change_pct", "bar_date", "returns", "stale")}}
                        for c, _, e in config.SECTORS],
            "fx": [{"pair": f"{c}/USD", "symbol": f"{c}USD=X", **{x: quotes.get(f"{c}USD=X", {}).get(x) for x in ("last", "change_pct", "returns", "bar_date")}}
                   for c in CCY]}
    history.write_json_atomic(docs / "market/quotes.json", history.clean({"meta": dash["meta"], "quotes": quotes}))
    history.write_json_atomic(docs / "market/dashboard.json", history.clean(dash))
    out = {"prices": st, "quotes": len(quotes)}
    if scope == "daily":
        out["profiles"] = build_profiles(docs, extra, client, profile_cap, today)
        out["news"] = build_news(docs, client)
        out["earnings_calendar"] = build_earnings_calendar(docs, client, universe, today)
    meta = {"generated": utcnow(), "scope": scope, "requests": client.stats, **out}
    history.write_json_atomic(docs / "market/meta.json", history.clean(meta))
    return meta


def gd_etf30() -> dict:
    from .globalcollect import ETF30
    return {iso: ETF30[iso] for iso in gd.ECONOMIES if iso in ETF30}


def build_profiles(docs: Path, extra: list[str], client, cap: int, today: date) -> dict:
    """Profiles for portfolio symbols (always) and production stocks (stalest first), at most `cap` per run."""
    prod = []
    dp = docs / "data.json"
    if dp.exists():
        prod = [s["ticker"] for s in json.loads(dp.read_text(encoding="utf-8")).get("stocks", [])]
    d = docs / "market/profiles"
    age = lambda s: (json.loads((d / f"{safe(s)}.json").read_text(encoding="utf-8")).get("retrieved_at", "")  # noqa: E731
                     if (d / f"{safe(s)}.json").exists() else "")
    todo = [s.upper() for s in extra] + sorted((s for s in prod if s.upper() not in {e.upper() for e in extra}), key=age)
    done, failed = 0, 0
    for s in list(dict.fromkeys(todo))[:cap]:
        pr = client.profile(s)
        parts = pr["parts"]
        if not any(p.get("ok") for p in parts.values()):
            failed += 1
            continue                                   # keep the stored profile untouched
        info = parts["info"].get("data") or {}
        pf = docs / "market/prices" / f"{safe(s)}.json"
        px = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else {}
        price = px["bars"][-1][4] if px.get("bars") else num(info.get("regularMarketPrice"))
        doc = {"symbol": s, "source": SOURCE, "retrieved_at": utcnow(), "info": info,
               "valuation": valuation_metrics(info, price, px.get("dividends", [])),
               "dividends": px.get("dividends", []), "splits": px.get("splits", []), "capital_gains": px.get("capital_gains", []),
               "dividend_growth": dividend_growth(px.get("dividends", []), today),
               "parts_status": {k: {"ok": v.get("ok"), "stale": v.get("stale", False), "error": v.get("error"), "retrieved_at": v.get("retrieved_at")}
                                for k, v in parts.items()},
               **{k: v.get("data") for k, v in parts.items() if k != "info"}}
        history.write_json_atomic(d / f"{safe(s)}.json", history.clean(doc))
        done += 1
    return {"written": done, "failed": failed, "queued": len(todo)}


MARKET_NEWS = ["^GSPC", "^STOXX", "^N225", "^GSPTSE"]


def build_news(docs: Path, client=None, max_items: int = 400) -> int:
    """De-duplicated news: every profile's company news (tagged with the company's sector and country) plus market news
    for the main indices. Each item keeps its publisher, time and original link."""
    names = {v[0]: k for k, v in gd.ECONOMIES.items()} | {"South Korea": "KOR", "Korea": "KOR"}
    items, seen = [], set()

    def add(n, tags):
        k = n.get("id") or n.get("url")
        if k and k not in seen and n.get("title"):
            seen.add(k)
            items.append({**n, **tags})
    for p in sorted((docs / "market/profiles").glob("*.json")):
        pr = json.loads(p.read_text(encoding="utf-8"))
        info = pr.get("info") or {}
        tags = {"sector": info.get("sector"), "economy": names.get(info.get("country")), "kind": "company"}
        for n in pr.get("news") or []:
            add(n, tags)
    if client is not None:
        from .yahoo import normalise_news
        for sym in MARKET_NEWS:
            r = client.cached("news", f"news:{sym}", lambda s=sym: [normalise_news(n, s) for n in (client.ticker(s).get_news(count=20) or [])])
            for n in r.get("data") or []:
                add(n, {"sector": None, "economy": None, "kind": "market", "related": []})
    items.sort(key=lambda n: n.get("published") or "", reverse=True)
    history.write_json_atomic(docs / "market/news.json", history.clean({"meta": {"generated": utcnow(), "source": SOURCE}, "items": items[:max_items]}))
    return len(items[:max_items])


def build_earnings_calendar(docs: Path, client, universe: dict | None, today: date, ahead: int = 30) -> int:
    """Yahoo earnings calendar for the next `ahead` days, restricted to the 991-company universe and production names."""
    res = client.earnings_calendar(today.isoformat(), (today + timedelta(days=ahead)).isoformat(), limit=250)
    if not res.get("ok"):
        log.warning("earnings calendar unavailable: %s (previous file kept)", res.get("error"))
        return 0
    known = {c.get("yahoo") for c in (universe or {}).get("companies", [])} | {c.get("ticker") for c in (universe or {}).get("companies", [])}
    rows = []
    for r in res["data"] or []:
        sym = r.get("Symbol") or r.get("index")
        if not sym or (known and sym not in known):
            continue
        rows.append({"symbol": sym, "company": r.get("Company"), "date": str(r.get("Event Start Date") or r.get("Earnings Date") or "")[:19],
                     "timing": r.get("Timing"), "eps_estimate": num(r.get("EPS Estimate")), "eps_actual": num(r.get("Reported EPS")),
                     "surprise_pct": num(r.get("Surprise(%)")), "market_cap": num(r.get("Marketcap"))})
    history.write_json_atomic(docs / "market/earnings_calendar.json", history.clean({"meta": {"generated": utcnow(), "source": SOURCE,
                              "window_days": ahead}, "items": sorted(rows, key=lambda x: x["date"])}))
    return len(rows)


def portfolio_symbols() -> list[str]:
    """Symbols held in any portfolio, from the private API (Cloudflare Access service token). Absent config -> []."""
    url, cid, sec = (os.environ.get(k) for k in ("SITE_URL", "CF_ACCESS_CLIENT_ID", "CF_ACCESS_CLIENT_SECRET"))
    if not (url and cid and sec):
        log.info("portfolio symbols: SITE_URL / Access service token not configured; skipped")
        return []
    import requests
    try:
        r = requests.get(url.rstrip("/") + "/api/symbols", headers={"CF-Access-Client-Id": cid, "CF-Access-Client-Secret": sec}, timeout=30)
        r.raise_for_status()
        return [s for s in r.json().get("symbols", []) if re.fullmatch(r"[A-Za-z0-9.^=_-]{1,20}", s)]
    except Exception as e:  # noqa: BLE001
        log.warning("portfolio symbols unavailable: %s", str(e)[:120])
        return []


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=["quotes", "daily"], default="quotes")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--symbols", default="", help="extra comma-separated symbols")
    ap.add_argument("--profile-cap", type=int, default=60)
    a = ap.parse_args(argv)
    up = a.docs / "research/global/universe.json"
    uni = json.loads(up.read_text(encoding="utf-8")) if up.exists() else None
    extra = [s.strip() for s in a.symbols.split(",") if s.strip()] + portfolio_symbols()
    meta = build(a.docs, uni, extra, a.scope, profile_cap=a.profile_cap)
    if a.scope == "daily":
        from . import calendar_events, economies
        meta["calendar"] = calendar_events.update(a.docs)
        meta["economies"] = economies.build(a.docs)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"### Market data ({a.scope})\n\n```json\n{json.dumps(meta, indent=1, default=str)[:4000]}\n```\n")
    log.info("market: %s", json.dumps(meta, default=str)[:600])
    ok = meta["quotes"] > 0
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
