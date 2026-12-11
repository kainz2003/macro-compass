# Data sources: access, licence, coverage, lags, revisions and point-in-time status

## Source register (all free; no new recurring cost)

| Source | Access | Licence / restrictions | Coverage used | Publication lag | Revisions | Point-in-time here | Reliability / limits |
|---|---|---|---|---|---|---|---|
| FRED | API key `FRED_API_KEY` (free, already a secret); keyless CSV fallback | public domain for most series; third-party series (ICE BofA spreads) carry their owners' terms, so they are fine for private use | US rates, spreads, liquidity, labour, prices, fiscal, NBER dates (`compass/pit.py`) | 1 day (markets) to about 120 days (fiscal) | macro series are revised | market data: exact. Macro: see ALFRED | very high; key rate limit 120 requests/minute |
| ALFRED | same key | as FRED | first releases of CPI, PCE, industrial production, retail sales, payrolls, unemployment, wages, loans, M2, interest outlays | as FRED | full vintage history | **yes**: first print and its date | very high |
| ECB Data Portal | keyless SDMX CSV | ECB reuse policy (free, with attribution) | euro-area core HICP, AAA yield curve, Eurosystem balance sheet, M3 | 1–28 days | revised; no free vintage archive | forward only (first-recorded values kept) | high; series keys checked by the connectivity workflow |
| Statistics Canada (WDS) | keyless REST (POST) | Open Government Licence – Canada | CPI, CPI-trim and CPI-median, unemployment, monthly GDP | 8–60 days; StatCan's own release time is used | revised | forward only, with StatCan's release timestamps | high; vector IDs checked by the connectivity workflow |
| ONS | keyless website CSV generator | Open Government Licence (UK) | CPI, CPIH, unemployment | 17–45 days | revised | forward only | medium: the ONS API changed in 2024 and the website generator is used instead; checked by the connectivity workflow |
| BIS | keyless SDMX | BIS terms (free, with attribution) | policy rates (30 economies), real effective exchange rates | 1 month (policy), about 20 days (REER) | REER revised | forward only | high |
| OECD | keyless SDMX | OECD terms (free, with attribution) | composite leading indicators | about 2 months (2-month lag used) | revised (trend re-estimation) | **no** (revised history; the revisions database is not wired) | high; the CLI's latest months are provisional |
| IMF WEO DataMapper | keyless | IMF terms (free, with attribution) | GDP, CPI, unemployment, fiscal balance, debt, current account (actuals, estimates and forecasts) | published April and October | revised each WEO | forecast vintages stored forward | high; annual frequency only |
| World Bank | keyless | CC BY 4.0 | annual cross-checks | months | revised | no | high |
| SEC EDGAR (Company Facts and filing XBRL instances) | keyless; `SEC_USER_AGENT` header required | public | fundamentals; geographic and business segments; bank, insurer and REIT tags | filing dates | restatements appear in later filings | **yes**: filing date per value and per instance | high; tag usage varies by filer (missing tags are reported, never imputed) |
| Kenneth French Data Library | keyless download (Actions cache) | free for research; please cite | 49 US industries since 1926, factors | about 1 month | occasional CRSP revisions | survivorship-free; book-to-market only from July | high; not investable |
| Yahoo Finance (yfinance / chart endpoint) | unofficial, keyless | personal use only; private site | prices, profiles, consensus, news, calendar | delayed, or end of day | n/a | prices yes; consensus history only forward | medium: unofficial; can break or rate-limit |
| RSS feeds (Fed, ECB, BoE, BoC, SEC, BBC, CNBC) | keyless | headline, link and short summary only | news | minutes | n/a | retrieval time stored | medium |

**Unavailable without paid or licensed data (labelled in the interface):**
- capital flows;
- historical analyst estimates;
- historical index constituents and delisted prices;
- ISM and S&P PMIs (the Philadelphia Fed index is the labelled proxy);
- country P/E histories;
- bank CET1 for filers that don't tag it in XBRL (the full source, FFIEC Y-9C, is free but not wired);
- insurer statutory solvency ratios;
- REIT occupancy.

**Live verification:** `.github/workflows/connectivity.yml` (manual) makes one small request to each source and uploads a report. The development sandbox cannot reach these hosts, so nothing above has been verified live from this workspace.

# Point-in-time details

Every source is free. Possible charges are listed explicitly; none is incurred by this code.

## Wired in (`compass/pit.py` → `docs/research/pit/macro.json`)

