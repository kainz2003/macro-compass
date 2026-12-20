# industry_regime_v1: pre-registration (written and pushed before any return was computed)

Date 2026-12-20. Ledger before: 783. This study registers **120 trials**: 20 hypotheses × 6 variants (EW, liquidity-capped) × (P, N, D). Ledger after: **903**. No hypothesis may be added, dropped or redefined after results are seen.

## Common design (inherits smallcap_edge_v1 data and cleaning rules unchanged)

**Universe and timing**
- Small caps (SC) are Russell 3000 point-in-time members ranked by size below 1,000, with the $1 minimum price at formation.
- Signals are formed at month-end t; the return is earned in month t+1. Returns are equal-weighted (EW) or liquidity-capped (LC).

**Windows**
- Discovery: formation months 2011-01..2016-12.
- Confirmation: formation months 2017-01..2022-12, run once.
- 2023–24 is not used; it was the earlier holdout.

**Legs**
- Within the industry subset, split at the cross-sectional median of the signal at t (halves), unless the hypothesis states groups.
- LS = predicted-good leg minus predicted-bad leg, so a positive LS always supports the hypothesis.
- If a leg has fewer than 25 stocks, that month is "thin" and is dropped.
- A hypothesis is **INSUFFICIENT SAMPLE** if more than 50% of its regime-on months in either window are thin, or if fewer than 12 usable regime-on months remain in either window. It is then reported but not tested.

**Industry codes**
- SEC SIC, the company's code in the SEC submissions file.
- Deviation, declared now: a free bulk point-in-time SIC history does not exist. The code is the current one, which may differ from the code at formation for a few firms. GICS is licensed and not used.

**Fundamentals**
- First-reported XBRL values, each usable only from its own filing date (unchanged).
- Bank items come from the same companyfacts store. The first tag found is used, in the order listed:
  - Deposits: `Deposits`.
  - Loans: `LoansAndLeasesReceivableNetReportedAmount`, then `LoansAndLeasesReceivableNetOfDeferredIncome`, then `LoansAndLeasesReceivableGrossCarryingAmount`, then `FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss`.
  - Deposit interest: `InterestExpenseDeposits`.
  - CRE loans: `LoansAndLeasesReceivableCommercialRealEstate`, then `LoansReceivableCommercialRealEstate`.

**Regimes**
- The regime is known at t. Market series use the month-end value at t. Monthly macro releases use the t−1 value (release lag).
- All thresholds are fixed here:

| Code | Rule | Source |
|---|---|---|
| HY_narrow | BAA10Y(t) − BAA10Y(t−3) < 0 | FRED BAA10Y. The ICE HY OAS on FRED has only 3 years of history, so Baa−10y is the declared credit proxy. |
| CR_widen | BAA10Y(t) − BAA10Y(t−3) > 0 | |
| CR_tight | BAA10Y(t) − BAA10Y(t−6) > 0 | |
| WTI_fall | WTI(t) < WTI(t−6) | DCOILWTICO |
| RIG_up | IPN213111N(t−1) > IPN213111N(t−7) | Industrial production, drilling oil and gas wells: the declared rig-count proxy, since Baker Hughes history is not on FRED. |
| RR_fall | DFII10(t) < DFII10(t−6) | |
| STEEP | slope(t) − slope(t−6) > 0 | slope = DGS10 − DGS2 |
| HIKE | FEDFUNDS(t−1) − FEDFUNDS(t−7) > +0.25 | |
| R_up | DGS10(t) − DGS10(t−6) > 0 | |
| ISM_up | NEWORDER first-release YoY(t−1) > 0 and > its value at t−4 | Declared ISM substitute: ISM is licensed and not on FRED. |
| SENT_neg | UMCSENT(t−1) < UMCSENT(t−13) | |
| MORT_fall | MORTGAGE30US(t) < MORTGAGE30US(t−6) | |
| none | Unconditional | |

**Primary statistic**
- The mean of LS over regime-on months in each window, with a Newey-West t (3 lags).
- Also reported, informationally: regime-off months and the on − off difference.

**Pass rule** (all must hold):
1. The sign is as predicted in both discovery and confirmation.
2. BH-FDR q < 0.10 on the full-sample (2011–22) regime-on p-value, with m = 903 (all ledger trials; earlier trials enter as their p if known, otherwise p = 1).
3. Deflated Sharpe > 0.95 with N = 903.
4. The net-of-mid-cost return is positive.
5. The sign holds in the N and D runs.

**Shrinkage**
- Empirical-Bayes (James-Stein) shrinkage of the 20 sign-aligned regime-on means toward their group mean.
- Groups: energy/materials (H1–4), financials/RE (H5–8), health/tech (H9–12), industrial/consumer/utilities (H13–16), cross-industry (H17–20).
- τ² = max(0, var(x) − mean(se²)). Both raw and shrunk values are reported.

