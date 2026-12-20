# hy_conv_v1: do HY and convertible bonds beat SPY or reduce risk? (free data)

Date: 2026-12-20. Pre-registered in `hy_conv_v1/trials.csv` and `PREREG.md`, pushed in commit `4bdb11d` before any strategy return was computed. 21 trials. Ledger: 903 → 924.

## Verdict

**No strategy passes.**
- 0 of 20 runnable trials survive FDR (minimum q = 0.91).
- Three keep a positive Sharpe edge over their benchmark in both periods, but none is significant:
  - **S3a, the CWB 10-month trend filter:** +0.07 in design and +0.11 in confirmation (q = 1.0).
  - **S6a and S6b, SPY plus a 10% or 20% trend-filtered HY/convertible sleeve:** +0.01 to +0.02 in design and +0.002 in confirmation. These are economically zero.
- **Nothing beats SPY or 60/40 on Sharpe after adjustment.**
- The trend filters **do cut drawdowns sharply**: SPY's 10-month filter has a maxDD of −22%, against −46% for SPY over 2008–26. But every filter that helped in design (S1, S2, S4, S8, S10, S11) lost Sharpe in 2016–26 (S4 −0.28 vs SPY; S1a −0.30 vs HYG). The risk reduction was paid for with return.

## 1. Data availability

| Item | Status |
|---|---|
| ICE BofA HY, BB and CCC OAS, and the HY/BB/CCC total-return indices (FRED CSV and API) | **Only 2023-12-19 → 2026-12-17.** FRED serves a 3-year licence window, so the history does not start in the 1990s. Older vintages are refused (HTTP 400). Not usable for a design period ending in 2015. |
| Credit-spread proxy | Moody's Baa − 10y (BAA10Y, daily since 1986), declared in the pre-registration. It is an investment-grade spread, not HY OAS. |
| DGS10, DGS2, DTB3, VIXCLS | OK (FRED) |
| Yahoo adjusted closes (inception dates) | HYG 2007-04, JNK 2007-12, **USHY 2017-10**, CWB 2009-04, **ICVT 2015-06**, AGG 2003-09, TLT 2002-07, BIL 2007-05 (DTB3 used before), SPY / IWM / 9 SPDRs 2000, **XLRE 2015-10, XLC 2018-06** |
| Bond-level data (test C) | **None usable:** DarshitSarda's is Bloomberg-sourced (licensed) and covers only 2023-01..2026-02; ryanakratzer-cpu's is synthetic; Jacobyish ships no data; paarijaat31's bonds are hypothetical. **C was skipped.** No data was synthesized. |
| S7 (BB vs CCC) | **INSUFFICIENT**: no free BB/CCC history before 2023-12. Not run. |
| S3b (ICVT) | **INSUFFICIENT**: no design-period data. Reported for information only. |

## 2. Strategies, net of costs

The full period is each strategy's first valid month through 2026-11. Design is up to 2015-12; confirmation is 2016-01..2026-11.

