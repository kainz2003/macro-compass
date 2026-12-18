# PREREG: interactions_v1 (2026-12-18)

Research only. v4 is untouched. **NOT VALIDATED** unless every bar passes. Not edited after commit.

## Step 1 gate
- Model: walk-forward LightGBM, depth 1 (2 leaves) vs depth 2 (4 leaves). Otherwise identical to the v4 settings:
  lr 0.03, 300 rounds, min_data_in_leaf 500, bagging 0.7, feature_fraction 0.7, L2 5.
- Features (identical for both depths):
  - the 33 v4 inputs (industry ranks), which include leverage, issuance and momentum;
  - plus size (industry-ranked log market cap) and analyst coverage (DoltHub count, 2017-10+, missing before).
- Labels: 1-month and 6-month industry-relative forward returns.
- Folds: yearly from 2013, trained on 2010+ months whose labels end before the test year (purge = horizon + 1 month).
- **Gate:** depth 2 must beat depth 1 by OOS IC ≥ 0.005 with a paired Newey-West |t| ≥ 2 (on either horizon).
  Otherwise report **NO INTERACTION SIGNAL** and stop.

## Step 2 (only if the gate passes): six fixed interactions, Fama-MacBeth with main effects
1. leverage × low coverage, drift on days +1..+60 after FOMC surprises (tightening vs easing);
2. (maturities due within 24 months / cash) × leverage;
3. net issuance × leverage;
4. net issuance × prior 12-month return;
5. quality × leverage, within industry;
6. leverage × change in BAA10Y.

## Bar (all required)
- |t| ≥ 3;
- Holm-corrected over the 6;
- both halves positive;
- placebo ≥ 95th percentile;
- positive net of 10 and 30 bp;
- SELL side reported after 2% borrow;
- incremental t vs v4, size, leverage and momentum;
- DSR on the ledger-wide count.

## Ledger
- Step 1 counts as 2 specifications (2 horizons); Step 2 would add 6.
