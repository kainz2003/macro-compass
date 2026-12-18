# Post-v4 research programme: report and handover (research only, 2026-12-18)

Frozen research-v3 and research-v4, their picks, and the monthly forward-test scheduled task are **untouched**.
Nothing here changes production ranking, risk limits or execution.

| What | Where |
|---|---|
| Code | `compass/hist/postv4.py` (harness, signals, model variants, portfolio engine), `compass/hist/filings.py` (EDGAR downloads) |
| Tests | `tests/test_hist_postv4.py` |
| Results (all numbers below) | `claude/post_v4_results.json` |
| New caches (HIST_DIR, not in git) | `study/pit_more.pkl.gz`, `study/dvol.pkl.gz`, `sec_sub/` (785 filing histories), `sec_extra/` (781 extra-tag files), `ext/finra_si/` (with PROVENANCE.txt) |

**Method:**
- Benchmark: the frozen v4 blend scores, with every model walk-forward from 2016-01 to 2026-11.
- IC is measured from 2011-07 against 3-month industry-relative returns.
- **Incremental value over v4:** a monthly Fama-MacBeth regression of the return rank on the v4 rank plus the signal
  rank, Newey-West t.
- **BUY and SELL effects:** the signal's better half minus its worse half, inside the v4 BUY and SELL lists.
- **47 primary hypotheses** are registered, with Holm and Benjamini-Hochberg corrections.
- All data is point-in-time: SEC values are usable the day after filing, FINRA data 12 days after settlement.

## Headline
1. **No new signal earns a place in the general ranking model.** None of the 47 tests survives Holm. The 8 that reach
   BH q ≈ 0.05–0.065 are:
   - 4 that point the *wrong* way (rising receivables, the margin × receivables and cash-conversion × inventory
     combinations);
   - 4 on tiny or short samples (restatement flag; software backlog, 2019+, ~22 names; days-to-cover, 2021+ only).
2. **The best SELL-side addition is a warning flag.** A late-filing notice (NT 10-K/10-Q) in the last 12 months or a
   restatement (8-K 4.02) in the last 24 months:
   - flagged names lag their industry by **6.5% over 12 months** (1,109 company-months, t −2.8);
   - flagged names that v4 does *not* already place on its SELL list lag by **8.5%** (562 company-months, t −4.5);
   - v4's unflagged SELL names are flat over 12 months (+0.3%).
   About 7 names a month are flagged; 32% are already in v4's SELL list and 14% in its BUY list.
3. **The biggest gain comes from portfolio construction, not prediction.** Monthly full rebalancing turns over 48% of
   the BUY list a month. Holding names until they leave the top 50% (a 30-point buffer):
   - cuts turnover to 19%;
   - BUY after 25 bp costs goes from −0.8% to **+0.6%/yr vs the S&P 500**;
   - Sharpe 0.82 → 0.86 (net 0.73 → 0.82), max drawdown −27.1% → −26.0%;
   - the spread is kept (4.4%, CI 2.0–7.0).
   The 10/20/30-point buffers differ in gross return by noise; the **turnover saving is the robust part**.
4. **The asymmetry is mostly a benchmark effect.**
   - Equal-weighting the S&P 500 lagged the index by 1.6%/yr over 2016–2026.
   - Against the equal-weight universe, BUY is +2.2%/yr and SELL −2.0%/yr: both sides carry information.
   - Per stock over 12 months, v4 SELL names end level with the universe (+0.1%) while BUY names are +1.5%.
   - "SELL lags the S&P by 3.5%" is largely the equal-weight drag.
5. **The small-cap advantage is not extra information.**
   - The smallest third has the *lowest* IC: 0.019 (t 1.6) vs mid 0.030 (t 2.5) and large 0.024 (t 2.0).
   - Its larger spread comes from wider dispersion (monthly cross-sectional sd 8.2% vs 6.9%).
   - It pays with a lower BUY Sharpe (0.74 vs 0.85) and a deeper drawdown (−34.6% vs −21.3%).
6. **Market caps need repair before index-relative portfolios can be judged.**
   - The SEC share counts give 128 gross outliers (0.13% of company-months, 39 names; e.g. AJG = 99.9% of the universe
     in 2020-07), and dual share classes are double-counted (GOOG/GOOGL).
   - v4 uses size and valuation only as ranks, so the effect there is small, but it should be fixed.
   - After a point-in-time screen, cap-weighted versions look strong (e.g. v3 rules "drop SELL, double BUY": +2.2%/yr
     vs the S&P after costs). But the proxy index *itself* beats the S&P by 0.5–1.7%/yr (no float adjustment).
   - The ranking's own contribution is small: v3 rules +1.7%/yr (t 1.9); v4 +0.6% (t 0.5); rules chosen only on
     2011–2018, judged 2019–2026: +0.6% (t 0.4).
   - **Not a validated result.**

