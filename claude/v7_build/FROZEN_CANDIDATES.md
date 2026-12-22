# Candidates frozen before opening R1-R4 (2026-12-22)
Chosen by the PREREG rule (valid, live LEAD with the highest min(X2,X3) delta Sharpe per phase family, at most 5). Default construction: top 20%, 20% buffer, quarterly, cap weight, 3 bp.

| Id | Family | Definition | min delta Sharpe X2/X3 |
|---|---|---|---|
| C1 | X (pairs), fixed | 70% T3 + 30% rank(book-to-market rank x operating-profitability rank), ranks inside sector | 0.152 |
| C2 | Phase 4, fixed | 70% T3 + 30% rank(BM rank + OP rank) (additive twin of C1) | 0.152 |
| C3 | 3C, fixed | v5-A, weights = cap x (score percentile above the cut-off + 0.02) | 0.071 |
| C4 | 3G, adaptive | v5-A, 10% cap, weights x clip(exp(1.39(2c-1)), 0.5, 2), c = percentile of walk-forward logistic P(beat index in 3m) | 0.043 |
| C5 | 3D, fixed | 50% T3 + 50% rank(gross profitability rank x BM rank) | 0.045 |

Reference: v5-A (already a v5 candidate). Confirmation metric: delta Sharpe and delta active return vs T3 (proxy where frozen scores do not exist) on R1, R2, R3; rule in PREREG section 3. R4 (12 months) is shown, not used.

**Deviations logged**
1. Sign error: 75 signals had no documented sign and were given +1. 23 now inherit their base signal's sign (5 were wrong), 52 are VOID. 171 exploration rows are void; Round 1-3 configs that used the "default risk" theme (DR, QV, and all of Round 2/3 built on them) are VOID. They remain in the ledger count. The voided theme would otherwise have been the top lead.
2. Round 2 was redone on the best valid base (20 configs).
3. 3A used 112 instead of 109 rows (three decomposition lines).
4. Unavailable: JKP, XBRL tag-level panel beyond OSAP coverage, international stock-level data.
5. C4's logistic model starts in 2002 on R1/R3 (needs history); before that it holds fixed weights.
