"""SQLite backend (the default). Schema is unchanged from earlier versions."""

import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import ClassVar

from ..config import DEFAULT_DB_PATH
from ..models import Finding
from .base import DONE, PENDING, RESOLVED, UpdateStore

SCHEMA = """
CREATE TABLE IF NOT EXISTS updates (
    guid        TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    system      TEXT NOT NULL,
    source      TEXT NOT NULL,
    subject     TEXT NOT NULL,
    description TEXT,
    unique_key  TEXT NOT NULL UNIQUE,
    actioned    INTEGER DEFAULT 0,   -- 0 pending, 1 done by user, 2 resolved automatically
    notified    INTEGER DEFAULT 0
);
"""


class SQLiteStore(UpdateStore):
    name: ClassVar[str] = "sqlite"

    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute(SCHEMA)

    @classmethod
    def from_config(cls, cfg):
        return cls(cfg.get("general", "db_path", fallback=DEFAULT_DB_PATH))

    def close(self):
        self.db.close()

    def commit(self):
        self.db.commit()

    # --- writing findings -------------------------------------------------

    def add_finding(self, system, source, finding: Finding) -> bool:
        cur = self.db.execute(
            "INSERT OR IGNORE INTO updates "
            "(guid, created_at, system, source, subject, description, unique_key) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()),
             datetime.now(timezone.utc).isoformat(timespec="seconds"),
             system, source, finding.subject, finding.description,
             finding.unique_key))
        return cur.rowcount == 1

    def resolve_missing(self, source, current_keys):
        pending = [r["unique_key"] for r in self.db.execute(
            "SELECT unique_key FROM updates WHERE source = ? AND actioned = ?",
            (source, PENDING)).fetchall()]
        stale = [k for k in pending if k not in current_keys]
        self.db.executemany(
            "UPDATE updates SET actioned = ? WHERE unique_key = ?",
            [(RESOLVED, k) for k in stale])
        return len(stale)

    # --- notifications ----------------------------------------------------

    def sources_with_pending(self):
        return [r["source"] for r in self.db.execute(
            "SELECT DISTINCT source FROM updates WHERE actioned = ? ORDER BY source",
            (PENDING,)).fetchall()]

    def unnotified_pending(self, source):
        return [dict(r) for r in self.db.execute(
            "SELECT guid, subject, description, unique_key, created_at FROM updates "
            "WHERE actioned = ? AND notified = 0 AND source = ? ORDER BY subject",
            (PENDING, source)).fetchall()]

    def notified_backlog(self, source):
        return self.db.execute(
            "SELECT COUNT(*) c FROM updates WHERE actioned = ? AND notified = 1 "
            "AND source = ?", (PENDING, source)).fetchone()["c"]

    def mark_notified(self, guids):
        self.db.executemany("UPDATE updates SET notified = 1 WHERE guid = ?",
                            [(g,) for g in guids])

    def rearm_stale(self, source, days, now=None):
        now = now or datetime.now(timezone.utc)
        cutoff = (now - timedelta(days=days)).isoformat(timespec="seconds")
        # created_at is stored as ISO-8601 UTC, so string order matches time order
        cur = self.db.execute(
            "UPDATE updates SET notified = 0 "
            "WHERE actioned = ? AND notified = 1 AND source = ? AND created_at <= ?",
            (PENDING, source, cutoff))
        return cur.rowcount

    # --- user actions and queries -----------------------------------------

    def known_sources(self):
        return [r["source"] for r in self.db.execute(
            "SELECT DISTINCT source FROM updates ORDER BY source").fetchall()]

    def list_pending(self):
        return [dict(r) for r in self.db.execute(
            "SELECT guid, created_at, source, subject FROM updates "
            "WHERE actioned = ? ORDER BY created_at", (PENDING,)).fetchall()]

    def mark_done(self, guid_prefix):
        cur = self.db.execute(
            "UPDATE updates SET actioned = ? WHERE guid LIKE ? AND actioned = ?",
            (DONE, guid_prefix + "%", PENDING))
        return cur.rowcount

    def mark_all_done(self, source=None):
        if source is None:
            cur = self.db.execute("UPDATE updates SET actioned = ? WHERE actioned = ?",
                                  (DONE, PENDING))
        else:
            cur = self.db.execute(
                "UPDATE updates SET actioned = ? WHERE actioned = ? AND source = ?",
                (DONE, PENDING, source))
        return cur.rowcount

    def all_rows(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM updates").fetchall()]
