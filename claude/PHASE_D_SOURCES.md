# Phase D — external data-source audit (2026-12-18)

Inspected from the repositories' actual files (blobless clones; release assets where data lives). README claims are
marked as claims unless tested here. Research only; nothing here feeds production.

## 1. Tested in depth

### Johnbrick123/sp500-data — **adopted as primary research source for membership + prices**
Release `data` (retrieved 2026-12-18): `prices.parquet` 237 MB, 12,324,710 rows, 1,898 labels, 1968-01-02 → 2026-12-16;
`membership_intervals.parquet` 1,804 intervals / 1,745 labels, 1970 → today; `no_trade_days.csv` (3,019 rows),
`exit_gaps.csv` (8), `renames.csv` (37), `recycled_tickers.csv`, plus `crsp_permnos.csv` (1,387 label→PERMNO),
`series_end.csv`, `corporate_action_overrides.csv` (1,368) in the repo.

| Test | Result |
|---|---|
| Identity | Dead securities carry `-YYYYMM` labels (GENZ-201104, CEPH-201110, BMC-201309, STI-201912, LEHMQ-201203); bare `STI` is the 2022 microcap. Labels + PERMNOs = security identity, separate from tickers ✅ |
| Our 328 removed members | 301 matched on ticker alone, the rest via renames/labels; panel member-months priced: **99.97%** (our Tiingo+Yahoo panel: 75% while downloading) |
| vs our name-validated Tiingo (17 overlapping) | 13 identical day by day. **AGN**: ours had accepted Allergan *plc* for Allergan *Inc* (name check passed on shared words); Johnbrick's `AGN-201503` is correct. BBBY −24%, ACAS −25%, AES −11% cumulative: unexplained, listed for review |
| vs Yahoo, 51 current members | 0 disagreements (>0.5pp on >1% of days, or >5% cumulative) |
| Known dates | TSLA add 2020-12-21, META add 2013-12-23, TWTR out 2022-11-01, SIVB out 2023-03-15, LEH (LEHMQ) out 2008-09-17 ✅ |
| Terminal values | TWTR last close 53.70 (deal paid 54.20 cash: last price ≠ payout, −0.9%); CELG 108.24 (BMY stock + cash + CVR; series simply ends); SIVB/SBNY carried through OTC (exit_gaps books −99.6% / −99.8%). Mergers end the series: **successor linking is ours, not theirs** |
| Adjustment | `adj_close` split + dividend, total-return convention (CRSP/S&P). Back-adjusted levels change over time; returns from ratios are unaffected (no look-ahead in returns). `close` is NOT uniform: Yahoo rows are split-adjusted, Tiingo/CRSP/WIKI as traded → we rebuild as-traded closes (AAPL 2012-09-19: 25.075 × 28 = 702.1) before any market cap |
| Membership vs ours / chinobing / thuningxu | see §2 |
| Flags | **No LICENSE file**; pre-1996 and much of 1996–2024 rests on CRSP (WRDS-licensed: redistribution status unclear) → data kept in `HIST_DIR`, never committed. README says `recycled_tickers.csv` lists 17; the release file is **empty**. `renames.csv` mixes renames with mergers (BHI→BKR, BBT→TFC). 2025–26 not CRSP-checked (README); 12 acquisitions in 2025–26 rest on Tiingo alone (README claim) |

### Membership snapshots: chinobing/historical_sp500_constituents, thuningxu/sp500nq100
Both are per-change-date ticker lists built from Wikipedia + fja05680; no identities. **thuningxu ≡ Johnbrick 2009–2022
(0–0.2 differences per date) → same lineage, not independent.** chinobing undercounts before 2017 (444–488 members a
date) → a cross-check from ~2019 only. No licence (thuningxu), MIT-style (chinobing README).

## 2. Membership cross-check (month ends 2009-02 → 2026-11, after rename normalisation)

