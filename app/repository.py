"""Transactional SQLite storage for runs and their predictions."""

import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.schemas import LABELS, Prediction, RunInfo, RunResult, Source

DDL = Path(__file__).with_name("schema.sql")


class RunRepository:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(DDL.read_text(encoding="utf-8"))

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def save(self, source: Source, version: str, predictions: list[Prediction]) -> RunResult:
        created = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO runs (created_at, source, total, model_version) VALUES (?, ?, ?, ?)",
                (created, source, len(predictions), version),
            )
            run_id = cursor.lastrowid
            connection.executemany(
                "INSERT INTO predictions VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (run_id, item.position, item.text, item.label, *(item.scores[c] for c in LABELS))
                    for item in predictions
                ],
            )
        counts = Counter(item.label for item in predictions)
        return RunResult(
            id=run_id,
            created_at=created,
            source=source,
            total=len(predictions),
            model_version=version,
            counts={label: counts[label] for label in LABELS},
            predictions=predictions,
        )

    def list(self, limit: int, offset: int) -> list[RunInfo]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT r.*, sum(p.label = 'negative') AS negative,
                       sum(p.label = 'neutral') AS neutral, sum(p.label = 'positive') AS positive
                  FROM (SELECT * FROM runs ORDER BY id DESC LIMIT ? OFFSET ?) AS r
                  JOIN predictions AS p ON r.id = p.run_id
                 GROUP BY r.id ORDER BY r.id DESC
                """,
                (limit, offset),
            ).fetchall()
        return [RunInfo(**dict(row), counts={label: row[label] for label in LABELS}) for row in rows]

    def get(self, run_id: int) -> RunResult | None:
        with self.connect() as connection:
            connection.execute("BEGIN")
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            items = connection.execute(
                "SELECT * FROM predictions WHERE run_id = ? ORDER BY position", (run_id,)
            ).fetchall()
        predictions = [
            Prediction(
                position=item["position"],
                text=item["text"],
                label=item["label"],
                scores={label: item[label] for label in LABELS},
            )
            for item in items
        ]
        counts = Counter(item.label for item in predictions)
        return RunResult(
            **dict(row), counts={label: counts[label] for label in LABELS}, predictions=predictions
        )

    def delete(self, run_id: int) -> bool:
        with self.connect() as connection:
            cursor = connection.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            return cursor.rowcount == 1
