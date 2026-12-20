# Is there a durable, tradable edge in US small caps? (smallcap_edge_v1, research only)

Date: 2026-12-20. Branch `claude/busy-newton-csafgw`. Pre-registration: `smallcap_edge_v1/PREREG.md`, written before any return was computed. 238 trials were run, taking the ledger from 545 to **783**. No production code, model, ranking, forward test or schedule was changed. No prices or raw data are in git.

## Bottom line

**No robust edge was found.** No signal passed the pre-registered gate:

- development t ≥ 2;
- Bonferroni significance on the full trial count, or deflated Sharpe > 0.95;
- the same sign with missing names excluded and without sye3124;
- positive in all three subperiods;
- positive after mid costs.

Two effects come close: the underperformance of illiquid small caps, and the drift after Russell additions. Both have a clear economic story, survive every data-caveat run and point the same way in the holdout. Neither survives multiple-testing adjustment.

**Every conclusion here is fragile.** Final-price coverage of departed names is exactly 90.02%. 1,238 member-years (3.2%) have no usable price history at all, mostly 2010–12 and names that died after 2023. Small-cap fundamentals are thin before mid-2011 (XBRL phase-in).

## 1. Data and the checks that were run

- **Universe.** Point-in-time Russell 3000 June lists, 2010–2023; the 2012 list is carried forward for the missing 2013 list.
  - Small caps (SC) are members ranked below 1,000 by market cap in the first month of each membership year: about 1,850 names a month.
  - A $1 minimum price applies at formation.
  - Companies are identified by CIK: 95% of the 6,214 Russell tickers are mapped, using the SEC bulk submissions file plus name and filing-activity checks. 38 cases where two different companies were assigned the same CIK were dropped to ticker identity. Dual-class lines are collapsed to one line per CIK per month.
- **Prices.** Monthly returns are spliced at the return level, never at the price level, by source priority. The order is:
  1. Yahoo daily: name-validated, with split adjustment undone to get raw prices.
  2. WIKI.
  3. Kaggle: tsaustin, ehallmar, qks1lver, ericstanley.
  4. polygon (2022–24).
  5. pystock.
  6. boris.
  7. Sina.
  8. The CIK's current ticker on Yahoo (used for the 181 ticker-change cases).
  9. sye3124, last, so it can be switched off cleanly.

  A source segment is used only if it is continuous with one of the ticker's Russell list dates, which guards against ticker recycling.
- **Return cleaning.** Where two or more sources exist, the return must agree with their median. A single-source move above +100% or below −75% must be confirmed by the raw-price ratio. 12,453 of 3.28M source-months were rejected and 180 split-like jumps in raw-only sources were nulled. The final distribution: mean 1.0% a month, standard deviation 14%, maximum +890%.
- **Splits and reverse mergers (181 / 21 ticker-change cases).**
  - The continuations use the same CIK's validated series.
  - For the 21 rename-then-delist cases, the post-rename path could not be verified, so it is **not used**: those exits are treated as unobserved, which triggers the pessimistic treatment.
  - Every candidate was rerun excluding all 202 names, with no material change (liquidity t = 3.06).
- **Fundamentals.** First-reported XBRL values from SEC companyfacts.
  - Each item is usable only from its own filing date, so there is no restatement or period-end look-ahead. Annual values go stale after 18 months.
  - Market cap = unadjusted price × shares from the latest filing filed on or before the date.
  - Where shares are missing (20% of SC rows, mostly 2010–11), size is imputed from dollar volume. These rows are flagged, and the candidates were rerun without them.
- **The 266 missing names, three runs on every test:**

  | Code | Treatment |
  |---|---|
  | P (headline) | Pessimistic terminal return after the last observation: −100% for bankruptcy or listing failure, 0% for merger, −30% for unknown. The same rule covers any other unobserved exit (328 member-years). |
  | X | The 266 names excluded. |
  | N | sye3124 removed; names that lose their terminal observation as a result get the P treatment. |
- **Look-ahead and survivorship checks run:**
  - point-in-time membership;
  - signals at month-end t, returns in t+1;
  - item-level filing dates;
  - raw prices (not back-adjusted) for the price filter and market cap;
  - the regime state is the value known at formation (ALFRED vintages for CPI and unemployment, a real-time Sahm rule);
  - the hazard model is trained with a 12-month purge before each test year;
  - dead names are included with observed final prices;
  - the holdout (2022-07..2024-06) stayed untouched until the end.
- **Not testable with free data:**
  - short interest: FINRA history starts 2021-06;
  - spin-offs: no free point-in-time list;
  - turn-of-year at daily resolution: approximated with January;
  - ISM/PMI: replaced by the first-release manufacturers' new orders series.

## 2. Ranked candidate edges (none passes; ranked by strength of evidence)

Development is 2010-08..2022-06 (143 months); headline figures are the P run.

