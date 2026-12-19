# Ledgered DATA CORRECTION (not a trial): industrial-production growth, 2026-12-19

| Item | Value |
|---|---|
| Change | `macro_lab.load_panel()`: ip_g12 and ip_g3 are now as-published log growth, with both ends from the same ALFRED vintage known at the decision date (`pitstore.growth_asof`). The old mixed-vintage values are kept as `ip_g12_legacy` and `ip_g3_legacy`. The code raises an error rather than falling back silently |
| Why | Stored vs as-published correlation was 0.72; the sign differed in 20% (g12) and 12% (g3) of months (`ip_vintage.csv`) |
| Regime labels changed (1990+, 442 months) | growth_falling **22.2%**; credit_widening, curve_inverted, inflation_rising and unemployment_rising 0% (`ip_regime_changes.csv`) |
| Not done | Nothing retrained or retuned. Past reports that used growth_falling are not re-run; their results should be read as computed on the legacy series |
| v4 | Unaffected (no IP input) |
| Trials | 0; ledger stays at 545 |
