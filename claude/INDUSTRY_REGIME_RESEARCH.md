# industry_regime_v1: 20 industry × regime small-cap hypotheses (pre-registered)

Date: 2026-12-20. Pre-registration: `industry_regime_v1/PREREG.md`, pushed in commit `8a01b11` before any return was computed. 120 trials (20 hypotheses × EW/LC × P/N/D). Ledger: 783 → **903**. All correction thresholds use N = 903.

## Result: none of the 20 hypotheses passes

- **10 of 20 are INSUFFICIENT SAMPLE.** In the Russell 3000 small-cap universe, the industry halves fall below 25 stocks per leg.
- Of the 10 that could be tested, **2 keep the predicted sign in both windows (H5, H9)**. Neither is significant: the best confirmation t is 1.49, every BH q = 1.0 and every deflated Sharpe is ≤ 0.01.
- **H5 is negative after costs.**
- As pre-registered, no substitute hypotheses were searched for.

Every figure inherits the data caveats from the previous study:
- 90.02% final-price coverage with zero margin;
- the 266 missing names at pessimistic terminal values (P);
- sye3124 removed (N);
- imputed market caps excluded (D);
- 3.2% of member-years with no price data at all.

## Table (EW, P run, regime-on months)

Returns are in %/month; shrunk values are in brackets. The **discovery** window covers formation months 2011–16 and the **confirmation** window 2017–22.

| H | Regime | Median good/bad leg size | Discovery mean (shrunk) | Discovery t | Confirmation mean (shrunk) | Confirmation t | 2011–22 mean (shrunk) | p | BH q (m = 903) | DSR (N = 903) | Net of costs low/mid/high | Capacity | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | HY_narrow | 14/10 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 2 | WTI_fall | 18/13 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 3 | RIG_up | 6/5 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 4 | RR_fall | 1/0 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 5 | STEEP | 75/63 | 0.01 (-0.08) | 0.05 | 0.09 (0.11) | 0.25 | 0.05 (0.03) | 0.81 | 1.00 | 0.001 | -0.25/-0.37/-0.63 | 0 | sign both |
| 6 | HIKE | 5/3 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 7 | R_up | 13/10 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 8 | R_up | 42/40 | -0.17 (-0.08) | -0.76 | 0.12 (0.11) | 0.48 | 0.01 (0.03) | 0.96 | 1.00 | 0.000 | -0.15/-0.19/-0.27 | 0 | fail |
| 9 | R_up | 52/126 | 0.64 (0.17) | 0.75 | 1.03 (0.63) | 1.49 | 0.88 (0.67) | 0.11 | 1.00 | 0.008 | 0.62/0.53/0.35 | $3.2M | sign both |
| 10 | CR_widen | 132/96 | -0.80 (-0.38) | -1.08 | -0.37 (0.10) | -0.43 | -0.57 (-0.35) | 0.32 | 1.00 | 0.000 | -0.83/-0.94/-1.16 | 0 | fail |
| 11 | R_up | 70/19 | 0.21 () |  | 1.00 () | 0.95 | 0.72 () | 0.34 | 1.00 |  | 0.48/0.39/0.21 |  | INSUFFICIENT |
| 12 | none | 14/12 | 0.57 () |  |  () |  | 0.57 () |  | 1.00 |  | 0.32/0.22/0.01 |  | INSUFFICIENT |
| 13 | ISM_up | 55/48 | -0.09 (-0.03) | -0.24 | -0.41 (-0.43) | -0.72 | -0.30 (-0.29) | 0.44 | 1.00 | 0.000 | -0.53/-0.63/-0.82 | 0 | fail |
| 14 | SENT_neg | 45/41 | 0.03 (-0.03) | 0.06 | -0.45 (-0.43) | -0.87 | -0.28 (-0.29) | 0.44 | 1.00 | 0.000 | -0.49/-0.56/-0.68 | 0 | fail |
| 15 | MORT_fall | 16/14 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 16 | R_up | 15/12 |  () |  |  () |  |  () |  | 1.00 |  | // |  | INSUFFICIENT |
| 17 | none | 712/637 | -0.05 (0.01) | -0.52 | -0.00 (-0.28) | -0.03 | -0.03 (0.21) | 0.77 | 1.00 | 0.000 | -0.26/-0.36/-0.55 | 0 | fail |
| 18 | none | 680/607 | -0.01 (0.07) | -0.06 | 0.04 (-0.28) | 0.20 | 0.02 (0.21) | 0.89 | 1.00 | 0.000 | -0.21/-0.32/-0.53 | 0 | fail |
| 19 | none | 245/36 | 1.15 (0.66) | 1.30 | -0.21 (-0.28) | -0.17 | 0.54 (0.21) | 0.48 | 1.00 | 0.007 | 0.10/-0.19/-0.78 | 0 | fail |
| 20 | CR_tight | 1349/94 | 1.31 (0.67) | 1.37 | -0.94 (-0.28) | -0.96 | 0.30 (0.21) | 0.69 | 1.00 | 0.001 | -0.03/-0.18/-0.48 | 0 | fail |

