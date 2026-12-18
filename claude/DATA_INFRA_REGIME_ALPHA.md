# Data infrastructure, macro regimes, equity alpha and portfolio construction (2026-12-18)

**Research only.** Nothing here changes any of the following:
- frozen v3/v4;
- the forward tests or their universes;
- the two scheduled tasks;
- production ranking, risk limits, execution or IBKR.

All new code is isolated:
- `compass/hist/pitstore.py` (point-in-time macro store);
- `compass/hist/alpha_lab.py` (HAC regression, walk-forward, deflated Sharpe, PBO);
- tests `tests/test_hist_pitstore.py` and `tests/test_hist_alpha_lab.py` (8 passed).

Numbers come from `claude/data_infra_alpha_results.json`.

## Answer to the final question

**Better point-in-time data and the survivorship-free 2009+ panel did not reveal a new repeatable stock-selection
edge beyond frozen v4. They did confirm one economically explained allocation effect: small caps after wide credit
spreads. That effect is too weak in investable form to add measurable value to v4 over 2016–2026.**

- **Fundamental change (margins, earnings, cash conversion, accruals, share issuance).** The claimed result does
  not reproduce on the 2010–2026 S&P panel.
  - The core composite IC is 0.009 (t 1.0) at 6 months.
  - Margin and earnings change on their own are slightly *negative*.
  - It adds nothing to v4 (incremental t −0.5).
  - Only net share issuance survives multiple testing (IC 0.036, t 3.8, Holm p 0.003); v4 already uses it.
- **SMB after wide credit spreads.** It reproduces independently: t 3.8 at 1 month, 4.2 at 6 months, and it
  survives factor controls.
  - Investable small-cap ETFs capture only about a third of it (IWM−SPY t 2.05; walk-forward OOS R² +0.5%).
  - A v4 overlay changes the 2016–2026 Sharpe by +0.01 to +0.02, which is noise.
  - It stays a watchlist allocation hypothesis. It is not a v4 change.
- **Regimes.** Growth × inflation, continuous and Markov-switching regimes do not predict next-month factor returns
  out of sample (OOS R² ≤ 0 for the market, HML and UMD).
  - Only credit-based states move SMB, which is the same finding as above.
- **Bank stress timing** (your question). The point-in-time evidence says no. Turning the bank-fragility signal off
  or on by visible stress lowered the Sharpe ratio in every version tested (§6).
- **Portfolio construction.** Inverse vol, ERC, HRP and minimum variance cut drawdown by 2–7 points but did not
  raise the Sharpe ratio out of sample.
  - Probability of backtest overfitting (PBO) is 0.82 across the 9 variants: picking the in-sample best is
    unreliable.
  - Equal weight stays the default.

What would change the answer is **data we do not have** (§13): CRSP delisting returns and small caps, I/B/E/S
revisions, options-implied measures and borrow costs. These are the binding constraints, not modelling.

## 1. Repository and source audit (Part 2)

New sources were cloned file-list-only or queried. None was purchased.

| Resource | What it really is | History / point-in-time | Licence | Verdict |
|---|---|---|---|---|
| mortada/fredapi | FRED/ALFRED client | vintages via API | Apache-2.0 | duplicate of our client; reference only |
| PolicyEngine/macro | modelling platform; `data/vintages` are its own recent snapshots | not historical vintages | MIT | **reject as data** |
| OpenSourceAP/CrossSection (+ openassetpricing) | ~200 predictor portfolio returns 1926+ (free); firm signals keyed by CRSP PERMNO | portfolio returns usable; firm level needs CRSP | GPL-2 (code) | **use as evidence benchmark** |
| pandas-datareader | FRED/French loaders | no vintages | BSD | duplicate |
| CME-FedWatch (tjdwls101010) | scraper of *current* FedWatch; archived; buggy versions yanked | none | MIT | reject |
| stir-dashboard | needs paid ZQ/SR3 settlements | — | none | method only |
| sofr-implied-fed-path | README only | — | — | reject |
| delisting-hazard | competing-risks Cox on CRSP | needs CRSP | MIT | method reference for a failure-risk SELL score |
| WaybackMachineStockScraper | archived Yahoo pages | patchy, unadjusted | none | last-resort cross-check |
| pystock-data | 2015–2019 snapshots, dead | — | — | reject |
| us_stocks | ~2.8k *current* tickers | survivorship (no SIVB/LEH) | none | reject |
| Stooq | free daily OHLC incl. some delisted | unadjusted for dividends | ToS | not a delisting-return source |
| HF ZipLime/sec-8k-events | 1.76M 8-Ks, 3.68M item events, 2004-08+ | `knowledge_date` from EDGAR acceptance | Apache-2.0 | **use** (event studies) |
| secfeed-mcp | hosted, paid key | — | — | reject (EDGAR is free) |
| bdc-private-credit-pipeline | BDC iXBRL loan schedules | ~2019+ | none | hypothesis-grade private-credit proxy |
| DoltHub options | clone/API returned nothing | unverified | — | not usable now |
| OFR short-term funding monitor | API works (repo, MMF, NY Fed rates) | OFR FSI is re-estimated (revised) | public | usable for funding stress; FSI not strict point-in-time |
| NY Fed markets API | SOFR/EFFR/OBFR | SOFR from 2018-04 | public | usable |
| ICE BofA OAS on FRED | HY, IG, CCC | **FRED now serves only 2023-12+** | ICE terms | cannot support history; use Moody's BAA−10Y |
| NCREIF, WSTS, Green Street, RCA, Trepp | property, semis, CRE data | — | paid | not purchased |

