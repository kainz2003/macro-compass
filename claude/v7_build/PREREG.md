# v7_build pre-registration (2026-12-22, committed before any strategy result on the new data)

Done before this commit: data recovery and tracking only (`g1_recover.py`, `g1_track.py`, `cube.py`). No signal, score or portfolio result was looked at.
Research only. Frozen v4, `capweight_v1`, and all scheduled tasks are untouched. Nothing here can be VALIDATED.

## 1. Windows
| Window | Universe | Status | Use |
|---|---|---|---|
| X2 2010-07..2015-12 | S&P 500 point-in-time | spent (all studies) | exploration/selection |
| X3 2016-01..2024-11 | S&P 500 point-in-time | spent | exploration/selection |
| R1 1996-01..2009-12 | S&P 500 point-in-time | T3/v5-A/v4 seen once in v6 on bad caps; otherwise unopened | reserved |
| R2 1963-07..1995-12 | L500 = 500 largest by cap | new for our choices. **Not clean for literature signals** (many were published from this sample) | reserved |
| R3 1996-01..2024-11 | MID = cap rank 501-1500 | new second universe, if its tracking gate passes | reserved |
| R4 2024-12..2025-11 | S&P 500 (OSAP ends 2025-11; asked for 24 months, 12 exist) | seen for T3/v4 | reserved, too short to decide anything |

- Opening 1 of R2: the inflation/macro-state replication (Phase 3A) only. Opening 2 of R2 and the only opening of R1, R3, R4: the frozen candidate set (<=5) at the end.
- The Phase 2 diagnosis of the already-seen T3/v5-A lines may use R1 (data correction of a seen result). No choice of a v7 part may cite it.
- Reserved data may be **training** input for later-dated walk-forward fits. Its performance is not computed until opened.

## 2. Scores and engine
- T3, v5-A: frozen v4-based scores from 2010-07. Before 2010 and in MID, OSAP proxies: T3p = mean of >=3 industry-relative ranks of accruals, cash conversion, issuance, payout, gross profitability, 12-1 momentum (masked when the trailing 24m equal-weight return <0); v5Ap adds ROA.
- INF = the v6 lead: 13 ratio ranks weighted by walk-forward, shrunk sector x inflation-tercile slopes, 50/50 with T3.
- Returns: recovered CRSP returns; the last (delisting) month is missing and the position is closed at the last known value (upward bias, stated). Net of 3 bp one-way.
- Default construction = T3's: top 20%, 20% rank buffer, quarterly, cap weight. Benchmark = cap-weighted universe.
- Signal directions for single OSAP signals: the published sign, never re-fitted on X2/X3.

## 3. Numeric tier rule (frozen)
Delta = candidate minus T3, net, same months.
- **LEAD**: in X2 and X3 both, the delta in active return and the delta in Sharpe have a positive sign for at least one common metric; that metric's mean over X2/X3 is >= +0.5%/yr (active) or >= +0.05 (Sharpe); and max drawdown is not worse than T3's by more than 3 points in either era.
- **PAPER-TRACK CANDIDATE** = a LEAD, frozen in writing, that on the reserved windows R1, R2, R3 has a positive delta (same metric, vs T3p) in >= 2 of 3, with mean delta >= the same minimum.
- **WATCHLIST** = a LEAD that is not confirmed (or not sent to confirmation). **NO IMPROVEMENT** = everything else.
- Overlays (which change exposure) are judged on Sharpe and max drawdown at matched volatility only.
- Reported, not gates: paired block-bootstrap 90% CI, deflated Sharpe at the cumulative count, placebo percentiles, Benjamini-Hochberg inside each family.
- Candidate selection for confirmation: among LEADs that can be computed from EDGAR and prices (no IBES, option, 13F or CRSP-only inputs), take the highest min(X2, X3) delta Sharpe per phase family; at most 5; at least one fixed-weight and one adaptive if they exist. Non-computable LEADs are listed separately as data-purchase questions.

## 4. Configuration space (cap 2,200; ledger enters at 2,033 + patterns unknown)
| Block | Content | Max |
|---|---|---|
| 3A | 12 fundamentals x 9 macro states, high-minus-low IC, 1963-95 vs 1996-2024, plus the frozen INF rule | 109 |
| 3B | 26 ratios x 7 states cell models with partial pooling; state composites; industry-specific ratio sets | 203 |
| 3C | 3 scorers x 9 constructions; two-sleeve mega-cap designs | 33 |
| 3D | declared patterns: earnings surprise, revisions, insider, buyback, accruals, seasonality, short interest, breadth, pairs, gates (dispersion, correlation, score spread), KF49 rotation by state, sector lead-lag | 60 |
| 3E | CAPE +/-10% and +/-25%, walk-forward CAPE, volatility-managed, trend, drawdown dial | 10 |
| 3F | top-N, N in 5-100, 3 scorers | 30 |
| 3G | confidence sizing: 8 measures x 7 rules, gross, N, sector, factor, meta-allocation, optimizer | 120 |
| 4 | 3 rounds x <=40, hypotheses written before each | 120 |
| X | exploration in batches of 100: single signals, changes, own-history z, pairs, themes, regularized ML by horizon and target, state timing, rebalance grid | 1,500 |

Stop: two consecutive exploration batches of 100 with no LEAD above the placebo 90th percentile in any era; or the cap; or a blocking data failure.

## 5. Placebos and audits
(i) factor-matched random scores (momentum, value, size fit + permuted residual); (ii) scores shuffled within sector x size x month; (iii) random top-N with matched sector mix; (iv) random confidence: same sizing machinery, shuffled confidence; (v) for signal blends: a random signal with the same persistence. Label-shuffle leakage test for every ML family. Lookahead audit: signals at month t are OSAP `time_avail_m` = t; macro lagged by release.

## 6. Mechanisms written now
Inflation state: pricing power and short cash-flow duration earn more when discount rates rise. ROA/quality: underreaction to profitability. Capped weights: single-name risk is unrewarded. Confidence sizing: only if higher confidence means higher realized IC. Wide score spread/dispersion: more mispricing to harvest. Insider, buyback, revisions, short interest: informed traders. State timing: weak prior, expected to fail (v5, v6, timing_v1 all rejected it).
