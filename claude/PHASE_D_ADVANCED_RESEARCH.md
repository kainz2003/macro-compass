# Phase D — advanced historical research (2009+)

Status record, restored 2026-12-18. The original Phase D document and code (`compass/hist`, a 64-factor framework,
results for 13 candidate models tested on 2021+ data, none promoted) were never pushed and were lost with an earlier
cloud container. Those earlier findings are **hypotheses only** until reproduced.

**Research only.** Nothing in `compass/hist` is imported by production ranking, portfolio or trading code. No
weights, model promotion, deployment or trading changes.

## 1. Data access (verified 2026-12-18)

| Source | Status | Notes |
|---|---|---|
| SEC EDGAR (company facts, submissions, full-index, entity search) | ✅ | Needs `SEC_USER_AGENT` with a contact; the repo's default UA gets HTTP 403 |
| Yahoo Finance chart API | ✅ survivors only | AAPL 2009+ adjusted prices, 50 dividends and 2 splits; delisted symbols (LEH, TWTR, SIVBQ) return "No data found" |
| FRED keyless CSV (`fredgraph.csv`) | ✅ | Latest vintage only |
| FRED / ALFRED API | ❌ | `FRED_API_KEY` not set. A network secret for `api.stlouisfed.org` adds an `api_key` **header**, but FRED only reads `api_key` from the query string |
| FINRA | ✅ partly | Daily Reg SHO short-volume files ✅; consolidated short-interest API returns nothing before 2018 |
| GDELT | ✅ bulk / ⚠️ API | v1/v2 bulk files ✅; DOC 2.0 API rate-limits (HTTP 429) |
| Tiingo | ❌ | Every data endpoint returns 403 "Please supply a token". The proxy **replaces** any client `Authorization` header (a malformed `Token a b` gets the same answer instead of Tiingo's "no spaces" error), and what it injects is not a `Token <key>` that Tiingo accepts. Not fixable in code |
| Stooq | ❌ | CSV download now behind a captcha / API key |

**Decision (user):** switch to environment variables. Delete the `api.tiingo.com` network secret (otherwise it keeps
overwriting the header), add `TIINGO_API_KEY` and `FRED_API_KEY` as environment variables, add `SEC_USER_AGENT`, and
start a new session (variables reach new sessions only).

## 2. Built so far (`compass/hist`, tests in `tests/test_hist.py`)

Reuses `financials.ITEMS` (tag lists), `verify.ttm_flow` (TTM arithmetic) and the existing SEC conventions.
Cache: `HIST_DIR` (default `~/.cache/macro-compass/hist`), outside the repository.

- **membership.py**: S&P 500 intervals rebuilt backwards from Wikipedia's current list plus the
  "Historical components of the S&P 500" changes table. Announced but not yet effective changes are undone.
  A curated `RENAMES` map handles ticker changes of the same issuer (FB→META, PCLN→BKNG, …). Quality report
  included. Result: 865 tickers since 1976, **829 members since 2009**, member count 501–508 on every date, 14
  remaining reverse-walk conflicts (mostly before 2009).
- **ciks.py**: ticker → CIK. Current members use the CIK from Wikipedia. Former members are matched **by name as
  filed at the time**, using EDGAR's quarterly `xbrl.idx` indexes (71 quarters, 17,340 filers), so renamed issuers
  are found (Yahoo→Altaba 1011006, Chesapeake 895126, Alcoa Inc/Arconic 4281). A match needs filings during the
  membership period; for removed members, the issuer that stopped filing closest to the removal wins. Name rules
  reject subsidiaries (AIMCO PROPERTIES LP, AMERICAN AIRLINES INC) and look-alikes (First Republic Bank ≠ Bank First
  Corp). EDGAR entity search is a fallback only. **805 / 829 resolved (97.1%)**. The 24 left are reported, not
  guessed; FRC and SBNY filed with the FDIC, not the SEC.
  **Predecessor links** for issuers that re-registered under a new CIK, found through filing-time names in a tight
  window around the successor's first filing (10 found: Broadcom Ltd→Inc, Old Cigna, Disney 2019, BlackRock 2024,
  Eaton, Medtronic, Perrigo, Bunge, WestRock, Coca-Cola Enterprises). One step only (Avago→Broadcom Ltd isn't
  chained). Missed: APA (Apache's name differs), Dow and DuPont (old registrants still file as subsidiaries).
- **sec.py**: throttled, incremental Company Facts download reduced to slim rows (every version, with filing date
  and form). `pit(doc, asof)` uses only filings dated strictly before `asof`. Flows are TTM: fiscal year + current
  YTD − prior-year YTD, rolling forward with each 10-Q. Restatements stay invisible until filed. Tags are merged
  when a company switches tag (ASC 606: TWTR revenue at 2022-06-01 = 5,077 + 1,201 − 1,036 = 5,242).
  Research-only extra revenue tags (`SalesRevenueGoodsNet`, `SalesRevenueServicesNet`,
  `InterestAndDividendIncomeOperating`) come after the production tags; `verify.TAGS` is untouched. `pit_chain`
  merges predecessor and successor histories.
- **Downloaded (validation run, cache only, not in git):** Company Facts for 803 issuers plus predecessors; 2 have
  none (pre-XBRL); 24 have no CIK. About 21 MB of slim data.

**Point-in-time coverage** (S&P members on the date with revenue, net income and assets all known before it):

| Date | 2009-07 | 2010-01 | 2010-07 | 2011-07 | 2012-07 | 2014-07 | 2016-07 | 2018-07 | 2020-07 | 2022-07 | 2024-07 | 2026-07 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Share | 0.2% | 4.8% | 59.5% | 84.7% | 89.2% | 91.0% | 93.2% | 94.4% | 98.0% | 98.4% | 98.8% | 99.0% |

Usable fundamentals decision dates therefore start in **mid-2011** (≥85%); 2010-07 to 2011-06 is a partial
period. The 1–12% gap after 2011 is missing CIKs, missing predecessors and companies whose tags don't map.

CLI: `python -m compass.hist {membership,ciks,sec,pit,coverage}` (needs `SEC_USER_AGENT`; set `HIST_DIR` to move
the cache). A fresh session rebuilds everything in about 40 minutes (`membership`, `ciks`, `sec`), throttled to SEC
limits.

## 3. Known data limits (must be stated in every result)

- **Delisted-company prices: no working source.** Yahoo has no delisted history, Tiingo is unverified, and FMP/CRSP
  are not licensed. **Survivorship bias is NOT solved** until prices and defensible terminal returns exist for the
  ~300 removed members.
- XBRL starts mid-2009 for large accelerated filers and mid-2011 for all filers: 2009–2010 decision dates have thin
  fundamentals (absent, not zero). Lehman (2008) and other pre-XBRL exits have no Company Facts.
- The Wikipedia changes table lists 11–19 changes a year for 2009–2014 (S&P makes ~20–25+). Paired add/remove
  omissions don't move the member count, so early-period membership is incomplete. A cross-check source is needed.
- One CIK per ticker: a ticker reused by a different issuer inside the window (e.g. AGN: Allergan Inc to 2015, then
  Allergan plc) maps to one issuer. Interval-level resolution is still to do.
- Bank "revenue" (`Revenues` tag) isn't comparable to industrial revenue; factor definitions must be sector-aware.

## 4. Next steps

1. New session with the environment variables: verify Tiingo (AAPL 2009 prices, AAPL actions, LEH/TWTR/SIVBQ
   metadata and history) and ALFRED vintages (DGS10, PAYEMS). Decide the delisted-price source from what Tiingo
   actually covers.
2. Price ingestion (budgeted Tiingo client in `providers.py`), delisting returns, corporate actions.
3. Factor framework (fundamental improvement, valuation, momentum, behavioural, macro interactions), monthly decision
   dates 2010+, 3/6/12-month horizons.
4. Walk-forward evaluation with costs and borrow, benchmarks, confidence intervals, multiple-testing correction.
