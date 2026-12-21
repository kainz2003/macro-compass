# v5_search: report

**Verdict: no robust improvement.** None of the 222 pre-registered configurations meets the frozen promotion rule. There is no v5 forward-test candidate, and frozen v4 is unchanged.

**Data used:**

| Role | Set | Universe and period |
|---|---|---|
| Selection | S1 | S&P 500 point-in-time (PIT), 2010-07 to 2015-12, 66 months |
| Selection | S2 | S&P 500 PIT, price-only, 1996–2015 |
| Selection | U2 | Russell 3000 PIT excluding S&P 500 members, 2010-07 to 2024-05 |
| Contaminated (non-selection check and one-time report only) | C | S&P 500, 2016-01 to 2026-10 |

Pre-registration committed first (28521ee).

**The v4\* comparator on S1.** v4 itself is used unchanged. Under v4's own rule (≥20,000 training rows) its ML half has no rows before 2016: 18,795 rows at the 2015 refit. So on S1, v4\* equals the v3 rules half.

## 1. Diagnosis (v4\* on S1; v4 on C, labelled contaminated)

**Per-component rank IC** (1-month, industry-relative):

| Component | S1 IC | S1 NW t | C IC | C NW t |
|---|---|---|---|---|
| mom_12_1 (bear-masked) | **.034** | 2.0 | −.009 | −0.6 |
| cheap_x_capex_cut | .018 | 2.5 | .008 | 1.6 |
| issuance | .013 | 1.5 | .014 | 2.0 |
| fcf_x_accrual_gain | .012 | 1.8 | .014 | 2.5 |
| d_accruals | .009 | 1.2 | .011 | 2.1 |
| fcf_conv | .009 | 1.4 | .010 | 1.5 |
| sh_yield | .006 | 0.5 | .016 | 1.5 |
| accruals | .003 | 0.3 | .006 | 1.0 |
| gpa | −.008 | −0.6 | .009 | 0.9 |
| **v4 composite** | **.025** | 2.7 | **.017** | 2.9 |

Other component facts:
- Mean pairwise component correlation is 0.10 in both eras.
- In S1 the v4 composite hits (IC > 0) in 70% of months; in C, 56%.

**Splits of the v4 IC** (S1 / C): small–mid–large .020–.027–.025 / .015–.014–.013; high vs low market vol .007 vs .038 / .018 vs .016; down vs up months .058 vs .007 / .035 vs .009; sectors with IC > 0: 67% / 58%. The signal works mainly in down markets; size makes no difference.

**Where v4 loses:**

| | S1 | C (contaminated) |
|---|---|---|
| BUY−SELL spread, gross | 3.6%/yr | 4.2%/yr |
| Long leg vs equal-weight universe / short leg | +2.0% / +1.7% | +2.2% / +1.9% |
| Worst BUY−SELL months | 2010-11 −5.4%, 2011-12 −3.5% | 2022-12 −3.7%, 2025-12 −3.4%, 2022-06 −3.0% |
| BUY net maxDD | −19.3% (2011-03→08) | −27.2% (2019-11→2020-02) |
| Max drawdown relative to S&P | −6.9% | −22.9% (trough 2026-05) |
| FF5+UMD+BAB regression of BUY−SELL | α 3.1% (t 1.3), R² .36; RMW .33, BAB .14 | α 4.3% (t 2.1), R² .10; CMA .14 |
| Share of spread explained by known factors | 36% | none (factors net negative) |
| Top sector weight / turnover (one-way, monthly) / exits from leaving the universe | 18% / 20% / 1% | 21% / 24% / 1% |

Both legs contribute equally; turnover is rank churn.

**Decay and delay.** Single-month IC at k = 1/3/6/12: S1 .025/.030/.027/.007, C .017/.016/.016/.008, so the signal persists about 6 months. Cumulative IC: S1 .025/.048/.064/.078, C .017/.028/.037/.041. BUY−SELL at 0/1/5/21 trading days' delay: S1 3.5/3.6/4.3/4.8%, C 3.9/3.4/3.0/2.7%; execution delay does no material harm.

**Lookahead audit.** `sec.pit` keeps only XBRL rows filed strictly before the as-of date (latest amendment by then); the median period-end-to-as-of lag is 91 days (1st percentile 29), and 69 of 1.03M rows have a period end after as-of (immaterial). Price features use data through t; labels start after t. Residual: FF12 uses today's SIC. A one-month benchmark/factor misalignment found during diagnosis was fixed (BUY beta now 1.00, R² .96).

**Ex-ante MDE on S1** (80% power): IC 0.025 absolute, BUY−SELL spread 6.1%/yr. A 66-month window can only confirm large gains.

