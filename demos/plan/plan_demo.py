"""ThinkRAG 整改方案演示台（Streamlit）

演示 5 个整改方向：
  ① 混合存储：文件→对象存储目录，元数据/用户/配置→SQLite
  ② 多用户与权限：注册/登录 + 数据按 owner 隔离
  ③ 切片对比：原文 vs 切片结果并排展示
  ④ 多语言插件化：i18n/*.json，新增语言 = 新增文件
  ⑤ LLM 多模型路由：按任务类型选模型（配置存 SQLite settings）

运行（在 demos/plan 目录）：
    ..\\..\\.venv\\Scripts\\python.exe -m streamlit run plan_demo.py --server.port 8503
"""
from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "plan_data"
OBJECT_DIR = DATA_DIR / "objects"
DB_PATH = DATA_DIR / "app.db"
I18N_DIR = BASE / "i18n"

# 复用 BGE 演示里的读文件/抓网页/切分函数
sys.path.insert(0, str(BASE))
from core import fetch_url, read_upload, split_text  # noqa: E402
from object_store import list_objects, put_object, rustfs_status  # noqa: E402

st.set_page_config(page_title="ThinkRAG 整改方案演示", page_icon="🧩", layout="wide", initial_sidebar_state="expanded")


# ---------------- SQLite 层 ----------------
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


def get_setting(key: str, default=None):
    row = db().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_setting(key: str, value) -> None:
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES (?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, json.dumps(value, ensure_ascii=False)))


# ---------------- 用户 ----------------
def pwd_hash(password: str, salt: str) -> str:
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


def register_user(username: str, password: str) -> tuple[bool, str]:
    username = username.strip()
    if not username or not password:
        return False, "用户名和密码不能为空"
    if len(password) < 4:
        return False, "密码至少 4 位"
    salt = uuid.uuid4().hex
    try:
        with db() as c:
            c.execute("INSERT INTO users(username, salt, pwd_hash, created_at) VALUES (?,?,?,?)",
                      (username, salt, pwd_hash(password, salt), datetime.now().isoformat(timespec="seconds")))
        return True, "注册成功，请登录"
    except sqlite3.IntegrityError:
        return False, "用户名已存在"


def verify_user(username: str, password: str) -> bool:
    row = db().execute("SELECT salt, pwd_hash FROM users WHERE username=?", (username.strip(),)).fetchone()
    return bool(row) and pwd_hash(password, row["salt"]) == row["pwd_hash"]


# ---------------- 文件（混合存储） ----------------
def save_file(owner: str, filename: str, data: bytes) -> str:
    safe = Path(filename).name.replace(" ", "_")
    object_key = f"{uuid.uuid4().hex}_{safe}"
    backend, _ = put_object(object_key, data)
    with db() as c:
        c.execute("INSERT INTO files(owner, filename, object_key, size, sha256, created_at) "
                  "VALUES (?,?,?,?,?,?)",
                  (owner, filename, object_key, len(data),
                   hashlib.sha256(data).hexdigest(),
                   datetime.now().isoformat(timespec="seconds")))
    return object_key, backend


def my_files(owner: str) -> list[sqlite3.Row]:
    return db().execute("SELECT * FROM files WHERE owner=? ORDER BY id DESC", (owner,)).fetchall()


# ---------------- 多语言插件 ----------------
def available_langs() -> dict[str, dict]:
    langs = {}
    if I18N_DIR.exists():
        for p in sorted(I18N_DIR.glob("*.json")):
            try:
                langs[p.stem] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
    return langs


init_db()
langs = available_langs()
lang_code = get_setting("language", "zh")
if lang_code not in langs:
    lang_code = next(iter(langs), "zh")
T = langs.get(lang_code, {})


def t(key: str, default: str) -> str:
    return T.get("demo", {}).get(key, default)


