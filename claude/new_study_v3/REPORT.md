# new_study_v3: results

**Separate ledger with 8 trials.** The pre-registration (`PREREG.md`, commit cffb458) was committed before any data was pulled. The analysis is `scripts/ns3.py`. Per-trial output is in `results.csv`, `trials.csv` and `coverage.json`. No raw data is in git.

## Results

**How to read the effect columns:**
- The effect is the tradable effect in the predicted direction, net of costs.
- H1/H2: per event, net of 20 bps. Because the predicted sign is negative, effect = −CAR − cost. H1a is descriptive and carries no cost.
- H5: annualized strategy return minus buy-and-hold, net of 10 bps per switch.
- The 95% CI, MDE (80% power), raw p and Bonferroni p (×8) are all pooled across both splits. Standard errors are clustered by event month (H1/H2) or Newey-West (H5).

| Trial | Test | n design / confirm | Effect design | Effect confirm | Pooled effect [95% CI] | MDE80 | p raw | p Bonf | Verdict | Informative null? |
|---|---|---|---|---|---|---|---|---|---|---|
| N3-H1a | convert announcement CAR[−1,+1] (descriptive) | 276 / 457 | +0.78% | +1.99% | **+1.53%** [0.97, 2.10] (i.e. CAR −1.5%) | 0.80% | <1e-6 | <1e-5 | VALIDATED (descriptive, not tradable) | n/a |
| N3-H1b | short drift CAR[+2,+60] | 276 / 457 | −2.11% | −1.43% | −1.68% [−3.71, +0.34] | 2.89% | 0.15 | 1.0 | REJECTED | **yes** (CI < +1%) |
| N3-H2 | weak-terms top−bottom tercile CAR[+2,+252] | 184 / 305 | +6.08% | −8.95% | −3.29% [−13.9, +7.3] | 15.1% | 0.57 | 1.0 | REJECTED (sign flip) | no |
| N3-H3 | LLM vs Loughran-McDonald | n/a | n/a | n/a | n/a | n/a | n/a | n/a | INSUFFICIENT (no own API key; not substituted) | n/a |
| N3-H4 | LLM leakage 2×2 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | INSUFFICIENT (same) | n/a |
| N3-H5a | 10m SMA, GLD (2005–2026) | 149 / 106 mo | −2.79%/yr | −1.63%/yr | −2.31%/yr [−6.1, +1.5] | 5.4% | 0.24 | 1.0 | REJECTED | **yes** (CI < +2%) |
| N3-H5b | 10m SMA, VNQ (2005–2026) | 151 / 106 mo | −3.42%/yr | −3.59%/yr | −3.49%/yr [−8.9, +1.95] | 7.8% | 0.21 | 1.0 | REJECTED | **yes**, marginally |
| N3-H5c | 10m SMA, PREMX (1995–2026) | 224 / 150 mo | −0.21%/yr | −1.17%/yr | −0.60%/yr [−3.3, +2.1] | 3.9% | 0.67 | 1.0 | REJECTED | no (CI reaches +2.1%) |

**H5 risk statistics (strategy vs buy-and-hold):**

| | Sharpe | Max drawdown | Switches |
|---|---|---|---|
| GLD | 0.49 vs 0.53 | −39% vs −42% | 38 |
| VNQ | 0.25 vs 0.32 | −48% vs −69% | 43 |
| PREMX | 0.59 vs 0.46 | −21% vs −37% | 42 |

H5 design splits run to 2017-12 for GLD and VNQ, and to the first 60% of history for PREMX.

**H1a sign convention.** The effect is shown in the predicted direction: +1.53% means the stock underperformed its size benchmark by 1.53% over days −1..+1. That is smaller than the 2000–08 literature prior (−4.6%) and close to the 1984–99 figure (−1.7%). It is significant in both splits. It is not tradable, because the window starts the day before the filing.

## Data availability

