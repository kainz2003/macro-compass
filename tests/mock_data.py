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


def mock_company_facts(ticker: str, industry: str | None, mcap: float, seed: int = 0, years: int = 6, restate: bool = True,
                       split: tuple | None = None, issuance: float = 0.01) -> dict:
    """Synthetic SEC Company Facts document (NOT real filings) with the us-gaap tags financials.py reads: annual 10-K
    durations, quarter-end instants, filing dates, and one restated fiscal year (filed later with a different value)
    so point-in-time logic can be exercised."""
    import zlib
    rng = np.random.default_rng(zlib.crc32(ticker.encode()) + seed)
    ind = industry or ""
    bank, ins, reit = ind.startswith("Banks"), ind.startswith("Insurance"), ind.startswith("REIT")
    rev0 = mcap * rng.uniform(0.15, 0.6)
    g = rng.normal(0.08, 0.08)
    margin = float(np.clip(rng.normal(0.18, 0.1), -0.2, 0.5))
    facts: dict = {}

    def add(tag, unit, row):
        facts.setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append(row)
    fy_end = [f"{2026 - years + i}-12-31" for i in range(1, years + 1)]
    rev = rev0
    for i, end in enumerate(fy_end):
        y = int(end[:4])
        start, filed = f"{y}-01-01", f"{y + 1}-02-20"
        rev *= 1 + g + rng.normal(0, 0.04)
        oi = rev * (margin + rng.normal(0, 0.03))
        ni = oi * 0.78
        da = rev * 0.06
        flows = {"Revenues": rev, "OperatingIncomeLoss": oi, "NetIncomeLoss": ni, "GrossProfit": rev * (margin + 0.3),
                 "NetCashProvidedByUsedInOperatingActivities": ni + da, "PaymentsToAcquirePropertyPlantAndEquipment": rev * 0.05,
                 "DepreciationDepletionAndAmortization": da, "InterestExpense": rev * 0.01, "ShareBasedCompensation": rev * 0.02,
                 "ResearchAndDevelopmentExpense": rev * 0.08}
        if bank:
            flows = {"Revenues": rev, "NetIncomeLoss": ni, "InterestIncomeExpenseNet": rev * 0.6, "NoninterestIncome": rev * 0.4,
                     "NoninterestExpense": rev * 0.58, "ProvisionForLoanLeaseAndOtherLosses": rev * 0.06}
        if ins:
            flows.update({"PremiumsEarnedNet": rev * 0.9, "PolicyholderBenefitsAndClaimsIncurredNet": rev * 0.9 * rng.uniform(0.55, 0.8)})
        if reit:
            flows["GainsLossesOnSalesOfInvestmentRealEstate"] = rev * 0.03
        for tag, v in flows.items():
            add(tag, "USD", {"start": start, "end": end, "val": round(v), "form": "10-K", "filed": filed, "fy": y, "fp": "FY"})
        shares = mcap / 100 * (1 + 0.01 * i)
        add("EarningsPerShareDiluted", "USD/shares", {"start": start, "end": end, "val": round(ni / shares, 4), "form": "10-K", "filed": filed})
        add("WeightedAverageNumberOfDilutedSharesOutstanding", "shares", {"start": start, "end": end, "val": round(shares), "form": "10-K", "filed": filed})
        assets = rev * (12 if bank else 3)
        equity = assets * (0.1 if bank else 0.45)
        inst = {"Assets": assets, "Liabilities": assets - equity, "StockholdersEquity": equity, "CashAndCashEquivalentsAtCarryingValue": rev * 0.2,
                "Goodwill": equity * 0.1, "IntangibleAssetsNetExcludingGoodwill": equity * 0.05}
        if bank:
            inst.update({"LoansAndLeasesReceivableNetReportedAmount": assets * 0.55, "Deposits": assets * 0.75, "TierOneRiskBasedCapitalToRiskWeightedAssets": None})
        else:
            ltd = rev * rng.uniform(0.1, 1.2)
            inst.update({"LongTermDebtNoncurrent": ltd * 0.9, "LongTermDebtCurrent": ltd * 0.1, "LongTermDebt": ltd, "InventoryNet": rev * 0.12})
        for tag, v in inst.items():
            if v is None:
                add(tag, "pure", {"end": end, "val": round(float(rng.uniform(0.11, 0.15)), 4), "form": "10-K", "filed": filed})
            else:
                add(tag, "USD", {"end": end, "val": round(v), "form": "10-K", "filed": filed})
    if restate:                                            # fiscal year before last restated in the latest 10-K
        y = int(fy_end[-2][:4])
        row = next(r for r in facts["NetIncomeLoss"]["units"]["USD"] if r["end"] == fy_end[-2])
        add("NetIncomeLoss", "USD", {"start": row["start"], "end": row["end"], "val": round(row["val"] * 0.8), "form": "10-K", "filed": f"{y + 2}-02-20"})
    # cover-page shares outstanding each quarter (as of ~1 month after quarter end, filed ~3 weeks later). Counts are
    # as reported: after a split (date, ratio) the raw count jumps by the ratio.
    sh_rows = []
    base = mcap / 100
    y0 = 2026 - years + 1
    for q in range(4 * years + 1):
        yy, mm = y0 + (q * 3) // 12, (q * 3) % 12 + 2
        asof = f"{yy}-{mm:02d}-01"
        filed = f"{yy}-{mm:02d}-21"
        n = base * (1 + issuance) ** (q / 4)
        if split and asof >= split[0]:
            n *= split[1]
        sh_rows.append({"end": asof, "val": round(n), "filed": filed, "form": "10-Q" if mm != 2 else "10-K", "accn": f"0000-{yy}-{q:03d}"})
    dei = {"EntityCommonStockSharesOutstanding": {"units": {"shares": sh_rows}}}
    return {"entityName": f"{ticker} (synthetic)", "facts": {"us-gaap": facts, "dei": dei}}


