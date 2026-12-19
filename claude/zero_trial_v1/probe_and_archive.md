# Dead-name probe (Tiingo, EODHD) and prospective archive (0 trials)

## Probe (59 names): not run on either source; access blocked

| Source | Status | Why |
|---|---|---|
| Tiingo free tier | BLOCKED | The only key here is production's. Its free-tier cap of 500 unique symbols a month is shared with production; research has already used 27 symbols this month (`tiingo_budget/usage.json`). 59 more could break the production forward test, so it was not used. A separate free key in a separate environment is needed (previously declined) |
| EODHD sandbox | BLOCKED | The keyless `demo` token serves only demo tickers: AAPL returns 200, TWTR and the delisted list return 403. The sandbox key needs registration |

Terms (from public pages, `data_options.csv`): Tiingo Starter is personal/internal use only. EODHD free plans are personal use; academic terms were not fetched.

## Prospective archive (`compass/hist/archive.py`; test in `tests/test_hist_archive.py`)

| Item | Design |
|---|---|
| Universe | Nasdaq Trader symbol directories, daily: 7,391 exchange-listed common/other non-ETF, non-test issues, micro caps included (OTC not covered) |
| Prices | Yahoo chart range=5d per symbol: OHLC and volume. Pilot: 184/200 OK (failures are mostly units, warrants and preferreds), 21.8 s per 200 symbols, about 13 minutes for the full list |
| Shares | SEC XBRL frames `dei:EntityCommonStockSharesOutstanding`, current and prior quarter: 4,843 filers |
| Delistings | EDGAR daily form index filtered to 25, 25-NSE, 15-12B, 15-12G, 15-15D: 10–15 events a day |
| Immutability | Write-once `.gz` files, mode 0444, `open(...,'xb')`. A UTC timestamp is in each filename. MANIFEST.jsonl records sha256, bytes, rows and URL |
| Storage | About 2.1 MB per trading day (prices 1.7 MB, symbols 0.22 MB, shares 0.15 MB) ≈ **45 MB/month, ≈ 0.55 GB/year** |
| Cost | $0, all keyless. Cheapest reliable stack: Nasdaq Trader + Yahoo + SEC |
| Evidence rule | Nothing enters a test until ≥ 12 months are archived, then only via a new pre-registration |
| Status | Built and pilot-pulled once (2026-12-19). **No scheduled task created**: daily running needs your approval, and it should avoid the 21:40, 01:10 and 12:20 UTC production windows |
