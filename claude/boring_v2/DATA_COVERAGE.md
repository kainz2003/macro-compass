# boring_v2: Step 1 data search (no trials run)

Every source was probed from this environment on 2026-12-21. The cached probe outputs are in scratch only.

| Source | Reachable | Coverage | Survivorship | ≥120 design months before 2013? |
|---|---|---|---|---|
| **a1** WIKI Prices (Quandl) | **No** for pre-2010 data. Our cache was truncated at 2009-06 when built. The Kaggle mirror returns 404 without an account, and Nasdaq Data Link needs a key (declined earlier). | The cache covers 3,162 tickers from 2009-06 to 2018-03, 500 of which ended before 2017. | Partial: it includes some delisted names. | No |
| **a2** Other local price caches (boris, ehallmar, pystock, sye3124, tsaustin, qks1lver, ericstanley, polygon, sina) | Yes | All start in 2009-06 or later. | Mixed | No |
| **a3** `Johnbrick123/sp500-data` (GitHub release `prices.parquet` + `membership_intervals.parquet`) | **Yes** (236 MB) | 1,898 tickers, 1968-01 to 2026-12. Point-in-time S&P 500 membership from 1970: 1,804 spans, 939 names alive in 1995, 858 ending before 2013. Sources: CRSP before 1996, then Yahoo, Tiingo and WIKI. | **Survivorship-free price universe.** Large caps only. | **Yes** |
| **a4** `tenicho/data-cleaning` | The repo is reachable (git), but it holds **code only** (0.9 MB). The panel must be rebuilt from Sharadar, a commercial subscription. | n/a | n/a | No |
| **a5** FinzData, MarketParquet | Not usable: the free tier is the last 12 months or a sample only, and GitHub API metadata returned 403. | n/a | n/a | No |
| **b** Ken French 49 industry portfolios + FF5 / momentum | Yes | Industries from 1926-07; FF5 from 1963-07; momentum from 1927. | **None** (portfolio level) | **Yes** (industry component only) |
| **c** SEC EDGAR submissions (former names with dates, SIC, filing dates); bulk `submissions.zip` reachable (200) | Yes | Electronic filings mostly start 1993–96. 21% of 51,636 cached entities have a first filing before 1997; 34% have former names. The SIC is the **current** code, not a historical one. | n/a | Names and SIC only from about 1996 |
| **d** Russell 3000 panel (smallcap_edge_v1) | Yes | **Starts 2010-07**, ends 2024-06. 5,553 CIKs, 2,751 departed (included). | Survivorship-aware | No (already used in v1) |
| **e1** Jay Ritter IPO-age.xlsx | **Yes** | 16,318 IPOs, 1975–2026, with founding year, offer date and CRSP PERMNO. 421 S&P labels match by PERMNO. | Covers IPOs since 1975 only | n/a (age variable) |
| **e2** Wikidata (CIK, ticker, inception, dissolved) | Yes | 3,756 CIKs; 3,398 have an inception (founding) date. | n/a | n/a |
| **e3** Wikipedia "Historical components of the S&P 500" | Yes | 392 removals with names, 1976–2026 | n/a | n/a |

## Identity mapping of S&P 500 labels to CIKs (needed for names and SIC), 1996–2009

| Item | Value |
|---|---|
| Labels active 1996–2009 | 918 (469 later delisted) |
| Labels mapped to a validated CIK | 429 |
| Mapped via SEC current tickers | 367 |
| Mapped via Wikipedia removal name → SEC name index, with the last filing within ±18 months of the delisting | 43 |
| Mapped via Wikidata ticker, date-validated | 19 |
| **Share of member-months covered** | **58%** overall: 42% in 1996, rising to 75% in 2009 |
| **Share of dead-firm member-months covered** | **17%** |

**Consequence.** The price universe is survivorship-free. But the subset that can be scored (names and SIC need a CIK) is **survivor-tilted**: firms that later delisted are badly under-covered. The run measures this bias directly: each month it compares the equal-weight return of the scored subset with the full S&P 500 equal-weight return.

**Market cap and fundamentals before 2009** (shares, B/M, profitability, investment) have **no free source**. They are marked unavailable and nothing is substituted.

## Step 2 decision

A stock-level universe with **≥120 months before 2013 exists** (S&P 500, 1996–2009: 168 months), although it is survivor-tilted in its scored subset and large-cap only. So boring_v2 proceeds at stock level. The survivorship-free Ken French 49-industry test from 1926 is added as one labelled industry-component sub-trial.