# ---------------- 侧边栏：语言 + 登录 ----------------
with st.sidebar:
    st.title(t("sidebar_title", "🧩 整改方案演示台"))
    st.caption(t("subtitle", "混合存储 / 多用户 / 切片对比 / 多语言 / LLM 路由"))
    lang_choice = st.selectbox(t("language", "语言"), list(langs.keys()),
                               index=list(langs.keys()).index(lang_code) if langs else 0)
    if lang_choice != lang_code:
        set_setting("language", lang_choice)
        st.rerun()
    st.divider()

    if "user" not in st.session_state:
        st.session_state.user = None

    if st.session_state.user:
        st.success(f"{t('current_user', '当前用户')}：{st.session_state.user}")
        if st.button(t("logout", "退出登录")):
            st.session_state.user = None
            st.rerun()
    else:
        tab_login, tab_reg = st.tabs([t("login_tab", "登录"), t("register_tab", "注册")])
        with tab_login:
            u = st.text_input(t("username", "用户名"), key="login_u")
            p = st.text_input(t("password", "密码"), type="password", key="login_p")
            if st.button(t("login", "登录"), key="login_btn", use_container_width=True):
                if verify_user(u, p):
                    st.session_state.user = u.strip()
                    st.rerun()
                else:
                    st.error("用户名或密码错误")
        with tab_reg:
            nu = st.text_input(t("new_username", "新用户名"), key="reg_u")
            np1 = st.text_input(t("new_password", "设置密码"), type="password", key="reg_p")
            if st.button(t("register", "注册"), key="reg_btn", use_container_width=True):
                ok, msg = register_user(nu, np1)
                st.success(msg) if ok else st.error(msg)

st.title(t("title", "ThinkRAG 整改方案演示台"))
st.caption(t("main_caption", "每个标签页对应整改方案里的一条（或几条）设计；底部说明对应到正式系统的页面。"))

tabs = st.tabs([
    t("tab_storage", "① 混合存储"),
    t("tab_users", "② 多用户与权限"),
    t("tab_chunks", "③ 切片对比"),
    t("tab_i18n", "④ 多语言插件"),
    t("tab_routing", "⑤ LLM 路由"),
    t("tab_separation", "⑥ 前后端分离"),
])

# ---------------- ① 混合存储 ----------------
with tabs[0]:
    st.subheader("① 混合存储：不同类型的资料放不同的“仓库”")
    st.markdown(
        """
| 数据类型 | 例子 | 存在哪 | 为什么 |
|---|---|---|---|
| 用户、权限 | 用户名、密码哈希 | **SQLite**（`plan_data/app.db` 的 `users` 表） | 结构化、需要事务和唯一约束 |
| 文件元数据 | 文件名、大小、sha256、归属用户 | **SQLite**（`files` 表） | 可查询、可和用户关联 |
| 配置文件 | 语言、LLM 路由 | **SQLite**（`settings` 表，键值） | 独立存放，改配置不动代码 |
| 文件本体 | PDF / Word / txt | **对象存储**（演示程序已接入 **RustFS**，未启动时回退 `plan_data/objects/`） | 大文件、按对象存取、便于多实例共享 |
| 向量/切片 | 切片、embeddings | 正式方案：**Chroma**（保留）+ SQLite 元数据 | 向量检索有性能优势，不是所有数据都塞进 SQLite |
"""
    )
    if not st.session_state.user:
        st.info("请先在左侧登录，再上传文件体验（上传需要归属到某个用户）。")
    else:
        ok, info = rustfs_status()
        if ok:
            st.success(f"对象存储后端：**RustFS**（{info}）。上传的文件会进入 RustFS，可在 http://127.0.0.1:9001 控制台查看。")
        else:
            st.info(f"对象存储后端：本地目录（RustFS 未连接：{info}）。启动 RustFS 后会自动切换到 RustFS。")
        up = st.file_uploader("上传一个文件（对象存储 + 元数据写入 SQLite）",
                              type=["txt", "md", "pdf"], key="storage_upload")
        if up is not None and st.button("保存到混合存储", type="primary"):
            key, backend = save_file(st.session_state.user, up.name, up.getvalue())
            st.success(f"已保存到 {backend}：对象键 `{key}`，元数据已写入 SQLite")
        rows = my_files(st.session_state.user)
        if rows:
            st.markdown("**SQLite 里的 files 表（当前用户）**")
            st.dataframe(pd.DataFrame([dict(r) for r in rows]), hide_index=True, use_container_width=True)
        backend_name = "RustFS" if ok else "本地目录"
        st.caption(f"对象存储当前对象数：{len(list_objects())} 个（后端：{backend_name}）")
        with st.expander("对应正式系统"):
            st.markdown("**RustFS** 是 S3 兼容的对象存储（本机 `127.0.0.1:9000`，bucket `thinkrag-files`）；"
                        "未启动 RustFS 时演示会回退到 `plan_data/objects/` 本地目录，启动后自动切换。"
                        "SQLite 换成服务端数据库；同时保留 Chroma 做向量检索。")

