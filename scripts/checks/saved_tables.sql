-- Every table the live Front desk's database may hold, as it was when first saved, whatever has been added to it since.
-- `uv run python scripts/checks/saved_tables.py write` adds new ones. Nothing here is ever changed. A table is taken out,
-- by hand, only once the live database no longer holds it, or what it held is read from elsewhere.
CREATE TABLE accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, google_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, email TEXT NOT NULL);
CREATE TABLE groups (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL);
CREATE TABLE members (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, account INTEGER NOT NULL, PRIMARY KEY (group_id, account));
CREATE TABLE voices (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, id TEXT NOT NULL, version INTEGER NOT NULL, voice TEXT NOT NULL, PRIMARY KEY (group_id, id));
CREATE TABLE payments (id TEXT PRIMARY KEY, account INTEGER NOT NULL, paid_cents INTEGER NOT NULL, fee_cents INTEGER NOT NULL, cut_cents INTEGER NOT NULL);
CREATE TABLE ledger (id INTEGER PRIMARY KEY, account INTEGER NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL, cents INTEGER NOT NULL, gift_cents INTEGER NOT NULL, session INTEGER, payment TEXT REFERENCES payments, note TEXT);
CREATE TABLE refunds_taken (key TEXT PRIMARY KEY, account INTEGER NOT NULL, payment TEXT NOT NULL REFERENCES payments, cents INTEGER NOT NULL, taken_at TEXT NOT NULL);
CREATE TABLE tabs (session INTEGER PRIMARY KEY, host INTEGER NOT NULL, open INTEGER NOT NULL, kept TEXT NOT NULL);
CREATE TABLE closed_accounts (account INTEGER PRIMARY KEY);
CREATE TABLE sessions (number INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, secret TEXT NOT NULL UNIQUE, host_key TEXT NOT NULL UNIQUE, guest_key TEXT NOT NULL UNIQUE, host INTEGER NOT NULL, group_id INTEGER NOT NULL, group_name TEXT NOT NULL, started_at TEXT NOT NULL, stage TEXT NOT NULL);
CREATE TABLE start_logs (session INTEGER PRIMARY KEY, log TEXT NOT NULL);
CREATE TABLE session_cap (cap INTEGER NOT NULL);
CREATE TABLE hashed_sign_ins (mark_hash TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE, last_used TEXT NOT NULL);
CREATE TABLE own_voices (group_id INTEGER NOT NULL, id TEXT NOT NULL, account INTEGER NOT NULL, PRIMARY KEY (group_id, id), FOREIGN KEY (group_id, id) REFERENCES voices ON DELETE CASCADE);
CREATE TABLE forgotten_voices (group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE, id TEXT NOT NULL, PRIMARY KEY (group_id, id));
