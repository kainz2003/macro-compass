# Convert-term parser, convert-conviction rerun and replications

Date: 2026-12-20. Pre-registrations:
- convert specs: commit `1d4408c`;
- replication specs and evaluation rules: `abb9764`, pushed before running.

Ledger: 940 → 961. The 16 reruns and 5 replication trials are logged under their original IDs. Parser validation counts as 0 trials.

## Bottom line

- **Nothing is VALIDATED.**
- The parser made the overall convert universe testable: a median of 218 issuers a month, up from 16.
- **C11 (top-tier convert vs top-tier stock): pre-registered verdict PASS (q 0.007), which stands.** A separately labelled **post-hoc reclassification marks it REJECTED**, because the convexity diagnostic shows the effect is not conviction: simulated converts beat their own stocks by more Sharpe in the bottom tier (+0.84) than the top tier (+0.31).
- **C01/C06 (overall conviction spread) are uninformative, not an edge:** +1.9%/yr, t 1.2, and the 95% CI (−1.1..5.1%/yr) includes zero. C12 (convert vs CWB) is not significant and is biased upward.
- **Replications:** the HY trend filter (R4a) is REJECTED, with an informative null. The convertible trend filter (R4b) is PROMISING on drawdown only. R1–R3 are INSUFFICIENT: no free Russell lists outside 2010–2023.

## 1. Parser accuracy and issuer counts

EDGAR full-text search over 8-K and 8-K/A filings, 2001–2024, using the phrases "convertible senior notes" plus "conversion rate" or "conversion price":
- 11,412 documents;
- 3,257 term records;
- **1,506 issues from 872 issuers**.

The point-in-time date is the filing date. An amendment is a new record. Two quarters that failed on the server were re-queried.

**Hand-check of 50 random issuers against the source text:**

| Field | Values extracted | Wrong | Error rate | Used? |
|---|---|---|---|---|
| Coupon | 50 | 0 | 0% | yes |
| Maturity | 50 | 0 | 0% | yes |
| Conversion price/rate | 50 | 5 | 10.0% | yes (at the limit) |
| Call protection | 22 | 1 | 4.5% | yes (not used by the rubric) |
| Principal | 50 | 8 | 16% | **dropped** |
| Premium (stated) | 23 | 5 | 22% | **dropped** |
| Put dates | 5 | 2 | 40% | **dropped** |
| Settlement type | 13 | 4 | 31% | **dropped** |

**Main error sources:**
- the capped-call cap price parsed as the premium;
- sibling instruments (term loans, senior notes, over-allotment options) parsed as principal;
- exchange 8-Ks that mix old-note and new-note terms.

**Consequences of dropping principal:**
- The "size vs market cap" half of the terms component and the biotech "cash vs converts due" add-on are missing.
- Premium is computed from the conversion price and stock price, as before.
- A convert counts as outstanding from its filing date to its stated maturity. Early conversions and repurchases are unknown.

**Borderline field and tested rubric.** The conversion-price field is borderline: its error rate is exactly 10%, the maximum allowed. The tested rubric is therefore not the full pre-registered one: both principal-based terms (convert size vs market cap, and biotech cash vs converts due) were dropped after principal failed validation.

**Issuers per month in the Russell panel (2010-07..2024-06, 168 months):**

| Bucket | Median | 10th pct | Max | Months ≥ 45 (minimum for 3 tiers of 15) |
|---|---|---|---|---|
| Overall | 218 | 170 | 321 | 168 |
| Biotech | 36 | 18 | 51 | 16 |
| Software | 25 | 10 | 62 | 53 |
| Semis/hw | 20 | 13 | 24 | 0 |
| Other tech | 18 | 14 | 26 | 0 |
| Other | 125 | 111 | 172 | 168 |

Medians by year are in `issuers_per_year_median.csv`; software grows from 10 in 2010 to 53–57 in 2020–24. **All four sector buckets stay INSUFFICIENT**: none reaches 45 issuers in at least half of its design and confirmation months. The minimum was not loosened.

