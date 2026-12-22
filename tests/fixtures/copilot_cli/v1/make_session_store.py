"""Create a small synthetic Copilot CLI SQLite session store for tests."""

import sqlite3
from pathlib import Path


def create_session_store(path: Path, session_id: str = "session-basic") -> None:
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE sessions (
                id TEXT PRIMARY KEY,
                cwd TEXT,
                repository TEXT,
                branch TEXT,
                summary TEXT
            );
            CREATE TABLE turns (
                session_id TEXT,
                timestamp TEXT,
                content TEXT
            );
            """
        )
        connection.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
            (session_id, r"C:\workspace\sqlite-project", "demo/repo", "main", "Synthetic session"),
        )
        connection.execute(
            "INSERT INTO turns VALUES (?, ?, ?)",
            (session_id, "2026-12-22T09:00:00Z", "SQLite fallback event"),
        )
