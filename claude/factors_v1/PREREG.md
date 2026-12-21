# factors_v1: pre-registration (Part A frozen; Part B search space frozen). Committed before any data pull.

Date: 2026-12-21. **New ledger.** This is a re-test of the six Fidelity-style factors and the business-cycle table, plus a bounded combination search. Trial IDs start with `F1-`.

## Part A: the six factors

### Proxies (closest free series)

All sources are from the Ken French (KF) library unless noted. **Long-only** means value-weighted (VW) quintile portfolios on NYSE breakpoints. VW is primary, because KF equal-weighted (EW) quintiles are dominated by microcaps; EW is a diagnostic. Fidelity uses EW quintiles of the Russell 1000, so the size proxy differs (see caveats).

| Factor | Long-only | Long-short (LS) | KF file and start |
|---|---|---|---|
| Size | ME quintile 1 (Lo 20) | Lo 20 − Hi 20 | Portfolios_Formed_on_ME, 1926-07 |
| Value | Mean of BE/ME Hi 20 and E/P Hi 20 | Mean of the two Hi 20 − Lo 20 spreads | BE-ME 1926-07; E/P 1951-07 (BE-ME alone before that) |
| Momentum | Mean of prior 12-2 deciles 9 and 10 | Top quintile − bottom quintile (deciles 9–10 minus 1–2) | 10_Portfolios_Prior_12_2, 1927-01 |
| Quality | OP Hi 20 (operating profitability, the closest free ROE proxy) | Hi 20 − Lo 20 | Portfolios_Formed_on_OP, 1963-07 |
| Low volatility | Variance Lo 20 | Lo 20 − Hi 20 | Portfolios_Formed_on_VAR, 1963-07. Beta sorts are a diagnostic only. |
| Dividend yield | D/P Hi 20 (payers) | Hi 20 − Lo 20 (payers) | Portfolios_Formed_on_D-P, 1927-01 |

**Market:** KF Mkt (VW). **Risk-free rate:** KF RF.

### Costs

Net annual drag = turnover × per-side cost × 2 sides, for each leg; LS has two legs. These are fixed assumptions in the spirit of Novy-Marx and Velikov (2016).

| Factor | Turnover per leg per year | Per-side cost |
|---|---|---|
| Size | 0.20 | 30 bps |
| Value | 0.35 | 15 bps |
| Momentum | 3.0 | 30 bps |
| Quality | 0.30 | 10 bps |
| Low volatility | 1.0 | 15 bps |
| Dividend yield | 0.30 | 10 bps |

ETF trials use the funds' total-return prices, which already deduct expense ratios. No extra cost is charged.

### Samples (each factor × sample is one trial; 6 × 5 = 30)

**Publication years (fixed):** size 1981, value 1992, momentum 1993, quality 2013, low volatility 2006, dividend yield 1984.

| # | Sample | Window and source |
|---|---|---|
| S1 | Pre-publication, US | Data start through December of the publication year |
| S2 | Post-publication, US | January of the publication year + 1 through the latest month |
| S3 | Developed ex-US, LS only | See below |
| S4 | Emerging markets, LS only | See below |
| S5 | Live ETF, long-only | ETF minus SPY, monthly total return (yfinance adjusted close), from the launch month + 1 |

**S3 sources (developed ex-US):**
- size: KF Developed ex-US SMB;
- value: HML;
- momentum: WML (Developed ex-US momentum factor);
- quality: RMW;
- low volatility: AQR BAB "Global Ex USA";
- dividend yield: the KF international D/P High − Low portfolios for the broadest developed ex-US aggregate available. If none is reachable, INSUFFICIENT.

**S4 sources (emerging markets):**
- KF Emerging SMB / HML / RMW / WML;
- low volatility: an AQR BAB emerging column if present, else INSUFFICIENT;
- dividend yield: a KF emerging D/P sort if present, else INSUFFICIENT.

**S5 funds:** size IWM (2000-05; SIZE is a diagnostic); value VLUE (2013-04); momentum MTUM (2013-04); quality QUAL (2013-07); low volatility USMV (2011-10); dividend yield VYM (2006-11).

**International ETFs are diagnostics only:** EFAV, IQLT, IMTM, IVLU, IDV and EFA; EEMV and EEM.

### Statistic and metrics

**Trial statistic:**
- S1–S4: the net LS mean return.
- S5: the ETF − SPY mean.

**Reported for each trial:**
- annualized mean with Newey-West (12 lags) t, 95% CI and p;
- the long-only excess over market;
- volatility, Sharpe, maximum drawdown and Calmar;
- alpha: FF5 alpha where the FF5 data exist (US from 1963-07; regional FF5 for S3/S4), otherwise CAPM alpha;
- the McLean-Pontiff decay ratio = S2 mean / S1 mean (LS);
- the realized MDE (80% power) = 2.8 × SE;
- the deflated Sharpe (N = all logged trials).

### Business-cycle table (6 trials: F1-CYC-<factor>)

