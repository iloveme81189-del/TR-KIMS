"""
TR-KIMS AI Agent — Persistent Memory Store
Uses SQLite (zero cost, zero setup) to track agent state, run history,
TAT baselines, and anomaly records across sessions.
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from agent.core.logger import get_logger

log = get_logger("agent.memory")


class AgentMemory:
    """Lightweight SQLite-backed persistent memory for the AI Agent."""

    def __init__(self, db_path: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Create tables if they don't exist."""
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS run_history (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_at      TEXT NOT NULL,
                    status      TEXT NOT NULL,
                    records     INTEGER DEFAULT 0,
                    mean_tat    REAL,
                    sla_breach  REAL,
                    report_path TEXT,
                    notes       TEXT
                );

                CREATE TABLE IF NOT EXISTS tat_baselines (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    group_key   TEXT NOT NULL UNIQUE,
                    mean_tat    REAL,
                    median_tat  REAL,
                    p95_tat     REAL,
                    updated_at  TEXT
                );

                CREATE TABLE IF NOT EXISTS anomalies (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    detected_at TEXT NOT NULL,
                    group_key   TEXT NOT NULL,
                    tat_value   REAL,
                    z_score     REAL,
                    resolved    INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS kv_store (
                    key         TEXT PRIMARY KEY,
                    value       TEXT,
                    updated_at  TEXT
                );
            """)
        log.info(f"Memory store initialized at {self.db_path}")

    # ── Key-Value Store ────────────────────────────────────────────────────

    def set(self, key: str, value: Any):
        """Store any JSON-serializable value by key."""
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO kv_store (key, value, updated_at) VALUES (?, ?, ?)",
                (key, json.dumps(value), datetime.now().isoformat())
            )

    def get(self, key: str, default: Any = None) -> Any:
        """Retrieve a stored value by key."""
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM kv_store WHERE key=?", (key,)).fetchone()
            if row:
                return json.loads(row["value"])
            return default

    # ── Run History ────────────────────────────────────────────────────────

    def log_run(self, status: str, records: int = 0, mean_tat: float = None,
                sla_breach: float = None, report_path: str = None, notes: str = None):
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO run_history
                   (run_at, status, records, mean_tat, sla_breach, report_path, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (datetime.now().isoformat(), status, records,
                 mean_tat, sla_breach, report_path, notes)
            )
        log.info(f"Run logged: status={status} records={records}")

    def get_last_run(self) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM run_history ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return dict(row) if row else None

    def get_run_history(self, limit: int = 30) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM run_history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    # ── TAT Baselines ──────────────────────────────────────────────────────

    def update_baseline(self, group_key: str, mean_tat: float,
                        median_tat: float, p95_tat: float):
        with self._connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO tat_baselines
                   (group_key, mean_tat, median_tat, p95_tat, updated_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (group_key, mean_tat, median_tat, p95_tat, datetime.now().isoformat())
            )

    def get_baseline(self, group_key: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM tat_baselines WHERE group_key=?", (group_key,)
            ).fetchone()
            return dict(row) if row else None

    # ── Anomalies ──────────────────────────────────────────────────────────

    def record_anomaly(self, group_key: str, tat_value: float, z_score: float):
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO anomalies (detected_at, group_key, tat_value, z_score)
                   VALUES (?, ?, ?, ?)""",
                (datetime.now().isoformat(), group_key, tat_value, z_score)
            )

    def get_active_anomalies(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM anomalies WHERE resolved=0 ORDER BY detected_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]