**Weights**
- EW: equal weight.
- LC: weights ∝ min(ADV, the leg's median ADV), with at most 10% in one name.

**Costs**
- Per-side bps by ADV tier (<$1M / $1–10M / >$10M):
  - low: 50/25/10;
  - mid: 100/50/20;
  - high: 200/100/40.
- Borrow on the short leg, from characteristic proxies: free short-interest history starts only in 2021, so it cannot be used before then.
  - 0.5%/yr if mcap ≥ the SC median and price ≥ $5;
  - otherwise 3%/yr.
- **Un-shortable** names are excluded from the short leg: price < $3, or ADV < $200k, or the bottom decile of SC mcap.

**Capacity**
- The AUM at which the net-of-mid LS return reaches 0, using square-root impact on the smaller leg's ADV.

**Variants**

| Code | Run |
|---|---|
| P | Pessimistic terminal values for missing and unobserved exits (headline). |
| N | Without sye3124. |
| D | Size-derived (imputed mcap) rows excluded. |

Each is run with EW and LC: 6 per hypothesis.

## Hypotheses

Groups are SIC ranges. "Lev" = (ltd + std)/assets. "ND/EBITDA" = (ltd + std − cash)/(oi + da); EBITDA ≤ 0 ranks as highest.

| H | Industry (SIC) | Signal → good leg | Regime on | Predicted |
|---|---|---|---|---|
| 1 | E&P 1311, 1321 | Low ND/EBITDA | HY_narrow | LS > 0 |
| 2 | E&P 1311, 1321 | Low asset growth | WTI_fall | > 0 |
| 3 | Oilfield services 1381, 1382, 1389, 3533 | High fixed-cost share (sga + da)/rev | RIG_up | > 0 |
| 4 | Gold/silver and metal mining 1000, 1040, 1044 | High gross margin (low-cost proxy) | RR_fall | > 0 |
| 5 | Banks 6021, 6022, 6029, 6035, 6036 | High funding quality: average of the rank of deposits/loans (high) and deposit interest/deposits (low) | STEEP | > 0 |
| 6 | Banks (as H5) | Low CRE loans/total loans | HIKE | > 0 |
| 7 | Thrifts and mortgage lenders 6035, 6036, 6111, 6162, 6163 | Low loans/assets (declared duration proxy; fixed-rate share is not tagged) | R_up | > 0 |
| 8 | REITs 6798 | Low Lev | R_up | > 0 |
| 9 | Biotech/medtech 2834–2836, 3841, 3842, 3845, 8731 | Group: ni > 0 (good) vs ni ≤ 0 (bad) | R_up | > 0 |
| 10 | Health care 2833–2836, 3841–3845, 8000–8099, 8731 | Low rd/assets | CR_widen | > 0 |
| 11 | Software/hardware 7370–7379, 3570–3579 | Group: FCF = cfo − capex > 0 (good) vs ≤ 0 (bad) | R_up | > 0 |
| 12 | Semiconductors 3674 | Low YoY change in inventory days (inv/cogs·365) | none | > 0 |
| 13 | Industrials 3400–3599 ex 3570–3579, 3700–3799, 3810–3829, 8711 | High revenue growth (rev/rev_p − 1) | ISM_up | > 0 |
| 14 | Retail/restaurants 5200–5999 | Low Lev | SENT_neg | > 0 |
| 15 | Homebuilders/building products 1520–1531, 1700–1799, 2421, 2430–2439, 3270–3275, 3290, 5031, 5211 | Low Lev | MORT_fall | > 0 |
| 16 | Utilities 4900–4949 | Low average of the rank of Lev and payout (div/ni; ni ≤ 0 ranks high) | R_up | > 0 |
| 17 | All SC, within SIC2 | Low accruals (rank within SIC2) | none | > 0 |
| 18 | All SC, within SIC2 | Low net issuance (rank within SIC2) | none | > 0 |
| 19 | New Russell additions held Jul–Dec after addition | Non-cyclical additions (good) vs cyclical additions (bad). Cyclical SIC2 = 10–17, 24–26, 32–35, 37, 40–47, 50–51. | none | > 0 |
| 20 | All SC | Bottom 90% (good) vs top decile (bad) of the distress score = average rank of Lev (high), ROA (low), cash/assets (low), vol3 (high), price (low) | CR_tight | > 0, and on − off > 0 (informational) |

Repeats of earlier work:
- H17 and H18 are industry-neutral versions of the earlier universe-wide accruals and issuance sorts.
- H19 and H20 split earlier findings by industry and regime.

None of them re-runs an identical test.
