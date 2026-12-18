# mkt_neutral_v1: can v4 run as an equity market-neutral book? NOT VALIDATED

Pre-registration: `PREREG.md` (commit e4f8d1e, before running). 7 trials; the ledger-wide count is now 539. The 2013–2026 window has been viewed many times before, so it is not a virgin holdout.

## Outcome

**Every variant fails gate 1** (net Sharpe vs cash ≥ 0.5 at 10 bp and 3% borrow). The best is V7 at 0.13. The run stopped there, so the placebo was not run.

Why it fails:
- The gross spread is about 4–7% a year at roughly 5% volatility.
- 3% borrow on a 100% short book costs 3% a year by itself.
- Zero rebate means the book earns no cash, while the hurdle is cash (RF about 1.9%).
- Only the 5 bp, 1% borrow case is near break-even (V7 0.40, V1 0.31).

## Main table, 2013-01 → 2026-11 (monthly; net = after costs, borrow and margin)

| Var | Gross ret / SR | Net 5bp+1% ret / SR | Net 10bp+3% ret / SR (gate) | SR 30bp+3% | Vol | MaxDD | Turnover/mo | β | FF5+UMD α (t) | Long / short contrib (vs RF) |
|---|---|---|---|---|---|---|---|---|---|---|
| V1 | 4.6% / 0.56 | 3.3% / 0.31 | 1.0% / **-0.14** | -0.36 | 5.1% | -12% | 48% | -0.095 | 0.1% (0.06) | 14.5% / -9.9% |
| V2 | 4.0% / 0.45 | 2.6% / 0.18 | 0.4% / **-0.27** | -0.5 | 5.1% | -18% | 48% | -0.086 | -0.7% (-0.43) | 14.2% / -10.2% |
| V3 | 3.8% / 0.41 | 2.4% / 0.13 | 0.1% / **-0.35** | -0.59 | 4.9% | -20% | 51% | -0.074 | -1.1% (-0.81) | 13.8% / -10.1% |
| V4 | 2.6% / 0.22 | 1.5% / -0.07 | -0.4% / **-0.57** | -0.88 | 3.8% | -18% | 61% | -0.049 | -1.5% (-1.35) | 11.1% / -8.9% |
| V5 | 1.9% / 0.06 | 1.2% / -0.16 | -0.2% / **-0.58** | -0.64 | 3.2% | -15% | 11% | -0.032 | -1.7% (-1.74) | 8.7% / -7.4% |
| V6 | -0.0% / -0.28 | -1.2% / -0.47 | -3.5% / **-0.83** | -0.92 | 6.2% | -46% | 24% | -0.077 | -3.4% (-2.75) | 14.5% / -14.4% |
| V7 | 6.8% / 0.55 | 5.4% / 0.4 | 2.9% / **0.13** | -0.05 | 9.1% | -20% | 70% | -0.069 | 0.6% (0.25) | 15.1% / -8.3% |

## 2016+, subperiods, statistics and tax (gate case = 10 bp + 3% borrow)

| Var | 2016+ net ret / SR | 2016+ α t | Pre-2020 net | 2020+ net | Max year share of PnL | Bootstrap 95% SR | DSR (539) | After-tax 35%: 5bp+1% / gate | Long gains held < 1y |
|---|---|---|---|---|---|---|---|---|---|
| V1 | 0.6% / -0.3 | -0.31 | 0.6% | 1.5% | 0.58 | [-0.87, 0.1] | 0.0002 | 2.1% / 0.6% | 88% |
| V2 | -0.1% / -0.43 | -0.8 | -0.1% | 0.8% | 1.97 | [-1.01, -0.04] | 0.0000 | 1.7% / 0.1% | 88% |
| V3 | -0.5% / -0.54 | -1.32 | 0.1% | -0.0% | 13.13 | [-1.09, -0.11] | 0.0000 | 1.5% / -0.2% | 88% |
| V4 | -0.6% / -0.72 | -1.66 | -0.2% | -0.6% | None | [-1.36, -0.26] | 0.0000 | 0.9% / -0.6% | 91% |
| V5 | -0.4% / -0.78 | -2.37 | 0.0% | -0.3% | None | [-1.41, -0.27] | 0.0000 | 0.7% / -0.4% | 25% |
| V6 | -4.1% / -0.9 | -4.15 | -3.4% | -3.6% | None | [-1.74, -0.41] | 0.0000 | -1.5% / -3.6% | 88% |
| V7 | 2.5% / 0.03 | 0.09 | 3.7% | 2.2% | 0.36 | [-0.4, 0.36] | 0.0051 | 3.3% / 1.6% | 96% |

