# Comprehensive alpha strategy discovery: assessment (2026-12-18)

This is a research assessment, as asked: "first deliver the research assessment and the Perplexity prompt".
- Nothing here was implemented into v4, the forward tests or production.
- The Perplexity prompt is in `claude/PERPLEXITY_DISCOVERY_PROMPT.md`.
- Evidence numbers come from Macro Compass's own tests where they exist. The files are linked; "lit." marks
  published evidence we have not reproduced.

## The key question

*What are we not currently doing that could give Macro Compass a genuine, persistent and defensible advantage?*

**Short answer.** On free data and an S&P 500-only universe, the obvious stock-selection ideas have now been tested
and mostly rejected, or are already in v4:
- quality, value, momentum, accruals and issuance;
- fundamental change;
- insider clusters;
- 8-K events, comment letters and working capital;
- macro regimes;
- portfolio construction.

A *defensible* edge is unlikely to come from another factor on the same data. It can come from three places:

1. **Better data in a less efficient universe.** Small and mid caps with real delisting returns (CRSP), and
   analyst-coverage gaps and revisions (I/B/E/S). Academic evidence for anomalies is 2–4× stronger outside the
   S&P 500, and our tests confirm large caps are close to efficient.
2. **Information that is slow to diffuse and hard to collect.** Item-level 8-K timing, 10-K text changes,
   industry operating data (FDIC, FDA, EIA, DOT) and supply-chain links. Collecting, cleaning and keeping these
   point-in-time is the moat, more than the model.
3. **Process discipline as an advantage.** Frozen forward tests, point-in-time macro, deflated Sharpe and PBO stop
   us adopting false positives, which is the most common way systematic funds lose money. This is already in place
   and should be kept.

Where conditional or macro timing ideas worked in our tests (small caps after wide credit spreads), the effect was
real but rare and weak in investable form. Treat it as an allocation tilt, not a core engine.

## 1–3. Strategy list, rationale and evidence

Status key:
- **In v4**: already used.
- **Frozen**: in a separate forward test.
- **Rejected**: tested by us, failed.
- **Watch**: real but not promotable.
- **Untested (data)**: needs data we lack.
- **Untested**: feasible now.

