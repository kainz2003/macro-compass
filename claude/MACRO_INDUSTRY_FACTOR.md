# Industry candidates forward test and macro × industry × factor research (2026-12-18)

Research only. Frozen v4, its lists, its monthly scheduled task, production ranking, weights, risk limits, execution and databases are unchanged. Nothing is deployed and no orders are placed.

Results files:
- `claude/forward_test_industry/` (specs, baselines, lists);
- `claude/macro_industry_factor_results.json` (screen).

Code:
- `compass/hist/fwd_industry.py`, `compass/hist/macro_ixf.py`;
- tests in `tests/test_hist_fwd_industry.py` and `tests/test_hist_macro_ixf.py`.

## Part A. Two independent forward-test candidates

### Architecture
`candidate.record` (the v3/v4 task) writes lists for **every** folder in `claude/forward_test/` that has a `spec.json`. Adding the candidates there would have changed what the existing task does. So the candidates get:
- their own folder, `claude/forward_test_industry/`;
- their own module, `python -m compass.hist.fwd_industry record|track`;
- their own scheduled task, "Macro Compass industry candidates forward test (monthly)": 5th of each month, 19:17 UTC, first run 2027-01-05, pushes only that folder.

No shared infrastructure was modified. The one change to existing code is an optional `labels=` filter in `banks.lead_charters`, which defaults to the old behaviour. v4 lists are only read, for comparison.

### Frozen definitions (full text in each `spec.json`)

| | bank-fragility-v1 | biopharma-goodwill-v1 |
|---|---|---|
| Universe | S&P 500 commercial banks and thrifts mapped to a lead FDIC charter (13 names at freeze) | S&P 500 SIC 2834/2835/2836 (16 scored at freeze) |
| Score | SELL_FRAGILITY = mean of FUNDING (uninsured, brokered, FHLB, deposit-cost change), CREDIT (NPL change, 30-89 days past due, net charge-offs, CRE/equity, loan growth, reserve cover) and CAPITAL (TCE, tier 1, unrealised securities losses) signed ranks | rank of −(goodwill / total assets) |
| PIT | FDIC quarter usable from quarter end + 60 days; quarters older than 280 days are missing | XBRL filed before t; values whose period ended more than 550 days earlier are missing |
| Construction | top/bottom third, equal weight, 6-month buy-and-hold overlapping cohorts, industry-relative | same |
| Costs | 10 bp per side on traded notional; 30 bp/yr borrow (theoretical) | same |

Formation is at month end. The data run through 2026-11-30, and the first forward list is 2026-12-31.

Pass rule, stated before any forward data exist. After at least 24 forward lists, a candidate passes only if all three hold:
- 6-month net L/S Newey-West t ≥ 2;
- candidate coefficient given v4 t ≥ 2;
- the SELL third underperforms the industry.

A pass only makes a candidate eligible for a separate review.

### Identity and data checks done before freezing
- **Bank score reproduction.** On the JB panel it equals the tested long-panel score in every cell from 2012-02 onward. Between 2009 and 2012-01, four names (MTB, NCC, SOV, WB) differ only because JB membership history starts in 2009, which shortens the lead-charter lookback.
- **Biopharma AGN mapping.** The shared ticker→CIK map gave label AGN (Watson → Actavis → Allergan plc) the CIK of Allergan Inc, a different company it acquired in 2015. From 2015 to 2020 the tested data were stale Allergan Inc values. The frozen definition reads Watson/Actavis (CIK 884629), then Actavis plc/Allergan plc (CIK 1578845). This was the only biopharma cell difference (124 months).
- **Other shared-CIK labels** outside this universe: CB-201601/CB, JCI-201609/JCI, IR/TT, FOX-201903/FOX, MRK/SGP-200911. These affect earlier research, including v4's features. They are recorded, not changed.

### Historical baseline (in-sample: all examined before the freeze, so none of it is out-of-sample evidence)

**Bank fragility, 1997-2026.**
- 6-month net L/S: +4.5%/yr (t 1.94, Sharpe 0.37, max DD −54%). At 3 months: +5.8% (t 2.43). At 12 months: +3.3% (t 1.51).
- SELL third vs bank industry: −2.1%/yr. Down capture: BUY 0.91, SELL 1.05.
- Episodes:
  - GFC 2007-09: +91% L/S;
  - 2009-12 recovery: −39%;
  - 2020: +11%;
  - 2023 regional-bank stress: +12%.
- By PIT credit state:
  - stress and widening: +7.1%/yr (t 1.5);
  - recovery (spreads high but narrowing): +0.2%;
  - calm: +6.2% (t 2.3).
  - Widening vs narrowing differ by nothing (Welch t −0.13). The signal does **not** work only in credit stress, and it gives back gains in recoveries.