Earlier verdicts stand:
- Johnbrick: adopted.
- macrotrace and tidyfinance: duplicates.
- French: integrated.
- DBnomics: latest values only.
- edgartools: tool.
- FINRA short interest: 2021-06+ only.
- etf-flows: 2026 only.
- sks-options: ETFs only.
- FDIC: used.
- openFDA: look-ahead in approval dates.

Not examined: the REIT folder of risk-quant-ml-lab.

## 2–4. Point-in-time macro store (Parts 3–4)

**Design** (`compass/hist/pitstore.py`):
- One parquet file per series under `HIST_DIR/pitstore/` (not in git), plus a JSON metadata file with:
  - provider, title, units, frequency and seasonal adjustment;
  - FRED last-updated date and retrieval time;
  - vintage counts, uncertain rows, missing values;
  - revision and re-basing flags.
- Columns:
  - `obs_date`, `value`;
  - `realtime_start`, `realtime_end`;
  - `release_number` (1 = first release);
  - `available_from`, `availability_basis`, `uncertain`.
- Availability rules:
  - ALFRED vintage series are usable from `realtime_start` + 1 business day. This is conservative: release times
    are not stored.
  - Market series are usable at observation date + 1 business day.
  - First vintages more than 400 days after the observation are backfilled history. They are flagged `uncertain`,
    never treated as a real release.
- Queries:
  - `asof(sid, t)`: the series as seen at t;
  - `first_release`;
  - `latest_known`;
  - `panel(sids, dates)`;
  - `growth_asof`: growth taken within one vintage, so re-basing cannot leak in.
  - Missing values are never filled.
- Tests:
  - the release day itself is not yet usable;
  - adding future vintages leaves past as-of values unchanged;
  - no filling of missing values;
  - growth is taken within a single vintage.

**Inventory: 49 series ingested, 0 failures.**

| Group | Series (first ALFRED vintage) | Point-in-time quality |
|---|---|---|
| Growth | GDPC1, GDP (1991-12); INDPRO, PAYEMS, UNRATE, HOUST, PI (1970); PCEC96 (1979); OPHNFB, PNFI (1970); RSAFS (2001); CES0500000003 (2011); ICSA (2009); NEWORDER (1997) | true vintages; earlier history flagged backfilled |
| Inflation | CPIAUCSL (1972), CPILFESL (1996), PCEPI and PCEPILFE (2000), MICH (1999) | true vintages; PCE revisions are large (median abs 0.3 log points across re-basings) |
| Sentiment / recession | UMCSENT (1998), RECPROUSM156N (2012) | vintages; the recession probability is model-revised |
| Credit / lending | DRTSCILM, DRTSCIS, DRSDCILM (SLOOS, vintages 2010+, data 1990+); BUSLOANS (1996) | vintages from 2010; earlier SLOOS values flagged |
| Money / Fed | M2SL (1980), WALCL (2011), WRESBAL (2004) | vintages; WRESBAL has a units re-basing (flagged; use within-vintage changes) |
| Financial conditions | NFCI, ANFCI (data 1971+, vintages 2011+), STLFSI4 | **revised by construction**: stored as current vintage plus `uncertain`; strict NFCI first releases from 2011 remain in `macro.load()` |
| Market (not versioned) | BAA10Y (1986), DGS10/2/3MO, DFF, DFII10, T10YIE, T5YIE (2003), VIXCLS (1990), DCPF1M/3M (1997), EFFR (2000), OBFR (2016), SOFR (2018), DCOILWTICO (1986) | known at observation + 1 business day; not revised in practice |
| Credit spreads (ICE) | BAMLH0A0HYM2, BAMLC0A0CM, BAMLH0A3HYC | **2023-12+ only** on FRED; not usable historically |