## A. Repository audit
Method: shallow, file-list-only clones, plus README and licence.

| Repository | What it actually is | Last commit | Licence | History / point-in-time | Verdict |
|---|---|---|---|---|---|
| jaredalbert/SEC_Comment_Letters | **Wrong link:** a PFOF execution-quality study on 1,000 trades (2022), not comment letters | 2023-05 | none | n/a | reject; letters built from EDGAR directly (16,614 UPLOAD, 13,974 CORRESP) |
| dgunning/edgartools | Maintained EDGAR library (filings, XBRL, text) | 2026-12 | MIT | full EDGAR | **useful tool** for the 10-K text work (readability, Item 1A); not needed for counts |
| HeadcountLabs/job-postings | 8.4M postings; full dataset private, API 100k records/month free | 2026-10 | ODbL (data) | no history before ~2025 | reject for backtests (no history; customer links absent) |
| cdevesh97/supply-chain-extractor | Calls an LLM on 10-Ks for customer/supplier links | 2026-11 | MIT | point-in-time possible from 10-K dates | defer: paid LLM calls on ~8,500 10-Ks |
| UBZapt/Text-Based-Tariff-Exposure… | Dissertation code: tariff share of Item 1A sentences | 2026-10 | none | 2025 events only | method only; reject as a data source |
| Keyan-sm/open-vol-surface | Live-chain SVI surface tool | 2026-06 | MIT | live only | reject (no history) |
| waterscep/sks-options-dataset-hist | SPY/IWM/QQQ options, 2008–2025 (~3 GB) | 2025-12 | MIT | ETFs only | reject for stock skew (no single-name options); possible market overlay |
| gvdb-dev/gexkit | Gamma-exposure functions; you supply the chains | 2026-12 | Apache-2.0 | no data | reject (no data) |
| MingHaoYu/…Momentum-Crashes | README only (a CRSP assignment) | 2018-04 | none | — | reject; crash-state logic tested directly |
| Starkl7/DeepMomentum | Russell 2000 momentum + ML script | 2026-07 | none | IWM constituents | reject (illustrative) |
| isaergun/etf-flows-data | Daily ETF flows | 2026-12 | none | **2026 only** | reject (no history) |
| yieldchaser/etf-data | Holdings of 30 smart-beta ETFs, dashboard | 2026-12 | none | recent | reject |
| EnderA44hub/finra-short-interest | FINRA bi-monthly short interest, 1.6M rows | 2026-11 | none (FINRA data) | **2021-06 →** | **used** (exploratory, 2021+) |
| austin-starks/sec-ownership-disclosures | Form 3/4/5 + 13F lake with knowable-time column | 2026-12 | MIT | full | not needed: insider study already done from SEC data sets (cluster buys null) |
| KPH3802/form4-insider-scanner | Form 4 cluster scanner (live-trading claims) | 2026-08 | none | — | reject (no new data) |
| call-report/ffiec-data-connect | FFIEC API client (needs credentials) | 2026-04 | MPL-2.0 | call reports 2001+ | useful later for banks; holding-company ↔ bank mapping needed |
| predict-ably/call-report | Call-report parser + bulk files | 2026-10 | BSD-3 | bulk | same; bank sample in the S&P 500 is ~23 names |
| ThiruveniN/insurance-loss-ratio-analysis | Notebook demo, synthetic | 2026-05 | none | — | reject |
| jeff3388/awesome-reit-analysis | Markdown guide | 2026-04 | none | — | reject (no data) |
| juandahr04-create/reit-cap-rate-spread-model | 19-REIT notebook | 2026-06 | MIT | snapshot | reject |
| hanzili/saas-mrr-cohort-nrr-cli | Billing-data CLI | 2026-12 | MIT | needs private billing data | reject |
| Skippy-8/saas-metrics | SaaS metrics, SEC XBRL revenue-quality module | 2026-10 | MIT | XBRL | method overlaps what was built (RPO, deferred revenue) |
| khb-git / shanminlin decline-curve | Well-level decline-curve fitting | 2026-05 / 2019-05 | none | needs well data | reject (no company production data) |
| JKershaw semiconductor cycle | Verified: `JKershaw/market-accurate`, `analysis/semiconductor-cycle-2026-01.md` | 2026-05 | CC0 | — | a written forecast essay, **not data**; not used |
| call-report (organisation) | Organisation page | — | — | — | covered by the two repositories above |

