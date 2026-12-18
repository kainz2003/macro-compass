# v4_additions_v1: results (NOT VALIDATED)

Pre-registered in `PREREG.md` (commit 418559f, before results). Research only; v4, forward tests and scheduled tasks untouched.

**Holdout caveat.** 2016–2026 has been viewed many times in Phase D. No virgin holdout exists. The 2016+ "confirmation" is a reused sample.

## Outcome

| Gate | Result |
|---|---|
| Screen 2010–2015 (correct sign, t ≥ 2) | 1 of 15 survives (`resid_mom`, t 2.21) |
| Confirm: FM incremental \|t\| ≥ 3 | **FAIL**: t 0.12 |

**Stopped at the first failed gate.** The other confirmation gates and v5 were not decided. No feature is added. v4 is unchanged.

## Phase 0: v4 diagnostics (no new trials; `phase0_diagnostics.json`)

| Item | Value |
|---|---|
| v4 IC6, 2016+ | 0.037 (t 3.8) |
| FF5+UMD alpha, BUY−SELL | 5.2%/yr (t 3.0); Mkt β −0.09 |
| Legs, 1m annualised | BUY +2.2% vs index; SELL −1.9% |
| Industry share of score variance | 0.004 |
| Correlation with trailing industry return (6m and 12m) | 0.00 |
| IC by size tercile | small 0.027, mid 0.036, large 0.032 |
| Weak or blind: sectors | BusEq −0.018, Other −0.033, Telcm −0.18, Utils 0.009 |
| Weak or blind: years | 2018 −0.021, 2019 0.008, 2025 −0.000 |
| Strong sectors | Enrgy 0.110, NoDur 0.100, Manuf 0.098, Shops 0.079 |
| Feature IC6 top | sh_yield 0.041, issuance 0.038, fcf_x_accrual_gain 0.031 |
| Feature IC6 bottom | leverage −0.054 |

v4 is blind between industries by construction. It is weak in tech (BusEq) and Other.

## Phase 1: data repairs (2 trials)

| Repair | IC6 2016+ | L/S net | BUY vs index |
|---|---|---|---|
| Baseline | 0.0373 (t 3.81) | 1.80% | 1.72% |
| (a) Exclude shared-CIK/AGN/CB/JCI/IR/TT/FOX/MRK mapping cases and stale member-months (filed age > 550d; 1,567 member-months removed, 265 of them stale) | 0.0367 (t 3.88) | 1.74% | 1.72% |
| (b) Retained earnings from XBRL (763 of 785 CIKs have data) | unchanged: v4 has no RE input | — | — |

## Screen 2010–2015 (all 15)

The residual IC uses the 6m industry-relative return residualised on the v4 rank (F1 is market-relative).

| Feature | Residual IC6 | NW t | Months | Corr with v4 | Median names | Verdict |
|---|---|---|---|---|---|---|
| ind_mom6 | -0.0477 | -1.67 | 71 | 0.002 | 482 | reject |
| ind_mom12 | -0.0351 | -1.54 | 71 | 0.003 | 482 | reject |
| ind_issuance | 0.0236 | 1.56 | 68 | 0.001 | 482 | reject |
| ind_val_spread | -0.0407 | -1.6 | 71 | 0.006 | 482 | reject |
| nef | -0.0095 | -0.4 | 65 | 0.275 | 458 | reject |
| debt_iss | 0.0037 | 0.42 | 54 | -0.012 | 458 | reject |
| comp_iss5 | 0.0148 | None | 17 | 0.218 | 0 | MISSING (insufficient history: 60m window from 2009) |
| intang_value | -0.0418 | -1.58 | 71 | -0.091 | 447 | reject |
| noa | 0.0188 | 0.68 | 65 | 0.126 | 287 | reject |
| asset_growth | 0.0025 | 0.14 | 65 | 0.248 | 458 | reject |
| hi52 | 0.0296 | 0.98 | 71 | 0.154 | 479 | reject |
| max_daily | 0.0041 | 0.15 | 71 | 0.06 | 482 | reject |
| rev_1m | -0.0041 | -0.31 | 71 | -0.016 | 481 | reject |
| resid_mom | 0.0268 | 2.21 | 49 | 0.216 | 473 | KEEP |
| sue | 0.0004 | 0.03 | 51 | -0.07 | 410 | reject |

F7 (index-exit risk, risk control only): **MISSING**. It was not built because no feature reached v5.

## Confirmation 2016+ (run once): `resid_mom`

| Item | Value |
|---|---|
| FM incremental coef (controls: v4, size, leverage, mom_12_1) | 0.0033 (t 0.12, 129 months) **FAIL** |
| Halves | -0.0178 / 0.0242 |
| Control t-stats | v4 1.49, size 2.99, leverage -1.94, mom -0.79 |
| Holm p (family of 1 survivor, or 15 screened) | 0.90 / 1.00 |
| Residual IC6, 2016+ | -0.0066 |
| Permuted-feature placebo percentile | 5.6 |
| Q5−Q1 net, 10 bp / 30 bp | -0.20% / -1.49% per yr |
| Top quintile vs equal-weight universe | 0.17%/yr |
| Corr with v4, 2016+ | 0.143 |

Every confirmation gate fails, not only the first.

## Statistics

| Item | Value |
|---|---|
| Ledger-wide trials | 532 (515 + 2 + 15) |
| DSR of resid_mom L/S | 0.0005 (SR0 0.94) |
| Minimum detectable FM coef (80% power, 5%) | 0.075 |
| Top 5 years by \|IC\| | 2018 -0.0912, 2023 0.0909, 2016 -0.0893, 2026 -0.0565, 2017 0.0423 |
| Top 5 sectors by \|IC\| | Telcm 0.179, BusEq -0.0604, NoDur 0.0394, Manuf 0.0266, Chems 0.0136 |

Caveats:
- nef omits equity issuance proceeds (not in the PIT tables).
- SUE uses TTM differences.
- F1 is ranked market-wide.
