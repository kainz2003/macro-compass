# Industry candidate forward tests (research only)

Two independent candidates, frozen on 2026-12-18 with data through 2026-11-30:

| Folder | Signal | Universe |
|---|---|---|
| `bank-fragility-v1` | FDIC Call Report SELL_FRAGILITY composite (funding, credit, capital) | S&P 500 commercial banks and thrifts |
| `biopharma-goodwill-v1` | goodwill / total assets, low = BUY | S&P 500 SIC 2834/2835/2836 |

They are kept apart from frozen v3/v4. `claude/forward_test/` and its monthly scheduled task are not touched: `candidate.record` scans every folder in `claude/forward_test/` that has a `spec.json`, so these candidates live here with their own module and their own scheduled task. The candidates are not combined with each other or with v4, and nothing here feeds production ranking, weights, risk limits or orders.

## Files
- `spec.json`: exact definitions, universe, point-in-time rules, construction, costs, missing/stale data rules and the pre-registered evaluation. **Never edited.** A changed definition is a new version (`-v2`) with a new freeze date.
- `baseline.json`: historical results. **In-sample**: everything in it was examined before the freeze, so none of it is out-of-sample evidence.
- `snapshot_2026-11_in_sample.json`: the lists at the freeze, for reference only. Tracking ignores this file.
- `picks_YYYY-MM.json`: one per month end from 2026-12-31. Each holds BUY/SELL (top/bottom third), all scores, the inputs behind them, coverage gaps, and when the list was recorded. Never overwritten. A list recorded more than 40 days after its date is flagged `recorded_late`.
- `tracking_latest.json`: realised 1/3/6-month BUY, SELL and industry returns per list. It also holds overlapping-cohort L/S, the same construction applied to v4 inside the same universe, and a monthly regression of the candidate's rank on v4's. Statistics appear only after 24 forward lists.

## Monthly refresh (repository root, branch `claude/busy-newton-csafgw`)
Data steps, the same as the v4 refresh:
```bash
pip install -q lightgbm pyarrow yfinance
```
```bash
PYTHONPATH=. python -m compass.hist membership && PYTHONPATH=. python -m compass.hist ciks && PYTHONPATH=. python -m compass.hist sec
```
```bash
PYTHONPATH=. python -m compass.hist jbfetch
```
Then:
```bash
PYTHONPATH=. python -m compass.hist.fwd_industry record
```
```bash
PYTHONPATH=. python -m compass.hist.fwd_industry track
```
Commit only `claude/forward_test_industry/`.

## Judging (fixed in advance; see `spec.json`)
After at least 24 forward lists, a candidate passes only if all three hold:
- the 6-month net L/S has a Newey-West t of at least 2;
- its coefficient given v4 has a t of at least 2;
- the SELL third underperforms the industry.

Anything less means it is not validated. A pass makes the candidate eligible for a separate review; it is never promoted automatically. The signal is not to be re-tuned on forward results.
