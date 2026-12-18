"""Corporate-action treatment for removed S&P 500 members. Research only.

The last traded price is NOT assumed to be the shareholder's final return. Each removed member gets an explicit
event and resolution:

  still_listed       series continues > 30 days after removal: no terminal event inside the panel
  cash_acquisition   acquired, and no S-4/F-4 by the named acquirer mentions the target in the 18 months before the
                     last trade (SEC full-text search): terminal value = last close, deal price NOT verified
                     (resolution 'inferred'); delisting return 0 after it, proceeds in cash
  stock_acquisition  the acquirer filed an S-4/F-4 naming the target: holders received acquirer shares (possibly
                     plus cash). If the acquirer's prices are in the panel the position is linked to it at the
                     implied ratio last_close_target / close_acquirer on the last day ('successor-linked'; a cash
                     component is not separated). Otherwise unresolved.
  ticker_change      the reason text says the ticker changed: successor = the new ticker, linked the same way
  bankruptcy         reason mentions bankruptcy / receivership, or the price series is a 'Q' ticker: the recovery
                     to old equity is unknown -> unresolved (the -30% / -100% sensitivities apply)
  unknown_exit       the series ends but nothing above explains it -> unresolved
Unresolved cases are listed, never filled.
"""
from __future__ import annotations

import re
import time

import pandas as pd

from . import store
from .ciks import acceptable, sec_headers, tokens

EFTS = "https://efts.sec.gov/LATEST/search-index"
ACQ = [re.compile(r"^(?P<acq>.+?) acquired (?P<tgt>.+?)(?: to form .*| and changed .*| then .*)?\.?$", re.I),
       re.compile(r"^(?P<tgt>.+?) was acquired by (?P<acq>.+?)(?: \(.*\))?\.?$", re.I),
       re.compile(r"^(?P<tgt>.+?) was acquired\.?$", re.I),
       re.compile(r"^acquisition of (?P<tgt>.+?) by (?P<acq>.+?)\.?$", re.I)]
HORIZON_DAYS = 400       # longest holding period (12 months) + slack: later exits cannot affect any position


def _name_in(name: str | None, text: str | None, ticker: str | None = None) -> bool:
    """the text names this company: by ticker, by a subset of its name words ('Cameron' ~ 'Cameron International')
    or by >= 60% of its name words"""
    a, b = tokens(name), tokens(text)
    if ticker and re.search(rf"(^|[^A-Z]){re.escape(ticker)}([^A-Z]|$)", text or ""):
        return True
    return bool(a) and bool(b) and (b <= a or len(a & b) / len(a) >= 0.6)


def removal(m: dict, ticker: str) -> dict | None:
    rows = [c for c in m.get("changes", []) if c.get("removed") == ticker]
    return max(rows, key=lambda c: c["date"]) if rows else None


def parse_reason(reason: str | None, removed_name: str | None, ticker: str | None = None) -> dict:
    """{kind, acquirer} from the reason text, only when the text is about the REMOVED company"""
    r = (reason or "").strip()
    low = r.lower()
    if re.search(r"bankrupt|chapter 11|receivership", low):
        return {"kind": "bankruptcy", "acquirer": None}
    if re.search(r"changed (its )?ticker|ticker symbol from|changed its name", low) and _name_in(removed_name, r, ticker):
        return {"kind": "ticker_change", "acquirer": None}
    for p in ACQ:
        x = p.match(r)
        if x and _name_in(removed_name, x.group("tgt"), ticker):
            acq = x.groupdict().get("acq")
            consortium = bool(acq and re.search(r"consortium|investor|private equity|partners|capital|holdings? l\.?p", acq, re.I))
            return {"kind": "acquisition", "acquirer": acq, "private_buyer": consortium or acq is None}
    if re.search(r"merged|merger", low) and _name_in(removed_name, r, ticker):
        return {"kind": "acquisition", "acquirer": None, "private_buyer": False}
    return {"kind": "other", "acquirer": None}


def acquirer_ticker(m: dict, name: str | None) -> str | None:
    if not name:
        return None
    best = max(((acceptable(name, n), t) for t, n in m.get("names", {}).items() if n), default=(0, None))
    return best[1] if best[0] else None


def s4_evidence(target: str, acquirer: str | None, acq_ticker: str | None, last: str, session=None) -> dict:
    """SEC full-text search: S-4 / F-4 (and amendments) naming the target, filed by the acquirer, in the 18 months
    before the last trade. Cached per (target, last)."""
    p = store.path("actions", "efts.json.gz")
    cache = store.read(p) or {}
    k = f"{target}|{last}"
    if k not in cache:
        import requests
        start = str((pd.Timestamp(last) - pd.DateOffset(months=18)).date())
        time.sleep(0.25)
        r = (session or requests).get(EFTS, params={"q": f'"{target}"', "forms": "S-4,S-4/A,F-4,F-4/A", "dateRange": "custom",
                                                    "startdt": start, "enddt": last}, headers=sec_headers(), timeout=60)
        if r.status_code != 200:
            return {"status": f"HTTP {r.status_code}"}
        cache[k] = [h["_source"].get("display_names", []) for h in r.json().get("hits", {}).get("hits", [])]
        store.write(p, cache)
    filers = [n for names in cache[k] for n in names]
    hit = [n for n in filers if (acq_ticker and re.search(rf"\b{re.escape(acq_ticker)}\b", n)) or (acquirer and acceptable(acquirer, n.split("(")[0]))]
    return {"status": "ok", "filings": len(cache[k]), "by_acquirer": len(hit), "example": hit[0] if hit else None}


