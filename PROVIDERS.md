# Data providers and licensing (Phase 6B, revised)

**Free sources first.** The research layer uses free sources only: SEC, IMF, World Bank, OECD, BIS, FRED/ALFRED (key), OpenFIGI (key), GLEIF, Yahoo and the iShares holdings files. `DATA_SOURCES.md` describes their coverage and terms for all 30 economies. The paid adapters below (EODHD, FMP, CRSP) are **interfaces only**. Nothing calls them unless you approve a subscription and add its key, and no paid dependency is added without asking you first.

The generated table below lists the **adapter registry** (`compass/providers.py`): the interchangeable price/fundamental adapters, mostly paid and inert. The free macro and identifier sources (IMF, World Bank, OECD, BIS, OpenFIGI, GLEIF) are called directly by `compass/globalcollect.py` and are documented in `DATA_SOURCES.md`, not in this registry. Regenerate the table with `python -c "from compass import providers; print(providers.markdown())"`. Prices are vendor list prices checked in December 2026. Confirm current terms with each vendor before subscribing. Nothing here has been purchased, and no key is in the repository.

| Provider | Capabilities | Key (env) | Cost | History | Licence |
|---|---|---|---|---|---|
| sec | fundamentals_point_in_time, fundamentals_us | — | free | XBRL facts from 2009 (large filers); filing dates retained. | US government work, public domain; fair-access rules (10 req/s, declared User-Agent). |
| rss (news) | news | — | free | Federal Reserve, ECB, Bank of England, Bank of Canada and SEC press-release feeds; BBC Business and CNBC public RSS (`compass/news.py`) | Headlines, links and the feed's own short summary only; no article bodies; no paywalled sources (Reuters, Bloomberg and the FT need licences) |
| yahoo | corporate_actions, prices_eod | — | free | Long price history for live tickers. | Unofficial; yfinance notes the Yahoo Finance API is intended for personal use only. Used on the private, access-controlled site (Phase 7, `compass/yahoo.py`); never redistributed publicly. |
| eodhd | corporate_actions, fundamentals_global, identifiers_isin, listings_history, macro, prices_delisted, prices_eod | EODHD_API_KEY | Personal: EOD All-World ~$20/mo, Fundamentals ~$60/mo, All-in-One ~$100/mo; commercial from ~$499/mo (Dec 2026 list). | US EOD from earliest available; non-US mostly from 2000; fundamentals US from 1985, non-US from 2000. | Personal plans are for personal use; public display/redistribution needs a commercial agreement (verify with vendor). |
| fmp | corporate_actions, fundamentals_global, listings_history, prices_delisted, prices_eod | FMP_API_KEY | Personal: Starter $29, Premium $69, Ultimate $139 /mo (Dec 2026 list); display licence separately quoted. | Up to 30+ years on top tiers; coverage outside US/UK/CA on top tier only. | Terms of Service require prior written approval to display or distribute; display/redistribution is an Enterprise feature. |
| crsp | corporate_actions, listings_history, prices_delisted, prices_eod | WRDS_USERNAME | institutional (university / firm) | US from 1925 including delisting returns (DLRET). | Institutional licence through WRDS; no redistribution. |
| gleif | identifiers_lei | — | free | Current LEI records and relationship data. | CC0 (free reuse). |

- **sec**: US filers only (10-K/10-Q, some 20-F/40-F); no prices.
- **yahoo**: No delisted tickers: survivorship-biased by construction. Unofficial endpoint; can break without notice.
- **eodhd**: Fundamentals are latest-restated snapshots, not as-first-reported: not point in time. Delisted tickers and delisting dates available via exchange-symbol-list?delisted=1.
- **fmp**: Statements restated (not point in time); filing dates available for US filers.
- **crsp**: Gold standard for US survivorship-free backtests; US only. Compustat point-in-time fundamentals are a separate licence.
- **gleif**: Identifiers only.

## Assessment

| Need | Free option | Gap | Cheapest licensed route | Display on a public site |
|---|---|---|---|---|
| US fundamentals, point in time | SEC XBRL (in use) | Before 2009–2011 | Compustat point-in-time via WRDS (institutional) | SEC data is public domain; derived outputs are fine |
| US prices including delisted | none (Yahoo has no delisted tickers) | Survivorship bias | EODHD EOD All-World (~$20/mo, delisted lists) or CRSP (institutional) | EODHD personal plans are for personal use; a public site needs a commercial agreement (from ~$499/mo list) |
| Non-US listings and fundamentals (29 economies) | none | Entire global universe | EODHD Fundamentals (~$60/mo) or FMP Ultimate ($139/mo) | FMP terms require prior written approval to display or distribute; display/redistribution is quoted separately |
| Identifiers | **OpenFIGI (integrated in `compass/globalcollect.py`, key `OPENFIGI_API_KEY`)**: FIGI, composite and share-class FIGI. GLEIF: LEI and domicile (CC0). SEC: CIK | ISIN for non-US names (not in the free holdings file) | EODHD/FMP listing files | FIGIs may be shown; raw holdings are not republished |
| Macro, 30 economies | IMF, World Bank, OECD, BIS (integrated in `stage=global`); FRED/ALFRED (US, key `FRED_API_KEY`; daily update and research stages) | Non-US vintages before archive start | none needed (archive forward) | Attribution required |

**If a paid source is approved later.** The smallest change would be an EODHD plan (EOD All-World, plus Fundamentals for the non-US universe), with `EODHD_API_KEY` stored as a GitHub secret. Before any EODHD- or FMP-derived number appears on the public GitHub Pages site, get written confirmation of display rights, or keep those outputs out of `docs/`. Restated vendor fundamentals are not point in time, so non-US backtests also need a reporting-lag haircut and look-ahead checks.

**Adapters** (`compass/providers.py`): every adapter exposes `prices`, `fundamentals` and `listings`. The registry picks providers by capability and priority. If a capability has no configured provider, `ProviderUnavailable` is raised with the exact environment variable that is missing; the adapters never return empty or zero-filled data. Keys are read with `os.environ` on the server side only. The browser receives derived JSON only.

**Wiring a key** (when approved): add a repository secret (`EODHD_API_KEY` or `FMP_API_KEY`), then expose it in the workflow step's `env:` block, next to `SEC_USER_AGENT`. No code change is needed for `providers.select()` to start returning that provider.