def mock_sec_results(fund: dict, today=None) -> dict:
    """Demo SEC results carrying only extracted financials; not SEC-eligible, so Phase 2 verification is unchanged."""
    from compass import financials
    from datetime import date
    today = today or date(2027, 3, 1)
    return {t: {"status": "demo", "eligible": False, "reason": "synthetic demo data (no SEC request)",
                "financials": financials.extract(mock_company_facts(t, f.get("industry"), f.get("marketCap") or 5e10), today)}
            for t, f in fund.items()}


def mock_stock_dataset(n_per_ind: int = 7, start: str = "2012-01-31", months: int = 150, seed: int = 0, gamma: float = 0.0,
                       delist: str | None = None, split: tuple | None = None, macro: bool = True) -> dict:
    """Synthetic point-in-time stock research dataset (NOT market data): monthly total-return and split-adjusted closes,
    SEC-like histories with dated filings and cover-page share counts, SPY/ACWI, CAD/USD, T-bill and macro phases.
    gamma > 0 plants a real effect: stocks that issue fewer shares earn higher subsequent returns."""
    from compass import financials
    from compass import research_data as rd
    from datetime import date
    rng = np.random.default_rng(seed)
    inds = [("TECH", "Software - Application"), ("INDU", "Aerospace & Defense"), ("STAP", "Packaged Foods"), ("HLTH", "Medical Devices")]
    uni, hist, splits = [], {}, {}
    idx = pd.date_range(start, periods=months, freq="ME")
    issuance = {}
    for s, ind in inds:
        for k in range(n_per_ind):
            t = f"{ind[:3].upper()}{k}"
            iss = float(rng.choice([-0.03, -0.01, 0.0, 0.02, 0.05]))
            issuance[t] = iss
            sp_ = split if (split and k == 0 and s == "TECH") else None
            doc = mock_company_facts(t, ind, float(rng.lognormal(24, 0.8)), years=16, split=sp_, issuance=iss, restate=False)
            hist[t] = financials.extract(doc, date(2027, 3, 1))["history"]
            uni.append({"ticker": t, "sector": s, "industry": ind, "country": "United States" if k % 3 else "Canada"})
            if sp_:
                splits[t] = [sp_]
    mkt = rng.normal(0.007, 0.04, months)
    tr, cl = {}, {}
    for u in uni:
        t = u["ticker"]
        r = 0.001 + mkt * rng.uniform(0.8, 1.2) - gamma * issuance[t] + rng.normal(0, 0.05, months)
        p = 50 * np.cumprod(1 + r)
        div = np.cumprod(np.full(months, 1 + 0.02 / 12))       # 2% dividend yield: total return beats price
        tr[t], cl[t] = p, p / div
    tr, cl = pd.DataFrame(tr, index=idx), pd.DataFrame(cl, index=idx)
    if delist:
        tr.loc[pd.Timestamp(delist):, uni[0]["ticker"]] = np.nan
        cl.loc[pd.Timestamp(delist):, uni[0]["ticker"]] = np.nan
    bench = {"SPY": pd.Series(100 * np.cumprod(1 + mkt + 0.0015), index=idx), "ACWI": pd.Series(100 * np.cumprod(1 + mkt * 0.9 + 0.001), index=idx)}
    fx = pd.Series(1.3 + np.cumsum(rng.normal(0, 0.01, months)), index=idx)
    rf = pd.Series(0.002, index=idx)
    ms = None
    if macro:
        per = idx.to_period("M")
        g = pd.Series(3 + 2.5 * np.sin(np.arange(months) / 9), index=per)
        ms = rd.macro_state(g.reindex(pd.period_range(per[0] - 80, per[-1], freq="M")).fillna(3.0), pd.Series(3.0, index=pd.period_range(per[0] - 80, per[-1], freq="M"))).reindex(per)
    return {"universe": uni, "tr": tr, "close": cl, "splits": splits, "histories": hist, "bench": bench, "fx": fx, "rf": rf, "ms": ms,
            "issuance": issuance}
