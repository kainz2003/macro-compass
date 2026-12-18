# PREREG: v4_additions_v1 (2026-12-18)

Research only. v4, other tests and scheduled tasks are untouched. **NOT VALIDATED** unless every gate passes. Not
edited after commit.

**No virgin holdout exists.** 2016–2026 has been viewed many times in earlier work. Candidates are therefore limited
to features published before 2016, with signs fixed here. Discovery uses 2010–2015; confirmation on 2016+ is run once.

## Phase 0: v4 diagnostics (no trials)
- Feature-level IC and SHAP contributions.
- IC by sector, size tercile, year and leg.
- FF5+UMD alpha of BUY−SELL.
- Share of v4 score variance explained by industry.
- Correlation of the v4 score with trailing industry returns.

## Phase 1: data repairs (1 trial each)
- (a) Shared-CIK / AGN / stale member-months.
- (b) Retained earnings.
- Report the change in v4 IC and spread.

## Phase 2: candidates (15 features; F7 is a separate risk control; signs fixed)

| Group | Feature | Sign |
|---|---|---|
| F1 between-industry | industry momentum 6m (skip 1) | + |
| | industry momentum 12m (skip 1) | + |
| | industry net issuance | − (higher issuance worse) |
| | industry valuation spread (industry B/M vs universe) | + |
| F2 financing | net external financing / average assets | − |
| | debt issuance / average assets | − |
| | 5-year composite issuance (Daniel-Titman) | − |
| F3 intangible value | (book + capitalised R&D (5-year inventory, 20%/yr) + 30% capitalised SG&A − goodwill) / market cap | + |
| F4 balance sheet | net operating assets / lagged assets | − |
| | asset growth | − |
| F5 price path | 52-week-high proximity | + |
| | residual momentum vs FF5 (36m regression, 12-1) | + |
| | max daily return in the last month | − |
| | 1m reversal (last month's return) | − |
| F6 earnings | SUE, seasonal random walk, from XBRL quarterly EPS | + |
| F7 index-exit risk | P(exit within 12 months) from size rank and distress | risk control only |

- Labels: 6-month forward return residualised on the v4 rank each month.
  - Industry-relative for F2–F6.
  - Market-relative (vs the universe mean) for F1, because between-industry features cannot predict an
    industry-relative label.
- Anything blocked is reported as MISSING.

## Gates
- **Screen (2010–2015):** residual IC with the correct sign and NW t ≥ 2. All features are reported.
- **Confirm (2016+, once):**
  - Fama-MacBeth incremental t vs v4, size, leverage and momentum, |t| ≥ 3;
  - Holm over the surviving family;
  - both halves positive;
  - permuted-feature placebo ≥ 95th percentile;
  - positive net of 10 and 30 bp.
- **v5 (only if ≥ 1 passes):**
  - at most 3 features, with weights fixed on 2010–2015;
  - v5 must beat v4 on 2016+ with paired |t| ≥ 2.

## Statistics
- DSR on the ledger-wide count.
- Minimum detectable IC.
- Concentration (top 5 sectors and years).

## Ledger
- Phase 1: +2.
- Screen: +15.
- Confirmation and v5 add none: same hypotheses.
