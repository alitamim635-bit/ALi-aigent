CREATE TABLE IF NOT EXISTS instagram_reply_events (
  event_id TEXT PRIMARY KEY,
  channel TEXT NOT NULL,
  category TEXT NOT NULL,
  status TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_instagram_reply_events_created
ON instagram_reply_events(created_at DESC);
