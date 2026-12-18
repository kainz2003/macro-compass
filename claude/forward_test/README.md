# Frozen forward tests (research only)

Each folder (`research-v3`, `research-v4`) holds:
- `spec.json`: the rules, ML features and parameters, and the freeze date;
- `gbm.txt`: the frozen model;
- `picks_YYYY-MM.json`: one per month end after the freeze, with BUY (top quintile), SELL (bottom quintile), scores
  and, for v4, expected-return bands and drivers.

**Never edit** a spec, a model or an existing picks file. A changed model is a new version with a new freeze date.
There is no production use, paper trading or orders without separate formal approval.

## Monthly refresh (run in the repository root on branch `claude/busy-newton-csafgw`)
```bash
pip install -q lightgbm pyarrow yfinance
```
```bash
python -m compass.hist membership && python -m compass.hist ciks && python -m compass.hist sec
```
The `sec` step takes about 40 minutes in a fresh container.
```bash
python -m compass.hist jbfetch
```
```bash
python -m compass.hist forward record
```
```bash
python -m compass.hist forward track > claude/forward_test/tracking_latest.json
```
Then commit only `claude/forward_test/` and push to `claude/busy-newton-csafgw`.

Judge a version only after at least 24 monthly lists, on:
- BUY − SELL;
- BUY vs S&P 500 TR, after costs;
- drawdown.