## 2. Funnel

| Kind | Configurations | Pass stability | Pass placebo | Pass plateau | Pass promotion |
|---|---|---|---|---|---|
| Prediction (S, M, X) | 99 (+20 M runs on the second set = 119 of 222) | 22 | **0** | 0 | 0 |
| Portfolio/risk (P, R, C) | 103 | 28 | 1 | 0 | 0 |

**Placebo** (400 configurations: v4 rules plus one persistent noise component, with a random P/R/C draw). The 95th percentiles are:
- ΔIC +0.0022;
- ΔBUY−SELL +3.4%/yr;
- ΔSharpe +0.21.

PBO (CSCV, 16 blocks) = 0.23; v4\*'s own S1 DSR = 0.24 (N = 222). trials.csv: 590 rows (202 definitions × the sets each ran on); placebo runs are in scratch.

## 3. Best 3 prediction configurations vs v4\*

Paired block bootstrap (6-month blocks, 5,000 draws); cells are Δ [95% CI].

| Configuration | Set | IC (v4) | ΔIC | ΔBUY−SELL | ΔSharpe | ΔmaxDD | ΔCalmar | Turnover | vs S&P |
|---|---|---|---|---|---|---|---|---|---|
| add rev_1 (reversal) | S1 | .026 (.025) | +.001 [−.006,+.008] | +.017 [−.009,+.041] | −.09 [−.17,+.03] | −.020 [−.039,−.002] | −.10 [−.56,.00] | 34% | +1.3% |
| | U2 | .033 (.028) | +.005 [.000,+.011] | +.019 [−.004,+.050] | −.09 [−.17,.00] | +.036 | −.01 | 44% | −0.4% |
| | C (contaminated) | .019 (.017) | +.002 [−.002,+.005] | −.005 [−.021,+.009] | −.08 [−.14,−.03] | −.018 | −.07 | 30% | −1.2% |
| add lowvol | S1 | .026 (.025) | +.001 [−.013,+.012] | +.015 [−.029,+.042] | +.17 [−.01,+.24] | +.016 [+.001,+.045] | +.14 | 20% | +2.5% |
| | U2 | .038 (.028) | **+.015 [+.006,+.021]** | +.009 [−.028,+.044] | +.05 [−.04,+.15] | +.069 | +.06 | 21% | −1.3% |
| | C (contaminated) | .015 (.017) | −.002 [−.008,+.003] | −.010 [−.030,+.007] | −.01 [−.06,+.03] | +.008 | −.01 | 24% | −1.0% |
| add all families | S1 | .031 (.025) | +.006 [−.016,+.018] | +.022 [−.036,+.057] | +.18 [−.04,+.28] | +.028 [−.001,+.061] | +.24 | 32% | +3.0% |
| | U2 | .047 (.028) | **+.023 [+.015,+.030]** | +.030 [−.007,+.066] | +.03 [−.06,+.13] | +.073 | +.06 | 36% | −1.8% |
| | C (contaminated) | .014 (.017) | −.002 [−.013,+.007] | −.019 [−.053,+.012] | −.05 [−.15,+.04] | +.020 | −.02 | 30% | −1.7% |

On S1, no ΔIC or ΔBUY−SELL CI excludes 0.

The "families" are the add-family components from the pre-registration: quality (ROA), the earnings-revision proxy, short-term reversal, low volatility, and insider buying (U2 only). Adding them helps clearly on the Russell ex-S&P universe. It does not replicate on S&P 500 S1, and it is negative in the contaminated S&P era.

Path-statistic CIs (maxDD, Calmar) show dispersion only.

**Crisis exclusion** (2000–02, 2008–09, 2020) leaves the signs unchanged except one: on S2, low volatility's ΔIC turns negative (+.0015 → −.0076). Its pre-2010 price-only benefit therefore came from the crises.

## 4. Ablation

**Drop-one on v4's rules** (ΔIC when removed, S1 / U2 / C): mom_12_1 **−.011** / −.004 / +.000; cheap_x_capex_cut −.002 / n/a / −.000; fcf_conv −.001 / n/a / −.001; fcf_x_accrual_gain −.000 / n/a / −.001; d_accruals +.000 / n/a / −.001; issuance +.001 / +.001 / −.002; gpa +.001 / +.000 / −.001; sh_yield +.002 / +.002 / −.001; accruals +.003 / +.009 / −.001.

No component is a clear drag in all eras: every removal hurts in C. "Drop accruals" helps S1 and U2 but fails the stability check on C.