Capacity is the AUM at which net-of-mid return reaches zero; it is 0 wherever the net return is already ≤ 0. Full statistics for all 120 trials are in `industry_regime_v1/ir_all.csv`, including the LC, N and D variants, the regime-off mean, the on − off difference, Bonferroni, turnover and borrow cost.

## Insufficient sample (reported, not tested)

These hypotheses had fewer than 25 names per leg in more than 50% of their regime-on months:

| H | Universe | Median names per leg (good/bad) |
|---|---|---|
| H1 | E&P leverage | 14/10 |
| H2 | E&P asset growth | 18/13 |
| H3 | Oilfield services | 6/5 |
| H4 | Gold/silver miners | 1/0 |
| H6 | Bank CRE share | 5/3. The XBRL CRE-loan tag is rarely reported by small banks. |
| H7 | Thrift/mortgage duration proxy | 13/10 |
| H11 | Software/hardware | FCF ≤ 0 leg only 19.5 |
| H12 | Semiconductors | 14/12 |
| H15 | Homebuilders/building products | 16/14 |
| H16 | Utilities | 15/12 |

Most industry-specific mechanisms cannot be tested in a 2,000-name small-cap universe with a 25-per-leg minimum. Larger industries (banks, health care, REITs, retail, industrials) were testable.

## The two hypotheses that kept their sign (neither is a candidate)

| | H9: profitable vs cash-burning biotech/medtech when 10y yields are rising | H5: bank funding quality when the curve steepens |
|---|---|---|
| Discovery | +0.64%/mo, t 0.75 | +0.01%/mo, t 0.05 |
| Confirmation | +1.03%/mo, t 1.49 | +0.09%/mo, t 0.25 |
| Shrunk (2011–22) | 0.67 | 0.03 |
| Net of mid costs | +0.53 | −0.37 |
| p (2011–22) | 0.105 | 0.81 |
| BH q | 1.0 | 1.0 |
| DSR | 0.008 | 0.001 |
| Capacity | ~$3M (short leg is cash burners; borrow modelled at 3%/yr for most) | 0 |
| N run t | 1.69 | 0.48 |
| D run t | 1.84 | 0.12 |
| LC confirmation t | 1.30 | 0.51 |
| Confidence | **Very low.** The economic story is plausible (rising discount rates hurt long-duration cash burners), but it is not distinguishable from noise after 903 trials. | **None.** The effect is close to zero. |

## Notable failures

- **H19 (cyclical Russell additions underperform more):** discovery t = 1.30 in the predicted direction, confirmation t = −0.17. The sign flips, so it fails. The earlier finding that additions underperform does not depend on industry.
- **H20 (distress underperforms more when credit tightens):** discovery t = 1.37, confirmation t = −0.96. The sign flips, so it fails.
- **H17 (industry-neutral accruals):** t = −0.29 over 2011–22. **H18 (industry-neutral issuance):** t = 0.14. Neither works within industries, matching the universe-wide nulls in smallcap_edge_v1.
- **H10 (R&D-heavy health care when spreads widen):** wrong sign in both windows (t = −1.08 and −0.43).
- **H13 (industrial growth in expansions)** and **H14 (levered retail when sentiment falls):** wrong sign in confirmation.
- **H8 (low-leverage REITs when 10y yields rise):** sign flips (t = −0.76, then +0.48).

## Declared deviations and checks

**Proxies and substitutes, all declared in the pre-registration before testing:**
- Baa−10y for the HY spread;
- industrial production of drilling oil and gas wells for the rig count;
- NEWORDER first-release YoY for ISM;
- current SIC instead of point-in-time SIC or GICS;
- loans/assets as the duration proxy;
- characteristic-based borrow fees, since free short-interest history starts in 2021.

**Additional points:**
- IPN213111N is used as currently published, with a one-month lag. ALFRED vintages were not used, so revisions are a small look-ahead risk; this affects only H3, which is insufficient anyway.
- Discovery was not used to tune anything: every threshold was fixed in the pre-registration.

**Checks run:**
- point-in-time membership;
- first-reported XBRL values masked by their own filing date, including the bank tags;
- regimes known at formation;
- signal at t, return at t+1;
- un-shortable names excluded from short legs;
- the P, N and D runs;
- the full trial count used for both FDR and DSR.

No cleaning rule was changed.

## What would change this

- **A larger cross-section:** micro caps outside the Russell 3000, or a lower leg minimum. Either would make the 10 insufficient hypotheses testable, but the minimum was fixed in advance.
- **Point-in-time industry codes and true HY/ISM/short-interest series,** all of which are licensed.
- **The missing names:** only H9 is close enough for them to matter, and they would need to add about +1.5 t to reach significance at this trial count.

## Files

`industry_regime_v1/` contains:
- `PREREG.md`
- `ir_table.csv`: headline statistics
- `ir_all.csv`: all 120 trials
- `scripts/`: `facts_bank.py`, `regimes.py`, `ir.py`, `ir_mt.py`

These hold statistics only, with no prices or raw data.
