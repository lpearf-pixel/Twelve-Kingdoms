"""Durable, idempotent task and human-review queues."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

TASK_STATES = (
    "PENDING", "RUNNING", "SUCCESS", "RETRY", "BLOCKED", "WAITING_QUOTA",
    "WAITING_NETWORK", "WAITING_REVIEW", "FAILED", "SKIPPED",
)
REVIEW_DECISIONS = ("APPROVE", "REJECT", "DEFER")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Queue:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY, task_type TEXT NOT NULL,
                    character_id TEXT, variant_id TEXT, priority INTEGER NOT NULL DEFAULT 0,
                    source_url TEXT, source_type TEXT, source_hash TEXT,
                    status TEXT NOT NULL CHECK(status IN
                      ('PENDING','RUNNING','SUCCESS','RETRY','BLOCKED','WAITING_QUOTA',
                       'WAITING_NETWORK','WAITING_REVIEW','FAILED','SKIPPED')),
                    attempt_count INTEGER NOT NULL DEFAULT 0, last_error TEXT,
                    created_at TEXT NOT NULL, started_at TEXT, updated_at TEXT NOT NULL,
                    next_run_at TEXT, checkpoint TEXT, model_used TEXT,
                    input_tokens INTEGER, output_tokens INTEGER, estimated_cost REAL,
                    result_path TEXT, git_commit TEXT, idempotency_key TEXT NOT NULL UNIQUE
                );
                CREATE INDEX IF NOT EXISTS tasks_due ON tasks(status, next_run_at, priority);
                CREATE TABLE IF NOT EXISTS reviews (
                    review_id TEXT PRIMARY KEY, character_id TEXT NOT NULL,
                    image_id TEXT NOT NULL, source_url TEXT NOT NULL, image_url TEXT NOT NULL,
                    variant_id TEXT, concern TEXT NOT NULL, evidence TEXT NOT NULL,
                    recommendation TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING'
                      CHECK(status IN ('PENDING','APPROVE','REJECT','DEFER')),
                    created_at TEXT NOT NULL, decided_at TEXT,
                    UNIQUE(character_id, image_id, source_url)
                );
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                """
            )

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level="DEFERRED")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def enqueue(self, task_type: str, idempotency_key: str, *, priority: int = 0,
                character_id: str | None = None, variant_id: str | None = None,
                source_url: str | None = None, source_type: str | None = None,
                source_hash: str | None = None, checkpoint: dict | None = None) -> str:
        stamp = now()
        with self.connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO tasks
                (task_id,task_type,character_id,variant_id,priority,source_url,source_type,
                 source_hash,status,created_at,updated_at,next_run_at,checkpoint,idempotency_key)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (uuid.uuid4().hex, task_type, character_id, variant_id, priority, source_url,
                 source_type, source_hash, "PENDING", stamp, stamp, stamp,
                 json.dumps(checkpoint, ensure_ascii=False) if checkpoint is not None else None,
                 idempotency_key),
            )
            row = db.execute("SELECT task_id FROM tasks WHERE idempotency_key=?",
                             (idempotency_key,)).fetchone()
            return row["task_id"]

    def claim_next(self) -> dict | None:
        stamp = now()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT task_id FROM tasks WHERE status IN ('PENDING','RETRY')
                   AND (next_run_at IS NULL OR next_run_at<=?)
                   ORDER BY priority DESC, created_at, task_id LIMIT 1""", (stamp,)
            ).fetchone()
            if row is None:
                return None
            db.execute(
                """UPDATE tasks SET status='RUNNING', attempt_count=attempt_count+1,
                   started_at=?, updated_at=? WHERE task_id=?""",
                (stamp, stamp, row["task_id"]),
            )
            task = db.execute("SELECT * FROM tasks WHERE task_id=?", (row["task_id"],)).fetchone()
            return dict(task)

    def finish(self, task_id: str, status: str, *, error: str | None = None,
               checkpoint: dict | None = None, result_path: str | None = None) -> None:
        if status not in TASK_STATES or status == "RUNNING":
            raise ValueError(f"invalid terminal task status: {status}")
        with self.connect() as db:
            db.execute(
                """UPDATE tasks SET status=?, last_error=?, checkpoint=COALESCE(?,checkpoint),
                   result_path=COALESCE(?,result_path), updated_at=? WHERE task_id=?""",
                (status, error, json.dumps(checkpoint, ensure_ascii=False) if checkpoint else None,
                 result_path, now(), task_id),
            )

    def recover_running(self) -> int:
        with self.connect() as db:
            cur = db.execute(
                """UPDATE tasks SET status='RETRY', last_error='interrupted; resumed after restart',
                   next_run_at=?, updated_at=? WHERE status='RUNNING'""", (now(), now())
            )
            return cur.rowcount

    def get(self, task_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            return dict(row) if row else None

    def retry(self, task_id: str) -> bool:
        with self.connect() as db:
            cur = db.execute(
                """UPDATE tasks SET status='PENDING', last_error=NULL, next_run_at=?,
                   updated_at=? WHERE task_id=? AND status IN ('FAILED','BLOCKED','RETRY',
                   'WAITING_QUOTA','WAITING_NETWORK','WAITING_REVIEW')""",
                (now(), now(), task_id),
            )
            return cur.rowcount == 1

    def list_tasks(self, limit: int = 50) -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,))]

    def add_review(self, *, character_id: str, image_id: str, source_url: str,
                   image_url: str, variant_id: str | None, concern: str,
                   evidence: str, recommendation: str) -> str:
        with self.connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO reviews
                (review_id,character_id,image_id,source_url,image_url,variant_id,concern,
                 evidence,recommendation,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (uuid.uuid4().hex, character_id, image_id, source_url, image_url, variant_id,
                 concern, evidence, recommendation, now()),
            )
            row = db.execute(
                "SELECT review_id FROM reviews WHERE character_id=? AND image_id=? AND source_url=?",
                (character_id, image_id, source_url),
            ).fetchone()
            return row["review_id"]

    def decide_review(self, review_id: str, decision: str) -> bool:
        if decision not in REVIEW_DECISIONS:
            raise ValueError(f"invalid review decision: {decision}")
        with self.connect() as db:
            cur = db.execute(
                "UPDATE reviews SET status=?, decided_at=? WHERE review_id=? AND status='PENDING'",
                (decision, now(), review_id),
            )
            return cur.rowcount == 1

    def get_review(self, review_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM reviews WHERE review_id=?", (review_id,)).fetchone()
            return dict(row) if row else None

    def list_reviews(self, status: str = "PENDING") -> list[dict]:
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM reviews WHERE status=? ORDER BY created_at", (status,))]

    def counts(self) -> dict[str, int]:
        with self.connect() as db:
            tasks = {row["status"]: row["n"] for row in db.execute(
                "SELECT status,COUNT(*) AS n FROM tasks GROUP BY status")}
            tasks["WAITING_REVIEW_ITEMS"] = db.execute(
                "SELECT COUNT(*) FROM reviews WHERE status='PENDING'").fetchone()[0]
            return tasks
