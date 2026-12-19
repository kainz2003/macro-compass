# Bounded-claims tier for small-cap tests that fail the coverage gate: DESIGN ONLY (not run, 0 trials)

**Scope.** Portfolio-level small-cap tests on a universe where the gate fails: under 90% of names priced, or under 90% of departed names with a final return. Universe: SEC periodic filers by PIT SIC, plus the Russell 3000 rosters (2010–2023, no 2013). Prices: keyless survivor sources (Yahoo; akshare/Sina only where the path ends within 10 days of the Form 25 date and is not a reused ticker).

## What it cannot claim
- No stock-level small-cap alpha, no "validated" label, and no adoption into v4 until the full gate passes.
- It only bounds what the unpriced names could have done to the result: a sign and a tipping point.
- 2013+ is not a holdout. Live or archived-forward data is not evidence until 12 months of timestamped archive exist.

## Missing-data classes (each firm-month is assigned one PIT class)
| Class | Definition | Treatment |
|---|---|---|
| P | Priced | Observed return |
| D-known | Departed; Form 25 and 8-K reason known (merger, liquidation, compliance failure) | Terminal return from the grid by reason; cash mergers use the 8-K deal price where it can be extracted (verbatim quote) |
| D-unknown | Departed; reason unknown | Grid with no reason |
| U | Unpriced while still listed (dead names' pre-departure months) | Imputed as the same-month mean of priced names in the same size-tercile × SIC2 cell, plus the delta grid below |

## Imputation grid (fixed now; no additions after viewing)
- Terminal return for D-*: −100%, −50%, −30%, 0%.
  - Reason-specific bounds: compliance failure in [−100%, −50%]; liquidation in [−100%, −30%]; merger in [−10%, +30%] if there is no deal price.
- Monthly delta for U (applied to the long book only, against the hypothesis): 0, −1%, −2%, −5% per month.
- **Most plausible case, pre-specified:**
  - mergers at the deal price, or 0% if none;
  - liquidation −30% (NYSE/AMEX) and −55% (Nasdaq), following Shumway;
  - compliance failure −100%;
  - unknown reason −30%;
  - U delta 0.

## Decision rule
- A result counts as BOUNDED-POSITIVE only if all of the following hold:
  - it survives the most-plausible case with every original gate (t ≥ 2, positive net of costs and borrow, both halves, no year > 40%, top 10 names < 25%);
  - the tipping point is reported: the least favourable grid cell at which t falls below 2 or the net return turns negative;
  - the result still holds at "−100% terminal, delta 0".
- Otherwise the result is BOUNDED-FAIL.
- A tipping point inside the plausible region gives INCONCLUSIVE.

## Coverage report (required before any result)
- Share of firm-months by class (P, D-known, D-unknown, U), by year, by size bucket (micro < $300M, small $300M–$2B) and by SIC2 group.
- Estimation uses only class-P names. Imputed names enter portfolios with their weights; their share of portfolio weight is reported each month.
- If U plus D-unknown exceeds 50% of portfolio weight in any year, that year is reported as UNBOUNDED and excluded from the claim.

## Proposed tests (each a pre-registered trial; none run)
| ID | Test | Trials |
|---|---|---|
| BT1 | v4 as built: top-minus-bottom quintile within small caps, long-only vs equal-weight small-cap universe | 1 |
| BT2 | Small-cap equal-weight universe minus the bottom v4 quintile (exclusion screen) | 1 |
| BT3 | v4 + fixed size tilt (λ = 0.5, from smallcap_v1 S2) | 1 |

Ledger: before **545**; after, if all three are approved and run, **548**.

Prerequisite (no trial): a price-recovery pass, Yahoo for live tickers plus Sina for dead tickers under the reuse rule. It is about 6,000 symbols, at roughly 1 request/second, about 2 hours, cached under `HIST_DIR/ext/sina`. It is not run here.
