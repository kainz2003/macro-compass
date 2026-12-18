"""Phase D historical research data (2009+). RESEARCH ONLY: nothing here is imported by production ranking,
portfolio or trading code, and nothing here changes their weights or logic.

  store       gzip-JSON cache OUTSIDE the repository (HIST_DIR, default ~/.cache/macro-compass/hist); incremental
  membership  S&P 500 membership intervals rebuilt from Wikipedia's current list + historical changes table,
              with explicit quality checks (member-count drift reveals missing change records)
  ciks        ticker / company name -> SEC CIK, including companies that no longer file (delisted, acquired)
  sec         throttled, incremental SEC Company Facts download reduced to slim filing-dated rows, and
              point-in-time views (TTM flows and balance-sheet values as known strictly before a date)

Missing data stays missing: unresolved names, absent tags and pre-XBRL periods are reported, never filled.
CLI: python -m compass.hist {membership,ciks,sec,pit,coverage} --help
"""