**Validation.**
- GDP 2008 Q3:
  - advance 2008-10-30, usable 10-31;
  - second 11-25; third 12-23;
  - annual revisions 2009-07 and 2010-07 (release numbers 4–5).
- PAYEMS September 2008: 137,318 thousand, then 137,139, then 137,020. These match the published revisions.
- UNRATE: as of 2020-04-30 the last known month was March (4.4%); April (14.7%) became visible only after the
  May 8 release.
- CPI 12-month growth matches the older first-release panel: correlation 0.999, median gap 0.05 points.
- **Finding for earlier work: IP growth.**
  - The older panel (`macro_lab`) builds 12-month growth from each month's *own first release*, mixing vintages.
    The store uses one vintage, which is what was actually published.
  - The two agree only loosely: correlation 0.72; 95th-percentile gap 10 points around re-basings.
  - Example: June 2023 was −2.6% in the older panel; the figure published then was +0.2%.
  - Earlier E-series and regime results that used `ip_g12` are point-in-time but not "as published". None of them
    supported a live rule, so no conclusion changes. New work should use `growth_asof`.

**Gaps.**
- Release *times* (pre-open vs post-close) are not stored. The +1 business day rule covers this.
- Missing sources:
  - Philadelphia Fed Real-Time Data Set and the Survey of Professional Forecasters (free; next to add);
  - Atlanta Fed GDPNow vintages;
  - ISM PMI (licensed; FRED dropped it);
  - FOMC communication dates.

## 5. Survivorship-free equity panel (Part 5)

Johnbrick S&P 500 membership with the price waterfall (Tiingo, yfinance, cross-checks):

| Item | Claimed | Verified |
|---|---|---|
| Companies ever in the index | ~870 | **857** (503 current, 354 removed) |
| Decision dates | 190 | **215** month ends 2009-01 to 2026-11 (189 used in IC tests from 2010) |
| Members per month | — | ~503 |
| Member-months | — | 107,590; **24** without a next-month return (6 in 2016, 0–3 in other years) |
| Names with price verdicts | — | 857 of 857 |

Exits (242 with exit dates):

| Type | Count | Treatment |
|---|---|---|
| Still listed after leaving the index | 112 | observed prices |
| Cash acquisition | 81 | last price; the deal price is *inferred*, not verified |
| Stock acquisition | 57 | **unresolved**: exchange ratio not applied |
| Unknown exit | 41 | **unresolved** |
| Exit after the test horizon | 62 | observed |
| Ticker change | 1 | linked |

- No CRSP delisting returns are observed.
- Observed, inferred and unresolved cases are kept separate (`resolution`: n/a 174, inferred 81, unresolved 57,
  successor-linked 42). Nothing is imputed as a 0% return.
- Earlier sensitivities that set unresolved exits to −30% or −100% did not change any conclusion.
- **Survivors-only vs full panel** for the fundamental-change composite at 6 months: IC +0.009 with delisted names
  and −0.004 survivors-only. Survivorship moves the IC by about 0.013, about the size of the signal itself.
- **Not available:** CRSP (preferred) is not licensed. The panel is S&P 500 only, so it cannot test small-cap
  security selection.

## 6. Bank stress: "wouldn't we know when it's in stress and sell, otherwise buy?" (your question)

Test: bank-fragility long/short (fragile banks short vs robust banks long), 1998+. Every state was known at t−1
from point-in-time BAA−10Y spreads and the bank index.

