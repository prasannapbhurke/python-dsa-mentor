"""Dual SQLite (local/dev) and PostgreSQL (Supabase/Neon/Vercel) database adapter."""

import os
from pathlib import Path
import sqlite3
import ssl
from typing import Any, Dict, Optional
from urllib.parse import urlparse


class SaaSDatabase:
    """Unified DB wrapper supporting local SQLite and cloud PostgreSQL via DATABASE_URL."""

    def __init__(self, db_path: Optional[Path] = None, database_url: Optional[str] = None) -> None:
        url = (
            database_url
            or os.getenv("DATABASE_URL", "")
            or os.getenv("POSTGRES_URL", "")
        ).strip()
        self.is_postgres = url.startswith(("postgres://", "postgresql://"))
        self.db_url = url
        if db_path is None:
            if os.getenv("VERCEL"):
                db_path = Path("/tmp/web_saas.db")
            else:
                db_path = Path(__file__).resolve().parent.parent / "data" / "web_saas.db"
        self.db_path = db_path
        self.db_error: str = ""
        try:
            self.init_schema()
        except Exception as exc:
            # Fall back to local/tmp SQLite so the app never 500s on cold start if Postgres is unreachable
            self.db_error = str(exc)
            self.is_postgres = False
            self.init_schema()

    def _connect(self) -> Any:
        if self.is_postgres:
            import pg8000.dbapi

            p = urlparse(self.db_url)
            ssl_ctx = ssl.create_default_context()
            if "sslmode=disable" in self.db_url:
                ssl_ctx = None
            return pg8000.dbapi.connect(
                user=p.username or "postgres",
                password=p.password or "",
                host=p.hostname or "localhost",
                port=p.port or 5432,
                database=(p.path or "/postgres").lstrip("/"),
                ssl_context=ssl_ctx,
            )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.db_path)

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def init_schema(self) -> None:
        conn = self._connect()
        try:
            cur = conn.cursor()
            if self.is_postgres:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        email TEXT UNIQUE NOT NULL,
                        salt TEXT NOT NULL,
                        pw_hash TEXT NOT NULL,
                        is_pro INTEGER NOT NULL DEFAULT 0,
                        is_approved INTEGER NOT NULL DEFAULT 0,
                        completed_json TEXT NOT NULL DEFAULT '[]',
                        saved_code_json TEXT NOT NULL DEFAULT '{}',
                        activity_json TEXT NOT NULL DEFAULT '{}',
                        daily_goal INTEGER NOT NULL DEFAULT 3,
                        github_repo TEXT NOT NULL DEFAULT '',
                        github_token TEXT NOT NULL DEFAULT ''
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        token TEXT PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id)
                    )
                    """
                )
            else:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        email TEXT UNIQUE NOT NULL,
                        salt TEXT NOT NULL,
                        pw_hash TEXT NOT NULL,
                        is_pro INTEGER NOT NULL DEFAULT 0,
                        is_approved INTEGER NOT NULL DEFAULT 0,
                        completed_json TEXT NOT NULL DEFAULT '[]',
                        saved_code_json TEXT NOT NULL DEFAULT '{}',
                        activity_json TEXT NOT NULL DEFAULT '{}',
                        daily_goal INTEGER NOT NULL DEFAULT 3,
                        github_repo TEXT NOT NULL DEFAULT '',
                        github_token TEXT NOT NULL DEFAULT ''
                    )
                    """
                )
                cols = {row[1] for row in cur.execute("PRAGMA table_info(users)").fetchall()}
                if "activity_json" not in cols:
                    cur.execute("ALTER TABLE users ADD COLUMN activity_json TEXT NOT NULL DEFAULT '{}'")
                if "daily_goal" not in cols:
                    cur.execute("ALTER TABLE users ADD COLUMN daily_goal INTEGER NOT NULL DEFAULT 3")
                if "github_repo" not in cols:
                    cur.execute("ALTER TABLE users ADD COLUMN github_repo TEXT NOT NULL DEFAULT ''")
                if "github_token" not in cols:
                    cur.execute("ALTER TABLE users ADD COLUMN github_token TEXT NOT NULL DEFAULT ''")
                if "is_approved" not in cols:
                    cur.execute("ALTER TABLE users ADD COLUMN is_approved INTEGER NOT NULL DEFAULT 0")
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        token TEXT PRIMARY KEY,
                        user_id INTEGER NOT NULL,
                        FOREIGN KEY(user_id) REFERENCES users(id)
                    )
                    """
                )
            conn.commit()
        finally:
            conn.close()

    def fetchone(self, query: str, params: tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self._sql(query), params)
            row = cur.fetchone()
            if row is None:
                return None
            cols = [desc[0] for desc in cur.description]
            return dict(zip(cols, row))
        finally:
            conn.close()

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self._sql(query), params)
            conn.commit()
        finally:
            conn.close()

    def create_user_and_session(self, email: str, salt: str, pw_hash: str, token: str) -> Optional[int]:
        """Insert a new user and session; return user_id or None on duplicate email."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            if self.is_postgres:
                try:
                    cur.execute(
                        "INSERT INTO users (email, salt, pw_hash) VALUES (%s, %s, %s) RETURNING id",
                        (email, salt, pw_hash),
                    )
                    uid = cur.fetchone()[0]
                except Exception as exc:
                    if "unique" in str(exc).lower() or "duplicate" in str(exc).lower():
                        conn.rollback()
                        return None
                    raise
            else:
                try:
                    cur.execute(
                        "INSERT INTO users (email, salt, pw_hash) VALUES (?, ?, ?)",
                        (email, salt, pw_hash),
                    )
                    uid = cur.lastrowid
                except sqlite3.IntegrityError:
                    return None
            cur.execute(self._sql("INSERT INTO sessions (token, user_id) VALUES (?, ?)"), (token, uid))
            conn.commit()
            return uid
        finally:
            conn.close()
