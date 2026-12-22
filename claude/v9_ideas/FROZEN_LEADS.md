# v9: frozen leads (written before confirmation)

Rule from PREREG.md: best LEAD per idea, ranked by the worst era, at most five. All numbers are in-sample changes against T3 at 3 bp. L4 itself scores +0.066 mean and +0.010 worst, so each lead is also compared with L4.

| # | Idea | Setting | Mean change in Sharpe | Worst era | Change in active return | Worst change in drawdown |
|---|---|---|---|---|---|---|
| F1 | 12 | L4 monthly look, 50% short | +0.225 | +0.122 | -3.1% | +11.0% |
| F2 | 21 | L4 monthly look, 10% cap | +0.084 | +0.036 | +1.2% | -2.8% |
| F3 | 36 | L4 + own-history all8 / shortfall | +0.103 | +0.030 | +0.9% | +3.1% |
| F4 | 18 | L4, weight / expected shortfall | +0.081 | +0.015 | +0.5% | +3.3% |
| F5 | 2 | T3, list shrinks with return dispersion ^2 | +0.037 | +0.013 | +0.7% | +1.2% |

No parameter changes after this commit. Confirmation runs once: `scripts/confirm.py`.