| Rule | Sharpe | Max drawdown |
|---|---|---|
| Always on | **0.40** | −54% |
| On only when spreads are widening | 0.25 | −43% |
| On only when spreads are above the 80th percentile | 0.05 (worse than always on; 90% CI of the difference −0.67 to −0.10) | −33% |
| Off in a bank bear market | 0.38 | −33% |
| Flip long-fragile in recovery | 0.29 | −51% |
| Scaled by spread percentile | 0.22 | −70% |
| Short leg only, always | 0.32 | −32% |
| Short leg only, when widening | 0.16 | −28% |

Your interpretation is reasonable in principle: fragile banks *do* fall in crises. But conditioning failed, for
four reasons:
1. **Visible stress lags the repricing.** In the global financial crisis, widening spreads were first flagged
   2006-09, the high-spread state 2008-02 and the bear state 2007-12. The bank index peaked 2007-01. Much of the
   gain came before "high stress" was knowable.
2. **The signal also earns in calm periods.** Post-2013 it made +6.1%/yr, and switching off forfeits that.
3. **Recoveries are not identifiable in real time.** The 2009–12 losses (−39%) were spread across calm, widening
   (2011 euro crisis) and recovering states.
4. **Few independent episodes.** There were 9 high-spread spells and 12 bear spells since 1998, too few to fit a
   switch.

The distinction in the pasted answer matters:
- *Identifying* stress after the fact is easy.
- *Forecasting* it, or timing the *transition*, is what makes money, and the point-in-time data does not support
  it.

The FDIC 60-day reporting lag makes this worse: the fragility measure itself is 2–5 months old when stress arrives.

## 7. Fundamental-change research (Part 6)

- Data: 33 industry-ranked features on the Johnbrick panel, monthly 2010-01 to 2026-11 (189 months).
- IC: rank IC with Newey-West t.
- Portfolios: terciles, 10 bp per side, 30 bp/yr borrow.

**Reproduction of "changes in margins and earnings, IC ≈ +0.044, t ≈ 2.6": not reproduced.** The closest record in
earlier work is *low days-to-cover* (IC 0.044, t 2.7; incremental t 2.6; 2021+ only). That figure is probably what
was being remembered.

| Feature (6-month IC) | IC | t | Holm p |
|---|---|---|---|
| Net share issuance (lower = better) | **0.036** | **3.78** | **0.003** |
| Δ accruals (improving) | 0.019 | 2.61 | 0.15 |
| Shareholder yield | 0.036 | 2.27 | 0.35 |
| FCF conversion | 0.019 | 2.00 | 0.64 |
| Δ operating margin | −0.013 | −0.98 | 1 |
| Δ ROA | −0.014 | −1.16 | 1 |
| Earnings momentum (3-month) | −0.006 | −0.48 | 1 |
| Δ OCF / assets | −0.002 | −0.18 | 1 |

**Core score** = average industry rank of Δmargin, ΔROA, ΔOCF, Δaccruals and issuance.

| Horizon | IC | t |
|---|---|---|
| 1 month | 0.003 | 0.7 |
| 3 months | 0.005 | 0.7 |
| 6 months | 0.009 | 1.0 |
| 12 months | 0.018 | 1.8 |

- The "margins + earnings" composite alone: IC −0.016 (t −1.1).
- **Robustness** (6-month IC):
  - top 1% returns removed: 0.010;
  - survivors only: −0.004;
  - size terciles: small 0.012, mid 0.011, large 0.005 (all t < 1);
  - 2010–17: 0.012; 2018–26: 0.008.
  - By industry, Shops (t 3.4) and Manufacturing (t 2.3) are nominal hits among 11 industries, which is what chance
    produces. Not pursued.
- **Long and short legs (6-month cohorts):**
  - long leg vs universe: +0.6%/yr (t 1.0);
  - short leg: the sell tercile *beat* the universe by 0.2%/yr (wrong direction);
  - long/short net: −0.5%/yr.
  - For comparison, v4 over the same window: buy +1.5%/yr (t 3.7), sell −1.3%/yr (t −2.8), long/short +2.1%/yr
    (t 2.7).
- **Incremental to v4:** t −0.5. Rank correlation with v4 is 0.32.
- **Deflated Sharpe** of the core long/short across 17 trials: 0.01.
- **Verdict.** Reject the fundamental-change composite as a new model. Issuance and accrual change are already in
  v4. Separate long and short models are not justified: neither leg is significant.