- **Prices:** yfinance (1.9.0) worked.
  - 446 of 527 tickers returned history. 81 returned nothing, mostly delisted or acquired names (TWTR, SPLK, ZEN, WLL, …).
  - The Stooq backup was not needed for the ETFs and fund. It was not tried for the delisted issuers, because Stooq does not carry delisted US names either.
  - GLD, VNQ and PREMX histories were complete.
- **Events:**
  - 1,506 parsed issues from 872 issuers.
  - 988 issues have a CIK-validated ticker: 824 from SEC `company_tickers.json` (current) and 164 from the non-departed Russell master. Departed Russell tickers were excluded to avoid ticker recycling.
  - 853 issues have a Yahoo history.
  - 733 events have a computable CAR (≥80% of window days); 734 have CAR[+2,+252].
  - In short, **49% of issues are usable.**
- **Size benchmark:**
  - Ken French daily ME deciles (data to 2026-10-30) and NYSE ME breakpoints.
  - Shares come from SEC dei `EntityCommonStockSharesOutstanding` filed before day 0, priced at the raw close on day −2 (split-unadjusted using Yahoo's split history).
  - **28%** of H1 events used the decile 1–5 fallback, mostly pre-2009 ones.
- **H2:**
  - 1,071 issues had ≥2 of 3 composite inputs.
  - 489 top or bottom tercile events had 12-month CARs: 184 design, 305 confirm.
- **T-bills:** FRED DTB3, cached.
- **LLM:** the environment has no research API key of its own. H3 and H4 stop at INSUFFICIENT. The session's own model credentials were deliberately not used.

## Caveats

1. **Survivorship.** Issuers that were later acquired, delisted or bankrupt mostly have no Yahoo history, so they drop out. This biases long-horizon CARs (H1b, and H2 especially) upward, because failures are missing. H1b's positive drift (opposite to the predicted underperformance) may partly reflect this. The H1a window is too short to be much affected.
2. **Parser fields.**
   - The conversion price used in the H2 premium is borderline, with 10% error in validation.
   - A missing call date was treated as missing, not as "non-callable", per the pre-registration. So the call-protection input is often absent and the composite often rests on premium and coupon.
3. **Day 0** is the first parsed 8-K filing date. Pricing 8-Ks sometimes follow a launch press release by one day, which [−1,+1] covers.
4. **Benchmark.** It is a value-weighted size decile, not a characteristics-matched peer group. 28% of events use the coarse fallback.
5. **Data quality.** Yahoo adjusted closes for small issuers can contain errors. CARs were not winsorized, because that was not pre-registered.
6. **Choices made at implementation.** The Newey-West lag follows the standard rule, floor(4·(T/100)^(2/9)). Bonferroni and the informative-null CI use the pooled sample, while sign consistency uses the two splits. All of these are disclosed here and were not tuned.
7. **Sample period.** The sample starts in 2001, so the pre-2000 vs arbitrage-era contrast could not be tested.

## What was and wasn't learned

**Learned:**
- Convertible issue announcements still come with a reliable negative stock reaction. It is about −1.5% over [−1,+1], significant in both splits and far beyond Bonferroni. It is smaller than in the 2000s, plausibly because hedge-fund shorting now happens at pricing and the announcement itself is less of a surprise. That reaction is not tradable from the filing.
- The supposed post-issue underperformance does not show up in this survivor-tilted sample. The 60-day drift is slightly positive, and the CI rules out a short-side edge of ≥1% per event net. So there is no exploitable post-filing short.
- The 10-month trend filter adds no net return on gold or REITs; for both, the CI rules out ≥2%/yr.
- On REITs and EM bonds, the trend filter roughly halves maximum drawdown at the cost of return. That makes it a risk-control tool, not alpha.

**Not learned:**
- Whether parser-derived "weak terms" predict returns. H2 flipped sign between splits, and its CI is too wide (MDE 15%) to say anything.
- Whether the filter helps PREMX by ≥2%/yr: the CI does not exclude it.
- Anything about LLM sentiment or leakage. There was no API key, and nothing was substituted.
- Whether the H1b and H2 results survive once delisted issuers are included. That needs a CRSP-quality price source covering dead names.
