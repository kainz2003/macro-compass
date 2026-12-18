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
| FINRA | ✅ partly | Daily Reg SHO short-volume files ✅; consolidated short-interest API returns nothing before 2018 |
| GDELT | ✅ bulk / ⚠️ API | v1/v2 bulk files ✅; DOC 2.0 API rate-limits (HTTP 429) |
| Tiingo (env var, 2026-12-18) | ✅ | Auth OK. AAPL 2009-01-02→today, 4,518 rows, 58 dividends, splits 2014-06-09 (7:1) and 2020-08-31 (4:1). Delisted: TWTR to 2022-10-28, SIVBQ (PINK, 1990→), BBBYQ, YHOO, CELG, AET, DPS ✅; LEH/LEHMQ listing record but **no prices**. Plan: no API exposes it; HTTP **429 after ~50 requests in one hour** confirms the Starter limits recorded in `tiingo_budget.py` (50/h, 1,000/day, 500 symbols/month). Fundamentals endpoint answered for AAPL (DOW-30 sample on free tiers, so not proof of the add-on) |
| FRED / ALFRED (env var) | ✅ | PAYEMS vintage 2009-03-06: Jan 2009 = 134,419 (latest 134,079) |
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

## 2b. Session 2026-12-18 (env vars)

- SEC cache rebuilt with the existing code: 803 ok, 2 not found, 24 no CIK, 10 predecessor links; PIT coverage
  reproduced exactly (2010-07 59.5% … 2026-07 99.0%).
- **prices.py**: Tiingo for the 328 members removed since 2009 (not members today). Findings: a reused ticker returns
  the current holder's series for old dates (`GENZ` → VanEck ETF; its "2011" closes are ~$32 on ~10k shares, not
  Genzyme), and some delisted histories start 2016-01-04 (BRCM, HAR, LLTC, PCP). Every series must match the member's
  name and cover the membership window or it is a gap. Master-file pre-check: 245 covered, 22 partial, 61 with no
  overlapping listing (pre-2012 exits such as CEPH, GENZ, BMC; reused tickers). Candidates include the bankruptcy
  `Q` form (SIVB→SIVBQ, BBBY→BBBYQ) and FRC→FRCB. Own budget (25/h, 350/day, 300 symbols/month), no requests in the
  production cron windows (the paper cycle fails closed without Tiingo). At 2 requests per symbol the run takes
  about a day; resumable (`python -m compass.hist prices`).
- **panel.py / study.py**: Yahoo (current members) + validated Tiingo (removed members); PIT market cap
  `shares_a × close_a × adj_t / adj_a`; 5 price and 13 fundamental factors with pre-specified signs; rank IC at
  1/3/6/12 months with Newey-West t, Holm and BH; walk-forward (60/12, embargo 1) top-quintile vs equal-weight
  members through `btaudit.simulate_pit` (last price / −30% / −100% delisting) and `cost_runs`; 12-month block
  bootstrap CI. `python -m compass.hist study` writes derived statistics only.
- **Smoke run (not a result)** with 11/328 removed members priced (75% of member-months): sales yield and FCF yield
  pass BH at every horizon and the walk-forward shows +3.2%/yr excess (CI 0.8–5.5%). This is the pattern
  survivorship bias produces (cheap stocks that later failed are missing), so it is **not evidence** until the removed
  members are in.

## 2c. Session 2026-12-18 (continued): new sources, macro, corporate actions, validation

**Sources** (full audit: `claude/PHASE_D_SOURCES.md`). Johnbrick123/sp500-data is now the primary research source for
membership and prices (labels such as `GENZ-201104` are the security identity; PERMNOs for 1,387 labels). It priced
99.97% of member-months 2009–2026 against 75% for our Tiingo+Yahoo panel, and exposed defects in our own membership
(AT&T, McKesson, AutoNation, ECHO, SW, MeadWestvaco) and in our Tiingo identity check (AGN: Allergan plc accepted for
Allergan Inc). **Tiingo download paused** at 30/328 (cache kept); further Tiingo credits only for cross-checks.
Licence: no LICENSE file and CRSP-derived content → raw data stays in `HIST_DIR`; only derived statistics are committed.

**Built** (all research-only, tests in `tests/test_hist_*.py`, 33 passing):
- `macro.py`: ALFRED vintage as of t−1 for CPI, core CPI, payrolls, unemployment, IP, NFCI (2011-05+); market series
  lagged one business day; nine pre-specified regimes; regime-conditional ICs in the results.
