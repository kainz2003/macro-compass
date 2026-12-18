# Industry-specific alpha discovery (research only)

Status: research only. Nothing here changes production ranking, the frozen v4 model (`4d57328`), its forward test
(`claude/forward_test/`) or the monthly scheduled task. No orders, no deployment, no paper monitoring.
Code: `compass/hist/banks.py`, `compass/hist/industry.py`, `compass/hist/specialist.py`; tests `tests/test_hist_industry.py`.
Numbers: `claude/industry_alpha_results.json`. Raw vendor data stays in `HIST_DIR` (FDIC `fdic/`, openFDA `fda/`, WTI `macro/`).

## Answer first

No industry produced a long/short that survives multiple testing. 116 primary tests were registered (6-month net long/short,
Newey-West t). The best has Holm p = 0.25 and BH q = 0.14. The a priori cross-industry portfolio (each industry's
pre-specified ALL composite, equal risk) earned **−0.7%/yr** with Sharpe −0.15 over 2012-2026.

Three pre-specified *sell-side* composites are worth keeping as hypotheses:

| | 6m L/S net | t | Sharpe | What drives it |
|---|---|---|---|---|
| Banks, regulatory fragility (FDIC Call Report, 1997-2026) | +4.5%/yr | 1.9 | 0.37 | Pays in crises (2007 +38%, 2008 +25%, 2023 +12%), loses in recoveries (2010-12) |
| Biopharma sell score | +6.4%/yr | 2.4 | 0.45 | Max drawdown −23%; driven by acquisitive, goodwill-heavy companies |
| Semis sell score (capex and inventory) | +8.3%/yr | 1.8 | 0.44 | Only about 5 names per leg |

Inside energy and biopharma, frozen v4 is already the better selector over 2016-2026. In banks the reverse holds: the FDIC
fragility score beats v4 (+8.3% vs +4.3%/yr), and Fama-MacBeth regressions show it is incremental to v4 (t = 2.9).

The opacity / small-company thesis is not supported in general. Smaller names gave more alpha only in biopharma; in banks
and energy the larger half was better.

## 1. Method (common to all industries)

- **Universe**: S&P 500 members on each date (Johnbrick, survivorship-free), split by industry.
  - Banks use the 1995+ long panel, so 2008 failures and mergers are included.
  - The other industries use the 2009+ panel with SEC XBRL values, usable the day after filing.
- **Industry-neutral**: every comparison is inside one industry. BUY = top third, SELL = bottom third by score. The
  benchmark is the industry's own equal-weight return under the same construction.
- **Portfolios**: overlapping cohorts (a new cohort each month, held h = 3/6/12/24 months).
  - Each cohort is equal or inverse-volatility weighted at formation, then held **buy-and-hold** (see the bug fixed in §9).
  - A name with no return (an exit) leaves the cohort and its value moves to the survivors. Missing returns are never zeros.
  - Delistings: the panel's last price is the main case. A −30% terminal stress for unresolved exits was also tested
    (banks: fragility still +4.2%/yr, t 1.85).
- **Costs**: 10 bp per side on traded notional, plus 30 bp/yr borrow on the short leg.
  - The borrow cost is **theoretical**: there is no historical borrow-fee data.
  - The SEC banned shorting of financial stocks from 19 Sep to 8 Oct 2008, so part of the 2008 bank short leg could not
    have been implemented.
- **Beta**: each long/short is regressed on the market (equal-weight S&P) and on the industry minus market. Bank
  fragility's market beta is about 0 and its industry beta −0.13; its alpha equals its mean.
- **Comparison with v4**: frozen research-v4 blend scores, ranked inside the industry on identical dates, 2016+.
  Architecture E = average of the v4 rank and the specialist rank. Fama-MacBeth: rank of 6-month return on the v4 rank,
  the specialist rank and their product.
- **Signs**: every signal's sign was fixed before testing, and sign reversals are reported as failures, never flipped.
  Groups and composites are equal-weight means of signed within-industry ranks, also fixed in advance.
- **Multiple testing**: Holm and BH over all 116 tests.

## 2. Data built, and the gaps

