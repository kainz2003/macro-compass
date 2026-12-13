"""Interchangeable data-provider adapters.

Every adapter exposes the same methods (`prices`, `fundamentals`, `listings`, `identifiers`) and declares what it can
supply, what it needs (an environment variable holding a key, never a literal key) and its licence position. Callers ask
the registry for a capability; if no configured provider has it they get `ProviderUnavailable` naming the exact missing
dependency, never empty or zero-filled data.

Keys are read only from the environment (GitHub Actions secrets in CI). Nothing here is shipped to the browser: the site
receives derived outputs only, and whether even those may be shown publicly is a licence question (see PROVIDERS.md).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import pandas as pd

from . import fetchers

CAPABILITIES = ("prices_eod", "prices_delisted", "corporate_actions", "fundamentals_us", "fundamentals_global",
                "fundamentals_point_in_time", "listings_history", "identifiers_isin", "identifiers_lei", "macro")


class ProviderUnavailable(RuntimeError):
    def __init__(self, capability: str, tried: list[str]):
        self.capability, self.tried = capability, tried
        super().__init__(f"no configured provider supplies '{capability}' (tried: {'; '.join(tried) or 'none'})")


@dataclass
class Provider:
    name: str
    capabilities: frozenset
    key_env: str | None = None                 # environment variable that must hold the key
    licence: str = ""
    cost: str = ""
    history: str = ""
    notes: list = field(default_factory=list)
    base_url: str = ""

    def available(self) -> bool:
        return self.key_env is None or bool(os.environ.get(self.key_env))

    def missing(self) -> str | None:
        return None if self.available() else f"{self.name}: set secret/env {self.key_env}"

    def _key(self) -> str:
        k = os.environ.get(self.key_env or "")
        if self.key_env and not k:
            raise ProviderUnavailable(self.name, [self.missing()])
        return k

    def _json(self, path: str, params: dict | None = None):
        r = fetchers._get(self.base_url + path, params=params, timeout=40)
        if r is None:
            raise ProviderUnavailable(f"{self.name}{path}", [f"{self.name}: request failed or not reachable"])
        return r.json()

    # default: not supported
    def prices(self, symbol: str, start: str, end: str | None = None) -> pd.DataFrame:
        raise ProviderUnavailable("prices_eod", [f"{self.name}: not supported"])

    def fundamentals(self, symbol: str) -> dict:
        raise ProviderUnavailable("fundamentals", [f"{self.name}: not supported"])

    def listings(self, exchange: str, include_delisted: bool = True) -> list[dict]:
        raise ProviderUnavailable("listings_history", [f"{self.name}: not supported"])


def _frame(rows: list[dict], date="date", close="close", adj="adjusted_close") -> pd.DataFrame:
    """Normalise provider bars to [close, adj_close] indexed by date; rows with no price are dropped (never filled)."""
    if not rows:
        return pd.DataFrame(columns=["close", "adj_close"])
    df = pd.DataFrame(rows)
    df = df.rename(columns={close: "close", adj: "adj_close"})
    df[date] = pd.to_datetime(df[date])
    df = df.set_index(date).sort_index()[["close", "adj_close"]].apply(pd.to_numeric, errors="coerce")
    return df.dropna(how="all")


class SECProvider(Provider):
    """SEC EDGAR XBRL company facts: free, US filers only, filing-dated (point in time by construction)."""

    def fundamentals(self, symbol: str) -> dict:
        out = fetchers.fetch_sec([symbol])
        if symbol not in out:
            raise ProviderUnavailable("fundamentals_us", [f"SEC: no data for {symbol}"])
        return out[symbol]


class YahooProvider(Provider):
    def prices(self, symbol: str, start: str, end: str | None = None) -> pd.DataFrame:
        px = fetchers.fetch_prices([symbol], period="max")
        if px is None or symbol not in getattr(px, "columns", []):
            raise ProviderUnavailable("prices_eod", [f"Yahoo: no prices for {symbol}"])
        s = px[symbol].loc[start:end].dropna()
        return pd.DataFrame({"close": s, "adj_close": s})


class EODHDProvider(Provider):
    def prices(self, symbol, start, end=None):
        rows = self._json(f"/eod/{symbol}", {"api_token": self._key(), "fmt": "json", "from": start, **({"to": end} if end else {})})
        return _frame(rows)

    def fundamentals(self, symbol):
        return self._json(f"/fundamentals/{symbol}", {"api_token": self._key(), "fmt": "json"})

    def listings(self, exchange, include_delisted=True):
        rows = self._json(f"/exchange-symbol-list/{exchange}", {"api_token": self._key(), "fmt": "json", **({"delisted": 1} if include_delisted else {})})
        return [{"ticker": r.get("Code"), "name": r.get("Name"), "isin": r.get("Isin") or None, "currency": r.get("Currency"),
                 "exchange": r.get("Exchange"), "type": r.get("Type"), "country": r.get("Country"), "delisted": include_delisted} for r in rows]


class FMPProvider(Provider):
    def prices(self, symbol, start, end=None):
        d = self._json("/stable/historical-price-eod/full", {"symbol": symbol, "from": start, **({"to": end} if end else {}), "apikey": self._key()})
        rows = d if isinstance(d, list) else d.get("historical", [])
        return _frame(rows, adj="adjClose" if rows and "adjClose" in rows[0] else "close")

    def fundamentals(self, symbol):
        k = self._key()
        return {s: self._json(f"/stable/{s}", {"symbol": symbol, "period": "annual", "limit": 30, "apikey": k})
                for s in ("income-statement", "balance-sheet-statement", "cash-flow-statement")}

    def listings(self, exchange, include_delisted=True):
        rows = self._json("/stable/delisted-companies", {"apikey": self._key()}) if include_delisted else []
        return [{"ticker": r.get("symbol"), "name": r.get("companyName"), "exchange": r.get("exchange"),
                 "start": r.get("ipoDate"), "end": r.get("delistedDate"), "delisted": True} for r in rows
                if not exchange or r.get("exchange") == exchange]


class CRSPProvider(Provider):
    """CRSP via WRDS (institutional subscription). Interface only: queries would run through the `wrds` package with
    WRDS_USERNAME/WRDS_PASSWORD; not callable from this project's CI."""

    def prices(self, symbol, start, end=None):
        self._key()
        raise ProviderUnavailable("prices_delisted", ["CRSP: WRDS adapter not implemented without an institutional licence"])


