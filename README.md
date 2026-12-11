# Macro Compass

A world-map dashboard that ranks 20 major economies, the 11 GICS sectors, 24 industries and a ~165-stock universe from free data. A GitHub Action rebuilds `docs/data.json` every weekday morning, and GitHub Pages serves `docs/index.html`.

```
IMF WEO (DataMapper API) ─┐
OECD CLI (SDMX, DBnomics fallback) ─┤
FRED (CSV or API key) ─┼─> build_data.py ─> docs/data.json ─> docs/index.html (D3 map)
Yahoo Finance (yfinance) ─┘        ▲
                     GitHub Actions cron, weekdays 11:17 UTC
```

The `docs/data.json` in this zip is **synthetic** (`python build_data.py --demo`). The first Action run replaces it with live data.

## Deploy (private)

Macro Compass is deployed privately: Cloudflare Pages behind Cloudflare Access, with the personal portfolio store in Cloudflare D1. **GitHub Pages must stay disabled**: a private repository does not make a Pages site private, and every workflow that commits or deploys private data refuses to run while Pages is enabled (`compass/privacy.py`). One-time setup, secrets and the privacy model: `ARCHITECTURE.md`.

Workflows:
- `update` (daily model build);
- `events-earnings`;
- `market-data` (Yahoo prices 3× intraday, delayed; profiles, news, economic calendar and the 30-economy dataset after the close);
- `research` (manual stages);
- `deploy` (Cloudflare Pages + D1 migrations, after any data workflow or code change on `main`).

Run locally: `pip install -r requirements.txt && python build_data.py && python -m http.server -d docs`.
Faster run: `--skip-fundamentals` (stocks scored on regime + momentum only).

## What gets scored

Every score is a weighted mean of cross-sectional z-scores (clipped ±2.5) mapped to 0-100 (50 = set average, +20 per standard deviation). Missing factors are dropped and the remaining weights re-normalised; `coverage` reports how much weight was actually available.

| Level | Factors (weight) |
|---|---|
| Country | Growth 25%: IMF next-year real GDP (40%), gap vs own 10-yr median ex-2020/21 (35%), acceleration (25%). Inflation 15%: distance of next-year CPI from target (60%), direction (40%). Labour 10%: forecast change in unemployment. Leading 25%: OECD CLI vs 100 and 3-month change. Market 25%: country ETF 12-1m, 6m, vs 200-day average |
| Sector (SPDR ETFs) | Cycle fit 40%, momentum 35% (12-1m 60/6m 40), trend vs 200-day 25% |
| Industry (24 ETFs) | Same as sector; cycle fit adds an inflation beta |
| Stock | Sector cycle fit 30%, momentum 25%, quality 20% (ROE, operating margin, leverage; within sector), value 15% (forward earnings yield; within sector), analyst 10% (target upside, recommendation mean) |

**Cycle phase** (per country, from the OECD CLI): below 100 and rising = Recovery; above and rising = Expansion; above and falling = Slowdown; below and falling = Contraction. Saudi Arabia has no CLI, so it falls back to the GDP gap and acceleration. **Quadrant** = growth direction × inflation direction (Goldilocks, Reflation, Stagflation, Disinflationary slowdown). For the US, the inflation direction uses core CPI 3m annualised vs the prior 3 months (FRED); elsewhere it uses the IMF CPI forecast change. Sector tilts by phase and the inflation overlay are in `compass/config.py` (`PHASE_TILTS`, `INFLATION_TILT`). The global sector fit weights the US 60% and the other 19 economies 40%.

## Fundamental verification (Phase 2)

Every stock in `data.json` carries a `verification` block, plus `provisional` and `provisional_reasons`:

- `raw`: provider inputs as received (price, shares, market cap, forward EPS/P/E, ROE, operating margin, D/E, target, analyst count, retrieval time).
- `reported` (historical): market cap is recomputed as price × shares; shares are checked against the SEC cover page; ROE (TTM net income / average equity) and operating margin (TTM operating income / TTM revenue) are checked against SEC Company Facts, with the period, tags, form and filing date recorded.
- `estimates`: forward EPS and consensus target are labelled unverifiable. Forward P/E is checked only against price ÷ forward EPS. Targets need at least 5 analysts.
- Each metric is marked `verified`, `unverified`, `anomalous` or `missing`. Anomalous or unreliable inputs are passed to scoring as missing, never as favourable values, and the score is marked provisional. Raw values are always kept.

