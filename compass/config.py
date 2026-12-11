"""Static configuration: country set, ETFs, sector map, stock universe, weights.

Everything the pipeline ranks is defined here, so extending coverage is a config change.
"""

# 20 major economies. iso_num matches the world-atlas TopoJSON ids used by the map.
# etf = USD-listed country fund used for the market factor (all priced in USD, so comparable).
COUNTRIES = [
    # iso3, iso_num, name, etf, has_oecd_cli
    ("USA", "840", "United States", "SPY", True),
    ("CAN", "124", "Canada", "EWC", True),
    ("MEX", "484", "Mexico", "EWW", True),
    ("BRA", "076", "Brazil", "EWZ", True),
    ("GBR", "826", "United Kingdom", "EWU", True),
    ("DEU", "276", "Germany", "EWG", True),
    ("FRA", "250", "France", "EWQ", True),
    ("ITA", "380", "Italy", "EWI", True),
    ("ESP", "724", "Spain", "EWP", True),
    ("NLD", "528", "Netherlands", "EWN", True),
    ("CHE", "756", "Switzerland", "EWL", True),
    ("JPN", "392", "Japan", "EWJ", True),
    ("CHN", "156", "China", "MCHI", True),
    ("IND", "356", "India", "INDA", True),
    ("KOR", "410", "South Korea", "EWY", True),
    ("AUS", "036", "Australia", "EWA", True),
    ("IDN", "360", "Indonesia", "EIDO", True),
    ("SAU", "682", "Saudi Arabia", "KSA", False),
    ("TUR", "792", "Turkey", "TUR", True),
    ("ZAF", "710", "South Africa", "EZA", True),
]

# Inflation targets (midpoints) for the "distance from target" factor.
INFLATION_TARGET = {
    "USA": 2.0, "CAN": 2.0, "MEX": 3.0, "BRA": 3.0, "GBR": 2.0, "DEU": 2.0, "FRA": 2.0,
    "ITA": 2.0, "ESP": 2.0, "NLD": 2.0, "CHE": 1.0, "JPN": 2.0, "CHN": 3.0, "IND": 4.0,
    "KOR": 2.0, "AUS": 2.5, "IDN": 2.5, "SAU": 2.0, "TUR": 5.0, "ZAF": 4.5,
}

# The 11 GICS sectors, proxied by the Select Sector SPDRs.
SECTORS = [
    ("TECH", "Information Technology", "XLK"),
    ("COMM", "Communication Services", "XLC"),
    ("DISC", "Consumer Discretionary", "XLY"),
    ("STAP", "Consumer Staples", "XLP"),
    ("HLTH", "Health Care", "XLV"),
    ("FINL", "Financials", "XLF"),
    ("INDU", "Industrials", "XLI"),
    ("MATL", "Materials", "XLB"),
    ("ENRG", "Energy", "XLE"),
    ("UTIL", "Utilities", "XLU"),
    ("REIT", "Real Estate", "XLRE"),
]
SECTOR_NAME = {c: n for c, n, _ in SECTORS}

# yfinance "sector" strings -> our codes.
YF_SECTOR = {
    "Technology": "TECH", "Communication Services": "COMM", "Consumer Cyclical": "DISC",
    "Consumer Defensive": "STAP", "Healthcare": "HLTH", "Financial Services": "FINL",
    "Industrials": "INDU", "Basic Materials": "MATL", "Energy": "ENRG",
    "Utilities": "UTIL", "Real Estate": "REIT",
}

# Industry ETFs (name, etf, sector, inflation_beta) — inflation_beta: +1 benefits from
# rising inflation / commodity prices, -1 hurt (long-duration), 0 neutral.
INDUSTRIES = [
    ("Semiconductors", "SMH", "TECH", 0),
    ("Software", "IGV", "TECH", -1),
    ("Biotech", "XBI", "HLTH", -1),
    ("Medical devices", "IHI", "HLTH", 0),
    ("Regional banks", "KRE", "FINL", 1),
    ("Brokers & exchanges", "IAI", "FINL", 0),
    ("Insurance", "KIE", "FINL", 1),
    ("Aerospace & defense", "ITA", "INDU", 0),
    ("Transports", "IYT", "INDU", 0),
    ("Infrastructure", "PAVE", "INDU", 1),
    ("Homebuilders", "XHB", "DISC", -1),
    ("Retail", "XRT", "DISC", 0),
    ("Metals & mining", "XME", "MATL", 1),
    ("Gold miners", "GDX", "MATL", 1),
    ("Copper miners", "COPX", "MATL", 1),
    ("Oil & gas E&P", "XOP", "ENRG", 1),
    ("Oil services", "OIH", "ENRG", 1),
    ("Uranium", "URA", "ENRG", 1),
    ("Clean energy", "ICLN", "UTIL", -1),
    ("Food & beverage", "PBJ", "STAP", 0),
    ("Internet", "FDN", "COMM", -1),
    ("Cybersecurity", "CIBR", "TECH", -1),
    ("Pharma", "IHE", "HLTH", 0),
    ("Data-center REITs & towers", "SRVR", "REIT", -1),
]

