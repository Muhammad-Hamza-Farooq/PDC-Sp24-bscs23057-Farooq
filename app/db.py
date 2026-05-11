from __future__ import annotations

import os
import sqlite3
import time
from dataclasses import dataclass
from typing import Any


def _db_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "..", "studysync.sqlite3")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
              user_id TEXT PRIMARY KEY,
              is_premium INTEGER NOT NULL DEFAULT 0,
              updated_at_ms INTEGER NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS webhook_events (
              event_id TEXT PRIMARY KEY,
              event_type TEXT NOT NULL,
              received_at_ms INTEGER NOT NULL,
              processed_at_ms INTEGER,
              status TEXT NOT NULL,
              attempts INTEGER NOT NULL DEFAULT 0,
              last_error TEXT
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def list_events(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT event_id, event_type, received_at_ms, processed_at_ms, status, attempts, last_error
        FROM webhook_events
        ORDER BY received_at_ms DESC
        LIMIT ?;
        """,
        (max(1, min(int(limit), 200)),),
    ).fetchall()
    return [
        {
            "event_id": r["event_id"],
            "event_type": r["event_type"],
            "received_at_ms": r["received_at_ms"],
            "processed_at_ms": r["processed_at_ms"],
            "status": r["status"],
            "attempts": r["attempts"],
            "last_error": r["last_error"],
        }
        for r in rows
    ]


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass(frozen=True)
class WebhookProcessResult:
    status: str
    message: str


def ensure_user_exists(conn: sqlite3.Connection, user_id: str) -> None:
    conn.execute(
        """
        INSERT INTO users(user_id, is_premium, updated_at_ms)
        VALUES(?, 1, ?)
        ON CONFLICT(user_id) DO NOTHING;
        """,
        (user_id, now_ms()),
    )


def set_premium(conn: sqlite3.Connection, user_id: str, is_premium: bool) -> None:
    conn.execute(
        """
        INSERT INTO users(user_id, is_premium, updated_at_ms)
        VALUES(?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
          is_premium=excluded.is_premium,
          updated_at_ms=excluded.updated_at_ms;
        """,
        (user_id, 1 if is_premium else 0, now_ms()),
    )


def get_user(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT user_id, is_premium, updated_at_ms FROM users WHERE user_id=?;", (user_id,)).fetchone()
    if not row:
        return None
    return {"user_id": row["user_id"], "is_premium": bool(row["is_premium"]), "updated_at_ms": row["updated_at_ms"]}


def insert_event_if_new(conn: sqlite3.Connection, event_id: str, event_type: str) -> bool:
    try:
        conn.execute(
            """
            INSERT INTO webhook_events(event_id, event_type, received_at_ms, status, attempts)
            VALUES(?, ?, ?, 'received', 0);
            """,
            (event_id, event_type, now_ms()),
        )
        return True
    except sqlite3.IntegrityError:
        return False


def get_event(conn: sqlite3.Connection, event_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT event_id, event_type, received_at_ms, processed_at_ms, status, attempts, last_error
        FROM webhook_events
        WHERE event_id=?;
        """,
        (event_id,),
    ).fetchone()
    if not row:
        return None
    return {
        "event_id": row["event_id"],
        "event_type": row["event_type"],
        "received_at_ms": row["received_at_ms"],
        "processed_at_ms": row["processed_at_ms"],
        "status": row["status"],
        "attempts": row["attempts"],
        "last_error": row["last_error"],
    }


def mark_attempt(conn: sqlite3.Connection, event_id: str) -> None:
    conn.execute(
        """
        UPDATE webhook_events
        SET attempts = attempts + 1
        WHERE event_id = ?;
        """,
        (event_id,),
    )


def mark_processed(conn: sqlite3.Connection, event_id: str) -> None:
    conn.execute(
        """
        UPDATE webhook_events
        SET status='processed', processed_at_ms=?, last_error=NULL
        WHERE event_id=?;
        """,
        (now_ms(), event_id),
    )


def mark_failed(conn: sqlite3.Connection, event_id: str, error: str) -> None:
    conn.execute(
        """
        UPDATE webhook_events
        SET status='failed', last_error=?
        WHERE event_id=?;
        """,
        (error[:800], event_id),
    )

