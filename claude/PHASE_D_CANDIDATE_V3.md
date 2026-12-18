# Research candidate v3: BUY vs SELL vs S&P 500, and the frozen forward test (2026-12-18)

Research only. Production ranking, expected returns, risk limits and execution are unchanged.

**Files**
- Code: `compass/hist/candidate.py`
- Results: `claude/phase_d_candidate_v3.json`
- Forward test: `claude/forward_test/`
- Reproduce: `python -m compass.hist candidate`
- Track the forward test: `python -m compass.hist forward track`

## The model (built from the Phase D conclusions)
Every input is ranked **within its industry** (Fama-French 12). The BUY list is the top fifth and the SELL list is the
bottom fifth; each holds about 100 names, equal weight, rebalanced monthly.

| Block | Inputs | Why |
|---|---|---|
| Earnings quality | Accruals improving vs a year ago; accruals; cash conversion (FCF / earnings) | Best fundamental signals; accruals work within industry, not across |
| Capital discipline | Low share issuance; shareholder yield | Positive IC, strongest in mid caps |
| Profitability | Gross profit / assets | Works only within industry |
| Valuation, only in combination | **Cheap AND cutting capex**; **high FCF yield AND improving accruals** | Valuation alone has no power; these combinations replicated in both halves |
| Momentum | 12-1 momentum, **switched off in bear markets** | Crash control |
| Machine learning | Additive gradient boosting on the same ranks, walk-forward from 2016; blended 50/50 with the rules | OOS IR 0.5 in the deep dive |
| Removed | Regime tilt, stand-alone P/E and P/B, leverage | Regime hurt at 24–36 months; valuation alone had no power; leverage worked only with the wrong sign |

## Backtest vs the S&P 500 (total return), 2011-07 → 2026-11, gross unless stated

| Portfolio | CAGR | Sharpe | Sortino | Max drawdown | vs S&P /yr (95% CI) | Beta |
|---|---|---|---|---|---|---|
| **BUY** (rules) | **15.6%** | **0.89** | 1.20 | −29.9% | +1.6% (−1.6, +4.7) | 1.03 |
| BUY, net of 25 bp costs | 14.2% | 0.81 | 1.09 | −30.2% | +0.4% (−2.8, +3.5) | 1.03 |
| **SELL** (rules) | 10.2% | 0.57 | 0.78 | −27.0% | **−3.1% (−5.7, −0.7)** | 1.09 |
| Equal-weight S&P 500 members | 12.5% | 0.73 | 1.00 | −27.2% | −1.2% | 1.03 |
| **S&P 500 TR** | 14.1% | 0.89 | 1.29 | **−23.9%** | — | 1.00 |

**BUY − SELL: +4.7%/yr (95% CI +2.4% to +7.0%)**, Sharpe 0.92, maximum drawdown of the spread −6.4%. BUY beat SELL in
55% of months. This is nearly identical when every unverified delisting is set to −100%.

**BUY vs SELL by holding period** (rules model; mean spread per period, overlapping windows):

| Horizon | BUY − SELL | t | P(random BUY beats random SELL) | Share of start months with BUY ahead |
|---|---|---|---|---|
| 3 months | +1.2% | 4.7 | 0.525 | 68% |
| 6 months | +2.2% | 4.4 | 0.534 | 74% |
| 12 months | +2.7% | 2.1 | 0.537 | 71% |
| 24 months | +4.5% | 2.5 | 0.532 | 70% |
| 36 months | +6.6% | 2.1 | 0.532 | 68% |

**The production v1 ranking on the same test** had spreads around 0 (P ≈ 0.50) at every horizon.

**Blended with machine learning (2016+)** and **ML alone**:

| Model, 2016+ | BUY CAGR | BUY Sharpe | BUY max DD | BUY vs S&P | BUY − SELL |
|---|---|---|---|---|---|
| Blend | 15.7% | 0.81 | −27.5% | +1.0% | +3.5% (CI +0.3, +6.9) |
| Rules only | 15.8% | 0.82 | −29.9% | +1.0% | +4.6% |
| ML only | 14.7% | 0.74 | −27.0% | +0.2% | +2.1% (CI −1.3, +5.3), weakest |

