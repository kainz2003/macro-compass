# v7 data gaps: status and residual risk (2026-12-22)

| Gap | Before (v6) | Now | Residual risk |
|---|---|---|---|
| G1 S&P market caps, 1996-2009 | FAIL: yearly tracking 0.910-0.995 | **PASS every year**: 0.9993-0.9999 (2010-25: 0.998-0.9999). Table by year: `results/g1_tracking.csv` | Caps and returns are RECONSTRUCTED from public OSAP signals. The final delisting-month return is missing. 50 names (mostly REITs) are not covered: name coverage 99% in 1996, 95% in 2025 |
| G2 v4/v5 rules before 2010 | 6 of 9 rules | **Still 6 of 9** (d_accruals and two interaction rules missing). EX-27 has no operating cash flow or capex, so it cannot supply them | **High.** Proxy score vs frozen score, 2010-15: rank correlation 0.44, top-20% overlap 40%, active-return correlation 0.08; active 0.7%/yr vs 3.5%. 2016-24: 0.35, 34%, 0.28 |
| G3 second universe | INSUFFICIENT | **Usable**: top-500 1963-95 and mid caps (rank 501-1500) 1996-2024. Mid-cap index vs Ken French middle 40%: correlation 0.990, CAGR 9.6% vs 10.3% (different size cut-offs) | An error was found and fixed here: see below |
| G4 events and holders | partial | 13F breadth, short interest, IBES revisions, earnings signals through OSAP; own insider data from 2009 | IBES and 13F signals cannot be recomputed live for free. No insider test before 2009 |
| G5 macro | CPI, NFCI | Added core CPI, PPI, hourly wages, 5y breakeven, expected inflation, Michigan, VIX, spreads (`results/g5_states.csv`) | NFCI, unemployment, industrial production, expected inflation are revised series. CAPE is carried forward after 2023-10. Breakevens start in 2003 |
| Not obtained | - | JKP global factors, international stock-level data, XBRL tag panel wider than the existing one, option data beyond OSAP | Listed as next experiments |

**Error found after the first confirmation run.** 11,985 securities (funds, ADRs, REITs and similar) have a market cap but never a return in the public data. The engine counted them as 0%. They were 25% of the mid-cap index weight and about 2% of the 1963-95 index. The mid-cap index showed 7.9%/yr instead of 9.6%, which inflated T3's mid-cap edge from 2.6% to 4.9%/yr. They are now dropped and caps re-ranked. S&P windows did not change. The correlation gate for G3 did not catch this because it tested correlation, not the return level.

**What stays unreachable for free:** exact CRSP delisting returns, IBES and option history at stock level after 2024, 13F-based live signals without building a parser, and point-in-time filings for 1993-2000 beyond EX-27.
