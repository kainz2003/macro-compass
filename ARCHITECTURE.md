# Macro Compass architecture (Phase 7 + platform upgrade)

## Hosting and privacy

Macro Compass is a private research platform. A private GitHub repository does **not** make a GitHub Pages site private, so the site is served by **Cloudflare Pages behind Cloudflare Access**:

| Layer | What protects it |
|---|---|
| Whole site (pages, `docs/*.json`, market data) | Cloudflare Access at the edge (identity provider login: email one-time PIN, GitHub or Google). Plus `functions/_middleware.js`, which re-verifies the Access JWT server-side on every request, static files included. A request without a valid token for this application's audience gets 403, even on `*.pages.dev`. |
| Personal portfolios | Cloudflare D1 (`migrations/0001_init.sql`), reached only through `functions/api/[[route]].js`. Every query is scoped to the Access identity (`owner = email`), and every write is validated against the full ledger and recorded in `audit_log`. Portfolio data never enter the repository or any static file. |
| Automation | Market-data workflow reads held symbols (only) through `/api/symbols` with a Cloudflare Access **service token**. |
| Secrets | GitHub Actions secrets and Cloudflare environment variables only; nothing in frontend code. |
| GitHub Pages | Must be **disabled**. `compass/privacy.py` checks the Pages API and stops every workflow that commits or deploys private data while Pages is enabled or its status is unknown. |

Local development: `DEV_BYPASS=1` is honoured only when the host is `localhost`/`127.0.0.1`.

### Setup (one time, manual)

1. **Cloudflare:**
   - Create a Pages project named `macro-compass` (direct upload; deployments come from `deploy.yml`).
   - Create a D1 database named `macro-compass`.
   - Zero Trust → Access → add a self-hosted application covering the Pages domain **and** `*.macro-compass.pages.dev`, with a policy allowing your email.
   - Note the team domain (`https://<team>.cloudflareaccess.com`) and the application AUD tag.
