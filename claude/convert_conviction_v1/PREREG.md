# convert_conviction_v1: pre-registration (pushed before any data extraction or return calculation)

Date: 2026-12-20. There are 16 trials, listed in `trials.csv`. Ledger: 924 → 940. The deflated Sharpe is reported at N = 16 and N = 940. FDR (BH, q < 0.10) is applied across all trials that are run.

## Universe

- **Issuers:** Russell 3000 point-in-time members (reusing the smallcap_edge_v1 panel, so CIK identity, terminal values and the data caveats carry over) that have convertible debt outstanding in point-in-time XBRL: any of `ConvertibleNotesPayable`, `ConvertibleNotesPayableCurrent`, `ConvertibleDebtNoncurrent`, `ConvertibleDebt`, `ConvertibleDebtCurrent` greater than 0, with the latest value filed at or before the formation date.
- **Filing lag:** at least one quarter, which is satisfied because only filed values are used.
- **Industry buckets** use the current SEC SIC (point-in-time SIC is not free; declared):

  | Bucket | SIC codes |
  |---|---|
  | biotech | 2833–2836, 8731 |
  | software | 7370–7379 |
  | semis_hw | 3570–3579, 3670–3679 |
  | other_tech | 3660–3669, 3810–3829, 3861, 4810–4899 |
  | other | everything else |

  A bucket-month is used only if each tier has at least 15 issuers, meaning at least 45 issuers in total. A bucket with fewer than 50% usable months in either period is INSUFFICIENT.
- **Windows:** formation months 2011-01..2017-12 (design) and 2018-01..2024-05 (confirmation, opened once). The returns earned run through 2024-06, which is the end of the panel.

## Convert terms (point-in-time XBRL)

- **Conversion price:** `DebtInstrumentConvertibleConversionPrice1`, or 1000 / `DebtInstrumentConvertibleConversionRatio1`.
- **Coupon:** `DebtInstrumentInterestRateStatedPercentage`. This tag can belong to other debt; that ambiguity is declared. Default 2% if missing.
- **Maturity:** issue date + 5 years. The issue date is the first period-end at which a conversion price appears. XBRL maturity dates are date-typed and are not in companyfacts; declared.
- **Size:** convert face / mcap.
- **Call terms:** not available in XBRL. Issuer calls are not modelled, which overstates upside; declared.
- **Multiple converts:** the most recently appearing conversion price is used.

## Convert prices: SIMULATED

No free US bond-level prices exist; TRACE is licensed.

**Pricing model (inputs at month-end):**
- Price per 100 face = bond floor (coupons plus par discounted at the 10y Treasury + Baa−10y + 3%) + conversion ratio × CRR American call (100 steps).
- Underlying: the raw stock price at the conversion price.
- Volatility: vol3 annualised, clipped to [0.2, 1.5], held at the formation value.
- Rate: the 10y Treasury.

**Monthly return:**
- Return = (P(t+1) + coupon/12) / P(t) − 1.
- P(t+1) reprices at the stock price at t+1, with tenor reduced by 1 month and the rate and spread at t+1.

**Terminal events:**

| Event | Convert value |
|---|---|
| Bankruptcy or listing failure | Recovery 30 |
| Merger | max(conversion value, 100) |
| Unknown exit | Model price at a stock return of −30% |

**Delta** = the CRR option delta × conversion ratio × S / P. Types: equity-like > 0.7, balanced 0.4–0.7, busted/yield < 0.4.

**Costs:** 25 bps per convert round trip (12.5 per side) × turnover. Stock legs pay 10 bps per side. Results are reported gross and net. No hedged tests, so no borrow cost.

**Caveat:** a simulated convert is a deterministic function of its stock. T1 and T2 therefore test whether conviction picks stocks whose convex payoff does well. They cannot test convert mispricing or new-issue underpricing, which would need real prices. Those ideas are not tested.

## Scores (cross-sectional within bucket-month; ranks mapped to 0–5)

**Arm A (base):** the average of the components available, with at least 4 required.

| Component | Definition |
|---|---|
| Revenue growth | rev / rev_p − 1 |
| Margin trend | Δ gross margin (dgm) |
| Runway and leverage | Average rank of: cash / max(−cfo, 0), with ∞ when cfo ≥ 0; and −lev |
| Insider buying | ins3 (unique Form 4 open-market buyers, last 3 months): 0 if none, otherwise 5 |
| Maturity wall | Years to the assumed maturity; longer scores higher |
| Convert terms | Average rank of −premium and −(face/mcap) |

**Arm B:** Arm A + sector add-ons, averaged.

| Bucket | Add-ons | Not available in XBRL |
|---|---|---|
| biotech | Runway in quarters; cash / convert face | Pipeline stage mix, partner/royalty share |
| software | Revenue growth; FCF margin; −SBC/revenue; Rule of 40 (growth + FCF margin) | Net retention |
| semis_hw | Gross-margin trend; −(capex + R&D)/revenue; RPO/revenue where present | Customer concentration |
| other_tech | Growth − leverage rank; margin trend | |

**Tiers:** thirds of the score within the bucket-month. Portfolios are equal-weighted. Signals use month-end t; returns are earned in t+1.

## Arm C: LLM (C16)

Arm C is pre-registered as **NOT RUN** for the following reasons:
1. This environment has no LLM API key of its own, and the session's own model credentials are not used for research scoring.
2. Most US converts are Rule 144A. Their offering memoranda are not on EDGAR; only 8-K press releases are.
3. Clean post-cutoff windows would fall after 2025, beyond the panel's end (2024-06).

C16 is counted as a trial and reported as INSUFFICIENT.

## Pass rule

A trial PASSES only if all of these hold:
1. The statistic has the predicted sign (> 0) in both design and confirmation.
2. The full-period net statistic is > 0.
3. BH q < 0.10 over all run trials. The p-value comes from the Newey-West t; for C11 and C12 it comes from the block bootstrap of the Sharpe difference.

## Also reported

- top-tier convert vs top-tier stock vs CWB/ICVT vs the sector ETF (XBI, IGV, SMH, QQQ): Sharpe, drawdown, up/down capture;
- beta and correlation to SPY, QQQ and the sector ETF, in stress (VIX ≥ 25) and calm (VIX ≤ 15);
- block-bootstrap 90% CI of the tier spread;
- deflated Sharpe.