- `actions.py`: explicit event + resolution per removed member: still listed / exit after horizon / cash (inferred,
  deal price not verified) / stock (acquirer S-4/F-4 naming the target → linked to the acquirer at the implied
  ratio) / unresolved (−30% / −100% sensitivities). Johnbrick panel: 112 still listed, 62 after horizon, 81 cash,
  42 successor-linked, 57 unresolved (of 180 in-horizon exits: 32%, the main remaining survivorship risk).
- `quality.py` + `run.quality_report`: yearly constituents, priced share, exclusions per rebalance with reasons,
  exits by resolution, extreme moves; `run.membership_xcheck`: ours vs Johnbrick vs chinobing vs thuningxu.
- `xsource.py`: Johnbrick loaders, as-traded close rebuild (Yahoo rows are split-adjusted), label→ticker crosswalk.
- `run.final_validation`: hard gate (priced ≥ 99%, 495–510 members, no duplicate dates, ≤ 5 late-priced labels).

**Methodology review** (fixed unless marked):
| Issue | Finding | Action |
|---|---|---|
| Look-ahead: fundamentals | SEC values used only if filed strictly before t | ok |
| Look-ahead: macro | first-release levels mixed vintages (payroll benchmark leak) | full vintage at t−1 |
| Look-ahead: selection | 1-month train labels end in the embargo month; test starts t+2 | ok |
| Survivorship | removed members missing (25% of member-months) | Johnbrick panel: 0.03% missing |
| Identity | ticker-based matching crossed issuers (AGN, GENZ) | labels / PERMNOs |
| Market cap | Yahoo `close` split-adjusted | as-traded close rebuilt |
| Overlapping horizons | NW lag h−1 for ICs; BH assumes positive dependence | added Benjamini-Yekutieli |
| Holding periods | only 1-month simulated | staggered 1/3/12-month tranches |
| No-signal months | old weights drifted silently | hold benchmark (excess 0) |
| Short side / borrow | not simulated | short leg + 25/100/300 bp borrow sensitivity |
| Benchmark | equal weight only | + PIT cap-weighted |
| Delistings | last price treated as final | event-specific treatment; modes only for unresolved |
| Halts | carried closes looked like calm days | Johnbrick `no_trade_days` excluded at formation |
| Open | cash-deal prices not verified; sector-aware fundamentals (banks) only via a crude flag; one CIK per ticker in the crosswalk | to do |

**Results on the validated panel** (`claude/phase_d_results.json`, 2011-07+ ICs, walk-forward tests 2014-02 → 2026-01):
no factor × horizon is significant after Benjamini-Yekutieli; the walk-forward top quintile shows no excess over
equal-weight members at 1, 3 or 12-month holding (≈ 0.0–0.9%/yr, every 95% CI spans zero), trails the cap-weighted
benchmark by ~3%/yr, and the long-short loses money after 100 bp borrow and 25 bp costs. The value signal in the
earlier smoke run (11/328 removed members priced) does not survive, consistent with survivorship bias. This is a
**null result for the current 18-factor set; nothing is promoted.**

## 2d. Session 2026-12-18 (five-layer mandate)

- `compass/hist/macro_lab.py` (`python -m compass.hist lab`, about 15 s; tests in `tests/test_hist_macro_lab.py`):
  - E1: conditional momentum.
  - E2: regime factor timing.
  - E3: macro overlay vs a same-exposure constant mix, trend and vol targeting.
  - E4: macro → industry forecasts vs industry momentum.
- Inputs: French files in `HIST_DIR/french/`; FRED/ALFRED long series in `HIST_DIR/macro/long_monthly.json.gz`.
- Output: `claude/phase_d_macro_lab.json`.
- Report: `claude/PHASE_D_FINAL_REPORT.md`, containing comparisons A–F, the 10 deliverable items and the assessment.
  Source audit batch 2 is in `PHASE_D_SOURCES.md` §6; shallow clones are in `/home/user/ext_audit`.
- Results:
  - No macro return edge (E2, E4 are nulls).
  - Momentum crash control demonstrated (E1).
  - Macro drawdown overlay: consistent but not significant (E3).

## 2e. Session 2026-12-18 (deep dive)

Report: `claude/PHASE_D_DEEP_DIVE.md`. Command: `python -m compass.hist deepdive`.

New modules:
- `rankbt` (production-ranking buy/sell backtest; momentum sizing on a 1996+ panel cached in
  `HIST_DIR/study/long_panel_1995.pkl`)
