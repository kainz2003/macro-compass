# Data sources and coverage: 30 economies and the company universe (Phase 6B revision)

**Status, 2026-12-09.** The collector (`compass/globalcollect.py`) is built and tested with mocked responses. On 2026-12-09 a web fetch from outside GitHub Actions confirmed four endpoint formats: the BIS policy-rate CSV, the World Bank JSON, GLEIF lei-records and the iShares ACWI holdings CSV. IMF, OECD and SEC are the endpoints the production daily update already uses successfully. **No collection has run from GitHub Actions, and OpenFIGI with the key has not been exercised live.** It runs as Actions → *factor-research* → `stage=global`. The development sandbox cannot reach any of these hosts, so **no live global data has been collected yet**. The coverage page (`#/coverage`) reads the output of the first run. Until then it shows "not collected". Each source's access, coverage and terms were checked against its documentation in December 2026.

Only free sources are used. EODHD, FMP, CRSP and FactSet are not enabled. Their adapters in `compass/providers.py` stay inert unless you approve a subscription and add a key.

## Keys

| Key | Used by | Where it lives | Effect |
|---|---|---|---|
| `FRED_API_KEY` | `compass/fetchers.fetch_fred` (daily update) and `research_data` (ALFRED first releases for the stocks, factors and separation stages). **Not called by `stage=global`** | Repository secret, mapped into the step `env:` of `update.yml` (Build data.json) and `research.yml` (Run research) | API endpoint and ALFRED vintages. Without it, the daily update falls back to the keyless CSV and research reports the macro overlay as untested |
| `OPENFIGI_API_KEY` | `compass/globalcollect.openfigi_map` (`stage=global`), sent only as the `X-OPENFIGI-APIKEY` request header | Repository secret, mapped into the step `env:` of `research.yml` (Run research) | 100 jobs per request and 250 requests a minute. Without it the collector still runs, at 10 jobs and 25 requests a minute |

Keys never reach the browser or `docs/`. Request failures are logged with credentials redacted (`fetchers._get`, `globalcollect.redact`). `_write` refuses to write any output that matches a credential pattern, and a test scans the generated files and the repository's `docs/` for key material.

## Macro sources

| Source | Variables | Coverage of the 30 | Frequency and history | Vintages | Terms |
|---|---|---|---|---|---|
| IMF WEO DataMapper | Real GDP growth, CPI inflation, unemployment, **with forecasts** | All 30, including Taiwan | Annual, 1980 onward plus 5 forecast years | Current edition only. Archived forward by `VintageStore` | Free reuse with attribution |
| World Bank WDI | GDP growth, CPI inflation, unemployment (ILO modelled) | 29 (no Taiwan) | Annual, 1960/1990 onward | None (revised). Labelled *actual (revised)* | CC BY 4.0 |
| OECD SDMX (DF_CLI) | Composite leading indicator, amplitude adjusted | OECD members plus BRA, CHN, IND, IDN, ZAF. **Not** SAU, TWN, SGP, THA | Monthly; 1960s for G7, later for others | Revised history only. Labelled *observation (revised)* | Free reuse with attribution |
| BIS WS_CBPOL | Central-bank policy rate | Most of the 30. **Not Singapore** (the MAS manages an exchange-rate band) | Monthly | None. Archived forward | BIS terms, attribution. Endpoint and CSV columns checked by web fetch on 2026-12-09 |
| FRED / ALFRED (not part of `stage=global`) | US series with full real-time vintages; used by the daily update and the research stages | USA | Daily to quarterly | Yes. `output_type` 4 gives initial releases; `vintage_dates` returns data as of given dates | FRED terms; third-party series carry their owners' terms |
| Yahoo Finance | Country ETF adjusted closes (equity-market **proxy**, USD, currency included) | 30 (iShares country ETFs; `globalcollect.ETF30`) | Daily from each ETF's inception (about 1996 to 2015) | n/a | Unofficial endpoint. Only derived month-end closes are stored |

**How the collector treats the data:**
- Every observation keeps its period, its status (`actual (revised)`, `estimate`, `forecast`, `observation (revised)`, `market observation`), its source and the retrieval time.
- Forecasts are never merged into actuals.
- Missing values stay missing. The World Bank's null years, for example, are dropped rather than filled.
- Each series is archived append-only under `docs/research/global/vintages/`, but only when its values change. A later revision therefore shows up as a new vintage rather than overwriting what was known earlier.
- A month-end ETF close is never written for an incomplete month.

**Gaps known before the first run:**