| # | Strategy | Rationale | Evidence (ours unless "lit.") | Status |
|---|---|---|---|---|
| **Equity factors** |||||
| 1 | Quality (ROA, gross profitability, accruals, cash conversion) | mispriced persistence of profitability | in v4; accruals change IC 0.019 (t 2.6), FCF conversion t 2.0 | In v4 |
| 2 | Net issuance / shareholder yield | managers time issuance | IC 0.036, t 3.8, Holm-significant | In v4 |
| 3 | Value (earnings yield, B/M, FCF yield) | risk or behavioural premium | weak in S&P 2010–26; industry-relative hurts value | In v4 (low weight) |
| 4 | Momentum 12-1, industry momentum | under-reaction | plain momentum lost after costs 2009–15 (54% turnover) | In v4 via ML |
| 5 | Low volatility / beta | leverage constraints | in v4 features; inverse vol weighting ≈ same Sharpe | In v4 |
| 6 | Fundamental change (Δmargin, Δearnings, ΔOCF) | under-reaction to improvement | composite IC 0.009 (t 1.0); margin and earnings change negative (DATA_INFRA §7) | Rejected |
| 7 | Earnings surprise / announcement drift | post-earnings drift | SUE IC ≈ 0; 62k 8-K 2.02 events, reaction t 0.8 (POST_V4) | Rejected (large caps) |
| 8 | Analyst revisions / recommendation changes | slow diffusion of forecasts | lit. strong, weaker in large caps | Untested (data: I/B/E/S) |
| **Market-neutral / long-short** |||||
| 9 | v4 long/short | spread between BUY and SELL lists | 6m L/S +2.1%/yr (t 2.7); beta-neutral EW book ≈ 0 | Exists (research) |
| 10 | Industry-neutral pairs / stat-arb | short-term mean reversion | needs daily data and costs; lit. decayed post-2005 | Untested |
| 11 | Short-side: low days-to-cover, falling short interest | informed short sellers | DTC IC 0.044 (t 2.7), SELL +6.4% (t 1.8), 2021+ only | Watch (66 months) |
| **Macro / cross-asset** |||||
| 12 | Small caps after wide credit spreads (SMB × credit) | financing constraints ease after spread peaks | t 3.8, survives controls; IWM−SPY t 2.05; v4 overlay +0.01 Sharpe | Watch |
| 13 | Growth/inflation regime rotation | business-cycle factor premia | OOS R² ≤ 0 for all factors (DATA_INFRA §9) | Rejected |
| 14 | Macro → industry rotation | sector sensitivity to macro | French 49 industries, best t 2.3, not Holm | Rejected |
| 15 | Cross-asset trend / carry (futures, FX) | time-series momentum, carry | lit. strong (1985+); outside the equity remit; needs futures data | Untested (data) |
| 16 | Fed policy surprises / curve | rate shocks reprice duration-sensitive equities | v4 IC × curve t −2.6, timing lowers IC OOS | Rejected |
| **Volatility / downside** |||||
| 17 | Vol targeting / drawdown control | volatility clustering | lower return, Sharpe not better OOS; PBO 0.82 (DATA_INFRA §12) | Rejected as alpha |
| 18 | Options skew / implied-vol spread / VRP | informed options trading | lit. IV-spread and skew predict returns | Untested (data: OptionMetrics) |
| 19 | Tail hedging (index puts, VIX) | crash insurance | ETF-only options history (sks-options) | Untested |
| **Event-driven** |||||
| 20 | Restatement / late-filing warning flags (8-K 4.02, NT) | accounting trouble under-priced | restatement IC 0.015 (t 2.9); NT event −5.5% at 12m (n 83) | Watch (warning flags) |
| 21 | 8-K item events (exec departures, material agreements, Reg FD) | slow reaction to filings | ZipLime 8-K set, acceptance timestamps, 2004+ | Untested (feasible now) |
| 22 | Index additions/deletions | price pressure | lit. effect shrank since 2010s; JB membership dates available | Untested (feasible now) |
| 23 | M&A target prediction / merger arb | deal premia | needs deal data (SDC/paid) | Untested (data) |
| 24 | Spin-offs | forced selling by index funds | lit. positive; EDGAR Form 10 identifies spins | Untested (feasible) |
| **Unconventional** |||||
| 25 | Information inefficiency: neglected stocks (low coverage) | limited attention | not testable on S&P (all covered) | Untested (data: I/B/E/S, CRSP) |
| 26 | 10-K text change ("lazy prices"), readability, risk-factor change | slow diffusion of text changes | lit. strong (Cohen-Malloy-Nguyen); ~8,500 10-Ks via edgartools | **Untested: top feasible priority** |
| 27 | Supply-chain momentum (customer → supplier) | slow diffusion along links | needs links (10-K customer disclosures, LLM extraction, paid) | Untested |
| 28 | Insider cluster buying, ownership, 13F crowding | informed trading / crowding | insider clusters null in S&P | Rejected (S&P); untested in small caps |
| 29 | Capital allocation / governance (buybacks, capex discipline, CEO turnover) | agency costs | issuance in v4; cheap × capex-cut t 3.9 (hypothesis only) | Partly in v4 |
| 30 | Microstructure (liquidity, turnover, overnight vs intraday) | liquidity premia | needs daily/intraday data; large-cap effect small | Untested |
| 31 | SEC comment letters | regulatory scrutiny | contrary sign (t −1.7) | Rejected |
| **Industry-specific** |||||
| 32 | Bank fragility (FDIC call reports) | funding fragility under-priced | 6m L/S +4.5% (t 1.9); timing by stress fails (DATA_INFRA §6) | **Frozen** bank-fragility-v1 |
| 33 | Biopharma goodwill / assets | acquisition overpayment | 6m L/S +12.8% (t 3.2), concentrated | **Frozen** biopharma-goodwill-v1 |
| 34 | Semis capex / R&D cycle | over-investment | exploratory | Watch |
| 35 | Software RPO / deferred revenue | forward revenue visibility | RPO IC 0.094 (t 2.8, 22 names); deferred revenue t 2.6 | Watch (small n) |
| 36 | Insurers (reserve development), REITs (occupancy), energy (decline curves), airlines (DOT load factors) | operating KPIs ahead of earnings | macro × specialist 0/24; operating data mostly unavailable | Untested (data) |
| **Conditional / interaction** |||||
| 37 | Factor × macro, industry partial pooling | time-varying premia | 1 of 12 nominal; τ² ≈ 0 | Rejected |
| 38 | Value × momentum, quality × value interactions | complementarity | all \|t\| ≤ 1.3 | Rejected |
| **Portfolio construction** |||||
| 39 | Inverse vol / ERC / HRP / minimum variance | diversification | DD −2 to −7 points, Sharpe ≈ EW | Optional risk preference |
| 40 | Buffer / turnover control | cost reduction | buffer reduces turnover without loss (earlier work) | Use when live |
| **Alternative data** |||||
| 41 | Job postings, web traffic, app data, card spend | real-time demand | free sets have no history (≤2025) | Untested (data, paid) |
| 42 | Patents (PatentsView), government contracts (USAspending), lobbying | innovation and political links | free, long history, needs company mapping | Untested (feasible, medium effort) |
| 43 | Clinical-trial readouts (ClinicalTrials.gov history) | biopharma catalysts | free; record history available | Untested (feasible) |

