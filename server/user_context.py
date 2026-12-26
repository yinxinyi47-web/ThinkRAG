"""多用户知识库隔离：每个用户一个独立的索引存储目录。

每个用户的索引文件位于 storage/users/<safe_username>_<hash8>/
（docstore.json / index_store.json / vector_store.json），不同用户互不可见。
"""
from __future__ import annotations

import hashlib
import os
import re

from llama_index.core import StorageContext

from config import DEFAULT_INDEX_NAME, STORAGE_DIR
from server.index import IndexManager


def _safe_component(username: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_.-]", "_", username.strip())[:32] or "user"
    digest = hashlib.sha1(username.strip().encode("utf-8")).hexdigest()[:8]
    return f"{base}_{digest}"


def user_storage_dir(username: str) -> str:
    return os.path.join(STORAGE_DIR, "users", _safe_component(username))


def get_user_index_manager(username: str) -> IndexManager:
    """返回该用户专属的 IndexManager（独立 StorageContext 与持久化目录）。"""
    persist_dir = user_storage_dir(username)
    os.makedirs(persist_dir, exist_ok=True)
    if os.path.exists(os.path.join(persist_dir, "docstore.json")):
        ctx = StorageContext.from_defaults(persist_dir=persist_dir)
    else:
        ctx = StorageContext.from_defaults()
    return IndexManager(DEFAULT_INDEX_NAME, storage_context=ctx, persist_dir=persist_dir)
