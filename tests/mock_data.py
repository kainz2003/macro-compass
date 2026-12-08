"""Deterministic synthetic inputs with the same shapes the live fetchers return.
Used by `build_data.py --demo` and the tests. The numbers are NOT real data."""
from __future__ import annotations

import numpy as np
import pandas as pd

from compass import config

# rough structural levels so the demo looks plausible: (trend growth, inflation, unemployment)
BASE = {"USA": (2.1, 2.8, 4.3), "CAN": (1.6, 2.2, 6.6), "MEX": (1.8, 3.8, 2.8), "BRA": (2.0, 4.6, 6.4),
        "GBR": (1.3, 3.0, 4.8), "DEU": (0.9, 2.2, 3.5), "FRA": (1.1, 1.6, 7.5), "ITA": (0.7, 1.8, 6.2),
        "ESP": (2.2, 2.5, 10.8), "NLD": (1.4, 3.0, 3.8), "CHE": (1.3, 0.5, 2.9), "JPN": (0.7, 2.4, 2.5),
        "CHN": (4.4, 0.4, 5.1), "IND": (6.4, 4.1, 7.8), "KOR": (1.9, 2.1, 2.8), "AUS": (2.0, 3.0, 4.2),
        "IDN": (5.0, 2.4, 4.8), "SAU": (3.4, 2.0, 3.6), "TUR": (3.2, 30.0, 8.6), "ZAF": (1.1, 4.2, 32.5)}


def mock_all(seed: int = 7):
    rng = np.random.default_rng(seed)
    years = range(2010, 2028)
    imf = {"NGDP_RPCH": {}, "PCPIPCH": {}, "LUR": {}}
    for iso, (g, p, u) in BASE.items():
        imf["NGDP_RPCH"][iso] = {y: round(g + rng.normal(0, 0.8) + (-6 if y == 2020 else 0), 2) for y in years}
        imf["PCPIPCH"][iso] = {y: round(max(-0.5, p + rng.normal(0, 0.6)), 2) for y in years}
        imf["LUR"][iso] = {y: round(max(1.5, u + rng.normal(0, 0.3)), 2) for y in years}

    months = pd.period_range("2023-01", "2026-10", freq="M")
    cli = {}
    for iso, *_rest, has in config.COUNTRIES:
        if not has:
            continue
        walk = 100 + np.cumsum(rng.normal(0, 0.12, len(months))) + rng.normal(0, 0.6)
        cli[iso] = pd.Series(walk, index=months)

    d = pd.bdate_range(end="2026-12-04", periods=560)
    m = pd.date_range(end="2026-11-30", periods=96, freq="ME")
    w = pd.date_range(end="2026-12-04", periods=120, freq="W-FRI")

    def idx(start, mu, sd, ix):
        return pd.Series(start * np.exp(np.cumsum(rng.normal(mu, sd, len(ix)))), index=ix)

    def lvl(start, sd, ix, lo=None):
        s = start + np.cumsum(rng.normal(0, sd, len(ix)))
        return pd.Series(np.maximum(s, lo) if lo is not None else s, index=ix)

    fred = {
        "CPIAUCSL": idx(260, 0.0024, 0.001, m), "CPILFESL": idx(265, 0.0025, 0.0008, m),
        "UNRATE": lvl(3.7, 0.06, m, 3.4), "PAYEMS": idx(150000, 0.0011, 0.0006, m),
        "INDPRO": idx(100, 0.0004, 0.004, m), "T10Y2Y": lvl(0.3, 0.02, d),
        "BAMLH0A0HYM2": lvl(3.4, 0.03, d, 2.5), "DTWEXBGS": idx(120, 0, 0.003, d),
        "DFII10": lvl(1.8, 0.02, d, 0.5), "ICSA": lvl(225000, 4000, w, 180000),
        "DCOILWTICO": idx(70, 0, 0.018, d),
    }

    tickers = sorted({c[3] for c in config.COUNTRIES} | {s[2] for s in config.SECTORS}
                     | {i[1] for i in config.INDUSTRIES} | {t for v in config.UNIVERSE.values() for t in v})
    px = pd.DataFrame({t: idx(rng.uniform(20, 400), rng.normal(0.0004, 0.0004), rng.uniform(0.008, 0.025), d)
                       for t in tickers})

    fund = {}
    demo_ind = {"TECH": ["Semiconductors", "Software - Application"], "COMM": ["Internet Content & Information", "Entertainment"],
                "DISC": ["Specialty Retail", "Restaurants"], "STAP": ["Packaged Foods", "Discount Stores"],
                "HLTH": ["Biotechnology", "Medical Devices"], "FINL": ["Banks - Diversified", "Capital Markets"],
                "INDU": ["Aerospace & Defense", "Railroads"], "MATL": ["Specialty Chemicals", "Gold"],
                "ENRG": ["Oil & Gas E&P", "Oil & Gas Integrated"], "UTIL": ["Utilities - Regulated Electric", "Utilities - Renewable"],
                "REIT": ["REIT - Specialty", "REIT - Industrial"]}
    for sec, ticks in config.UNIVERSE.items():
        yf_sec = {v: k for k, v in config.YF_SECTOR.items()}[sec]
        for t in ticks:
            price = float(px[t].iloc[-1])
            mcap, fpe = float(rng.lognormal(25.5, 1.0)), float(rng.uniform(8, 45))
            fund[t] = {"shortName": f"{t} (demo)", "sector": yf_sec, "country": "United States",
                       "marketCap": mcap, "forwardPE": fpe,
                       "sharesOutstanding": mcap / price, "forwardEps": price / fpe,
                       "currency": "USD", "financialCurrency": "USD",
                       "industry": demo_ind[sec][len(fund) % 2],
                       "returnOnEquity": float(rng.normal(0.18, 0.12)), "operatingMargins": float(rng.normal(0.2, 0.1)),
                       "debtToEquity": float(rng.uniform(10, 250)),
                       "targetMeanPrice": price * float(rng.normal(1.1, 0.1)), "currentPrice": price,
                       "recommendationMean": float(rng.uniform(1.5, 3.2)), "numberOfAnalystOpinions": 25}
    return {"data": imf, "vintage": "SYNTHETIC DEMO DATA"}, cli, fred, px, fund


