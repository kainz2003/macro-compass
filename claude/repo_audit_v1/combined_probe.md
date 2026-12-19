# Combined dead-stock probe (0 trials; ledger stays 545)

Rule: a dead stock counts as covered if ANY source has its price path ending within ±10 days of the last trade date (same company, where the source shows identity).

| Source | Covered of 59 |
|---|---|
| akshare Sina | 32 |
| quotelinks.com (owner's site, 2021+) | 21 |
| WIKI Prices (Kaggle copy, to Mar 2018) | 16 |
| FINSABER (S&P only) | 12 |
| stockanalysis.com | 8 |
| defeatbeta | 6 |
| **Any source** | **49 (83%)** |

By year of delisting: up to 2017 16/18 (89%); 2018-20 8/14 (57%); 2021+ 25/27 (93%).

Uncovered: MIC XPRO SD CBL CRC IGT EGN CBI UTX ZAYO. Several are identity cases (UTX renamed to RTX; XPRO merged and still trades; SD, CBL and CRC relisted after bankruptcy). They are NOT reclassified here: changing the probe after seeing results is not allowed.

Small-cap gate (needs >=90%): still FAILS at 83%. The weak spot is 2018-2020 deaths (after WIKI ends, before quotelinks begins).
This probe is a 59-name screen; the gate itself must be measured on all Russell 3000 departures.
Per-name detail: probe_combined.csv. Raw prices stay in the local cache, not in git.