Set the `SEC_USER_AGENT` secret (for example "Your Name you@example.com"): SEC asks automated clients to identify themselves. Tolerances and ranges are in `VERIFICATION` in `compass/config.py`.

## Research platform (Phase 3)

`docs/index.html` is a six-section single-page app (hash routes, no build step). It reads `docs/data.json` and `docs/history/*`:

| Section | Route | Shows |
|---|---|---|
| **Phase 7 navigation** | Overview · Economies (`#/economies`, all 30) · Markets (`#/markets`) · Calendar (`#/calendar`, `#/earnings`) · Sectors · Stocks · Portfolio (`#/portfolio`, private) · Research (`#/model` is the former model-portfolio page) | horizontal tabs with sub-views; see ARCHITECTURE.md |
| Global overview | `#/overview`, `#/country/USA` | world map, regimes, country rankings, US indicators, country profiles |
| Sector rankings | `#/sectors`, `#/sector/TECH` | sector and industry heatmaps, score history, drilldowns |
| Stock screener | `#/screener?sector=ENRG` | filterable and sortable 166-stock table, CSV export |
| Stock profiles | `#/stock/MSFT` | factor contributions, metrics, analysts, price chart, geography, verification |
| Data quality | `#/quality` | source coverage and freshness, SEC and metric verification, provisional scores |
| Regime history | `#/history?t=AAPL&d=2026-06-30` | what the model said about a stock on a date, plus macro trends |

**History archive (`docs/history/`).** Each successful live run writes `snapshots/YYYY/YYYY-MM-DD.json`: a compact columnar copy of that day's published scores, inputs (as scored and as reported), verification, provisional flags, geographic alignment and source timestamps. It also updates `index.json` and `timeseries.json`, the append-only `geo.json`, and rebuilds `prices_weekly.json` and `macro_series.json`. Dates with a snapshot are shown as **archived point-in-time**. Earlier dates are a **partial reconstruction** that uses only prices, annual reports filed by that date, and OECD leading-indicator months published by then (from today's revised vintage). It shows no scores, fundamentals or analyst data.

**Geographic exposure.** Revenue by geography comes from the XBRL geographic segments in the last three annual reports (10-K / 20-F / 40-F). They are mapped to the 20 economies: country members directly, standard regions as equal-weighted groups, company-specific members by name (flagged as inferred). Anything else is reported as unattributed. Headquarters location is never used as a substitute. The formula is in `compass/geo.py` and is mirrored in `docs/js/analysis.js`; the tests check that the two agree. Up to 60 new filings are downloaded per run, so a cold start fills in over a few runs.

Local preview: `python build_data.py --demo --write-history --out /tmp/site/data.json --history-dir /tmp/site/history`, copy `docs/index.html docs/css docs/js docs/world.json` into `/tmp/site`, then run `python -m http.server -d /tmp/site`. Tests: `python -m pytest -q` (the Node parity tests are skipped if `node` is missing). Tests never write to `docs/`.

## Platform upgrade: intelligence layer, portfolio analytics, forecasting, news, paper trading

