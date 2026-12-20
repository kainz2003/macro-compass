# hy_conv_v1: pre-registration (pushed before any strategy return was computed)

Date: 2026-12-20. There are 21 trials, listed in `trials.csv`; 20 can be run, because S7 has no data. Global research ledger: 903 → 924. The deflated Sharpe is reported at N = 21 (this study) and at N = 924 (the full ledger).

**Data**
- Prices: Yahoo adjusted closes at month-end. Adjusted closes already net out fund expense ratios, so no separate expense charge is applied.
- Credit spread: the ICE BofA OAS series on FRED (HY, BB, CCC and the total-return indices) are only available from 2023-12-19, a 3-year licence window. The declared proxy for "HY OAS" is therefore Moody's Baa − 10y (BAA10Y, FRED, daily since 1986).
- Cash: BIL, with DTB3/12 before BIL's inception.
- Curve: DGS10 − DGS2.
- Bond-level tests (C) are skipped:
  - DarshitSarda's data is Bloomberg-sourced (licensed) and covers only 2023-01..2026-02.
  - ryanakratzer-cpu's data is synthetic.
  - Jacobyish ships no data.
  - paarijaat31's bonds are hypothetical.

**Timing**
- Signals use month-end t data; the position is held over month t+1.
- Each strategy starts at the first month when all of its inputs exist.
- Design period: the start through 2015-12.
- Confirmation period: 2016-01 through 2026-11 (the last complete month), opened once.

**Costs**
- Turnover × 10 bps for HYG, JNK, USHY, CWB and ICVT; 5 bps for everything else.
- Results are reported gross and net.

**Pass rule** (PASS requires all three):
1. Net Sharpe (excess over cash) minus the benchmark's Sharpe is > 0 in both the design and confirmation periods. For S12b, its own Sharpe must be > 0.
2. BH-FDR q < 0.10 across the 20 runnable trials. The p-value is two-sided, from a stationary block bootstrap (block 6 months, 2,000 draws) of the full-sample Sharpe difference. For S12b the p-value comes from a Newey-West t.
3. Otherwise the result is FAIL, or INSUFFICIENT if there is no design-period data.

**Also reported:**
- versus SPY and versus 60/40;
- CAGR, vol, Sharpe, Sortino, maxDD, Calmar, worst month, % positive months;
- beta and correlation to SPY, and the Newey-West alpha t versus SPY;
- the block-bootstrap 90% CI of the Sharpe difference;
- the deflated Sharpe.