**Phases are mechanical, from NBER dates (FRED USREC), US, months 2000-01 onward only:**
- Recession: USREC = 1.
- Early: the first 12 months after a trough.
- Late: the 12 months before a peak. This is ex post, as in Fidelity's framework.
- Mid: all other expansion months.

**Statistic per factor × phase:**
- the mean monthly long-only excess over the market, with a Newey-West CI;
- the monthly hit rate (share of months in which the factor beat the market), with a 95% CI from a 12-month block bootstrap;
- the cycle hit rate (share of distinct phase episodes beaten), reported with an exact binomial CI.

**Trial test (per factor):** are the phase means jointly different from chance? The test circularly shifts the phase-label sequence against returns (all shifts), with p = the share of shifts giving a dispersion of the four phase means at least as large as the actual one. Also reported: the share of Fidelity's non-neutral signs (++/+/−/−−) matched by the sign of the phase mean.

## Part B: combination search (hypothesis generation only; tier capped at PROMISING, language "candidate")

**Inputs:** the six US long-only net quintile portfolios from Part A, monthly from 1963-07. **Design: 1963-07 to 2015-12.** The **sealed period is 2016-01 to the latest month**; the search never sees it.

**Benchmarks:**
- (a) the EW market: the firm-count-weighted average of the KF ME-decile EW returns;
- (b) the EW blend of the six factors;
- (c) the best single factor by design-period Sharpe.

### Frozen grid (3 × 2 × 4 × 2 × 7 = 336 configurations; cap 500)

| Ingredient | Options |
|---|---|
| Weights | EW; inverse volatility (36-month lookback); risk parity / equal risk contribution (36-month covariance) |
| Momentum crash protection | Off; on = momentum weight set to 0 (redistributed pro rata) when the trailing 6-month market return < 0 **and** the trailing 6-month market variance > its expanding median |
| Volatility targeting | Off; target 10%/yr with a 3, 6 or 12-month lookback, exposure capped at 1.0, remainder in T-bills |
| Trend filter | Off; on = 100% T-bills when the market's total-return index is below its 10-month SMA at month-end |
| Macro overlay | None; yield curve (GS10 − TB3MS) < 0, < 0.5 or < 1.0; credit spread (BAA − GS10) > 2.0, > 2.5 or > 3.0. When the state is on, hold the EW blend of quality, low volatility and dividend yield only. |

**Rules:**
- All signals use data through month-end t to set weights for t+1.
- Switching cost: 10 bps per unit of |Δweight|.
- Every configuration is logged (`partB_configs.csv`), including failures.

### Controls (design period only)

1. **Walk-forward:** expanding window from 1973-12. Each January, select the configuration with the best Sharpe to date and hold it for the year. The walk-forward meta-strategy is reported against the benchmarks.
2. **Blocked CV and PBO:** CSCV with 16 contiguous blocks gives the probability of backtest overfitting.
3. **Deflated Sharpe** of the best configuration, with N = 336 and the cross-configuration Sharpe variance.
4. **Noise benchmark:**
   - the same 336-configuration search on 200 shuffled factor-return histories (rows of the six-factor matrix permuted jointly; signals recomputed from the shuffled data);
   - the actual best Sharpe is reported as a percentile of the null best-Sharpe distribution.
5. **Plateau check:** the median Sharpe of the one-ingredient neighbours of each shortlisted configuration must be within 0.10 of it.
6. **Sensitivity:** exclude 2000–2002 and 2008–2009 from the design period, and 2020 from the sealed period.
7. **Mechanism:** a candidate must have a stated economic mechanism to be shortlisted.

### Sealed opening (once)

Three candidates are pre-declared:
1. the best design-period Sharpe;
2. the best design-period Calmar;
3. the EW blend (control).

The statistic is ΔSharpe and ΔCalmar against benchmark (b), with 95% CIs from a 12-month block bootstrap (2,000 draws).

## Evaluation (fixed)

**Total trial count N:** 36 (Part A) + 336 (Part B configurations) + 1 (walk-forward meta) + 3 (sealed candidates) = **376**, so Bonferroni α = 0.05/376.

| Grade | Requirements |
|---|---|
| VALIDATED | Same sign in the two halves of the trial's window (Part A) or in design and sealed (Part B); positive net; CI of the statistic, or of the ΔSharpe/ΔCalmar against the benchmark, excludes zero; Bonferroni across N; DSR > 0.5. **Part B cannot be VALIDATED: tier capped at PROMISING.** |
| PROMISING | Same sign and positive net, but fails Bonferroni or DSR → forward test only |
| REJECTED | Sign flip, or negative net |
| INSUFFICIENT | Fewer than 60 months, or source unreachable |

A null is informative only if the CI excludes net premia above 2%/yr.

## Survivorship notes (pre-stated)

- **KF portfolios:** CRSP-based; they include delisted firms, so there is no survivorship bias.
- **AQR:** also CRSP/XpressFeed based.
- **ETF records:** live funds only. Closed factor ETFs are absent, which biases the ETF trials upward.