| Need | What was used | Status |
|---|---|---|
| Bank regulatory data | FDIC BankFind API, Call Report fields, 1995Q1-2026Q3, banks ≥ $1bn | Built: 127 quarters, 91,706 bank rows, 64 fields |
| Bank → S&P identity | Charters' top-tier holding company per quarter (RSSDHCR), mapped to 69 reviewed S&P labels | Built (§3.1) |
| Insurer reserves / Schedule P | XBRL prior-year development tag | **Gap**: tag in use only about 2008-2012 (14% coverage). NAIC Schedule P not free; CAS research data covers 1988-97 only |
| Catastrophe exposure, reinsurance detail | none free and point-in-time | **Gap** |
| REIT NAV, cap rates, occupancy, property type | none free and point-in-time | **Gap**. Today's cap rates not used, as the brief requires |
| Energy reserves, decline rates, hedging | XBRL reserves tag mixes units (barrels/cubic feet) | **Gap** for the model. WTI (FRED) used for oil beta |
| Memory prices | repo data covers 2025-26 only | **Gap** |
| FDA events | openFDA Drugs@FDA bulk (original approvals) | Built, but **look-ahead biased**: the sponsor is today's holder. Exploratory only |
| Patent cliffs | Orange Book omits expired patents | **Not point-in-time**; not used |
| Analyst estimates | none | **Gap**. I/B/E/S via WRDS (e.g. through IE Business School) would need your own access. Current estimates were *not* substituted |
| Options, borrow fees, ownership | none free historically | **Gap** (shorts labelled theoretical) |

New repositories audited this phase are listed in the handover (§2i). None supplied usable point-in-time data beyond
FDIC/FFIEC-style bank panels: mplosser/bankpanel builds the same Call Report and FR Y-9C panels from raw files.

## 3. Banks (highest priority; 1997-2026, median 19 core names)

### 3.1 Data and identity

- **Lead charter per quarter**:
  - Each S&P label maps to the largest bank charter whose top-tier holding company matches a reviewed name rule that
    quarter.
  - Charters with no holding company match by name (thrifts before 2011; First Republic, Signature, Zions after 2018).
  - Ambiguous mergers are pinned to fixed RSSD IDs. Examples: Chemical/Chase (JPM), NationsBank/BankAmerica (BAC),
    Firstar/U.S. Bancorp (USB), Norwest/Wells Fargo (WFC), First Union/Wachovia.
- **Label panel**: the sum over every charter under that holding company.
- **Coverage**:
  - 69 labels, 3,824 label-quarters, of which 41 are carried. Example of a carried case: M&T 2003-10, when Allied Irish
    Banks was the top-tier holder.
  - Real gaps: Citigroup before the 1998 Travelers merger, and Countrywide before 2002 (no bank yet).
- **Subtypes**: commercial 48, thrift 9, custody 5, card 6.
  - Pre-2000 labels with no Wikipedia name were named from the ticker by the analyst, then confirmed by FDIC name and
    membership end date. Example: BBI-199801 = Barnett Banks.
- **Point in time**: a quarter is used only from the first month end at or after quarter end + 60 days. The API serves
  current (possibly amended) values, which is a recorded limitation.

### 3.2 BUY/SELL signals and composites (core banks, 6m net L/S, 1997-2026)

| Signal or composite | L/S net | t | Note |
|---|---|---|---|
| **SELL_FRAGILITY** (funding + credit + capital) | +4.5% | 1.94 | Sharpe 0.37, Sortino 0.58, max DD −54%. 3m: +5.8% (t 2.4). 12m: +3.3%. 24m: +1.5% |
| brokered deposits / deposits (−) | +3.7% | 1.4 | |
| deposit cost (−) | +3.9% | 1.5 | |
| loan growth (−) | +3.5% | 1.2 | |
| ALL composite | +2.5% | 0.9 | |
| BUY_STRENGTH (credit + capital + profit) | ≈0 | | Profitability (ROA, ROE, NIM) points the wrong way |
| **deposit growth (+)** | −4.8% | −2.1 | Sign reversed: fast deposit growth underperforms |
| uninsured share (−) | −2.9% | −0.9 | Wrong sign on its own |

- **BUY vs SELL legs** (fragility): BUY beats the industry by 3.0%/yr; SELL lags by 2.1%/yr.
- **Interactions** (Fama-MacBeth, 7 pre-specified):
  - Only loan growth × CRE concentration is nominally significant (product term t −2.3); not after multiple testing.
  - ROA × capital: t −1.8. Uninsured × unrealised losses, NPL change × reserve cover, capital × NPL, deposit cost change ×
    long assets, wholesale funding × deposit outflow: all |t| < 1.
