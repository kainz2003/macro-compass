# Phase 6B report (revised 2026-12-09)

This is a research layer, not yet integrated. Production stock-v1, recommendations, portfolios, macro allocation and backtests are unchanged. I checked this two ways:
1. A demo build of the base commit 4c266c3 and of this patch give identical production fields: country, sector, industry and stock scores, recommendations, portfolios, allocation and every backtest NAV and period. The only differences are added fields.
2. The regression test `test_v2_is_added_without_changing_production_outputs` switches the stock-v2, valuation and narrative layers off and compares the outputs.

Numbers below come from the archives in the repository as of 2026-12-09. Regenerate them with `python -m compass.btaudit`.

## 1. What the revision adds

| Priority | Item | Status |
|---|---|---|
| 1 | Phase 6B work: KPIs, accruals, valuation, company files, security master, providers, coverage, audit | Kept; three UI bugs fixed |
| 2 | Score-history chart and month-end bug | **Fixed** (section 2) |
| 3 | Backtest access and constituents on any date | **Done** (section 3) |
| 4 | Explainable country and company narratives | **Done** (section 4) |
| 5 | Layout and spacing | **Done** (section 5) |
| 6 | Free global data, 30 economies and ~1,000 companies | **Collector built and tested offline. First live run pending** (`DATA_SOURCES.md`) |
| 7 | Longer history | **Long free-data reconstruction built** (research stage). Feasibility in section 6 |

## 2. Score history and dates

- **Cause.**
  - The chart labelled every tick `%b %y`, so a run of December snapshots read "Dec 26, Dec 26, …".
  - The lines were flat because the archive holds only a few days (this repo copy has one snapshot, 2026-12-08).
  - A separate CSS floor (`.fig{min-height:260px}`) made every chart at least 260 px tall whatever height it asked for.
- **Fix.**
  - Axis labels now follow the span: `%d %b` up to 120 days, `%b %y` up to about 2 years, years beyond that. Labels are de-duplicated.
  - The backtest's month-end country, industry and sector scores, previously discarded, are kept as `docs/score_history.json`, labelled *reconstructed*.
  - A reusable chart draws archived published snapshots solid and reconstructed month-ends dashed, with 1Y/3Y/5Y/MAX ranges (offered only when the data cover at least 90% of the range).
  - You can compare up to 8 industries, sectors or countries.
  - The chart states exactly which dates it shows. Gaps stay gaps.
  - With fewer than two points of each kind, it says so instead of drawing a line.
  - The chart now appears on the sector page (sectors and industries side by side), the country page and the regime-history page.
- **Month-end.**
  - The Phase 6B code already drops an incomplete final month (`stockresearch.month_end`).
  - The archived `stock_backtest.json` still contains the partial **2026-12-31** month. It is not overwritten: the website removes it at load time and says so, and the audit excludes it.
  - The same rule now applies to the ETF month-ends in the global collector and to the weekly returns in the selection-bias test, which had labelled the incomplete current week 2026-12-11.
- **Caveat.** The archived Phase 6A statistics (accruals IC, the frozen v2+accruals vs v2 holdout comparison) were computed by the run that included the partial December. They will be recomputed by the next `stocks` research run. The accruals indicator keeps showing the archived values with this caveat.

## 3. Backtesting

- **ETF backtest** (`#/backtest`):
  - *Portfolio on a date*: holdings, idea, country, sector, weight, signal score, entry date and adjusted entry price, exit date and price, contribution over the holding period, and the reason for removal (for example "ranked #8 (score 54) at the 2025-03-31 signal; top 5 held"). These come from stored per-period prices and signal ranks.
  - Cost settings: gross, 10, 25 and 50 bp. NAV is re-priced exactly at each trade (costs are multiplicative at execution).
  - 1Y/3Y/5Y/10Y/Since-2000/MAX shortcuts, disabled where the data do not reach.
  - Expected shortfall and recovery time.
  - Data-class badges.
  - The multiple-testing warning below.
  - A "Long reconstruction (research)" source once the audit stage has run with `--long`.
- **Stock research** (`#/stockresearch`): the same *portfolio on a date* inspector for the monthly top-10 company portfolios (rank, company, industry, weight, score at selection, entry and exit prices, month return, contribution over the holding period, removal reason); a cost selector (the archive is gross); period shortcuts; badges.
- **Multiple testing** (16 country/industry variants, weekly returns 2023-01-13 to 2026-12-04):
  - The best variant is geo-5-equal-monthly: Sharpe 0.96 against a median of 0.86, deflated Sharpe probability 0.95.
  - But the **probability of backtest overfitting is 0.86**: in 86% of half-sample splits the in-sample winner ranked in the bottom half out of sample.
  - Treat differences between variants as noise. The page shows this warning.
- **Validation framework.** The framework is unchanged: walk-forward, purging/embargo, holdout, Newey-West, block bootstrap, DSR, PBO, Hansen SPA and cost analysis (`compass/stats.py`, `research.py`, `stockresearch.py`). Nothing new was promoted to production.

**Country × industry audit** (geo-5-conviction-monthly, 2024-12-09 to 2026-12-07; unchanged):