- `insider` (Form 3/4/5 slim extracts in `HIST_DIR/insider/`)
- `interact` (FF12 industries from SEC SIC in `HIST_DIR/sec/sic.json.gz`; extra items in
  `HIST_DIR/study/pit_extra.pkl.gz`)
- `macro_lab.e5_international` (`HIST_DIR/macro/intl.pkl`)

Requires `lightgbm` (pip install).

Results:
- The production v1 BUY list does not beat the SELL list at 1–36 months; its regime tilt hurts.
- Credit-stress risk-off replicates in 10/12 foreign markets.
- Insider cluster buys do not work in large caps.
- Improving accruals is the best fundamental signal (q 0.09).
- GBM IR 0.5, not significant.

## 2f. Research candidate v3 and forward test (2026-12-18)

- `compass/hist/candidate.py`; report `claude/PHASE_D_CANDIDATE_V3.md`.
- Results vs S&P 500 TR, 2011-07 to 2026-11:
  - BUY − SELL +4.7%/yr (CI 2.4 to 7.0).
  - BUY 15.6% CAGR, Sharpe 0.89, max DD −29.9%; S&P 500 14.1%, 0.89, −23.9%.
  - BUY vs S&P +1.6% gross, +0.4% net (n.s.); SELL −3.1% vs S&P (significant).
- Frozen forward test in `claude/forward_test/` (spec, model, 2026-11 lists). Do not edit; make a new version instead.

## 2g. Research-v4 ML engine and monthly forward test (2026-12-18)
**The v4 engine** (`candidate.run_v4`, `freeze_v4`) is gradient-boosted trees built from all Phase D conclusions:
- industry-relative inputs, the combinations, and size;
- momentum hidden in bear markets;
- sign constraints;
- depth 2;
- an expected-return table by score decile;
- the top 3 drivers per stock.

**Results:** `claude/phase_d_candidate_v4.json`; write-up in PHASE_D_CANDIDATE_V3.md §Research-v4.
- The v4 ML model beats the v3 ML model, but **not the v3 rules**.
- The expected returns are overstated about 3× (calibration slope 0.31).

**Bug fixed:** `score_frozen` mixed up rows, so the blend silently fell back to rules only.
- Fixed with an assert, and a test was added.
- The v3 frozen lists reproduce exactly. The v4 picks were regenerated.

**Frozen folders:** `claude/forward_test/research-v3` and `research-v4`. Runbook: `claude/forward_test/README.md`.
A monthly scheduled task (4th of each month, 18:43 UTC, fresh session) runs `forward record` / `forward track` and
pushes only `claude/forward_test/`.

## 2h. Post-v4 programme (2026-12-18)
The report and handover are in `claude/POST_V4_RESEARCH.md`; results in `claude/post_v4_results.json`; code in
`compass/hist/postv4.py` and `filings.py`.
- **No new general signal** qualified: 47 tests, none pass Holm.
- **What helped:** a turnover buffer (cost), and late-filing / restatement warning flags (SELL side).
- **Small-cap spread** reflects dispersion, not information.
- **Market caps** need repair: SEC share-count outliers and dual-class double counting.
- Frozen v3/v4 and the scheduled task are untouched.

## 2i. Industry-specific alpha discovery (2026-12-18)
The report is `claude/INDUSTRY_ALPHA.md`; results in `claude/industry_alpha_results.json`.
- **Code:**
  - `banks.py`: FDIC Call Report download, lead charters, label panel, signals;
  - `industry.py`: buy-and-hold cohort long/short evaluator;
  - `specialist.py`: XBRL signals for insurers, REITs, energy, semis and biopharma.
- **Caches:** `HIST_DIR/fdic/` (127 quarters, banks ≥ $1bn), `HIST_DIR/fda/` (openFDA Drugs@FDA), `HIST_DIR/macro/DCOILWTICO`.
- **Result:** 116 tests; none pass Holm or BH. The a priori combined cross-industry long/short is flat (−0.7%/yr, 2012+).
- **Hypotheses kept:**
  - bank FDIC fragility (SELL side; incremental to v4 inside banks 2016+);
  - biopharma goodwill/balance-sheet SELL;
  - semis capex/R&D SELL.
