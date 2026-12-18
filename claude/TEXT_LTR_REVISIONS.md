# 10-K text change, learning to rank, conformal intervals, analyst revisions, delisting rule (2026-12-18)

**Research only.** v4, the existing forward tests, both scheduled tasks and production are unchanged.

Code and tests:
- `compass/hist/tenk.py` (tests `tests/test_hist_tenk.py`).
- Experiment scripts ran on the existing Johnbrick panel; results are in `claude/text_ltr_revisions_results.json`.

The tools suggested were used for their *methods*. They were re-implemented on our survivorship-free 857-company
panel and its own filing dates, rather than run on their universes, which are mostly current S&P constituents and
would reintroduce survivorship bias.

Overfitting controls:
- every variant tried is counted;
- deflated Sharpe ratio and Holm correction are reported;
- purged walk-forward with a 1-month embargo;
- random-label control.

## Summary

| Tool / idea | Result | Verdict |
|---|---|---|
| **10-K text change ("Lazy Prices")** | whole-document similarity: 6m IC 0.017 (t 3.3, Holm p 0.006), **incremental to v4 t 2.9**; SELL leg −1.3%/yr (t −2.5) | **only new lead**: frozen as `text-change-v1` (spec only, no schedule) |
| v4 + 25% text blend (2016+) | SELL −0.9% → **−1.7%/yr**; L/S +1.8% → **+2.5%/yr** (90% CI of the gain ≈ 0 to +1.4%); BUY unchanged; BUY drawdown −28.5% → −26.8% | promising, not significant enough to promote |
| LambdaRank (LightGBM) | IC 0.002 (t 0.3): worse than the random-label control (0.023) and v4 (0.037) | reject |
| LightGBM regression on the same features | IC 0.024 (t 2.7) < v4 0.037 | v4 stays |
| Conformal intervals (CQR) | 80% target, 79.2% achieved, the same as a volatility-model interval (79.2%) | calibrated, but no better than volatility |
| "Abstain" (drop the widest-interval third) | 2017+: SELL −0.8% → −1.9%/yr; full 2010+: −0.45%/yr, CI includes 0, first half 0; BUYs worse | hypothesis only |
| Analyst revisions (DoltHub, 2018+) | 5 signals, all \|t\| < 1.8; none incremental to v4 | reject (large caps) |
| Shumway delisting rule on 57 unresolved exits | v4 6m L/S +2.28% (0%), +2.24% (−30%), +2.20% (−55%), +2.14% (−100%) | conclusions insensitive |

## 1. 10-K text change

**Data.**
- 12,721 10-K filings (2007–2026) for all 785 CIKs in the panel, including predecessors and delisted companies.
- Downloaded from EDGAR with 0 errors.
- Only hashed word counts and sentence hashes are cached (`HIST_DIR/tenk`, 395 MB, not in git). No raw text is
  kept.

**Point-in-time handling.**
- A filing is usable the business day after EDGAR acceptance.
- It is compared with the same company's filing 9–15 months earlier.
- At each month end the latest filing within 460 days is used.

**Six pre-registered signals.** Similar (unchanged) filings are hypothesised to do better; industry-ranked; median
about 480 names a month.

| Signal | 6m IC (t) | 12m IC (t) | Incremental to v4 t | SELL vs universe | Holm p |
|---|---|---|---|---|---|
| **Cosine, whole document** | **0.017 (3.29)** | 0.025 (3.53) | **2.91** | −1.3%/yr (t −2.5) | **0.006** |
| Cosine, MD&A (Item 7) | 0.015 (2.03) | 0.020 (2.11) | 2.10 | −0.6% | 0.17 |
| Cosine, risk factors (Item 1A) | 0.007 (1.01) | 0.006 | 0.46 | −0.8% | 0.94 |
| New risk-factor sentences (fewer = better) | 0.001 (0.19) | 0.003 | −0.02 | −0.5% | 1 |
| Length change (shorter = better) | 0.006 (0.90) | 0.014 | 0.78 | −0.8% | 0.94 |
| Composite (three cosines) | 0.020 (2.61) | 0.025 | 2.31 | −1.3% (t −1.9) | 0.045 |

**Checks on the whole-document signal.**
- The deflated Sharpe ratio of its long/short (6 trials) is **0.49**. As a stand-alone long/short it is weak: +1.2%/yr
  (t 1.5).
- **Where it comes from:** companies that later leave the S&P 500 (IC 0.046, t 4.2); stayers show nothing (0.003).
  - Firms that rewrite their 10-K heavily are often deteriorating, restructuring or being acquired, and underperform.
  - This is legitimate in a point-in-time universe: exits are not known in advance.
  - It explains why a survivors-only test (IC 0.003) misses it, and why survivorship-biased replications on current
    constituents would understate it.
  - It also means the result depends on exit-month returns. The delisting sensitivity below shows these are not
    driving v4. Even so, the text signal's SELL leg should be re-checked with CRSP returns if they become available.
- **Stability:**
  - IC 2011–2018: 0.007; 2019–2026: 0.031; positive in 78% of years.
  - Long/short first half −0.2%/yr, second half +2.6%/yr.
  - The effect strengthened recently, which is the opposite of the usual post-publication decay. It still needs
    forward confirmation.