# Stock universe: ~14 large, liquid names per sector (US listings incl. ADRs).
# Sector here is a fallback; yfinance's own sector string is preferred when present.
UNIVERSE = {
    "TECH": ["AAPL", "MSFT", "NVDA", "AVGO", "ORCL", "AMD", "CRM", "ADBE", "CSCO", "ACN",
             "TXN", "QCOM", "INTU", "AMAT", "MU", "TSM", "ASML", "SAP", "NOW", "LRCX"],
    "COMM": ["GOOGL", "META", "NFLX", "TMUS", "DIS", "VZ", "T", "CMCSA", "SPOT", "EA",
             "TTWO", "CHTR", "SE", "BIDU"],
    "DISC": ["AMZN", "TSLA", "HD", "MCD", "BKNG", "LOW", "TJX", "NKE", "SBUX", "CMG",
             "MELI", "TM", "BABA", "RACE", "ORLY"],
    "STAP": ["WMT", "COST", "PG", "KO", "PEP", "PM", "MDLZ", "MO", "CL", "KMB", "UL",
             "DEO", "KDP", "GIS"],
    "HLTH": ["LLY", "UNH", "JNJ", "ABBV", "MRK", "TMO", "ABT", "ISRG", "AMGN", "DHR",
             "NVO", "AZN", "VRTX", "SYK", "BSX"],
    "FINL": ["JPM", "V", "MA", "BAC", "WFC", "GS", "MS", "BLK", "SPGI", "AXP", "C",
             "SCHW", "PGR", "CB", "HSBC", "RY"],
    "INDU": ["GE", "CAT", "RTX", "UNP", "HON", "ETN", "DE", "LMT", "UBER", "BA", "PH",
             "WM", "GD", "CP", "TT"],
    "MATL": ["LIN", "SHW", "APD", "FCX", "ECL", "NEM", "NUE", "DOW", "CTVA", "BHP",
             "RIO", "VALE", "SCCO", "MLM"],
    "ENRG": ["XOM", "CVX", "COP", "EOG", "SLB", "PSX", "MPC", "OXY", "VLO", "WMB",
             "SHEL", "BP", "TTE", "CNQ", "KMI"],
    "UTIL": ["NEE", "SO", "DUK", "CEG", "SRE", "AEP", "D", "EXC", "PCG", "XEL", "VST",
             "NGG", "PEG", "ED"],
    "REIT": ["PLD", "AMT", "EQIX", "WELL", "SPG", "PSA", "O", "DLR", "CCI", "VICI",
             "AVB", "EQR", "IRM", "EXR"],
}

# FRED series for the US macro panel (fredgraph CSV endpoint; no key needed).
FRED_SERIES = {
    "CPIAUCSL": "Headline CPI (index)",
    "CPILFESL": "Core CPI (index)",
    "UNRATE": "Unemployment rate",
    "PAYEMS": "Nonfarm payrolls (000s)",
    "INDPRO": "Industrial production (index)",
    "T10Y2Y": "10y-2y Treasury spread",
    "BAMLH0A0HYM2": "High-yield OAS",
    "DTWEXBGS": "Broad trade-weighted dollar",
    "DFII10": "10y real yield (TIPS)",
    "ICSA": "Initial jobless claims",
    "DCOILWTICO": "WTI crude oil",
}

IMF_INDICATORS = {
    "NGDP_RPCH": "Real GDP growth, %",
    "PCPIPCH": "CPI inflation, avg %",
    "LUR": "Unemployment rate, %",
}

# Composite weights. Missing factors are dropped and the rest re-normalised.
COUNTRY_WEIGHTS = {"growth": 0.25, "inflation": 0.15, "labor": 0.10, "lead": 0.25, "market": 0.25}
SECTOR_WEIGHTS = {"regime": 0.40, "momentum": 0.35, "trend": 0.25}
INDUSTRY_WEIGHTS = {"regime": 0.40, "momentum": 0.35, "trend": 0.25}
STOCK_WEIGHTS = {"regime": 0.30, "momentum": 0.25, "quality": 0.20, "value": 0.15, "analyst": 0.10}
# Phase 5 governance: every change to the weights above needs a new version, an effective date and a changelog
# line. Research output (docs/research) is never applied automatically; promotion is a manual edit here after
# compass.research.decide() passes and the result has been reviewed.
MODEL = {
    "version": "1.0.0",
    "effective": "2026-12-07",
    "changelog": [
        {"version": "1.0.0", "effective": "2026-12-07",
         "note": "First versioned configuration; weights unchanged since Phase 1. Phase 5 research: retain (inconclusive)."},
    ],
    "auto_apply_research": False,
    "paper": {"portfolio": "geo-10-conviction", "frequency": "monthly", "ledger": "paper.json"},
}

# Stage 6 research model: macro allocation (exposure, sector budgets) separated from relative selection. Frozen
# rules from compass/separation.py PRIMARY; runs in paper mode only and never changes the production weights above.
RESEARCH_MODEL = {
    "id": "separated", "version": "0.1.0", "frozen": "2026-12-07", "status": "paper",
    "exposure": {"signal": "US phase = Contraction", "risk_off_equity": 0.5},
    "tilt_scale": 0.5,                    # sector budget multiplier = max(0, 1 + 0.5 * production tilt / 2)
    "select_share": 0.25,                 # top 25% of industries within each sector by relative score (min. one)
    "relative_weights": {"momentum": 0.5, "trend": 0.5},
    "max_position": 0.25,
    "ledger": "paper_research.json",
}


