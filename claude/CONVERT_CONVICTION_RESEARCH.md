# convert_conviction_v1: does a point-in-time conviction score pick winning converts?

Date: 2026-12-20. Pre-registered in commit `1d4408c` (`convert_conviction_v1/PREREG.md`, `trials.csv`), before any extraction. 16 trials. Ledger: 924 → 940.

## Verdict: all 16 trials are INSUFFICIENT; nothing could be tested

**No conclusion is possible on whether conviction-ranked converts beat their stock, CWB/ICVT or sector ETFs, in any bucket.** Free point-in-time SEC XBRL does not carry convertible terms for enough issuers to meet the pre-registered minimum of 15 issuers per tier. This is a data null, not an economic null. No rule was loosened after the counts were seen.

## 1. Data availability

| Item | Result |
|---|---|
| Issuer identification (XBRL convertible-debt tags > 0, point-in-time) | 19,886 Russell 3000 issuer-months, about 120 issuers a month |
| Conversion price (`…ConversionPrice1` or 1000/`…ConversionRatio1`), point-in-time | Only 7,672 issuer-months. Most filers report convert terms in text or company-specific tags. |
| Both, with a valid return and a plausible K/S of 0.05–20 | **2,801 issuer-months, 141 issuers; a median of 16 issuers a month in total (maximum 39)** |
| Per bucket, median issuers a month | biotech 2, software 5, semis/hardware 1, other tech 1, other 6. **No month has 45 issuers in any bucket**, the minimum needed for three tiers of 15. |
| Overall top tier (C11/C12) | A median of 7 names a month, under the 15 required. The script produced numbers for these two; they are discarded as INSUFFICIENT under the rule. |
| Coupon / maturity / call terms | Coupon tag is ambiguous across debt instruments. Maturity dates are date-typed and not in companyfacts, so maturity was assumed to be issue + 5 years. Call terms are absent. |
| Bond-level prices | None free (TRACE is licensed). Convert returns were to be **simulated** (bond floor + CRR call); the code exists in `scripts/cv.py`, but no tier results are reported. |
| LLM arm (C16) | **Not run**, as pre-registered: no LLM API key of its own; 144A offering memoranda are not on EDGAR; clean post-cutoff windows fall after the panel ends (2024-06). |
| Sector ETFs | QQQ, XBI, IGV, SMH, CWB, ICVT and SPY were cached; not used, because no tiers formed |
| Chinese-market repos (ddxmy/cb-multifactor, SimpleQuant, skill-cb-analyzer, hermes-quant) | Use A-share data, which doesn't apply to US issuers. Their reported best result (double-low: about 1.8% a year, Sharpe 0.27 after costs) is the realistic ceiling to expect. |

## 2. Results table (bucket × arm × tier)

| Trial | Arm | Bucket / test | Design months | Confirmation months | Verdict |
|---|---|---|---|---|---|
| C01–C05 | A, mechanical | Overall, biotech, software, semis/hw, other tech: top − bottom third | 0 | 0 | INSUFFICIENT |
| C06–C10 | B, mechanical + sector add-ons | Same | 0 | 0 | INSUFFICIENT |
| C11 | A | Top-tier convert vs top-tier stock | (7 names) | (7 names) | INSUFFICIENT |
| C12 | A | Top-tier convert vs CWB | (7 names) | (7 names) | INSUFFICIENT |
| C13–C15 | A | Spread within balanced, busted and equity-like converts | 0 | 0 | INSUFFICIENT |
| C16 | C, LLM | Incremental value vs mechanical, clean vs leakage | — | — | INSUFFICIENT (not run) |

Returns, Sharpe, maxDD, hit rate, t, deflated Sharpe and FDR are not computed for any trial: there are no valid tier months. Tests 2 to 5 (convert vs stock/CWB/ETF capture, beta/correlation in stress vs calm, mechanical vs LLM, conviction by convert type) all depend on the same tiers and are equally INSUFFICIENT.

## 3. Verdict per arm and bucket

| Arm | Overall | Biotech | Software | AI/semis/hw | Other tech |
|---|---|---|---|---|---|
| A, mechanical | INSUFFICIENT | INSUFFICIENT | INSUFFICIENT | INSUFFICIENT | INSUFFICIENT |
| B, mechanical + sector | INSUFFICIENT | INSUFFICIENT | INSUFFICIENT | INSUFFICIENT | INSUFFICIENT |
| C, LLM | INSUFFICIENT | — | — | — | — |

**Nothing beats the stock or CWB, because nothing could be tested.**

## 4. Caveats, which also apply to any rerun with better data

- **Simulated payoffs.** A modelled convert is a deterministic function of its stock. Even with enough issuers, T1 and T2 would test stock selection passed through a convex payoff, not convert mispricing. New-issue underpricing, buy-and-hedge and the volatility-regime arbitrage ideas need real convert prices. They were not added: they would exceed the trial cap, and simulation cannot test them.
- **Premium paid.** The simulation ignores issuer call terms, so convert upside is overstated. Converts also carry about 2–3% of annual carry drag versus the stock in rising markets.
- **Small buckets.** Even complete term data would leave semis/hw and other tech near the 45-issuer minimum, given about 120 Russell issuers a month with convertible debt. Including non-Russell issuers and the record 2025 issuance would help, but needs prices beyond the panel's 2024-06 end.
- **Leakage.** Any LLM run on pre-cutoff filings is contaminated by the model's knowledge of outcomes. Clean windows start in 2025 or later.
- **Survivorship.** The panel's terminal treatment carries over: pessimistic values for missing exits and 90.02% final-price coverage. In the simulation, converts of bankrupt issuers would recover 30.

## 5. What would make this testable (free)

1. **Parse convert terms from EDGAR text:** the 8-K press releases and indentures for each offering (Items 1.01, 2.03 and 8.01; exhibits 4.x and 99.1) give conversion rate, coupon, maturity and call protection. EDGAR full-text search covers 2001 onward. This is a dedicated data build of several hours that adds no trials. Expected result: around 150–300 issuers a month, which is enough for the overall and biotech/software tiers, though probably not semis or other tech.
2. Then rerun the pre-registered 16 trials unchanged, using simulated prices.
3. Real convert prices (TRACE, paid) would still be needed to test mispricing or issue effects.

## Files

`convert_conviction_v1/` contains:
- `PREREG.md` and `trials.csv`
- `cv_results.csv`
- `cv_counts.json`
- `scripts/facts_cv.py` and `scripts/cv.py`

No raw data is committed.
