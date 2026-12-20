# replication_v1: frozen specs (committed before any replication run)

Date: 2026-12-20. Only new data is used; no observation from the original samples.

## Evaluation (fixed now)

| Grade | Requirements |
|---|---|
| **VALIDATED** | Same sign as the original; positive net return; survives BH-FDR (q < 0.10) across the **effective** independent trials (correlated variants clustered at \|ρ\| > 0.5 on monthly returns; cluster count reported); deflated Sharpe > 0.5 |
| **PROMISING** | Same sign; positive net; stated mechanism; fails FDR or deflated Sharpe. Goes to a forward test only, parameters frozen |
| **REJECTED** | Sign flips, or negative net, or no mechanism |
| **INSUFFICIENT** | Below the minimum sample (24 months for return series) or no free data |

**Reported per result:**
- effect size with 95% CI (Newey-West);
- MDE at 80% power, two-sided 5%: 2.8 × SE;
- raw and adjusted p;
- trial and effective-trial counts.

A null is informative only if the CI upper bound is ≤ 2%/yr net.

**Kept unchanged from earlier studies:** the 266 missing names at pessimistic terminal returns, runs with and without sye3124, and the cleaning rules. Earlier results are not re-graded.

## Specs (frozen copies of the originals)

| ID | Original | Frozen spec | New-data sample | Status before running |
|---|---|---|---|---|
| R1 | smallcap_edge_v1 `liquid_minus_illiquid` | Russell 3000 small caps (rank > 1000); quintiles on −log Amihud (3m); EW Q5 − Q1; next month; costs per smallcap_edge_v1 | Needs Russell lists **after 2023-06 or before 2010-06** | **INSUFFICIENT (data):** no free point-in-time Russell membership outside 2010–2023. The iShares IWV historical-holdings endpoint returns HTML (blocked); FTSE lists are licensed. A stale-list extension would change the universe definition, so it is not run. |
| R2 | `SC_additions_minus_rest` (6 months after June recon) | Same | Same requirement | **INSUFFICIENT (data)**, same reason |
| R3 | `gpa` small-cap quintile LS | Same; point-in-time XBRL | Same requirement. Pre-2010 small-cap fundamentals are not free (XBRL phase-in 2009–11). | **INSUFFICIENT (data)** |
| R4a | hy_conv_v1 **S1a** (HYG 10-month MA, else cash) | Hold the fund when its month-end adjusted price > its 10-month SMA, else T-bills (DTB3). Signal at t, return t+1; 10 bps per switch; statistic = net Sharpe minus buy-and-hold Sharpe | **VWEHX** (Vanguard High-Yield Corporate), 1985 → **2007-03** (before HYG's start) | Run |
| R4b | hy_conv_v1 **S3a** (CWB 10-month MA) | Same | **FCVSX** (Fidelity Convertible Securities), 1987 → **2009-03** (before CWB's start) | Run |

**R4 also reports:**
- the block-bootstrap (6-month) 90% CI and p of the Sharpe difference;
- CAGR, maxDD and turnover.

**R4 caveats, declared:**
- mutual-fund NAV returns, not ETF prices;
- fund frequent-trading limits;
- expense ratios are embedded.

## Ledger

| Family | Trials |
|---|---|
| replication_v1 | 5 (R1–R3 logged as INSUFFICIENT; R4a and R4b run) |
| convert_conviction_v1_rerun (C01–C16 reruns on parsed data) | 16 |

Ledger: 940 → **961**. Parser validation checks are not return tests and count as 0 trials.