def classify(m: dict, ticker: str, adj: pd.Series | None, verdict: dict | None, efts=s4_evidence, removed: str | None = None) -> dict:
    chg = removal(m, ticker) or {} if ticker else {}
    rem = removed or chg.get("date")
    base = {"ticker": ticker, "removed": rem, "reason": chg.get("reason")}
    if adj is None or adj.dropna().empty:
        return base | {"event": "no_prices", "resolution": "unresolved", "note": (verdict or {}).get("reasons")}
    last = adj.last_valid_index()
    end = adj.index.max()
    base["last_traded"] = str(last.date())
    if rem and (last - pd.Timestamp(rem)).days > 30 and (end - last).days <= 10:
        return base | {"event": "still_listed", "resolution": "n/a"}
    if rem and (last - pd.Timestamp(rem)).days > HORIZON_DAYS:
        return base | {"event": "exit_after_horizon", "resolution": "n/a",
                       "note": f"stopped trading > {HORIZON_DAYS} days after removal: no position can still be open"}
    if rem and (last - pd.Timestamp(rem)).days > 30:
        base["note"] = "traded > 30 days after removal, then stopped"
    pr = parse_reason(chg.get("reason"), chg.get("removed_name") or m.get("names", {}).get(ticker), ticker)
    q = bool(verdict and str(verdict.get("tiingo", "")).endswith("Q") and verdict["tiingo"] != ticker)
    if pr["kind"] == "bankruptcy" or q:
        return base | {"event": "bankruptcy", "resolution": "unresolved", "note": "recovery to old equity unknown"}
    if pr["kind"] == "ticker_change":
        return base | {"event": "ticker_change", "resolution": "unresolved", "note": "successor ticker not parsed automatically"}
    if pr["kind"] == "acquisition":
        at = acquirer_ticker(m, pr["acquirer"])
        if pr.get("private_buyer"):
            return base | {"event": "cash_acquisition", "acquirer": pr["acquirer"], "resolution": "inferred",
                           "evidence": "private / consortium buyer", "note": "deal price not verified"}
        ev = efts(m.get("names", {}).get(ticker) or ticker, pr["acquirer"], at, str(last.date()))
        if ev.get("status") != "ok":
            return base | {"event": "acquisition", "acquirer": pr["acquirer"], "resolution": "unresolved", "evidence": ev}
        if ev["by_acquirer"]:
            return base | {"event": "stock_acquisition", "acquirer": pr["acquirer"], "successor": at, "evidence": ev,
                           "resolution": "successor-linked" if at else "unresolved",
                           "note": "implied exchange ratio; cash component not separated" if at else "acquirer not in the panel"}
        return base | {"event": "cash_acquisition", "acquirer": pr["acquirer"], "acquirer_ticker": at, "evidence": ev,
                       "resolution": "inferred", "note": "no acquirer S-4/F-4 naming the target; deal price not verified"}
    return base | {"event": "unknown_exit", "resolution": "unresolved"}


def treat(adj: pd.DataFrame, actions: dict) -> tuple[pd.DataFrame, dict, dict]:
    """(adj for returns, delist for simulate_pit, exits for the universe).
    successor-linked: the target's series continues as last_close * acq_t / acq_last (no delisting event);
    cash (inferred): delisting return 0; every other exit: delisting return None -> the sensitivity mode applies."""
    out = adj.copy()
    delist, exits = {}, {}
    for t, a in actions.items():
        last = a.get("last_traded")
        if not last or a["event"] == "still_listed" or t not in adj:
            continue
        exits[t] = last
        L = pd.Timestamp(last)
        s = a.get("successor")
        if a.get("resolution") == "successor-linked" and s in adj and pd.notna(adj[s].get(L)):
            acq = adj[s].loc[L:]
            out.loc[acq.index[1:], t] = adj.at[L, t] * acq.iloc[1:] / acq.iloc[0]
            continue
        delist[t] = (last, 0.0 if a["event"] == "cash_acquisition" else None)
    return out, delist, exits


def summary(actions: dict) -> dict:
    ev, res = {}, {}
    for a in actions.values():
        ev[a["event"]] = ev.get(a["event"], 0) + 1
        res[a["resolution"]] = res.get(a["resolution"], 0) + 1
    return {"by_event": ev, "by_resolution": res,
            "unresolved": sorted(t for t, a in actions.items() if a["resolution"] == "unresolved")}