- **v4** is the better selector inside energy and biopharma.
- **Repos audited** (none adds point-in-time data beyond FDIC):
  - bank panels: mplosser/bankpanel, data_call_report, call-report/data-collector, smkwray/bankalm (FDIC funding
    fragility; its field list was used);
  - insurance: EKtheSage/cas-schedule-p-data-model (1988-97 only), kuurtali/ibnr-reserving (synthetic);
  - REITs: JoshGutierrez56/Cap-Rate-Decomposition (sector-level);
  - energy and semis: the-agi-solutions/texas-oil-gas-data (county level; latest-12-month operators only),
    nwfella/memory-price-index (2025-26);
  - FDA and biopharma: opvia/fda-gxp-datasets (2021-26), IBPA/drug-approval-forecast, Biopharma-Atlas,
    pharma-pipeline-intelligence, fda-mcp, biovalue;
  - patents: PatCit (deprecated), patentpulse (proprietary licence), fastpat;
  - text: 10k-Textual-Analysis, Item7-readability;
  - SEC datasets and notebooks: SEC-XBRL-Financial-Statement-Dataset, quantisnow notebooks;
  - general and other: plutus-quant, global-firm-financials (Compustat-derived; licence issue),
    jordanbell2357/datasets (no licence).
- **Analyst estimates:** I/B/E/S (WRDS) needs the user's own access; current estimates were never substituted.
- **Not frozen:** nothing. The research-v5 question from §2h is still open.

## 2j. Industry candidates forward test and macro × industry × factor screen (2026-12-18)
The report is `claude/MACRO_INDUSTRY_FACTOR.md`; the ledger is `claude/RESEARCH_LEDGER.md`; results are in `claude/macro_industry_factor_results.json`.
- **Frozen, research only:**
  - `claude/forward_test_industry/bank-fragility-v1` and `biopharma-goodwill-v1`, each with spec, baseline (in-sample) and a snapshot at 2026-11;
  - module `python -m compass.hist.fwd_industry record|track`;
  - its own scheduled task `trig_01Wj9nbxMpJpMn6yQZwJC1L1` (cron `17 19 5 * *` UTC, first run 2027-01-05), which commits only that folder.
  - The v3/v4 task and its folder are untouched: `candidate.record` scans every spec in `claude/forward_test/`, which is why the candidates live elsewhere.
- **Pass rule (pre-registered):** at least 24 forward lists; 6m L/S t ≥ 2; candidate t ≥ 2 given v4; SELL below the industry.
- **Macro screen (`macro_ixf.py`):** 90 pre-specified IC × PIT-macro tests; none survive Holm/BH; walk-forward OOS R² is negative. Industry pooling shows no heterogeneity.
- **Only robust new result:** SMB after wide credit spreads (t 3.8, 1975+). It is a portfolio-level allocation effect and weak inside the S&P 500 (t 1.8). Watchlist only.
- **New caches:** `HIST_DIR/macro/{INDPRO,DRTSCILM,BUSLOANS,M2SL,UMCSENT,NEWORDER}.first.json.gz` (ALFRED first releases).

## 2k. Data infrastructure, regimes and strategy discovery (2026-12-18)
Reports:
- `claude/DATA_INFRA_REGIME_ALPHA.md`: infrastructure programme, parts 1–15;
- `claude/ALPHA_STRATEGY_DISCOVERY.md`: strategy assessment, deliverables 1–13;
- `claude/PERPLEXITY_DISCOVERY_PROMPT.md`.

Results are in `claude/data_infra_alpha_results.json`.

