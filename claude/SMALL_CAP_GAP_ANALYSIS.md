# Small-cap gap analysis: the 1,369 unresolved departures (0 trials; ledger stays 545)

Research only. No production data, frozen models, rankings, forward tests or scheduled tasks were touched. Nothing was purchased.

## Bottom line
- Of the 1,369 departed Russell 3000 stocks that had no final price, **219 are now resolved** and **1,150 still need data**.
- **Gate (b), departed and dead stocks with a verified final price: 1,489 of 2,636 = 56.5%** (bar 90%). If every unconfirmed final price were accepted, the ceiling would be 61.1%.
- **Gate (a), members priced on each list date: 92%** (bar 90%). It passes, but gate (b) fails, so the small-cap gate still **FAILS**. Small-cap stock-level claims remain forbidden.
- **Correction to my earlier message:** I reported 75% for gate (b) after Sina. That figure counted Sina series that stop on stale dates (206 series end on 2020-07-14/15 alone). With independent confirmation required, the figure is 56.5%.

## Universe and method
- **Universe:** Russell 3000 June lists for 2010–2023 (2013 missing): 6,214 tickers, of which 3,090 left the index.
  - 454 of the departures still trade elsewhere.
  - 2,636 stopped trading. That is the gate (b) denominator.
- **Sources:** Yahoo (current), akshare Sina, quotelinks.com (owner-authorized), WIKI Prices (keyless Kaggle copy, to 2018-03-27), FINSABER, defeatbeta, delist-detection.
- **Identity:** each name is matched to an SEC CIK, using the free SEC name list plus ticker maps, then confirmed by SEC filings during its membership.
  - Where two CIKs qualify, tie-breaks in order: the ticker appears in the SEC record; an exact name match; at least 3x more filings.
  - 907 of the 1,150 unresolved stocks have a confirmed CIK, which serves as the permanent identifier.
- **Delisting date:** taken from the first Form 25 on or after the last membership date, else the delist-detection last trade date, else a Form 15.
- **Exchange:** taken from the Form 25 filer. The exchange files that form: Nasdaq is CIK 1354457, NYSE 876661, NYSE American 1143313.
- **Delisting type:** from the company's own filings in the 400 days before delisting.
  - Merger proxy, tender offer or 8-K item 2.01: merger.
  - 8-K item 1.03: bankruptcy.
  - 8-K item 3.01: failure of listing standards.
- **Verification rule:** a final price counts only if its date agrees with an independent delisting date.
  - Form 25: last price between 10 days before and 20 days after the filing.
  - delist-detection: within ±10 days.
  - Form 15: from 60 days before to 10 days after.
- **Not re-checked:** the 1,296 final prices outside this set were not re-investigated (out of scope). Their earlier agreement rates against delist-detection were WIKI 144/145, FINSABER 111/130 and quotelinks 34/43, so gate (b) may be slightly optimistic.

## What happened to the 1,369
| Outcome | Category | Count |
|---|---|---|
| Resolved | Sina final price confirmed by SEC / delist-detection date | 193 |
| Resolved | Still trading under a new ticker; Yahoo history covers membership | 14 |
| Resolved | Still trading, priced by Sina, SEC filings continue in 2026 | 12 |
| Needs data | **Genuine data failure:** identity confirmed, no free source has prices | 381 |
| Needs data | **Conflicting price end:** a source's series ends far from the SEC delisting date (mostly Sina stale cutoffs) | 347 |
| Needs data | **Unverified identity:** no SEC match, or several candidate CIKs | 150 |
| Needs data | **Reused ticker:** sources only hold a different (later) company on the ticker, or the company renamed | 129 |
| Needs data | **Unverified final price:** a series ends, but there is no SEC date to confirm it | 122 |
| Needs data | **Universe review:** foreign private issuers (20-F/40-F filers), kept in the gate because Russell held them | 12 |
| Needs data | **Partial:** prices run to the end of a source (WIKI Mar 2018 or defeatbeta) but not to delisting | 6 |
| Needs data | **Still trading elsewhere:** SEC shows a current ticker; no price matched yet | 3 |

## The 1,150 still unresolved
**By delisting year:**