# Sector tilts by business-cycle phase (+2 strong overweight ... -2 strong underweight).
# Source: the "When to Own What" regime framework (Fidelity/NBER cycle studies).
PHASE_TILTS = {
    "Recovery":    {"FINL": 2, "DISC": 2, "INDU": 1, "MATL": 1, "REIT": 1, "TECH": 1,
                    "COMM": 0, "ENRG": -1, "HLTH": -1, "STAP": -2, "UTIL": -2},
    "Expansion":   {"TECH": 2, "INDU": 1, "COMM": 1, "DISC": 1, "ENRG": 1, "FINL": 0,
                    "MATL": 0, "REIT": 0, "HLTH": -1, "STAP": -1, "UTIL": -1},
    "Slowdown":    {"ENRG": 2, "MATL": 1, "HLTH": 1, "STAP": 1, "UTIL": 1, "INDU": 0,
                    "FINL": -1, "COMM": 0, "REIT": -1, "DISC": -2, "TECH": -1},
    "Contraction": {"STAP": 2, "HLTH": 2, "UTIL": 2, "COMM": 1, "REIT": 0, "TECH": -1,
                    "ENRG": -1, "MATL": -1, "DISC": -1, "FINL": -2, "INDU": -2},
}
# Inflation overlay: added when inflation is rising (sign flipped when falling).
INFLATION_TILT = {"ENRG": 1, "MATL": 1, "FINL": 0.5, "STAP": 0, "INDU": 0, "HLTH": 0,
                  "COMM": 0, "DISC": -0.5, "TECH": -1, "REIT": -1, "UTIL": -0.5}

PHASE_NOTE = {
    "Recovery": "Leading indicators below trend but turning up: early-cycle, credit and consumer names lead.",
    "Expansion": "Above trend and still improving: growth and cyclicals carry the market.",
    "Slowdown": "Above trend but rolling over: real assets and defensives start to outperform.",
    "Contraction": "Below trend and falling: defensives and quality balance sheets lead.",
}

# ------------------------------------------------------------------ freshness & validation
# Publication frequency of each FRED series; drives its staleness threshold.
FRED_FREQUENCY = {
    "CPIAUCSL": "monthly", "CPILFESL": "monthly", "UNRATE": "monthly", "PAYEMS": "monthly",
    "INDPRO": "monthly", "T10Y2Y": "daily", "BAMLH0A0HYM2": "daily", "DTWEXBGS": "daily",
    "DFII10": "daily", "ICSA": "weekly", "DCOILWTICO": "daily",
}

# Maximum age in calendar days, measured from the observation date as published (FRED and OECD
# date monthly observations at the start of the month), or from the IMF WEO release month.
FRESHNESS = {
    "imf": {"max_age_days": 240},                 # WEO: April + October, so ~183 days between editions
    "oecd_cli": {"max_age_days": 100},            # monthly, released ~6-9 weeks after the month
    "fred": {"daily": 10, "weekly": 17, "monthly": 100,
             "overrides": {"DTWEXBGS": 14}},      # broad dollar index is posted with ~1 week lag
    "prices": {"max_age_days": 6},                # trading days; covers long weekends
}

# Hard checks a new data.json must pass before it replaces the previous one.
VALIDATION = {
    "min_prices": 50,            # tickers with price history
    "min_imf_countries": 10,     # countries with a next-year GDP forecast
    "min_fred_series": 0,
    "min_oecd_pct": 0.0,
    "fail_on_stale": False,      # stale data is flagged in meta; set True to block the update instead
}

# A fundamentals record is valid only if at least one of these fields is populated.
FUNDAMENTAL_VALID_FIELDS = ["marketCap", "forwardPE", "trailingPE", "returnOnEquity",
                            "operatingMargins", "currentPrice", "targetMeanPrice"]

# ------------------------------------------------------------------ Phase 2: fundamental verification
# Tolerances for recalculated / independently sourced values. A value "agrees" if it is within
# EITHER the absolute OR the relative tolerance of the comparison value.
VERIFICATION = {
    "mcap_rel_tol": 0.05,         # provider market cap vs price x shares outstanding
    "shares_rel_tol": 0.05,       # provider shares outstanding vs SEC cover-page shares
    "fpe_rel_tol": 0.10,          # provider forward P/E vs price / forward EPS
    "price_rel_tol": 0.10,        # provider current price vs last daily close
    "roe_abs_tol": 0.05, "roe_rel_tol": 0.20,            # provider ROE vs SEC TTM NI / avg equity
    "margin_abs_tol": 0.03, "margin_rel_tol": 0.15,      # provider op. margin vs SEC TTM OI / revenue
    # Ranges outside which an UNVERIFIED value is treated as anomalous (excluded from scoring and
    # flagged, not declared wrong). A value outside the range that SEC data confirms is kept.
    "plausible": {"roe": [-1.0, 1.0], "op_margin": [-1.0, 1.0], "debt_to_equity": [0.0, 1000.0],
                  "forward_pe": [0.0, 150.0], "upside": [-0.5, 1.0]},
    "min_analysts": 5,            # consensus target/recommendation used only with >= this many estimates
    "sec_max_age_days": 200,      # SEC reporting period end older than this is flagged as stale
    "on_discrepancy": "exclude",  # "exclude": drop disputed provider value; "use_sec": score on SEC value
    "provisional_min_coverage": 0.8,  # stock scores built on less factor weight than this are provisional
}

# Events & Earnings pipeline (compass.earnings; workflow .github/workflows/earnings.yml)
EARNINGS = {
    "days_ahead": 14,                  # "upcoming" window
    "days_back": 7,                    # "recently reported" window
    "rotation_days": 5,                # scheduled runs re-check every company at least this often (991 / 5 ~ 200 a day)
    "max_per_run": 250,                # hard cap on symbols per run unless scope=full is requested explicitly
    "reconcile_tolerance": 0.02,       # Yahoo vs SEC, same period: within 2% = reconciled
    # The site is private (Cloudflare Access; workflows refuse to commit/deploy while GitHub Pages is enabled - see
    # compass/privacy.py), so Yahoo estimates, surprises and calendar dates are part of the site's events data. Yahoo
    # data stay labelled "unverified" and never replace SEC-verified values. Set False if the site is ever made public.
    "publish_yahoo_fields": True,
    "private_dir": "research/cache/earnings",   # override with EARNINGS_PRIVATE_DIR
}

