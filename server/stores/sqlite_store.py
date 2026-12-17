"""Stage 4 存储改造：本地 SQLite 数据库。

三张表：
  config         键 -> JSON 值（替代 storage/config_store.json）
  chat_messages  会话消息（替代内存 SimpleChatStore）
  documents      上传文件清单（文件名、类型、大小、object_key、状态）

数据库文件默认 storage/thinkrag.db，可用环境变量 SQLITE_PATH 覆盖。
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime

from config import SQLITE_PATH

_LOCK = threading.Lock()
_INITIALIZED = False


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def get_conn() -> sqlite3.Connection:
    dirname = os.path.dirname(SQLITE_PATH)
    if dirname:
        os.makedirs(dirname, exist_ok=True)
    conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    global _INITIALIZED
    with _LOCK:
        if _INITIALIZED:
            return
        conn = get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS config (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_chat_messages_session
                    ON chat_messages(session_id);
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    file_type TEXT,
                    size INTEGER,
                    object_key TEXT,
                    status TEXT NOT NULL DEFAULT 'uploaded',
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
            _INITIALIZED = True
            _migrate_legacy_config(conn)
        finally:
            conn.close()


def _migrate_legacy_config(conn: sqlite3.Connection) -> None:
    """把旧版 storage/config_store.json 里的配置一次性导入 SQLite。"""
    legacy = os.path.join(os.path.dirname(SQLITE_PATH) or ".", "config_store.json")
    if not os.path.exists(legacy):
        return
    try:
        has_rows = conn.execute("SELECT COUNT(*) AS n FROM config").fetchone()["n"]
        if has_rows:
            return
        data = json.load(open(legacy, encoding="utf-8")).get("data", {})
        for key, value in data.items():
            conn.execute(
                "INSERT OR IGNORE INTO config(key, value, updated_at) VALUES (?,?,?)",
                (key, json.dumps(value, ensure_ascii=False), _now()),
            )
        conn.commit()
        print(f"Migrated {len(data)} config entries from {legacy} to SQLite")
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] legacy config migration skipped: {exc}")


# ---------------- config ----------------
def config_get(key: str):
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
    finally:
        conn.close()
    return json.loads(row["value"]) if row else None


def config_put(key: str, val) -> None:
    init_db()
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO config(key, value, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, json.dumps(val, ensure_ascii=False), _now()),
        )
        conn.commit()
    finally:
        conn.close()


def config_delete(key: str) -> bool:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM config WHERE key=?", (key,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ---------------- chat ----------------
def chat_get(session_id: str) -> list[sqlite3.Row]:
    init_db()
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT role, content FROM chat_messages WHERE session_id=? ORDER BY id",
            (session_id,),
        ).fetchall()
    finally:
        conn.close()


def chat_add(session_id: str, role: str, content: str) -> None:
    init_db()
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO chat_messages(session_id, role, content, created_at) VALUES (?,?,?,?)",
            (session_id, role, content, _now()),
        )
        conn.commit()
    finally:
        conn.close()


def chat_set(session_id: str, messages: list[tuple[str, str]]) -> None:
    init_db()
    conn = get_conn()
    try:
        conn.execute("DELETE FROM chat_messages WHERE session_id=?", (session_id,))
        conn.executemany(
            "INSERT INTO chat_messages(session_id, role, content, created_at) VALUES (?,?,?,?)",
            [(session_id, role, content, _now()) for role, content in messages],
        )
        conn.commit()
    finally:
        conn.close()


def chat_delete(session_id: str) -> list[sqlite3.Row]:
    rows = chat_get(session_id)
    init_db()
    conn = get_conn()
    try:
        conn.execute("DELETE FROM chat_messages WHERE session_id=?", (session_id,))
        conn.commit()
    finally:
        conn.close()
    return rows


def chat_keys() -> list[str]:
    init_db()
    conn = get_conn()
    try:
        return [r["session_id"] for r in conn.execute(
            "SELECT DISTINCT session_id FROM chat_messages")]
    finally:
        conn.close()


# ---------------- documents ----------------
def doc_add(filename: str, file_type: str | None, size: int | None,
            object_key: str | None, status: str = "uploaded") -> int:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO documents(filename, file_type, size, object_key, status, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (filename, file_type, size, object_key, status, _now()),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def doc_update_status(object_key: str, status: str) -> None:
    init_db()
    conn = get_conn()
    try:
        conn.execute("UPDATE documents SET status=? WHERE object_key=?", (status, object_key))
        conn.commit()
    finally:
        conn.close()


def doc_list() -> list[sqlite3.Row]:
    init_db()
    conn = get_conn()
    try:
        return conn.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()
    finally:
        conn.close()


def doc_delete(object_key: str) -> None:
    init_db()
    conn = get_conn()
    try:
        conn.execute("DELETE FROM documents WHERE object_key=?", (object_key,))
        conn.commit()
    finally:
        conn.close()
