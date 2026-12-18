# Phase D deep dive: does any ranking predict which stocks outperform? (2026-12-18)

Research only. No production weights, scores, risk limits or execution code were changed; nothing was promoted.

**Data and method**
- **Universe:** the Johnbrick S&P 500 panel, survivorship-free. Delisted stocks earn their final return and then sit
  in cash.
- **Delisting stress:** exits without a verified final value are also stressed at −100%.
- **Point-in-time inputs:**
  - SEC fundamentals are used from the day after filing.
  - Insider trades are used from the day after the Form 4 filing date.
  - Macro data are ALFRED first releases.
- **Statistics:** Newey-West t-statistics with lag h−1, because forward windows overlap. "P(buy beats sell)" is the
  chance that a random BUY-ranked stock outperforms a random SELL-ranked stock; 0.5 means no skill.

Reproduce with `python -m compass.hist deepdive` (about 15 minutes) and `python -m compass.hist lab`. Results are in:
- `phase_d_rank_backtest.json`
- `phase_d_momentum_sizing.json`
- `phase_d_insider.json`
- `phase_d_interactions.json`
- `phase_d_macro_lab.json` (E5)

## 1. The production ranking: do BUYs beat SELLs?
**Model.** Production stock-v1, rebuilt point-in-time with `stockresearch.v1_partial`:
- Regime 0.30, momentum 0.25, quality 0.20 and value 0.15.
- The analyst factor (10%) is dropped because it has no dated history.
- Forward P/E is replaced by SEC trailing earnings yield.
- Sectors come from current SEC SIC codes.

**Test.** Formation monthly from 2011-07 to 2026. BUY = top quintile, SELL = bottom quintile.

| Horizon | BUY − SELL (period return) | t | P(buy beats sell) | Rank IC |
|---|---|---|---|---|
| 1 month | −0.12% | −0.5 | 0.501 | −0.002 |
| 3 months | −0.00% | 0.0 | 0.502 | +0.002 |
| 6 months | +0.51% | +0.4 | 0.512 | +0.017 |
| 12 months | −1.38% | −0.6 | 0.500 | −0.000 |
| 24 months | −4.75% | −1.3 | 0.483 | −0.018 |
| 36 months | −0.76% | −0.2 | 0.510 | +0.017 |

**Answer: no.** The BUY list has not been more likely to outperform the SELL list at any horizon from 1 month to
3 years.
- The result is the same when returns are measured relative to industry peers, and under the −100% delisting
  stress. The top-10 vs bottom-10 result is the same too.
- **Components:**
  - **Regime (30% weight) is harmful:** BUY − SELL is −5.5% at 24 months (t −2.5) and −4.0% at 36 months (t −2.6).
  - **Without regime**, the score is slightly positive at long horizons (36 months: +3.3%, P = 0.542, IC 0.054), but
    not significant (t 0.7).
  - **Momentum** is positive but not significant (36 months +5.0%, t 0.8).
  - **Value** (trailing E/P within sector) is negative at 24–36 months (t −1.4 / −1.7).
- **Caveats:**
  - The reconstruction is partial (no analyst factor, no forward P/E, no D/E).
  - The window is 2011–2026 only, so a 36-month horizon has only about 4 independent periods.

## 2. Momentum-tilt sizing (long-only, after costs)
**Setup.** Johnbrick S&P 500, 1997–2026. Long the top quintile of 12-1 momentum vs equal weight, monthly. The
bear-state rule (EW universe 24-month return < 0, about 11% of months) was fixed in advance from macro_lab E1.

| Variant | Excess /yr (95% CI) | Sharpe (EW 0.68) | Max DD (EW −56%) | Net CAGR at 25 bp (EW 10.4%) | Worst 12-month excess |
|---|---|---|---|---|---|
| Momentum | +0.7% (−3.0, +4.2) | 0.73 | −52% | 9.7% | −30% |
| Momentum, off in bear states | **+2.1%** (−0.8, +5.1) | 0.78 | −51% | **11.1%** | −27% |
| Momentum, volatility-scaled | +1.4% (−1.5, +4.3) | 0.78 | −52% | 10.5% | −21% |

