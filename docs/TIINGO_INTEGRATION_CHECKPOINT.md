# Development checkpoint (2026-12-15): Tiingo (v5) + command centre / IBKR approval desk (v6)

Status: **implemented and tested offline (mocked HTTP); not yet run against the live API.** The development workspace cannot reach api.tiingo.com (network allowlist), so the first live run is step 1 of tomorrow's session.

Nothing is committed or pushed. The changes are uncommitted in the workspace on top of v4 and are delivered as `integration_v5_cumulative.patch` and `integration_v5_incremental_over_v4.patch`.

## Implemented

### Python (`compass/`)
**`providers.py` → `TiingoProvider` (extended, not duplicated):**
- `_get` is one budgeted, cached request path. The key goes in the Authorization header only. 401/403, 404 and 429 are each handled. A 429 pauses requests until the next hour.
- `realtime(symbols)`: 24x5 consolidated top-of-book from `/tiingo/equity/intraday?tickers=…`.
  - One batched request for all symbols, cached for 60 s.
  - Returns reference price, last, bid/ask with sizes, spread (also in bp), mid, open/high/low, previous close, volume and a UTC timestamp.
  - Null bid/ask stay null; nothing is invented.
  - `fields_returned` lists the payload keys, to confirm field names on the first live call.
- `intraday(symbol, start, freq)`: historical intraday bars from the consolidated feed, with IEX (`/iex/{t}/prices`) as the labelled fallback.
- `daily()`: unchanged contract for the paper-portfolio cross-check, now with OHLCV.
- `corporate_actions()`: splits and dividends from the EOD series.
- `symbol()`: BRK.B → brk-b. Non-US Yahoo suffixes, indices, futures and FX map to "unavailable", because Tiingo covers US listings only.
- `norm_ts()`: normalises timestamps to ISO UTC.

**`tiingo_budget.py`:** hourly, daily, unique-symbol-per-month and bandwidth caps, refused before sending, plus a response cache.
- Default soft caps: 45/h, 900/day, 450 symbols, 900 MB.
- The state directory sits outside the repository (`TIINGO_STATE_DIR`, default `~/.cache/macro-compass/tiingo`), so no Tiingo data is committed.

**`tiingo.py`:** console checks — `python -m compass.tiingo test | quote | intraday | history | actions | usage | smoke`.

### Owner API (`functions/api/[[route]].js`, behind Cloudflare Access)
- `/api/quotes` returns real-time Tiingo quotes for US listings when the Cloudflare secret `TIINGO_API_KEY` is set.
  - One batched request, 60 s cache in the D1 `quote_cache`.
  - Budget counters live in D1: `migrations/0003_api_usage.sql`.
  - Non-US listings, over-budget requests and errors fall back to delayed Yahoo with a `fallback_reason`.
  - Every quote carries `data_type`: real-time, delayed, stale or unavailable.
- `/api/tiingo/usage` reports the website's counters.

### Website
- **Portfolio holdings:** each price is labelled real-time (with bid/ask) or delayed, and the footer counts both kinds.
- **Company page:** a "Latest quote" panel shows bid × size, ask × size, spread in bp, volume, timestamp and source.
- **Market dashboard:** an on-demand "Load latest quotes" button for the benchmark and sector ETFs; on demand, so page views do not spend the budget.
- **Unchanged:** public files (`market/quotes.json`, charts, returns) keep delayed Yahoo / end-of-day data. Tiingo values are never written there (licence: personal use, no redistribution).

## Files
- **Modified:** `compass/providers.py`, `functions/api/[[route]].js`, `docs/js/portfolio-ui.mjs`, `docs/js/invest.js`, `docs/js/views.js`, `tests/test_frontend.py` (one label), `.gitignore`.
- **New:** `compass/tiingo_budget.py`, `compass/tiingo.py`, `migrations/0003_api_usage.sql`, `tests/test_tiingo.py`, `tests/js/tiingo.test.mjs`, this file.

