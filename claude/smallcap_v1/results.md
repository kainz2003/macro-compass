# smallcap_v1: survivorship-aware small-cap panel. **DATA-BLOCKED** at Phase 0

Research only. v4 is not altered. No trials were run: Phase 0 consumes none, and Phase 2 was never pre-registered because the gate failed. The ledger stays at **539**. Sources were retrieved 2026-12-18.

## Coverage gate

| Check | Required | Measured | Result |
|---|---|---|---|
| (a) Month-end members with a usable price (free, reachable sources) | ≥ 90% | **58%** (301/520 sampled; 28% in 2010 rising to 78% in 2023) | **FAIL** |
| (b) Departed names with a terminal price or DLRET | ≥ 90% | Yahoo after exit **24/120 (20%)**; delist-detection DLRET covers **466/3930 (12%)** of Russell 3000 departures | **FAIL** |
| (c) Manual audit of 50 delistings | error ≤ 5% | Not run: stopped at the first failed gate. delist-detection's own random-audit upper 95% error bound is 9.0% | — |
| (d) Ticker reuse and CIK mapping | — | Not measured. A Yahoo hit on a reused ticker would be a false positive, so (a) is an upper bound | — |

### (a) by Russell 3000 reconstitution date

The universe proxy is kact998's Russell 3000 lists (a small-cap superset). The price source is Yahoo's chart endpoint, which serves live tickers only.

| List | Members | Priced at list date (±10 days) |
|---|---|---|
| 2010-06 | 2995 | 11/40 (28%) |
| 2011-06 | 2975 | 18/40 (45%) |
| 2012-06 | 2994 | 18/40 (45%) |
| 2014-06 | 2999 | 23/40 (57%) |
| 2015-06 | 3004 | 20/40 (50%) |
| 2016-06 | 3005 | 23/40 (57%) |
| 2017-06 | 3002 | 24/40 (60%) |
| 2018-06 | 3008 | 21/40 (52%) |
| 2019-07 | 3012 | 28/40 (70%) |
| 2020-06 | 3009 | 28/40 (70%) |
| 2021-06 | 3009 | 28/40 (70%) |
| 2022-06 | 3010 | 28/40 (70%) |
| 2023-06 | 3124 | 31/40 (78%) |

## Source audit

| Source | Status | Why it does not close the gap |
|---|---|---|
| kact998/Russell3000Components | Usable: 13 lists, 2010–2023, no 2013; 6214 unique tickers | Tickers only: no CIK and no prices |
| royelee/delist-detection | Usable: 1029 delistings, 96% with DLRET (703 mergers, 223 exchange transfers, 75 liquidations, 18 compliance failures) | Its seeded universe is mostly large and mid caps, so it covers 12% of Russell 3000 departures. Extending it needs a last close per name, which is the missing price data |
| BlackFalconData-org/delisted-stocks-list | Repo holds only a README; the data is on Apify (paid API) | Not used: no purchases |
| Yahoo chart API | Reachable | Returns 404 for delisted symbols, so it covers survivors only |
| Tiingo | Not used | The key is shared with production and the free tier caps at 500 symbols a month. About 6,200 symbols would take more than 12 months of shared quota |
| WIKI Prices | Not reachable | Needs a Nasdaq Data Link key, and the data ends in March 2018 |
| Stooq | Blocked | JavaScript challenge |
| Wayback Yahoo CSVs | Not attempted at scale | Patchy by the README's own account, and cannot reach 90% |
| FINRA short interest, SEC Financial Statement Data Sets | Available | Do not supply prices |

## What would unblock it (free or already licensed; nothing was purchased)

1. **CRSP via WRDS (the user's own access):** prices, DLRET and permno mapping. This alone satisfies (a) and (b).
2. **Or a dedicated free Tiingo key that is not production's,** used for about 12 months at 500 symbols a month, plus a Nasdaq Data Link key for WIKI (2010–2018). Gate (b) would still need delist-detection run over all departures.

Phases 1–2 (descriptive results; variants S1–S6) were not run. No variant was tested.