| Year | ours | Johnbrick | chinobing | thuningxu | ours≠JB | chinobing≠JB | thuningxu≠JB |
|---|---|---|---|---|---|---|---|
| 2009 | 499 | 499 | 444 | 499 | 63 | 55 | 0 |
| 2012 | 498 | 497 | 455 | 497 | 37 | 42 | 0 |
| 2016 | 502 | 504 | 479 | 504 | 20 | 26 | 0 |
| 2020 | 503 | 504 | 500 | 504 | 5 | 4 | 0 |
| 2024 | 501 | 502 | 502 | 502 | 4 | 2 | 2 |
| 2026 | 500 | 502 | 502 | 502 | 2 | 0 | 7 |

Our reverse walk has real identity defects that every other source contradicts: drops AT&T (`T`) after 2005 (AT&T
Corp vs SBC-renamed AT&T Inc), loses McKesson and AutoNation re-additions, keeps ECHO and SW as members since 2009,
lacks MeadWestvaco and WestRock spans. Many remaining differences are naming only (YHOO/AABA, KFT/MDLZ, DPS/KDP).
Full list: `claude/phase_d_quality.json` → `membership_crosscheck.discrepancies` (not resolved, by design).
**Canonical: Johnbrick** (labels, PERMNOs, S&P-announcement dates claimed and spot-checked); cross-checks: ours,
chinobing (2019+), thuningxu (2023+ only, where it diverges).

## 3. Other sources (inspected, not integrated)

| Source | What it actually is | PIT? | Access / licence | Verdict |
|---|---|---|---|---|
| FinzData-com/qlib-finzdata | 10 files: README, quickstart, slides. Data needs a FinzData account + API key (signin) | claimed | MIT code; data terms on site | Not testable without an account (not created: no sign-ups/costs). LEH/TWTR/SIVBQ untested. Cross-check candidate only |
| BlackFalconData-org/delisted-stocks-list | README only → paid Apify actor; Form 25 / 15 delistings since 2002 with CIK + accession | yes (filing dates) | Apify (paid) | Same facts are free on EDGAR (we already query EFTS); skip |
| K0D1Z/sp500-quantitative-dataset | Pipeline: Wikipedia reverse walk **2015+**, SEC XBRL merged on filing date, yfinance/Tiingo prices | filing-date merge, but uses companyfacts (latest values per period) | MIT | Weaker than our `compass/hist/sec` (2009+, all versions kept); skip |
| valuein/valuein | Docs/SDK hub for a commercial API; claims every filing incl. amendments with `fact_id` | claimed | Apache code; data = paid plans | Paid: not used. Possible future restatement cross-check |
| secdatabase/SEC-XBRL-Financial-Statement-Dataset | SQL DDL + docs for a commercial DB; filings ≤ 2020-09-30 | yes (accession) | commercial | SEC's own free Financial Statement Data Sets give the same, with accession numbers → better route for as-filed values |
| tenicho/data-cleaning | Notebooks over **Sharadar** (paid): 1998–2026, 21,936 securities, 3 adjustment states, PIT S&P | yes | data paid | Methods worth copying (three price states, tradable-universe checks); data not available |
| EnderA44hub/finra-short-interest | parquet history (8 MB) + site | to inspect: FINRA publication lag must be applied | no licence | Next: verify date range vs FINRA (our check: API has nothing before 2018) |
| austin-starks/sec-ownership-disclosures | Form 3/4/5 + 13F backfill engine from EDGAR bulk ZIPs, `availableAt` timestamps | yes | MIT | Best route for insider data; integrate after prices/fundamentals |
| holdingsintel/holdingsintel-open-data | 13F aggregates **2025-Q1 onward** only | yes (filing) | CC BY 4.0 | Too short for 2009+ research |
| quantisnow/sec-edgar-notebooks | thematic notebooks | — | licence file | No data value |
| wellswei/market-valuation-panel | daily valuation CSVs, recent dates only (365 MB of 2026 files) | snapshot | MIT | No history; skip |
| tidy-finance/py-tidyfinance | loaders (FF factors, FRED, WRDS needs subscription) | — | MIT | We already load Fama-French/FRED |
| techrunner496io/…investing-com | README of a scraper (2025) | partial snapshots | none; ToS risk | Not a historical consensus source: **analyst estimates remain a gap** |
| john-ramsey/macrotrace, ElliottPurdue/macro-vintage-lakehouse | ALFRED clients / vintage lakes | yes | MIT | Same data as our `macro.py` (now ALFRED vintages per decision date); no need |
| slimissa/corporate-actions | `actions.json`, 2,062 rows (2,052 from Yahoo) symbol changes/delistings | partly | Apache | Small; possible cross-check of ticker changes |
| Jebel-Quant/polars-yahoo | Yahoo client | — | MIT | No data |
| waterscep/sks-options-dataset-hist | SPY/IWM/QQQ options 2008–2025 (GBs, external download) | EOD | MIT | Index options only; single-stock IV not covered |

