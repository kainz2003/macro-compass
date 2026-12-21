# factors_v1: re-test of the six Fidelity-style factors, business-cycle table, and combination search

The pre-registration (`PREREG.md`) was committed in 0cb9ce9 before any data was pulled. The scripts are `scripts/fdata.py`, `fA.py` and `fB.py`. Outputs:
- `partA.csv`, `cycle_table.csv`, `cycle_trials.csv`;
- `partB_configs.csv` (all 336 configurations, 0 failed), `partB_shortlist.csv`, `partB_sealed.csv`;
- `trials.csv`.

**Ledger:** N = 376 (36 Part A trials + 336 configurations + walk-forward + 3 sealed). Bonferroni α = 0.05/376 = 1.3e-4. No raw data is in git.

## (1) Factor tables

**How to read the table:**
- Return is the net long-short (LS) return per year, annualized, with Newey-West 95% CI. For S5 it is the ETF minus SPY.
- Alpha is FF5 + momentum, excluding the factor's own FF counterpart. Pre-1963 windows use CAPM.
- LO ex = long-only quintile minus market.
- Decay = McLean-Pontiff ratio, post-publication / pre-publication.
- Samples: S1 = US pre-publication, S2 = US post-publication, S3 = developed ex-US, S4 = emerging, S5 = live ETF. "Pub" is the frozen publication year.

| Factor | Sample | Window | Return [95% CI] | Sharpe | Max DD | Alpha (t) | LO ex | Decay | Tier |
|---|---|---|---|---|---|---|---|---|---|
| **Size** (pub 1981) | S1 | 1926–81 | +7.3% [0.5, 14.1] | 0.31 | −66% | 3.2% (1.2) | +6.8% | **−0.09** | PROMISING |
| | S2 | 1982–2026 | −0.7% [−5.3, 4.0] | −0.05 | −79% | 1.3% (0.6) | −0.5% | | REJECTED |
| | S3 | 1990– | +0.2% [−2.0, 2.4] | 0.03 | −28% | 1.0% (0.8) | | | PROMISING (by rule) |
| | S4 | 1989– | +1.2% [−1.8, 4.2] | 0.15 | −39% | 2.2% (1.7) | | | REJECTED (half flip) |
| | S5 IWM | 2000– | +0.7% [−2.6, 4.1] | 0.07 | −46% | −1.1% (−2.4) | | | REJECTED |
| **Value** (pub 1992) | S1 | 1926–92 | +6.8% [1.9, 11.7] | 0.36 | −58% | 3.6% (1.7) | +6.0% | **0.29** | PROMISING |
| | S2 | 1993– | +2.0% [−3.1, 7.2] | 0.16 | −59% | −1.3% (−0.7) | +2.6% | | REJECTED |
| | S3 | 1990– | +4.8% [0.8, 8.8] | 0.59 | −36% | 5.1% (4.4) | | | PROMISING |
| | S4 | 1989– | **+7.8% [4.0, 11.5]** | 0.80 | −31% | 8.5% (4.8) | | | PROMISING (Bonferroni passes; DSR 0.27) |
| | S5 VLUE | 2013– | −0.4% [−6.3, 5.5] | −0.05 | −41% | −0.1% (−0.1) | | | REJECTED |
| **Momentum** (pub 1993) | S1 | 1927–93 | +8.2% [3.4, 13.0] | 0.37 | −94% | 11.6% (5.8) | +4.3% | **0.10** | PROMISING |
| | S2 | 1994– | +0.8% [−6.6, 8.3] | 0.04 | −80% | 5.4% (1.6) | −0.2% | | PROMISING (by rule) |
| | S3 | 1990– | +4.2% [0.2, 8.3] | 0.36 | −42% | 5.0% (2.4) | | | PROMISING |
| | S4 | 1990– | +6.6% [2.8, 10.4] | 0.60 | −39% | 6.7% (2.8) | | | PROMISING |
| | S5 MTUM | 2013– | +0.8% [−3.0, 4.6] | 0.09 | −29% | −1.0% (−0.9) | | | REJECTED |
| **Quality** (OP; pub 2013) | S1 | 1963–2013 | +2.4% [−1.1, 5.8] | 0.23 | −43% | 4.5% (3.5) | +1.0% | **1.21** | PROMISING |
| | S2 | 2014– | +2.9% [−4.7, 10.5] | 0.20 | −48% | 3.5% (1.5) | +1.3% | | REJECTED (half flip) |
| | S3 | 1990– | +3.2% [1.4, 4.9] | 0.67 | −20% | 4.3% (6.7) | | | PROMISING (DSR 0.08) |
| | S4 | 1991– | +2.6% [0.3, 4.9] | 0.43 | −29% | 4.7% (4.7) | | | PROMISING |
| | S5 QUAL | 2013– | −0.3% [−1.8, 1.2] | −0.10 | −13% | −0.4% (−0.5) | | | REJECTED (informative null) |
| **Low volatility** (VAR; pub 2006) | S1 | 1963–2006 | +1.9% [−5.4, 9.3] | 0.09 | −77% | −0.9% (−0.4) | −0.5% | **−0.96** | PROMISING (by rule) |
| | S2 | 2007– | −1.8% [−14.2, 10.5] | −0.07 | −87% | −0.8% (−0.3) | −0.2% | | REJECTED |
| | S3 (AQR BAB ex-US) | 1987– | **+8.5% [4.8, 12.3]** | 0.92 | −35% | 3.8% (2.3) | | | **VALIDATED** (p 8e-6, DSR 0.53) |
| | S4 | — | no free emerging low-vol series | | | | | | INSUFFICIENT |
| | S5 USMV | 2011– | −2.9% [−6.5, 0.8] | −0.39 | −45% | 0.0% (0.0) | | | REJECTED (informative null) |
| **Dividend yield** (pub 1984) | S1 | 1927–84 | +1.6% [−2.7, 5.9] | 0.10 | −61% | 1.4% (0.7) | +1.7% | **−0.08** | PROMISING (by rule) |
| | S2 | 1985– | −0.1% [−4.5, 4.3] | −0.01 | −61% | 0.6% (0.4) | +0.3% | | REJECTED |
| | S3 (KF intl D/P) | 1975– | +4.4% [1.5, 7.2] | 0.51 | −34% | 5.5% (3.6) | | | PROMISING |
| | S4 | — | no free emerging D/P sort | | | | | | INSUFFICIENT |
| | S5 VYM | 2006– | −1.5% [−3.9, 1.0] | −0.24 | −35% | −0.2% (−0.3) | | | REJECTED (informative null) |