## 8. SMB after wide credit spreads (Part 8)

**Independent reproduction** (numpy Newey-West written from scratch; French SMB 1975+; Moody's BAA−GS10 expanding
z-score known at t).

| Horizon | t |
|---|---|
| 1 month | **3.84** (4.25 with an extra month of lag) |
| 3 months | 4.35 |
| 6 months | 4.21 |
| 12 months | 3.97 (effective N ≈ 50) |
| 24 months | 3.52 (effective N ≈ 24) |

**Functional form:**
- expanding percentile: t 3.96 (OOS R² +2.1%);
- rolling 120-month percentile: t 4.13 (OOS R² +2.3%);
- absolute level: t 2.82 (OOS R² +1.0%).
- The effect sits in the extreme top quintile: >80th percentile t 3.28; 50th–80th percentile t 0.76. The quadratic
  term is not significant.
- Widening-spread and Sahm-rule interactions: not significant.

**Specificity and controls:**
- Credit predicts no other factor: Mkt t 0.5, HML −0.6, RMW 0.2, CMA 1.1, UMD −1.4.
- SMB net of expanding FF5 + UMD loadings: t 3.87.
- Controlling for past 12-month factor returns: t 2.95.
- Sub-periods: 1975–89 t 1.5; 1990–2007 t 3.0; 2008–26 t 2.7.
- Spread terciles: low −3.3%/yr, high +7.2%/yr.

**Investability** (next-month spread regressed on the credit z-score):

| Pair | Months | t | When spreads are extreme | Otherwise | Walk-forward OOS R² |
|---|---|---|---|---|---|
| IWM − SPY | 318 | 2.05 | +6.2%/yr | −3.5%/yr | +0.5% |
| IJR − SPY | — | 1.75 | +7.8%/yr | — | — |
| Russell 2000 − S&P 500 (price) | 470 | 2.62 | +7.8%/yr | — | −2.0% |
| S&P 600 − S&P 500 (price) | — | 2.32 | +8.5%/yr | — | −2.3% |

**v4 overlay, 2016–2026** (research only; frozen v4 untouched; IWM−SPY sleeve; 10 bp per leg):

| Variant | Sharpe | Max drawdown |
|---|---|---|
| v4 baseline | 0.963 | −27.0% |
| + static 25% | 0.85 | −29.7% |
| + conditional (z > 0) | 0.915 | — |
| + nonlinear (>80th percentile; average tilt 3%) | 0.975 | −27.0% |
| + symmetric | 0.972 | −29.7% |
| + risk-adjusted | 0.979 | −27.9% |

- Differences are within noise: the extreme-spread state was rare after 2016.
- **Verdict.** Real and economically explained (small-firm financing constraints ease after spread peaks), but it is
  an allocation signal with only a few independent episodes.
- Keep it on the watchlist and as a candidate for a separate, frozen forward test of the IWM−SPY sleeve if
  approved. Do not add it to v4.

## 9. Macro regimes and transitions (Part 7)

Data: point-in-time monthly panel 1965–2026; next-month French factor returns. Regimes use expanding thresholds
only. Markov-switching models are refit each January on data to date and use *filtered* probabilities, never
smoothed.

| Scheme | States | Transitions | Smallest state | Significant HAC states | OOS R² (Mkt, SMB, HML, UMD) |
|---|---|---|---|---|---|
| Growth × inflation quadrants | 4 | 65 | G+I+ only 6 months | none | −1.6%, −0.2%, −1.3%, −0.3% |
| Credit stress (>80th percentile) | 2 | 48 | 323 months | SMB t 2.8, CMA 2.1 | −0.0%, **+0.5%**, −0.9%, −0.3% |
| Hierarchical (credit, then quadrant) | 5 | 82 | 6 months | SMB −2.9 / −2.7 (non-stress quadrants) | −0.9%, **+0.8%**, −1.7%, −0.1% |
| Continuous composite terciles | 3 | 62 | 112 months | SMB 3.6 / 3.4 | −1.6%, +1.2%, +1.1%, −1.1% |
| Markov switching on IP growth (filtered) | 2 | 30 | 88 months (15 spells) | none | +0.3%, −1.1%, +0.0%, −0.1% |

- Regimes are detected late. The real-time Markov "contraction" state covered only 20% of months with negative
  12-month IP growth.
