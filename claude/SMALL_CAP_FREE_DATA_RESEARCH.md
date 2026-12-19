# Small-cap free-data recovery of missing delisted final prices (Phase D, research only)

Date: 2026-12-19. No trials were run, so the ledger stays at 545. No paid data was used. Frozen v3/v4, rankings, forward tests, portfolio controls, execution and production prices are untouched. Raw vendor data stays outside git under `~/.cache/macro-compass/hist/ext`. This repo holds code, counts, dates and checksums only, and no prices.

## 1. Result

| | Count |
|---|---|
| Dead departures (original denominator) | 2,636 |
| Confirmed before this task | 1,489 (56.5%) |
| Baseline still needing data | 1,150 |
| **Recovered and confirmed from free sources** | **884** |
| **Confirmed total** | **2,373 / 2,636 = 90.02%** |
| Still missing | 266 (109 unconfirmed, 80 no data, 44 wrong identity only, 33 partial/censored) |
| If the 109 unconfirmed were accepted (not done) | 94.2% |

**The 90% threshold is met, with zero margin.** 90% of 2,636 is 2,372.4, so 2,373 is the minimum passing count. Losing one recovery would fail the gate. Treat this as a bare pass.

How the 884 break down by evidence type:

- **703 terminal final prices.** The series ends inside the delisting window: Form 25 from −10 to +20 days, delist-detection ±10, Form 15 from −60 to +10, or the FINRA last trading day ±3 with identity guards.
  - 682 come from direct sources.
  - 21 are "rename then delist" cases: the company changed ticker, and the new ticker's series ends at the company's own Form 25.
- **181 ticker-change continuations.** The old ticker was not a death. The same company (same CIK; name matches SEC formerNames as of the date) continued under a new ticker, and that ticker is still in the index, alive on Yahoo, or terminal-resolved. The old-ticker series is observed to its FINRA last day, or the new ticker carries the history.
  - Taking these out of both numerator and denominator gives 2,192 / 2,455 = **89.3%**.
  - The task specified the original 2,636 denominator, so 90.02% is the official figure. The alternative is disclosed because it falls below 90%.

Sensitivities (coverage if a group is excluded):

| Group excluded | Coverage |
|---|---|
| rename_then_delist (21) | 89.23% |
| sye3124-only confirmations (393) | 75.1% |
| continuations (181) | 83.2% |

sye3124 is the single most important source. Its provenance is undisclosed; see §4.

## 2. Breakdowns (recovered / baseline missing)

- **By period:**
  - 2010–14: 379/542
  - 2015–17: 90/114
  - 2018–20: 258/307
  - 2021–26: 157/187
- **By year:**
  - 2010: 46/60
  - 2011: 106/152
  - 2012: 96/133
  - 2013: 69/100
  - 2014: 62/97
  - 2015: 22/26
  - 2016: 30/42
  - 2017: 38/46
  - 2018: 92/109
  - 2019: 86/110
  - 2020: 80/88
  - 2021: 54/64
  - 2022: 28/31
  - 2023: 36/44
  - 2024: 21/24
  - 2025: 8/10
  - 2026: 10/14
- **By exchange:**
  - Nasdaq: 446/551
  - NYSE: 205/259
  - NYSE American: 17/27
  - OTC: 3/3
  - Unknown: 213/310
- **By delisting type:**
  - Merger/acquisition: 545/650
  - Bankruptcy (8-K 1.03): 72/128
  - Listing-standard failure (8-K 3.01): 24/44
  - Form 25, reason not classified: 11/17
  - Unknown: 230/308
- **By gap category:**
  - Conflicting price end: 296/347
  - Genuine data failure: 311/381
  - Unverified identity: 106/150
  - Unverified terminal: 103/122
  - Reused ticker: 57/129
  - Universe review: 7/12
  - Censored: 2/6
  - Still trading elsewhere: 2/3

Weakest areas: bankruptcies (56%), reused tickers (44%) and 2010–14 (70%).

## 3. Recovery engine and integrity rules (how "confirmed" is decided)

A recovery is counted only when all five required conditions hold.

