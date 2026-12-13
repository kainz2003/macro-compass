# Paper portfolio: scheduled operation

Simulated only. There is no broker connection anywhere in the code.

## Where data lives

| Data | Location | Public? |
|---|---|---|
| Code, workflows, docs | this repository | yes (public GitHub) |
| Historical replay fixture: latest, performance, monitor, last 30 journal entries | `docs/autopilot/replay/` | yes; labelled backtest |
| Live ledger, holdings, cash, decisions, convictions, journal, history, state, run audit, health | PRIVATE repository `vars.PAPER_STATE_REPO`, folder `autopilot/` | no |
| Dashboard copies (latest, performance, monitor, health, journal) | copied at deploy into the Cloudflare Pages upload; never committed | only behind Cloudflare Access |
| Workflow logs and alert issues | this repository | yes, so they carry status and counts only |

Setup, all free:
1. Create a private repository, for example `macro-compass-paper-state`, with one empty commit.
2. Create a fine-grained personal access token with Contents read/write on that repository only.
3. Add it as secret `PAPER_STATE_TOKEN`.
4. Add the variable `PAPER_STATE_REPO` = `owner/macro-compass-paper-state`.

Without both, the paper workflow fails closed and writes nothing public.

## Schedule (`.github/workflows/paper-portfolio.yml`)
- Main run: weekdays 21:40 UTC. That is 16:40 New York in winter (EST) and 17:40 in summer (EDT), so always after the 16:00 close.
- Recovery runs: 01:10 UTC and 12:20 UTC. A run acts only when the cycle for the last completed session is not yet recorded.
- **NYSE calendar** (`compass/autopilot/sessions.py`):
  - holidays with weekend observance, Good Friday and Juneteenth;
  - one-off closures (listed);
  - 13:00 early closes, with the close time converted through `America/New_York`, so daylight-saving changes are handled.
- On a holiday the schedule still fires, finds the last session already done, and settles nothing new.
- GitHub runs cron schedules **only from the default branch**. Nothing is scheduled until this is merged to `main`.
- Concurrency group `paper-portfolio` (no parallel runs). Each market date is decided once, recorded in the ledger.
- **Watchdog:** the market-data daily run reads the paper workflow's run history from the GitHub API, which holds no private data. It reports an error when no successful run exists after the last completed session.

## Each run (`python -m compass.autopilot scheduled --out private/autopilot --require-private`)
1. Quarantine a ledger line cut off by an interrupted write.
2. **Primary freshness:** the latest Yahoo bar must be the last completed NYSE session, otherwise trading halts.
3. **Second source (Tiingo):** see the provider section below.
4. **Daily cycle:**
   - Decides at the close of session D, using only bars final at that time.
   - Orders fill at the next session's open, with spread, slippage, square-root impact and commission.
   - Open orders and completed dates are read from the ledger, so an interrupted cycle is recovered and never decided twice.
   - A state/ledger mismatch rebuilds the state from the ledger and halts that cycle.
   - An order whose first executable open is more than 3 sessions after its decision expires.
5. **Reconciliation:** the ledger hash chain is verified, and the ledger replay must equal the cached cash and positions.
6. **Audit:** a hash-chained record goes to `runs.jsonl`, holding the trigger, run id, times, per-symbol data quality, orders, fills, accounting and errors. Sessions with no cycle are recorded once as `missed`; they are never back-filled, because deciding a past day with later prices known would use hindsight.
7. **Automatic pause:** after 3 consecutive failed or halted scheduled runs, trading pauses and open orders are cancelled.
8. **Health:** `health.json` holds the alerts and the count of consecutive NYSE sessions completed on schedule and reconciled. It lists the last 20 such sessions as evidence.

## Second price source: Tiingo
- **Terms** (api.tiingo.com/documentation): free-account data are "for internal and personal use only. You may not redistribute the data in any form."
  - Permitted: transient comparison for this personal research project.
  - Not permitted without a separate licence: storing Tiingo prices in a public repository, showing them to other people, commercial use.
  - The terms do not address keeping raw values in private storage. So raw values are not kept, and only verdicts and relative differences are recorded.
- **Limits** (pricing page, Dec 2026): 1,000 requests/day, 50/hour, 1 GB/month.
  - About 31 requests per main run.
  - Recovery runs skip the check once the day is done.
- **Checks:** `python -m compass.autopilot tiingo-check` makes one authenticated request and prints the HTTP status only. The key is sent in a header and never printed.
- **Thresholds:**
  - 0.5% difference is a warning; above 2% the symbol fails.
  - Tiingo unavailable, or a held or policy symbol failed, stale or missing, means no new orders.
  - Any other failed symbol is blocked.
  - A stored split is applied only when Tiingo's split factor confirms it.
- **Independence:** both feeds derive from the consolidated US tape.
- **If Tiingo's terms ever rule this out:** the $0 fallback is a second Yahoo-independent source such as Stooq (terms to be checked first). Disabling the check is not an option: without a second source the cycle fails closed.

## Controls
- **Kill switch:** repository variable `AUTOPILOT_KILL_SWITCH=true`. Open orders are cancelled and valuation continues.
- **Config pause:** `{"paused": true}` in `autopilot.json`.
- **Resume after an automatic pause:** `python -m compass.autopilot resume --reason "..." --out private/autopilot`. The reason is recorded in the ledger.
- **Alerts:** a failed run fails the workflow (GitHub e-mails you) and opens or updates the issue labelled `paper-portfolio-alert`, with counts only.

## Twenty-day evidence
- Evidence can only come from real scheduled runs on `main`. The test suite's clock-driven runs check the counting logic; they are not evidence.
- `health.json` → `evidence` lists, per session:
  - run id and timestamps;
  - data-quality verdicts;
  - orders and fills;
  - accounting check;
  - status.
- The workflow run history on GitHub is the independent record that the runs were scheduled.