- The market does better after contraction months (+17%/yr vs +6%) but not significantly.
- Every significant cell involves SMB and credit: the same effect as §8, seen again.
- Growth and inflation regimes carry no out-of-sample information about factor returns.
- Earlier result, unchanged: v4 has only 11–21 months per regime since 2016, too few for regime-specific models.

## 10. Industry × macro × factor with partial pooling (Part 9)

The stage-1 screen (49026cb, `MACRO_INDUSTRY_FACTOR.md`) is unchanged:
- 0 of 20 macro × bank tests;
- 0 of 24 specialist tests;
- 1 nominal hit of 12 factor × macro tests;
- industry random-effects variance τ² ≈ 0.

Partial pooling therefore shrinks every industry to the common estimate. There is no heterogeneity to exploit.

## 11. Industry-specific data (Part 10)

- In use: FDIC call reports (banks), XBRL (biopharma goodwill, insurers, REITs, semis, software RPO and deferred
  revenue).
- Free, not yet ingested:
  - NAIC (insurers): partly paid;
  - EIA (energy);
  - DOT T-100 (airlines);
  - ClinicalTrials.gov history (biopharma readouts);
  - USPTO PatentsView.
- Paid: Green Street, RCA, Trepp, NCREIF, WSTS.
- Frozen candidates: bank-fragility-v1 and biopharma-goodwill-v1 (separate forward test, first run 2027-01-05).

## 12. Portfolio construction and downside (Part 11)

Test: v4 BUY list (blend4 top 20%, ~100 names), monthly, 10 bp on traded weight.
- Covariance: 36 months, shrunk 50% toward the diagonal.
- Thresholds chosen on 2016–2020 only, then tested on 2021–2026.

| Variant | CAGR (all) | Sharpe (all) | Max DD (all) | Sharpe (test) | Max DD (test) | Excess vs SPY (test) |
|---|---|---|---|---|---|---|
| Equal weight (EW) | 14.7% | 0.92 | −27.1% | 0.99 | −19.2% | +1.4% |
| Inverse volatility | 14.2% | 0.95 | −24.9% | 1.00 | −17.9% | +0.7% |
| Equal risk contribution | 13.5% | 0.96 | −22.6% | 0.99 | −16.8% | +0.0% |
| HRP | 12.9% | 0.96 | −20.2% | 0.93 | −16.9% | −1.1% |
| Minimum variance (5% cap) | 12.6% | 0.96 | −20.7% | 0.93 | −14.7% | −1.4% |
| EW + vol target (10%, no leverage; chosen in train) | 9.2% | 0.85 | −18.1% | 0.95 | −13.1% | −4.2% |
| EW + drawdown overlay (half exposure below −10%; chosen in train) | 12.9% | 0.93 | −19.0% | 0.94 | −18.5% | −0.8% |
| EW, 50% beta hedge | 7.1% | 0.74 | −17.4% | 0.87 | −7.9% | −5.4% |
| EW, beta neutral | −0.7% | −0.06 | −25.4% | 0.18 | −18.6% | −12.3% |
| SPY | 14.9% | 1.01 | −23.9% | 0.93 | −23.9% | — |

- Test-period Sharpe differences vs EW, 90% block-bootstrap CIs:
  - inverse vol: −0.05 to +0.04;
  - minimum variance: −0.27 to +0.10;
  - vol target: −0.21 to +0.09;
  - drawdown overlay: −0.18 to +0.01.
- Every CI includes zero, except that drawdown improvements are significant for inverse vol, minimum variance and
  the vol target.
- PBO across the 9 variants: **0.82**. Deflated Sharpe of the best: 0.89 (21 trials).
- **Verdict.**
  - Risk-based weights trade return for smaller drawdowns at a roughly constant Sharpe.
  - The drawdown overlay did not hold up out of sample.
  - The beta-neutral book shows that v4's edge over the universe is small relative to market exposure.
  - Keep EW for v4. Inverse vol or ERC is a reasonable *risk preference* choice, not alpha.

## 13. Validation standards (Part 12) and data-gap inventory (Part 13)

**What the current data can and cannot meet:**