| Area | What | Where |
|---|---|---|
| Portfolio | **Transactions:** split and reverse split, transfer out, currency conversion; objective and limits; instrument details and manual prices. **Prices:** delayed quotes, refreshed every 5 minutes while open. **Analytics:** currency P&L, calendar returns, capture ratios, risk contribution, contribution to return, factor exposures, characteristics, scenario stress, risk monitor | `#/portfolio` (Risk monitor, Exposures & attribution) · `docs/js/pf-core.mjs` · `migrations/0002_portfolio_upgrade.sql` |
| Research | **Valuation:** market-implied expectations (reverse valuation), expected return by scenario, dividend-discount cross-check, valuation history. **Quality:** measured scores with evidence. **Thesis:** stance, measurable invalidation conditions and a research memory of what changed | company pages · `compass/valuation.py`, `quality.py`, `thesis.py` |
| Forecasting | **Models:** forecasts for GDP, CPI and unemployment (annual), and policy rates and the leading indicator (monthly, 1–24 months). **Validation:** backtests against a naive baseline, calibrated 80% intervals, stored vintages and live accuracy. **Regimes and analogues:** growth, inflation, policy and credit regimes, plus historical analogues | `#/forecasts`, `#/accuracy` · `compass/forecast.py` |
| News | Yahoo news plus free central-bank, SEC and media RSS feeds. Syndicated copies are deduplicated, then each story is linked to companies, sectors and economies, sorted into 15 categories and 8 transmission themes, and given importance and impact labels (never price forecasts) | `#/news` and the news sidebars · `compass/news.py` |
| Scenarios | Nine hypothetical macro scenarios, shared by the portfolio stress test, the scenario page and the paper-trading engine | `#/scenarios` · `docs/scenarios.json` |
| Scanner | A screen combining valuation, quality, thesis and stock-v2 | `#/scanner` |
| Expected returns | Market and sector 12-month expected returns, validated walk-forward (the baseline is published unless the model beats it out of sample), with risk and macro sensitivity | `#/equity` · `compass/equity_forecast.py` |
| Point-in-time data | FRED/ALFRED first releases and ECB series with publication lags, plus yield-curve, credit and liquidity monitors | `compass/pit.py` · **DATA_SOURCES_PLATFORM.md** |
| Paper trading | Interactive Brokers paper trading only (the live trading path is refused), plus a simulator, risk limits, a kill switch, an auditable journal and a local runner | `#/paper` · `compass/trading/` · **TRADING.md** |

## Recommendations, portfolio and backtesting (Phase 4)

Three new sections: **Recommendations** (`#/recs`), **Model portfolio** (`#/portfolio`) and **Backtest** (`#/backtest`). Country profiles also gain a "Why it scores" breakdown: factor contributions, indicators improving or deteriorating, change since the previous snapshot, and industry and asset-class implications.