def mock_geo():
    """Synthetic geographic-revenue filings (NOT real company data) for demo/preview builds."""
    def filing(acc, filed, period, segs):
        tot = sum(v for _, v in segs)
        return {"accession": acc, "form": "10-K", "filed": filed, "accepted": filed + "T16:05:00.000Z",
                "period_end": period, "status": "ok", "concept": "RevenueFromContractWithCustomerExcludingAssessedTax",
                "fy_end": period, "total_revenue": tot, "reconciled": True, "source": "synthetic demo filing",
                "segments": [{"member": m, "value": v, "share": round(v / tot, 6)} for m, v in segs]}
    return {
        "AAPL": {"cik": 0, "checked_at": "2026-12-01", "filings": [
            filing("demo-aapl-2026", "2026-10-30", "2026-09-26",
                   [("country:US", 160.0), ("demo:GreaterChinaMember", 64.0), ("srt:EuropeMember", 100.0),
                    ("country:JP", 28.0), ("demo:RestOfAsiaPacificMember", 30.0)]),
            filing("demo-aapl-2025", "2025-10-31", "2025-09-27",
                   [("country:US", 150.0), ("demo:GreaterChinaMember", 70.0), ("srt:EuropeMember", 95.0),
                    ("country:JP", 25.0), ("demo:RestOfAsiaPacificMember", 28.0)])]},
        "CAT": {"cik": 0, "checked_at": "2026-12-01", "filings": [
            filing("demo-cat-2025", "2026-02-14", "2025-12-31",
                   [("country:US", 30.0), ("srt:LatinAmericaMember", 6.0), ("srt:EuropeMiddleEastAndAfricaMember", 12.0),
                    ("srt:AsiaPacificMember", 9.0)])]},
        "MCD": {"cik": 0, "checked_at": "2026-12-01", "filings": [
            filing("demo-mcd-2025", "2026-02-20", "2025-12-31",
                   [("country:US", 10.5), ("demo:InternationalOperatedMarketsMember", 13.0),
                    ("demo:InternationalDevelopmentalLicensedMarketsMember", 2.5)])]},
    }


def mock_sector_weights():
    """Synthetic country-ETF sector weights (NOT real fund data) for demo builds and tests."""
    import numpy as np
    rng = np.random.default_rng(11)
    out = {}
    for iso, _n, _name, etf, _c in config.COUNTRIES:
        raw = rng.dirichlet(np.ones(len(config.SECTORS)) * 0.8)
        out[etf] = {code: round(float(w), 4) for (code, _, _), w in zip(config.SECTORS, raw)}
    return out
