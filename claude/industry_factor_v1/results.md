# industry_factor_v1: **DATA-BLOCKED in all 5 industries** (Phase 0 price coverage)

**Summary**
1. Every industry fails the price-coverage gate before any factor is computed. No factors were pre-registered or run, so no trials were added.
2. Ledger: you asked to start at 539, but altdata_v1 has already taken it to **545**. It stays at 545 (not reset).
3. Universe: SEC EDGAR CIKs by SIC, filtered to companies with periodic filings in 2010–2024. Sample: 60 random names per industry.
4. Without keys or registration, only Yahoo's endpoint serves prices, and it covers live tickers only. Between 13% and 43% of active names have any price.
5. Names that stopped filing make up 50–80% of each universe. Only 0–7% of them have a terminal price. Free DLRET (delist-detection) covers mostly large and mid caps.
6. Any factor test would therefore be survivorship-biased: delisted names would be missing, which breaks the "delisted included" rule. Nothing was run.
7. The cross-industry source audit found no keyless repo with historical prices for delisted small caps. Industry factor inputs (FDIC, USGS, BDI, RRC) are irrelevant until prices exist.
8. The cutoff is the same as smallcap_v1: at least 90% priced and at least 90% with a terminal return.
9. To unblock: CRSP (excluded by this task), or a free key for Tiingo or WIKI (excluded: registration). Both are outside the task's rules.
10. Files: `claude/industry_factor_v1/phase0_coverage.json`; `MANIFEST.csv`. Per-industry samples are in `HIST_DIR/ext/ind_cov/sample_*.csv`.

| Industry | CIKs by SIC | Active filers sampled | Priced at mid-window | No longer filing | Dead with price (n) | Verdict |
|---|---|---|---|---|---|---|
| Clinical-stage biotech (SIC 2834/2836/8731) | 2604 | 60 | **43%** | 50% | **7%** (30) | DATA-BLOCKED |
| Junior mining (SIC 1000/1040/1090) | 1223 | 60 | **25%** | 72% | **7%** (43) | DATA-BLOCKED |
| Community/regional banks (SIC 6021/6022/6035/6036) | 3477 | 60 | **33%** | 63% | **0%** (38) | DATA-BLOCKED |
| Shipping (SIC 4412/4400) | 256 | 60 | **43%** | 52% | **3%** (31) | DATA-BLOCKED |
| Small E&P/royalty (SIC 1311/1381) | 1668 | 60 | **13%** | 80% | **0%** (48) | DATA-BLOCKED |

| Gate | Required | Best industry | Result |
|---|---|---|---|
| Names priced | ≥ 90% | 43% (biotech, shipping) | FAIL |
| Delisted with a terminal return | ≥ 90% | 7% (mining) | FAIL |
