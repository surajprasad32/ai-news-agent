"""Parameterized SQLite storage for runs, seen stories, step checkpoints, and daily API quotas."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from news_agent.security import mask_secrets

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    slot TEXT NOT NULL,
    status TEXT NOT NULL,
    dry_run INTEGER NOT NULL DEFAULT 0,
    stories_found INTEGER NOT NULL DEFAULT 0,
    stories_rejected INTEGER NOT NULL DEFAULT 0,
    stories_restored INTEGER NOT NULL DEFAULT 0,
    sources_checked INTEGER NOT NULL DEFAULT 0,
    errors_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS seen_stories (
    story_id TEXT PRIMARY KEY,
    normalized_url TEXT NOT NULL,
    canonical_title TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_reported_at TEXT,
    last_run_id TEXT,
    source_count INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_seen_url ON seen_stories(normalized_url);

CREATE TABLE IF NOT EXISTS run_checkpoints (
    run_id TEXT NOT NULL,
    step_name TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    saved_at TEXT NOT NULL,
    PRIMARY KEY (run_id, step_name)
);

CREATE TABLE IF NOT EXISTS api_usage_daily (
    quota_date TEXT NOT NULL,
    model_id TEXT NOT NULL,
    request_count INTEGER NOT NULL DEFAULT 0,
    token_count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (quota_date, model_id)
);

CREATE TABLE IF NOT EXISTS api_calls_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    model_id TEXT NOT NULL,
    role TEXT NOT NULL,
    tokens_estimated INTEGER NOT NULL DEFAULT 0,
    success INTEGER NOT NULL DEFAULT 1,
    fallback_used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StateDB:
    """Thin parameterized SQLite wrapper. All queries use `?` placeholders."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> StateDB:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # --- Runs ---
    def start_run(
        self, run_id: str, slot: str, *, dry_run: bool = False, started_at: datetime | None = None
    ) -> None:
        self.conn.execute(
            """
            INSERT OR IGNORE INTO runs (run_id, started_at, slot, status, dry_run)
            VALUES (?, ?, ?, ?, ?)
            """,
            (run_id, (started_at or datetime.now(timezone.utc)).isoformat(), slot, "running", 1 if dry_run else 0),
        )
        self.conn.commit()

    def finish_run(
        self,
        run_id: str,
        *,
        status: str,
        stories_found: int,
        stories_rejected: int,
        stories_restored: int,
        sources_checked: int,
        errors: list[str],
    ) -> None:
        safe_errors = [mask_secrets(e) for e in errors]
        self.conn.execute(
            """
            UPDATE runs
            SET finished_at = ?, status = ?, stories_found = ?, stories_rejected = ?,
                stories_restored = ?, sources_checked = ?, errors_json = ?
            WHERE run_id = ?
            """,
            (
                _utc_now_iso(),
                status,
                stories_found,
                stories_rejected,
                stories_restored,
                sources_checked,
                json.dumps(safe_errors, ensure_ascii=False),
                run_id,
            ),
        )
        self.conn.commit()

    def get_last_successful_run_time(self) -> datetime | None:
        row = self.conn.execute(
            """
            SELECT started_at FROM runs
            WHERE status = 'completed' AND dry_run = 0 AND slot NOT LIKE '%-test'
            ORDER BY started_at DESC
            LIMIT 1
            """
        ).fetchone()
        if not row:
            return None
        try:
            dt = datetime.fromisoformat(row["started_at"])
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    def get_resumable_run_id(self, slot: str, *, not_before: datetime) -> str | None:
        """Return a recent unfinished run of the same slot. Older ones are closed as failed."""
        self.conn.execute(
            "UPDATE runs SET status = 'failed' WHERE status = 'running' AND (slot != ? OR started_at < ?)",
            (slot, not_before.astimezone(timezone.utc).isoformat()),
        )
        self.conn.commit()
        row = self.conn.execute(
            """
            SELECT run_id FROM runs
            WHERE status = 'running' AND dry_run = 0 AND slot = ?
            ORDER BY started_at DESC
            LIMIT 1
            """,
            (slot,),
        ).fetchone()
        return str(row["run_id"]) if row else None

    # --- Seen stories ---
    def get_seen_by_url(self, normalized_url: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM seen_stories WHERE normalized_url = ?",
            (normalized_url,),
        ).fetchone()
        return dict(row) if row else None

    def get_all_seen_stories(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM seen_stories ORDER BY last_reported_at").fetchall()
        return [dict(r) for r in rows]

    def mark_story_reported(
        self,
        *,
        story_id: str,
        normalized_url: str,
        canonical_title: str,
        content_hash: str,
        run_id: str,
        source_count: int,
    ) -> None:
        now = _utc_now_iso()
        safe_title = mask_secrets(canonical_title)
        existing = self.conn.execute(
            "SELECT story_id FROM seen_stories WHERE story_id = ?",
            (story_id,),
        ).fetchone()
        if existing:
            self.conn.execute(
                """
                UPDATE seen_stories
                SET content_hash = ?, last_reported_at = ?, last_run_id = ?, source_count = ?
                WHERE story_id = ?
                """,
                (content_hash, now, run_id, source_count, story_id),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO seen_stories
                    (story_id, normalized_url, canonical_title, content_hash,
                     first_seen_at, last_reported_at, last_run_id, source_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (story_id, normalized_url, safe_title, content_hash, now, now, run_id, source_count),
            )
        self.conn.commit()

    def prune_seen_stories(self, *, older_than: datetime) -> None:
        self.conn.execute(
            "DELETE FROM seen_stories WHERE last_reported_at < ?",
            (older_than.astimezone(timezone.utc).isoformat(),),
        )
        self.conn.commit()

    # --- Checkpoints ---
    def purge_checkpoints(self) -> None:
        """Erase all saved article text, including from free pages and the write-ahead log."""
        self.conn.execute("DELETE FROM run_checkpoints")
        self.conn.commit()
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        self.conn.execute("VACUUM")
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")

    def export_clean_copy(self, target: Path) -> None:
        """Write a copy without any article text, safe for a public repository."""
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        copy = sqlite3.connect(str(target))
        try:
            self.conn.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE;")
            copy.execute("DELETE FROM run_checkpoints")
            copy.commit()
            copy.execute("VACUUM")
        finally:
            copy.close()

    def save_checkpoint(self, run_id: str, step_name: str, payload: Any) -> None:
        serialized = mask_secrets(json.dumps(payload, ensure_ascii=False, default=str))
        self.conn.execute(
            """
            INSERT INTO run_checkpoints (run_id, step_name, payload_json, saved_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(run_id, step_name)
            DO UPDATE SET payload_json = excluded.payload_json, saved_at = excluded.saved_at
            """,
            (run_id, step_name, serialized, _utc_now_iso()),
        )
        self.conn.commit()

    def load_checkpoint(self, run_id: str, step_name: str) -> Any | None:
        row = self.conn.execute(
            "SELECT payload_json FROM run_checkpoints WHERE run_id = ? AND step_name = ?",
            (run_id, step_name),
        ).fetchone()
        if not row:
            return None
        return json.loads(row["payload_json"])

    # --- Daily quota tracking (keyed by Pacific date) ---
    def get_daily_usage(self, quota_date: str, model_id: str) -> tuple[int, int]:
        row = self.conn.execute(
            "SELECT request_count, token_count FROM api_usage_daily WHERE quota_date = ? AND model_id = ?",
            (quota_date, model_id),
        ).fetchone()
        if not row:
            return 0, 0
        return int(row["request_count"]), int(row["token_count"])

    def record_daily_usage(self, quota_date: str, model_id: str, tokens: int) -> None:
        self.conn.execute(
            """
            INSERT INTO api_usage_daily (quota_date, model_id, request_count, token_count)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(quota_date, model_id)
            DO UPDATE SET
                request_count = api_usage_daily.request_count + 1,
                token_count = api_usage_daily.token_count + excluded.token_count
            """,
            (quota_date, model_id, max(0, int(tokens))),
        )
        self.conn.commit()

    def log_api_call(
        self,
        *,
        run_id: str | None,
        model_id: str,
        role: str,
        tokens_estimated: int,
        success: bool,
        fallback_used: bool = False,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO api_calls_log
                (run_id, model_id, role, tokens_estimated, success, fallback_used, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                model_id,
                role,
                max(0, int(tokens_estimated)),
                1 if success else 0,
                1 if fallback_used else 0,
                _utc_now_iso(),
            ),
        )
        self.conn.commit()

    def get_api_call_counts_for_run(self, run_id: str) -> dict[str, int]:
        rows = self.conn.execute(
            """
            SELECT model_id, COUNT(*) AS cnt
            FROM api_calls_log
            WHERE run_id = ?
            GROUP BY model_id
            ORDER BY model_id
            """,
            (run_id,),
        ).fetchall()
        return {str(r["model_id"]): int(r["cnt"]) for r in rows}