In the backtest, the machine-learning model did not improve on the rules.

**Credit-stress overlay** (50% T-bills when US credit stress is high): it **did not help in 2011–2026.**
- BUY + overlay: Sharpe 0.79 vs 0.81 net, with the same drawdown.
- The 2020 crash was too fast for a monthly signal.
- Its evidence rests on 1979–2026 across 12 markets, not on this window.

## Small vs mid vs large caps (thirds of the S&P 500 by market cap each month; BUY/SELL = top/bottom 30%)

| Size third | BUY CAGR | BUY Sharpe | BUY max DD | BUY vs S&P | BUY − SELL /yr (95% CI) | Strongest inputs (3-month IC t) |
|---|---|---|---|---|---|---|
| Smallest | 15.5% | 0.78 | −35.8% | +2.1% | **+5.5% (+3.0, +8.1)** | FCF × accrual gain 2.5, shareholder yield 1.9, accrual change 1.9 |
| Middle | 13.8% | 0.80 | −30.2% | 0.0% | +2.6% (−0.4, +5.0) | **issuance 3.8**, shareholder yield 2.5, FCF × accrual gain 2.3 |
| Largest | 14.3% | **0.92** | **−21.3%** | +0.2% | +2.2% (−0.4, +5.0) | **cheap × capex cut 3.6**, FCF × accrual gain 3.0, accrual change 2.6 |

- **Ranking works best among the smaller S&P 500 members.** This is consistent with less analyst attention.
- **Different signals matter by size:**
  - In the largest stocks, valuation matters through **cheap firms cutting capex**.
  - In mid caps, **share issuance and buybacks** matter most.
  - Momentum adds nothing in any third.
- These are all S&P 500 companies. True mid and small caps (S&P 400 and 600) are not in the dataset.

## How much of this is real?
1. **The rule set was chosen after looking at 2011–2026,** so the full-period numbers are optimistic.
2. **Selection-honest check.** I re-ran the selection using only 2011–2018 (all 33 signals, |t| ≥ 2):
   - It picked cash conversion, cheap × capex cut, FCF × accrual gain, and leverage with a negative sign.
   - On 2019–2026 it gave BUY − SELL **+4.7%/yr (CI −0.4% to +9.7%)**. BUY returned 16.2% vs 15.4% for the S&P 500,
     at Sharpe 0.78 vs 0.80.
   - So the BUY/SELL separation largely survives. The advantage over the S&P 500 does not reach significance.
3. **What the evidence shows:**
   - **Measured, both in-sample and selection-honest:** the model's SELL list reliably lags, at −3% to −4%/yr vs the
     S&P 500 (CI excludes 0). Its BUY list is about as good as the S&P 500, with similar Sharpe and a deeper
     drawdown.
   - **Implication:** the realistic use is avoiding or underweighting the SELL names and ranking within industries.
     It is not, so far, a way to beat the index after costs.
4. **Still untested:** Canadian miners, earnings revisions, and true small caps (data not available).

## Frozen forward test (the only clean test)
**What is frozen:**
- `claude/forward_test/research-v3/spec.json`: rules, ML features and parameters. The data runs through 2026-11-30, and the ML
  model was trained on labels realised by then.
- `research-v3/gbm.txt`: the trained model.
- `research-v3/picks_2026-11.json`: 99 BUY and 99 SELL names with scores.
  - Top of BUY: KR, SWK, ZBRA, MRK, GDDY, GM, SYF, ES, FDS, MAS, MTB, AMP, VRSK, PYPL, ADBE.
  - Bottom of SELL: APP, KKR, CVNA, STZ, TPL, VMC, GOOGL/GOOG, MLM, NFLX, BSX, FIS, FSLR, WY, MKC.