| Standard | Status |
|---|---|
| ≥120 out-of-sample months | v4 has ~131 months (2016+); industry candidates have none yet (forward from 2026-12) |
| ≥500 names | the S&P panel has ~503; small caps are not available |
| Delisted names | included; 98 exits unresolved (stock deals, unknown) |
| With/without top 1% returns | done for fundamental change |
| Deflated Sharpe, PBO, HAC, effective N | implemented (`alpha_lab`) and reported above |
| Regime and transition counts | reported (§9) |

**Gaps:**

| Category | Gap | Free route | Paid / academic route |
|---|---|---|---|
| A. Universe | small caps; delisting returns; pre-2009 index membership | Stooq / SEC (partial); OpenSourceAP portfolio returns | **CRSP** (WRDS) |
| B. Fundamentals | as-first-reported history before 2009; segments | XBRL FS&N data sets (dimensions) | **Compustat** point-in-time (WRDS) |
| C. Expectations | analyst estimates and revisions, recommendations | none credible | **I/B/E/S** (WRDS), FactSet |
| D. Market microstructure | options IV/skew; borrow fees; short interest before 2021 | DoltHub (unverified), SEC FTD files | **OptionMetrics** (WRDS), ORATS, securities-lending vendors |
| E. Macro / industry | Philadelphia Fed real-time set, SPF, GDPNow vintages, ISM; credit ratings; CRE | Philadelphia Fed, Atlanta Fed (free) | Moody's, S&P, Fitch ratings; Green Street, RCA, Trepp |

**WRDS via IE Business School.** If you have IE credentials and IE subscribes, CRSP, Compustat, I/B/E/S and
OptionMetrics would close gaps A–D. The licence normally restricts use to academic research. Check whether the
terms allow your use before anything flows into Macro Compass. **No subscriptions or purchases were made.**

## 14. Experimental comparisons vs frozen v4 (Part 14)

Each idea was tested **separately** against v4, as required. None was combined.

| Candidate | Increment over v4 | Status |
|---|---|---|
| Fundamental-change composite | incremental t −0.5 | reject |
| SMB credit overlay (IWM−SPY) | Sharpe +0.01 to +0.02 (noise) | watchlist; separate forward test only if approved |
| Risk-based weighting (inverse vol, ERC, HRP, minimum variance) | drawdown −2 to −7 points, Sharpe ≈ equal | optional risk preference |
| Vol target, drawdown overlay | lower return; not robust out of sample | reject |
| Beta hedge | lowers drawdown; Sharpe falls | reject as alpha |
| Regime-conditional models | OOS R² ≤ 0 | reject |
| Bank-stress timing of the fragility signal | every switch lowers the Sharpe | reject; keep the always-on frozen candidate |
| Bank-fragility-v1, biopharma-goodwill-v1 | in forward test | unchanged; evaluated only on forward data |

## 15. Recommendations (Part 15)

1. **No promotion.** Keep v4 frozen. No candidate here passes the bar (independent OOS, significance after
   correction, economic increment).
2. **Highest-value next step is data, not models.** Confirm whether IE's WRDS access covers CRSP, Compustat,
   I/B/E/S and OptionMetrics, and whether the licence permits this use.
   - CRSP and I/B/E/S together unlock tests that are untestable today: small-cap neglect, revision momentum,
     delisting-safe SELL lists.
3. Add the free Philadelphia Fed real-time data and SPF to the store. Use `growth_asof` in future macro work.
4. Use ZipLime 8-K events (acceptance timestamps) for a pre-registered event study of the restatement and late-filing
   flags, which v4 does not use.
5. If you approve: a separate research-only forward test of the IWM−SPY credit sleeve, frozen now. It would need
   its own decision; nothing has been scheduled.

## 16. Failures and limits

- NFCI, ANFCI and STLFSI4 full-vintage downloads time out on FRED. They are stored as revised series and flagged.
- ICE OAS is limited to 3 years on FRED.
- The first ingest pass failed with HTTP 400 on daily market series: they exceed ALFRED's vintage-date cap. Fixed by
  fetching the current vintage only, which is correct for unrevised series.
- The ERC solver was rewritten after a fixed-point iteration failed to converge. Final: Spinu's convex form.
- The Markov labelling bug (regimes labelled from transition probabilities) was found and fixed before reporting.
- Kipperlenny/sec-8k-event-study and DoltHub options could not be retrieved.
- The fundamental-change test uses only the 2010+ S&P sample. XBRL fundamentals do not exist before 2009, so there
  is no long-history check.
