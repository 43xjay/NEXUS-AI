CREATE TABLE IF NOT EXISTS notifications (
 seq INTEGER PRIMARY KEY,
 mode VARCHAR(8) NOT NULL CHECK (mode IN ('paper','demo')),
 ts BIGINT NOT NULL,
 category VARCHAR(20) NOT NULL,
 acknowledged BIGINT,
 payload JSON NOT NULL
);
CREATE INDEX IF NOT EXISTS notification_history ON notifications(mode,seq);
CREATE INDEX IF NOT EXISTS notification_unread ON notifications(mode,acknowledged,seq);
