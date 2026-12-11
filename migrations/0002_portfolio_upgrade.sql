-- Platform upgrade: additive only (no existing column changes), so the live database migrates without data loss.
ALTER TABLE portfolios ADD COLUMN objective TEXT;
ALTER TABLE portfolios ADD COLUMN constraints_json TEXT;
ALTER TABLE transactions ADD COLUMN ratio REAL;
ALTER TABLE transactions ADD COLUMN to_currency TEXT;
ALTER TABLE transactions ADD COLUMN to_amount REAL;
-- per-owner instrument metadata: overrides/extends Yahoo profile data; manual price for unlisted or delisted securities
CREATE TABLE IF NOT EXISTS instruments (
  owner TEXT NOT NULL, symbol TEXT NOT NULL, name TEXT, exchange TEXT, security_type TEXT, currency TEXT, notes TEXT,
  manual_price REAL, manual_price_date TEXT,
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
  PRIMARY KEY (owner, symbol)
);
-- last delayed quote per symbol (market data, not portfolio data): rate-limits Yahoo and serves a labelled stale fallback
CREATE TABLE IF NOT EXISTS quote_cache (symbol TEXT PRIMARY KEY, json TEXT NOT NULL, fetched_at TEXT NOT NULL);