| ID | Benchmark | Months | Net CAGR | Sharpe (net / gross) | MaxDD | Calmar | Beta | Corr. SPY | Alpha t | ΔSharpe vs bench (design / confirm) | ΔSharpe vs SPY / 60/40 | Bootstrap 90% CI | p | q | DSR (N = 21 / 924) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1a | HYG | 226 | 3.7% | 0.44 / 0.48 | -13% | 0.29 | 0.19 | 0.51 | 0.34 | 0.36 / -0.30 | -0.25 / -0.26 | -0.34..0.38 | 0.86 | 0.91 | 0.50 / 0.12 | FAIL |
| S1b | JNK | 218 | 4.6% | 0.57 / 0.61 | -14% | 0.33 | 0.20 | 0.50 | 0.67 | 0.51 / -0.23 | -0.20 / -0.22 | -0.28..0.50 | 0.59 | 1.00 | 0.70 / 0.27 | FAIL |
| S2a | HYG | 235 | 3.1% | 0.29 / 0.37 | -17% | 0.19 | 0.21 | 0.49 | -0.12 | 0.05 / -0.24 | -0.34 / -0.36 | -0.38..0.19 | 0.69 | 1.00 | 0.26 / 0.02 | FAIL |
| S2b | HYG | 235 | 3.8% | 0.34 / 0.37 | -15% | 0.25 | 0.32 | 0.63 | -0.34 | 0.08 / -0.14 | -0.29 / -0.31 | -0.29..0.24 | 0.93 | 0.93 | 0.35 / 0.05 | FAIL |
| S3a | CWB | 202 | 9.2% | 0.77 / 0.78 | -16% | 0.56 | 0.45 | 0.62 | 1.13 | 0.07 / 0.11 | -0.13 / -0.12 | -0.13..0.36 | 0.56 | 1.00 | 0.91 / 0.56 | FAIL |
| S3b | ICVT | 128 | 11.2% | 0.72 / 0.73 | -16% | 0.72 | 0.50 | 0.58 | 1.02 |  / 0.06 | -0.11 / -0.01 | -0.20..0.35 | 0.72 |  |  /  | INSUFFICIENT |
| S4 | SPY | 313 | 8.1% | 0.66 / 0.67 | -22% | 0.36 | 0.43 | 0.65 | 1.98 | 0.51 / -0.28 | 0.16 / -0.04 | -0.15..0.49 | 0.41 | 1.00 | 0.86 / 0.37 | FAIL |
| S5a | 60/40 | 235 | 8.3% | 0.58 / 0.58 | -42% | 0.20 | 0.79 | 0.98 | -0.87 | -0.14 / 0.02 | -0.05 / -0.07 | -0.15..0.01 | 0.14 | 1.00 | 0.73 / 0.27 | FAIL |
| S5b | 60/40 | 211 | 13.2% | 0.91 / 0.91 | -23% | 0.56 | 0.90 | 0.98 | -0.43 | -0.21 / 0.04 | -0.04 / -0.04 | -0.16..0.08 | 0.61 | 1.00 | 0.97 / 0.77 | FAIL |
| S5c | 60/40 | 211 | 12.3% | 0.92 / 0.92 | -22% | 0.56 | 0.84 | 0.99 | -0.63 | -0.21 / 0.03 | -0.04 / -0.03 | -0.14..0.07 | 0.63 | 1.00 | 0.97 / 0.77 | FAIL |
| S6a | SPY | 202 | 13.3% | 0.90 / 0.91 | -22% | 0.61 | 0.93 | 1.00 | 0.45 | 0.01 / 0.00 | 0.00 / 0.02 | -0.01..0.02 | 0.67 | 1.00 | 0.96 / 0.75 | FAIL |
| S6b | SPY | 202 | 12.6% | 0.91 / 0.91 | -20% | 0.64 | 0.87 | 1.00 | 0.46 | 0.02 / 0.00 | 0.01 / 0.02 | -0.03..0.04 | 0.73 | 1.00 | 0.96 / 0.75 | FAIL |
| S6c | SPY | 202 | 11.8% | 0.91 / 0.91 | -18% | 0.67 | 0.80 | 0.99 | 0.46 | 0.03 / -0.00 | 0.01 / 0.02 | -0.04..0.06 | 0.80 | 0.95 | 0.96 / 0.75 | FAIL |
| S8 | SPY | 313 | 6.9% | 0.62 / 0.65 | -17% | 0.40 | 0.35 | 0.62 | 1.90 | 0.45 / -0.28 | 0.13 / -0.07 | -0.19..0.44 | 0.50 | 1.00 | 0.82 / 0.30 | FAIL |
| S9a | EW3 | 199 | 11.2% | 0.72 / 0.74 | -24% | 0.47 | 0.93 | 0.94 | -1.00 | -0.08 / -0.00 | -0.14 / -0.13 | -0.16..0.09 | 0.71 | 1.00 | 0.87 / 0.49 | FAIL |
| S9b | EW3 | 211 | 11.7% | 0.90 / 0.92 | -24% | 0.50 | 0.69 | 0.85 | 0.78 | 0.04 / -0.02 | -0.05 / -0.05 | -0.14..0.19 | 0.76 | 0.97 | 0.97 / 0.77 | FAIL |
| S10 | EW4 | 208 | 5.7% | 0.73 / 0.74 | -17% | 0.33 | 0.36 | 0.86 | -0.35 | 0.19 / -0.16 | -0.19 / -0.18 | -0.20..0.06 | 0.30 | 1.00 | 0.88 / 0.50 | FAIL |
| S11 | EW9 | 286 | 11.2% | 0.69 / 0.73 | -44% | 0.25 | 0.84 | 0.84 | 0.90 | 0.11 / -0.16 | -0.01 / 0.00 | -0.21..0.14 | 0.82 | 0.92 | 0.89 / 0.44 | FAIL |
| S12a | EWpool | 310 | 9.3% | 0.60 / 0.62 | -31% | 0.30 | 0.81 | 0.90 | 1.59 | 0.14 / -0.01 | 0.09 / -0.09 | -0.06..0.21 | 0.31 | 1.00 | 0.79 / 0.27 | FAIL |
| S12b | 0 | 310 | 1.0% | 0.15 / 0.20 | -33% | 0.03 | -0.10 | -0.13 | 1.17 | SR 0.29 / SR -0.08 |  /  | .. | 0.41 | 1.00 | 0.07 / 0.00 | FAIL |

