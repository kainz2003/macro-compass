# Macro Compass architecture (Phase 7)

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
| Accounting | average cost (adjusted cost base); fees in cost; splits from price data; FX via XXXUSD daily rates; minor units (GBp, ZAc, ILA) handled |

## Data contracts (new)

- `docs/economies.json`: 30 economies.
- `docs/market/{quotes,dashboard,news,meta}.json`, `docs/market/prices/*.json`, `docs/market/profiles/*.json`.
- `docs/calendar.json`.
- `/api/*` (see the header of `functions/api/[[route]].js`).

Existing contracts (`data.json`, `events.json`, `history/*`) are unchanged.

## Frontend

- **Sections:** Overview, Economies, Markets, Calendar, Sectors, Stocks, Portfolio, Research. This is a horizontal, keyboard-navigable tab bar with sub-views (13 old top-level links consolidated). Old routes are preserved; the old "Model portfolio" moved to `#/model`.
- **Shared components:** `app.js` exposes `window.MC` (table, charts, formatting) to `views.js` (Economies, Markets, Calendar, Earnings, Yahoo company panel, overview strip) and `portfolio-ui.mjs` (portfolio manager). `pf-core.mjs` is the single accounting/analytics implementation, shared by browser, API and tests.
- **Routing:** renders are serialised so a slow view can never overwrite the next page.
- **Vendored libraries:** d3 and topojson-client are served locally (`docs/js/vendor`), so there is no third-party CDN.
