# Research ledger (Phase D, from 2026-12-18)

One line per hypothesis family: data, test, result, open issues. Details are in the linked reports. In-sample means examined before any freeze.

| Date | Hypothesis / test | Data | Result | Status / open issues |
|---|---|---|---|---|
| 12-18 | Bank FDIC fragility (SELL_FRAGILITY) inside S&P banks | FDIC Call Reports 1997+, long S&P panel | 6m L/S +4.5% (t 1.9); FM vs v4 2016+ t 2.9; not Holm-significant (INDUSTRY_ALPHA §3) | **Frozen** `bank-fragility-v1`; forward from 2026-12 |
| 12-18 | Bank fragility as credit-stress overlay | BAA10Y PIT states | no state dependence (Welch t −0.1); loses in recoveries (2009-12 −39%); overlay Sharpe 0.36→0.40 | in baseline.json |
| 12-18 | Biopharma goodwill/assets | XBRL 2010+, JB panel | 6m L/S +12.8% corrected (t 3.2); best of 116, Holm 0.25; concentrated (2022-23, 2026/MRNA) | **Frozen** `biopharma-goodwill-v1`; forward from 2026-12 |
| 12-18 | Goodwill growth / acquisition jumps / impairments | XBRL, sec_extra impairment tags | growth and jumps null; high goodwill → more impairments (21% vs 6%, t 3.3) | descriptive |
| 12-18 | Semis capex/R&D SELL | XBRL | exploratory (INDUSTRY_ALPHA) | watchlist; not frozen |
| 12-18 | Identity audit of ticker→CIK map | cmap | AGN mapped to Allergan Inc (fixed in the biopharma candidate only); shared CIKs CB-201601, JCI-201609, IR/TT, FOX-201903, MRK/SGP-200911; 229 stale (> 550 days) member-months | v4 features unchanged; to fix in any future version |
| 12-18 | Macro × bank-signal interactions (10 hypotheses × level/change) | FDIC + PIT FRED/ALFRED | 0 of 20 \|t\| ≥ 2 | null (MACRO_INDUSTRY_FACTOR B) |
| 12-18 | Macro × specialist signals (insurers, REITs, energy, semis, biopharma) | XBRL 2010+ | 0 of 24 run | null |
| 12-18 | Factor × macro (12) + industry random-effects pooling | F["R"] 2010+ | 1 nominal; τ² ≈ 0 | null; no industry heterogeneity |
| 12-18 | v4 IC × macro (2016+) | v4 blend4 | curve t −2.6, but timing lowers IC OOS | null after Holm |
| 12-18 | Macro → industry (French 49, 7 pairs) | 1975+ first-release panel | Oil × CPI change t 2.3, not Holm | null (as E4) |
| 12-18 | PIT growth/inflation/credit regimes | IP, CPI, unemployment, BAA10Y | 11-21 v4 months per regime 2016+; mean spell 3 months | per-regime models not supportable |
| 12-18 | SMB × credit-spread level | French F-F 1975+ | t 3.8, both halves, OOS R² +2%; survives Holm (106 tests); S&P size halves t 1.8 | **watchlist** allocation hypothesis; not frozen |
| 12-18 | Neglected small-cap mispricing (security level) | — | not testable: S&P-only universe, no coverage/ownership/borrow history | gap: CRSP + I/B/E/S (WRDS), SEC 13F |
| 12-18 | Bank-fragility timing by visible stress (8 rules) | FDIC + PIT BAA−10Y, bank index | always-on Sharpe 0.40; every conditional rule lower (0.05–0.38); stress visible after repricing | rejected; frozen candidate unchanged |
| 12-18 | SMB × credit independent reproduction + investability | French 1975+, IWM/IJR/SPY 2000+ | t 3.8–4.4 (1–6m), survives FF5+UMD; IWM−SPY t 2.05, OOS R² +0.5%; v4 overlay ΔSharpe ≤ +0.02 | watchlist (allocation) |
| 12-18 | Fundamental-change composite (Δmargin, ΔROA, ΔOCF, Δaccruals, issuance) | JB panel 2010+ | IC 0.009 (t 1.0); margin/earnings change negative; incremental to v4 t −0.5; DSR 0.01 | rejected; claimed IC 0.044 not reproduced |
| 12-18 | Regimes: quadrants, credit, hierarchical, continuous, Markov (filtered) | PIT panel 1965+ | OOS R² ≤ 0 except SMB with credit states (+0.5 to +1.2%) | rejected (except SMB × credit, as above) |
| 12-18 | Portfolio construction on v4 BUY (EW, inverse vol, ERC, HRP, minimum variance, vol target, drawdown overlay, beta hedge) | JB panel 2016+, train 2016–20 / test 2021–26 | DD −2 to −7 points, Sharpe ≈ EW; overlays not robust; PBO 0.82 | EW kept; inverse vol/ERC optional risk preference |
| 12-18 | PIT macro store (49 series) | FRED/ALFRED | validated vs published GDP/payroll/unemployment releases; IP growth definition gap found | infrastructure |
| 12-18 | 10-K text change (6 pre-registered: cosine all/1A/7, new 1A sentences, length, composite) | EDGAR 12,721 10-Ks 2007+, JB panel | whole-doc cosine IC 0.017 (t 3.3, Holm 0.006), incr. v4 t 2.9, SELL −1.3%/yr; driven by later index leavers; DSR 0.49; IC 2011–18 0.007 vs 2019–26 0.031 | **frozen spec** `text-change-v1` (no schedule yet) |
| 12-18 | v4 + 25% text blend | 2016+ | SELL −0.9→−1.7%/yr, L/S +1.8→+2.5% (CI ≈ 0 to +1.4%), BUY unchanged | in the frozen spec |
| 12-18 | LambdaRank vs LGBM regression vs random-label control | v4 features, purged yearly walk-forward 2016+ | LambdaRank IC 0.002 < control 0.023 < v4 0.037; incr. t −1.8 | rejected |
| 12-18 | Conformal intervals (CQR) and abstain rule | LGBM quantiles | coverage 79.2% = volatility model; abstain gain not robust 2010+ | rejected / hypothesis |
| 12-18 | Analyst revisions (5 signals) | DoltHub earnings 2017-10+ | all \|t\| < 1.8; none incremental | rejected (large caps) |
| 12-18 | Shumway delisting sensitivity (57 unresolved) | JB panel | v4 L/S +2.28% → +2.14% at −100% | conclusions robust |
| 12-18 | text-change-v1 pre-schedule check (trial 7 of the text family) | JB panel 2009+ | excluding 12m leavers IC 0.015 (t 2.9); with momentum/leverage/Altman-type/size controls text t 0.07 | **DISTRESS PROXY**: forward schedule not created |
| 12-18 | qual_rank_v1 Arm A: mechanical six-factor quality ranks (trial 513 ledger-wide) | PIT XBRL, SEC flags, JB panel 2010+ | IC 0.038 (t 3.6), placebo 100th pct, L/S +2.7%/yr at 10 bp; incremental vs v4+size+leverage+momentum t 1.38; short SELL net 2% borrow −0.8%/yr; DSR 0.16 | **SIZE/LEVERAGE/QUALITY PROXY**: stopped; Arms B/C not run |
| 12-18 | interactions_v1 Step 1: LightGBM depth 2 vs depth 1 (1m, 6m) | JB panel 2013+ OOS, purged yearly | Δ IC +0.004 (t 1.9) at 1m, −0.000 at 6m | **NO INTERACTION SIGNAL**: Step 2 (6 interactions) not run |
| 12-18 | v4_additions_v1: 2 data repairs plus 15 pre-registered features (trials 516–532) | JB panel; screen 2010–15, confirm 2016+ | Repairs: IC 0.037→0.037. Screen: only resid_mom survives (t 2.2). Confirm: FM incremental t 0.12, residual IC −0.007, placebo 6th pct, net negative | **NOT VALIDATED**: stopped at the first confirm gate; no v5 |
| 12-18 | mkt_neutral_v1: 7 market-neutral constructions of v4 (trials 533–539) | JB panel 2013–26, FF5+UMD | Gross 2–7%/yr; net Sharpe vs cash at 10 bp + 3% borrow between −0.83 and 0.13 (V7 best); spread is mostly momentum/low-leverage/growth tilts | **NOT VALIDATED**: all variants fail gate 1 (Sharpe ≥ 0.5); placebo not run |
| 12-18 | smallcap_v1 Phase 0: free small-cap panel coverage gate (no trials) | Russell 3000 lists 2010–23, Yahoo, delist-detection | Priced 58% of sampled members (gate 90%); departed names with terminal price 20% (Yahoo) and 12% (DLRET) | **DATA-BLOCKED**: S1–S6 not pre-registered or run; needs CRSP/WRDS or a non-production price key |
| 12-19 | altdata_v1: 6 public alt-data features vs v4 residual (insider, filing red flags, short-volume ratio, congress trades, 8-K 3.02, Wikipedia views; trials 540–545) | JB panel; Form 4, sec_sub, FINRA Reg SHO 2009+, congress 2014+, Wikimedia 2015+ | Discovery t: 0.78, 1.98, 1.89, 0.55, −0.99, 0.84; event CARs ≈ 0; A3/A1b prior-tested; A4–A6 blocked (no CIK key) | **NOT VALIDATED**: all rejected at discovery |
| 12-19 | industry_factor_v1 Phase 0: price coverage for 5 small-cap industries (biotech, junior mining, community banks, shipping, small E&P; no trials) | SEC EDGAR by SIC, Yahoo, delist-detection | Active names priced 13–43%; dead names with a price 0–7% (gate 90%) | **DATA-BLOCKED**: factors not pre-registered or run; ledger stays at 545 |
| 12-19 | DATA CORRECTION: IP growth as-published (ALFRED same-vintage); legacy kept. Probe on Tiingo/EODHD blocked (shared production key; demo token). Prospective archive built (Nasdaq Trader + Yahoo + SEC; ~45 MB/month; $0) | macro_lab, pitstore, archive.py | growth_falling regime changes in 22.2% of months; v4 unaffected | 0 trials; ledger 545; archive not scheduled |