- **Volatility control**: the fragility score is uncorrelated with trailing volatility (Spearman 0.03). Neutralising on
  volatility leaves +4.0%/yr (t 1.75), so it is not a volatility pick.

### 3.3 Architectures (banks)

| Architecture | Sample | 6m L/S net | t | Sharpe | Max DD |
|---|---|---|---|---|---|
| A: v4 inside banks | 2016+ | +4.3% | 1.6 | 0.46 | −21% |
| B: ALL composite | 2016+ | +6.4% | 1.8 | 0.53 | −20% |
| B: SELL_FRAGILITY | 2016+ | **+8.3%** | **2.8** | **0.77** | −21% |
| C: long BUY_STRENGTH / short SELL_FRAGILITY | 1997+ | +1.5% | 0.7 | 0.13 | |
| C: same | 2016+ | +5.4% | 2.0 | 0.54 | |
| D: walk-forward LightGBM (pooled across subtypes, monotone) | 2003+ | +2.5% | 0.9 | 0.19 | −62% |
| D: same | 2016+ | +8.3% | 3.0 | 0.86 | −12% |
| E: v4 + ALL | 2016+ | +7.9% | 2.4 | 0.68 | −13% |
| E: v4 + fragility | 2016+ | +7.9% | 2.8 | 0.75 | −12% |
| G: fragility, larger half by bank assets | 1997+ | +8.8% | 3.0 | 0.49 | −27% |
| G: fragility, smaller half | 1997+ | +0.9% | 0.2 | 0.05 | −85% |

- **Increment over v4**: Fama-MacBeth 2016+ with v4 rank and fragility rank together gives fragility t 2.9 and v4 t 1.1.
  With the ALL composite: v4 t 3.8, ALL t 2.9, product −2.3.
- **Annual fragility L/S**:

| Year | 1997 | 1998 | 1999 | 2000 | 2001 | 2002 | 2003 | 2004 | 2005 | 2006 |
|---|---|---|---|---|---|---|---|---|---|---|
| % | −7.9 | 8.5 | 13.8 | 15.0 | −12.1 | 0.4 | −1.7 | 5.7 | 1.8 | −1.7 |

| Year | 2007 | 2008 | 2009 | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 |
|---|---|---|---|---|---|---|---|---|---|---|
| % | 38.1 | 24.8 | −1.4 | −8.8 | −13.9 | −12.5 | 2.8 | −5.1 | −3.0 | 12.9 |

| Year | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| % | 8.6 | −1.7 | 2.9 | 10.5 | 9.5 | 8.2 | 12.0 | 4.1 | 15.7 | 4.7 |

- **Feasibility**: turnover 7% one-way per month; median $ADV of held names $186m; about $200m per leg at 50% of the
  smallest name's daily volume.
- **Credibility**: moderate. The economic story is coherent: fragility shorts pay in funding and credit stress and give
  back in recoveries. The 2016+ strength is a subsample, and the full-sample t is 1.9. The larger-half result rests on
  about 3 names per leg.

## 4. Insurance (P&C 13 labels + life 9; median 17 names; 2010-2026)

- **Results**:
  - Nothing works. ALL +2.2% (t 0.6), SELL +2.3% (t 0.6), BUY ≈0.
  - Reserve development: +9.2% (t 0.9) on 14% coverage only, so not testable.
  - Combined ratio +2.6% (t 0.6); leverage +3.3% (t 0.8).
  - v4 inside insurers also ≈0 (2016+: −0.4%). Large and small halves are both insignificant.
- **Annual ALL**: swings of −20% to +42% (2011, 2013, 2015).
- **Why it fails**: the information-advantage data (Schedule P triangles, catastrophe exposure, reinsurance) is not
  available point in time for free, and the XBRL underwriting ratios are coarse.
- **Recommendation**: no long/short. Revisit only with NAIC/Schedule P data.

## 5. REITs (median 28 names; 2010-2026)

- **Results**:
  - Nothing works. ALL −1.6% (t −0.6), SELL −1.9%.
  - Asset growth has the **wrong sign** (−5.8%, t −2.2): fast-growing REITs outperformed. Debt growth has 6% coverage.
  - v4 inside REITs is also negative (−1.7%).