SEC = {
    "enabled": True,
    # SEC asks automated clients to identify themselves with a contact; set SEC_USER_AGENT
    # (e.g. "Your Name you@example.com") as an environment variable / Actions secret.
    "user_agent": "macro-compass/1.0 (+https://github.com)",
    "pause": 0.15,                # seconds between requests (SEC limit is 10 requests/second)
}

# ------------------------------------------------------------------ Phase 3: industries, geography, history
# Yahoo "industry" string -> one of the 24 industry ETF proxies above. Unmapped industries fall back
# to their sector proxy (no industry ETF is claimed for them).
INDUSTRY_MAP = {
    "Semiconductors": "SMH", "Semiconductor Equipment & Materials": "SMH",
    "Software - Infrastructure": "IGV", "Software - Application": "IGV",
    "Biotechnology": "XBI", "Medical Devices": "IHI", "Medical Instruments & Supplies": "IHI",
    "Drug Manufacturers - General": "IHE", "Drug Manufacturers - Specialty & Generic": "IHE",
    "Banks - Regional": "KRE", "Capital Markets": "IAI", "Financial Data & Stock Exchanges": "IAI",
    "Insurance - Property & Casualty": "KIE", "Insurance - Diversified": "KIE", "Insurance - Life": "KIE",
    "Insurance - Reinsurance": "KIE", "Insurance Brokers": "KIE",
    "Aerospace & Defense": "ITA", "Railroads": "IYT", "Integrated Freight & Logistics": "IYT",
    "Trucking": "IYT", "Airlines": "IYT",
    "Engineering & Construction": "PAVE", "Building Products & Equipment": "PAVE",
    "Building Materials": "PAVE", "Infrastructure Operations": "PAVE",
    "Residential Construction": "XHB", "Home Improvement Retail": "XHB",
    "Specialty Retail": "XRT", "Discount Stores": "XRT", "Apparel Retail": "XRT", "Department Stores": "XRT",
    "Internet Retail": "FDN", "Internet Content & Information": "FDN",
    "Other Industrial Metals & Mining": "XME", "Steel": "XME", "Copper": "COPX", "Gold": "GDX",
    "Oil & Gas E&P": "XOP", "Oil & Gas Integrated": "XOP", "Oil & Gas Refining & Marketing": "XOP",
    "Oil & Gas Equipment & Services": "OIH", "Uranium": "URA", "Utilities - Renewable": "ICLN",
    "Beverages - Non-Alcoholic": "PBJ", "Beverages - Wineries & Distilleries": "PBJ",
    "Beverages - Brewers": "PBJ", "Packaged Foods": "PBJ", "Confectioners": "PBJ", "Food Distribution": "PBJ",
    "REIT - Specialty": "SRVR",
}

# Geographic revenue exposure (SEC XBRL segment facts) -> the 20 covered economies.
_EUROPE = ["GBR", "DEU", "FRA", "ITA", "ESP", "NLD", "CHE"]
_APAC = ["JPN", "CHN", "IND", "KOR", "AUS", "IDN"]
_AMERICAS = ["USA", "CAN", "MEX", "BRA"]
GEO = {
    "iso2": {"US": "USA", "CA": "CAN", "MX": "MEX", "BR": "BRA", "GB": "GBR", "DE": "DEU", "FR": "FRA",
             "IT": "ITA", "ES": "ESP", "NL": "NLD", "CH": "CHE", "JP": "JPN", "CN": "CHN", "IN": "IND",
             "KR": "KOR", "AU": "AUS", "ID": "IDN", "SA": "SAU", "TR": "TUR", "ZA": "ZAF"},
    # standard (srt / us-gaap) region members: label, covered economies (equal-weighted proxy)
    "regions": {
        "AmericasMember": ("Americas", _AMERICAS), "NorthAmericaMember": ("North America", ["USA", "CAN", "MEX"]),
        "LatinAmericaMember": ("Latin America", ["MEX", "BRA"]), "SouthAmericaMember": ("South America", ["BRA"]),
        "EuropeMember": ("Europe", _EUROPE),
        "EuropeMiddleEastAndAfricaMember": ("EMEA", _EUROPE + ["SAU", "TUR", "ZAF"]),
        "EMEAMember": ("EMEA", _EUROPE + ["SAU", "TUR", "ZAF"]),
        "AsiaPacificMember": ("Asia-Pacific", _APAC), "AsiaMember": ("Asia", ["JPN", "CHN", "IND", "KOR", "IDN"]),
        "MiddleEastMember": ("Middle East", ["SAU", "TUR"]), "AfricaMember": ("Africa", ["ZAF"]),
        "NonUsMember": ("Outside the US", [c for c in _AMERICAS + _EUROPE + _APAC + ["SAU", "TUR", "ZAF"] if c != "USA"]),
    },
    # company-specific members, matched on the member name (first match wins); labelled as inferred
    "keywords": [
        ("unitedstates", "United States", ["USA"]), ("greaterchina", "Greater China", ["CHN"]),
        ("china", "China", ["CHN"]), ("japan", "Japan", ["JPN"]), ("unitedkingdom", "United Kingdom", ["GBR"]),
        ("germany", "Germany", ["DEU"]), ("france", "France", ["FRA"]), ("canada", "Canada", ["CAN"]),
        ("mexico", "Mexico", ["MEX"]), ("brazil", "Brazil", ["BRA"]), ("india", "India", ["IND"]),
        ("korea", "South Korea", ["KOR"]), ("australia", "Australia", ["AUS"]),
        ("switzerland", "Switzerland", ["CHE"]), ("netherlands", "Netherlands", ["NLD"]),
        ("restofasiapacific", "Rest of Asia-Pacific", _APAC), ("asiapacific", "Asia-Pacific", _APAC),
        ("southeastasia", "Southeast Asia", ["IDN"]),
        ("asia", "Asia", ["JPN", "CHN", "IND", "KOR", "IDN"]), ("emea", "EMEA", _EUROPE + ["SAU", "TUR", "ZAF"]),
        ("europe", "Europe", _EUROPE), ("latinamerica", "Latin America", ["MEX", "BRA"]),
        ("northamerica", "North America", ["USA", "CAN", "MEX"]), ("americas", "Americas", _AMERICAS),
    ],
    "concepts": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                 "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
                 "Revenue", "RevenueFromContractsWithCustomers"],          # last two: ifrs-full
    "axes": ["StatementGeographicalAxis", "GeographicalAreasAxis"],
    "annual_forms": ["10-K", "20-F", "40-F"],
    "max_filings": 3,            # latest annual reports kept per company (point-in-time exposure history)
    "recheck_days": 7,           # how often EDGAR is asked for a newer annual report
    "max_new_per_run": 60,       # XBRL instances downloaded per run (latest reports first)
    "reconcile_tol": 0.015,      # segment subset must sum to total revenue within 1.5%
}

