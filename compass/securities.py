"""Security master: issuers and listings with internal ids, ISIN/LEI/CIK/MIC, ADR <-> primary links, listing history
(including delisted and reused tickers) and duplicate detection.

An *issuer* is the economic entity (one LEI / CIK); a *listing* is one line of stock on one venue (one MIC, currency and
usually one ISIN). Research and scoring operate on issuers, so an ADR and its home listing never count twice. Every
lookup is dated: `resolve(ticker, asof)` returns the listing that carried that ticker on that day, so a reused ticker
does not leak a later company into an earlier backtest.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

LISTING_TYPES = ("primary", "secondary", "adr", "gdr")
MIC_RE = re.compile(r"^[A-Z0-9]{4}$")
# Venue -> economy, for the venues the universe uses (ISO 10383 MICs).
MIC_COUNTRY = {"XNYS": "USA", "XNAS": "USA", "ARCX": "USA", "BATS": "USA", "XTSE": "CAN", "XMEX": "MEX", "BVMF": "BRA",
               "XLON": "GBR", "XETR": "DEU", "XFRA": "DEU", "XPAR": "FRA", "XMIL": "ITA", "XMAD": "ESP", "XAMS": "NLD",
               "XSWX": "CHE", "XTKS": "JPN", "XSHG": "CHN", "XSHE": "CHN", "XHKG": "HKG", "XNSE": "IND", "XBOM": "IND",
               "XKRX": "KOR", "XASX": "AUS", "XIDX": "IDN", "XSAU": "SAU", "XIST": "TUR", "XJSE": "ZAF", "XSTO": "SWE",
               "XCSE": "DNK", "XOSL": "NOR", "XBRU": "BEL", "XTAI": "TWN", "XSES": "SGP", "XTAE": "ISR", "XWAR": "POL",
               "XSGO": "CHL", "XBKK": "THA", "XKLS": "MYS", "XHEL": "FIN", "XWBO": "AUT", "XDUB": "IRL",
               "XNZE": "NZL", "XPHS": "PHL", "XKUW": "KWT", "XATH": "GRC", "XADS": "ARE", "DSMD": "QAT", "XDFM": "ARE",
               "XCAI": "EGY", "XBOG": "COL", "XPRA": "CZE", "XBUD": "HUN"}


# ------------------------------------------------------------------ identifier validation
def isin_valid(isin: str | None) -> bool:
    """ISO 6166: 2-letter country, 9 alphanumerics, Luhn check digit over the letter-expanded string."""
    if not isin or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", isin):
        return False
    digits = "".join(str(int(c, 36)) for c in isin[:-1])
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            d = d - 9 if d > 9 else d
        total += d
    return (10 - total % 10) % 10 == int(isin[-1])


def lei_valid(lei: str | None) -> bool:
    """ISO 17442: 20 alphanumerics, ISO 7064 MOD 97-10 over the letter-expanded string equals 1."""
    if not lei or not re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", lei):
        return False
    return int("".join(str(int(c, 36)) for c in lei)) % 97 == 1


def cik_norm(cik) -> str | None:
    try:
        n = int(str(cik).strip())
    except (TypeError, ValueError):
        return None
    return f"{n:010d}" if 0 < n < 10 ** 10 else None


def mic_valid(mic: str | None) -> bool:
    return bool(mic and MIC_RE.match(mic))


def _id(prefix: str, *parts) -> str:
    return prefix + hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:10].upper()


# ------------------------------------------------------------------ records
@dataclass
class Issuer:
    issuer_id: str
    name: str
    country: str | None = None              # ISO3 of incorporation / headquarters
    lei: str | None = None
    cik: str | None = None
    accounting: str | None = None           # US GAAP, IFRS, J-GAAP, Ind AS, CAS, ... (see globaldata.ACCOUNTING)
    reporting_currency: str | None = None
    sector: str | None = None
    industry: str | None = None
    names: list = field(default_factory=list)   # [(from, name)] former names


@dataclass
class Listing:
    listing_id: str
    issuer_id: str
    ticker: str
    mic: str
    currency: str
    type: str = "primary"
    isin: str | None = None
    start: str | None = None                 # first trading day (None = unknown, treated as always listed)
    end: str | None = None                   # last trading day (None = still listed)
    delisting_reason: str | None = None      # merger / bankruptcy / exchange-move / going-private / unknown
    adr_ratio: float | None = None           # depositary shares per ordinary share
    underlying_listing_id: str | None = None # ADR -> home listing
    provider_symbols: dict = field(default_factory=dict)  # {"eodhd": "AAPL.US", "yahoo": "AAPL", "fmp": "AAPL"}

    def live_on(self, d: str) -> bool:
        return (self.start is None or self.start <= d) and (self.end is None or d <= self.end)


class MasterError(ValueError):
    pass


class SecurityMaster:
    def __init__(self):
        self.issuers: dict[str, Issuer] = {}
        self.listings: dict[str, Listing] = {}

    # ---- building
    def add_issuer(self, name: str, *, lei=None, cik=None, country=None, **kw) -> Issuer:
        lei = lei.upper() if lei else None
        if lei and not lei_valid(lei):
            raise MasterError(f"invalid LEI {lei} for {name}")
        cik = cik_norm(cik) if cik is not None else None
        key = lei or (f"CIK{cik}" if cik else f"{name}|{country}")
        iid = _id("ISS", key)
        if iid in self.issuers:
            return self.issuers[iid]
        self.issuers[iid] = Issuer(iid, name, country, lei, cik, **kw)
        return self.issuers[iid]

    def add_listing(self, issuer: Issuer | str, ticker: str, mic: str, currency: str, **kw) -> Listing:
        iid = issuer.issuer_id if isinstance(issuer, Issuer) else issuer
        if iid not in self.issuers:
            raise MasterError(f"unknown issuer {iid}")
        if not mic_valid(mic):
            raise MasterError(f"invalid MIC {mic}")
        t = kw.get("type", "primary")
        if t not in LISTING_TYPES:
            raise MasterError(f"listing type {t} not in {LISTING_TYPES}")
        if kw.get("isin") and not isin_valid(kw["isin"]):
            raise MasterError(f"invalid ISIN {kw['isin']} for {ticker}")
        if kw.get("start") and kw.get("end") and kw["end"] < kw["start"]:
            raise MasterError(f"{ticker}: delisting {kw['end']} before listing {kw['start']}")
        lid = _id("LST", iid, ticker, mic, kw.get("start"))
        self.listings[lid] = Listing(lid, iid, ticker.upper(), mic, currency, **kw)
        return self.listings[lid]

    # ---- point-in-time lookups
    def resolve(self, ticker: str, asof: str, mic: str | None = None) -> Listing | None:
        """Listing carrying `ticker` on `asof` (ticker reuse safe). Ambiguity across venues needs a MIC."""
        hits = [x for x in self.listings.values() if x.ticker == ticker.upper() and x.live_on(asof) and (mic is None or x.mic == mic)]
        if len(hits) > 1:
            prim = [x for x in hits if x.type == "primary"]
            if len(prim) == 1:
                return prim[0]
            raise MasterError(f"{ticker} on {asof} is ambiguous across {[x.mic for x in hits]}; pass a MIC")
        return hits[0] if hits else None

    def primary(self, issuer_id: str, asof: str | None = None) -> Listing | None:
        c = [x for x in self.listings.values() if x.issuer_id == issuer_id and x.type == "primary" and (asof is None or x.live_on(asof))]
        return sorted(c, key=lambda x: x.start or "")[-1] if c else None

    def members(self, asof: str, *, one_per_issuer: bool = True, prefer: tuple = ("primary", "adr", "secondary", "gdr"),
                countries: set | None = None) -> list[Listing]:
        """Listings trading on `asof` (delisted names included while they traded). With one_per_issuer, an issuer's
        ADR and home line collapse to one (primary preferred) so nothing is counted twice."""
        live = [x for x in self.listings.values() if x.live_on(asof)]
        if countries:
            live = [x for x in live if self.issuers[x.issuer_id].country in countries]
        if not one_per_issuer:
            return live
        best = {}
        for x in live:
            cur = best.get(x.issuer_id)
            if cur is None or prefer.index(x.type) < prefer.index(cur.type):
                best[x.issuer_id] = x
        return list(best.values())

    def history(self, issuer_id: str) -> list[dict]:
        return [{"ticker": x.ticker, "mic": x.mic, "type": x.type, "start": x.start, "end": x.end, "reason": x.delisting_reason}
                for x in sorted(self.listings.values(), key=lambda x: x.start or "") if x.issuer_id == issuer_id]

    # ---- data quality
    def duplicates(self) -> list[dict]:
        """Conflicts that would double-count or mis-map a company."""
        out = []
        by = {}
        for x in self.listings.values():
            if x.isin:
                by.setdefault(("isin", x.isin), []).append(x)
        for (k, v), xs in by.items():
            if len({x.issuer_id for x in xs}) > 1:
                out.append({"kind": "isin_on_two_issuers", "isin": v, "listings": [x.listing_id for x in xs]})
        for f in ("lei", "cik"):
            seen = {}
            for i in self.issuers.values():
                val = getattr(i, f)
                if val:
                    seen.setdefault(val, []).append(i.issuer_id)
            out += [{"kind": f"{f}_on_two_issuers", f: k, "issuers": v} for k, v in seen.items() if len(v) > 1]
        names = {}
        for i in self.issuers.values():
            names.setdefault((re.sub(r"[^a-z0-9]", "", i.name.lower().replace("inc", "").replace("plc", "").replace("ltd", "")), i.country), []).append(i.issuer_id)
        out += [{"kind": "possible_duplicate_issuer_name", "name": k[0], "issuers": v} for k, v in names.items() if len(v) > 1]
        tick = {}
        for x in self.listings.values():
            tick.setdefault((x.ticker, x.mic), []).append(x)
        for (t, m), xs in tick.items():
            xs = sorted(xs, key=lambda x: x.start or "")
            for a, b in zip(xs, xs[1:]):
                if a.end is None or (b.start or "") <= a.end:
                    out.append({"kind": "overlapping_ticker_use", "ticker": t, "mic": m, "listings": [a.listing_id, b.listing_id]})
        for x in self.listings.values():
            if x.type == "adr" and (x.underlying_listing_id is None or x.underlying_listing_id not in self.listings):
                out.append({"kind": "adr_without_underlying", "listing": x.listing_id, "ticker": x.ticker})
        return out

    def validate(self) -> list[str]:
        errs = []
        for x in self.listings.values():
            if x.issuer_id not in self.issuers:
                errs.append(f"{x.ticker}: orphan listing")
            if x.underlying_listing_id and self.listings.get(x.underlying_listing_id, None) and \
                    self.listings[x.underlying_listing_id].issuer_id != x.issuer_id:
                errs.append(f"{x.ticker}: ADR points at another issuer's listing")
        return errs + [f"{d['kind']}: {d}" for d in self.duplicates() if d["kind"] != "possible_duplicate_issuer_name"]

    # ---- persistence
    def to_json(self) -> dict:
        return {"issuers": [asdict(i) for i in self.issuers.values()], "listings": [asdict(x) for x in self.listings.values()]}

    @classmethod
    def from_json(cls, d: dict) -> "SecurityMaster":
        m = cls()
        for i in d.get("issuers", []):
            m.issuers[i["issuer_id"]] = Issuer(**i)
        for x in d.get("listings", []):
            m.listings[x["listing_id"]] = Listing(**x)
        return m

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.to_json(), indent=1, sort_keys=True))

    @classmethod
    def load(cls, path: Path) -> "SecurityMaster":
        return cls.from_json(json.loads(Path(path).read_text()))


def from_current_universe(stocks: list[dict], ciks: dict | None = None) -> SecurityMaster:
    """Seed the master from the production (current, US-listed) universe. Venue (MIC "XXXX" = not recorded) and
    listing dates are unknown here, so these
    rows are marked start=None: they are NOT a point-in-time membership history and must not be used for
    survivorship-free backtests until a provider adapter supplies listing/delisting dates."""
    m = SecurityMaster()
    ciks = ciks or {}
    for s in stocks:
        iss = m.add_issuer(s.get("name") or s["ticker"], cik=ciks.get(s["ticker"]), country=s.get("country_iso3") or "USA",
                           accounting="US GAAP" if ciks.get(s["ticker"]) else None, reporting_currency="USD",
                           sector=s.get("sector"), industry=s.get("industry"))
        m.add_listing(iss, s["ticker"], s.get("mic") or "XXXX", "USD", type="primary", provider_symbols={"yahoo": s["ticker"], "eodhd": s["ticker"] + ".US"})
    return m