- `compass/explain.py`: country explanations, built only from scored data. Missing inputs show as "no data".
- `compass/recommend.py`: top 10 industries (existing composite 80% + constituents' revenue macro 20%) and top 10 country × industry ideas (country macro 35%, local cycle fit 30%, global theme price 20%, held-ETF price 15%). Broad-ETF ideas need the sector to be at least 10% of the country ETF, and their industry signals are scaled by that weight. Regional ETFs (EUFN) are one regional idea. Conviction is separate from the score.
- `compass/portfolio.py`: equal or conviction weights, one position per ETF, cash for weak signals, caps (position 25%/15%, country and sector 40%), 0.5% rebalance band.
- `compass/backtest.py`: writes `docs/backtest.json` on each live run. Two modes:
  - **Reconstruction**: signals rebuilt from prices on or before each month end, plus leading-indicator months published by then (revised vintage). No IMF forecasts or geography.
  - **Archived**: replays the portfolio weights stored in daily snapshots since Phase 4.
  - Trades execute at the next day's close, with 10 bp one-way costs and cash earning the T-bill rate.
  - Prices are adjusted closes (USD total return). A CAD view uses FRED DEXCAUS.

The full method and all weights are in each module's docstring and in `config.py` (`RECOMMEND`, `PORTFOLIO`, `BACKTEST`).

## Factor research and model governance (Phase 5)

Research only: nothing here changes production weights automatically.

- **Run it:** Actions → *factor-research* → Run workflow (`source=french`). It needs the `FRED_API_KEY` secret for ALFRED first-release vintages; without it the cycle-fit factor is reported as untested rather than tested on revised data. Output: `docs/research/report_<source>.md|json`, every run archived in `docs/research/runs/`, and the append-only `docs/research/registry.json` (cumulative count of configurations examined, used by the deflated Sharpe ratio). Locally: `python -m compass.research --source french --out /tmp/research`.
- **Data:** French 49 US industries (value-weighted, from 1926; reconstructed index proxies, not investable), FF5 + momentum factors, industry BE/ME lagged to July, ALFRED first releases of INDPRO and CPI as a point-in-time cycle proxy. The repo ETF panel (`--source etf`) is investable but only about 5 years long, so it is reported as inconclusive.
- **Method:** the hypothesis, horizon, metric and benchmark are fixed in `compass/research.py`. Then a 66-point weight grid, expanding walk-forward with purge and embargo, recency schemes and regime shrinkage chosen on inner validation, and the last 120 months held out and evaluated once. Overfitting controls: White's Reality Check (primary), Hansen's SPA, PBO (CSCV), deflated Sharpe, plus HAC t-statistics and block-bootstrap intervals (`compass/stats.py`).
- **Decision:** `decide()` keeps the production weights unless every check passes. To promote, edit the weights in `compass/config.py`, bump `MODEL.version`, set `effective` and add a changelog line.
- **Versioning:** `data.meta.model` and each snapshot carry the model version and a hash of all weights.
- **Paper portfolio:** `docs/history/paper.json` freezes the default portfolio once a month in a hash-chained, append-only ledger. It is replayed into `backtest.json` under `paper`.

## Macro allocation vs relative selection (stage 6, research and paper mode)

Tests whether macro conditions should decide *how much* equity and *which sectors* (allocation), while momentum and trend decide *which industries* (selection), instead of mixing the regime into the industry ranking.

- **Run:** Actions → *factor-research* → `stage=separation`. Needs `FRED_API_KEY`. Writes `docs/research/report_separation_french.md|json` and updates the research registry. Source downloads are retained in the GitHub Actions cache; raw French data is not committed to this public repository.
- **Design:** pre-registered in `compass/separation.py`. Decisions use walk-forward validation over 1960-01 to 2016-09. The 2016–2026 Phase 5 holdout is reported as previously examined and can only veto. The design includes a 2×2×2 factorial (selection × exposure × sector tilts), production, momentum-only and benchmarks, exact Brinson attribution, results by horizon and regime, 55 overlays with Reality Check and PBO, and an executor verified against `backtest.simulate`.
- **Live:** `data.allocation` (the *Macro allocation* page) shows equity exposure, sector budgets, the research portfolio with reasons and risks, and relative-strength rankings. It is frozen in `config.RESEARCH_MODEL` and recorded monthly in `docs/history/paper_research.json`. Production weights are unchanged.
- **Limits:** US industries only, so nothing here establishes country allocation. Industry quality has no long history.

## Industry-aware stock scoring (Phase 6A, stock-v2, research)

Scores each stock against comparable companies, using metrics and weights suited to its industry. It sits beside the unchanged production score.

- **Archetypes:** 20, mapped from the Yahoo industry. Each has its own metric set and documented factor weights (quality, growth, momentum, valuation, balance sheet, industry operating). The weights are not fitted to returns. The catalogue is in `STOCK_METRICS.md`; regenerate it with `python -m compass.metrics > STOCK_METRICS.md`.
- **Data:** the SEC Company Facts document that is already downloaded is now reduced to dated financials (`compass/financials.py`). These are archived append-only in `docs/history/fundamentals.json`. Extra yfinance fields come from the same request. Phase 2 verification still screens provider values.
- **Scoring:** robust peer scores (median/MAD) within the narrowest group with at least 5 comparable companies, falling back within each metric's scope. These are blended with absolute anchors, so the best of a weak peer group isn't scored as strong. Each stock also gets a lifecycle class with its reason, confidence, factor contributions and an explanation.
- **Output:**
  - `data.json` stock fields: `score_v2`, `archetype`, `lifecycle`, `confidence_v2`, `v2_*`.
  - `docs/companies/<TICKER>.json`: per-stock detail (stock-v2, industry fundamentals, valuation), loaded lazily by the profile page; `docs/companies/index.json` holds the summary.
  - `meta.stock_model`: version and method.
- **Point in time:** `stockscore.build_pit(..., asof)` uses only filings dated on or before the date. Provider fields and estimates are flagged `not_point_in_time`.
- **Not changed:** recommendations, portfolios, macro and backtests still use the production score (`stock-v1`).

**Stock research and monthly top-10 backtests:** run Actions → *factor-research* → `stage=stocks`. This needs the `SEC_USER_AGENT` secret, plus `FRED_API_KEY` for the macro comparisons.
- **Data:** it downloads monthly split-adjusted and total-return closes with split events, merges SEC Company Facts with `fundamentals.json`, and adds CAD/USD and the T-bill rate from FRED. Raw data stays in the Actions cache.
- **Point in time:** each month-end is re-scored with information available then. A filing is usable from the day after it was filed. Market cap = split-adjusted close × shares outstanding filed before the date.
- **Outputs:**
  - `docs/research/stock_research.json|md`: four candidate factors, scored industry-neutral and compared with the global version. Factors are selected on train and validation data only, with prices masked after validation. The selected set and its fixed 10% weights are frozen, then evaluated once on the holdout; holdout diagnostics never change the set. Also includes recommendation accuracy over 1–24 months.
  - `docs/research/stock_backtest.json`: the full monthly history of each strategy, its holdings and SPY/ACWI total returns.
- **Strategies:** every strategy, including the factor, frozen-combination and macro variants, runs equal-weighted and conviction-weighted on identical signals and rebalance dates. Conviction sizing uses the ranking model's own inputs: stock-v1 portfolios use v1 momentum, quality, value and coverage, not stock-v2.
- **Frozen combination:** it starts at its inception, the first rebalance on or after its freeze date (the end of validation). It has no holdings, returns or statistics before then, and the page moves an earlier selected start to that date.
- **Diagnostics:** net share issuance is measured only between dated share counts inside configurable windows (`config.STOCK_V2.issuance`), and the actual elapsed months are recorded. Asset growth is also reported with acquisition-flagged observations removed, as a separate diagnostic.
- **Page:** *Stock research* has a strategy selector, start and end dates, USD/CAD, the chart, and the holdings table directly below it.
- **Limits:**
  - No trading costs assumed.
  - **Current-universe simulation:** today's 166 stocks only, so survivorship bias.
  - stock-v1 is only partly reconstructed: forward P/E and analyst inputs have no history.

## Industry fundamentals, valuation and the global research layer (Phase 6B, research)

All of this sits beside production. It does not change stock-v1, recommendations, portfolios, macro allocation or backtests. The details are in `PHASE6B_REPORT.md` and `PROVIDERS.md`.

- **Earnings quality** (`compass/kpis.py`): accruals is shown on each profile with its value, industry percentile, 3/5/10-year trend and confidence. The real Phase 6A evidence is read from `docs/research/stock_research.json`, along with its limits. It is not in any score, because the frozen v2+accruals portfolio did not beat v2.
- **Industry Fundamentals & Financial Health** (`compass/kpis.py`): every KPI documents its formula, unit, direction, significance, applicability, source, reference range and limitations.
  - Peer table: company, peer median, percentile and assessment.
  - Trends over 3, 5 and 10 years, marked improving, stable or deteriorating. A trend counts only when the change is material and its sign agrees with the actual start-to-end change.
  - Interpretation lines trace back to their numbers. Missing data is labelled as missing.
- **Valuation engine** (`compass/valuation.py`, mirrored in `docs/js/analysis.js`):
  - The method is chosen by company type:
    - FCFF DCF, normalised for cyclicals;
    - residual income for banks and insurers (tangible book for banks);
    - FFO capitalisation for REITs;
    - normalised FCF for miners and upstream energy;
    - revenue multiples for loss-makers.
  - Each valuation shows the enterprise-to-equity bridge, bear/base/bull cases, sensitivity grids, editable assumptions and peer-multiple cross-checks.
  - Its confidence rating is kept separate from the quality score.
  - A company that cannot be valued reliably is reported as `not_valued`, with the reason.
  - Invariants are tested: a higher WACC never raises value, a higher terminal growth rate never lowers it, and more net debt always lowers equity value.
- **Global layer:**
  - `compass/securities.py`: a security master with internal ids, ISIN/LEI check digits, CIK and MIC. It links ADRs to their primary listing, handles ticker reuse by date, detects duplicates, and keeps delisted listings in the point-in-time membership.
  - `compass/providers.py`: interchangeable adapters for SEC, Yahoo, EODHD, FMP, CRSP/WRDS and GLEIF. Keys are read only from environment secrets. A missing provider raises an error naming the dependency.
  - `compass/globaldata.py`: the 30-economy registry, a 1,000-company planning allocation, GAAP/IFRS and point-in-time FX normalisation, the macro catalogue, layered regimes from published-by-date inputs, an append-only vintage store and out-of-sample leading-indicator tests.
- **Backtest audit** (`compass/btaudit.py`; Actions → *factor-research* → `stage=audit`) writes `docs/research/phase6b_audit.json`. It covers:
  - the country × industry window audit: concentration, drawdowns, cash, costs reconciled to turnover × 10 bp, and contributions;
  - gross, 10 bp, 25 bp and 50 bp runs for the stock strategies, plus the break-even cost;
  - expected shortfall and recovery times, and calendar stress episodes;
  - delisting-assumption sensitivity, labelled ETF actual vs proxy extension, walk-forward splits and the prospective-validation register.
- **Site:**
  - Profile sections: *Industry Fundamentals & Financial Health*, *Earnings quality* and *Valuation*.
  - New pages: *Industry fundamentals* (`#/industry/<archetype>`) and *Coverage* (`#/coverage`).
  - The screener gains an *Upside* column.
  - The extra files under `docs/companies/` load lazily.
- **Blocked by data:**
  - Non-US companies, delisted-inclusive universes and backtests before about 2009–2011 need a licensed provider (`EODHD_API_KEY`, `FMP_API_KEY` or WRDS). See `PROVIDERS.md` for licence limits on public display.

### Phase 6B revision

- **Score history.** Charts on the sector, industry, country and regime pages show archived published snapshots as solid lines and reconstructed month-end scores (`docs/score_history.json`, from the backtest signals) as dashed lines.
  - Ranges: 1Y/3Y/5Y/MAX. A range is offered only when the data cover it.
  - You can compare up to 8 series.
  - Axis labels follow the span (days, months or years), so a week of daily snapshots is no longer labelled "Dec 26" six times.
  - The latest score is never copied backwards.
- **Backtests.**
  - Portfolio on any date: holdings, weights, entry and exit dates and prices, contribution over the holding period, signal score, and why each position was removed.
  - Gross, 10, 25 and 50 bp cost settings, with the ETF backtest re-priced exactly at each trade.
  - Period shortcuts; expected shortfall and recovery time; data-class badges (actual, survivorship-limited, reconstructed, proxy, synthetic).
  - A multiple-testing warning (deflated Sharpe, PBO) from the audit.
  - An optional long free-data reconstruction (`docs/research/backtest_long.json`).
- **Explanations.** Each country page opens with an analytical overview covering regime, score, supports, drags, asset classes, industries with their transmission channel, and risks. Each factor expands into its full derivation: raw input, status, cross-country mean and z-score, cap, weight and points. Stock profiles open with a company overview that separates company data from model interpretation. Everything comes from `compass/narrative.py`, with no LLM, and is regenerated on every build.
- **Global data** (`compass/globalcollect.py`; Actions → *factor-research* → `stage=global`): macro data for 30 economies and an ACWI-based company universe resolved through OpenFIGI, GLEIF and SEC. It reports provenance and per-economy coverage. Keys come from `FRED_API_KEY` and `OPENFIGI_API_KEY` secrets. See `DATA_SOURCES.md`.

## Known limits of v1

- **Forecast cadence.** IMF WEO updates twice a year (April and October), so the growth, inflation and labour factors are slow. The CLI (monthly) and market factors (daily) carry the short-term signal.
- **US bias.** The sector and stock layers use US-listed proxies; the country layer is the only truly global one.
- **yfinance** is unofficial and occasionally rate-limited or breaks after Yahoo changes. Fundamentals fail soft, and a run with fewer than 50 prices or no IMF data exits without overwriting the last good `data.json`.
- **Survivorship and look-ahead bias.** The universe is hand-picked from today's large caps, so the weights are not backtested. Treat the output as a screen, not a signal.
- OECD CLI amplitude-adjusted series key (`.M.LI...AA...H`) and the DBnomics fallback path should be checked against the first run's log.

## Next steps (v2 ideas)

Economist consensus via monthly CPI/PMI from DBnomics per country; local-currency equity indices; earnings-revision breadth (FMP or Finnhub free tier); a backtest of the composite on point-in-time data; Claude-written daily notes per country through the Anthropic SDK; email/Slack alerts on phase changes.

## Layout

```
compass/config.py     countries, ETFs, universe, weights, tilt tables
compass/fetchers.py   IMF, OECD/DBnomics, FRED, yfinance (all fail soft)
compass/scoring.py    regimes, composites, "why it ranks" text
compass/kpis.py       industry KPIs, peers, trends, earnings quality (Phase 6B)
compass/valuation.py  valuation engine (Phase 6B)
compass/securities.py security master; compass/providers.py data adapters; compass/globaldata.py 30-economy layer
compass/btaudit.py    backtest audit, costs, delistings, proxies, walk-forward
build_data.py         orchestrates -> docs/data.json
docs/index.html       dashboard (D3 + topojson from jsDelivr), docs/world.json map
tests/                synthetic data + pytest
.github/workflows/update.yml
```
