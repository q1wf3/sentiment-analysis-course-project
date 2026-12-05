CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('text', 'csv')),
    total INTEGER NOT NULL CHECK (total BETWEEN 1 AND 500),
    model_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS predictions (
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position > 0),
    text TEXT NOT NULL,
    label TEXT NOT NULL CHECK (label IN ('negative', 'neutral', 'positive')),
    negative REAL NOT NULL CHECK (negative BETWEEN 0 AND 1),
    neutral REAL NOT NULL CHECK (neutral BETWEEN 0 AND 1),
    positive REAL NOT NULL CHECK (positive BETWEEN 0 AND 1),
    PRIMARY KEY (run_id, position)
);
