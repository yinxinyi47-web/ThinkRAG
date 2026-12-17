"""ThinkRAG 整改演示：FastAPI 后端（与 Vue 前端分离）

启动（在 demos/plan 目录）：
    ..\\..\\.venv\\Scripts\\python.exe -m uvicorn api_server:app --port 8600
打开：
    http://localhost:8600/        Vue 前端页面
    http://localhost:8600/docs    FastAPI 自动 API 文档

与 plan_demo.py 共用同一套 SQLite + 对象存储目录（plan_data/），
演示“前端只调 API、后端管数据”的分离架构。
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import sqlite3
import sys
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "plan_data"
OBJECT_DIR = DATA_DIR / "objects"
DB_PATH = DATA_DIR / "app.db"
I18N_DIR = BASE / "i18n"
WEB_DIR = BASE / "web"

sys.path.insert(0, str(BASE))
from core import read_upload, split_text  # noqa: E402
from object_store import get_object, put_object, rustfs_status  # noqa: E402

app = FastAPI(title="ThinkRAG 整改演示 API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

TOKENS: dict[str, str] = {}  # token -> username（演示用，正式用 JWT/会话）


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    OBJECT_DIR.mkdir(exist_ok=True)
    with db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                salt TEXT NOT NULL,
                pwd_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS files(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner TEXT NOT NULL,
                filename TEXT NOT NULL,
                object_key TEXT NOT NULL,
                size INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings(
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        defaults = {
            "llm_routing": [
                {"task": "简单问答", "models": ["deepseek-flash"], "note": "速度快、便宜"},
                {"task": "复杂推理/长文", "models": ["deepseek-v4-pro", "deepseek-flash"], "note": "主模型失败时回退"},
                {"task": "视觉/音视频", "models": ["qwen-vl（占位）"], "note": "DeepSeek 不支持时切换其它模型"},
            ],
            "language": "zh",
        }
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES (?,?)",
                      (k, json.dumps(v, ensure_ascii=False)))


def pwd_hash(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


def current_user(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    token = authorization.split(" ", 1)[1]
    user = TOKENS.get(token)
    if not user:
        raise HTTPException(status_code=401, detail="登录已失效")
    return user


class AuthBody(BaseModel):
    username: str
    password: str


class FileBody(BaseModel):
    filename: str
    content_b64: str


class ChunkBody(BaseModel):
    filename: str | None = None
    text: str | None = None
    chunk_size: int = 512
    chunk_overlap: int = 64


@app.post("/api/register")
def register(body: AuthBody):
    username = body.username.strip()
    if not username or len(body.password) < 4:
        raise HTTPException(400, "用户名不能为空，密码至少 4 位")
    salt = uuid.uuid4().hex
    try:
        with db() as c:
            c.execute("INSERT INTO users(username, salt, pwd_hash, created_at) VALUES (?,?,?,?)",
                      (username, salt, pwd_hash(body.password, salt),
                       datetime.now().isoformat(timespec="seconds")))
    except sqlite3.IntegrityError:
        raise HTTPException(400, "用户名已存在")
    return {"ok": True, "message": "注册成功"}


@app.post("/api/login")
def login(body: AuthBody):
    row = db().execute("SELECT salt, pwd_hash FROM users WHERE username=?",
                       (body.username.strip(),)).fetchone()
    if not row or pwd_hash(body.password, row["salt"]) != row["pwd_hash"]:
        raise HTTPException(401, "用户名或密码错误")
    token = secrets.token_urlsafe(24)
    TOKENS[token] = body.username.strip()
    return {"token": token, "username": body.username.strip()}


@app.get("/api/me")
def me(user: str = Depends(current_user)):
    return {"username": user}


@app.get("/api/files")
def list_files(user: str = Depends(current_user)):
    rows = db().execute("SELECT id, filename, object_key, size, sha256, created_at "
                        "FROM files WHERE owner=? ORDER BY id DESC", (user,)).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/files")
def upload_file(body: FileBody, user: str = Depends(current_user)):
    try:
        data = base64.b64decode(body.content_b64)
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "文件内容不是合法的 base64")
    safe = Path(body.filename).name.replace(" ", "_")
    key = f"{uuid.uuid4().hex}_{safe}"
    put_object(key, data)
    with db() as c:
        c.execute("INSERT INTO files(owner, filename, object_key, size, sha256, created_at) VALUES (?,?,?,?,?,?)",
                  (user, body.filename, key, len(data), hashlib.sha256(data).hexdigest(),
                   datetime.now().isoformat(timespec="seconds")))
    return {"ok": True, "object_key": key, "size": len(data)}


@app.post("/api/chunks")
def chunks(body: ChunkBody, user: str = Depends(current_user)):
    text = body.text or ""
    if body.filename:
        row = db().execute("SELECT object_key FROM files WHERE owner=? AND filename=? ORDER BY id DESC",
                           (user, body.filename)).fetchone()
        if not row:
            raise HTTPException(404, "找不到该用户的文件")
        text = read_upload(body.filename, get_object(row["object_key"]))
    parts = split_text(text, chunk_size=body.chunk_size, chunk_overlap=body.chunk_overlap)
    return {"count": len(parts), "chunks": parts}


@app.get("/api/i18n")
def i18n_list():
    return {"languages": sorted(p.stem for p in I18N_DIR.glob("*.json"))}


@app.get("/api/i18n/{lang}")
def i18n_get(lang: str):
    path = I18N_DIR / f"{lang}.json"
    if not path.exists():
        raise HTTPException(404, "没有这个语言包")
    return json.loads(path.read_text(encoding="utf-8"))


class SettingBody(BaseModel):
    key: str
    value: object


@app.get("/api/settings/{key}")
def settings_get(key: str):
    row = db().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "无此配置")
    return {"key": key, "value": json.loads(row["value"])}


@app.post("/api/settings")
def settings_set(body: SettingBody):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES (?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (body.key, json.dumps(body.value, ensure_ascii=False)))
    return {"ok": True}


@app.get("/api/storage/status")
def storage_status():
    ok, info = rustfs_status()
    return {"backend": "rustfs" if ok else "local", "ready": ok, "info": info}


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


init_db()
if (WEB_DIR / "vendor").exists():
    app.mount("/vendor", StaticFiles(directory=str(WEB_DIR / "vendor")), name="vendor")