- **Plain momentum loses after costs.** Turnover is 54% a month, and it lost 2.6%/yr over 2009–2015.
- **The bear-state switch fixes 2009–2015** (+1.0%/yr) and adds about +0.7%/yr net. It is still not significant.
- **Fragile.** The result reverses (all variants negative) if every one of the 599 unverified pre-2026 exits is set
  to −100%. That is an over-harsh bound, since most exits are cash takeovers. Resolving pre-2009 exits is required
  before relying on it.

## 3. Risk-off overlay on non-US markets (out of sample, no revised data)
**Setup.**
- 12 markets: UK, Germany, Japan, Canada, Australia, France, Switzerland, Netherlands, Spain, Sweden, Korea, Italy.
- Starts range from 1979 to 2009.
- Inputs are local index prices and OECD interest rates, which are not revised.
- Signals are applied to the following month.
- Each signal halves equity; it is compared with a constant mix holding the same average equity.

| Signal | Sharpe better | Max DD better | CVaR better | Median ΔSharpe | Median ΔMax DD |
|---|---|---|---|---|---|
| **US credit stress** (Baa−10y z > 1) | **10 / 12** | **10 / 12** | 9 / 12 | +0.07 | **+12.3 pp** |
| 10-month trend | 10 / 12 | 11 / 12 | 10 / 12 | +0.08 | +10.0 pp |
| Local curve inversion | 6 / 12 | 4 / 12 | 5 / 12 | +0.01 | −1.5 pp |
| Credit or curve | 9 / 12 | 9 / 12 | 8 / 12 | +0.07 | +9.7 pp |

- **This is the strongest result in Phase D.** Credit-spread stress improved drawdowns in 10 of 12 foreign markets,
  matching the US after 1990 (max DD −30% vs −46%).
- **Curve inversion does not travel.**
- **Caveats:**
  - These are price indices, not total return (except the DAX).
  - The markets are correlated; 2008 and 2020 are shared episodes.
  - Korea, Australia and Sweden do not benefit.
- Unemployment rules cannot be tested outside the US without vintage data.

## 4. Insider buying (SEC Form 3/4/5 data sets, 2008Q1–2026Q3)
**Setup.** 3.35 million open-market buy and sell transactions. A cluster means 2 or more distinct insiders buying
within 90 days; about 22 S&P 500 stocks a month qualify.

| Signal | 3 months | 12 months | 36 months | Peer-relative 12 months |
|---|---|---|---|---|
| Cluster buy (2+ insiders) | −0.24% (t −0.7) | −0.56% (t −0.6) | −6.3% (t −2.5) | +0.2% (t 0.2) |
| Cluster buy (3+) | −0.55% | −2.2% (t −2.1) | −7.4% (t −2.2) | −0.9% |
| Officer or director buy | −0.04% | −0.23% | −2.2% | +0.3% |
| 3+ net sellers | −0.11% | +0.13% | +2.4% | −0.25% |

**Answer: not a buy signal in large caps.**
- Clustered insider buying in S&P 500 stocks happens mainly in falling stocks (for example banks in 2009) that keep
  lagging.
- The published insider effect is concentrated in small caps, which this panel does not cover.

## 5. Industry-relative factors and interactions (2011–2026)
**Setup.** The label is the 3-month return relative to the stock's Fama-French-12 industry peers.

- **Industry-relative scoring helps quality-type metrics and hurts valuation ratios.**
  - Better within industry:
    - accruals (IC +0.007 vs −0.001; difference t 4.6);
    - gross profitability (difference t 3.9);
    - cash/assets (t 2.7);
    - change in operating cash flow (t 2.2).
  - Worse within industry: sales yield (t −2.3), stock-based compensation (t −2.5) and book/market (t −2.1).
- **Strongest single signals** (31 tested, BY-corrected):
  - **Improving accruals vs a year ago:** IC +0.019, t 3.2, q 0.09. This is the only positive signal that survives
    correction. Stability across sub-periods has not been checked yet.
  - **Leverage:** t −3.5, q 0.05. More levered firms did *better* over 2011–2026, the opposite of the hypothesis,
    probably a low-rate-era effect.
  - **Close behind:** net issuance (t 2.6), cash conversion FCF/earnings (t 2.4) and shareholder yield (t 2.1).