"PROMISING (by rule)" means both halves were positive but the CI includes zero. In S1 and S2, the deflated Sharpe is about 0 for every factor.

## (2) Business-cycle table (US, 2000-01 to 2026, NBER phases)

**Phases:** early = the 12 months after a trough, late = the 12 months before a peak (ex post), recession = USREC; the rest is mid. That gives 36 early, 222 mid, 36 late and 28 recession months, across only 3 cycles. Each cell is the long-only excess return over the market, annualized. The Fidelity sign is in brackets.

| Factor | Early | Mid | Late | Recession | Phase-pattern p (circular shift) | Fidelity signs matched |
|---|---|---|---|---|---|---|
| Size | **+20.9%** [++] CI 5.9..36.0; 3/3 cycles | 0.0% | −4.8% [−] | +2.7% [−−] | 0.11 | 2/3 |
| Value | +10.0% [++] | +2.4% [+] | +10.5% | −3.3% [−] | 0.23 | 3/3 |
| Momentum | +0.1% | +0.4% [++] | −0.7% [+] | −7.7% | 0.51 | 1/2 |
| Quality | −2.6% | 0.0% | **+8.5% [+]** CI 6.2..10.9; 3/3 | **+5.3% [++]** CI 1.7..8.8; 3/3 | **0.031** (Bonferroni 1.0) | 2/2 |
| Low volatility | −2.0% [−−] | −1.1% | +10.1% | +5.4% [++]; monthly hit 68% (57–79) | 0.23 | 2/2 |
| Dividend yield | +5.4% | +0.5% | +15.4% | −7.6% [+] | 0.12 | 0/1 |

**Hit rates:** monthly hit rates have block-bootstrap CIs mostly spanning 40–60%. Cycle hit rates are k/3, with exact binomial CIs of roughly 0.3–1.0 for 3/3. No phase pattern survives Bonferroni. Only quality's pattern is nominally significant (p 0.03), and it matches Fidelity: strong late and in recession.

Overall, 10 of 13 non-neutral Fidelity signs match. But with three cycles, no pattern is distinguishable from chance after multiple testing. The "late" phase is defined with hindsight, so it is not usable in real time.

## (3) Part B: candidate shortlist (design 1966-08 to 2015-12; sealed 2016-01 to 2026-11, opened once)

