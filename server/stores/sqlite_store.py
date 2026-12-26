"""本地 SQLite 数据库。

表：
  config         键 -> JSON 值（替代 storage/config_store.json）
  chat_messages  会话消息（替代内存 SimpleChatStore）
  documents      上传文件清单（文件名、类型、大小、object_key、状态、owner）
  users          多用户账号（用户名、加盐密码哈希）

数据库文件默认 storage/thinkrag.db，可用环境变量 SQLITE_PATH 覆盖。
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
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
                    owner TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    salt TEXT NOT NULL,
                    pwd_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
            _INITIALIZED = True
            _ensure_columns(conn)
            _migrate_legacy_config(conn)
        finally:
            conn.close()


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """对旧库补列（documents.owner）。"""
    try:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(documents)")]
        if "owner" not in cols:
            conn.execute("ALTER TABLE documents ADD COLUMN owner TEXT")
            conn.commit()
            print("Added documents.owner column")
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] ensure columns skipped: {exc}")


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
            object_key: str | None, status: str = "uploaded", owner: str | None = None) -> int:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO documents(filename, file_type, size, object_key, status, owner, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (filename, file_type, size, object_key, status, owner, _now()),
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


def doc_list(owner: str | None = None) -> list[sqlite3.Row]:
    init_db()
    conn = get_conn()
    try:
        if owner is None:
            return conn.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()
        return conn.execute("SELECT * FROM documents WHERE owner=? ORDER BY id DESC", (owner,)).fetchall()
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


# ---------------- users ----------------
def user_add(username: str, password: str) -> tuple[bool, str]:
    """注册用户；返回 (是否成功, ok/exists/empty)。"""
    username = (username or "").strip()
    if not username or not password:
        return False, "empty"
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if row:
            return False, "exists"
        salt = secrets.token_hex(16)
        pwd_hash = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000
        ).hex()
        conn.execute(
            "INSERT INTO users(username, salt, pwd_hash, created_at) VALUES (?,?,?,?)",
            (username, salt, pwd_hash, _now()),
        )
        conn.commit()
        return True, "ok"
    finally:
        conn.close()


def user_verify(username: str, password: str) -> bool:
    username = (username or "").strip()
    if not username or not password:
        return False
    init_db()
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT salt, pwd_hash FROM users WHERE username=?", (username,)
        ).fetchone()
        if not row:
            return False
        pwd_hash = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), row["salt"].encode("utf-8"), 120000
        ).hex()
        return secrets.compare_digest(pwd_hash, row["pwd_hash"])
    finally:
        conn.close()


def user_exists(username: str) -> bool:
    init_db()
    conn = get_conn()
    try:
        return bool(conn.execute("SELECT 1 FROM users WHERE username=?", ((username or "").strip(),)).fetchone())
    finally:
        conn.close()


def user_list() -> list[str]:
    init_db()
    conn = get_conn()
    try:
        return [r["username"] for r in conn.execute("SELECT username FROM users ORDER BY id")]
    finally:
        conn.close()