# Exposure-weighted macro alignment (country composite scores are cross-sectional: 50 = average).
EXPOSURE = {"supportive": 55.0, "challenging": 45.0, "high_coverage": 0.8, "medium_coverage": 0.5,
            "max_broad_share_high": 0.3}

HISTORY = {
    "price_period": "5y",        # daily prices fetched (scoring still uses only the latest 252 days)
    "cli_start": "2019-01",      # OECD CLI history kept for reconstruction (scores use latest months only)
    "schema": 1,
}

# ------------------------------------------------------------------ Phase 4: recommendations, portfolio, backtest
# Extra price series: benchmarks, cash/FX handled via FRED, and country-industry ETFs used as opportunity proxies.
EXTRA_PRICE_TICKERS = ["ACWI", "KWEB", "CQQQ", "EUFN"]
FRED_SERIES.update({"DTB3": "3-month Treasury bill rate", "DEXCAUS": "CAD per USD"})
FRED_FREQUENCY.update({"DTB3": "daily", "DEXCAUS": "daily"})
# Phase 6B: 10-year Treasury yield, the risk-free rate for research valuations (not used by production scores)
FRED_SERIES.update({"DGS10": "10-year Treasury yield"})
FRED_FREQUENCY.update({"DGS10": "daily"})

# Country x industry combinations with a dedicated US-listed ETF. Everything else uses the country's broad
# ETF (flagged as a broad-market proxy) or, for the US, the industry ETF itself.
_EU = ["GBR", "DEU", "FRA", "ITA", "ESP", "NLD", "CHE"]
OPPORTUNITY_ETFS = {("CHN", "FDN"): "KWEB", ("CHN", "IGV"): "CQQQ", ("CHN", "SMH"): "CQQQ", ("CHN", "CIBR"): "CQQQ"}
# Regional industry ETFs form ONE regional idea: macro and local fit are equal-weighted across member economies,
# and the position counts as regional (not single-country) exposure.
REGIONAL_ETFS = {"EUFN": {"code": "EUR", "label": "Europe", "members": _EU, "industries": ["KRE", "IAI", "KIE"]}}

# Asset-class leanings by growth/inflation quadrant (the "When to Own What" framework); a framework
# mapping shown with every country, not a forecast.
ASSET_CLASS_BY_QUADRANT = {
    "Goldilocks": {"Equities": 1, "Government bonds": 1, "Credit": 1, "Commodities": 0, "Cash": -1},
    "Reflation": {"Equities": 1, "Government bonds": -1, "Credit": 0, "Commodities": 1, "Cash": -1},
    "Stagflation": {"Equities": -1, "Government bonds": -1, "Credit": -1, "Commodities": 1, "Cash": 1},
    "Disinflationary slowdown": {"Equities": -1, "Government bonds": 1, "Credit": -1, "Commodities": -1, "Cash": 1},
}

RECOMMEND = {
    # industry recommendation = existing industry composite (unchanged weights) blended with the
    # exposure-weighted macro score of its constituents' reported revenue, when >= min_geo_industries have it
    "industry_weights": {"composite": 0.8, "geo_macro": 0.2},
    "min_geo_industries": 3,
    # country x industry opportunity score
    "opportunity_weights": {"country_macro": 0.35, "local_fit": 0.30, "theme_price": 0.20, "proxy_price": 0.15},
    "max_per_country": 2, "max_per_industry": 3,      # diversity rules for the opportunity top 10
    # a country x industry idea held through a broad country ETF is eligible only if the industry's sector is
    # at least this share of that ETF (Yahoo fund sector weights); US and dedicated-ETF combos always eligible
    "min_materiality": 0.10,
    "full_materiality": 0.30,     # sector weight at which industry-specific signals count in full
    # conviction (position sizing input, separate from the score)
    "conviction_scale": 30.0,     # points above 50 for full signal strength
    "high": 0.45, "medium": 0.20,
    "min_score": 55.0,            # below this a candidate gets no capital
}

PORTFOLIO = {
    "max_position": {5: 0.25, 10: 0.15},   # per-position cap by portfolio size
    "max_country": 0.40, "max_sector": 0.40,
    "full_conviction": 0.45,     # conviction at which a position receives its full 1/N slot
    "max_slot_multiple": 1.5,    # high conviction may take up to 1.5x its slot (before caps)
    "rebalance_band": 0.005,     # trades smaller than 0.5% of NAV are skipped
}