**Frozen candidate** (`claude/forward_test_text/text-change-v1/`):
- spec, in-sample baseline, and the 2026-11 snapshot of the blend BUY/SELL lists and the text SELL flags;
- weight 0.25 fixed a priori, not tuned;
- pass rule: ≥24 forward lists, blend long/short beats v4 with t ≥ 2, flagged names below the universe with t ≤ −2;
- monthly tracking has **not** been scheduled; that needs your go-ahead.

## 2. Learning to rank (LightGBM LambdaRank)

Setup:
- the 33 industry-ranked v4 features;
- label: 6-month return relative to the industry, scored in deciles; one query group per month;
- yearly refits 2016–2026, trained only on months whose labels end before the test year (6-month purge plus 1-month
  embargo);
- same hyperparameters for all models; no tuning.

| Model | 6m IC (t) | BUY vs universe | SELL vs universe | L/S net |
|---|---|---|---|---|
| v4 blend4 (frozen) | **0.037 (3.79)** | — | — | — |
| LGBM regression | 0.024 (2.74) | +1.8% | −0.2% | +1.1% |
| LambdaRank | 0.002 (0.26) | +0.4% | −0.3% | −0.1% |
| LambdaRank, random labels (control) | 0.023 (1.50) | +1.2% | −1.8% | +2.1% |
| v4 + LambdaRank rank average | — | +1.7% | −0.6% | +1.4% |

- LambdaRank is incremental to v4 at t −1.8, so it adds nothing.
- The control matters. A model trained on *shuffled* labels scored as well as real-label models, which shows that
  IC around 0.02 from these features is reachable by chance or structure alone.
- This matches the null results in the public learning-to-rank repositories. The "threefold Sharpe" claim in the
  literature (cross-sectional momentum, futures) does not transfer here.
- Deflated Sharpe of the best of 8 counted variants (v4 itself): 0.42.

## 3. Conformal prediction

- Method: LightGBM quantile models (10% and 90%), calibrated split-conformally (CQR) on the previous 12 months of
  completed out-of-sample predictions, across the cross-section.
- Baseline: a volatility-model interval (trailing 12-month volatility).
- Coverage: 79.2% for both against an 80% target. Calibration works, but conformal does no better than volatility,
  consistent with the TCP paper's own comparisons.
- Abstain rule (drop the widest-interval third from v4's lists):
  - SELLs looked stronger over 2017–2026 (−1.9% vs −0.8%/yr; same market beta).
  - Over 2010–2026 the gain is only −0.45%/yr, its 90% CI includes 0, the first half shows nothing, and BUYs get
    worse.
  - In effect this is a low-volatility filter, not a new source of information. Recorded as a hypothesis only.

## 4. Analyst revisions (DoltHub `post-no-preference/earnings`)

- Cloned (1.9 GB, `HIST_DIR/ext/dolt`, not in git).
- Coverage: weekly street-consensus snapshots from 2017-10, 7,138 symbols; about 441 panel names a month.
- Mapped to panel tickers only inside S&P membership; older estimates adjusted for splits.

| Signal (industry-ranked) | 1m IC (t) | 6m IC (t) | Incremental to v4 t |
|---|---|---|---|
| Current-year EPS revision (3 months, / price) | 0.012 (1.27) | 0.006 (0.31) | 0.25 |
| Next-year EPS revision | 0.008 (0.70) | 0.005 (0.23) | 0.15 |
| Most recent estimate − consensus | −0.006 | −0.017 (−1.80) | −1.71 |
| Low dispersion | −0.010 | −0.014 (−0.39) | −0.33 |
| Coverage change | −0.010 (−1.72) | 0.004 (0.44) | 0.38 |

- None survives correction.
- In large caps, revisions are priced quickly. Published revision effects come mostly from smaller, less-covered
  stocks, which this panel does not contain.
- Only 2018–2026 is tested; nothing is extrapolated to 2009.

## 5. Delisting rule (Shumway / Tidy Finance)

The 57 exits still labelled unresolved were given a terminal return in the month after their last price: 0%, −30%,
−55% or −100%.

| Terminal return | v4 BUY vs universe (6m) | SELL vs universe | L/S net |
|---|---|---|---|
| 0% | +1.95%/yr (t 3.6) | −1.17% | +2.28% (t 2.24) |
| −30% | +1.94% | −1.14% | +2.24% |
| −55% | +1.93% | −1.11% | +2.20% |
| −100% | +1.91% | −1.07% | +2.14% (t 2.11) |

- Most S&P exits are mergers, where the Shumway rule keeps the deal value, so the documented assumption is 0% (with
  the last price as a proxy for the deal value), plus this sensitivity.
- CRSP is still needed for true delisting returns.

## What this means for "buys beating sells"

- The one addition that improved the BUY−SELL spread out of v4's training window is the **10-K text-change
  signal**. It strengthens the SELL side; it does not improve BUYs.
- More complex models (learning to rank, conformal abstention) did not beat v4. Analyst revisions add nothing in
  large caps.
- Recommendation: run `text-change-v1` as a separate forward test, monthly and frozen, if you approve. Do not change
  v4.

## Update 2026-12-18: pre-schedule check

`text-change-v1` failed the pre-registered distress-control check: text t 0.07 after momentum, leverage, Altman-type and size controls. It is labelled **DISTRESS PROXY** and the forward schedule was not created. See `claude/forward_test_text/text-change-v1/PREREG.md`.