| Item | Result |
|---|---|
| Return | +55.1% total, 24.6% CAGR, vs SPY +22.0% / 10.5% |
| Costs | 23 completed periods: turnover 8.064 × 10 bp = **0.806%**, which is the 0.81% on the site. Plus the open December trade: 0.874% |
| Risk | Max drawdown −18.2% intramonth (−10.0% at rebalance dates). ES95 −3.4% a day |
| Concentration | Top 5 positions supplied 80% of contributions; Korea alone 36% |
| Cash | Average 29%; interest added about +2.3 pp |
| Label | Reconstructed, survivorship-limited; one of 16 variants (see the multiple-testing result above) |

**Stock strategies net of costs** (2011-02 to 2026-11, 190 months; the partial December is excluded):

| Strategy | Monthly turnover | CAGR at 0 / 10 / 25 / 50 bp | Holdout (2023-01 to 2026-11) at 0 / 10 / 25 / 50 bp | Break-even | ES95 | Max DD |
|---|---|---|---|---|---|---|
| v1 equal | 0.83 | 18.7 / 17.5 / 15.8 / 13.0% | 25.7 / 24.5 / 22.7 / 19.9% | 172 bp | −11.1% | −27.1% |
| v1 conviction | 0.74 | 18.8 / 17.8 / 16.2 / 13.7% | 27.9 / 26.8 / 25.2 / 22.6% | 194 bp | −8.8% | −19.3% |
| v2 equal | 0.59 | 18.7 / 17.8 / 16.6 / 14.6% | 27.5 / 26.6 / 25.3 / 23.1% | 241 bp | −7.7% | −24.0% |
| v2 conviction | 0.60 | 18.1 / 17.2 / 16.0 / 14.0% | 26.6 / 25.7 / 24.3 / 22.1% | 233 bp | −7.8% | −24.3% |
| v2 + accruals equal | 0.58 | 17.7 / 16.9 / 15.6 / 13.7% | 24.9 / 24.0 / 22.7 / 20.5% | 234 bp | −7.6% | −25.4% |

All of these are current-universe (survivorship-biased) results. That bias is larger than costs, and it cannot be measured without delisted data.

## 4. Explanations

- **Country pages** open with an *Analytical overview*:
  - Regime and its basis: CLI, or IMF growth forecasts when there is no CLI.
  - Why the composite sits where it does, including which factors are missing and how the weights rescale.
  - What supports and what weighs on it, each with the input that drives it.
  - Asset-class leanings and the reason behind the quadrant.
  - Likely beneficiary and laggard sectors, with the transmission channel tied to the country's own forecast inflation path.
  - Data-based risks. Examples: forecast-only growth, base effects after a contraction, the market disagreeing with the macro data, a single-factor composite, capped outliers.
- **Factor derivations.** Each factor expands into its full derivation: raw input, status (forecast, estimate, observation), cross-country mean, z-score with cap, weight, score = 50 + 20 × z, effective weight and points. The re-derived scores match the published ones exactly; a test checks every country and factor.
- **Example (Saudi Arabia, live data).** "Growth 100: real GDP growth, next-year forecast 7.9% vs a 20-economy mean of 2.5%: 2.5 SD above the mean, capped …; weighted z = +2.50, so 50 + 20 × z = 100, capped at 100 …; with 38% effective weight it adds +19.2 points." The risks line notes that the 11.2-point acceleration is a rebound from a −3.3% current-year estimate, and that there is no monthly leading indicator to confirm it.
- **Company profiles** open with a *Company overview*:
  - *Company data*: classification, headquarters (flagged as not economic exposure), reported revenue geography, peer-relative strengths and weaknesses, 5-year trends.
  - *Model interpretation*: valuation with bear and bull cases, macro positioning of the industry, model stance.
  - Data-based risks.
  - No business description is invented. Filings give none in this dataset, so only the classification is shown.

## 5. Layout

- Less vertical space: sections, KPI tiles and table rows are tighter, and the chart floor drops from 260 to 160 px.
- Zebra-striped tables.
- A shaded overview panel at the top of country and company pages.
- Collapsible factor rows.
- The empty leading-indicator panel collapses when there is no CLI.
- The sector page places sector and industry histories side by side.
- Greyed-out unavailable ranges.
- Mobile stacks to one column. Screenshots were checked at 1280 px and 390 px with no console errors.

## 6. Historical feasibility: earliest defensible dates

Classes: **A** actual investable; **S** history with survivorship limits; **R** reconstructed or proxy; **T** synthetic test data (used only in tests, never shown as history).

