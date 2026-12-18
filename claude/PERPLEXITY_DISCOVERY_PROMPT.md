# Perplexity discovery prompt (copy everything below the line)

The prompt is written so that the answers can be checked against what Macro Compass already has.
- Paste it as it stands. Run each numbered search separately if the tool truncates long answers.
- Paste the tables back. They will be audited the same way as earlier lists: clone or inspect each repository, check its history and point-in-time handling, then accept or reject it.

---

You are helping a quantitative equity research team find **real, usable** code repositories, datasets and APIs for
systematic investment research. The team already has the items below. Do not suggest them unless you know of a
materially better version, and say why.
- FRED/ALFRED (with vintages) and Kenneth French factor and industry portfolios.
- SEC EDGAR company facts (XBRL), submissions, Forms 3/4/5 and 8-K items.
- FDIC call reports and openFDA.
- FINRA short interest (2021+ only).
- Johnbrick S&P 500 historical constituents.
- Tiingo and yfinance prices.
- OpenSourceAP / openassetpricing predictor portfolios.
- Hugging Face ZipLime/sec-8k-events.
- edgartools, fredapi, pandas-datareader and tidyfinance.

They do **not** have CRSP, Compustat, I/B/E/S, OptionMetrics, FactSet or Bloomberg. They need free, or
academic-licence, alternatives where these exist.

## Rules for every answer

1. List only things that exist. For each item give the exact URL (GitHub, Hugging Face, Kaggle, DoltHub, Zenodo,
   a government or exchange page). Prefer repositories with commits in the last 24 months.
2. Separate **actual data** from **code that needs data you must buy**. Many repositories are wrappers around
   CRSP/Compustat or around a paid API. Say so explicitly.
3. State the **historical start date**. State whether the data is **point-in-time**: does each record carry the
   date it became public (filing acceptance time, release date, vintage), or is it today's revised history? For
   index or universe data, say whether **delisted / dead companies** are included.
4. State the identifier (CIK, CUSIP, PERMNO, ticker, FIGI, LEI). If only tickers, say how ticker reuse and changes
   are handled.
5. State the licence (MIT, Apache, GPL, CC-BY, none, terms of service) and whether commercial research use is allowed.
6. State cost: free, free with registration, academic (e.g. via WRDS), or paid, with an indicative price if public.
7. Do not invent performance numbers. If a repository claims returns, report the claim and say whether it is
   backtested, out of sample or live, and whether survivorship bias is likely.
8. If you are unsure whether something exists or is still maintained, say "unverified". Do not guess.

## Required output table (one table per search, these columns exactly)

| Strategy / use | Repository or dataset | URL | Data source behind it | Actual data or code only | Historical coverage (start–end) | Point-in-time? (how) | Universe (incl. delisted?) | Licence | Last update / maintained? | Implementation effort (low/med/high) | Main limitations |

After each table give three lines: **best free option**, **best paid option**, **what is still missing**.

## Searches (run each separately)

1. **Equity factor libraries and factor data.** Open-source factor construction (value, quality, profitability,
   investment, momentum, low risk, accruals, issuance) on free data. Global factor datasets: e.g. JKP "Global
   Factor Data", AQR data sets, Chen-Zimmermann, Hou-Xue-Zhang q-factors. Which provide **factor returns only** and
   which provide **firm-level characteristics**?
2. **Hedge-fund replication and style analysis.** Code and data for replicating hedge-fund indices or strategies from
   liquid factors or ETFs. Free hedge-fund index return series (e.g. HFRX, Eurekahedge, Credit Suisse/Barclay
   indices): which are downloadable, and from when?
3. **Market-neutral and long/short construction.** Repositories implementing industry-neutral, beta-neutral and
   dollar-neutral long/short portfolios with realistic costs, borrow fees and short constraints. Any free
   **historical stock-borrow fee / utilisation / locate** data (e.g. from securities-lending vendors, academic
   samples, SEC Reg SHO threshold lists, FINRA)?
4. **Macro and cross-asset.** Point-in-time macro panels beyond ALFRED, e.g.:
   - Philadelphia Fed Real-Time Data Set;
   - Survey of Professional Forecasters;
   - Blue Chip-like consensus;
   - Cleveland Fed inflation expectations;
   - nowcasts (NY Fed Staff Nowcast, Atlanta Fed GDPNow) **with historical vintages**;
   - economic-surprise indices built from public data.

   Also cross-asset trend and carry data: futures continuous contracts (free sources and their start dates), the
   FX carry history, and the commodity term structure.
