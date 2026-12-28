"""SQLite 持久层：把采集结果落盘，便于重复分析与离线查询。"""

from __future__ import annotations

import os
import sqlite3
from typing import Dict, List, Sequence

from . import taxonomy
from .gitdata import Change, Commit, TreeFile

_SCHEMA = """
CREATE TABLE IF NOT EXISTS commits (
    sha         TEXT PRIMARY KEY,
    author_name TEXT NOT NULL,
    author_email TEXT NOT NULL,
    identity    TEXT NOT NULL,
    ts          INTEGER NOT NULL,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS changes (
    sha        TEXT NOT NULL,
    path       TEXT NOT NULL,
    added      INTEGER NOT NULL,
    deleted    INTEGER NOT NULL,
    is_binary  INTEGER NOT NULL,
    klass      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    path  TEXT PRIMARY KEY,
    size  INTEGER NOT NULL,
    klass TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_changes_sha ON changes(sha);
CREATE INDEX IF NOT EXISTS idx_changes_path ON changes(path);
"""


class Store:
    def __init__(self, path: str):
        self.path = path
        parent = os.path.dirname(os.path.abspath(path))
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def clear(self) -> None:
        for table in ("commits", "changes", "files"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()

    def save(self, commits: Sequence[Commit], changes: Sequence[Change], files: Sequence[TreeFile]) -> None:
        self.clear()
        self.conn.executemany(
            "INSERT OR REPLACE INTO commits VALUES (?,?,?,?,?,?,?)",
            [
                (c.sha, c.author_name, c.author_email, c.identity, c.timestamp, c.subject, c.body)
                for c in commits
            ],
        )
        self.conn.executemany(
            "INSERT INTO changes VALUES (?,?,?,?,?,?)",
            [(ch.sha, ch.path, ch.added, ch.deleted, int(ch.is_binary), taxonomy.classify(ch.path)) for ch in changes],
        )
        self.conn.executemany(
            "INSERT OR REPLACE INTO files VALUES (?,?,?)",
            [(f.path, f.size, taxonomy.classify(f.path)) for f in files],
        )
        self.conn.commit()

    def counts(self) -> Dict[str, int]:
        out = {}
        for table in ("commits", "changes", "files"):
            out[table] = self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return out

    def class_bytes(self) -> List[Dict[str, object]]:
        rows = self.conn.execute(
            "SELECT klass, COUNT(*) AS files, SUM(size) AS bytes FROM files GROUP BY klass ORDER BY bytes DESC"
        ).fetchall()
        return [{"klass": r[0], "files": r[1], "bytes": r[2] or 0} for r in rows]

    def touches_by_class(self) -> List[Dict[str, object]]:
        rows = self.conn.execute(
            "SELECT klass, COUNT(*) AS touches FROM changes GROUP BY klass ORDER BY touches DESC"
        ).fetchall()
        return [{"klass": r[0], "touches": r[1]} for r in rows]