BACKTEST = {
    "cost_bps": 10.0,            # one-way cost per unit of turnover (commission + half spread), in basis points
    "execution_lag_days": 1,     # signal at the close of day t, trade at the close of the next trading day
    "cli_publication_lag_days": 45,
    "default_years": 2,
    "benchmarks": ["SPY", "ACWI"],
    "grid": {"universe": ["industry", "geo"], "top": [5, 10], "weighting": ["conviction", "equal"],
             "rebalance": ["monthly", "quarterly"]},
}

# Yahoo fund sector-weighting keys -> our sector codes
YF_FUND_SECTOR = {"technology": "TECH", "communication_services": "COMM", "consumer_cyclical": "DISC",
                  "consumer_defensive": "STAP", "healthcare": "HLTH", "financial_services": "FINL",
                  "industrials": "INDU", "basic_materials": "MATL", "energy": "ENRG", "utilities": "UTIL",
                  "realestate": "REIT"}


# ------------------------------------------------------------------ Phase 6A: industry-aware stock scoring (stock-v2)
# Research model shown beside the production stock score; it does not feed recommendations, portfolios or backtests.
# Weights are set from industry economics (documented in compass/stockscore.py), NOT fitted to returns. Any change
# needs a version bump here.
STOCK_V2 = {
    "version": "2.0.0", "effective": "2026-12-08", "status": "research",
    "min_peers": 5,            # comparable companies (incl. the stock) needed for a peer-relative metric score
    "shrink_k": 5,             # small-group shrinkage: w = n / (n + k) on the narrow group, rest on the broader group
    "min_narrow": 3,           # below this the narrow group gets no weight
    "z_clip": 2.5,             # robust z (median / 1.4826 MAD) clipped here; score = 50 + 20 z (production mapping)
    "abs_blend": {"quality": 0.4, "growth": 0.3, "valuation": 0.25, "balance": 0.5, "operating": 0.4, "momentum": 0.0},
    "factors": ["quality", "growth", "momentum", "valuation", "balance", "operating"],
    # net share issuance (experimental): the current share count must be recent and the historical count must sit close
    # to the requested lookback date, otherwise the measure is left missing (never relabelled)
    "issuance": {"max_current_age_months": 6, "max_lookback_gap_months": 4},
}

# Yahoo industry -> archetype. Peer groups are the Yahoo industry itself (narrowest), then the archetype, then
# the sector. Industries not listed fall back to the sector default (low classification confidence).
ARCHETYPE_INDUSTRIES = {
    "bank": ["Banks - Diversified", "Banks - Regional"],
    "insurer": ["Insurance - Property & Casualty", "Insurance - Diversified", "Insurance - Life", "Insurance - Reinsurance",
                "Insurance - Specialty"],
    "financial_services": ["Credit Services", "Capital Markets", "Financial Data & Stock Exchanges", "Asset Management",
                           "Insurance Brokers", "Financial Conglomerates"],
    "software": ["Software - Application", "Software - Infrastructure", "Information Technology Services"],
    "semiconductors": ["Semiconductors", "Semiconductor Equipment & Materials"],
    "hardware": ["Consumer Electronics", "Communication Equipment", "Computer Hardware", "Electronic Components",
                 "Scientific & Technical Instruments"],
    "internet_media": ["Internet Content & Information", "Internet Retail", "Electronic Gaming & Multimedia", "Entertainment",
                       "Travel Services", "Advertising Agencies", "Broadcasting"],
    "telecom": ["Telecom Services"],
    "pharma": ["Drug Manufacturers - General", "Drug Manufacturers - Specialty & Generic"],
    "biotech": ["Biotechnology"],
    "healthcare": ["Medical Devices", "Medical Instruments & Supplies", "Diagnostics & Research", "Healthcare Plans",
                   "Medical Care Facilities", "Health Information Services", "Medical Distribution"],
    "mining": ["Other Industrial Metals & Mining", "Copper", "Gold", "Silver", "Steel", "Aluminum", "Other Precious Metals & Mining",
               "Coking Coal", "Uranium"],
    "chemicals": ["Specialty Chemicals", "Chemicals", "Agricultural Inputs", "Building Materials", "Paper & Paper Products",
                  "Packaging & Containers"],
    "energy_upstream": ["Oil & Gas E&P", "Oil & Gas Integrated", "Oil & Gas Equipment & Services", "Oil & Gas Drilling"],
    "energy_midstream": ["Oil & Gas Midstream", "Oil & Gas Refining & Marketing"],
    "utility": ["Utilities - Regulated Electric", "Utilities - Diversified", "Utilities - Regulated Gas",
                "Utilities - Independent Power Producers", "Utilities - Renewable", "Utilities - Regulated Water"],
    "reit": [],                # every "REIT - ..." industry (prefix rule)
    "staples": ["Household & Personal Products", "Beverages - Non-Alcoholic", "Beverages - Wineries & Distilleries",
                "Beverages - Brewers", "Packaged Foods", "Confectioners", "Tobacco", "Discount Stores", "Food Distribution",
                "Grocery Stores", "Farm Products"],
    "discretionary": ["Restaurants", "Auto Manufacturers", "Auto Parts", "Home Improvement Retail", "Apparel Retail",
                      "Specialty Retail", "Footwear & Accessories", "Residential Construction", "Leisure", "Luxury Goods",
                      "Department Stores", "Lodging", "Resorts & Casinos", "Apparel Manufacturing"],
    "industrials": ["Aerospace & Defense", "Railroads", "Farm & Heavy Construction Machinery", "Specialty Industrial Machinery",
                    "Conglomerates", "Building Products & Equipment", "Waste Management", "Integrated Freight & Logistics",
                    "Trucking", "Airlines", "Engineering & Construction", "Electrical Equipment & Parts",
                    "Industrial Distribution", "Rental & Leasing Services", "Specialty Business Services"],
}
SECTOR_DEFAULT_ARCHETYPE = {"TECH": "hardware", "COMM": "internet_media", "DISC": "discretionary", "STAP": "staples",
                            "HLTH": "healthcare", "FINL": "financial_services", "INDU": "industrials", "MATL": "chemicals",
                            "ENRG": "energy_upstream", "UTIL": "utility", "REIT": "reit"}