| Year | Count |
|---|---|
| 2010 | 60 |
| 2011 | 152 |
| 2012 | 133 |
| 2013 | 100 |
| 2014 | 97 |
| 2015 | 26 |
| 2016 | 42 |
| 2017 | 46 |
| 2018 | 109 |
| 2019 | 110 |
| 2020 | 88 |
| 2021 | 64 |
| 2022 | 31 |
| 2023 | 44 |
| 2024 | 24 |
| 2025 | 10 |
| 2026 | 14 |

The year is the SEC delisting year, or the year of the next Russell list when no SEC date is known.

**Missing price coverage, by calendar year** (names whose missing period touches that year):

| Year | Names |
|---|---|
| 2010 | 196 |
| 2011 | 304 |
| 2012 | 395 |
| 2013 | 262 |
| 2014 | 171 |
| 2015 | 105 |
| 2016 | 111 |
| 2017 | 143 |
| 2018 | 247 |
| 2019 | 232 |
| 2020 | 187 |
| 2021 | 154 |
| 2022 | 111 |
| 2023 | 89 |
| 2024 | 48 |
| 2025 | 24 |
| 2026 | 14 |

- The median missing stretch is 362 days (interquartile range 177–642).
- 616 names have no price at all in any free source.

**By period and cause:**
| Category | 2010–14 | 2015–17 | 2018–20 | 2021–26 |
|---|---|---|---|---|
| Genuine data failure | 311 | 41 | 15 | 14 |
| Conflicting price end | 6 | 33 | 203 | 105 |
| Unverified identity | 133 | 8 | 3 | 6 |
| Reused ticker | 74 | 14 | 27 | 14 |
| Unverified final price | 7 | 14 | 55 | 46 |
| Other (partial, still trading, universe review) | 11 | 4 | 4 | 2 |

- **2010–14:** missing outright. These names predate most free sources, and WIKI held only about 3,200 larger names.
- **2018–20:** there are prices, but they stop on stale Sina dates. This is the gap between WIKI's end and quotelinks' start.

**By exchange:** Nasdaq 551, NYSE 259, NYSE American 27, OTC 3, unknown 310 (issuer-filed Form 25 or no Form 25).

**By delisting type:** merger/acquisition 652, bankruptcy 128, failure of listing standards 44, Form 25 with the reason not classified 17, Form 15 deregistration 1, unknown 308.

## Free sources checked for these names
- **WIKI Prices** (keyless Kaggle copy): already in the score. It ends 2018-03-27 and held only about 3,200 tickers. 6 names are partial because their series stop at a source cutoff.
- **Archived Yahoo (Wayback Machine):** web.archive.org resets connections from this environment. The network here is unrestricted, so the block is on the site's side. Its availability API answers, but no snapshot can be fetched. Untested.
- **Johnbrick S&P panel:** no extra hits (S&P names only).
- **delist-detection:** used for dates, types and final returns.
- **SEC EDGAR** (free): used for identity, dates, exchange and type. It holds no prices.
- **Stooq:** no usable response from this environment.
- **Previously rejected** (see `repo_audit_v1`): Kaggle Arandkei (21 tickers), tenicho (code only, needs a paid key), YLiu95 (names only).

## What would close the gap
1. **Run the EODHD check list** (`EODHD_COVERAGE_CHECK.csv`, 1,150 rows).
   - Priority 1 is 728 names (genuine failures and conflicting ends).
   - Each row carries the date window to request and how to validate the match.
   - EODHD may store a reused delisted ticker under a different code, so match on name and dates, not the ticker alone.
2. **Mergers make up 652 of the 1,150.** For cash deals, the deal price in the merger proxy fixes the final value, but a price path up to the announcement is still needed.
3. **Even if EODHD covered every priority-1 name,** gate (b) would reach about (1,489 + 728) / 2,636 = 84%. Passing 90% also needs the unverified-identity and reused-ticker names resolved.

## Files
- `claude/SMALL_CAP_MISSING_SECURITIES.csv`: all 1,369 names, one row each, with identity, exchange, dates, delisting type, missing period, category and reason.
- `claude/EODHD_COVERAGE_CHECK.csv`: the 1,150 unresolved names, with an EODHD symbol, request window and priority.
- `claude/small_cap_gap_v1/`: scripts, `coverage.json` and `gap_stats.json`.
- Raw prices and SEC files stay in the local cache (`HIST_DIR/ext`), not in git.
