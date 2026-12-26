"""对象存储（Stage 4）：上传文件本体存 RustFS（S3 兼容），可切换回本地 data/ 目录。

环境变量：
  THINKRAG_FILE_STORAGE = rustfs（默认）| local
  RUSTFS_ENDPOINT / RUSTFS_ACCESS_KEY / RUSTFS_SECRET_KEY / RUSTFS_BUCKET / RUSTFS_REGION
"""
from __future__ import annotations

import os
import uuid
from functools import lru_cache

from config import (
    DATA_DIR,
    FILE_STORAGE,
    RUSTFS_ACCESS_KEY,
    RUSTFS_BUCKET,
    RUSTFS_ENDPOINT,
    RUSTFS_REGION,
    RUSTFS_SECRET_KEY,
)
from server.stores import sqlite_store
from server.utils.file import sanitize_filename

try:
    import boto3
    from botocore.config import Config
except ImportError:  # pragma: no cover
    boto3 = None
    Config = None


@lru_cache(maxsize=1)
def _client():
    if boto3 is None:
        return None
    return boto3.client(
        "s3",
        endpoint_url=RUSTFS_ENDPOINT,
        aws_access_key_id=RUSTFS_ACCESS_KEY,
        aws_secret_access_key=RUSTFS_SECRET_KEY,
        region_name=RUSTFS_REGION,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=3,
            read_timeout=15,
            retries={"max_attempts": 1},
        ),
    )


def rustfs_status() -> tuple[bool, str]:
    """(是否可用, 说明)。RustFS 可连接且 bucket 存在才算可用。"""
    if FILE_STORAGE != "rustfs":
        return False, "FILE_STORAGE=local（本地 data/ 目录模式）"
    client = _client()
    if client is None:
        return False, "boto3 未安装"
    try:
        client.head_bucket(Bucket=RUSTFS_BUCKET)
        return True, f"{RUSTFS_ENDPOINT} / bucket {RUSTFS_BUCKET}"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:160]}"


def backend_name() -> str:
    if FILE_STORAGE == "rustfs":
        ok, _ = rustfs_status()
        return "RustFS" if ok else "RustFS（不可用）"
    return "本地目录"


def save_upload(uploaded_file, owner: str | None = None) -> dict:
    """保存上传文件本体，并在 SQLite documents 表登记一条记录。

    返回 {name, type, size, object_key, doc_id}
    """
    safe = sanitize_filename(uploaded_file.name)
    data = bytes(uploaded_file.getbuffer())
    if FILE_STORAGE == "rustfs":
        ok, info = rustfs_status()
        if not ok:
            raise RuntimeError(f"RustFS 不可用：{info}")
        object_key = f"{uuid.uuid4().hex}_{safe}"
        _client().put_object(Bucket=RUSTFS_BUCKET, Key=object_key, Body=data)
    else:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(os.path.join(DATA_DIR, safe), "wb") as fh:
            fh.write(data)
        object_key = safe
    doc_id = sqlite_store.doc_add(
        safe, getattr(uploaded_file, "type", ""), len(data), object_key,
        "uploaded", owner=owner,
    )
    return {"name": safe, "type": getattr(uploaded_file, "type", ""), "size": len(data),
            "object_key": object_key, "doc_id": doc_id}


def get_object_bytes(object_key: str) -> bytes:
    if FILE_STORAGE == "rustfs":
        ok, info = rustfs_status()
        if not ok:
            raise RuntimeError(f"RustFS 不可用：{info}")
        return _client().get_object(Bucket=RUSTFS_BUCKET, Key=object_key)["Body"].read()
    with open(os.path.join(DATA_DIR, object_key), "rb") as fh:
        return fh.read()


def delete_object(object_key: str) -> None:
    if FILE_STORAGE == "rustfs":
        ok, _ = rustfs_status()
        if ok:
            _client().delete_object(Bucket=RUSTFS_BUCKET, Key=object_key)
    else:
        path = os.path.join(DATA_DIR, object_key)
        if os.path.exists(path):
            os.remove(path)
    sqlite_store.doc_delete(object_key)


def find_object_key(filename: str, owner: str | None = None) -> str | None:
    """按文件名找最近的 object_key（用于旧 uploaded_files 只带 name 的情况）。"""
    for row in sqlite_store.doc_list(owner=owner):
        if row["filename"] == filename:
            return row["object_key"]
    return None