Notes:
- Max year share is "None" where total PnL is ≤ 0.
- All short-sale gains are short-term.
- Monthly rebalancing makes about 88% of long-leg gains short-term in V1–V3 (25% in V5).

## Exposures and concentration (2013+)

| Var | Mean net factor exposure (z): size / mom / leverage / value | Top 5 sectors (PnL share) | Top 5 names (PnL share) |
|---|---|---|---|
| V1 | size 0.127 / mom 0.518 / leverage -0.612 / value -0.367 | Money 0.243, NoDur 0.175, Hlth 0.173, Manuf 0.149, Shops 0.144 | MU -0.074, NFLX -0.055, RCL -0.046, GAP 0.045, FCX -0.042 |
| V2 | size 0.127 / mom 0.518 / leverage -0.614 / value -0.368 | Money 0.236, NoDur 0.196, BusEq -0.195, Hlth 0.192, Manuf 0.163 | MU -0.086, NFLX -0.065, RCL -0.052, GAP 0.05, FCX -0.05 |
| V3 | size 0.136 / mom 0.524 / leverage -0.608 / value -0.381 | Money 0.206, Shops 0.204, NoDur 0.197, Hlth 0.179, Manuf 0.175 | MU -0.093, NFLX -0.065, GAP 0.055, NEM -0.053, AMP 0.052 |
| V4 | size 0.046 / mom 0.097 / leverage -0.099 / value -0.086 | Other -0.293, Shops 0.286, Manuf 0.272, Money 0.262, BusEq -0.231 | NFLX -0.136, MU -0.117, BBY 0.091, RCL -0.087, NLSN -0.074 |
| V5 | size 0.056 / mom 0.071 / leverage -0.134 / value -0.133 | BusEq -0.445, Hlth 0.406, Manuf 0.38, Other -0.33, Money 0.301 | NFLX -0.274, WDC -0.247, MU -0.219, BBY 0.189, STX -0.138 |
| V6 | size 0.022 / mom 0.187 / leverage -0.294 / value -0.099 | Money 0.202, BusEq 0.18, Other 0.116, Hlth 0.099, Shops 0.096 | BBY 0.014, AMP 0.011, ADSK 0.011, STX 0.01, CAT 0.01 |
| V7 | size 0.22 / mom 0.912 / leverage -0.869 / value -0.618 | Hlth 0.419, Other -0.281, Enrgy 0.259, NoDur 0.202, Utils 0.184 | NRG 0.088, PAYC -0.068, MLM -0.067, NEM -0.066, TPR 0.066 |

## Concentrated vs quintile

V7 (20 names, sector-capped) minus V1 (quintile), net at 5 bp and 1% borrow: **+2.1%/yr**. V7 also has about 1.8× V1's volatility and a −20% MaxDD, so its Sharpe is similar. It still fails gate 1.

## Diagnosis

- The uncapped books (V1–V3, V7) are mostly factor tilts: long momentum (+0.5 z), short leverage (−0.6), short value (−0.4).
- Capping those exposures (V4) cuts gross return from 3.8% to 2.6%. The v4 spread is largely factor premia that borrow and cash drag consume.
- The largest losses are short squeezes on high-momentum names v4 dislikes (MU, NFLX, WDC).
- V6 (long the top quintile, hedged with the market) is negative: the long leg's excess return roughly equals β × the market (FF alpha t −2.8).

## Caveats

- The SPY hedge is the Ken French market proxy (no SPY series is cached).
- Borrow is a flat rate, with no hard-to-borrow premium.
- Factors end 2026-10.