## 2. Convert-conviction rerun (payoffs are SIMULATED)

The spread is in %/month, net of 25 bps per round trip.

| ID | Arm / bucket | Tier test | Design | Confirm | Full net | t | Sharpe | maxDD | Hit | DSR (N = 16) | No sye3124 (t) | Effect, %/yr (95% CI) | MDE, %/yr | Original verdict | Grade |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C01 | A, overall | Top − bottom | 0.13 | 0.20 | 0.16 | 1.23 | 0.29 | −13% | 53% | 0.01 | 1.15 | 1.9 (−1.1..5.1) | 4.4 | FAIL | **Uninformative** (CI includes 0) |
| C06 | B, overall | Top − bottom | 0.12 | 0.19 | 0.15 | 1.21 | 0.28 | −15% | 57% | 0.01 | 1.09 | 1.8 (−1.1..4.8) | 4.3 | FAIL | **Uninformative** (CI includes 0) |
| C13 | A, balanced | Top − bottom | −0.05 | −0.13 | −0.10 | −0.53 | −0.16 | −25% | 45% | 0.00 | −0.61 | −1.2 (−5.4..3.1) | 6.1 | FAIL | REJECTED |
| C14 | A, busted | Top − bottom | 0.04 | −0.08 | −0.02 | −0.22 | −0.06 | −20% | 51% | 0.00 | 0.04 | −0.3 (−2.6..2.0) | 3.3 | FAIL | REJECTED (CI just reaches 2%) |
| C15 | A, equity-like | Top − bottom | −0.09 | 0.87 | 0.43 | 1.58 | 0.46 | −19% | 54% | 0.06 | 1.66 | 5.2 (−1.2..11.6) | 9.2 | FAIL | REJECTED (sign flip) |
| C11 | A, overall | Top-tier convert − top-tier stock, ΔSharpe | +0.52 | +0.13 | +0.27 (90% CI 0.16..0.38) | p 0.001 | — | — | — | — | — | — | — | **PASS (pre-registered; q 0.007)** | Post-hoc reclassification: **REJECTED** (convexity diagnostic, below) |
| C12 | A, overall | Top-tier convert − CWB, ΔSharpe | +0.24 | +0.09 | +0.16 (0.00..0.38) | p 0.12 | — | — | — | — | — | — | — | FAIL | PROMISING (biased up) |
| C02–C05, C07–C10 | Sector buckets | — | — | — | — | — | — | — | — | — | — | — | — | INSUFFICIENT | INSUFFICIENT |
| C16 | LLM | — | — | — | — | — | — | — | — | — | — | — | — | INSUFFICIENT | INSUFFICIENT |

**Effective trials:** the five spread series form **one correlation cluster** (|ρ| > 0.5). With the two Sharpe-difference tests, that makes 3 effective trials. BH q across effective trials: C01 and C06 0.14, C12 0.12. Deflated Sharpe ≤ 0.06 everywhere, so nothing is VALIDATED.

**Answers to the questions asked:**
- **Does conviction beat the stock?** C11 passed under the pre-registered rule, and that verdict is not overwritten. Under post-hoc reclassification it is REJECTED, because the advantage does not come from conviction. The diagnostic (convert − stock Sharpe: top +0.31, middle +0.54, bottom +0.84) shows the modelled convexity and coupon help *low*-conviction names most.
- **Does it beat CWB?** Not significantly. Simulated converts have no issuer calls, which biases them upward.
- **Does conviction matter more for balanced converts?** No: the balanced spread is negative (C13).
- **Is any null informative?** Not really. Every 95% CI except C14's reaches above 2%/yr, and C14 sits at the boundary.

**LLM arm:** still INSUFFICIENT and blocked. This environment has no LLM API key of its own, and the session's model credentials are not used for research scoring. The parsed 8-Ks would serve as point-in-time documents, but 144A offering memoranda are not on EDGAR, and clean post-cutoff windows fall after the panel ends (2024-06).

## 3. Replications (new data only)

