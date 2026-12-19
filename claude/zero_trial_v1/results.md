# zero_trial_v1: power, analyst nulls, IP vintages, bounded-tier design, data options (0 trials; ledger 545)

| Task | Result | File |
|---|---|---|
| 1. H1 power | 75 months (2017-11 → 2026-01; 6-month label). Terciles = percentile rank of analyst count among non-null names each month (≤ 1/3 low, > 2/3 high, ties averaged, nulls excluded). Mean difference −0.012. 12-month block-bootstrap SE 0.0195. **MDE 0.039 at t = 2, 0.055 at 80% power**, vs v4 IC 0.037: 25% of v4 IC = 0.009, 50% = 0.019. **SKIP** | `power_h1.csv`, `power_h1_monthly.csv` |
| 2. Analyst nulls | 32.9% null. 89% of nulls have a count in an adjacent month; 14,885 null → positive jumps; 0 zero counts ever recorded; flat across size quintiles (35% → 31%); 6 firms never matched (1% of nulls). **Nulls are snapshot gaps, not zero coverage. Treat as missing** (optionally carry forward ≤ 3 months, PIT); never set to 0 | `analyst_nulls.csv`, `analyst_nulls_summary.json` |
| 3. IP vintages | As-published growth vs stored: ip_g12 corr 0.72, sign differs in 20% of months; ip_g3 corr 0.72, sign differs 12%. Regime "growth_falling" changes in **19.6%** of months; other regimes 0%. v4 IC change 0 (v4 uses no IP input). **Material for macro-regime research → a ledgered revision is proposed, pending approval** | `ip_vintage.csv`, `ip_vintage_summary.json` |
| 4. Bounded tier | Spec drafted: BT1–BT3, ledger 545 → 548 if run | `bounded_tier_spec.md` |
| 5. Data options | No vendor page states delisted coverage or delisting returns (all UNVERIFIED). Cheapest paths to the 59-name probe: Tiingo Starter (free, 500 symbols/month), EODHD sandbox (free, 20 calls/day), Alpha Vantage free (25 calls/day) | `data_options.csv` |