## B. Individual signals
Columns:
- **n:** median names per month.
- **IC:** 3-month industry-relative IC, with Newey-West t.
- **Incr. t:** incremental value over v4.
- **BUY / SELL:** inside-list effect, % per year, with t. A positive figure means the signal's better half did better.

| Signal (higher = hypothesised better) | n | From | IC (t) | Incr. t | BUY | SELL | Verdict |
|---|---|---|---|---|---|---|---|
| Falling DSO (receivable days) | 326 | 2011 | −0.023 (−3.0) | −2.5 | 0.0 | −4.4 (−1.9) | **reject: contrary** (rising DSO did better) |
| Receivables growth below sales growth | 326 | 2011 | −0.023 (−3.1) | −2.7 | +1.7 | −2.4 | reject: contrary |
| Falling inventory days | 249 | 2012 | 0.005 (0.5) | 0.5 | −4.3 | −0.3 | reject |
| Inventory growth below COGS growth | 249 | 2012 | −0.003 (−0.3) | −0.2 | −3.1 | +0.8 | reject: inventory builders beat the universe by 5.2%/yr (t 2.3) |
| Earnings surprise / price | 485 | 2010 | −0.003 (−0.3) | −0.7 | −4.1 (−2.0) | −1.2 | reject (`earn_mom` already in v4) |
| Earnings surprise, standardised | 472 | 2011 | −0.002 (−0.2) | −0.1 | −2.9 | +1.1 | reject |
| Earnings-announcement reaction (8-K 2.02, days −1..+1) | 490 | 2010 | 0.005 (0.8) | 0.1 | −1.6 | +1.0 | reject (62,270 events) |
| Fewer SEC comment letters, 12m | 499 | 2009 | −0.008 (−1.7); 2019+ −0.019 (−3.3) | −1.9 | +1.3 | −0.6 | reject: contrary; event study ≈ 0 over 8,002 letters |
| Fewer comment-letter rounds (CORRESP) | 499 | 2009 | −0.010 (−2.2) | −1.9 | 0.0 | −0.2 | reject: contrary |
| No restatement (8-K 4.02) in 24m | 499 | 2009 | 0.015 (2.9) | 3.3 | — | — | **retain as warning flag** (exploratory: 35 event-months) |
| No late-filing notice (NT) in 12m | 499 | 2009 | 0.013 (2.7) | 2.1 | — | — | **retain as warning flag**; event: −5.5% at 12m (n 83) |
| No auditor change (8-K 4.01) | 499 | 2009 | 0.004 (0.9) | −0.1 | — | — | reject |
| Low unrecognised tax benefits / assets | 449 | 2009 | −0.009 (−1.6) | −1.4 | −2.0 | −1.3 | reject |
| Falling tax valuation allowance | 353 | 2010 | −0.001 (−0.2) | 0.9 | −0.8 | +1.9 | reject |
| Rising effective tax rate | 364 | 2010 | −0.001 (−0.2) | −0.1 | 0.0 | −1.6 | reject |
| Deferred revenue growth / sales | 216 | 2010 | 0.027 (2.2); 2011–18 2.4, 2019+ 0.7 | 1.3 | −2.3 | −1.4 | investigate (software) |
| Pension discount rate vs industry; funded status / mcap | 23–33 | — | — | — | — | — | **insufficient coverage** (tags reported with dimensions) |
| Low short interest % shares | 481* | 2021-06 | 0.028 (1.6) | 1.7 | +1.8 | +2.4 | exploratory |
| Low days-to-cover | ~480* | 2021-06 | 0.044 (2.7) | 2.6 | +2.8 | **+6.4 (1.8)** | **investigate: SELL-side candidate** (66 months) |
| Falling short interest, 3m | 473* | 2021-09 | −0.006 (−0.7) | −0.8 | −0.4 | **+8.2 (2.8)** | investigate (SELL side only) |
| *Short interest n = median names per month from 2021-10 (no data before 2021-06). | | | | | | | |
| Segment margin divergence | — | — | — | — | — | — | **not testable**: company facts exclude segment dimensions |
| Readability, Item 1A, MD&A | — | — | — | — | — | — | not done: needs about 8,500 10-K texts (edgartools); next priority |
| Patent abandonment, customer hiring, supply chain, tariffs, options skew, ETF flows | — | — | — | — | — | — | no usable history (see A) |
| Insider activity | — | — | — | — | — | — | done in Phase D: cluster buys null in S&P 500 names |