- **Why it fails**: NAV, cap rates, occupancy and property type are not available point in time, and generic balance-sheet
  ratios do not separate REITs.
- **Recommendation**: no long/short.

## 6. Energy (median 31 names: upstream 24, services 16, refining/integrated 10, midstream 8; 2010-2026)

- **Results**:
  - Specialist composites are negative. ALL −5.9% (t −1.4); 2016+ −9.8%.
  - Revenue growth is **strongly reversed** (−10.6%, t −3.0): high-growth producers underperformed, consistent with
    commodity mean reversion.
  - Oil beta × leverage −3.2% (t −0.9); capex/D&A ≈0; shareholder yield +4.3% (t 1.1).
  - **v4 inside energy works**: 2016+ +7.0%/yr, t 2.1, Sharpe 0.61, max DD −23%.
  - The smaller half is strongly negative (−11.8%), so there is no small-name advantage.
- **Recommendation**: use v4 inside energy rather than these specialist signals. Without reserve, decline-rate and hedging
  data, the thesis is untested rather than rejected.

## 7. Semiconductors (median 15 names; 2010-2026)

- **SELL_SCORE (inventory cycle + investment)**:
  - +8.3%/yr (t 1.8), Sharpe 0.44, max DD −39%.
  - Inverse-volatility version: +9.8% (t 2.7, Sharpe 0.60).
  - 24m: +11.4% (t 2.4). 2016+: +11.5% (t 2.05, Sharpe 0.61).
  - Its drivers are capital intensity (−) at +9.5% (t 1.6) and R&D intensity (+) at +10.4% (t 1.5).
- **Valuation is reversed**: earnings yield −10%, FCF yield −9.6%. Cheap semis were value traps.
- **ALL composite**: +3.6% (t 0.7).
- **v4 inside semis**: 2016+ −3.2%. Fama-MacBeth increment of ALL over v4: t 1.1.
- **Credibility**: low to moderate. About 5 names per leg, annual results from −30% to +49%, and AI-era 2024-25 years
  dominate.
- **Recommendation**: watch-list hypothesis only.

## 8. Biopharma (median 19 names; 2010-2026)

- **SELL_SCORE (balance sheet + quality)**:
  - +6.4%/yr (t 2.4), Sharpe 0.45, Sortino 0.72, max DD −23%.
  - Stable across horizons: 3m t 2.2, 12m t 2.4, 24m t 2.5. 2016+: +7.3% (t 2.0).
  - The SELL leg lags the industry by 5.0%/yr.
- **Main driver**: goodwill/assets (−) at **+12.2% (t 3.1, Sharpe 0.79, max DD −17%)**. Acquisitive pharma underperformed.
  It is the best single test in the programme, but Holm p = 0.25.
- **FDA approvals (NME count)**: wrong sign (−5%, t −1.8) and look-ahead biased; rejected.
- **ALL composite**: +0.5%.
- **v4 inside biopharma is strong**: 2016+ +10.5%, t 2.4, Sharpe 0.67. Fama-MacBeth: v4 t 4.0; ALL t 2.2, product −2.6.
- **Size**: the smaller half is better (+12.5%, t 2.0 vs −0.2%), the only industry consistent with the opacity thesis.
- **Recommendation**: freeze the biopharma goodwill/balance-sheet sell overlay as a research forward test alongside v4,
  if wanted (needs your approval).

## 9. Bugs found and fixed during this phase

1. **Cohort rebalancing artefact**: rebalancing to equal weight inside each cohort every month kept buying back collapsed
   names trading as pennies over the counter. That made long horizons spuriously negative (24m 2020s cohorts −70%/yr).
   Cohorts are now buy-and-hold, and results match a direct forward-return check at every horizon (3/6/12/24m).
2. **Four-quarter changes matched by row position**: they now use the exact quarter four quarters earlier; covered by a
   test.
3. **Year-to-date flows**: they are de-cumulated only when the prior quarter is on file. Banks entering at the $1bn cut
   get no fabricated flow; covered by a test.

## 10. Consolidated table (pre-specified ALL composite unless noted; 6m horizon; net of costs)