- ΔSharpe compares excess-over-cash Sharpe ratios; for S12b the column shows its own Sharpe.
- The p-value is two-sided, from a stationary block bootstrap (mean block 6 months, 2,000 draws) of the full-period Sharpe difference. For S12b it comes from a Newey-West t.
- **S12b (winners minus losers in the momentum pool):** winners beat losers in **51.6%** of months. The spread is +1.0% CAGR, t = 0.83. Its Sharpe is 0.29 in design and −0.08 in confirmation. FAIL.

Benchmarks over a common window:

| Benchmark (2008-01..2026-11) | CAGR | Vol | Sharpe | Sortino | MaxDD | Calmar | Worst month | % positive months | Beta |
|---|---|---|---|---|---|---|---|---|---|
| SPY | 10.9% | 15.6% | 0.66 | 0.90 | -46% | 0.23 | -16.5% | 66% | 1.00 |
| 60/40 | 7.8% | 10.0% | 0.67 | 0.91 | -30% | 0.26 | -10.8% | 66% | 0.63 |
| HYG | 4.8% | 10.2% | 0.38 | 0.48 | -30% | 0.16 | -11.5% | 64% | 0.48 |
| CWB | 10.6% | 12.6% | 0.76 | 1.16 | -27% | 0.40 | -13.1% | 65% | 0.76 |
| EW4 | 8.7% | 8.5% | 0.87 | 1.24 | -19% | 0.45 | -9.0% | 66% | 0.56 |

## 3. Correlations (test A, monthly)

| Asset | Period | Months | Corr. SPY | Corr. AGG | Up beta | Down beta | Corr. sectors (min..max) |
|---|---|---|---|---|---|---|---|
| HYG | full | 235 | 0.73 | 0.45 | 0.41 | 0.64 | 0.47..0.71 |
| HYG | 2008-09 | 24 | 0.76 | 0.56 | 0.36 | 0.87 | 0.50..0.79 |
| HYG | 2020 | 12 | 0.85 | 0.46 | 0.34 |  | 0.70..0.87 |
| HYG | 2022 | 12 | 0.90 | 0.77 |  | 0.50 | 0.58..0.90 |
| HYG | stress(VIX>=25) | 40 | 0.79 | 0.52 | 0.26 | 0.86 | 0.57..0.80 |
| HYG | calm(VIX<=15) | 67 | 0.58 | 0.58 | 0.24 | -0.33 | 0.32..0.53 |
| HYG | SPY_down | 81 | 0.77 | 0.30 |  | 0.64 | 0.39..0.68 |
| HYG | SPY_up | 153 | 0.45 | 0.51 | 0.41 |  | 0.19..0.45 |
| CWB | full | 211 | 0.86 | 0.27 | 0.81 | 0.77 | 0.31..0.81 |
| CWB | 2008-09 | 8 | 0.85 | 0.33 | 0.46 |  | 0.23..0.90 |
| CWB | 2020 | 12 | 0.97 | 0.34 | 0.63 |  | 0.53..0.96 |
| CWB | 2022 | 12 | 0.91 | 0.61 |  | 1.02 | 0.41..0.90 |
| CWB | stress(VIX>=25) | 27 | 0.93 | 0.36 | 0.76 | 1.04 | 0.64..0.92 |
| CWB | calm(VIX<=15) | 65 | 0.71 | 0.41 | 0.62 | 0.38 | 0.24..0.63 |
| CWB | SPY_down | 67 | 0.74 | 0.16 |  | 0.77 | 0.13..0.67 |
| CWB | SPY_up | 143 | 0.75 | 0.25 | 0.81 |  | 0.03..0.71 |

**Rolling 12-month correlation with SPY** (min / median / max):

| | Min | Median | Max |
|---|---|---|---|
| HYG | 0.12 | 0.78 | 0.95 |
| CWB | 0.21 | 0.88 | 0.98 |

**Sector betas** (full period):

| Sector | Beta to HYG | Beta to CWB | Beta to Δ(Baa−10y) per 1pp |
|---|---|---|---|
| XLF | 1.44 | 1.02 | −0.14 |
| XLB | 1.39 | 1.07 | −0.13 |
| XLI | 1.34 | 1.09 | −0.12 |
| XLY | 1.33 | 1.13 | −0.11 |
| XLE | 1.30 | 1.05 | −0.16 |
| XLK | 1.15 | 1.21 | −0.11 |
| XLV | 0.83 | 0.59 | −0.06 |
| XLU | 0.69 | 0.35 | −0.05 |
| XLP | 0.65 | 0.42 | −0.04 |

