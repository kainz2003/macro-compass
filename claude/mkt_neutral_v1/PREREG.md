# mkt_neutral_v1: pre-registration (written before any run)

Question: does frozen v4 (`blend4`, as built) support an equity market-neutral portfolio? Research only. v4 is not altered and no new inputs are added.

## Data and universe

| Item | Specification |
|---|---|
| Universe | Johnbrick survivorship-free S&P 500 panel, PIT membership, delisted names included |
| Tradable at t | v4 score present, and the month-t return is not missing (a price exists on the trade date) |
| Timing | Formed at month-end t, earns month t+1. A missing t+1 return is dropped from the leg (never set to 0) |
| Windows | OOS 2013-01 → 2026-11, plus 2016+. Subperiods: pre-2020 and 2020+ |
| Beta | Each stock: 60-month rolling OLS on the market (minimum 24 months; missing → 1) |
| SPY proxy | No SPY series is cached, and the Tiingo key is shared with production, so it is not used. The hedge and market proxy is the Ken French market (Mkt-RF + RF) |
| Factor z-scores | size = log mcap; momentum = mom_12_1; leverage; value = bm. Cross-sectional z-scores |

## Variants (7 trials; ledger 532 → 539)

| Variant | Construction |
|---|---|
| V1 | Dollar-neutral. Long top quintile, short bottom quintile, equal weight; long 1 and short 1; monthly rebalance |
| V2 | V1 with the legs rescaled so that L·βL = S·βS and L + S = 2 |
| V3 | Quintiles taken within each FF12 industry. Each industry's long weight equals its short weight (its universe share), then V2 beta scaling |
| V4 | V3 plus factor caps: \|Σ w·z\| ≤ 0.1 on size, momentum, leverage and value. Enforced by a minimum-norm projection on the selected names, holding industry and beta net at 0, signs kept (20 iterations). Realized exposures are reported |
| V5 | V4 plus a turnover cap: Σ\|Δw\| / Σ\|w\| ≤ 10% per month (partial move toward target from drifted weights) |
| V6 | Long top quintile, weight 1, hedged by shorting the market proxy at the long leg's β |
| V7 | Concentrated: top and bottom 20 names by v4, equal weight, dollar-neutral, at most 4 names per FF12 industry per leg. The spread in net return vs V1 is reported |

## Costs and financing

| Item | Specification |
|---|---|
| Trading cost | Σ\|Δw\| × (round-trip bp / 2). Round trip 5 bp (base), 10 bp (stress), 30 bp (sensitivity only). Market-proxy hedge trades are costed the same way |
| Borrow | 1% and 3% per year on short notional, including V6's hedge short (conservative) |
| Short proceeds | Zero rebate |
| Margin | 4.6% per year on long notional above capital (capital = 1) |
| Returns vs cash | Strategy return minus RF |

## Tax

Annual net gains are taxed at 35% (short-term), with losses carried forward. The share of long-leg PnL earned in holding spells under 12 months is reported; short-sale gains count as short-term.

## Report per variant

- Gross and net return; volatility; Sharpe vs cash; MaxDD; turnover; realized β.
- FF5+UMD alpha with NW t (6 lags).
- Long vs short contribution.
- Sector and factor net exposures.
- Pre-2020 and 2020+ table.
- Top 5 names, sectors and years by PnL share.

## Statistics

- DSR on 539 trials.
- 12-month block bootstrap CI on net Sharpe (2,000 draws).
- Random-ranking placebo: v4 permuted within each month, 1,000 permutations. Run only for variants still alive at that gate.

## PASS (any variant; gates applied in this order; stop at the first failure per variant)

1. Net Sharpe ≥ 0.5 at 10 bp and 3% borrow.
2. FF5+UMD alpha t ≥ 2.
3. \|realized β\| ≤ 0.1.
4. Placebo ≥ 95th percentile.
5. Net return positive both pre-2020 and 2020+.
6. No single year > 40% of PnL.

Otherwise the outcome is NOT VALIDATED. There is no tuning after viewing results and no new variants.