class TiingoProvider(Provider):
    """Tiingo end-of-day prices: the SECOND, cross-checking source for the paper portfolio (never the primary).

    Free plan: 1,000 requests/day, 50/hour, 1 GB/month; "data is for internal and personal use only. You may not
    redistribute the data in any form" (api.tiingo.com/documentation, checked 2026-12-13). Therefore raw Tiingo values are
    held in memory only and never written to the repository or the site: only derived verdicts (ok / disagree / stale and
    the relative difference) are recorded. The key is read from TIINGO_API_KEY and sent in a header, never logged."""

    def daily(self, symbol: str, start: str, end: str | None = None, session=None) -> list[dict]:
        import requests
        key = self._key()
        params = {"startDate": start, **({"endDate": end} if end else {}), "format": "json"}
        r = (session or requests).get(f"{self.base_url}/tiingo/daily/{symbol.lower()}/prices", params=params, timeout=30,
                                      headers={"Authorization": f"Token {key}", "Content-Type": "application/json"})
        if r.status_code == 404:
            return []
        if r.status_code != 200:
            raise ProviderUnavailable(f"tiingo prices {symbol}", [f"tiingo: HTTP {r.status_code}"])
        return [{"date": x["date"][:10], "close": x.get("close"), "adj_close": x.get("adjClose"), "split_factor": x.get("splitFactor", 1.0),
                 "dividend": x.get("divCash", 0.0)} for x in r.json()]

    def prices(self, symbol, start, end=None):
        return _frame(self.daily(symbol, start, end), close="close", adj="adj_close")


class GLEIFProvider(Provider):
    """GLEIF LEI records: free, no key, CC0 licence."""

    def lei(self, lei: str) -> dict:
        return self._json(f"/lei-records/{lei}")


