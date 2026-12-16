-- Tiingo (and other metered providers): request counters and unique symbols per month, for the owner-only quote API.
CREATE TABLE IF NOT EXISTS api_usage (k TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS api_symbols (provider TEXT NOT NULL, month TEXT NOT NULL, symbol TEXT NOT NULL, PRIMARY KEY (provider, month, symbol));