| Economy | Missing dimension | Reason | Consequence |
|---|---|---|---|
| Saudi Arabia, Taiwan, Singapore, Thailand | Leading indicator | No OECD CLI | Regime assigned from IMF growth forecasts (annual, forecast-based); confidence lower |
| Singapore | Monetary | No policy rate (exchange-rate band) | Monetary layer not scored |
| Taiwan | World Bank actuals | Not in WDI | IMF only |
| All non-US | Real-time vintages before the first archive | Free sources publish only today's revised history | Backtests before the archive date use revised data, labelled *revised*. Never presented as real-time |

`macro_coverage.json` reports, for each economy and each of the six dimensions:
- whether the dimension is available, and its source and series id;
- first observation and last actual observation;
- whether forecasts exist, whether it is a proxy, and whether it is stale (over 6 months old for monthly data, over 2 years for annual);
- a confidence level: high needs 5 or more fresh dimensions, medium 3 or more, otherwise low.

Production country scoring is still the 20-economy model, unchanged.

## Company universe

**Starting list: the iShares MSCI ACWI holdings file.** The free CSV is at `…/products/239600/…/latest-holdings.csv`. It holds about 2,190 names, with ticker, name, sector, asset class, weight, location, exchange and currency.
- **Selection:** the largest holdings by fund weight in each of the 30 economies, up to that economy's planning count (1,000 in total).
- **What the file is not:** it lists today's constituents, **not historical index membership**. The output carries that warning, and no historical test may use it as the universe for earlier dates.
- **Licensing:** the raw file and its weights are not published. They stay in the Actions cache. Only identifiers derived from them are written.

**Resolving each company:**

| Step | Source | Result | Limits |
|---|---|---|---|
| Venue | Exchange name mapped to a MIC, plus a Yahoo suffix | MIC, Yahoo symbol | A Nordic venue printed without a city is left unresolved, not guessed |
| Listing identity | OpenFIGI (ticker + MIC) | FIGI, composite FIGI, share-class FIGI, security type | Unmapped tickers stay without identifiers |
| Duplicate share classes | Share-class FIGI | Second line of the same share class dropped and reported | |
| Legal entity and domicile | GLEIF, exact normalised legal name **and** matching country | LEI, legal-address country (domicile), headquarters country | GLEIF's name filter returns partial matches (a test query for Toyota returned a US ADR vehicle first). These are rejected, so expect a **low LEI and domicile fill rate**; unknown is reported rather than guessed |
| US registrants | SEC company_tickers | CIK, which enables filing-dated fundamentals | US listings only |
| ADR to home listing | Normalised-name match between production US-listed names and home listings | `adr_links` | A name match only; listed for review |

**Fields kept separate on each company:**
- company identity (issuer id, LEI, CIK);
- listing identity (ticker, MIC, FIGI);
- trading currency;
- index (risk) country;
- domicile (GLEIF);
- revenue geography. This is `null` outside SEC 10-K segment data; it is not derived from headquarters.

**Coverage figures the page shows** (from `universe.json`):

| Figure | What it counts |
|---|---|
| Identified | Companies selected |
| Valid identifiers | FIGI resolved |
| With LEI | LEI found |
| Price coverage | Yahoo returned prices |
| Fundamentals | SEC XBRL filers only |
| Filing dates | SEC XBRL filers only |
| Valuation | Valued by valuation-6b |
| Backtest-ready | Prices plus filing-dated fundamentals, still survivorship-biased |

**Expected** at the first run (to be confirmed): close to 1,000 identified and most with FIGIs. Fundamentals and filing dates will be limited to US registrants, probably a few hundred. There is **no free source of as-reported non-US financial statements with filing dates.**

## What free data cannot provide

| Need | Free availability | Status |
|---|---|---|
| Historical prices, live securities | Yahoo, from listing | Available (unofficial) |
| Delisted securities | Not in Yahoo. SEC has filings, not prices | **Not available free** |
| Historical index membership | Not published free (MSCI, S&P and FTSE are licensed) | **Not available free.** Prospective archiving of the ACWI file from the first run is the only free route |
| As-reported fundamentals with filing dates | SEC XBRL for US registrants (2009–2011 onward) | US only |
| Non-US statements | None free and machine-readable (ESEF filings exist for the EU, but there is no consolidated free API) | **Gap** |
| Currency history | FRED (major USD pairs), BIS (effective rates) | Available |
| Corporate actions | Yahoo splits/dividends for live tickers | Partial; none for delisted tickers |

## Applying a paid source later

To add one, approve it with me first. Then store the key as a secret. The adapters in `compass/providers.py` already define the interface. No code path uses them while the key is absent.