**Mechanical combination** (best S = add all; best M = ridge α100 alone, chosen on U2; best P = inverse-vol, top 30%, buffer 10%; best R = continuous credit overlay; best C = trade only if expected gain > cost):

| Variant | S1 ΔIC | S1 ΔSharpe | U2 ΔIC | U2 ΔSharpe | C ΔSharpe |
|---|---|---|---|---|---|
| full combination (S+M+P+R+C) | −.015 | +.14 | +.019 | +.03 | −.18 |
| minus S | −.019 | +.11 | +.021 | +.06 | −.09 |
| minus M | +.006 | **+.33** | +.018 | +.08 | −.18 |
| minus P | −.015 | +.16 | +.019 | +.14 | −.15 |
| minus R | −.015 | +.01 | +.019 | +.09 | −.08 |
| minus C | −.015 | +.19 | +.019 | −.04 | −.15 |

The ML element subtracts on S1. P and C subtract on U2. Every combination loses Sharpe in C. The combination fails the rule that every element must add positively.

**Portfolio/risk only (not prediction):**
- Inverse-vol weighting adds +0.20–0.23 Sharpe on S1 and +0.06–0.08 on U2, but its effect in C is mixed. It works through a low-vol tilt, not better ranking.
- `iv q=0.2 buffer 20% quarterly` is positive in all three sets (+.22 / +.07 / +.04) and beats the placebo. It fails the plateau check: its neighbours lose more than half the gain.
- Volatility targeting and the drawdown rule reduce Sharpe in almost every set.
- The credit overlay helps S1 and S2 (+.07 / +.08) but hurts U2 and C (−.08 / −.10).

## 5. ML vs rules

| | U2 (selection length) | S1 (INSUFFICIENT) |
|---|---|---|
| Test months | 137 (2013–2024) | 36 (2013–2015) |
| ΔIC, ML alone vs rules | +.024 [+.011,+.038], about the same for all 10 configurations | −.032 to −.038 |
| ΔBUY−SELL, ML alone | −1.7% to +0.6% | −5.8% to −8.7%/yr |
| ΔSharpe, ML alone | −.09 to +.06 | −.50 to −.66 |
| ML blended 50/50 with rules | ΔIC +.013; ΔSharpe +.07 to +.10 | ΔIC −.006 to −.008 |

On U2, ML improves the average rank correlation but not the tails that the BUY and SELL lists trade. Ridge and the regularised GBM do equally well, so the gain is a better linear combination of the components, not nonlinearity. On S1 the expanding-window ML is worse than the rules, but there are only 36 test months.

## 6. Caveats

- **Power:** S1's 66 months give an MDE of IC .025 and spread 6%/yr, so "no robust improvement" also means "nothing large"; a true +.005 IC gain is undetectable.
- **U2 is not S1:** analogs cover only 5 of the 9 rules; it is small-cap and illiquid, and was used in earlier small-cap studies (not for v4).
- **S2** is price-only, with raw ranks and flat 15 bp costs. Costs are a tiered 10/15/25 bp model with no impact model. U2's breadth and correlation regimes come from the S&P 500.
- **Not fixed in the pre-registration:** ML needs ≥5,000 training rows; placebo noise uses FF12 ranks; turnover-budget swaps are equal-weight.
- **Insider** data is DATA-BLOCKED on the S&P 500. The C era was a stability check only, but it is spent history.

## 7. Forward-test plan

**No configuration qualifies**, so I recommend not starting a v5 forward test. v4 stays the only live candidate.

If you nevertheless want evidence to accumulate, the best-supported configuration is **add lowvol**:
- It is stable, and its U2 ΔIC CI excludes 0.
- It is cheap and adds one OSAP component.
- It still fails the placebo spread threshold and S1 significance.

It could run as a **shadow log only**, not a candidate, under the plan below.

**Shadow-log plan:** v4 exactly, plus `lowvol` (−12-month daily volatility, FF12 rank) as a 10th equal-weight rules component, with the same blend, quintiles and monthly equal weighting. Start at the first month-end after approval (earliest 2027-01-29), alongside frozen v4 and without touching its scheduled task; log picks, IC, BUY−SELL, net return (10/25 bp) and turnover. **36-month review (2030-01):** promote only if the paired ΔIC and ΔBUY−SELL CIs exclude 0, ΔSharpe ≥ 0 and maxDD is not worse. **Early stop:** at 18 months if cumulative ΔIC < 0 with one-sided p < 0.10, or at any time if the shadow's maxDD is 10 points worse than v4's.

Files: `PREREG.md`, `scripts/`, `trials.csv`, `results/`. No raw data is committed.