## 4. Recommended source per dataset

| Dataset | Recommended | Cross-check | Gap |
|---|---|---|---|
| PIT S&P 500 membership | Johnbrick labels | ours, chinobing 2019+, thuningxu 2023+ | independent pre-2009 source (S&P press releases) |
| Prices incl. delisted | Johnbrick `adj_close` + rebuilt as-traded close | Tiingo cache (validated series), Yahoo | 2025–26 dividends NYSE (README); licence |
| Terminal / M&A returns | ours: `actions` (S-4/F-4 evidence, successor linking) on Johnbrick series | exit_gaps.csv | deal prices for cash deals; 57 unresolved exits |
| PIT fundamentals | ours: `compass/hist/sec` (all filed versions, filing dates) | SEC Financial Statement Data Sets (accession-level) | pre-2011 small filers; bank-specific concepts |
| Macro vintages | ours: `macro.py` (ALFRED) | — | none for US core series |
| Insider transactions | austin-starks engine (EDGAR bulk) | — | not built |
| Short interest | FINRA files (verify EnderA44hub) | — | pre-2018 via API missing |
| Analyst estimates / revisions | **none free and point-in-time** | — | open gap (I/B/E/S-type data needed) |
| Options / implied vol | waterscep (index only) | — | single-stock IV gap |

## 5. Tests required before a source is trusted
1. Identity: every label's price history starts on/before its first member day and matches the SEC filer (name,
   CIK) during membership; reused tickers never cross issuers (GENZ/STI/AGN tests).
2. Returns: daily adj-return agreement with a second vendor (> 99% of days within 0.5pp); split days explained.
3. Terminal: each exit classified (cash/stock/bankruptcy/after-horizon) with filing evidence; unresolved listed.
4. Membership: counts 500–505 on every date; every disagreement with ≥ 2 sources listed.
5. PIT: no value used before its filing / vintage / publication date (tests in `tests/test_hist_*`).
6. As-traded vs adjusted: market caps from as-traded closes only.

## 6. Second audit batch (2026-12-18): Perplexity list + five-layer list

Shallow clones in `/home/user/ext_audit` (not in git). None of these sources has been integrated; none replaces a
validated dataset. The "attached Perplexity research" was not attached; only the named repos and items were audited.

