"""SQLite storage engine for code snippets with TTL expiration and burn-after-read."""

from __future__ import annotations

import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


class PasteDB:
    """Thread-safe SQLite store for text/code snippets."""

    def __init__(self, db_path: Path | str = "pastebin.db") -> None:
        self.db_path = str(db_path)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pastes (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    language TEXT NOT NULL DEFAULT 'text',
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_ts REAL,
                    burn_after_read INTEGER NOT NULL DEFAULT 0,
                    views INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def purge_expired(self) -> int:
        now_ts = time.time()
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM pastes WHERE expires_ts IS NOT NULL AND expires_ts <= ?", (now_ts,))
            return cur.rowcount

    def create_paste(
        self,
        content: str,
        title: str = "Untitled Snippet",
        language: str = "text",
        ttl_minutes: Optional[float] = None,
        burn_after_read: bool = False,
    ) -> Dict[str, Any]:
        if not content:
            raise ValueError("Content cannot be empty.")
        paste_id = secrets.token_urlsafe(6)
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        expires_ts = (time.time() + float(ttl_minutes) * 60.0) if ttl_minutes and ttl_minutes > 0 else None
        clean_title = title.strip() or "Untitled Snippet"
        clean_lang = language.strip().lower() or "text"

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pastes (id, title, language, content, created_at, expires_ts, burn_after_read, views)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (paste_id, clean_title, clean_lang, content, now_iso, expires_ts, 1 if burn_after_read else 0),
            )
            row = conn.execute("SELECT * FROM pastes WHERE id = ?", (paste_id,)).fetchone()
            return self._row_to_dict(row)

    def get_paste(self, paste_id: str, consume: bool = True) -> Optional[Dict[str, Any]]:
        self.purge_expired()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM pastes WHERE id = ?", (paste_id,)).fetchone()
            if not row:
                return None
            data = self._row_to_dict(row)
            if consume:
                if data["burn_after_read"]:
                    conn.execute("DELETE FROM pastes WHERE id = ?", (paste_id,))
                    data["burned"] = True
                else:
                    conn.execute("UPDATE pastes SET views = views + 1 WHERE id = ?", (paste_id,))
                    data["views"] += 1
            return data

    def list_pastes(self, query: Optional[str] = None, language: Optional[str] = None) -> List[Dict[str, Any]]:
        self.purge_expired()
        sql = "SELECT id, title, language, created_at, expires_ts, burn_after_read, views FROM pastes WHERE 1=1"
        params: List[Any] = []
        if query:
            sql += " AND (LOWER(title) LIKE ? OR LOWER(content) LIKE ?)"
            q = f"%{query.strip().lower()}%"
            params.extend([q, q])
        if language:
            sql += " AND LOWER(language) = LOWER(?)"
            params.append(language.strip())
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "language": r["language"],
                    "created_at": r["created_at"],
                    "burn_after_read": bool(r["burn_after_read"]),
                    "views": r["views"],
                }
                for r in rows
            ]

    def delete_paste(self, paste_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM pastes WHERE id = ?", (paste_id,))
            return cur.rowcount > 0

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "language": row["language"],
            "content": row["content"],
            "created_at": row["created_at"],
            "expires_ts": row["expires_ts"],
            "burn_after_read": bool(row["burn_after_read"]),
            "views": row["views"],
        }
