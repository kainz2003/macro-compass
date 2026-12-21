# retail_v1: report

**Verdict: 2 of 9 trials are FORWARD-TEST CANDIDATES, both from the cap-weighted v4 BUY family.**
- The best is **T3**: cap-weighted v4 BUY, quarterly rebalancing, 20% buffer.
- All 4 new retail patterns are REJECTED.

Pre-registration was committed first (e5e5d4d). v4 and every scheduled task are unchanged.

## 0. Market-cap repair (prerequisite)

SEC share-count unit errors had made every earlier cap-weighted result unreliable, before and after 2016. The repair uses past data only (`mcap_repair.json`).

| Period | Cap-weighted reconstruction vs ^SP500TR, before repair | After repair |
|---|---|---|
| 2010–15 | correlation .63, CAGR 6.9% vs 13.2% | correlation .998, CAGR 13.0% vs 13.2%, tracking error 1.0% |
| 2016–26 | correlation .88 | correlation .997 |

**The cap-weighted v4 rows in `timing_v1/SCOREBOARD.md` are superseded.**

## 1. Cap-weighted v4 variants vs S&P 500 TR (net of 3 bp one-way; active return 95% CI from a 6-month block bootstrap)

**2010-07 to 2015-12 (selection, first valid test):**

| Strategy | CAGR | S&P | Sharpe (S&P 1.06) | MaxDD (S&P −16.3%) | Active/yr [CI] | Turnover/month | Verdict |
|---|---|---|---|---|---|---|---|
| **T3: cap-weighted, quarterly, 20% buffer** | **16.5%** | 13.2% | **1.30** | **−15.3%** | **+2.9% [+0.9, +5.1]**, p .001 | 9% | **FORWARD-TEST CANDIDATE** |
| T0: cap-weighted, monthly | 15.5% | 13.2% | 1.17 | −16.7% | +2.1% [+0.5, +4.8], p .005 | 22% | FORWARD-TEST CANDIDATE |
| T2: top 30, cap-weighted, 10% name cap | 16.4% | 13.2% | 1.15 | −18.5% | +3.0% [−1.1, +8.8] | 14% | REJECTED (CI includes 0; Sharpe below T0) |
| T1: score-tilted index without the SELL quintile | 14.3% | 13.2% | 1.17 | −14.0% | +0.9% [.0, +1.9] | 7% | REJECTED (does not beat T0) |
| v4 equal weight (frozen) | 15.7% | 13.2% | 1.17 | −19.0% | +2.3% [−0.6, +6.0] | — | reference |

**2016-01 to 2026-10 (contaminated, report only):**

| Strategy | CAGR | S&P | Sharpe (S&P .86) | MaxDD (S&P −23.9%) | Active/yr [CI] |
|---|---|---|---|---|---|
| T3 | 16.9% | 15.0% | 0.96 | −23.1% | +1.6% [−2.4, +5.1] |
| T0 | 17.1% | 15.0% | 0.98 | −19.9% | +1.9% [−1.9, +4.4] |
| v4 equal weight | 15.3% | 15.0% | 0.81 | −27.0% | +0.5% |

**Robustness:**
- **Costs:** at 10 bp, T3 is +2.7% [+0.8, +4.9] and T0 is +1.8% [+0.1, +4.4] in 2010–15. The edge is not a cost artefact.
- **Market exposure:** beta is 0.95–1.02, with tracking error of 2.7–3.2% (2010–15) and 5–6% (2016–26). This is a mildly active index, not a big bet.
- **Multiple testing:** with a Bonferroni threshold for 9 trials (p < .0056), T3 passes (p .001) and T0 passes narrowly (p .005).

Cap weighting removes equal-weight v4's drag against a cap-weighted index, which is the pre-registered mechanism. Since 2016, equal-weight v4 is about +0.5%/yr while the cap-weighted versions are +1.6–1.9%/yr.

## 2. New retail patterns

Each was designed on 1996–2009 and confirmed on 2010–2026-10, net of retail costs.

| Trial | Design (ann., NW t) | Confirm (ann., NW t) | Verdict |
|---|---|---|---|
| T4: S&P deletion rebound (663 events) | +8.4%, t 1.1 | +4.5%, t 0.3 | REJECTED |
| T5: same-calendar-month seasonality | +5.2%, t 1.8 | −2.1%, t −1.1 (U2 −4.7%) | REJECTED |
| T6: weekly reversal, 3 bp | +9.1%, t 1.9 | +1.7%, t 0.5 | REJECTED |
| T7: turn-of-month | Sharpe .45 vs buy-and-hold .43 | Sharpe .31 vs .77 | REJECTED |

Notes on the rejected patterns:
- **T6:** turnover is 86% a week. At 10 bp it loses 4.6%/yr in confirmation, so even retail costs do not rescue weekly reversal.
- **T4:** delisting returns are approximated: −30% if the last price is below $5, otherwise 0.

**T8 (combination):** no sleeve confirmed, so T8 equals T3.

## 3. Caveats

- **Short window:** 2010–15 is only 66 months. It contains no bear market, only the 2011 drawdown.
- **Not pristine:** v4's rule components came out of earlier research on this panel. This is the 6th study using it, and the 2010–15 window was "new" only under the rules set for v5_search.
- **Turnover is not taxed here:** T3's 9% monthly turnover (about 100%/yr) is still mostly short-term gains for a taxable account.
- **No ML half before 2016:** the 2010–15 result is the rules half, cap-weighted.
- **The cap repair is causal but heuristic:** the largest pre-2016 cap is still $1.2T, versus about $0.8T in reality.

## 4. Forward-test plan for T3 (not started; needs your approval)

- **Rules (frozen):**
  - v4 blend score; BUY = top quintile; entry needs the top quintile, and held names stay while they remain in the top 40%.
  - Weights proportional to repaired market cap; rebalanced at quarter-ends (Mar/Jun/Sep/Dec).
  - Costs logged at 3 bp and 10 bp.
- **Comparators:** frozen v4 (equal weight, monthly) and ^SP500TR.
- **Start:** first quarter-end after approval, 2027-03-31.
- **Isolation:** separate folder and separate scheduled task, outside the 21:40, 01:10 and 12:20 UTC windows. v4 is untouched.
- **36-month review (2030-03):** keep only if the active return vs the S&P is above 0 with a block-bootstrap CI excluding 0, Sharpe is above the S&P's, and maxDD is within 3 points of the S&P's.
- **Early stop:**
  - if cumulative active return falls below −8% at any time;
  - if it is behind the S&P after 24 months with one-sided p < 0.10.

Files: `PREREG.md`, `mcap_repair.json`, `scripts/` (mcap_repair.py, retail.py), `trials.csv`, `results.json`.