1. **Company identity** comes from one of the following:
   - an SEC CIK whose names (current plus formerNames with dates) match the Russell name;
   - a source name similarity of at least 0.8; or
   - a name-dictionary entry with similarity of at least 0.8 whose end date falls within 45 days of the FINRA last day.

   119 CIKs were added in this task (`cik_overrides`). They came from an abbreviation-aware prefix/subsequence match against EDGAR's full `cik-lookup-data`, plus a requirement that the CIK was filing 10-K/10-Q/20-F/N-CSR at the last Russell list. Ambiguous cases were kept only when the best historical-name similarity led by at least 0.15. Every new CIK behind a recovery was manually reviewed for plausibility (for example CPO→Ingredion and FNBC→Golden Mountain Financial, the post-failure First NBC shell).
2. **Security identity / no ticker-recycling.** A series is rejected (`wrong_identity`) in any of these cases:
   - it starts more than 7 days after the last Russell list (unless left-censored at the source window start);
   - it ends more than 7 days before that list; or
   - its name conflicts.

   Series that continue after a later company reuses the ticker are cut off by the FINRA first-run rule.
3. **Observed prices only.** Nothing is filled, carried forward or imputed. Acquisition consideration is never used as a price.
4. **The final date must agree with the delisting event**, using the windows above. A stale end, where trading continued after the source's last price per FINRA, is rejected.
5. **Independent date evidence.**
   - SEC EDGAR Form 25/15, or delist detection.
   - FINRA Reg SHO daily files: every symbol that traded, each day from 2009-08 to 2026-12; 4,373 files filtered to the baseline tickers. The last day of the first continuous run after membership is taken as the last trading day.
   - Guards stop FINRA from confirming renames: an SEC date more than 365 days after the FINRA last day means "possible rename", which is not confirmed.

A Form 25 filing date is never treated as the last trading date. It only defines a window.

**sye3124 field mapping (validated, not reconstructed).** In sye3124, the `open/high/low` fields carry the unadjusted daily close (O=H=L on 99% of bars), and `close/adj_close` is an adjusted series. Checked against pystock-data's independent closes on 550 overlapping rows (187 tickers):

| sye3124 field | Agreement with pystock close (within 1%) |
|---|---|
| `open` | 99.1% |
| `close` | 32% |

The 263 files earlier flagged "final close implausible vs open" are therefore not corrupt; their `close` is just adjusted. Their final observation is the `open` field, an observed unadjusted close. Use that field for terminal prices.

For the 21 rename-then-delist cases, the price path across the rename (splits and reverse splits at reverse mergers) has to be checked before computing returns. Only the final date and price are confirmed.

## 4. Sources investigated

The full table is in `SMALL_CAP_FREE_DATA_SOURCE_REGISTRY.csv` (45 entries: link, accessibility, content, usefulness, limitations, licence, and per-source counts). Recoveries below are unique best-source attributions out of the 884.

| Source | Accessible | Recovered (best source) | Notes |
|---|---|---|---|
| sye3124/Nasdaq-Cross-Sectional-Return-Prediction (GitHub LFS) | yes | 467 | Nasdaq listed plus delisted; metadata names; provenance and licence undisclosed (treat as research-only). Q-suffix bankrupt tickers absent; listed file ends 2020-04-01 |
| Ticker-change continuation (SEC + Russell + Yahoo) | yes | 181 | Not deaths; see §1 |
| DoltHub post-no-preference/stocks | yes (per-day SQL only) | 49 | 2016+; sparse bars in some windows; symbol table capped at 8,000/24,705 rows (API timeouts) |
| eliangcs/pystock-data | yes | 44 | 2015-03 to 2017-03 only |
| Kaggle tsaustin (Alpha Vantage) | yes | 31 | no names |
| Stonks/tickers | yes | 30 | no names |
| Sina Finance US | yes | 24 | Many stale cutoffs; SEC/FINRA confirmation required |
| Rename then delist (sye3124/polygon/defeatbeta/quotelinks/sina/Kaggle on new ticker) | yes | 21 | |
| Quotelinks (user-owned) | yes | 14 | |
| Kaggle ehallmar, qks1lver, boris, ericstanley, polygon_sbg; big_movers; Deamoner | yes | 23 combined | Deamoner duplicates qks1lver |
| Kaggle aceofit, jacksoncrow, raymond, thehss; WIKI; FINSABER; defeatbeta; Yahoo; us_stocks | yes | 0 | Survivor-only, or already in baseline |
| hft-simulator, tradeX, Packt, delisting-hazard, qlib-finzdata (paid), WayBack scraper, stooq, ticker-change, RobertHennings, l3a0, benjibb (WIKI copy), konstantinosbatsos (.bak) | yes | 0 | No usable delisted data (tools, survivor-only, pre-2006, or duplicates) |
| HF J0eywang/CRSP | licence-restricted | not used | WRDS-subscriber data |
| Alpha Vantage LISTING_STATUS demo | doc example date only | date evidence | 430 delisted rows (2014-07-10); 67/102 agree with SEC within 20 days |
| FINRA Reg SHO daily | yes | date evidence | 1,147 of 1,150 tickers covered |
| SEC EDGAR (submissions, Form 25/15, cik-lookup) | yes | identity and date evidence | |
| Internet Archive Wayback / availability API | **blocked** (platform egress); 1,029/1,150 availability calls errored | 0 | Of 121 answered, only 1 had a snapshot within 45 days of the target. archive.ph resets, timetravel 502, LOC behind Cloudflare, arquivo.pt empty |
| EastMoney (akshare `stock_us_hist_em`) | rate-limited | 0 | |
| EODHD | **not testable**: the proxy holds a credential rule for eodhd.com but cannot inject it (EODHD needs `api_token` in the URL) | — | |
| Nasdaq Data Link, Tiingo research key, Backblaze B2 | not used | — | Credentials declined |

