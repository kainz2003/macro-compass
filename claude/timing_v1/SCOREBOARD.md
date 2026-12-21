# Scoreboard: every approach vs the S&P 500

> **Superseded for cap-weighted rows:** market caps were broken before the repair in `retail_v1` (correlation .88 even after 2016). See `retail_v1/REPORT.md`; with repaired caps, cap-weighted v4 BUY is +1.9%/yr in 2016–26 and +2.1% [+0.5,+4.8] in 2010–15.

**Method:**
- One engine, the S&P 500 point-in-time panel, and size-tiered costs of 10/15/25 bp, all net.
- Monthly rebalancing; long-only unless stated.
- Source: `scoreboard.csv`; script: `scripts/scoreboard.py`.

**Read this as descriptive, not as proof:**
- **2016–26 is spent history.** v4 was designed with it, so 2016–26 numbers flatter v4.
- **Cap weights are broken in 2010–15.** Our cap-weighted S&P reconstruction matches the index from 2016 (15.0% vs 15.0%/yr) but not in 2010–15 (4.9% vs 13.2%), because of known SEC share-count outliers. So cap-weighted rows are shown only for 2016–26.

## Results

### 2016-01 to 2026-10 (the live-like era)

| Strategy | CAGR | Vol | Sharpe | MaxDD | Calmar | vs S&P/yr | Years beating S&P |
|---|---|---|---|---|---|---|---|
| **S&P 500 TR** | **15.0%** | 15.0% | **0.86** | **−23.9%** | 0.63 | — | — |
| **v4 BUY, cap-weighted** | **16.8%** | 15.2% | **0.95** | **−20.6%** | **0.82** | **+1.6%** | 64% |
| v4 "S&P minus SELL quintile", cap-weighted | 15.6% | 16.4% | 0.83 | −27.0% | 0.58 | +0.7% | 45% |
| S&P members, cap-weighted (our reconstruction) | 15.0% | 16.6% | 0.79 | −26.8% | 0.56 | +0.2% | 64% |
| v4 BUY, 20% buffer | 15.1% | 16.7% | 0.79 | −27.9% | 0.54 | +0.4% | 36% |
| v4 market-neutral BUY−SELL | 6.6% | 5.4% | 0.79 | **−5.4%** | **1.22** | −8.6% | 27% |
| v4 BUY, inverse-vol weight | 13.6% | 15.2% | 0.77 | −23.7% | 0.57 | −1.2% | 36% |
| v4 BUY, equal weight (frozen v4) | 14.4% | 16.4% | 0.76 | −27.2% | 0.53 | −0.3% | 36% |
| v4 BUY, constant 1.3× leverage | 17.5% | 21.4% | 0.76 | −34.6% | 0.51 | +3.3% | 55% |
| v4 BUY, top decile | 14.5% | 17.1% | 0.75 | −28.2% | 0.52 | 0.0% | 36% |
| v4 plus low volatility, BUY | 13.7% | 15.9% | 0.75 | −26.4% | 0.52 | −1.0% | 36% |
| S&P members, equal weight | 12.8% | 16.4% | 0.68 | −27.3% | 0.47 | −1.8% | 36% |
| v4 BUY, half-Kelly 1.3× cap | 15.1% | 20.5% | 0.68 | −34.6% | 0.44 | +1.1% | 55% |
| v4 BUY, credit overlay | 12.0% | 15.5% | 0.67 | −26.3% | 0.46 | −2.6% | 27% |

### 2010-07 to 2015-12 (cap-weighted rows omitted)

| Strategy | CAGR | Sharpe | MaxDD | vs S&P/yr |
|---|---|---|---|---|
| S&P 500 TR | 13.2% | 1.06 | −16.3% | — |
| v4 BUY, equal weight | 14.9% | 1.12 | −19.3% | +1.6% |
| v4 plus low volatility | 16.1% | **1.29** | −17.7% | +2.5% |
| v4 BUY, top decile | 16.7% | 1.22 | −17.3% | +3.2% |
| v4 BUY, inverse-vol | 15.1% | 1.23 | −17.2% | +1.6% |
| v4 BUY, constant 1.3× | 19.2% | 1.11 | −24.6% | +5.9% |

### Earlier studies on other universes or periods (not comparable on this panel)

- **Ex-US BAB** (factors_v1): VALIDATED as a factor premium (+8.5%/yr), but it is a long-short factor index and is not investable as tested.
- **Boring stocks, small caps and industry × regime bets:** REJECTED or null.
- **Bank and biopharma industry candidates:** forward test starts 2027-01-05, so no results yet.

## Bottom line

**The S&P 500 is very hard to beat after costs.** Equal-weighted v4, as frozen, roughly matches the index: −0.3%/yr since 2016 and +1.6%/yr in 2010–15, with slightly deeper drawdowns.

**The best result is the v4 BUY list weighted by market cap:**
- 2016–26: Sharpe 0.95 vs 0.86, maxDD −20.6% vs −23.9%, +1.6%/yr.
- It beat the index in 7 of 11 years.
- It is large-cap and index-like, so it is cheap to run.
- It has not been tested out of sample, because cap weights are unreliable before 2016 and 2016–26 is spent history.
- **It is the one variant worth a clean forward test against both frozen v4 and the S&P 500.**

**Two other results stand out:**
- The market-neutral BUY−SELL book is the best risk-controlled result: Calmar 1.22 with a maxDD of only −5%. It returns only about 6.6%/yr, so it is a diversifier, not a way to beat the index.
- Leverage raises return only by adding market risk. Sharpe does not improve, and drawdowns deepen to about −35%.