## C. Pairwise interactions
Fama-MacBeth on centred ranks; t of the a×b term (halves 2011–18 / 2019–26).

| Interaction | a×b t | Halves | Verdict |
|---|---|---|---|
| Margin decline × receivables build | −2.6 | −2.1 / −1.6 | contrary: "both bad" names did *better* than v4 predicted (incr. t −2.1) → reject |
| Margin decline × inventory build | +1.9 | 0.6 / 2.1 | flagged names beat the universe by 2.7%/yr → reject |
| Cash conversion × inventory build | **−2.7** | −1.7 / −2.1 | cash conversion predicts more strongly among firms building inventory; consistent in both halves → **forward-test candidate (BH q 0.06)** |
| Accruals × receivables build | −0.4 | — | reject |
| SEC letters × accruals / × cash conversion | −0.3 / −0.2 | — | reject |
| Tax valuation allowance × cash conversion | 1.6 | 0.9 / 1.3 | reject |
| Earnings reaction × v4 score (confirm or contradict) | 0.1 | 1.2 / −0.9 | reject |
| Deferred revenue × cash conversion | −0.8 | — | reject |
| Momentum × size / low volatility / liquidity / earnings surprise / industry strength | −0.4 / −2.0 / −1.0 / 0.0 / −0.6 | — | reject (none consistent) |
| Short interest × weak fundamentals (inside SELL) | DTC +6.4%/yr (t 1.8); SI change +8.2%/yr (t 2.8) | 2021+ | investigate |
| Software backlog × cash conversion; semis inventory × margin | −0.5; −1.3 | — | reject (n 15–30) |
| Bank NPL × CET1; insurance reserves × investment risk; REIT NAV × refinancing; energy decline × capex; segments, readability, pension, patents, hiring, options, ETF flows | — | — | **not testable** with available point-in-time data |

## D. Industry-specific findings
Universe sizes, median names inside the S&P 500 since 2016: banks 23, insurers 29, REITs 28, software 30, semis 16,
energy 22. That gives too little power for anything but large effects.
- **Software revenue visibility is the only promising one:**
  - backlog (RPO) growth minus revenue growth: IC 0.094 (t 2.8), incremental t 2.65 (2019+ only, about 22 names);
  - deferred revenue growth: IC 0.068 (t 2.6), incremental t 1.8.
  → industry overlay candidate, exploratory.
- **Semis:** inventory growth below COGS growth: IC 0.062 (t 1.5), the hypothesised sign → underpowered.
- **Banks:** NPL change, provisions and allowance were not significant; CET1 coverage was insufficient.
- **Insurers:** loss and combined ratios had the right sign (t ~1.0); the prior-year development tag is unavailable.
- **REITs and energy:** no usable XBRL measures (NAV, cap rates, production, reserves).

## E. Market cap
Size thirds are thirds *of the S&P 500*: median caps $12.5bn, $29bn and $90bn. There are no microcaps.

| Third | IC (t) | Monthly dispersion | BUY CAGR / Sharpe / max DD | BUY − SELL (95% CI) | Spread, minus_100 delisting | Spread, liquid only | Size-specific model spread |
|---|---|---|---|---|---|---|---|
| Small | 0.019 (1.6) | 8.2% | 16.1% / 0.74 / −34.6% | 5.2% (2.2, 8.6) | 5.2% | 5.4% | 3.3% |
| Mid | 0.030 (2.5) | 7.2% | 14.0% / 0.74 / −26.7% | 2.5% (−1.8, 6.0) | 1.9% | 2.7% | 3.4% |
| Large | 0.024 (2.0) | 6.9% | 14.7% / 0.85 / −21.3% | 2.2% (−1.2, 5.4) | 2.2% | 2.3% | 1.4% |

- Small-third BUY lists trade a median **$95m a day**, so costs and capacity don't bind. Capacity at 5% of daily
  volume per name is about $220m traded per day.