**Design-period benchmarks (Sharpe / Calmar):**
- EW market 0.47 / 0.20;
- EW six-factor blend 0.51 / 0.24;
- best single factor (value) 0.56 / 0.25.

| Candidate | Spec (weights / crash / vol target / trend / macro) | Design Sharpe / Calmar / max DD | Neighbour median Sharpe (plateau) | Excluding 2000–02 and 2008–09 | Noise percentile | Sealed Sharpe / max DD | Sealed ΔSharpe vs blend [95% CI] | Tier |
|---|---|---|---|---|---|---|---|---|
| Best Sharpe | EW / off / off / trend on / curve < 1.0 | 0.63 / 0.50 / −23% | 0.55 (ok) | 0.61 | **72nd** | 0.70 / −15% | −0.09 [−0.45, 0.25] | REJECTED (sign flip) |
| Best Calmar | IV36 / off / vt12 / trend on / curve < 1.0 | 0.53 / 0.58 / −16% | 0.49 (ok) | 0.52 | — | 0.62 / −16% | −0.17 [−0.56, 0.22]; ΔCalmar −0.13 | REJECTED (sign flip) |
| EW blend (control) | EW / off / off / off / none | 0.51 / 0.24 / −51% | — | 0.63 | — | 0.79 / −25% | — | control |

**Search controls:**
- **Walk-forward** (annual re-selection, 1974–2015): Sharpe 0.584 vs 0.581 for the blend. ΔSharpe +0.00 [−0.20, 0.25]: **no improvement**.
- **PBO** (CSCV, 16 blocks) = 0.22.
- **Deflated Sharpe of the best configuration** = 0.999. It is inflated because the 336 configurations are highly correlated, so their Sharpe variance is tiny.
- **Noise benchmark:** the same search on 200 shuffled histories gives a median best Sharpe of 0.58 and a 95th percentile of 0.70. The actual best (0.63) sits at the 72nd percentile, **consistent with chance**.

**Sealed-period benchmarks (Sharpe):** VW market 0.81; best single factor 0.69; EW market 0.20.

**Interpretation:** the trend and curve overlays cut drawdowns (−23% and −16% vs −51% in design; −15% vs −25% sealed). That is consistent with the known mechanism: de-risking in bear markets and when the curve is flat or inverted. But it gave up Sharpe in the sealed period. No candidate improved on the blend.

## (4) Caveats and data availability

**Sources, all reachable:**
- Ken French: 16 files.
- AQR BAB and QMJ.
- FRED: USREC, GS10, TB3MS, BAA.
- yfinance: 16 ETFs.

**Not available:** emerging-market low-vol and dividend-yield series (no free source; INSUFFICIENT).

**Survivorship:**
- KF and AQR are CRSP- or XpressFeed-based and include delisted firms, so they carry **no survivorship bias**.
- The ETF records cover live funds only, so the ETF trials are **biased upward**, yet they still lag SPY.

**Proxy differences from Fidelity:**
- Value-weighted NYSE-breakpoint quintiles, not EW Russell 1000.
- Quality = operating profitability, not ROE.
- Ex-US low volatility = BAB (beta-neutral, levered), not a low-variance quintile. The single VALIDATED result is therefore partly about construction. BAB's real turnover and funding costs exceed the assumed 0.6%/yr drag.
- Costs are fixed turnover assumptions.
- FF5 alphas for component factors exclude their own factor.

**Other:**
- The US momentum S1 maximum drawdown (−94%) includes 1932.
- The sealed period was run in the same pass as the selection, but candidate selection used design data only and is deterministic.

## What was and wasn't learned

**Learned:**
- In US data, every factor's long-short premium fell after publication: decay ratios are −0.96 to +0.29 for size, value, momentum, low volatility and dividend yield. Only quality held up (1.21), and only in a short window that fails sign consistency.
- None of the US long-only factor ETFs beat SPY since launch. QUAL, USMV and VYM are informative nulls.
- Outside the US, value, momentum, quality and dividend yield stayed positive, with value in emerging markets the strongest. Only ex-US BAB (low volatility) passes the full VALIDATED bar.
- Fidelity's cycle pattern is directionally echoed (10 of 13 signs), most clearly for quality in late cycle and recession. But three post-2000 cycles cannot distinguish it from chance.
- The combination search produced nothing better than an equal-weight factor blend: its best result sits inside the noise distribution and reversed in the sealed period.

**Not learned:**
- Whether the cycle tilts work in real time: phases are known only ex post.
- Emerging-market low volatility and dividend yield.
- Whether Fidelity's exact Russell 1000 EW construction behaves differently.