## Tests
- **Python, `tests/test_tiingo.py` (6 tests, pass):**
  - batching and parsing;
  - bid/ask/sizes/spread;
  - timestamp normalisation;
  - cache deduplication and TTL expiry;
  - hourly cap, 429 pause and symbol cap;
  - 401 handling and missing key;
  - symbol mapping;
  - EOD, corporate actions and intraday with IEX fallback;
  - the existing `crosscheck.fetch` path.
- **JavaScript, `tests/js/tiingo.test.mjs` (3 tests, pass):** batched real-time request, labels, 60 s cache, usage counters, cap / 429 / empty-response fallbacks, no request without a key.
- **Regression:** full Python suite 434 passed (including Playwright frontend tests); JavaScript 51 passed.
- **Not yet run live:** authentication, AAPL / other equities / ETFs real-time, historical and intraday entitlement on the Starter plan, actual field names.

## Environment variables
| Where | Name | How |
|---|---|---|
| Local (PowerShell, persistent for your user) | `TIINGO_API_KEY` | `setx TIINGO_API_KEY "<key>"`, then open a new terminal. Never put it in a file in the repository; `.env` and `.dev.vars` are git-ignored. |
| GitHub Actions | `TIINGO_API_KEY` | Already a repository secret (paper-portfolio EOD cross-check). |
| Cloudflare Pages (website) | `TIINGO_API_KEY` | Secret: `npx wrangler pages secret put TIINGO_API_KEY --project-name <pages project>` |
| Optional caps | `TIINGO_MAX_HOUR`, `TIINGO_MAX_DAY`, `TIINGO_MAX_SYMBOLS`, `TIINGO_MAX_BYTES`, `TIINGO_STATE_DIR` | Defaults: Python 45/900/450/900 MB; website 30/400/400/300 MB. |

The website and the workflows count separately but share the plan's 50/hour and 1,000/day. Keep the website's hourly cap low: the paper workflow uses about 29 ETF and 21 company checks around 21:40 UTC on weekdays.

## Deployment (after your approval only)
1. Apply the patch in a worktree (same steps as `APPLY_WINDOWS_v4.md`).
2. Set the Cloudflare secret.
3. Merge.
4. The deploy workflow applies migration 0003 (`wrangler d1 migrations apply`) and deploys the functions.

## Known limitations
- Field names for `/tiingo/equity/intraday` come from your AAPL test description and Tiingo's documentation; the parser accepts several variants. Confirm with `fields_returned` on the first live call.
- Starter-plan entitlement for consolidated historical intraday bars is unverified; IEX bars are the fallback.
- The 500 unique symbols per month are counted by Tiingo per key across all callers.
- **Streaming (WebSocket):** not implemented. Plan permissions and limits for `wss://api.tiingo.com` are not documented for Starter in what was checked; implement only after confirming them (brief §2D).
- Non-US listings (TSX, Europe, Asia) stay on delayed Yahoo: Tiingo's equity feeds are US-only.

## Next steps (tomorrow)
1. In PowerShell with the key set, from the patched worktree: `python -m compass.tiingo smoke`. It makes about 8 requests and should show auth ok, AAPL/SPY/MSFT/QQQ real-time with bid/ask, SHOP.TO unavailable, EOD and intraday bar counts, and a cache hit.
2. If any field is null that the AAPL test showed, adjust `normalise_quote` (Python) and `parseTiingo` (JS) to the names in `fields_returned`. Then run `python -m pytest tests/test_tiingo.py` and `node --test tests/js/tiingo.test.mjs`.
3. Run `python -m compass.tiingo intraday AAPL`. If it returns 0 bars, the plan lacks consolidated history, and the IEX fallback should be used.
4. Set the Cloudflare secret, and after approval deploy. Then check the Portfolio holdings, a company page's Latest quote and Markets → Load latest quotes; `/api/tiingo/usage` shows the counters.
5. Optional: WebSocket streaming once plan limits are confirmed.