- **The small-cap spread is genuine in the data but not extra information.** It reflects dispersion and risk.
- Separate size models are worse.
- Rule strength differs by size, as hypotheses for the forward test, not for re-weighting now:
  - issuance and shareholder yield work in the mid third (t 3.9, 2.9);
  - cheap × capex cut works in the large third (t 3.7);
  - FCF × accrual gain works in all three (t 2.7–2.9).

## F. Model comparison (equal weight, monthly, 2016-01 → 2026-11, 20% lists; S&P 500 TR: 15.0%, Sharpe 0.86, max DD −23.9%)

| Candidate | BUY CAGR | Sharpe | Max DD | BUY vs S&P | Net 25 bp vs S&P | SELL vs S&P | BUY − SELL (CI) | Spread Sharpe | Turnover | False-BUY rate |
|---|---|---|---|---|---|---|---|---|---|---|
| **Frozen v4 blend** | 15.5% | 0.82 | −27.1% | +0.6% | −0.8% | −3.5% | 4.1% (1.5, 7.2) | 0.77 | 0.48 | 0.189 |
| v3 rules | 15.9% | 0.82 | −29.9% | +1.1% | −0.1% | −3.6% | 4.7% (1.5, 8.0) | 0.88 | 0.41 | 0.196 |
| v4 ML | 14.3% | 0.74 | −24.0% | −0.3% | −2.0% | −3.1% | 2.8% (0.1, 5.6) | 0.47 | 0.57 | 0.196 |
| Separate BUY / SELL models | 15.7% | 0.73 | −33.9% | +1.4% | +0.1% | −3.0% | 4.4% (1.9, 7.4) | 0.92 | 0.43 | 0.233 |
| v4 BUY + SELL-model SELLs | 15.5% | 0.82 | −27.1% | +0.6% | −0.8% | −3.0% | 3.6% (0.7, 6.6) | 0.53 | 0.48 | 0.189 |
| Underperformance model only | 13.2% | 0.79 | **−22.4%** | −1.7% | −2.8% | +0.6% | −2.4% | — | 0.35 | **0.136** |
| Outperformance model only | 13.9% | 0.58 | −36.4% | +0.5% | −0.6% | −3.1% | 3.6% (−3.5, 12.1) | 0.25 | 0.38 | 0.281 |
| Two-stage (exclude top-20% danger) | 13.4% | 0.74 | −25.5% | −1.3% | −2.8% | −3.0% | 1.7% | 0.22 | 0.48 | 0.181 |
| Size-specific ML | 14.7% | 0.75 | −30.0% | +0.1% | −1.5% | −3.7% | 3.8% | 0.72 | 0.54 | 0.193 |
| Momentum off in high-vol states | 15.1% | 0.79 | −28.7% | +0.4% | −1.1% | −3.5% | 3.8% | 0.75 | 0.48 | 0.190 |
| No momentum | 14.9% | 0.77 | −29.5% | +0.2% | −1.2% | −3.0% | 3.2% | 0.59 | 0.48 | 0.193 |
| v4 + 20-point buffer | 15.7% | 0.82 | −27.8% | +0.9% | +0.2% | −3.0% | 3.9% (1.5, 6.3) | 0.72 | 0.23 | 0.194 |
| **v4 + 30-point buffer** | **16.1%** | **0.86** | −26.0% | **+1.2%** | **+0.6%** | −3.2% | 4.4% (2.0, 7.0) | 0.80 | **0.19** | 0.190 |
| v4 inverse-volatility weights | 14.6% | 0.82 | −25.2% | −0.3% | −1.9% | −3.5% | 3.2% | 0.54 | 0.53 | 0.189 |

**Reading:**
- "Probability of a bad (or good) outcome" models pick *volatile* stocks: their SELL lists don't underperform, and
  their BUY lists draw down hard.