| Industry | BUY excess | SELL underperformance | Long/short | Sharpe | Max DD | Incremental vs v4 (2016+) |
|---|---|---|---|---|---|---|
| Banks, ALL (1997+) | +0.7% | −2.5% | +2.5% (t 0.9) | 0.18 | −54% | FM t 2.9 (ALL); E +7.9% vs A +4.3% |
| Banks, SELL_FRAGILITY (1997+) | +3.0% | −2.1% | +4.5% (t 1.9) | 0.37 | −54% | FM t 2.9; +8.3% vs +4.3% |
| Insurers | +1.8% | −1.0% | +2.2% (t 0.6) | 0.16 | −32% | none (FM t −1.3) |
| REITs | −0.5% | +0.4% | −1.6% (t −0.6) | −0.14 | −57% | none |
| Energy | −1.9% | +3.3% | −5.9% (t −1.4) | −0.41 | −76% | negative; v4 alone +7.0% |
| Semis, ALL | +2.7% | −1.8% | +3.6% (t 0.7) | 0.19 | −64% | FM t 1.1 |
| Semis, SELL_SCORE | +5.1% | −4.0% | +8.3% (t 1.8) | 0.44 | −39% | 2016+ +11.5% vs v4 −3.2% |
| Biopharma, ALL | +0.4% | −0.6% | +0.5% (t 0.1) | 0.03 | −61% | FM t 2.2, but E < A |
| Biopharma, SELL_SCORE | +2.0% | −5.0% | +6.4% (t 2.4) | 0.45 | −23% | 2016+ +7.3% vs v4 +10.5% |
| **Combined, equal risk (2012+)** | | | **−0.7%** | −0.15 | −20% | v4-within-industry combined +1.8% (Sharpe 0.37) |

**Correlations** between industry long/shorts are −0.17 to +0.18, so they diversify, but there is little to diversify.

## 11. Rankings (1 = best)

| Criterion | Ranking |
|---|---|
| Long/short strength (best pre-specified composite) | Semis SELL > Biopharma SELL > Banks fragility > Insurers > REITs > Energy |
| Statistical reliability | Biopharma (t 2.4, stable across horizons) > Banks (t 1.9, 30 years) > Semis (t 1.8) > Insurers > REITs > Energy |
| Sharpe | Biopharma 0.45 ≈ Semis 0.44 > Banks 0.37 > Insurers 0.16 > REITs < 0 > Energy < 0 |
| Drawdown control | Biopharma −23% > Insurers −32% > Semis −39% > Banks −54% > REITs −57% > Energy −76% |
| Increment over v4 | Banks (clear) > Semis (v4 fails there) > Biopharma (FM yes, portfolio no) > Insurers = REITs (neither works) > Energy (v4 better) |
| Data quality / point in time | Banks (regulatory, 30 years) > Biopharma ≈ Semis ≈ Energy (XBRL) > Insurers (reserve tags vanish) > REITs |
| Capacity / feasibility | Energy > REITs > Semis ≈ Biopharma ≈ Banks (about $200m per leg) > Insurers ($130m) |
| Support for the information-advantage thesis | Banks (regulatory data, large names) > Biopharma (small half) > others (none) |

## 12. Recommendations

1. **Do not build an industry long/short book.** Nothing survives multiple testing, and the a priori combined portfolio
   is flat.
2. **Candidate research overlays**, each needing a separate forward test and your formal approval before any use:
   - banks: FDIC fragility as a SELL warning inside banks;
   - biopharma: goodwill/balance-sheet SELL screen;
   - semis: capex/R&D SELL screen.
   These would be added to v4 BUY/SELL lists, not run as stand-alone shorts.
3. **Keep v4 as the selector in energy and biopharma.** It already ranks well inside those industries.
4. **Data that could change the answer**:
   - I/B/E/S through WRDS (your access);
   - NAIC Schedule P for insurers;
   - REIT NAV/cap-rate history;
   - historical borrow fees.
   None was purchased or substituted.

## 13. Rejected hypotheses (log)

- Bank profitability as a BUY signal (wrong sign); uninsured-deposit share alone (wrong sign); deposit growth as strength
  (reversed, t −2.1).
- Six of the seven bank interactions.
- Insurer underwriting composites; REIT balance-sheet and value composites (asset growth reversed).
- Energy capital discipline, value and oil-beta × leverage (revenue growth reversed, t −3.0).
- Semis valuation (value trap).
- Biopharma FDA approval counts (reversed and look-ahead biased).
- Within-bank LightGBM over the long sample (+2.5%, t 0.9).
- The combined cross-industry portfolio.