# Metrics used by each archetype (definitions, directions, anchors and sources: compass/metrics.py CATALOG) and the
# factor weights. Factor weights sum to 1; a factor with no usable metric is dropped and the rest re-weighted.
_MOM = ["mom_12_1", "mom_6m"]
ARCHETYPES = {
    "bank": {"label": "Bank", "metrics": ["roe", "rotce", "eps_growth", "tangible_book_yield", "earnings_yield", "fwd_earnings_yield",
                                          "capital_ratio", "equity_to_assets", "nii_to_assets", "cost_of_risk", "efficiency_ratio", "dilution"] + _MOM,
             "weights": {"quality": 0.20, "growth": 0.10, "momentum": 0.15, "valuation": 0.20, "balance": 0.15, "operating": 0.20},
             "why": "Returns on (tangible) equity, capital strength, credit costs and price versus tangible book drive bank value; "
                    "operating margin and EV multiples are meaningless for a balance-sheet business."},
    "insurer": {"label": "Insurer", "metrics": ["roe", "premium_growth", "eps_growth", "book_yield", "earnings_yield", "fwd_earnings_yield",
                                                "equity_to_assets", "loss_ratio", "dilution"] + _MOM,
                "weights": {"quality": 0.25, "growth": 0.10, "momentum": 0.15, "valuation": 0.20, "balance": 0.10, "operating": 0.20},
                "why": "Underwriting quality (loss ratio), return on equity, premium growth and price to book."},
    "financial_services": {"label": "Fee-based / capital-markets financial",
                           "metrics": ["roe", "op_margin", "rev_growth", "eps_growth", "earnings_yield", "fwd_earnings_yield",
                                       "equity_to_assets", "dilution"] + _MOM,
                           "weights": {"quality": 0.30, "growth": 0.20, "momentum": 0.20, "valuation": 0.20, "balance": 0.10, "operating": 0.0},
                           "why": "Asset-light franchises (payments, exchanges, asset managers, brokers): profitability, growth and earnings valuation."},
    "software": {"label": "Software and IT services",
                 "metrics": ["rev_growth", "gross_margin", "op_margin", "fcf_margin", "roic", "sbc_to_revenue", "dilution",
                             "fcf_yield", "fwd_earnings_yield", "net_debt_ebitda", "rpo_coverage"] + _MOM,
                 "weights": {"quality": 0.25, "growth": 0.25, "momentum": 0.20, "valuation": 0.15, "balance": 0.05, "operating": 0.10},
                 "why": "Recurring growth, gross and free-cash-flow margins, returns on capital and dilution from stock pay."},
    "semiconductors": {"label": "Semiconductors",
                       "metrics": ["rev_growth", "gross_margin", "op_margin", "roic", "earnings_variability", "inventory_trend",
                                   "fcf_yield", "fwd_earnings_yield", "normalized_earnings_yield", "net_debt_ebitda"] + _MOM,
                       "weights": {"quality": 0.25, "growth": 0.15, "momentum": 0.20, "valuation": 0.15, "balance": 0.10, "operating": 0.15},
                       "why": "A cyclical, capital-heavy industry: margins and returns through the cycle, inventory discipline, "
                              "valuation on normalised as well as current earnings."},
    "hardware": {"label": "Technology hardware",
                 "metrics": ["rev_growth", "gross_margin", "op_margin", "roic", "fcf_margin", "fcf_yield", "earnings_yield",
                             "fwd_earnings_yield", "net_debt_ebitda"] + _MOM,
                 "weights": {"quality": 0.30, "growth": 0.15, "momentum": 0.20, "valuation": 0.20, "balance": 0.15, "operating": 0.0},
                 "why": "Margins, returns on capital and cash conversion; valuation on earnings and free cash flow."},
    "internet_media": {"label": "Internet and media",
                       "metrics": ["rev_growth", "op_margin", "fcf_margin", "roic", "dilution", "fcf_yield", "fwd_earnings_yield",
                                   "net_debt_ebitda"] + _MOM,
                       "weights": {"quality": 0.25, "growth": 0.25, "momentum": 0.20, "valuation": 0.20, "balance": 0.10, "operating": 0.0},
                       "why": "Growth with operating leverage and cash generation."},
    "telecom": {"label": "Telecom",
                "metrics": ["rev_growth", "op_margin", "fcf_margin", "fcf_yield", "earnings_yield", "net_debt_ebitda", "interest_coverage"] + _MOM,
                "weights": {"quality": 0.20, "growth": 0.10, "momentum": 0.15, "valuation": 0.25, "balance": 0.30, "operating": 0.0},
                "why": "Mature, capital-intensive and leveraged: free-cash-flow yield and balance-sheet risk dominate."},
    "pharma": {"label": "Pharmaceuticals",
               "metrics": ["rev_growth", "eps_growth", "op_margin", "fcf_margin", "roic", "fcf_yield", "earnings_yield",
                           "fwd_earnings_yield", "net_debt_ebitda"] + _MOM,
               "weights": {"quality": 0.30, "growth": 0.20, "momentum": 0.15, "valuation": 0.20, "balance": 0.15, "operating": 0.0},
               "why": "Profitability and cash flow of the marketed portfolio; pipeline and patent data are not available reliably."},
    "biotech": {"label": "Biotechnology",
                "metrics": ["rev_growth", "op_margin", "cash_runway", "ev_sales_yield", "earnings_yield", "dilution"] + _MOM,
                "weights": {"quality": 0.10, "growth": 0.25, "momentum": 0.25, "valuation": 0.15, "balance": 0.25, "operating": 0.0},
                "why": "Many are pre-profit: growth, funding runway and dilution matter more than current earnings multiples."},
    "healthcare": {"label": "Medical technology and healthcare services",
                   "metrics": ["rev_growth", "gross_margin", "op_margin", "roic", "earnings_variability", "fcf_yield", "earnings_yield",
                               "fwd_earnings_yield", "net_debt_ebitda"] + _MOM,
                   "weights": {"quality": 0.30, "growth": 0.20, "momentum": 0.20, "valuation": 0.20, "balance": 0.10, "operating": 0.0},
                   "why": "Steady growth, margins and returns on capital."},
    "mining": {"label": "Mining and metals",
               "metrics": ["roic", "ebitda_margin", "rev_growth", "normalized_earnings_yield", "fcf_yield", "ebitda_ev", "net_debt_ebitda",
                           "earnings_variability"] + _MOM,
               "weights": {"quality": 0.15, "growth": 0.10, "momentum": 0.20, "valuation": 0.25, "balance": 0.20, "operating": 0.10},
               "why": "Commodity price takers: cost position (EBITDA margin as proxy), leverage and valuation on normalised earnings. "
                      "Production, reserves and AISC are not in standard filings data."},
    "chemicals": {"label": "Chemicals and materials",
                  "metrics": ["roic", "ebitda_margin", "op_margin", "rev_growth", "earnings_variability", "normalized_earnings_yield", "fcf_yield",
                              "ebitda_ev", "net_debt_ebitda"] + _MOM,
                  "weights": {"quality": 0.25, "growth": 0.10, "momentum": 0.20, "valuation": 0.25, "balance": 0.20, "operating": 0.0},
                  "why": "Cyclical, asset-heavy: returns on capital, margins through the cycle, leverage."},
    "energy_upstream": {"label": "Oil and gas producers and services",
                        "metrics": ["roic", "ebitda_margin", "rev_growth", "normalized_earnings_yield", "fcf_yield", "ebitda_ev", "net_debt_ebitda",
                                    "earnings_variability"] + _MOM,
                        "weights": {"quality": 0.15, "growth": 0.10, "momentum": 0.20, "valuation": 0.25, "balance": 0.20, "operating": 0.10},
                        "why": "Commodity exposure: free-cash-flow yield, leverage and normalised earnings. Reserves and production costs are not available."},
    "energy_midstream": {"label": "Midstream and refining",
                         "metrics": ["roic", "earnings_variability", "fcf_yield", "ebitda_ev", "earnings_yield", "net_debt_ebitda", "interest_coverage"] + _MOM,
                         "weights": {"quality": 0.20, "growth": 0.05, "momentum": 0.15, "valuation": 0.30, "balance": 0.30, "operating": 0.0},
                         "why": "Fee or margin businesses with heavy debt: cash yield and leverage."},
    "utility": {"label": "Utility",
                "metrics": ["roe", "earnings_variability", "eps_growth", "earnings_yield", "net_debt_ebitda", "interest_coverage"] + _MOM,
                "weights": {"quality": 0.25, "growth": 0.15, "momentum": 0.15, "valuation": 0.20, "balance": 0.25, "operating": 0.0},
                "why": "Regulated returns (ROE), earnings stability, rate-base growth (EPS growth as proxy) and leverage."},
    "reit": {"label": "REIT",
             "metrics": ["ffo_yield", "ffo_growth", "net_debt_ebitda", "interest_coverage", "dilution"] + _MOM,
             "weights": {"quality": 0.10, "growth": 0.20, "momentum": 0.15, "valuation": 0.30, "balance": 0.25, "operating": 0.0},
             "why": "Cash earnings (FFO, approximated from filings) and leverage. AFFO, NAV, occupancy and same-store NOI are "
                    "not available in standard filings data, so they are omitted rather than proxied."},
    "staples": {"label": "Consumer staples",
                "metrics": ["roic", "gross_margin", "op_margin", "earnings_variability", "rev_growth", "fcf_yield", "earnings_yield",
                            "net_debt_ebitda", "interest_coverage"] + _MOM,
                "weights": {"quality": 0.35, "growth": 0.15, "momentum": 0.15, "valuation": 0.20, "balance": 0.15, "operating": 0.0},
                "why": "Brand strength shows in margins, returns on capital and stability."},
    "discretionary": {"label": "Consumer discretionary",
                      "metrics": ["rev_growth", "op_margin", "roic", "fcf_yield", "earnings_yield", "fwd_earnings_yield", "net_debt_ebitda"] + _MOM,
                      "weights": {"quality": 0.25, "growth": 0.20, "momentum": 0.20, "valuation": 0.20, "balance": 0.15, "operating": 0.0},
                      "why": "Demand-sensitive: growth, margins, returns on capital and leverage."},
    "industrials": {"label": "Industrials",
                    "metrics": ["roic", "op_margin", "rev_growth", "eps_growth", "fcf_margin", "fcf_yield", "earnings_yield", "ebitda_ev",
                                "net_debt_ebitda", "interest_coverage"] + _MOM,
                    "weights": {"quality": 0.30, "growth": 0.15, "momentum": 0.20, "valuation": 0.20, "balance": 0.15, "operating": 0.0},
                    "why": "Returns on capital, margins, cash conversion and valuation."},
}