## 5. Remaining gap (266)

`SMALL_CAP_STILL_MISSING.csv` gives the exact list. Each row has: identity, category, delisting date and basis, FINRA last day, best partial path end, reason, EODHD priority, EODHD symbol, and request window. `SMALL_CAP_IDENTITY_UNRESOLVED.csv` lists the 116 names whose company identity could not be verified.

- **By period:** 2010–14: 163; 2015–17: 24; 2018–20: 49; 2021–26: 30.
- **By outcome:** 109 unconfirmed, 80 no data, 44 wrong identity only, 33 partial or censored.

The unconfirmed mostly fall into two groups:

- renames whose new ticker has no free series to the Form 25 date (for example EBIO→CARM, SNSS→VIRX, BCEI→CIVI, ENOB→Lunai, CHKE→APEX, CBLI→STAB, OSMT→RVLPQ, TRCH→MMATQ);
- series that run past the FINRA last day (post-delisting OTC trading), where no observed price on the FINRA day could be separated out.

Most likely to be recoverable from EODHD:

- **Priority 1 (114):** SEC-identified genuine data failures or conflicting price ends; EODHD lists delisted US tickers by symbol. By period: 56 from 2010–14, 11 from 2015–17, 27 from 2018–20, 20 from 2021–26.
- **Priority 2 (85):** partial or unconfirmed with a known identity.
- **Priority 3 (67):** identity or ticker-reuse problems, which EODHD's symbol-keyed data is least likely to fix.

## 6. Is EODHD still needed?

**Not to reach the 90% gate.** Free sources reach 90.02% on the original denominator. **But the pass has zero margin, and EODHD could not be sample-tested here**, so no recommendation to buy can be made. As instructed, no estimate-based purchase recommendation is given.

Recommended next step, at no cost: add the user's free EODHD key to the environment as `EODHD_API_KEY` (an environment variable, not chat), then spend the free tier's 20 calls a day on a sample of the 114 priority-1 names. If that sample shows real recovery, EODHD would turn the bare pass into a margin. Buy only on the strength of that measured rate.

Free levers not yet exhausted:

1. Full DoltHub symbol table (16,700 rows missing; the API timed out).
2. Archive snapshots, if web.archive.org becomes reachable from another machine.
3. Manual 8-K review to find the new tickers for the rename cases.

## 7. Reproducibility

Scripts are in `claude/small_cap_free_v1/scripts/`; `run_log.json` holds counts, the field validation and deliverable checksums; `final_stats.json` holds the breakdowns. Scripts run in this order:

1. Span extraction: `ext.py`, `pystock_spans.py`
2. Per-source scoring: `run_*.py`, `gitrepo.py`
3. FINRA: `finra.py`, `finra_last.py`
4. Identity: `cikfix.py`, `cikfix2.py`, `cikov.py`
5. `continuation.py`
6. Rename then delist: `cont2.py`, then `cont4.py`
7. `final.py`, `registry.py`
8. Validation: `syeval.py`
