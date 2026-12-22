# Data gaps still open

| Gap | Why free data fails | What would close it |
|---|---|---|
| Operating cash flow and capex, 1993-2008 | EX-27 lacks both; text parsing 39-69% right | Compustat point-in-time (or Sharadar from 1998) |
| Delisting returns and reasons, 1963-2024 | small caps carry only a CRSP number | CRSP delisting file |
| Quoted spreads | high-low estimates cannot resolve a few basis points | CRSP closing bid/ask or TAQ |
| Sector history before 2005 | header SIC found for 42-70% of members | CRSP or Compustat historical SIC; more hand-matched company numbers |
| Deal terms | my parser agrees with 64% of hand labels | SDC Platinum, or hand reading of 157 filings |
| Financial-conditions vintages | ALFRED request failed; vintages start only in 2011 | none before 2011 at any price |
| 13F before 2013 | free text, no standard table; not attempted | Thomson/Refinitiv s34 |
| Short interest before 2017-12-29 | not in FINRA's API | Compustat short interest or exchange files |
| Fundamentals outside the US | price-only source | Compustat Global, Worldscope |
| Independent price check | second source is mostly Yahoo | CRSP or Tiingo research licence |

**Skipped or not needed**
- `fredapi`, `pyfred-client`, `macro-vintage-lakehouse`, `Quantitative-Finance-Lab`: they call the same FRED service as our own client.
- `openedgar`, `python-edgar`, `insider_tracker`: SEC's bulk submissions file gives the same index; headers were read directly.
- `DiegoBonelli/edgar_13F`, `sec-13f-data`, the Hugging Face ownership set: SEC's own bulk files were used instead.
- `slimissa/corporate-actions`, `YLiu95`, `benjaminpo`, `stefan-jansen`: cloned or reviewed only, no data used. The break-even and square-root impact formulas are our own code.
- `etf-liquidity-lab` has no Abdi-Ranaldo function, so that estimator is ours. Its Roll function was not run.

**Forward history:** `scripts/g7_g11.py` can be run by hand to refresh short interest. No scheduled task was added.