5. **Alternative data with real history.**
   - Web traffic, app usage, job postings, satellite, shipping/AIS, credit-card panels, patents (USPTO PatentsView),
     government contracts (USAspending), lobbying (LDA), FDA/clinical trials (ClinicalTrials.gov history),
     product recalls, Google Trends, Wikipedia page views.
   - For each: earliest date, point-in-time status, and whether it is mapped to listed companies (with which
     identifier).
6. **Small-cap and neglected stocks.** Free data for US small and micro caps **including delisted names**:
   prices, delisting returns, analyst coverage counts, institutional ownership (13F parsed datasets with history),
   market-maker / quote data. Any survivorship-free Russell 2000 or S&P 600 historical constituent lists?
7. **Industry-specific data.** Give the free sources with history, mapped to companies where possible, for:
   - banks (call reports, Y-9C, deposit data such as FDIC SOD);
   - insurers (NAIC statutory data, Schedule P);
   - REITs (property-level, occupancy, cap rates);
   - energy (EIA, well-level production such as state commissions);
   - semiconductors (WSTS-like billings, fab capex);
   - biopharma (clinical-trial readouts with dates, PDUFA calendars, FDA approvals with announcement dates);
   - software (RPO, deferred revenue from XBRL);
   - airlines (DOT T-100, on-time data);
   - retail (Census MARTS, foot traffic).
8. **Financial statements and text.** Parsed 10-K/10-Q text datasets with history: EDGAR-CORPUS, Loughran-McDonald
   word lists and 10-X summaries, risk-factor section datasets, earnings-call transcripts (free? since when?),
   XBRL "Financial Statement and Notes" data sets with dimensions (segments). Any free point-in-time
   **restated vs as-first-reported** fundamentals?
9. **Insider, ownership and positioning.**
   - Parsed Form 4 datasets, 13F holdings panels with history, 13D/13G activist filings, N-PORT fund holdings.
   - CFTC Commitments of Traders.
   - Short interest before 2021 (any free archive of exchange short-interest files?).
   - Failures-to-deliver (SEC FTD files).
10. **Options and volatility.** Free or academic single-stock options history (implied volatility, skew, open interest,
    volume): CBOE DataShop samples, DoltHub options, Kaggle archives, academic sets. Free VIX futures term-structure
    history. State the start date and whether each covers individual stocks or only indices and ETFs.
11. **Portfolio construction and risk.** Maintained libraries for:
    - hierarchical risk parity, equal risk contribution, robust covariance (Ledoit-Wolf, nonlinear shrinkage);
    - drawdown control, transaction-cost models, turnover-constrained optimisation;
    - factor risk models (open-source Barra-like models on free data).

    Give the evidence each library cites: papers, or out-of-sample tests.
12. **Historical analyst estimates and revisions.** Any free or cheap point-in-time source of EPS/revenue consensus,
    revisions and recommendation history: e.g. Zacks via Nasdaq Data Link, Estimize, I/B/E/S academic access, Refinitiv
    academic, scraped Yahoo archives. Give the start date and whether past values are **as-of** values or overwritten.
13. **Point-in-time macro and policy expectations.** Historical fed funds futures / SOFR futures settlement prices
    (free?), the FedWatch history, Treasury yield curves (Fed GSW/THREEFAC), term premia (ACM, Kim-Wright), financial
    conditions indices with vintages, and the dates of central-bank communications (FOMC statements and minutes
    datasets).
14. **Academic replication packages.** Replication code and data for:
    - "Replicating Anomalies" (Hou, Xue, Zhang);
    - "Open Source Cross-Sectional Asset Pricing" (Chen, Zimmermann);
    - "Is There a Replication Crisis in Finance?" (Jensen, Kelly, Pedersen);
    - Gu-Kelly-Xiu "Empirical Asset Pricing via Machine Learning";
    - McLean-Pontiff (post-publication decay);
    - Harvey-Liu-Zhu (multiple testing);
    - Bailey-López de Prado (deflated Sharpe, PBO).

    Which packages run on free data, and which need CRSP/Compustat?

## Finally

Give a ranked list of the **10 most valuable free additions** for a team with an S&P 500-only, survivorship-free
universe from 2009, that wants to extend the history back to 1995 and down to small caps. For each, give one line
on what new, testable hypothesis it would unlock. Then list the **5 paid or academic datasets** with the highest
value per dollar, and say which of them are available through WRDS at a university (e.g. IE Business School).