| Component | Earliest defensible (free data) | Class | Constraint |
|---|---|---|---|
| **Countries: production composite** | 2026-12-08 (first archived snapshot) | A | IMF WEO vintages are not available free; earlier composites cannot be rebuilt as published |
| Countries: reconstructed composite (CLI + equity, no IMF) | 2022-12 (standard); about 1997 for G7 in the long run | R | CLI is today's revised vintage; 45-day lag applied |
| Country equity markets (ETFs, actual) | About 1996 for the first iShares country ETFs; about 2000 for Korea, Taiwan and Brazil; later for the rest (2007–2015, Saudi Arabia last). Exact first prices are reported by the collector (`instrument_first_price`, `macro_coverage.first`) | A (from inception) | Before inception only a labelled proxy, and none is spliced |
| Industry ETFs (actual) | Dec 1998 (sector SPDRs); most industry ETFs 2006 | A from inception, S as a set | Today's ETF list |
| US industry proxies | 1926 (French 49 industries) | R | Not investable |
| **Security universe**, US | 2011 for the current 166-name universe | S | No delisted prices free |
| Security universe, global | From the first archived ACWI holdings file onward | A prospectively | No free historical index membership; today's list must not be used for the past |
| **Fundamental factors**, US | 2009–2011 (SEC XBRL, filing-dated) | A as point in time, S as a universe | XBRL phase-in |
| Fundamental factors, non-US | None | — | No free as-reported statements with filing dates |
| **Strategies**: country × industry ETF | 2023-01 (standard); about 2007 in the long run (needs 12 months of history after most industry ETFs launched) | R + S | Revised CLI; today's ETF sector weights |
| Strategies: stock top-10 | 2011-02 | R + S | Current universe |
| Strategies: macro vs relative selection (US industries) | 1960 | R | Proxy industries |
| **Benchmarks** | SPY 1993; ACWI ETF 2008-03 | A | Earlier ACWI needs the MSCI index (licensed) |
| Macro inputs, US | 1960s with real-time vintages (ALFRED) | A as point in time | Needs `FRED_API_KEY` (available) |
| Macro inputs, non-US | Revised history only until the vintage archive starts | R | Archive builds forward from the first `global` run |

**Conclusion.** A global 30-country, 1,000-company backtest from 2000 cannot be defended with free data. Index membership, delisted prices and non-US point-in-time fundamentals are all missing. The longest defensible tests:
- US company strategies from 2011, survivorship-limited and labelled.
- The country/industry ETF strategy from about 2007, as the long reconstruction: same rules, revised CLI, ETFs entering at inception.
- US industry allocation from 1960 on proxies.

2023-01 to 2026-11 has been used. Prospective validation runs from 2026-12-31 under frozen models, with the first evaluation after 24 months (`btaudit.PROSPECTIVE`).

## 7. Known limitations and remaining gaps

1. **No live global data yet.** The collector has been tested only with mocked responses, because this sandbox cannot reach any data host. The first run of `stage=global` will show real coverage. The BIS, World Bank, GLEIF and iShares formats were confirmed by web fetch on 2026-12-09, but not from Actions. Some exchange-name mappings may not match the holdings file's spelling. Unmapped venues stay unresolved rather than guessed.
2. **Company domicile** is filled only on an exact GLEIF legal-name match where the country agrees. Many names will stay *unknown*. ADR links are name matches, listed for review.
3. **Revenue geography** exists only for SEC 10-K filers with segment data. It is `null` elsewhere and never inferred from headquarters.
4. **Non-US fundamentals, delisted prices and historical index membership** have no free source. Adding any of them needs a paid provider, and **your approval**.
5. **Narratives** describe the model's logic and the data. They are not forecasts. Company descriptions are absent because no free structured source supplies them.
6. **Archived Phase 6A statistics** include the partial December 2026 month until the next `stocks` run.
7. **Score history** before 2026-12-08 is reconstructed. Its country levels are not comparable with the published composite, because the reconstruction has no IMF forecasts.
8. **Paper trading and brokerage** are not implemented, by design.

## 8. Tests and applying the patch

See the delivery note for counts. To apply:
1. `git apply --check phase6b_revised.patch`, then `git apply phase6b_revised.patch`.
2. Run `pytest -q`.
3. Commit yourself.
4. Make sure both repository secrets exist under exactly these names: `FRED_API_KEY` and `OPENFIGI_API_KEY` (Settings → Secrets and variables → Actions). No key appears in source.
5. Run the workflows in this order. They share one concurrency group, so start each after the previous one finishes:
   1. **update** (daily data). Writes `docs/data.json`, `docs/backtest.json` (now with per-period prices and ranks), `docs/score_history.json`, `docs/history/…` and `docs/companies/` (company files plus `index.json`, `industries.json`, `coverage.json`). This is all the website needs to work.
   2. **factor-research `stage=stocks`**. Rewrites `docs/research/stock_backtest.json` and `stock_research.json` without the partial month. It needs `FRED_API_KEY` for the macro overlay.
   3. **factor-research `stage=audit`**. Reads the two files above and writes `docs/research/phase6b_audit.json` (the multiple-testing warning on the backtest page) and, through `--long`, `docs/research/backtest_long.json` and `score_history_long.json` (several MB).
   4. **factor-research `stage=global`**. Writes `docs/research/global/macro_panel.json`, `macro_coverage.json`, `universe.json` and `vintages/`. It reads `docs/data.json` for valuation coverage, so it runs after step 1.

   The files from steps 2 to 4 are optional for the website: each page says "not collected yet" until they exist.
