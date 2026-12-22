# v9_data: what the free fixes change

**No earlier verdict reverses, but three need rewording.** One gap is closed (fund comparison), nine are partly closed, and one failed: frozen v4 cannot be tested before 2010. Every number is in-sample.

| Gap | Before | After | Check | Left over |
|---|---|---|---|---|
| 1 Spreads | flat 3 bp | estimate for every stock-month, 90-100% coverage | two outside codes agree; both read 40-119 bp when the true spread is zero | level is anchored, see below |
| 2 Delistings | flat -55% | reason-specific | 87% right on 99 held-out cases (bar was 90%), 90% on a random 50 | 318 of 657 exits lack a company number, mostly before 2008 |
| 3 Sectors | today's SIC | SIC from the 10-K header | same two-digit code: 83% in 1997, 95% in 2009, 100% in 2025 | coverage 42% (1997), 67% (2003), 89% (2009), 99% (2025) |
| 4 Old fundamentals | proxy, 0.45 correlation | rebuilt rules, 0.39 | target was 0.70 | **failed** |
| 5 Macro vintages | revised data | as published | state differs in 1.1% of months (unemployment), 8.6% (industrial production) | financial-conditions index has no usable vintages |
| 6 13F | none | 2013-26, 55 quarters | 93% of S&P stock-months | before 2013 not parsed |
| 7 Short interest | mid-2021 on | from 2017-12-29 | 96% of S&P stock-months | nothing free earlier |
| 8 Corporate actions | labels only | 157 mergers since 2010: 86 cash, 41 mixed, 21 stock, 9 unclear | cash/stock reading agrees with 16 of 25 hand labels | too weak to use for returns |
| 9 Second universe | none | Nikkei, EURO STOXX 50, Hang Seng, 2014-25 | price rules only | value and quality rules: INSUFFICIENT |
| 10 Prices | unchecked | 1.24m daily returns, 99.96% within 5 bp | both sources are mostly Yahoo, so not independent | 23 of 48 large moves have no second source |
| 11 Funds | none | 12 funds since launch | index matches SPY at 0.998 | none |

## 1. Costs
The usual estimate gives about 55 bp for S&P stocks, far too high: flooring negative days at zero turns volatility into spread. I scaled it so that the median S&P spread in 2016-24 is 3 bp. **That anchor is an assumption.** The raw estimate is the upper bound. Medians become 10 bp (S&P 1996-2009), 7 bp (mid caps 1996-2024) and 28 bp (small caps 1996-2024).

| Active return per year | Zero cost | Estimated | 2x | Upper bound | Break-even per trade | Capacity |
|---|---|---|---|---|---|---|
| Small caps 1996-2024, T3 | 4.8% | 4.5% | 4.3% | 3.9% | 274 bp | $124m |
| Small caps, L4 | 5.2% | 4.9% | 4.6% | 4.2% | 262 bp | $122m |
| Mid caps 1963-95, T3 | 3.7% | 3.6% | 3.5% | 3.3% | 243 bp | $8m |
| S&P 2016-24, T3 | 0.3% | 0.3% | 0.2% | **-0.2%** | 15 bp | $68m |

Capacity is where square-root impact eats half the active return. Small caps survive costs. T3 in the S&P after 2015 does not at the upper bound.

## 2. Delistings
Mergers get 0% (median gap between cash price and last close: 0.02%, 82 deals). Performance delistings get -45%, the middle of published figures. Small-cap reasons are modelled from past returns because those firms have no company number. Active returns move by 0.1 points at most. Sharpe falls by up to 0.02, or 0.03 in the harshest case.

## 3. Sectors
Most changed: telecom (14% of stock-years), manufacturing (10%), "other" (6%). Sector limits barely move. Larger Sharpe changes: L4 2016-24 1.04 to 0.99, and T3 re-ranked inside sectors 1996-2009 0.46 to 0.40. L4 still beats T3.

## 4. v4 before 2010
Three rules need data that free sources lack:
- **d_accruals:** net income, operating cash flow and assets, now and a year ago.
- **cheap_x_capex_cut:** book equity, market cap, and capex now and a year ago.
- **fcf_x_accrual_gain:** operating cash flow, capex, market cap and d_accruals.

The old EX-27 filing exhibits cover 97-99% of filings in 1997 and 1999, but only 5% in 2001, and contain neither operating cash flow nor capex. Reading 10-K text found the right value in only 39-69% of checks against 2009 XBRL data. **Treat every pre-2010 "T3" result as a test of a six-rule proxy.**

## 5-9. Smaller results
- **Macro:** returns by state stay insignificant. T3's gap between rising and falling production in 1996-2009 changes sign with published data.
- **13F:** adding the change in number of holders to T3 raised Sharpe by 0.10 (2013-25), better than 95% of noise add-ons. Its own rank correlation with returns is zero (0.003), so it is exploratory.
- **Short interest:** -0.02 Sharpe as an add-on.
- **Abroad:** momentum earned 0.9% to 4.0% a year, t 0.4 to 1.0. Low volatility earned nothing.

## 10. Moderna
The +177% day on 2026-08-19 is **verified**: $62.96 to $174.38 after a Phase 3 cancer-vaccine result ([OncoDaily](https://oncodaily.com/technology/moderna573497)).

## 11. Real funds, 2013-08 to 2025-10

| | SPY | QUAL | VLUE | USMV | MTUM | RSP | T3 | C5 | L4 |
|---|---|---|---|---|---|---|---|---|---|
| Return per year | 14.3% | 13.7% | 10.5% | 11.2% | 15.0% | 11.4% | 15.4% | 16.9% | 16.5% |
| Sharpe | 0.89 | 0.84 | 0.59 | 0.83 | 0.88 | 0.66 | 0.95 | 1.05 | 0.98 |

Funds are live and after fees. T3, C5 and L4 are backtests, and C5 and L4 were chosen with these years in view.

## Conclusions that change
1. T3's S&P edge after 2015 is inside the cost uncertainty.
2. L4's lead is about 0.05 Sharpe smaller in 2016-24 with historical sectors.
3. "Partly testable before 2010" becomes "not testable".

Reruns logged: 109. Paid fixes: DATA_GAPS.md.