- As a long-only risk overlay:
  - EW banks: Sharpe 0.36, max DD −81%;
  - banks excluding the SELL third: Sharpe 0.40, max DD −77%;
  - excluding SELL only when spreads widen: Sharpe 0.38.
  - The improvement is small and comes from the permanent tilt, not from timing.
- vs v4 inside banks 2016+:
  - SF +8.3% (t 2.84) vs v4 +4.3% (t 1.58);
  - Fama-MacBeth with both: SF t 2.93, v4 t 1.12;
  - equal blend +7.9%, DD −12%.
- One of 116 tests; does not survive Holm or BH.

**Biopharma goodwill, 2010-2026.**
- 6-month net L/S: as tested +12.2% (t 3.07); corrected +12.8% (t 3.23, Sharpe 0.82, max DD −17%). At 12 months: +13.8% (t 2.92).
- Legs: BUY +6.9%/yr, SELL −6.5%/yr vs industry. Down capture: BUY 0.94, SELL 1.23.
- **Concentration:**
  - excluding 2022-23: +9.8% (t 2.39);
  - also excluding 2026: +5.7% (t 2.11);
  - 2026 (+80%) is driven largely by one BUY name, MRNA (+138% in 6 months).
- What it is:
  - goodwill growth, 12-month acquisition jumps and the change in goodwill/assets do not predict returns (t 0.3, 1.0, 0.8);
  - the level survives controlling for acquisition jumps (t 3.3);
  - high-goodwill names have more impairments 18 months later (21% vs 6% with charges > 0.5% of assets, t 3.3).
- Splits:
  - smaller half +18.6% (t 2.9), larger half +4.6% (t 1.3);
  - profitable names +8.6% (t 3.1); loss-making names too few to test (median 2);
  - SIC 2834 pharma +9.8% (t 2.3); 2835/2836 only 4 names.
- vs v4 2016+:
  - goodwill +19.3% (t 3.31) vs v4 +10.1% (t 2.18);
  - Fama-MacBeth: goodwill t 4.8, v4 t 1.3;
  - rank correlation with v4: 0.06.
- Best of 116 tests, but Holm p 0.25 and BH q 0.14: not significant after correction.

**Semis capex/R&D:** not frozen. It stays an exploratory watchlist signal (INDUSTRY_ALPHA.md).

### Forward results
None yet. The first list will be formed at 2026-12-31 and recorded on 2027-01-05. `tracking_latest.json` will hold:
- per-list 1/3/6-month BUY, SELL and industry returns;
- L/S;
- v4 in the same universe;
- the monthly incremental regression;
- for banks, results by credit state and downside figures.

### Data quality and implementation limits
- The FDIC API serves amended Call Reports, not first-filed vintages. Lists are recorded in real time; late lists are flagged.
- Universes are small: about 13 banks and 16 biopharma names, so thirds of 4-6 names. Single names dominate months.
- Shorts are theoretical. Borrow is an assumption, and recalls and bans (financials, Sep-Oct 2008) are not modelled. Capacity was about $200m per leg in 2016.

## Part B. Macro regime × industry × factor interactions (stage-1 screen)

### Design
- **Hypotheses:** 49 economically motivated, written down before running; no search. Each is tested in a level and a 6-month-transition version.
- **Inputs:** PIT macro states known at each month end:
  - FRED market series from the next business day;
  - first releases with publication dates (ALFRED) for CPI, payrolls, unemployment, NFCI, IP (re-basing windows blanked), SLOOS C&I tightening, C&I loans, M2, Michigan sentiment, manufacturing new orders;
  - all standardised on expanding windows.
- **Unit:** the monthly rank IC of a signal inside its universe, regressed on the macro state (Newey-West). Industry-level tests regress French-49 industry-minus-market returns.
- **Validation:** walk-forward forecasts from 60 months (OOS R², timed vs static signal), and Holm/BH over the whole family. Industry-specific slopes are pooled with random effects to ask whether interactions differ by industry beyond noise.
- **Not repeated:** the earlier macro lab already found regime timing of French factors (E2) and macro → industry forecasts (E4) null.

### Results

| Family | Tests | Nominal \|t\| ≥ 2 | Survive Holm / BH |
|---|---|---|---|
| Banks: signal × rates, curve, SLOOS, spreads, unemployment, credit growth (1997+) | 20 | 0 | 0 |
| Insurers, REITs, energy, semis, biopharma × macro (2010+) | 30 | 0 | 0 |
| General factors × macro (S&P 2010+) | 24 | 1 (capex intensity × IP change, t 2.4) | 0 |
| v4 IC × macro (2016+) | 10 | 2 (curve level/change, t −2.1/−2.6) | 0 |
| French industries × macro (1975+) | 14 | 1 (Oil × CPI change, t 2.3; Oil × CPI level and Insurance × 10y change t 1.99) | 0 |
| **All** | **90** (98 written; 8 had too little data: SLOOS and new-orders histories, biopharma debt growth, v4 × IP) | 4 | **0** |

