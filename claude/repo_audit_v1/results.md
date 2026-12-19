# repo_audit_v1: data and method source audit (0 trials; ledger stays at 545)

| Tier | ADOPT | REFERENCE | REJECT-DEAD | REJECT-KEY | REJECT-SCOPE | REJECT-SURVIVORS | Total |
|---|---|---|---|---|---|---|---|
| A (26 = 25 repos + HF dataset) | 2 | 6 | 4 | 5 | 2 | 7 | 26 |
| B (27) | 0 | 2 | 5 | 5 | 10 | 5 | 27 |
| C (48) | 0 | 0 | 16 | 9 | 23 | 0 | 48 |

No source received ADOPT-ACTIVE-ONLY. Per-repo verdicts and evidence: `repo_audit.csv`.

**ADOPT**
- dgunning/edgartools: keyless (SEC user agent); filing and acceptance dates; delisted filers remain in EDGAR.
- kact998/Russell3000Components: annual Russell 3000 rosters 2010–2023 (no 2013); tickers only, no license file.

**Small-cap gate (gate 4, dead-name probe: 50 random Form 25 delistings since 2015 plus 9 named): FAIL. No price source reaches 70%.**

| Source | Ends at delisting | Named 9 | Note |
|---|---|---|---|
| defeatbeta (Hugging Face, Yahoo-derived) | 6/59 (10%) | 0/9 | 8 tickers reused by later companies |
| akshare → Sina US | 32/59 (54%); 38/59 (64%) if reused tickers are cut at the gap | 7/9 | Best partial source. Ticker reuse splices different companies' paths; terms unclear |
| Yahoo (yfinance, yahooquery, OpenBB, pandas-datareader, FinanceDataReader) | 404 for delisted symbols | — | Prior probe: 24/120 departed names priced |

Small-cap stock-level claims therefore remain forbidden.

## Zero-trial checks (`zero_trial_checks.json`)

| # | Check | Result |
|---|---|---|
| 1 | Fincept scores vs v4 | N/A: v4 has no Beneish, Piotroski, Zmijewski or distance-to-default implementation (nearest inputs: accruals, leverage). Nothing to compare; v4 untouched |
| 2 | defeatbeta vs v4 cache (100 live names) | 100/100 found. Median close gap 0.0; median missing days 0%. About 10% of names differ in split basis (p90 gap 51%; 56 ratio jumps > 5%). Dead-name coverage 6/59 |
| 3 | ALFRED first release vs stored macro values | unrate and cpi_g3/g12 match (correlation 0.999). **ip_g12 and ip_g3: LOOK-AHEAD (mixed vintages; correlation 0.75 with as-published growth).** credit, curve and gs10 are market series and not revised. sahm is derived from unrate |
| 4 | Coverage proxies (v4 panel, 2010+): null share overall, then small/mid/large tercile | (a) 13F holders: 100% / 100% / 100% / 100% (not built: SEC 13F data sets, about 4 GB). (b) Filings per 12 months: 0%. (c) FINRA short volume: 7.8% / 8.6% / 7.1% / 4.7%. (d) Market cap: 5.5%; float: 100% (not in cache). (e) Analysts (2017-11+): 32.9% / 34% / 32% / 32% |

By sub-industry: 21 SIC2 groups have ≥ 8 names. 5 reach ≥ 70% analyst coverage: SIC 36, 49, 50, 53, 70 (`coverage_by_sic2_2017plus.json`).

## Proposed trial family (not pre-registered or run)

| Hypothesis | Proposed N | Basis |
|---|---|---|
| H1: v4 IC, low vs high analyst-coverage tercile (2017-11+) | 1 | Analyst count from DoltHub; coverage 67% |
| H2: the same, within SIC2 groups 36, 49, 50, 53, 70 | 5 | Groups with ≥ 70% proxy coverage |
| H3: size buckets | 0 | Small-cap gate fails. French portfolios cannot carry stock-level v4 IC. The within-S&P size IC was already reported (v4_additions_v1 Phase 0) |
| **Total** | **N = 6 (ledger 545 → 551 if run)** | Caveat: an S&P 500 "low-coverage" tercile still has many analysts, so expected power is low |