2. **Pages project → Settings → Environment variables:**
   - `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`;
   - `MARKET_SERVICE_CLIENT_ID` (the service token's client ID);
   - optional `GITHUB_DISPATCH_TOKEN` (fine-grained PAT with Actions: write on this repo) and `GITHUB_REPO` (`kainz2003/macro-compass`), which enable the "Refresh prices" button.
3. **Access → Service tokens:** create one, and add a Service Auth policy for it on the application.
4. **GitHub secrets:**
   - `CLOUDFLARE_API_TOKEN` (Pages: Edit, D1: Edit), `CLOUDFLARE_ACCOUNT_ID`, `CF_D1_DATABASE_ID`;
   - `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET` (the service token);
   - existing: `SEC_USER_AGENT`, `FRED_API_KEY`, `OPENFIGI_API_KEY`.
   - Also add the GitHub variable `SITE_URL` (the protected site URL).
5. **GitHub → Settings → Pages:** disable Pages.
6. Run **deploy**, then **market-data** with scope `daily`.

## Yahoo Finance

All Yahoo calls go through `compass/yahoo.py` (`CLIENT`), which handles:
- request pacing (`min_interval`);
- an on-disk TTL cache (in the Actions cache, never committed);
- retries with backoff;
- per-part failure isolation;
- stale-value fallback that never overwrites a good cached value;
- a source label and retrieval timestamp on every value.

`fetchers.fetch_earnings_yf` (Phase 6B) uses the same client.

**Terms:** yfinance states that it is not affiliated with Yahoo and that the Yahoo Finance API is intended for personal use only; Yahoo's terms govern use of the data. Macro Compass uses Yahoo data for one user's private research behind authentication; it does not redistribute it publicly.

Yahoo values are labelled "Yahoo (unverified)". Prices are labelled end-of-day/delayed and never real-time. Yahoo data never replace SEC-verified statements or the model valuation.

| Data | Module | Refresh |
|---|---|---|
| Prices (OHLCV, adjusted close, dividends, splits, fund capital-gains distributions), quotes, returns | `compass/market.py` → `docs/market/prices`, `quotes.json`, `dashboard.json` | 3× intraday + after close |
| Intraday (latest delayed 5-minute bar, time, derived market status) for dashboard instruments and portfolio symbols | `quotes.json` (`intraday_*`, `market_state`) | with every quotes run |
| Earnings calendar, next 30 days, universe companies | `docs/market/earnings_calendar.json` | daily |
| Profiles: info, valuation metrics, analysts, revisions, price targets, earnings dates/history, holders, insiders, statements, options, ETF holdings/sectors/expense | `docs/market/profiles/<SYM>.json` | daily, portfolio symbols always, production stocks stalest first (cap 60/run) |
| News (company news tagged with sector and economy; market news for major indices) | `docs/market/news.json` + per profile | daily |
| Economic calendar (actual / consensus / prior / revised) | `compass/calendar_events.py` → `docs/history/econ_events.json` (append-only), `docs/calendar.json` | daily |
| Earnings pipeline (Phase 6B) | `compass/earnings.py` → `docs/events.json` | weekdays |

## Metric definitions (one set, used everywhere)

| Metric | Definition |
|---|---|
| Market cap | Yahoo `marketCap` |
| Enterprise value | market cap + total debt − total cash (Yahoo `enterpriseValue` only if a component is missing) |
| P/E trailing / forward | price / trailing EPS; price / forward EPS. Undefined (–) when EPS ≤ 0 |
| PEG | trailing P/E / (earnings growth × 100); undefined unless growth > 0 |
| P/S, P/B | market cap / TTM revenue; Yahoo price-to-book |
| EV/EBITDA, EV/Revenue | EV / EBITDA (undefined if EBITDA ≤ 0); EV / TTM revenue |
| Earnings yield, FCF yield | trailing EPS / price; free cash flow / market cap |
| Dividend yield | dividends paid in the last 365 days (price history) / price |
| Dividend growth | complete calendar-year dividend totals: 1-year growth and 5-year CAGR |
| Portfolio return | time-weighted: daily returns chained, external flows (deposit, withdrawal, transfer in) at end of day. Money-weighted: annualised IRR of actual flows, shown only for spans of at least one year |
| Risk | daily returns, √252 annualisation, configurable risk-free rate per portfolio. Ratios hidden below 63 daily returns. Formulas listed on the Risk page |
| Accounting | average cost (adjusted cost base); fees in cost; splits from price data plus manual split / reverse-split transactions (deduplicated within 5 days); FX via XXXUSD daily rates; minor units (GBp, ZAc, ILA) handled; transfer out at average cost (no realised gain); currency conversion (fx) moves cash between currencies |
| Capture ratios | monthly returns; annualised geometric mean of the portfolio in benchmark up (down) months ÷ the benchmark's; ≥ 12 months |
| Risk contribution | Euler decomposition w_i (Σw)_i / σ_p on the common-date covariance of daily base-currency returns; shares sum to 100%; parametric 95% VaR = 1.645σ |
| Contribution to return | Σ start-of-day weight × daily base-currency price return per holding, split into local price and currency ((1+r_b) = (1+r_l)(1+r_fx); the cross term goes to currency) |
| Currency P&L | unrealised P&L = (qty × price − cost) × today's rate [local] + (cost × today's rate − cost at historical rates) [currency]; exact |
| Factor exposures | OLS of daily portfolio returns on ETF factor proxies (SPY, IEF, DBC, UUP, IWM−SPY, IWD−IWF, MTUM−SPY, QUAL−SPY), ≥ 126 days, t-stats shown |
| Characteristics | value-weighted Yahoo fields; P/E and P/B averaged as yields and inverted; 12-1 momentum; Morningstar super-sectors; market-cap buckets in USD |
| Stress tests | Σ factor beta × scenario shock (docs/scenarios.json); linear, hypothetical |
| Valuation additions | reverse valuation (driver at which model value = price), expected return per scenario over 3 years + dividend yield, Gordon dividend-discount cross-check |
| Quality | 0–1 scores from SEC history on seven measurable dimensions (compass/quality.py); qualitative moat factors reported as not assessed |
| Forecast skill | Theil's U = RMSE / naive RMSE in rolling-origin backtests; directional accuracy; 80% interval coverage from past errors only |

## Data contracts (new)

- `docs/economies.json`: 30 economies.
- `docs/market/{quotes,dashboard,news,meta}.json`, `docs/market/prices/*.json`, `docs/market/profiles/*.json`.
- `docs/calendar.json`.
- `/api/*` (see the header of `functions/api/[[route]].js`). Added in the upgrade: `/api/quotes` (delayed quotes, 5-minute D1 cache with labelled stale fallback) and `/api/instruments` (per-owner metadata, manual prices); portfolio `objective` and `constraints`.
- Upgrade:
  - `docs/forecasts.json`: forecasts, backtests, regimes, analogues.
  - `docs/history/forecast_vintages.json`: append-only, written only when forecasts change.
  - `docs/news.json`: news intelligence.
  - `docs/scenarios.json`: hand-authored scenario definitions.
  - `docs/history/valuation_history.json`: valuation vintages.
  - `docs/history/research_memory.json`: thesis snapshots and reviews.
  - `docs/companies/<T>.json`: now also `quality`, `thesis`, `thesis_review`, `valuation.market_implied`, `valuation.expected_returns`.
  - `docs/paper/summary.json`: optional; published locally by the paper runner.