- **Your specific interactions show no detectable extra effect** (8 pre-registered tests, all |t| ≤ 1.3):
  - Earnings backed by cash: cash conversion helps on its own (t 2.2), but it does not interact with earnings yield
    (t 0.3).
  - Accrual deterioration × weakening OCF: t −0.5.
  - Value × momentum: t 1.0. Value × quality: t −1.3.
- **Signal agreement** (count of 7 independent signals in the top tercile): IC 0.019 (t 1.1); portfolio +2.6%/yr
  (CI −1.8% to +7.2%). Not significant.
- **Less obvious pairs.** Of 435 pairs, none survives BY. These replicated in both halves and are only hypotheses
  for a future holdout:
  - Cash-rich firms gain less from improving accruals (t −3.9).
  - Cheap firms that cut capex do better (book/market × capex cut, t +3.9).
  - High FCF yield with falling ROA does worse (t −3.7).
  - High FCF yield with improving accruals does better (t +3.1).
- **Industry-specific weights vs uniform weights:** difference t 1.9 (p 0.06), but both composites have IC ≈ 0.
- **Gradient boosting, walk-forward 2016–2026** (yearly refits, 3-month embargo):

| Model | Out-of-sample IC | t |
|---|---|---|
| Additive (no interactions) | 0.010 | 1.1 |
| Depth-3 (interactions) | 0.015 | 1.8 (p 0.07) |
| Interactions + macro regimes | 0.012 | 1.3 |
| Interactions − additive | +0.005 | 1.15 (not significant) |

  - The learned interactions are mostly price-based: 52-week high × momentum, low volatility × momentum, and
    accrual change × 52-week high.
  - **Industry-neutral top-quintile portfolio** (additive GBM): +1.5%/yr vs equal weight (CI −0.1% to +3.4%),
    information ratio 0.50, net CAGR at 25 bp 13.3% vs 12.9% for equal weight (gross).
  - This is the closest to significant of any stock-selection result, but it does not meet the
    advancement bar.

## 6. Summary of the evidence
| Question | Answer | Status |
|---|---|---|
| Does the production ranking's BUY list beat its SELL list (3 months to 3 years)? | No; its regime component hurts | **Demonstrated (null)** |
| Industry-relative scoring better than universe-wide? | Yes for accruals, profitability and cash; no for valuation ratios | Demonstrated per metric (paired t up to 4.6) |
| Do factor interactions add predictive power? | Not detectably (pre-registered null; GBM interactions +0.005 IC, n.s.) | Hypothesis |
| Earnings quality / accrual trends | Improving accruals and cash conversion are the best fundamental signals | Promising (q 0.09) |
| Momentum with a crash switch | +0.7%/yr net, n.s., fragile to delisting assumptions | Hypothesis |
| Insider cluster buying (large caps) | No; negative at long horizons | Demonstrated (null) |
| Credit-stress risk-off | Drawdowns better in 10/12 foreign markets plus the US after 1990 | **Strongest risk-management evidence** |

**Not testable with this data:**
- Canadian miners. The universe is US large caps only; Canadian 40-F/IFRS filers are not covered by SEC Company
  Facts in a usable way; and mining operating metrics (AISC, reserves) are not in XBRL. A test needs TSX
  membership, SEDAR+ filings and prices.
- Earnings revisions: no point-in-time analyst data.

## 7. What would move this forward
1. **Freeze a candidate model now** and score it only on data after today. The rule set cannot be tuned again.
   Candidates:
   - improving accruals and cash conversion measured within industry;
   - issuance and shareholder yield;
   - additive GBM.
   This is research-only shadow tracking and needs approval.
2. **Stop using the regime tilt in stock ranking** as a research recommendation (it is harmful at 24–36 months).
   Any production change needs separate approval.
3. **Resolve pre-2009 exits** so the momentum result can be bounded properly.
4. **Use credit-stress risk-off as a risk-management input** (research): it is the only finding that replicates out
   of sample across markets.
5. **Broaden the universe** (mid and small caps, TSX) to test insider and earnings-quality effects where they are
   documented to be stronger. This needs data the panel does not have.