## 4. Unconventional opportunities: the most promising untested ones

1. **10-K/10-Q text changes** (#26).
   - Year-over-year similarity of risk factors and MD&A, plus new litigation or going-concern language.
   - Free (EDGAR), point-in-time by filing date, 2001+.
   - Published evidence is among the strongest for large caps, because the signal is slow, not small.
2. **8-K item events with acceptance timestamps** (#21): ZipLime, 3.68M events. Pre-register:
   - executive departures (5.02);
   - material impairments (2.06);
   - restatements (4.02);
   - delisting notices (3.01).
3. **Spin-offs and index deletions** (#22, #24): mechanical forced selling, identifiable point-in-time from EDGAR
   and Johnbrick.
4. **Patents and government contracts** (#42): slow-diffusing innovation and revenue information. Mapping to CIK is
   the work.

## 5. Industry-specific

- Two candidates are frozen (banks, biopharma). The next most testable are:
  - software forward revenue (RPO), once the sample is larger;
  - semis capex.
- The rest need operating data: NAIC, EIA well data, DOT T-100, ClinicalTrials.gov.
- The industry-heterogeneity test (τ² ≈ 0) says generic factors behave alike across industries. Industry alpha has
  to come from **industry-specific data**, not from re-weighting generic factors by industry.

## 6. Macro-conditioned strategies

- **Use:** credit-spread level for the small-cap tilt only (watchlist).
- **Do not use:**
  - growth/inflation quadrants, Markov regimes or macro → industry rotation: OOS R² ≤ 0;
  - stress-timing of the bank signal: it lowers the Sharpe.
- Reason: there are few independent episodes, and real-time detection is late (the Markov contraction state flags
  only 20% of negative-IP months).
- Conditional strategies need far more history than the 2009+ equity panel has. Any future test should use 1926+
  French or OpenSourceAP portfolio data first.

## 7. Portfolio construction

- Keep equal weight for v4.
- Inverse vol or ERC trims drawdown by 2–5 points at a similar Sharpe. That is a risk-preference choice for when a
  portfolio is run, not alpha.
- Vol targeting and drawdown overlays did not hold out of sample.
- A beta-neutral v4 book earns roughly zero, so the long-only BUY list's value is mostly market exposure plus a
  modest spread.

## 8–10. Data required, available, missing

| Need | Available now (free) | Missing | Paid / academic |
|---|---|---|---|
| Survivorship-free universe | S&P 500 2009+ (Johnbrick, 857 names); long S&P panel 1995+ | small/mid caps; delisting returns | CRSP |
| Point-in-time fundamentals | SEC XBRL 2009+ (filing dates) | pre-2009; segments | Compustat point-in-time; XBRL FS&N (free, dimensions) |
| Analyst data | — | estimates, revisions, coverage | I/B/E/S, FactSet, Zacks |
| Options / borrow | ETF options 2008+ | single-stock IV, skew, borrow fees | OptionMetrics, ORATS, securities-lending data |
| Short interest | FINRA 2021-06+ | before 2021 | exchange archives / vendors |
| Text | EDGAR full text (free) | parsed, cleaned corpus | (free via edgartools; effort only) |
| Events | ZipLime 8-K 2004+, EDGAR | M&A deal data | SDC / Refinitiv |
| Macro point-in-time | ALFRED store (49 series), French 1926+ | Philadelphia Fed real-time, SPF, GDPNow vintages, ISM | ISM (licence) |
| Credit | Moody's BAA−10Y 1986+ | ICE OAS history (FRED keeps 3 years) | ICE / Bloomberg |
| Industry operating data | FDIC, openFDA, XBRL KPIs | NAIC, EIA wells, DOT, CRE | NAIC, Green Street, RCA, Trepp, WSTS |

## 11. Priorities (value × feasibility)

1. **Confirm WRDS access via IE** (CRSP, Compustat, I/B/E/S, OptionMetrics) and the licence terms. This is the
   biggest unlock and costs nothing if access exists.
2. **10-K text-change signal** on the S&P panel (free; ~8,500 filings; pre-registered; one signal family).
3. **8-K item event study** (ZipLime) for 4–5 pre-registered item types.
4. **Spin-off and index-deletion** event tests (free, mechanical).
5. **Philadelphia Fed real-time data and SPF** into the point-in-time store; rebuild macro tests on as-published
   growth.
6. Only if WRDS is available: small-cap extension of v4 features, analyst revisions, neglected-stock tests,
   option-implied signals, delisting-safe SELL lists.
7. Run the Perplexity prompt, then audit what comes back with the same standards.

## 12. Perplexity prompt

See `claude/PERPLEXITY_DISCOVERY_PROMPT.md`. It has 14 separate searches, the required 12-column table, rules
against invented data or returns, and a final ranked list.

## 13. Implementation sequence (stages 1–6)

| Stage | Work | Gate to the next stage |
|---|---|---|
| 1 | Data: WRDS check; Perplexity results audited; free sources (text, 8-K, Philadelphia Fed) cached with provenance | point-in-time and survivorship verified per source |
| 2 | Pre-register hypotheses (≤5 per family) with expected sign, horizon and universe | written before seeing results |
| 3 | Single-signal tests: IC, legs, costs, survivors vs full, top-1% trim, sub-periods, Holm/BH | Holm p < 0.05 or t > 3 |
| 4 | Incremental to v4 (Fama-MacBeth vs v4 score) and deflated Sharpe / PBO across all trials | incremental t > 2.5; DSR > 0.9 |
| 5 | Freeze survivors in a separate forward test (as for the industry candidates) | ≥ 24 months of forward data |
| 6 | Formal approval decision; only then consider any v4 change | your explicit decision |

**Safeguards honoured:**
- v4 frozen.
- Forward tests and both scheduled tasks unchanged.
- No production, risk-limit, execution or IBKR change.
- No purchases.
