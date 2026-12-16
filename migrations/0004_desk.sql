-- Approval desk: the local desk agent (next to IB Gateway) publishes its state; the owner's approve / reject clicks
-- wait here until the agent collects them (each is re-validated by the agent before any order is sent).
CREATE TABLE IF NOT EXISTS desk_state (k TEXT PRIMARY KEY, json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS desk_decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, proposal_id TEXT NOT NULL, decision TEXT NOT NULL CHECK (decision IN ('approve','reject')),
  note TEXT, by_email TEXT NOT NULL, at TEXT NOT NULL, collected_at TEXT, UNIQUE (proposal_id));
