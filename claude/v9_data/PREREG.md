# v9_data: pre-registration (committed before any run)
Goal: close data gaps with free tools and report what changes. Third-party code and data are unverified until a known-answer check passes. No line is promoted here. "Changes a conclusion" = a sign, a tier or a pass/fail flips; a move below 0.3%/yr or 0.03 Sharpe counts as no change.

| Gap | Method | Expected change | Fixed if |
|---|---|---|---|
| 1 Spreads | Corwin-Schultz (CS) from two repos on simulated and Yahoo prices, plus Abdi-Ranaldo; OSAP `BidAskSpread` (CS on CRSP) for all stocks and months | small-cap active return falls 0.5-1.5%/yr; T3 stays positive | the two codes agree on a known spread; S&P median <= 10 bp in 2010-24, otherwise CS is reported as an upper bound |
| 2 Delistings | classify S&P exits from EDGAR with delist-detection's rules; check 50 against its hand-labelled file; reason-specific returns | <= 0.2%/yr | accuracy >= 90%; coverage stated |
| 3 Sectors | SIC in the 10-K header at filing date, S&P members, sampled years | sector caps change <= 0.03 Sharpe | >= 80% of sampled member-months covered |
| 4 Fundamentals before 2009 | list inputs of the 3 missing rules; EX-27 tags on a sample; rebuild the rules from OSAP parts; parse 2002-08 statements on a sample | proxy correlation rises a little from 0.50 | correlation >= 0.70 on 2010-15, else frozen v4 is untestable before 2010 |
| 5 Macro vintages | first releases from ALFRED for unemployment, industrial production, CPI, NFCI | no change in conclusions | states rebuilt as published; share of months that switch state reported |
| 6 13F | SEC bulk sets 2013+; legacy parser feasibility | weak add-on | coverage of S&P members >= 90%; one feature, filing-date timing |
| 7 Short interest | FINRA API and cached history | known: weak add-on after 2018 | exact dates and coverage stated |
| 8 Corporate actions | 100+ exits: cash or stock from 8-K 2.01 and merger documents | <= 0.1%/yr | >= 100 exits labelled |
| 9 Second universe | HistoricalIndexPrices, momentum and low-volatility parts of T3 only | unknown | price check against S&P >= 99% within 1%; other rules INSUFFICIENT |
| 10 Price checks | S&P prices 2014-25 against the second source; one-day moves > 50% incl. Moderna 2026-08-19 | none | every move verified or marked unverified |
| 11 Comparators | QUAL, VLUE, USMV, MTUM, RSP, SPY, others, adjusted closes (net of fees) | T3 beats most since 2013 | histories since launch |

Order: 1, 2, 3, 5 feed reruns of T3, C5, L4 (H2, H3, S&P eras). All reruns are on spent windows and count in the ledger. Requests to SEC stay under its rate limit. Anything not closed goes to DATA_GAPS.md with the paid source that would close it. Forward collection of short interest would need a scheduled job, which is not allowed, so only a manual script is supplied.
