CREATE TABLE IF NOT EXISTS state (
 mode VARCHAR(8) PRIMARY KEY CHECK (mode IN ('paper','demo')),
 payload JSON NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
 seq INTEGER PRIMARY KEY,
 mode VARCHAR(8) NOT NULL,
 account VARCHAR(40) NOT NULL,
 ts BIGINT NOT NULL,
 kind VARCHAR(32) NOT NULL,
 ref VARCHAR(100) UNIQUE,
 payload JSON NOT NULL
);
CREATE INDEX IF NOT EXISTS account_log ON journal(account,kind,seq);
CREATE INDEX IF NOT EXISTS event_log ON journal(mode,kind,seq);
CREATE TABLE IF NOT EXISTS candles (
 source VARCHAR(32) NOT NULL,
 symbol VARCHAR(24) NOT NULL,
 ts BIGINT NOT NULL,
 payload JSON NOT NULL,
 PRIMARY KEY (source,symbol,ts)
);