- Only 43 of 82 directional tests have the expected sign, which is chance level.
- Random-effects pooling across about 12 industries finds no between-industry heterogeneity: τ² ≈ 0 and Q not significant in 11 of 12 factor hypotheses. Industry-specific macro interactions are not supported. Pooled, low volatility × rising unemployment is t 3.5, but the industries share one macro series, so that pooled t is overstated and it is not in the corrected family.
- Walk-forward OOS R² is negative for almost every test. The v4 × curve result has OOS R² +0.04, but timing by it *lowers* IC (timed − static t −2.1).
- **Regime sample sizes:**
  - 2016+ gives 11-21 months of v4 history per growth/inflation regime;
  - 1997+ gives 25-61 months per regime;
  - regimes last about 3 months on average.
  - Separate per-regime models are not supportable, and none were built.
- **Bank fragility by regime:** positive in every regime (+5.7% to +13.2%/yr), consistent with an unconditional signal. **Biopharma goodwill by regime:** negative in recession-signal and slowdown months (−5.3%, −1.9%), positive otherwise. With a few dozen months per state since 2010, this is only descriptive.

### Neglected small caps (§6): what can and cannot be tested
- **Security level: not testable** with the data we have. The universe is the S&P 500 only. There is no analyst coverage (I/B/E/S), institutional ownership (13F history) or small-cap borrow/liquidity history, and Tiingo is limited and shared with production.
- Questions 10-14 therefore cannot be answered at the security level. CRSP plus I/B/E/S via WRDS (the user's own access) and the SEC 13F data sets are the sources needed. They are recorded as gaps; no proxy was substituted.
- **Portfolio level (Fama-French SMB, 1975+), 16 tests:**
  - SMB after **high credit spreads** (BAA−10y level, expanding z): b = +0.45%/month per σ, t 3.84. It survives Holm both in its family and across all 106 tests (p ≈ 1e-4).
  - Lowest tercile of spreads: SMB −3.3%/yr; highest tercile: +7.2%/yr.
  - Holds in 1975-99 (t 2.8) and 2000-26 (t 3.0), and excluding the 2001-02, 2009 and 2020 rebounds (t 3.6).
  - Walk-forward OOS R² +2.0% per month.
  - As a timing rule it is weaker: timed − static t 1.6.
  - Inside the S&P 500 (smaller half minus larger half, 2010+) the same test is t 1.8, OOS R² +0.3%: same direction, not significant.
  - This is a known allocation effect (the size premium is earned after spreads are wide), not small-cap mispricing or security selection.

### Answers to the 15 questions
1. **Industries favoured by conditions:** no robust forecasting relation. Oil after rising inflation is nominally positive (t 2.0-2.3, OOS R² +0.9%) but does not survive correction. The E4 macro → industry null stands.
2. **Factors by environment:** no factor's IC depends credibly on the macro state. Inside banks, fragility works in all states.
3. **Interactions adding value:** none survive multiple-testing control or walk-forward.
4. **Transitions vs static regimes:** neither is informative. Of the 4 nominal hits, 3 are transitions and 1 is a level, out of 45 tests each.
5. **Improve BUY:** none. 6. **Improve SELL:** none. 7. **L/S spreads:** not improved. 8. **Sharpe or drawdown:** not improved by conditioning. The bank SELL-exclusion overlay improves them slightly as a permanent tilt.
9. **Walk-forward:** OOS R² is negative for almost all interaction tests. The exception is portfolio-level size × credit spreads (+2%).
10-12. **Neglected small caps, sources of mispricing, strongest candidates by industry:** not testable with S&P-only data (see above). Not answered rather than proxied.
13. **Fundamental research beyond screening:** within the six industries, industry-specific fundamentals beat generic factors only for biopharma goodwill and bank fragility, and neither survives family-wide correction (INDUSTRY_ALPHA.md). Both are now in a clean forward test.
14. **Macro amplifying small-cap effects:** at portfolio level, yes. Wide credit spreads precede small-cap outperformance, robust across sub-periods. Security-level mispricing was not testable.
15. **Inclusion in a future candidate:** no macro-conditioned or combined framework qualifies. The only credible new result is a size-tilt allocation rule, which is outside v4's security-selection scope and weak inside the S&P 500. It is recorded as a watchlist hypothesis. A forward test would need a separate decision and a defined implementable vehicle (e.g. an S&P smaller-half tilt); it was not frozen here.

### Data gaps recorded
- No point-in-time PMI/ISM (licensed). Manufacturing new orders were used instead, but first-release 12-month growth exists only from 2016; SLOOS first releases only from 2010.
- No earnings-revision or economic-surprise history (I/B/E/S, Citi surprise indices).
- No fiscal-impulse series was tested.
- Memory prices, cat-loss and reinsurance pricing, cap-rate and forward commodity-curve histories are not available point-in-time.
- No small-cap security data (above).
