# altdata_v1: unconventional public-data features as additions to v4 (pre-registered before any feature is computed)

Research only. v4 is not altered. The panel is the v4 survivorship-free S&P 500 panel; the small-cap panel is DATA-BLOCKED. Small-cap cuts would be reported only where coverage ≥ 80%; the panel holds no small caps, so the size cut is the top 20% by size vs the rest.

## Features

Signs are fixed. The number of trials equals the number of tested features (6), taking the ledger from 539 to 545.

| ID | Feature | Sign | Source | Window | Status |
|---|---|---|---|---|---|
| A1 | Net open-market insider purchase value (Form 4 code P minus code S, shares × price) over 90 days / market cap | + | SEC Form 4 extracts in `HIST_DIR/insider` (issuer CIK) | 2010+ | TEST |
| A1b | Cluster buys (≥ 3 insiders) | + | same | — | PRIOR-TESTED (PHASE_D_ADVANCED_RESEARCH §2e: "do not work in large caps"). Not re-run; no trial |
| A2 | Count over the trailing 12 months of 8-K Items 4.01, 4.02, 3.01 plus NT 10-K and NT 10-Q | − | SEC submissions (`sec_sub`, CIK) | 2010+ | TEST |
| A3 | Risk Factors cosine vs prior year | − (low similarity is bad) | — | — | PRIOR-TESTED (TEXT_LTR_REVISIONS: IC 0.007, t 1.01; incremental t 0.46). Not re-run; no trial |
| A4 | Federal contract obligations / revenue | + | USAspending | — | BLOCKED: no CIK key (UEI/DUNS and names only), and name matching is disallowed |
| A5 | Patent grants per assets, 3-year growth | + | PatentsView link | — | BLOCKED: linked to gvkey/permno; no free CIK crosswalk |
| A6 | H-1B/LCA filing growth | + | DOL LCA | — | BLOCKED: keyed by employer name/FEIN; no CIK, and name matching is disallowed |
| A7 | FINRA Reg SHO daily short-volume ratio: 20-trading-day mean / 252-day mean − 1 | − | cdn.finra.org daily files: FNSQ+FNYX+FNQC before 2018-08, CNMS after (2010 files verified to exist) | 2010+ | TEST |
| A8 | Congress purchases minus sales (range midpoints) over 90 days by filing_date / market cap | + | kadoa-org/congress-trading-monitor per-ticker files (House, Senate, OGE). Ticker mapped to the panel at filing date | 2014+ | TEST |
| A9 | 8-K Item 3.02 (unregistered equity sales) count, trailing 12 months | − | `sec_sub`. Form D is not in the cache and S&P 500 issuers rarely file it, so it is recorded as missing | 2010+ | TEST |
| A10 | Wikipedia user pageviews: 4-week mean / 26-week mean − 1 | − (reversal) | Wikimedia REST API; article from Wikidata P5531 (CIK) | 2015-07+ | TEST |

Held out as context and not tested: GDELT tone, OSHA/EPA snapshots, jet flights, lobbying.

## Data rules

- **Availability:** filing, acceptance or publication date + 1 trading day ≤ month-end t.
- **Zero values:** months with no event count as a valid 0 when the source covers the firm.
- **Coverage:** share of panel member-months with a value, reported by year and size bucket. A feature is dropped if coverage is below 50%.
- **Matching audit:** 100 random matches per feature.
  - CIK-native sources (A1, A2, A9) are checked as issuer CIK = panel CIK.
  - A8 compares the asset name with the panel company name.
  - A10 compares the Wikidata label with the panel company name.
  - A7 has no names in the source; its tickers are checked against the panel's PIT ticker.
  - The error ceiling is 5%.

## Tests

The label is the v4-residual 6-month industry-relative return (`p2_resid` from v4_additions_v1). Each feature's sample is split in half by month.

| Step | Specification |
|---|---|
| 1. Discovery (first half) | Residual IC, NW t. Keep the feature if the sign is correct and t ≥ 2 |
| 2. Confirmation (second half, run once) | FM incremental t vs v4, size, leverage and mom_12_1 ≥ 3 after Holm over 10; shuffled-feature placebo ≥ 95th percentile; Q5−Q1 positive net of 10 bp |
| 3. Orthogonality | Correlation with v4 and with issuance; proxy flags for issuance, distress (leverage) and size |
| 4. Event study (descriptive, run for A2, A8, A9 regardless of gates) | CAR [0,+5] and [0,+60] from the availability date, vs the equal-weight mean of the same FF12 industry × size tercile; t from date-clustered means |
| 5. Sub-analyses | Top 20% by size vs the rest; pre-2020 vs 2020+ |

Statistics: DSR on 545 trials; minimum detectable IC; delisting sensitivity of −30% and −100% (panel convention).

PASS requires every gate above, no single year > 40% of the effect, and the top 10 names < 25% of the effect. Otherwise NOT VALIDATED. Stop at the first failed gate per feature. No new features after viewing results.