---

# v6: information → decision → IBKR paper approval

Status: implemented and tested with fakes. **The SimBroker stands in for IBKR** and uses the same `Broker` interface as `compass/trading/ibkr.py`. Not yet verified against a live IB Gateway (paper), the live SEC EDGAR feed or the deployed site.

## Implemented

### `compass/intel_pipeline.py`
**Collectors:**
- SEC EDGAR current filings (Atom): 8-K, 10-Q, 10-K, 6-K, 20-F, 4 and SC 13D, matched to the security master by CIK. Needs `SEC_USER_AGENT`.
- `docs/news.json`: Yahoo plus central-bank, agency and media RSS, from `compass.news`.
- `docs/calendar.json`: released economic actuals.

**Processing:**
- **Novelty:** only unseen items are processed. Seen ids and event keys are kept in a state file outside the repository.
- **Event grouping:** entities + type, within 72 hours.
- **Corroboration:** the number of independent publishers.
- **Evidence class:** confirmed fact (filing / official), reported, speculation, or commentary.
- **Materiality:**
  - levels are critical, high, moderate and low, scored from source tier, event type, corroboration, exposure (held / top-ranked / universe) and the price move in standard deviations;
  - commentary is always low; speculation is at most moderate;
  - critical needs a held or top-ranked name, or a macro event naming an economy.
- **Thesis review:** high or critical events on held or top-ranked names compare the re-priced value, rank and score with the last recorded thesis, and append the change to `thesis_history.jsonl`.
- **No automatic effect:** news never changes a valuation or creates a trade by itself.

**Output:** `docs/research/intelligence.json`, public, with no holdings. The daily market workflow writes it.

**Licensing:** Bloomberg, the FT and The Economist offer no licensed free API, so they are not scraped. A licensed feed can be added as a collector that returns `Item`s.

### `compass/trading/desk.py` (approval desk; reuses `IBKRBroker`, `RiskManager` and `Journal`)
**Account sync:** reads the actual IBKR paper account — cash, net liquidation, buying power and available funds (added to `ibkr.py`), positions with prices, open orders and fills. IBKR is authoritative; the desk keeps no position book.

**Proposals:** the company ranking target is applied to the ACTUAL positions.
- Each proposal carries action, quantity, limit price, weights, rationale, valuation and events as evidence, risks, risk checks, confidence and uncertainty.
- Proposals expire after 2 hours; older open proposals are superseded.
- When nothing should change, the recorded outcome is NO ACTION.

**Approval:** every order needs an approve record, from the CLI or the website. Proposals that failed risk checks cannot be approved.

**Submission re-validates everything:**
- the kill switch and pause;
- expiry;
- a duplicate check against the journal and the broker's open orders;
- price drift of no more than 2%;
- buying power;
- the daily ceiling of 10 orders.

Broker errors are recorded, never retried blindly.

**Monitor:** fills are recorded, unfilled or cancelled orders are noted, and each filled proposal is reconciled against the IBKR position.

**Loop (every 10 minutes):**
- intelligence check, then account sync;
- proposals only on the first cycle of the day, on a new critical or high event affecting a held or top-ranked name, or on Monday as the weekly strategic review;
- collecting website approvals, submitting, monitoring and publishing the state to the website.

A failed cycle is recorded and the loop continues.

**Scheduler choice:** the 10-minute loop runs on your PC next to IB Gateway. The Pages project has no Cron Trigger, Pages Functions cannot be scheduled, and IBKR must be reached from your machine. The GitHub daily and weekly workflows keep the heavy models.

### Owner API and D1 (`functions/api/[[route]].js`, `functions/_middleware.js`, `migrations/0004_desk.sql`)
- `POST /api/desk/state` and `GET /api/desk/decisions`: desk agent only. Both require a Cloudflare Access service token whose client id equals `DESK_SERVICE_CLIENT_ID`, plus the bearer `DESK_TOKEN`.
- `GET /api/desk/state`: owner only.
- `POST /api/desk/proposals/:id/decision`: owner only.
  - Refused for unknown or expired proposals and for any that failed risk checks.
  - One decision per proposal.
  - The decision is queued until the agent collects it.

