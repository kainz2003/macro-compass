# PREREG: forward-text-change-v1 (version 2026-12-18)

**Status: NOT VALIDATED. Schedule STOPPED at the pre-schedule check (label: DISTRESS PROXY).**

This file is not edited after commit. Any change requires a new dated version file.

## Frozen inputs
The frozen files are never modified. Every run re-hashes them and stops with **TAMPER** if they differ.

| File | SHA-256 |
|---|---|
| spec.json | `1a902b5e0642a4dc000bb88df463cd8b6b9bdb2e56431a6d41eb015a2be06999` |
| snapshot_2026-11_in_sample.json | `ac3408c99e888e3dd83023bebae678008b2ed57185819df7d3f17b7c633ae7e7` |

## Signal (from spec.json, unchanged)
- Score: whole-document 10-K cosine similarity against the same company's 10-K filed 9–15 months earlier;
  industry-ranked (FF12); higher = better.
- BUY / SELL: top / bottom 20%.
- Blend: 0.75 × rank(v4) + 0.25 × rank(text).

## Pre-schedule check (run once; report only)
- (a) 6-month IC and long/short, excluding names that leave the index within 12 months.
- (b) Monthly cross-sectional regression of the 6-month industry-relative return rank on the text rank, with
  controls for 12-1 momentum, leverage, an Altman-type score and size.
- **If the text coefficient has |t| < 2 after (b): label DISTRESS PROXY and stop the schedule.**

## Monthly run (applies only if the check passes)
- Runs on the first business day.
- Hash check.
- New snapshot built only from filings public by acceptance + 1 trading day. Known CIK problems are excluded and
  counted.
- Matured snapshots scored at 1, 3 and 6 months against the index, on total return.
- Delisting: Shumway rule, −30% base, −100% sensitivity.
- Headline: non-overlapping 6-month periods; overlapping series descriptive only.
- results.csv is append-only; any change to an old row needs a logged diff.
- Report contents:
  - IC with Newey-West 90% CI;
  - SELL vs index;
  - long/short net at 10 bp, with 30 bp sensitivity;
  - SELL with 2% borrow;
  - placebo rank against 1,000 shuffled score sets;
  - months remaining to the decision.

## Decision (month 24, with at least 4 non-overlapping 6-month periods)
- **PASS**, if all of these hold:
  - the IC CI excludes 0;
  - SELL is negative after 2% borrow;
  - placebo at or above the 95th percentile;
  - the text coefficient keeps |t| ≥ 2 after the distress, momentum and leverage controls.
- **FAIL**: IC ≤ 0, or the 90% CI lies entirely below 0.01.
- **Otherwise INCONCLUSIVE.**
- No interim decisions, no tuning, no new variants.
- Ledger: 1 trial plus the 6 prior text trials (7). DSR is reported on the ledger-wide count.

## Outcome of the pre-schedule check (2026-12-18)
Panel: Johnbrick S&P 500, 2009–2026. Results are in `prereg_hist_check.json`.

| Test | 6m IC (t) | SELL vs universe | L/S net |
|---|---|---|---|
| Full | 0.0174 (3.29) | -1.31% (t -2.5254) | +1.18% (t 1.5469) |
| (a) excluding names leaving within 12m | 0.0153 (2.92) | -1.34% (t -2.5807) | +1.18% (t 1.5622) |

**(b) Controls** (196 months):
- text coefficient: 0.0007, **t 0.07**;
- momentum: t -0.27;
- leverage: t -3.29;
- Altman-type: t 0.32;
- size: t 2.7.

**Diagnostics** (do not change the label):
- text alone on the Altman-covered sample: t 0.43;
- text with momentum, leverage and size on the full sample: t 1.11.

**Label: DISTRESS PROXY.**
- Under the controls, the signal is not separable from leverage, size and distress.
- Excluding near-term index leavers (a) does not remove it, but the control regression does.
- **The monthly schedule was not created.**

Altman-type score definition:
- 1.2·WC/TA + 3.3·EBIT/TA + 0.6·ME/TL + 1.0·Sales/TA.
- Retained earnings are not in the cached XBRL items, so that term is omitted.
- WC is proxied as cash + receivables + inventory − payables. EBIT is operating income.
- Coverage: a median of 243 names a month, mostly excluding financials.