| Theme | Series | Source | Vintages | Publication lag used |
|---|---|---|---|---|
| Core inflation | Core CPI (CPILFESL), core PCE (PCEPILFE) | ALFRED | first release and its date | 14 days (CPI), 30 days (PCE) |
| Activity | Industrial production (INDPRO), retail sales (RSAFS), consumer sentiment (UMCSENT) | ALFRED | first release | 15–16 days |
| PMI proxy | Philadelphia Fed manufacturing activity (GACDFSA) | ALFRED | first release | 0 days (released mid-month for the same month) |
| Labour | Nonfarm payrolls (PAYEMS), unemployment rate (UNRATE) | ALFRED | first release | 5 days |
| Credit | Commercial and industrial loans (BUSLOANS) | ALFRED | first release | 10 days |
| Credit | High-yield OAS (BAMLH0A0HYM2) | FRED | not revised (market data) | 1 day |
| Credit | Chicago Fed financial conditions index (NFCI) | FRED | latest value only; revisions not captured | 5 days |
| Rates and curve | 3-month, 2-year and 10-year Treasury yields (DGS3MO, DGS2, DGS10); 10-year breakeven (T10YIE); 10-year real yield (DFII10) | FRED | market data | 1 day |
| Liquidity | Fed total assets (WALCL), bank reserves (WRESBAL), reverse repo (RRPONTSYD), Treasury General Account (WTREGEN) | FRED | latest value / market data | 1 day |
| Liquidity | M2 money stock (M2SL) | ALFRED | first release | 25 days |
| Commodities | WTI crude oil (DCOILWTICO) | FRED | market data | 1 day |
| Euro area | Core HICP % y/y; AAA 2-year and 10-year spot yields; Eurosystem total assets; M3 % y/y | ECB Data Portal (SDMX CSV, no key) | latest value only, but each first-recorded value is kept from then on | 1–28 days |

**What "point in time" means here**
- `PIT.known(series, date)` returns only observations public on that date, using first-release values. A backtest never sees a later revision.
- Intermediate revisions are not stored (between the first print and today's value). This is conservative.
- Without `FRED_API_KEY`, ALFRED series fall back to keyless CSV data and are flagged `lagged_latest`, meaning no vintages.
- Sources without vintages (ECB, FRED-only series) build real vintages going forward: a value, once recorded, is never overwritten.

**Requirements**
- `FRED_API_KEY`, already a repository secret.
- No other key. The ECB data portal is keyless.

## Already in the platform, and point-in-time aware

| Data | Where | How it is made point-in-time |
|---|---|---|
| Company fundamentals (SEC) | `docs/history/fundamentals.json`, `financials.annual_values(..., asof=)` | each value carries its filing date |
| ALFRED first releases of industrial production and CPI | `research_data.alfred_first_release` (research workflow) | used by the factor research |
| Kenneth French 49 US industries | `research_data.french_dataset` (Actions cache) | survivorship-free CRSP data. Book-to-market is used only from July of each year |
| IMF WEO, OECD CLI, BIS policy rates | `docs/research/global/macro_panel.json` | IMF actuals are used only after the year closes. The CLI gets a 2-month lag and policy rates a 1-month lag in the equity models. Forecast vintages are stored from now on |
| Earnings dates | `docs/market/earnings_calendar.json` (Yahoo) | the source gives forward dates only; the realised dates are kept in the vintages |
| Valuation, thesis and forecast vintages | `docs/history/valuation_history.json`, `research_memory.json`, `forecast_vintages.json` | append-only |

## Not yet wired (ranked by value; all free)

1. **Statistics Canada (WDS REST API, keyless).** CPI-trim and CPI-median (core inflation), LFS employment, retail trade, GDP by industry. Vintages: StatCan keeps a release date per vector, so they can be recorded forward.
2. **ONS time-series API (keyless).** UK CPIH core, retail sales, labour-market series.
3. **OECD revisions database.** Historical vintages of OECD Main Economic Indicators. This would allow real-time CLI backtests (the CLI currently uses revised data with a 2-month lag).
4. **ECB Survey of Professional Forecasters.** Free point-in-time euro-area consensus.
5. **SEC XBRL frames and full filing instances.** Segment and geographic revenue (business-segment axis) for sum-of-the-parts valuation. Company Facts omits these dimensions, so each 10-K instance has to be parsed.
6. **Historical index constituents.** No free, reliable source. Current-list survivorship is flagged in every backtest. The French industry data is survivorship-free for US sectors.
7. **Delisted securities.** Yahoo has no delisted tickers. Paid options exist (EODHD from about USD 20/month for personal use, CRSP for institutions), and **none is used without approval**.
8. **Historical analyst estimates.** No free source with history. Yahoo gives only the current consensus with its 7-, 30-, 60- and 90-day trend; the platform now stores it going forward through the theses.

**Licensed, so not used:** ISM PMI (the Philadelphia Fed index is the labelled proxy), S&P Global PMIs, MSCI country P/E histories, I/B/E/S estimates.