# ---------------- ② 多用户与权限 ----------------
with tabs[1]:
    st.subheader("② 多用户注册/登录 + 数据隔离")
    st.markdown(
        """
- `users` 表存用户；密码**加盐哈希**（不存明文）
- `files` 表有 `owner` 字段，所有查询都带 `WHERE owner = 当前用户`
- 用户 A 登录后只能看到自己的文件；B 看不到 A 的文件（即使知道文件名）
"""
    )
    if not st.session_state.user:
        st.info("请先在左侧注册并登录，然后上传一个文件；退出登录换另一个账号，就能看到“看不到别人的文件”。")
    else:
        rows = my_files(st.session_state.user)
        st.success(f"已登录：{st.session_state.user}，可见文件 {len(rows)} 个")
        users = db().execute("SELECT username, created_at FROM users").fetchall()
        st.markdown("**所有用户（演示用）：**")
        st.dataframe(pd.DataFrame([dict(u) for u in users]), hide_index=True)
        st.markdown("**文件归属统计（证明数据按 owner 隔离）：**")
        stat = db().execute("SELECT owner, COUNT(*) AS n FROM files GROUP BY owner").fetchall()
        st.dataframe(pd.DataFrame([dict(s) for s in stat]), hide_index=True)

# ---------------- ③ 切片对比 ----------------
with tabs[2]:
    st.subheader("③ 原文 vs 切片结果 并排对比")
    fs = st.slider("切片文字字号（px）", 14, 30, 18, key="c_font")
    st.markdown(
        f"<style>div[data-testid='stExpander'] p, div[data-testid='stExpander'] li "
        f"{{font-size:{fs}px !important; line-height:1.75 !important;}} "
        f"textarea {{font-size:{fs}px !important;}}</style>",
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        chunk_size = st.number_input("chunk_size（token）", 64, 2048, 512, 32, key="c_size")
    with c2:
        overlap = st.number_input("chunk_overlap（token）", 0, 256, 64, 8, key="c_overlap")
    src_mode = st.radio("来源", ["示例文本", "上传文件"], horizontal=True, key="c_src")
    text = ""
    if src_mode == "示例文本":
        sample = BASE.parent / "sample.txt"
        text = sample.read_text(encoding="utf-8") if sample.exists() else ""
    else:
        f = st.file_uploader("上传 txt / md / pdf", type=["txt", "md", "pdf"], key="c_file")
        if f is not None:
            text = read_upload(f.name, f.getvalue())
    # 大文件保护：切片演示只用前 3 万字，避免几万块把页面卡死（上传/入库不受限）
    MAX_CHARS = 30000
    orig_len = len(text)
    if orig_len > MAX_CHARS:
        st.warning(f"文本较大（{orig_len:,} 字符）：切片演示只取前 {MAX_CHARS:,} 字符预览，避免页面卡顿；文件上传/入库不受此限制。")
        text = text[:MAX_CHARS]
    if text and st.button("切分并对比", type="primary"):
        chunks = split_text(text, chunk_size=int(chunk_size), chunk_overlap=int(overlap))
        left, right = st.columns(2)
        with left:
            note = f"（文件共 {orig_len:,} 字，这里显示前 {len(text):,} 字）" if orig_len > len(text) else ""
            st.markdown(f"**原文** {note}")
            st.text_area("原文内容", value=text, height=420, disabled=True, label_visibility="collapsed",
                         key="orig_view")
        with right:
            st.markdown(f"**切片结果**（{len(chunks)} 块）")
            box = st.container(height=420)
            with box:
                for i, ch in enumerate(chunks[:50]):
                    with st.expander(f"块 {i+1} · {len(ch)} 字"):
                        st.write(ch)
                if len(chunks) > 50:
                    st.caption(f"共 {len(chunks)} 块，仅显示前 50 块")

# ---------------- ④ 多语言 ----------------
with tabs[3]:
    st.subheader("④ 多语言：插件化，新增语言只需加一个 JSON")
    st.markdown(
        f"""
当前语言：`{lang_code}`；可用语言插件：{', '.join(f'`{k}`' for k in langs)}

目录 `demos/plan/i18n/` 下每个 `语言代码.json` 就是一个语言包；界面文字全部用 key 引用，例如 `demo.title`、`demo.upload`。
新增一种语言：复制一份 JSON 翻译后放进 `i18n/`，**不需要改业务代码**。
"""
    )
    lang_keys = list(langs.keys())
    picked = st.selectbox(t("switch_lang", "切换语言（选完立即生效）"), lang_keys,
                          index=lang_keys.index(lang_code), key="i18n_lang")
    if picked != lang_code:
        set_setting("language", picked)
        st.rerun()
    st.markdown("**当前语言包内容（`i18n/*.json` 的 `demo` 段）**")
    keys = sorted({k for d in langs.values() for k in d.get("demo", {})})
    rows = [
        {"key": k, **{l: (langs[l].get("demo", {}) or {}).get(k, "") for l in lang_keys}}
        for k in keys
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.info("登录请用左侧边栏的「登录 / 注册」标签页。")
    st.caption(t("body_note", "正文讲解目前为中文；界面标题、侧边栏、页签、按钮等会随语言切换。完整的多语言界面演示见 8504。"))

# ---------------- ⑤ LLM 路由 ----------------
with tabs[4]:
    st.subheader("⑤ LLM 多模型配置与路由（配置存 SQLite）")
    routing = get_setting("llm_routing", [])
    st.dataframe(pd.DataFrame(routing), hide_index=True, use_container_width=True)
    task = st.selectbox("按任务类型解析要用的模型", [r["task"] for r in routing], key="route_task")
    chosen = next(r for r in routing if r["task"] == task)
    st.success(f"任务「{task}」→ 依次尝试：{' → '.join(chosen['models'])}（{chosen['note']}）")
    with st.expander("编辑路由配置（写入 SQLite settings 表）"):
        raw = st.text_area("llm_routing JSON", value=json.dumps(routing, ensure_ascii=False, indent=2), height=220,
                           key="route_json")
        if st.button("保存路由配置"):
            try:
                set_setting("llm_routing", json.loads(raw))
                st.success("已保存到 SQLite，返回上方可看到变化")
            except Exception as e:  # noqa: BLE001
                st.error(f"JSON 格式错误：{e}")
    st.caption("示例：简单问答用 deepseek-flash；复杂推理用 deepseek-v4-pro，失败回退 flash；视觉/音视频类 DeepSeek 不支持，路由到其它模型。")

# ---------------- ⑥ 前后端分离 ----------------
with tabs[5]:
    st.subheader("⑥ 前端 / 后端彻底分离（最小可运行示例）")
    st.markdown(
        """
演示目录里还有：
- `api_server.py`：**FastAPI 后端**，提供 `/api/register`、`/api/login`、`/api/files`、`/api/chunks`、`/api/i18n/{lang}`、`/api/llm-routing`
- `web/index.html`：**Vue 3 前端**（浏览器直接加载，调用上面的 API）

启动后端：
```powershell
cd E:\\course_lab\\src\\ThinkRAG\\demo\\plan
..\\..\\.venv\\Scripts\\python.exe -m uvicorn api_server:app --port 8600
```
浏览器打开 **http://localhost:8600/** 即可看到 Vue 页面（登录 → 上传 → 文件列表 → 切片预览 → 语言切换 → 路由配置），
**http://localhost:8600/docs** 是 FastAPI 自动生成的 API 文档。

正式方案：Vue 项目独立构建部署，Python 只暴露 REST API，两端通过 HTTP/JSON 解耦。
"""
    )