| # | Candidate (tradable form) | Economic reason | Raw dev result | Trial-adjusted | X / N runs | Subperiods S1/S2/S3 | Costs & capacity | Holdout (24 mo) | Confidence |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **Avoid illiquid small caps:** hold the most liquid Amihud quintile, or drop the least liquid one, inside SC | The opposite of the textbook illiquidity premium. In 2010–22 the least liquid small caps were lottery-like and low-quality, crowded by retail and SPAC/meme flows, and costly to arbitrage, so overpricing persisted. The short side is hard to borrow. | Long-short +0.75%/mo, t = 3.08, Sharpe 0.87. Illiquid quintile −0.54%/mo vs SC (t = −3.56). Liquid quintile +0.22%/mo vs SC (t = 1.98). | Deflated Sharpe 0.005 (N = 771). Bonferroni p = 1.0. BH q (study) 0.045. **Fails.** | t = 3.08 / 3.13 | +0.46 / +0.33 / +1.46 %/mo | LS net of costs: +0.56 / +0.37 / −0.01 %/mo (low/mid/high), turnover 20%/mo; LS capacity ~$0.6M (short leg median ADV $0.47M). Long-only liquid tilt: ~0.10%/mo net at $100M, zero net alpha at ~$1B. | LS +0.99%/mo (t = 2.1); long-only +0.32%/mo (t = 1.6); same sign | **Low–moderate.** The best evidence in the study, but concentrated in 2018–22. Excluding 2020–21 still gives t = 2.7. |
| 2 | **Avoid fresh Russell additions** for 6 months after the June reconstitution | Index-demand price pressure reverses, and many additions are recent IPOs and SPAC de-SPACs, which are known to underperform | Additions minus other SC −1.16%/mo, t = −2.56 (Jul–Dec only, 60 months). SC excluding additions minus SC +0.07%/mo, t = 2.28. | Deflated Sharpe ≈ 0. Bonferroni 1.0. **Fails.** | t = −2.61 / −2.59 | −1.24 / −0.59 / −1.70 | The avoidance rule is costless. Economic size is tiny (~0.8%/yr). Shorting additions faces borrow constraints. | −0.88%/mo (12 months, t = −1.1); same sign | **Low.** Robust in sign but small; the 60-month event sample is short. |
| 3 | Gross profitability (GP/A) | Profitable firms are underpriced (Novy-Marx) | LS +0.52%/mo, t = 1.86; long-only t = 0.77 | Deflated Sharpe ≈ 0. **Fails.** | t = 2.01 / 1.61 | +0.32 / +0.81 / +0.37 | Net of mid +0.30%/mo; turnover 13% | +0.72%/mo, t = 1.0 | **Low.** The right sign everywhere but never significant. |
| 4 | Asset growth (low investment) | Over-investment and empire-building | LS +0.44%/mo, t = 1.63 | **Fails.** | t = 1.69 / 1.65 | +0.31 / +0.17 / +0.82 | Net of mid +0.10%/mo | not opened | **Very low** |
| 5 | Net share issuance (low) / buyback yield | Managers time equity issues | t = 1.22 / 1.07 | **Fails.** | similar | all positive | ~0 net of mid | not opened | **Very low** |

## 3. Ideas that failed, and why

| Idea | Result (dev, P run) | Reason for rejection |
|---|---|---|
| Value: B/M, E/P, EBITDA/EV, FCF yield and their composite | t = 0.43 / 0.56 / 0.75 / 0.68; composite 0.71 | No premium in 2010–22 small caps. S1/S2 often negative; only S3 positive. Negative after mid costs. |
| Quality: ROA, accruals, leverage, F-score, quality composite | t = 0.79 / −0.42 / 0.23 / −0.17; composite 1.23 | No significance. F-score and accruals have the wrong sign. |
| Momentum 12-1 and industry-adjusted | t = 1.14 / 0.74 | Insignificant; 49% monthly turnover makes it negative after mid costs (−0.45%/mo). |
| Low volatility | t = 0.65 | Insignificant. Drawdown −64%. Negative after costs. |
| Size within small caps | Smaller is *worse*: t = −1.50 | No small-size premium inside the Russell 2000 proxy. |
| Combinations: VQ, VM, QM, VQM | t = 0.91 / 0.54 / 0.77 / 0.66 | Combining weak signals did not create a strong one. Momentum combinations are negative after costs. |
| **Junk filter** (size effect after removing unprofitable, high-leverage, low-F names) | Size within SC moves from t = −1.50 (all) to −0.23 (profitable only) and −0.35 (all three filters). SC minus large caps from −0.33 to +0.28. | It moves the size effect toward zero, consistent with "size works once junk is removed", but **never turns it positive or significant**. |
| Statements: Δgross margin, ΔWC, cash runway of unprofitable firms | t = −0.95 / −0.01 / 1.01 | Insignificant; Δgross margin has the wrong sign. |
| **Macro interactions** (11 factor series × 7 point-in-time regimes) | 4 of 77 interaction tests reach \|t\| > 2; maximum \|t\| = 2.83 (asset growth weaker when rates are high) | About what chance predicts (77 × 0.05 ≈ 4). "Rate high" is partly a time-period proxy. The same holds for small minus large by regime: high rates/inflation t = −2.2 / −2.0, recession only 12 months. **No regime-conditional edge survives.** |
| Russell deletions drift (6 months) | −0.05%/mo, t = −0.09 | None. |
| Insider open-market buying (Form 4 code P, last 3 months) | +0.04%/mo, t = 0.64 | None. |
| January small-cap effect / tax-loss rebound | January SC minus LC −1.21% (t = −1.54, 12 obs); rebound t = 0.66 | No January effect in 2011–22. |
| Distress: avoid the top-decile failure hazard (expanding-window logit, out-of-sample AUC 0.84) | +0.03%/mo, t = 0.61 (X/N alike) | Failures are predictable, but the risk is already priced. |
| Acquisition-target hazard (AUC 0.59) | +0.04%/mo, t = 0.11 | Targets are not predictable enough to trade. |
| Illiquidity *premium* (pre-registered direction) | t = −3.08 (reversed) | The opposite sign holds; it becomes candidate #1. |
| Short interest, spin-offs | — | Not testable with free point-in-time data (see §1). |

