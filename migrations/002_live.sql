CREATE TABLE IF NOT EXISTS live_journal (
 seq INTEGER PRIMARY KEY,
 ts BIGINT NOT NULL,
 client_id VARCHAR(40) NOT NULL,
 status VARCHAR(24) NOT NULL,
 payload JSON NOT NULL,
 UNIQUE(client_id,status)
);
CREATE INDEX IF NOT EXISTS live_time ON live_journal(ts);