Existing contracts (`data.json`, `events.json`, `history/*`) are unchanged.

## Frontend

- **Sections:** Overview, Economies, Markets, Calendar, Sectors, Stocks, Portfolio, Research. This is a horizontal, keyboard-navigable tab bar with sub-views (13 old top-level links consolidated). Old routes are preserved; the old "Model portfolio" moved to `#/model`.
- **Shared components:** `app.js` exposes `window.MC` (table, charts, formatting) to `views.js` (Economies, Markets, Calendar, Earnings, Yahoo company panel, overview strip) and `portfolio-ui.mjs` (portfolio manager). `pf-core.mjs` is the single accounting/analytics implementation, shared by browser, API and tests.
- **Routing:** renders are serialised so a slow view can never overwrite the next page.
- **Vendored libraries:** d3 and topojson-client are served locally (`docs/js/vendor`), so there is no third-party CDN.

## Platform upgrade: one connected intelligence layer

```
            SEC filings ─┐            IMF/WB/OECD/BIS panel ─┐          Yahoo (prices, profiles, news) ─┐   RSS (central banks, SEC, BBC, CNBC)
                         ▼                                  ▼                                          ▼                │
 build_data.py: valuation.py ─► quality.py ─► thesis.py     forecast.py (models, backtests,       market.py (prices, quotes)  │
   (methods, scenarios,         (measured      (stance,      vintages, regimes, analogues)        news.py ◄──────────────────┘
    reverse DCF, DDM,            evidence)      invalidation,         │                           (dedupe, entities, themes, impact)
    expected returns)                           research memory)     │                                    │
          │                            │                │            │                                    │
          └────────► docs/companies/*.json, history/{valuation_history,research_memory}.json   docs/forecasts.json   docs/news.json
                                   │                                    │                                    │
          ┌────────────────────────┼────────────────────────────────────┼────────────────────────────────────┤
          ▼                        ▼                                    ▼                                    ▼
   company pages (thesis,   opportunity scanner,               Economies → Forecasts,             News page + sidebars (company,
   quality, expectations)   overview opportunities             Forecast accuracy, overview regime  sector, country, markets), portfolio news
          │                                                             │
          └──────────────► compass/trading (decision engine reads the same theses, valuations, regimes, scenarios, news) ◄── docs/scenarios.json ──► portfolio stress tests
```

Shared identifiers are Yahoo symbols for securities, ISO-3 codes for economies (EUR for the euro area) and sector codes (TECH…REIT). Every output labels its kind: observed data, consensus (IMF), model estimate, assumption or scenario.

### Portfolio (P1)

- **Shared core:** `pf-core.mjs` remains the only accounting and analytics engine. The browser, the API validation and the tests all use it.
- **New transaction types:** `split` (ratio; below 1 is a reverse split), `transfer_out` and `fx` (currency conversion). Migration `0002` is additive: new columns and tables only.
- **Prices:**
  - Delayed quotes come through `/api/quotes`: Yahoo's chart endpoint, at most one request per symbol every 5 minutes (D1 cache).
  - The page refreshes every 5 minutes while it is open.
  - A quote replaces the daily close only when it is newer. A stale quote is labelled. Manual prices (unlisted or delisted securities) are labelled.
  - The 3×/day `market-data` cron is unchanged, so no extra Actions minutes are used.
- **New views:**
  - Risk monitor: limit breaches, correlation clusters, volatility spikes, drawdown and fundamental deterioration.
  - Exposures & attribution: characteristics, market-cap and cyclical/defensive splits, factor betas, risk contribution, contribution to return, scenario stress.
  - Calendar returns: monthly, quarterly and annual returns against the benchmark.
  - Position history charts.

### Research and valuation (P2)

- **Valuation:** `valuation.py` keeps its industry-aware method selection: DCF, normalised DCF, residual income for banks and insurers, FFO for REITs, normalised FCF for commodity producers, revenue multiple. It now adds:
  - market-implied expectations (reverse valuation);
  - an expected return for each scenario;
  - a dividend-discount cross-check;
  - a history of past estimates.
- **Quality:** `quality.py` scores measurable quality from SEC filings.
- **Theses:** `thesis.py` writes a rule-based thesis with measurable invalidation conditions. It also keeps a research memory that records what changed and which prior conditions are now met.

### Forecasting and news (P3)

