"""Monthly research panel: prices (current members: Yahoo; removed members: validated Tiingo), membership mask and
delisting information. Research only. Missing data stays missing (NaN) and is counted, never filled.

Market cap without split bookkeeping: shares are reported for a date `a` (SEC period end); with total-return-
adjusted prices, mcap_t = shares_a * close_a * adj_t / adj_a (exact for splits; includes dividends since `a`, a
small upward drift of ~1-2% a year, accepted and documented).
"""
from __future__ import annotations

import pandas as pd

from . import store

START = "2008-01-01"


def _pkl(name):
    return store.path("prices", name)


def yahoo_daily(tickers: list[str], force: bool = False) -> dict[str, pd.DataFrame]:
    """{'close': raw closes, 'adj': adjusted closes} for currently listed tickers (cached; one bulk download)"""
    p = _pkl("yahoo_daily.pkl.gz")
    if p.exists() and not force:
        d = pd.read_pickle(p)
        if set(tickers) <= set(d["adj"].columns) | set(d.get("missing", [])):
            return d
    import yfinance as yf
    close, adj = [], []
    ys = [t.replace(".", "-") for t in tickers]
    for i in range(0, len(ys), 80):
        df = yf.download(ys[i:i + 80], start=START, auto_adjust=False, progress=False, threads=True, group_by="column")
        close.append(df["Close"]); adj.append(df["Adj Close"])
    c, a = pd.concat(close, axis=1), pd.concat(adj, axis=1)
    back = dict(zip(ys, tickers))
    c, a = c.rename(columns=back), a.rename(columns=back)
    c, a = c.loc[:, ~c.columns.duplicated()].dropna(how="all", axis=1), a.loc[:, ~a.columns.duplicated()].dropna(how="all", axis=1)
    d = {"close": c, "adj": a, "missing": sorted(set(tickers) - set(a.columns)), "source": "Yahoo Finance (yfinance)"}
    pd.to_pickle(d, p)
    return d


def tiingo_daily(verdicts: dict) -> dict[str, pd.DataFrame]:
    """raw / adjusted closes for every member whose Tiingo series passed validation, cut at the last traded day
    (a stale tail of repeated closes without volume is dropped)"""
    close, adj = {}, {}
    for t, v in verdicts.items():
        if t.startswith("_") or not v.get("ok"):
            continue
        doc = store.read(store.path("prices", f"{v['tiingo']}.json.gz"))
        rows = [r for r in doc["rows"] if r[0] <= v["last_traded"]]
        idx = pd.to_datetime([r[0] for r in rows])
        close[t] = pd.Series([r[1] for r in rows], idx)
        adj[t] = pd.Series([r[2] for r in rows], idx)
    return {"close": pd.DataFrame(close), "adj": pd.DataFrame(adj), "source": "Tiingo EOD (validated)"}


def combine(yh: dict, tg: dict) -> dict:
    """removed members from Tiingo take precedence for their tickers; current members from Yahoo"""
    out = {}
    for k in ("close", "adj"):
        a, b = yh[k], tg[k]
        out[k] = pd.concat([a.drop(columns=[c for c in a.columns if c in b.columns]), b], axis=1).sort_index()
    out["source"] = {**{t: "yahoo" for t in yh["adj"].columns if t not in tg["adj"].columns}, **{t: "tiingo" for t in tg["adj"].columns}}
    return out


def month_ends(px: pd.DataFrame) -> pd.DatetimeIndex:
    """last trading day of each month present in the data"""
    s = px.index.to_series()
    return pd.DatetimeIndex(s.groupby(s.dt.to_period("M")).max().values)


def monthly_returns(adj: pd.DataFrame, me: pd.DatetimeIndex) -> pd.DataFrame:
    """simple return over each month (row = month end). A ticker whose last trade falls inside a month earns the
    return to its last close in that month (the terminal return: the cash-merger price, or the last OTC print);
    afterwards NaN. Never forward-filled across months it did not trade in."""
    last = adj.apply(lambda s: s.last_valid_index())
    m = adj.ffill().reindex(me)
    for t, d in last.items():                                    # no carrying a final price past the delisting month
        if d is not None:
            m.loc[m.index > d + pd.offsets.MonthEnd(0), t] = float("nan")
    r = m.pct_change(fill_method=None)
    return r


def delist_info(adj: pd.DataFrame, source: dict, today: pd.Timestamp) -> dict:
    """{ticker: (last date, None)} for series that stop trading more than 10 days before the data end"""
    end = adj.index.max()
    out = {}
    for t in adj.columns:
        d = adj[t].last_valid_index()
        if d is not None and (end - d).days > 10:
            out[t] = (str(d.date()), None)
    return out


def membership_mask(m: dict, me: pd.DatetimeIndex, columns) -> pd.DataFrame:
    from .membership import members_on
    rows = {d: {t: True for t in members_on(m, str(d.date()))} for d in me}
    return pd.DataFrame(rows).T.reindex(columns=sorted(set(columns) | {t for r in rows.values() for t in r})).fillna(False).astype(bool)


def coverage(mask: pd.DataFrame, rets_fwd: pd.DataFrame, px_me: pd.DataFrame) -> pd.DataFrame:
    """per decision date: members, members with a price, members with a next-month return"""
    have = px_me.reindex(index=mask.index, columns=mask.columns).notna()
    nxt = rets_fwd.reindex(index=mask.index, columns=mask.columns).notna()
    return pd.DataFrame({"members": mask.sum(1), "with_price": (mask & have).sum(1), "with_next_return": (mask & nxt).sum(1)})