| Source | What it really is | Verdict |
|---|---|---|
| bkelly-lab/jkp-data | JKP factor *code*; needs a WRDS subscription; CC BY-NC | **Reject for data** (paid). Use the JKP *published* factor returns as an external benchmark only |
| hyunyulhenry/globalfactordata | Loader for JKP public factor returns (93 countries, 153 factors), no licence | **Test**: cross-country factor-timing benchmark; licence must be checked before use |
| Ken French library | CRSP-based industries and factors 1926+ | **Integrated (research)**: already used in `research_data`; now also used in `macro_lab` E1–E4 |
| DBnomics (API, not the GitHub repo, which is missing) | Aggregator of IMF, OECD, Eurostat and other data; API works (IMF IFS US CPI 1955+) | **Test** for non-US macro, but it serves **latest revised values only** (look-ahead for revised series); market and price series only, or with explicit release lags |
| FRBNY-RG/New-York-Nowcast | MATLAB DFM plus a data snapshot; no vintage archive in the repo | **Reject as a data source**; method is a reference. We have ALFRED for PIT inputs |
| jrussellgoodman/gdp_nowcaster | Python mixed-frequency DFM (MIT), live; history is not real-time unless rebuilt on ALFRED | **Test later**: a nowcast is a growth-level input, and E4 shows growth changes add no industry IC |
| tidyfinance (py) | Teaching wrappers around French and FRED | **Duplicate** of `research_data` / `pit` |
| brianbeals/sector-rotation-screener | 11 SPDR ETFs; seasonality + cycle + RS; backtest since 2011 | **Duplicate / weak**: cycle mapping is discretionary; tested more rigorously by E4 and prior `report_french` |
| tobym09, katalin-pazmany, biomklfasery, akashaero DCF repos | Single-ticker DCFs on *current* Yahoo data | **Reject as data**; no PIT inputs. Two-stage DCF + Monte Carlo logic is trivial to rebuild on `pit_table` |
| skfolio (BSD-3) | sklearn-style optimiser: CVaR/CDaR, HRP/HERC, walk-forward CV, stress tests | **Integrate first if an optimiser is needed** (research only); cleaner and better tested than the alternatives |
| dcajasn/Riskfolio-Lib (BSD) | Broad optimiser (CVaR, CDaR, EVaR, HRP, risk budgeting) | **Alternative to skfolio**; heavy C++ build. Pick one, not both |
| quantquant-max/Regime-Adaptative-HRP | HMM + XGBoost + HRP notebooks, no licence | **Reject** (no licence; in-sample HMM). The idea is covered by the E3 constant-mix test |
| tianrui-yin/systematic-allocation | Teaching project (covariance estimators, smart beta), no licence | **Duplicate** of skfolio |
| KPH3802/form4-insider-scanner | Form 4 cluster-buy scanner; claims 5-day alpha on 2020–25; no licence | **Test the signal** on our own Form 345 data sets (`research_store.insider_purchases`) and do not reuse the code; the claimed sample is short and in-sample |
| austin-starks/sec-ownership-disclosures | (batch 1) best Form 3/4/5 engine, MIT | Reference implementation for the insider test |
| gvdb-dev/gexkit | Gamma exposure maths (Apache); you supply option chains | **Reject for now**: no historical OI or gamma data |
| chdejager/google-trends-data-pipeline | Google Trends scraper | **Reject**: rate-limited, sampled and non-reproducible data |
| isaergun/etf-flows-data | Daily flows, shares and AUM, recent history only | **Reject for backtests** (too short); possible live monitor |
| yieldchaser/etf-data | Holdings of 30 smart-beta ETFs, 2025+ | **Reject** (too short) |
| cdevesh97/supply-chain-extractor | LLM extraction of customer and supplier links from 10-Ks (MIT) | **Hypothesis only**: needs a paid LLM run over EDGAR; outside scope (no external costs) |
| Jon-Becker/prediction-market-analysis | 36 GiB Polymarket/Kalshi dataset (MIT) | **Reject**: history too short for macro-regime tests; possible later as an event-probability input |
| p-ray2/ats-volume | FINRA ATS weekly volume + lead-lag (no licence) | **Reject**: evidence on ATS share → returns is weak and the data has a 2–4 week lag |
| Name-only items: MAEC, EarningsCall, GammaGrid, QuantPilot, earnings_surprise_analyzer | Unverified or ambiguous identities | **Not audited**: earnings-call text and surprises need analyst estimates or transcripts we do not have (the known gap) |
| GDELT | Bulk files OK; DOC API returns 429 | **Defer**: news tone is a confirmation signal at best; large build |
