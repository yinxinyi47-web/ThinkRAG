import os
import pandas as pd
import streamlit as st
from config import (
    THINKRAG_ENV, SQLITE_PATH, FILE_STORAGE, RUSTFS_ENDPOINT, RUSTFS_BUCKET, DATA_DIR, STORAGE_DIR,
)
from frontend.i18n import t
from server.stores import object_store


st.header(t("nav.storage"))
st.caption("All your data is stored in local file system or the database you configured.",
    help="You may change the storage settings in the config.py file.",
)

ok_rustfs, rustfs_info = object_store.rustfs_status()
sqlite_exists = os.path.exists(SQLITE_PATH)

st.subheader("存储后端状态 / Storage backends")
st.dataframe(
    pd.DataFrame([
        {
            "层": "原始文件 / Raw files",
            "配置": f"{FILE_STORAGE} · {RUSTFS_ENDPOINT} / {RUSTFS_BUCKET}" if FILE_STORAGE == "rustfs"
                    else f"local · {DATA_DIR}/",
            "状态": ("✅ " + rustfs_info) if ok_rustfs else ("⚠️ " + rustfs_info),
        },
        {
            "层": "结构化数据 / Structured data (SQLite)",
            "配置": SQLITE_PATH,
            "状态": "✅ 已创建" if sqlite_exists else "（启动后自动创建）",
        },
        {
            "层": "向量索引 / Vector index",
            "配置": f"{STORAGE_DIR}/users/<user>/ (each user has an isolated SimpleVectorStore/index)",
            "状态": "✅",
        },
    ]),
    hide_index=True,
)

st.divider()
st.info("You are running ThinkRAG in " + THINKRAG_ENV + " mode.")
st.dataframe(data={
    "Storage Type": ["Vector Store", "Doc Store", "Index Store", "Chat Store", "Config Store", "User Store"],
    "Development / Stage 4": ["Simple Vector Store", "Simple Document Store", "Simple Index Store",
                              "SQLite (chat_messages, key = user:<name>)", "SQLite (config)",
                              "SQLite (users; documents.owner)"],
}, hide_index=True)
if not ok_rustfs:
    st.warning("RustFS 不可用：请先启动 RustFS（E:\\rustfs\\start_rustfs.ps1），"
               "或设置环境变量 THINKRAG_FILE_STORAGE=local 切回本地 data/ 目录。")
st.caption("`Development Mode` uses local storage. 文件本体存 RustFS，配置/会话/文档清单/用户存 SQLite "
           "(storage/thinkrag.db)；每个用户的知识库索引独立存放在 storage/users/<user>/。")