- `forecast.py` is described in its module docstring. In short:
  - models: naive, mean10, AR(1), SES, ensemble and a CLI bridge; the CLI bridge is reported but never selected;
  - rolling-origin backtests against the naive baseline;
  - empirical 80% intervals with honest coverage;
  - append-only vintages and live accuracy;
  - OECD-CLI growth phases, inflation, policy and credit regimes, and historical analogues.
- `news.py`: Yahoo news plus free RSS feeds (Fed, ECB, BoE, BoC, SEC, BBC, CNBC). It deduplicates syndicated stories, links entities, applies 15 categories and 8 transmission themes, and labels importance and impact. Impact is never a price forecast.
- Both run in the daily `market-data` job, which already holds the shared `update-data` lock. Neither adds a schedule.

### Paper trading (P4)

See `TRADING.md`. In brief:
- the package is `compass/trading/`;
- the broker-adapter interface is implemented by `SimBroker` and `IBKRBroker`; the IBKR adapter is paper-only and refuses live ports and live accounts;
- the risk manager provides limits, a kill switch, a pause, stale-data protection and duplicate-order protection;
- the decision engine reads the shared intelligence files; a hash-chained journal records every cycle;
- separate modules provide evaluation, a point-in-time backtest and a local runner.

### Navigation

- **News** is a new top-level tab.
- **Economies:** adds Forecasts & regimes and Forecast accuracy.
- **Stocks:** adds the Opportunity scanner.
- **Research:** adds Scenarios and Paper trading.
- **Overview:** adds the global regime, early warning, model opportunities and major news.

No navigation item was added without a working view behind it.

## Intelligence research phase (branch `intelligence-research`, built on `platform-upgrade-intelligence`)

| Module | Role | Feeds |
|---|---|---|
| `compass/pit.py` → `docs/research/pit/macro.json` | Point-in-time macro store: ALFRED first releases, FRED market series, ECB. Records publication lags and vintage methods; `PIT.known/last/yoy/change` queries never see unpublished or revised data; `monitor()` reports the yield curve, credit, liquidity and core inflation | `forecast.py` (US regime: HY OAS credit status, curve evidence), `equity_forecast.py` (sector macro sensitivity, US ERP) |
| `compass/equity_forecast.py` → `docs/equity_forecasts.json` | Expected returns for 30 country ETFs, the index ETFs and 11 sectors (French 49 industries). Baseline plus a pre-specified ridge model, walk-forward evaluation (OOS R², rank IC, tercile spread), risk measures (EWMA volatility, CVaR, drawdown), macro sensitivities and sector consensus fundamentals. The model is published only when it passes the out-of-sample test | Markets → Expected returns; theses (sector view); sector fundamentals |
| `pf-core.mjs` FACTORS + `stressTest(…, cov)` + `macroSensitivity` | Inflation (TIP−IEF), credit (HYG−IEF), growth (XLY−XLP) and oil (WTI) factors; 90% scenario bands from the beta covariance; a custom-scenario builder | Portfolio → Exposures & attribution |
| `compass/thesis.py` `context()/enrich()` | Supporting evidence, counterarguments, catalysts (earnings dates, news), risks (scenarios, negative news, weak quality dimensions), a scenario table and a confidence assessment; the research memory flags new risks and counterarguments | company pages, paper-trading decisions |
| `compass/trading/research.py` → `docs/research/strategy_research.json` | Walk-forward strategy selection (choices made on training windows only), passive benchmarks, a square-root impact cost model, the ten-order ceiling in backtests, leave-one-out signal attribution, rejection analysis | Research → Paper trading |

**Schedules:**
- The daily `market-data` job now runs `compass.pit` and `compass.equity_forecast` in its existing slot (no new schedule). It needs `FRED_API_KEY`, which is already a secret.
- The research workflow's new stage `equity` runs the sector model on the Kenneth French history and the strategy walk-forward.

## Complete intelligence platform (branch `complete-intelligence-platform`)