| ID | Original | New sample | n | ΔSharpe vs buy-and-hold (90% CI) | Return diff, %/yr (95% CI) | MDE, %/yr | Raw p | q (2 effective) | DSR | maxDD vs B&H | Grade |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R4a | S1a, HYG 10m MA | VWEHX 1985-11..2007-03 | 257 | −0.00 (−0.23..0.21) | −0.7 (−1.9..0.5) | 1.7 | 0.99 | 0.99 | 0.02 | −11% vs −13% | **REJECTED**; informative null (CI excludes > +2%/yr) |
| R4b | S3a, CWB 10m MA | FCVSX 1987-11..2009-03 | 257 | +0.09 (−0.26..0.45) | −0.5 (−5.9..4.9) | 7.7 | 0.72 | 0.99 | 0.08 | **−32% vs −55%** | **PROMISING** (drawdown control; not a return edge) |
| R1 | Liquid − illiquid small caps | Russell lists outside 2010–23 | — | — | — | — | — | — | — | — | INSUFFICIENT (no free lists; iShares historical-holdings endpoint blocked) |
| R2 | Russell additions | Same | — | — | — | — | — | — | — | — | INSUFFICIENT |
| R3 | Gross profitability | Same; pre-2010 small-cap XBRL not free | — | — | — | — | — | — | — | — | INSUFFICIENT |

The R4a and R4b strategy series correlate at ρ = 0.48, so they count as 2 effective trials. Neither R4 result reaches significance.

## 4. Data limits and caveats

- **Simulated payoffs.** Convert returns are a bond floor plus a CRR call on real stock prices, with no issuer calls, a fixed credit spread (Baa−10y + 3%) and volatility held at formation. This rewards convexity mechanically, as C11 shows. Mispricing, new-issue effects and hedged arbitrage cannot be tested without real prices (TRACE, licensed).
- **Parser.** The conversion-price error rate is exactly at the 10% limit. Exchange 8-Ks mix old and new terms. Coverage is limited to "convertible senior notes" filings with a press release or indenture. Early extinguishments are unknown, so some converts are counted as outstanding after they were retired.
- **Small buckets.** The sector questions (biotech, software, semis, other tech) remain unanswered even with parsed data.
- **Universe and survivorship.** The Russell panel with pessimistic terminal values for 266 names and 90.02% final-price coverage. The no-sye3124 runs change t by at most 0.1.
- **R4 samples.** Mutual-fund NAV returns, not ETFs, with funds' frequent-trading limits. FCVSX is an active fund, not an index.
- **Premium paid.** Converts give up upside relative to stock: in this sample the top-tier simulated convert trails its stock in strong markets, and the Sharpe advantage comes only from cutting losses.
- **Leakage.** None for the mechanical arms, which use point-in-time filing dates. The LLM arm was not run.

## Closure

1. **The convert-conviction line is closed.** There will be no further trials, no more simulated-payoff analyses and no new thresholds. The LLM arm and all four sector buckets stay INSUFFICIENT.
2. **R1–R3 stay INSUFFICIENT.** No substitute universe will be built. These are data requirements, not tasks; they would be needed before any replication:
   - point-in-time Russell 3000/2000 membership history outside 2010–2023 (2024 and later, and before 2010);
   - CRSP-quality small-cap data: delisting returns, complete dead-name prices and point-in-time fundamentals before XBRL.
3. **Final ledger: 961 trials.**

## Files

**`convert_conviction_v1/rerun/`:**
- `parser_validation.csv`
- issuer counts (`issuers_per_month_summary.csv`, `issuers_per_year_median.csv`, `parse_stats.json`)
- `cv2_results.csv`, `cv2n_results.csv` (no sye3124), `cv2_eval.csv`
- `trials_rerun.csv`
- `scripts/`: `fts.py`, `fetch.py`, `parse.py`, `cv2.py`, `cv2n.py`

**`replication_v1/`:**
- `PREREG_REPLICATION.md`, `trials.csv`, `r4_results.csv`
- `scripts/r4.py`

No raw filings or prices are committed.