### Website: Dashboard › Command centre (`docs/js/invest.js`)
Shows, in order:
1. what changed, with materiality, sources, affected names and the next step;
2. the IBKR account (net liquidation, cash, buying power, positions, sync time);
3. recommendations with Approve / Reject;
4. orders and fills;
5. thesis reviews;
6. system health.

With no agent connected, it says so; nothing is simulated.

## Tests (all pass)
- **Python, `tests/test_desk.py` (5 tests):** approval required; 3 approved → 3 orders → fills → 3 reconciled, 1 rejected; no duplicates; kill switch, price drift, expiry, risk-check block; NO ACTION; event de-duplication, corroboration, commentary and speculation caps; EDGAR Atom parsing; unchanged information not re-processed.
- **JavaScript, `tests/js/desk.test.mjs`:** agent credentials enforced (owner and other service tokens refused); approval rules; single collection.
- **Frontend:** the command centre renders "No desk agent connected" with no Approve buttons.
- **Full suite:** Python 439 passed; JavaScript 52 passed.

## Configuration (new)
| Where | Name | Purpose |
|---|---|---|
| Your PC (desk agent) | `MC_SITE_URL` | `https://macro-compass.pages.dev` |
| Your PC | `DESK_TOKEN` | long random string; the same value as the Cloudflare secret |
| Your PC | `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET` | Cloudflare Access service token for the agent |
| Your PC | `SEC_USER_AGENT` | `"Eric <email>"`: SEC requires it |
| Your PC | `ib_async` | `pip install ib_async`; IB Gateway logged into the PAPER account, API port 4002 |
| Cloudflare Pages | `DESK_TOKEN` (secret), `DESK_SERVICE_CLIENT_ID` (variable) | agent authentication |
| Cloudflare Access | service token | include it in the Access policy for the site (Service Auth) |
| GitHub | `vars.SEC_USER_AGENT` | already listed for v2; enables EDGAR in the daily workflow |

## Run tomorrow (after the Tiingo smoke test)
1. Run `python -m compass.trading.desk sync --broker ibkr --port 4002`. Expect the account with a masked DU id, cash, buying power and positions; anything not a paper account is refused.
2. Run `python -m compass.trading.desk propose --broker ibkr`. Read the proposals or NO ACTION.
3. Approve one small proposal: `python -m compass.trading.desk approve <id> --broker ibkr`.
4. Then `submit --broker ibkr`, followed by `monitor --broker ibkr`; the fill should be confirmed and reconciled.
5. Run `python -m compass.intel_pipeline --state paper/intel`, with `SEC_USER_AGENT` set, for the live EDGAR check.
6. After your approval, deploy: set the Cloudflare secrets, then the D1 migrations 0003 and 0004 apply on deploy. Then run `python -m compass.trading.desk loop --broker ibkr` and use Dashboard › Command centre.

## Known gaps
- **Live checks outstanding:** the IBKR adapter's account, positions, orders and fills against a live Gateway (only unit-tested before); live EDGAR; deploy.
- **Quotes:** the desk uses IBKR quotes (`reqMktData`) for execution checks. Without IBKR market-data permissions, paper accounts may return delayed or no prices; a proposal is then refused with "no current price". There is no Tiingo fallback for the desk yet.
- **Coverage limits:** proposals cover the ranked US company universe; ETFs and the strategic sleeve are not yet in the desk target. SEDAR+ and other national filing systems have no free API, so they are not integrated.
- **Decision journal and evaluation:** proposals, approvals, orders and fills are journalled and `compass.decision_learning` scores theses. Recommendation accuracy, turnover and false positives at desk level are not yet reported.