REGISTRY: dict[str, Provider] = {p.name: p for p in [
    SECProvider("sec", frozenset({"fundamentals_us", "fundamentals_point_in_time"}),
                None, "US government work, public domain; fair-access rules (10 req/s, declared User-Agent).", "free",
                "XBRL facts from 2009 (large filers); filing dates retained.", ["US filers only (10-K/10-Q, some 20-F/40-F); no prices."]),
    YahooProvider("yahoo", frozenset({"prices_eod", "corporate_actions"}), None,
                  "Unofficial, no licence for redistribution; Yahoo terms restrict commercial use.", "free",
                  "Long price history for live tickers.", ["No delisted tickers: survivorship-biased by construction.",
                                                            "Unofficial endpoint; can break without notice."]),
    EODHDProvider("eodhd", frozenset({"prices_eod", "prices_delisted", "corporate_actions", "fundamentals_global", "listings_history",
                                      "identifiers_isin", "macro"}), "EODHD_API_KEY",
                  "Personal plans are for personal use; public display/redistribution needs a commercial agreement (verify with vendor).",
                  "Personal: EOD All-World ~$20/mo, Fundamentals ~$60/mo, All-in-One ~$100/mo; commercial from ~$499/mo (Dec 2026 list).",
                  "US EOD from earliest available; non-US mostly from 2000; fundamentals US from 1985, non-US from 2000.",
                  ["Fundamentals are latest-restated snapshots, not as-first-reported: not point in time.",
                   "Delisted tickers and delisting dates available via exchange-symbol-list?delisted=1."],
                  "https://eodhd.com/api"),
    FMPProvider("fmp", frozenset({"prices_eod", "prices_delisted", "corporate_actions", "fundamentals_global", "listings_history"}), "FMP_API_KEY",
                "Terms of Service require prior written approval to display or distribute; display/redistribution is an Enterprise feature.",
                "Personal: Starter $29, Premium $69, Ultimate $139 /mo (Dec 2026 list); display licence separately quoted.",
                "Up to 30+ years on top tiers; coverage outside US/UK/CA on top tier only.",
                ["Statements restated (not point in time); filing dates available for US filers."],
                "https://financialmodelingprep.com"),
    CRSPProvider("crsp", frozenset({"prices_eod", "prices_delisted", "corporate_actions", "listings_history"}), "WRDS_USERNAME",
                 "Institutional licence through WRDS; no redistribution.", "institutional (university / firm)",
                 "US from 1925 including delisting returns (DLRET).", ["Gold standard for US survivorship-free backtests; US only.",
                                                                      "Compustat point-in-time fundamentals are a separate licence."]),
    TiingoProvider("tiingo", frozenset({"prices_eod_check", "corporate_actions_check"}), "TIINGO_API_KEY",
                   "Free/Power plans: internal and personal use only, no redistribution in any form. Raw values are not stored.",
                   "free (1,000 requests/day, 50/hour, 1 GB/month)", "US equities and ETFs, decades of EOD history, split factors.",
                   ["Cross-check only: both Tiingo and Yahoo derive from the consolidated US tape, so agreement catches feed, "
                    "transcription and corporate-action errors, not exchange errors."], "https://api.tiingo.com"),
    GLEIFProvider("gleif", frozenset({"identifiers_lei"}), None, "CC0 (free reuse).", "free", "Current LEI records and relationship data.",
                  ["Identifiers only."], "https://api.gleif.org/api/v1"),
]}

PRIORITY = {"prices_eod": ["eodhd", "fmp", "crsp", "yahoo"], "prices_delisted": ["crsp", "eodhd", "fmp"],
            "fundamentals_us": ["sec", "fmp", "eodhd"], "fundamentals_global": ["eodhd", "fmp"],
            "fundamentals_point_in_time": ["sec"], "listings_history": ["crsp", "eodhd", "fmp"],
            "corporate_actions": ["eodhd", "fmp", "yahoo"], "identifiers_lei": ["gleif"], "identifiers_isin": ["eodhd"], "macro": ["eodhd"]}


def select(capability: str, registry: dict | None = None) -> Provider:
    reg = registry or REGISTRY
    tried = []
    for n in PRIORITY.get(capability, list(reg)):
        p = reg.get(n)
        if p is None or capability not in p.capabilities:
            continue
        if p.available():
            return p
        tried.append(p.missing())
    raise ProviderUnavailable(capability, tried)


def status() -> dict:
    """Which capabilities are satisfiable right now, by whom, and what is missing (for the coverage report)."""
    out = {}
    for c in CAPABILITIES:
        try:
            out[c] = {"provider": select(c).name, "missing": None}
        except ProviderUnavailable as e:
            out[c] = {"provider": None, "missing": e.tried or ["no provider implements this"]}
    return out


def markdown() -> str:
    rows = ["| Provider | Capabilities | Key (env) | Cost | History | Licence |", "|---|---|---|---|---|---|"]
    for p in REGISTRY.values():
        rows.append(f"| {p.name} | {', '.join(sorted(p.capabilities))} | {p.key_env or '—'} | {p.cost} | {p.history} | {p.licence} |")
    notes = "\n".join(f"- **{p.name}**: " + " ".join(p.notes) for p in REGISTRY.values())
    return "\n".join(rows) + "\n\n" + notes + "\n"