**PIT macro store** (`compass/hist/pitstore.py`; tests `tests/test_hist_pitstore.py`):
- 49 FRED/ALFRED series in `HIST_DIR/pitstore/<SID>.parquet`, each with `.meta.json`.
- Vintage series are usable from `realtime_start` + 1 business day. Market series are usable at observation + 1
  business day and fetched as the current vintage (daily series exceed ALFRED's vintage cap).
- Backfilled first vintages, and NFCI/ANFCI/STLFSI4, are flagged `uncertain`.
- Use `growth_asof` (single vintage). `macro_lab.ip_g12` mixes first releases across vintages: correlation 0.72
  with as-published growth.

**Helpers** (`compass/hist/alpha_lab.py`; tests `tests/test_hist_alpha_lab.py`): numpy HAC OLS, expanding
transforms, walk-forward R², perf, deflated Sharpe, PBO (CSCV).

**Results:**
- Fundamental-change composite: not reproduced (IC 0.009, t 1.0; incremental to v4 t −0.5).
- SMB × credit: reproduced (t 3.8), but investable IWM−SPY is only t 2.05, and the v4 overlay changes the Sharpe by
  less than 0.02.
- Regimes: OOS R² ≤ 0.
- Bank-stress timing: every rule lowers the Sharpe.
- Risk-based weights: smaller drawdown, same Sharpe; PBO 0.82.
- **No promotion.**

**Next steps:**
1. WRDS/IE access check (CRSP, Compustat, I/B/E/S, OptionMetrics).
2. 10-K text-change signal.
3. ZipLime 8-K event study.
4. Philadelphia Fed real-time data and SPF into the store.

## 2l. Text change, learning to rank, conformal, revisions (2026-12-18)
Report: `claude/TEXT_LTR_REVISIONS.md`; results: `claude/text_ltr_revisions_results.json`.
- **Module:** `compass/hist/tenk.py` (tests `tests/test_hist_tenk.py`).
  - Cache `HIST_DIR/tenk/{cik}.pkl.gz`: hashed word counts and sentence hashes per 10-K; no raw text.
  - Rerun `tenk.download(cik)` to add new filings.
- **DoltHub earnings clone:** `HIST_DIR/ext/dolt/earnings`; export `eps_estimate_all.csv`.
  - The dolt binary was a scratch download; reinstall it from the GitHub release if needed.
- **Only new lead:** 10-K whole-document similarity (SELL side; incremental to v4 t 2.9).
  - Frozen spec in `claude/forward_test_text/text-change-v1/`.
  - **Not scheduled**: needs user approval and its own scheduled task. Do not add it to the existing forward-test
    folders.

## 3. Known data limits (must be stated in every result)

- **Delisted-company prices: partly solved, not yet solved.** Tiingo has validated history for most removed members
  but not all: ~61 of 328 have no usable listing (mostly pre-2012 exits and reused tickers) and some histories are
  truncated. Terminal return = last traded close (cash mergers; bankrupt issuers continue on OTC `Q` tickers).
  Stock-for-stock mergers and spin-offs (e.g. YHOO→AABA) are treated as last price, which ignores what holders
  received. **Survivorship bias is NOT solved** until the residual gap is measured per year and bounded with the
  −30% / −100% sensitivities.
- XBRL starts mid-2009 for large accelerated filers and mid-2011 for all filers: 2009–2010 decision dates have thin
  fundamentals (absent, not zero). Lehman (2008) and other pre-XBRL exits have no Company Facts.
- The Wikipedia changes table lists 11–19 changes a year for 2009–2014 (S&P makes ~20–25+). Paired add/remove
  omissions don't move the member count, so early-period membership is incomplete. A cross-check source is needed.
- One CIK per ticker: a ticker reused by a different issuer inside the window maps to one issuer. Interval-level
  resolution is still to do. Audited cases are AGN (Watson/Actavis/Allergan plc mapped to Allergan Inc, CIK 850693;
  fixed only in `biopharma-goodwill-v1`), CB-201601/CB, JCI-201609/JCI, IR/TT, FOX-201903/FOX and MRK/SGP-200911.
  These affect v4's features, which stay frozen as they are.
- Bank "revenue" (`Revenues` tag) isn't comparable to industrial revenue; factor definitions must be sector-aware.

## 4. Next steps (handover)

State: branch `claude/busy-newton-csafgw`; caches in `HIST_DIR` (`~/.cache/macro-compass/hist`: `sec/`, `macro/`,
`ext/johnbrick/`, `prices/` Tiingo cache, `study/pit_table.pkl.gz`). Rebuild: `python -m compass.hist membership`,
`ciks`, `sec` (~40 min), download the Johnbrick release files into `HIST_DIR/ext/johnbrick/`, then
`python -m compass.hist study` (~6 min; `--source tiingo` for the old panel).
1. Resolve the 57 unresolved exits (deal terms from 8-K / DEFM14A; S-4 exchange ratios instead of implied ratios).
2. Industry classification (SIC from EDGAR submissions) → sector-relative factors and industry-specific valuation.
3. Valuation layer: PIT EV (debt, cash), EV/EBIT, EV/Sales, FCF yield, ROIC; dynamic discount rates from `macro.py`
   + rolling beta; record fair value + assumptions per date, then calibrate against 3/6/12-month total returns.
4. Insider (Form 4 via EDGAR bulk) and FINRA short interest with publication lags.
5. Analyst estimates remain an open gap (no free PIT source found).
6. Ranked next experiments are in `PHASE_D_FINAL_REPORT.md` §9:
   - first, long-only momentum-tilt sizing on the stock panel;
   - then the E3 overlay out of sample on non-US market prices;
   - then insider cluster buying from SEC Form 345 data sets.
