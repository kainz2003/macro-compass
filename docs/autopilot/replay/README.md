# Historical replay fixture (backtest, not a live record)

These files are what the paper-portfolio dashboard shows until a live record exists:
- `latest.json`
- `performance.json`
- `monitor.json`
- the last 30 entries of `journal.jsonl`

They come from one historical replay of the same engine: one cycle per market day from 2025-12-11 to 2026-12-10, with later bars invisible to each cycle. They are labelled "historical replay" in the interface and must never be pooled with the paper record.

The full replay is reproducible and is not committed:

    python -m compass.autopilot replay --start 2025-12-11 --end 2026-12-10 --out <dir>

The full replay is the ledger, convictions, history, state and complete journal, about 5.2 MB.
