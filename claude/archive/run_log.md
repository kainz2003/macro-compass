# Archive run log

These limits apply to every daily run:
- OTC (Pink) stocks are not covered.
- Yahoo failures are logged daily (`failed/` dataset).
- The log holds counts and checksums only; data lives in a private B2 bucket.

| date (UTC) | symbols | prices ok | failed | shares rows | form25 checked / final price | objects (sha256[:16]) | restore test |
|---|---|---|---|---|---|---|---|