**Key facts:**
- **HY is not a diversifier when it matters.** Its correlation with SPY rises from 0.58 in calm months (VIX ≤ 15) to 0.79 in stress (VIX ≥ 25), and to 0.90 in 2022. Its down-beta (0.64) exceeds its up-beta (0.41).
- **Convertibles are mainly equity.** Correlation with SPY is 0.86 overall, 0.93 in stress and 0.97 in 2020. In stress the down-beta is 1.04, against an up-beta of 0.76. That asymmetry is the opposite of the promised convexity, at least for the CWB ETF.
- In 2022, both fell together with AGG (HYG–AGG correlation 0.77), so rate and credit losses hit at the same time.

## 4. Verdict per strategy

ΔSharpe below is versus the strategy's own benchmark, design / confirmation.

| ID | Verdict | Reason |
|---|---|---|
| S1a / S1b: HY 10m MA | FAIL | +0.36 / +0.51 in design (avoided 2008); −0.30 / −0.23 in confirmation (whipsaws) |
| S2a / S2b: credit-spread filter (Baa−10y proxy) | FAIL | +0.05 / +0.08 design; −0.24 / −0.14 confirmation |
| S3a: CWB 10m MA | FAIL | +0.07 / +0.11: sign holds, but the bootstrap p is not significant (q = 1.0); −0.13 vs SPY |
| S3b: ICVT 10m MA | INSUFFICIENT | No design-period data |
| S4: SPY 10m MA | FAIL | +0.51 / −0.28; maxDD −22% (risk reduced, not risk-adjusted return) |
| S5a/b/c: 60/40 with HY / converts / both | FAIL | −0.14 to −0.21 design; +0.02 to +0.04 confirmation; correlation with SPY 0.98 (a higher-beta 60/40) |
| S6a/b/c: SPY + trend sleeve | FAIL | +0.01 to +0.03 design; +0.002 / +0.002 / −0.000 confirmation; q ≥ 0.95 |
| S7: BB vs CCC | INSUFFICIENT | No free data |
| S8: equity–credit divergence | FAIL | +0.45 / −0.29 |
| S9a / S9b: momentum / curve switching | FAIL | −0.08 / −0.00 and +0.04 / −0.02 |
| S10: inverse-vol risk parity | FAIL | +0.19 / −0.16; lowest vol (6%), maxDD −17% |
| S11: sector credit-sensitivity overlay | FAIL | +0.11 / −0.16 |
| S12a / S12b: momentum pool | FAIL | Long-only +0.14 / −0.01; long-short Sharpe 0.29 / −0.08, hit rate 51.6% |

## 5. Caveats

- **Credit-spread proxy.** Baa−10y is an investment-grade spread, not HY OAS. S2, S8 and S11 test the proxy, not ICE HY OAS, which is free only from 2023-12.
- **ETF survivorship and inception.** Every ETF used still trades, so the universe is chosen with hindsight.
  - The HY and convertible tests start in 2007–09, so the design period has one crisis and the confirmation period has two short ones (2020, 2022).
  - USHY, ICVT, XLRE and XLC enter only during confirmation.
- **Index vs tradable returns.** All returns are from tradable ETFs with expense ratios embedded in adjusted prices (no double charge). Switch costs are 10 bps for HY and convertible ETFs and 5 bps for others. Discounts to NAV in March 2020 (HYG/JNK traded about 5% below NAV) are in the prices, but bid/ask spreads beyond the switch cost are not.
- **Duration and rates.** HYG's duration is about 3–4 years and CWB's is short, but 2022 shows rate risk and credit risk losing together. AGG and TLT are not hedges in inflationary sell-offs.
- **Short sample.** Design covers about 6–8 years per strategy (S4, S8, S11 and S12 about 13–16). The block-bootstrap CIs on Sharpe differences span roughly ±0.3–0.5, so small edges cannot be detected.
- **Convertibles' equity beta.** CWB's beta to SPY is about 0.6 (full sample), rising to about 1.0 in down markets. Its convexity is not visible in ETF returns, because index composition is skewed toward busted and equity-like issues.
- **Literature comparison.** The 10-month MA result matches the cited study's risk effect (lower vol and drawdown), but not a Sharpe gain after 2016.
- **One rerun before results were read.** The first run gave static mixes zero returns before ETF inception. This was fixed (each weight now requires an available return) and rerun once. No rule, threshold or trial was changed.

## Files

`hy_conv_v1/` contains:
- `PREREG.md` and `trials.csv`
- `strategies_all.csv`: every metric, gross and net, design, confirmation and full
- `benchmarks.csv`, `corr_A.csv`, `rollcorr.csv`, `sector_beta.csv`
- `scripts/dl.py` (cached downloads to the scratch `data/` folder, not in git) and `scripts/run.py`

No raw data is committed.
