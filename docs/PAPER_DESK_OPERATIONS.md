# Macro Compass paper desk

The desk consumes the same validated `docs/data.json` production output as the site. `compass.selection` is an adapter: it copies company score/rank and factor components, company valuation scenarios/expected returns and thesis records, and the Macro Compass allocation portfolio. It does not create an independent stock score. `build_data.py` regenerates `docs/research/company_ranking.json` after each successful build; run `python -m compass.selection --docs docs` to rebuild it from the last published production data.

## Coverage and data limits

The current derived artifact covers **1,000 stock ticker symbols across 1,013 security-listing records**, **27 strategic ETF instruments**, **166 scored companies**, **116 company valuation outputs**, and **132 names with a usable 21-session average-dollar-volume estimate**. The extra listing records preserve multiple venues and aliases; the investment coverage count is the distinct ticker count. Every stock coverage row preserves its source and whether the name is scored; no score is synthesized for a coverage-only security. The Macro Compass allocation output currently selects 11 ETFs. The other configured ETFs remain supported as actual IBKR holdings and contribute to account, cash, sector and risk reporting. Missing scores, valuations, liquidity, or execution quotes block buys.

The stock sleeve uses the existing production score and the shared conviction/capped-portfolio builder (top ten, with the configured 20% active budget). The strategic sleeve uses the existing macro allocation and its risk-appetite multiplier. Unranked holdings remain at their actual broker weight pending an explicit review. Company and ETF targets are checked against the whole broker account, including cash, buying power, existing orders, gross exposure, position and sector caps, currency exposure, liquidity, quote age, transaction costs, valuation expected return and the daily order cap. If no change survives the gates, the desk records **NO ACTION**.

## Run and approve

Install the optional `ib_async` client and log IB Gateway into the **paper** account on port 4002 (TWS paper: 7497). Check the account with `python -m compass.trading.desk sync --broker ibkr --port 4002`; generate review proposals with `python -m compass.trading.desk propose --broker ibkr`. Start the ten-minute loop with `python -m compass.trading.desk loop --broker ibkr --port 4002 --every 600`.

The desk only sends a proposal after an owner approve record from the CLI or the Access-protected Command centre. The page records that decision; the local agent then rechecks paper account identity, quote age and drift, buying power, risk limits, expiry, duplicates, the kill switch, and daily limits before submission. Rejecting, waiting, or missing a quote does not submit an order. Do not enable a live account or live port; the IBKR adapter rejects them.

The Command centre at `#/desk` shows the last agent report, IBKR balances/positions/orders/fills, risk summaries, proposals, health and shadow-learning diagnostics. It does not simulate a disconnected account. The 10-minute loop must be running on the machine that can reach IB Gateway.

## Auditable learning

`paper/desk/learning.jsonl` stores each proposal's original thesis, production rank/score, valuation expected return, macro regime, owner decision/reason, daily broker marks, fills and matured outcome. After 21 days it records expected-versus-realized and opportunity returns, rejected recommendations that rose, approved losing recommendations, ranking correlation, directional accuracy, portfolio NAV Sharpe and macro-regime attribution. This report is **shadow-only**: it cannot change production scores, target weights, risk limits or order decisions. Sample size and out-of-sample validation are required before any separate model release.

## Live connection prerequisites

- **IBKR:** paper credentials, `ib_async`, running Gateway/TWS with the API enabled. The live socket was not reachable during this implementation session.
- **Tiingo:** `TIINGO_API_KEY`; its private values stay in the owner-only path/cache. No key was present for live authentication or quote verification.
- **SEC EDGAR:** `SEC_USER_AGENT` in `name email` form. It was not present for a live EDGAR request.
- **Owner website:** Cloudflare Access, `DESK_TOKEN`, `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET`; Pages secrets/D1 migrations 0003 and 0004 are not verified or deployed here.

Simulation tests validate desk logic only; they are not evidence that any external service is connected.
