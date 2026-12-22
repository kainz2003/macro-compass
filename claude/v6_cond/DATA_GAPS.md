# v6 data gaps

Nothing in this table was filled in silently. Every fallback is labelled in the code: `cap_src` marks where each market cap came from and `ind_src` marks observed vs imputed industries.

| Gap | Status | Evidence | Fallback in use |
|---|---|---|---|
| G1a cover-page shares 1996-2009 | **PARTIAL, fails the ≥0.98 gate** | CIKs found for 596 of 919 names. 17,967 filings read; 97.8% parse. Checked against XBRL (n=1,359): 92% within 5%. Yearly correlation with the index is 0.91-0.995 (band 0.25-4); worst years 1997, 2000 and 2006 | Cover shares × price, filled by a dollar-volume-implied cap. Sensitivity: cover-only caps |
| G1b OSAP permno → caps | **INSUFFICIENT** | OSAP's Size, Price and STreversal columns are WRDS-only | none |
| G2 OSAP fundamentals 1996-2009 | **PARTIAL** | 98.1% of member-months linked by return fingerprint. Proxy fidelity (industry-rank corr vs XBRL, 2010-15): gpa 0.90, roa 0.78, issuance 0.70, sh_yield 0.62, accruals 0.46, fcf_conv 0.30. d_accruals, capex and the two interaction rules ≈ 0 | In 1996-2009, T3 uses the 6 usable rules (CORE-6). Sensitivity: all 9 |
| G2 industries 1996-2009 | PARTIAL | SIC covers 75.2% of member-months. Return co-movement imputation raises this to 99.0%, with a 67.7% hit rate on known names | Imputed labels flagged in `ind_src` |
| G3 second universe | **INSUFFICIENT** | Repaired Russell caps track MDY at only corr 0.78, CAGR 20.8% vs 11.3% | none; stability uses the 3 eras only |
| G4 KF49 1926+ | OK | 1926-07 onward; 895 stocks mapped by SIC | — |
| G5 macro | OK, with flags | ALFRED first releases for CPI, INDPRO, M2, UNRATE, ICSA. **NFCI is revised.** USREC is used for diagnostics only. CAPE has a 1-month lag and ends in 2023 | Expanding terciles, 36-month minimum |
| G6 8-K 2.02 | OK from 2004 | 47,831 events, 591 CIKs | — |
| G6 Form 4 | PARTIAL | Signals only from 2009-01 (raw data from 2008Q1, not 2006) | Insider overlays cover E2/E3 only |
| G6 13F | **NOT OBTAINED** | Not attempted within budget | none |
| G6 short interest | FORWARD ONLY | FINRA history is not free | none |
| G6 buybacks / SUE | SUBSTITUTED (labelled) | No XBRL EPS item in the point-in-time table | OSAP ShareRepurchase and EarningsSurprise |
