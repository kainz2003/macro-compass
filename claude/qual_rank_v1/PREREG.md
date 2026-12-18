# PREREG: qual_rank_v1 (version 2026-12-18)

Research only. v4 and the other tests are untouched. This file is not edited after commit; any change requires a new
dated version and counts as a new trial.

**Status: NOT VALIDATED.**

## Rubric
- File: `rubric.json`, SHA-256 `c8733c213f500e8a8c75371045b0f7439a2cd5a8b19a8c69a3ea40a33707cc2d`.
- Six factors scored 1–5 from the dossier only:
  1. industry structure / pricing power;
  2. competitive position (margin stability, share);
  3. balance-sheet resilience;
  4. capital allocation (issuance, buybacks, M&A);
  5. earnings quality;
  6. disclosed risk / going-concern language.
- Composite: equal-weight mean, ranked within FF12 industry only after all ratings are saved.
- Output: JSON only, six integers plus a reason of at most 20 words.
- No tuning after this commit.

## Isolation rules
- **Rating jobs** may load only dossiers, the rubric and industry codes. They may not load:
  - prices or returns;
  - v3/v4 scores or ranks, or anything derived from them;
  - forward-test lists;
  - membership changes after the rating date;
  - prior results of this task.
- **Ratings and the dossier set are hashed** (SHA-256) before scoring.
  - The scoring job verifies the hashes first and stops with **TAMPER** on any mismatch.
  - Ratings are never edited or re-run after scoring starts. A re-rate is a new, dated trial.

## Arm A: mechanical (no LLM), monthly 2010+, including delisted names
Fixed proxies, each ranked within FF12 at every month end from point-in-time data only:

| Factor | Proxy (higher = better) |
|---|---|
| f1 industry structure | revenue HHI of the company's SIC 3-digit group within the S&P panel at t |
| f2 competitive position | −(std. dev. of operating margin over the last 36 monthly point-in-time values; ≥ 24 required) |
| f3 balance sheet | −(debt − cash) / (operating income + D&A); EBITDA ≤ 0 ranked worst |
| f4 capital allocation | −(12-month growth in shares outstanding) |
| f5 earnings quality | −(net income − OCF) / assets |
| f6 disclosed risk | −(count of NT 10-K/10-Q in the last 12 months + 8-K item 4.02 in the last 24 months), by filing date |

- Composite: the mean of the available ranks; at least 4 of 6 required.
- Metrics:
  - 6-month rank IC (industry-relative label) with Newey-West 90% CI;
  - quintile long/short net of 10 bp (30 bp sensitivity);
  - SELL vs index net of 2% borrow;
  - Fama-MacBeth incremental t controlling for v4 score, size, leverage and 12-1 momentum;
  - placebo rank against 1,000 shuffled composites;
  - DSR on the ledger-wide count;
  - minimum detectable IC at 80% power.
- **Gate:** if the incremental |t| < 2, label **SIZE/LEVERAGE/QUALITY PROXY**, stop, and skip Arms B and C unless the
  user overrides.

## Arm B: LLM pilot (only if Arm A passes, or the user overrides)
- Sample: 150 names stratified by sector at 2014-12, 2018-12 and 2022-12, including names that later delisted.
- Dossiers: anonymised, using Item 1, Item 1A (≤ 1,500 words) and 5 years of ratios. Amounts as % of assets or
  revenue. No names, tickers, dates or round-number prices.
- Batches of 25 names.
- Leakage probes, run before scoring and reported in `LEAKAGE.md`:
  - (a) identification rate > 20% in any date × sector cell: drop that cell;
  - (b) more than 50% of 10 post-date factual questions answered correctly: label CONTAMINATED (descriptive only);
  - (c) model, version and stated training cutoff recorded.

## Arm C: forward test
- 250 current S&P 500 members rated at the next month end. Scored at 3, 6 and 12 months.
- A monthly scheduled task is created only if Arm A's incremental |t| ≥ 2 or Arm B is clean. Otherwise rate once and
  score at 6 and 12 months.

## Decision
- **PASS**: incremental |t| ≥ 2, placebo ≥ 95th percentile, IC CI excludes 0, positive net of costs, and the arm is
  not CONTAMINATED.
- **PROXY**: raw IC positive but incremental |t| < 2.
- Otherwise **INCONCLUSIVE** or **FAIL**.
- No rubric edits, no new factors, no sample changes after this commit.

## Trial ledger
- Prior Phase D specifications: 512 (`claude/TRIAL_LEDGER.json`; 435 exploratory pairs excluded and reported as a
  sensitivity).
- Arm A counts +1 (513). Arm B and Arm C each count +1 if run.
