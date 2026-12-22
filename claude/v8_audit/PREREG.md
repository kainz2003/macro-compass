# v8_audit pre-registration (2026-12-22, committed before any new run)
Research only. Frozen v4, the forward test and scheduled tasks are untouched. No new scheduled task. Specs are proposals only. Nothing will be called validated. Ledger enters at 3,816 (+ patterns_v2 unknown).

## 1. Windows
| Id | Data | Status |
|---|---|---|
| R1 | S&P 500, 1996-01 to 2009-12, proxy score | development (spent in v7) |
| X2 | S&P 500, 2010-07 to 2015-12 | development (spent) |
| X3 | S&P 500, 2016-01 to 2024-11 | development (spent) |
| R2, R3 | top-500 1963-95; mid caps 1996-2024 | spent in v7; used only for audit recomputation and C5 break-tests |
| **H1** | S&P 500, 2025-12 to 2026-11, own price panel | holdout. 12 months: reported, cannot decide a tier |
| **H2** | mid caps (cap rank 501-1500), 1963-07 to 1995-12 | holdout, never opened |
| **H3** | small caps (cap rank 1501-3000), 1996-01 to 2024-11 | holdout, never opened; needs a new cube |

Holdouts are opened once, together, after candidates are frozen in writing. **Months after the v7 freeze (2026-12-22): zero exist.** The requested post-freeze test cannot be run; H1 is the nearest substitute (frozen v4 and v5-A were built with some of these months; C5 was not).

## 2. Tier rule (numeric, frozen)
Delta = candidate minus T3, net of 3 bp, same months, same score family.
- **LEAD:** over R1, X2, X3 the same metric (active return or Sharpe) is better in >= 2 of 3 eras, its mean over the 3 eras is >= +0.5%/yr or >= +0.05, and max drawdown is never worse than T3 by more than 3 points.
- **CANDIDATE:** a LEAD, frozen in writing, that repeats this on H2 and H3 (better in both, same minimum mean, same drawdown limit).
- **WATCHLIST:** a LEAD that is not confirmed or not sent. **NO IMPROVEMENT:** the rest.
- A candidate that fails a red-team attack is demoted.
- Selection for confirmation: LEADs computable from EDGAR and prices, ranked by minimum over eras of delta Sharpe, best per family, at most 5 leads in total and at most 3 final candidates. A LEAD must also beat C5 on mean delta Sharpe to be sent as an "improvement of C5".
- Reported, not gates: paired block-bootstrap 90% CI, deflated Sharpe at the cumulative count, placebo percentiles, Benjamini-Hochberg q.
- IC-type screens: lead = same sign in >= 2 eras, BH q <= 0.10 inside its family, and |t| above the 90th percentile of shuffled placebos.

## 3. Conflicts noted
1. This drawdown limit is stricter than v7's. C5 was 6 points worse than T3 in 1996-2009, so **C5 itself fails the v8 rule as measured in v7**. It stays the reference, not a candidate.
2. The brief allows 600 + 1,200 configurations and "stop at 12 batches"; the cap is 1,800.
3. JKP stock-level data need WRDS (declined earlier). JKP items are skipped and listed.
4. Delisting returns exist nowhere in the free data. The audited policy excludes a missing month and shows an imputed-loss sensitivity separately; imputed values never enter main results.

## 4. Phase 1 acceptance tests
Two engines within 1 bp in every month; 5 published long-short portfolios with correlation >= 0.95; S&P rebuild >= 0.99 each year; random score within the noise of the benchmark; shuffled labels give IC within 2 standard errors of zero; 12-month delay lowers IC; every signal used has a documented direction or the test fails. Proxy v4 target: rank correlation >= 0.70 with the frozen score, 2010-07 to 2015-12.

## 5. Phase 2: what falsifies C5
| Test | Falsified if |
|---|---|
| a Factor attribution of C5 minus T3 (FF5+UMD+EW-minus-CW) | alpha <= 0 in 2 of 3 eras: the gain is factor exposure |
| b Plateau (weights, definitions, sector-relative vs raw) | fewer than half of the neighbours have a positive mean delta Sharpe |
| c1 Drop top-10 contributors; c2 drop best year; c3 drop each sector; c4 drop 50 largest names | mean active delta vs T3 turns <= 0 (c3: in 3 or more sectors) |
| c5 Equal weight, caps 5/10/15% | delta negative in 3 of 4 constructions |
| c6 Delay 1-5 days; costs 3 and 10 bp | delta turns <= 0 |
| c7 Start-date dispersion; bootstrap | share of 5-year windows with a positive delta < 50% |
| d Drawdown 1996-2009 | explained by one sector or fewer than 5 names: concentration, not the signal |
| e H1, H2, H3 | tier rule |
| f T3 + cheap value/profitability tilt | the tilt gives an equal or better mean Sharpe |

## 6. Configuration budget
| Block | Content | Max |
|---|---|---|
| RE | re-run of v7 rows with fixed directions, stop-loss, exits and rounds on valid bases | 200 |
| TA | intangible-adjusted book, profitability, combinations | 40 |
| TB | cheap-quality pairs (6 quality x 5 value) + single terms | 60 |
| TC | value-spread timing | 20 |
| TD | mega-cap handling | 30 |
| TE | defensive tilts | 40 |
| TF | 3 sizing rules x 3 scorers | 9 |
| TG | ensembles, meta-labels | 20 |
| TH | N 10-100 x 3 scorers | 30 |
| TI | events and positioning | 25 |
| TJ/A | self-generated; C5 component swaps, weights, mechanics | 126 |
| B1 | incremental IC of every documented signal vs C5, size, sector, momentum | 260 |
| B2 | XBRL ratio library: item pairs x level, 1y change, acceleration, own-history z | 600 |
| B3-B6 | text, links, price patterns, events | 120 |
| B7-B11 | regimes, interactions, targets, error structure | 120 |

Total <= 1,800, in batches of about 100 with a post-mortem in `POSTMORTEMS.md`; rejected ideas go to `REJECTED.md` and are not retried. Stop after two consecutive batches without a lead above the placebo 90th percentile.

## 7. Mechanisms (written now)
TA: expensed R&D and SG&A understate the capital of intangible-heavy firms, so plain B/M calls them expensive. TB: investors underreact to quality that is cheap. TC: value pays more when the price gap between cheap and dear is wide. TD: single mega-caps dominate active risk without matching information. TE: leverage and volatility are overpriced by constrained investors; safe firms fall less. TF: only if confidence predicts IC. TG: independent errors average out. TH: more information in the extreme tail against more single-name risk. TI: informed traders and slow reaction to news. B1/B2: information not yet in C5. B4: slow diffusion along supply chains and from large to small firms. B5: lottery demand and limited attention. B7: pay-offs depend on dispersion and funding conditions (weak prior; rejected in v5-v7).