```
 point-in-time store (pit.py: FRED/ALFRED, ECB, StatCan, ONS, BIS) ─┐     macro panel (IMF, OECD, BIS, ETFs) ─┐     SEC XBRL (Company Facts + filing instances)
                                                                     ▼                                         ▼                         │
  macro_intel.py (momentum, surprises, recession, turning points,   forecast.py (forecasts, regimes,        equity_forecast.py         segments.py (business segments, SOTP)
  vulnerability, reaction functions) ──► docs/macro_intel.json      analogues) ──► forecasts.json           (expected returns)          specialist.py (banks, insurers, REITs)
  cross_asset.py (rates, credit, FX, commodities, gold, correlation, regime performance) ──► docs/cross_asset.json                     └─► company files (specialist, segments, sotp)
  transmission.py (macro → factor links: historical where significant, assumptions otherwise; → assets, sectors, companies) ──► docs/transmission.json
  signal_research.py (pre-registered candidates, expanding/rolling walk-forward, BH-FDR, costs, regimes) ──► docs/research/signal_research.json
  thesis.py (+ evidence that would change it, macro sensitivity, fact/estimate/model/interpretation labels) ──► company pages, research memory, paper trading
  pf-core.mjs (+ capSimplex, optimise: min variance / risk parity / max Sharpe, whatIf, regimeResilience, hedgeAnalysis) ──► Portfolio → Optimise & what-if
  Scenario Lab (intel.js) applies transmission links in the browser and hands factor shocks to the portfolio (Exposures, prefilled custom scenario)
```

**Navigation:** Global Macro · Countries · Calendar & Surprises · Cross-Asset · Sectors · Equities · Portfolio · Scenario Lab · Opportunities · News · Validation · Research Memory.
- Drill-down path: a macro observation leads to its country (country intelligence), then to its assets (Cross-Asset, Expected returns), then to sectors (the lab's sector impacts and sector pages), then to companies (thesis, segments, specialist ratios), then to the portfolio (Exposures, prefilled scenario, Optimise & what-if).

**Schedules:**
- The daily `market-data` job adds `macro_intel`, `cross_asset` and `transmission`. Each is non-fatal: a failure is a visible warning and the previous file is kept.
- The research stage `equity` adds `signal_research`.
- `connectivity` is manual.

**Backend:**
- No new D1 migration and no API change.
- Business segments are parsed from the same XBRL instances the geography pipeline already downloads, so no extra SEC requests.

## Autonomous paper portfolio (branch `autonomous-paper-portfolio`)

`compass/autopilot/` runs inside the `market-data` workflow:
- the quotes runs settle orders at the open and value positions intraday;
- the daily run after the close runs the investment cycle.

It writes `docs/autopilot/`: an append-only hash-chained ledger, the journal, the forecast tracker, `latest.json`, `performance.json` and `monitor.json`. It reuses `trading.journal.Journal` and `trading.evaluate.round_trips`.

The methodology is in AUTOPILOT.md; the redundancy map and governance assessment are in PLATFORM_AUDIT.md.

The navigation has 8 sections: Dashboard · Portfolio · Journal · Performance · Global Macro · Research · Scenarios & Risk · Governance.

## Research UX, data integrity and regime history (branch `research-ux-regime-backtest`)

### Tables

Every table inside a view is wrapped by `enhanceTables` (app.js, MutationObserver):
- its own focusable scroll frame (`role=region`): trackpad, Shift + wheel, touch and arrow keys all work;
- edge indicators and a hint when more columns exist;
- a sticky first column on tables with 5 or more columns;
- sticky headings in a capped-height frame on tables with more than 30 rows;
- `min-width: 0` on grid and section containers, so tables never widen the page.

### Company pages

**Layout:**
- **Header:** exchange, quote vs reporting currency, domicile note, price, score, stance, data confidence, last update.
- **Tabs:** Overview · Valuation · Fundamentals · Scores · Market · Exposure · Analysts & market data · Evidence & audit. Shareable `?tab=`.

**Data integrity review** (Overview tab): every anomaly is reconciled, explained or marked unavailable.

**Currency:** provider statements in the reporting currency are converted to the quote currency (`compass/fx.py`, stored Yahoo FX closes) before any ratio with market value (EV, FCF yield, EV/EBITDA, P/S). With no rate, the ratio is unavailable, never mixed. The provider `enterpriseValue` is no longer used.

**Valuation gaps:** `valuation.py` lists every missing input and explains the IFRS/foreign-filer case. The score explanation is rebuilt after the data-state confidence adjustment.

### Regime history

`compass/regime_backtest.py` → `docs/research/regime_backtest/<version>/`. It reconstructs a monthly point-in-time regime per economy and records it permanently. It simulates 8 pre-registered strategy variants and compares them with local and passive benchmarks, reporting:
- Newey-West t-statistics, bootstrap intervals and BH q-values;
- early/late halves, rolling windows and deterioration flags;
- classification accuracy, kept separate from investment performance.

It runs in the research workflow (stages `global` and `equity`). The view is `#/regimes`, with a global comparison at `?view=global`.

### Expected returns

`cross_asset.forward_returns` gives the primary forward-looking estimates, built from yields, spreads, inflation expectations and stated assumptions. Historical baseline and regime-conditioned returns are labelled as research.