**Rules:**
- The spec may not change. Any change is a new version with a new freeze date.
- `python -m compass.hist forward track` reports each list's return vs the S&P 500 TR since its date.
- Monthly lists need the Johnbrick panel refreshed with new month-end data.
- Judge it on at least 24 monthly lists, the same BUY − SELL and vs-S&P statistics, and costs.
- No orders, no paper trading and no production use without separate approval.

## Research-v4: every conclusion inside the machine-learning engine (frozen 2026-12-18)
Code: `candidate.run_v4` / `freeze_v4`. Results: `claude/phase_d_candidate_v4.json`.

**What v4 changes:**
- The ML model gets the combination features (cheap × capex cut, FCF × accrual gain) and **size**, so size-dependent
  effects can be learned.
- **Momentum inputs are hidden in bear markets.**
- **No macro-regime inputs.**
- **Sign constraints:** the model may not reverse the established direction of accrual change, accruals, cash
  conversion, issuance, shareholder yield, gross profitability or the two combinations.
- Depth-2 trees allow pairwise interactions.
- It is blended 50/50 with the v3 rules.

**Walk-forward, 2016 → 2026-11** (yearly refits, 3-month embargo):

| 2016 → 2026-11 | BUY CAGR | BUY Sharpe | BUY max DD | BUY vs S&P /yr (95% CI) | BUY − SELL /yr (95% CI) |
|---|---|---|---|---|---|
| **v4 blend** | 15.4% | 0.82 | −27.1% | +0.6% (−3.5, +4.7) | +4.3% (+1.7, +7.2) |
| v4 blend, net 25 bp | 13.8% | — | — | −0.8% | — |
| v4 ML only | 14.2% | 0.74 | −24.0% | −0.4% | +2.7% (0.0, +5.5) |
| v3 rules only | 15.8% | 0.82 | −29.9% | +1.0% | **+4.6% (+1.5, +7.9)** |
| v3 blend | 15.7% | 0.81 | −27.5% | +1.0% | +3.5% (+0.3, +6.9) |
| v3 ML only | 14.7% | 0.74 | −27.0% | +0.2% | +2.1% (−1.3, +5.3) |
| S&P 500 TR | 15.0% | 0.86 | −23.9% | — | — |

**3-month industry-relative IC:**
- v4 ML only: 0.020 (t 2.3);
- v4 blend: 0.028 (t 3.4);
- v3 rules: 0.028 (t 3.3).

**Reading:**
- Building the conclusions into the ML model improved it: BUY − SELL went from +2.1% (v3 ML) to +2.7% (v4 ML), and
  max DD improved.
- **But the simple v3 rules are still at least as good.** The v4 blend's value is a smaller drawdown than the rules
  (−27% vs −30%), not a larger spread.
- The SELL list is the robust part: the v4-blend SELL list lags the S&P 500 by 3.7%/yr (CI −7.3% to −0.4%).
- The BUY lists only match the S&P 500 and trail it after costs.
- **By size, v4-blend BUY − SELL:** small third +5.2%/yr (CI +2.2 to +8.6); mid +2.4% and large +2.0% (both not
  significant). The large-cap BUY list had max DD −21%.

**Expected-return engine (12 months, relative to the equal-weight S&P 500 average).**
- How it works: each month, the score decile maps to the outcomes of that decile already realised by then.
- Top decile: +2.3% expected. Bottom deciles: about −0.1% to −1.4%.
- The per-stock range is very wide (10th to 90th percentile about −30% to +36%), and the hit rate is only 0.50.
- **Out of sample, realised = 0.31 × expected.** The expected values are overstated about 3×, so they should be read
  as a ranking, not a forecast.
- The edge is a portfolio-level effect; for a single stock it is swamped by stock-specific risk.

**Explanations.** Each v4 list carries, per stock, the 3 inputs pushing its ML score up and the 3 pulling it down
(tree contributions), plus the expected-return band.

**Forward tests now running** (`claude/forward_test/`):
- research-v3 and research-v4, both frozen with data through 2026-11-30.
- `python -m compass.hist forward record` adds each new month's lists with the frozen models only and never
  overwrites a list.
- `forward track` reports returns vs the S&P 500 TR.
- Runbook: `claude/forward_test/README.md`.