**Sector and period checks** (candidate #1, liquidity long-short, t-statistic):

| Cut | t |
|---|---|
| Ex-biotech | 3.01 |
| Ex-energy | 3.03 |
| Ex-financials | 3.10 |
| Ex-2020–21 | 2.72 |
| Ex-derived size | 2.95 |

So it is not driven by one sector or by 2020–21. The dollar-volume version is weaker ex-biotech (t = 1.90) and ex-2020–21 (t = 2.00).

Candidate #2 (additions) by sector: ex-biotech −2.99, ex-energy −2.49, ex-financials −2.83.

## 4. Statistical accounting

- **Trials:** 238 in this study (226 development and robustness, 12 holdout), counting every signal × filter × parameter × data-caveat run. Ledger: 545 → 783. The deflated Sharpe uses N = 771 (all trials before the holdout). The cross-trial standard deviation of monthly Sharpe is 0.149.
- **Bonferroni on the full count:** 0 trials survive.
- **Benjamini-Hochberg within the study:** 31 trials have q < 0.10. All are reruns of the liquidity and additions effects; they are highly correlated, so this overstates the independent evidence.
- **Independent observations:** 143 monthly returns per factor in development. The additions event has 60 (July–December only). The holdout has 24 months (12 for additions).
- **Holdout:** under the pre-registration it would open only for candidates that pass, and none did. Because the brief asked for one opening, it was opened once, for the four pre-ranked near-misses, as information only. It confirms direction but has too little power to rescue anything, and nothing is adopted.

## 5. What would change these conclusions

1. **The 266 missing names, and the 1,238 member-years with no price at all.** Most of these are illiquid, small and dead, which is exactly the group behind candidate #1.
   - Missing failures would make illiquid names look better than they really were, so the true illiquidity *discount* is probably at least as large.
   - The effect is unchanged between the P and X runs (t 3.08 vs 3.08).
   - A complete terminal-return file is still the single biggest improvement available.
2. **sye3124 (unknown origin).** It supplies 1.6% of member-months. Removing it changes no headline t-statistic by more than 0.25 (for example, liquidity 3.08 → 3.13, GP/A 1.86 → 1.61). Conclusions don't depend on it.
3. **Paid EODHD data.** It would fill delisted paths (especially 2010–12 and post-2023 deaths) and the missing 3.2% of member-years. It could firm up or overturn candidate #1. It cannot create power where the sample is short: 12 years of development data is the binding constraint.
4. **More history.** Pre-2010 Russell lists and pre-2011 small-cap fundamentals would roughly double the sample and make the deflated-Sharpe hurdle reachable. As it stands, an effect needs about t > 4 to clear the 783-trial bar.
5. **Realistic short-selling costs.** Including borrow fees would make both long-short versions worse. Only the long-only avoidance forms are realistic.

## 6. Recommendation

- Do not build a small-cap strategy on these results.
- If anything goes forward, it should be a **forward (paper) test of the long-only rule "SC excluding the least-liquid quintile and excluding fresh Russell additions"**. It costs nothing to implement, adds no factor exposure and needs no shorting. Its expected gain is small: about 0.1–0.2%/month gross, and capacity tops out near $1B for the liquid-tilt version.
- Re-evaluate only once the missing terminal returns are filled and at least 24 months of forward data exist.

## Files

`claude/smallcap_edge_v1/`:
- `PREREG.md`
- `factor_table.csv`
- `res1.csv` … `res6.csv` (factors, junk filter, macro, events, hazard, candidates)
- `holdout.csv`
- `mt.json` (deflated Sharpe / Bonferroni)
- `trials_adj.csv` (all 238 trials with p, BH q, Bonferroni)
- `scripts/` (full pipeline)

These hold statistics only: no prices.