- Low predicted downside gives the safest BUY list (lowest false-BUY rate, max DD below the S&P's) at the cost of
  return.
- None beats v4 / v3 rules on spread except "separate models", which buys it with a −34% drawdown.

## G. Year by year (net of 25 bp)

| Year | v4 BUY | v4 + 30-pt buffer | Separate models | Underperformance-model BUY | v4 SELL (gross) | S&P 500 TR |
|---|---|---|---|---|---|---|
| 2016 | 23.9% | 26.2% | 30.1% | 20.2% | 19.5% | 17.8% |
| 2017 | 18.4% | 21.0% | 19.0% | 19.2% | 16.1% | 21.8% |
| 2018 | −10.0% | −8.1% | −10.6% | −5.1% | −12.3% | −4.4% |
| 2019 | 26.6% | 26.9% | 28.3% | 27.6% | 31.1% | 31.5% |
| 2020 | 10.2% | 16.0% | 10.7% | 7.0% | 8.3% | 18.4% |
| 2021 | 35.7% | 33.5% | 36.7% | 26.4% | 29.2% | 28.7% |
| 2022 | −10.9% | −10.8% | −14.0% | −6.4% | −13.5% | −18.1% |
| 2023 | 17.0% | 17.4% | 18.9% | 9.4% | 13.0% | 26.3% |
| 2024 | 17.0% | 17.3% | 13.8% | 14.2% | 7.8% | 25.0% |
| 2025 | 12.4% | 14.7% | 14.0% | 9.6% | 18.0% | 17.9% |
| 2026 (to Nov) | 18.4% | 22.0% | 18.8% | 13.8% | 6.6% | 8.4% |

- The v4 BUY list beats the S&P in **4 of 11 years** (all variants: 4; underperformance model: 3).
- The v4 BUY list beats the SELL list in **9 of 11 years**.
- It lags in the mega-cap-led years (2019, 2020, 2023, 2024): the equal-weight drag again.

## H. Recommended architecture (research)
- **General ranking:** keep v4 / v3 rules unchanged. No new general feature qualified. Candidates for the next frozen
  test only: the cash conversion × inventory build interaction.
- **BUY model:** no separate BUY model. Positive signals (earnings surprise, announcement reaction, insider buying)
  added nothing beyond v4.
- **SELL model:** keep v4's bottom quintile and add a **warning overlay**: NT in the last 12 months or 8-K 4.02 in
  the last 24 months → never BUY, always flag. Short-interest days-to-cover (2021+) is a SELL-side candidate pending
  longer history.
- **Market-cap models:** none; one common model with size as an input (as v4).
- **Industry overlays:** software backlog / deferred revenue growth (exploratory); nothing for banks, insurers,
  REITs, energy or semis.
- **Portfolio layer:**
  - a turnover buffer (hold until outside the top 40–50%);
  - equal weight until market caps are repaired, then test index-aware weights (cap weight with SELL excluded and BUY
    overweighted) against a float-adjusted benchmark.
- **Expected returns:** don't show stock-level expected returns.
  - The realised slope is 0.31 overall, and *negative* within the BUY (−0.58) and SELL (−0.48) lists.
  - Shrunk forecasts have the same accuracy as a zero forecast (MSE 0.10787 vs 0.10787).
  - Show ranks and list-level history only (BUY list: +1.5% realised vs the universe over 12m; SELL: +0.1%).

## I. Production recommendation
**None of this is ready for production.** The most credible items are both low-complexity and economically obvious:
1. the turnover buffer, an implementation change that cut costs about 0.8%/yr in the backtest;
2. the late-filing / restatement warning flags.

Each should first run as a *separately frozen* forward test. That needs your approval, because freezing a new version
folder would be picked up automatically by the existing monthly scheduled task (`forward record` scores every version
folder). So I have **not** frozen anything.

## J. Next research priorities
1. **Repair market caps:** per-class share counts, float adjustment, outlier screen. Then re-test index-aware
   construction, the largest remaining lever for BUY vs the S&P 500.
2. **Approve or decline a research-v5 forward test:** v4 + 30-point buffer + warning overlay.
3. **Dimensional XBRL** (SEC Financial Statement and Notes data sets): unlocks segment-margin divergence, pension
   discount rates, insurer reserve development and bank CET1.
4. **10-K text through edgartools:** Item 1A change, length and readability vs peers (about 8,500 documents).
5. **Longer short-interest history** (exchange or FINRA archives before 2021) to validate days-to-cover on the SELL
   side.
6. **Software revenue-visibility overlay** with pre-2018 history.

### Rejected or closed (don't repeat)
- Working-capital deterioration and comment letters as SELL signals (contrary in this universe).
- Earnings surprise and announcement reaction.
- Tax footnotes.
- Conditional momentum (no state or interaction rescues it; dropping it costs 0.9% of spread).
- Separate size models.
- Event-probability BUY/SELL models.
- The two-stage danger filter.
- Inverse-volatility weights (lower drawdown, lower return).
- Buffer 10 vs 20 vs 30 (gross differences are noise).

### Data-quality issues found (recorded, not fixed in frozen code)
- 128 market-cap outliers from SEC share counts (39 names).
- Dual-class double counting.
- Both affect v4's size and valuation inputs only through ranks, for a handful of names.
