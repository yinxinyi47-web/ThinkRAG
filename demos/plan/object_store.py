"""对象存储访问：优先 RustFS（S3 兼容），不可用时回退本地目录。

配置（环境变量）：
  RUSTFS_ENDPOINT 默认 http://127.0.0.1:9000
  RUSTFS_ACCESS_KEY / RUSTFS_SECRET_KEY 默认 thinkrag / thinkrag-secret
  RUSTFS_BUCKET 默认 thinkrag-files
  RUSTFS_REGION 默认 us-east-1
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

try:
    import boto3
    from botocore.config import Config
except ImportError:  # boto3 未安装时自动降级为本地目录
    boto3 = None
    Config = None

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "plan_data"
LOCAL_DIR = DATA_DIR / "objects"

ENDPOINT = os.getenv("RUSTFS_ENDPOINT", "http://127.0.0.1:9000")
ACCESS_KEY = os.getenv("RUSTFS_ACCESS_KEY", "thinkrag")
SECRET_KEY = os.getenv("RUSTFS_SECRET_KEY", "thinkrag-secret")
BUCKET = os.getenv("RUSTFS_BUCKET", "thinkrag-files")
REGION = os.getenv("RUSTFS_REGION", "us-east-1")


@lru_cache(maxsize=1)
def _client():
    if boto3 is None:
        return None
    return boto3.client(
        "s3",
        endpoint_url=ENDPOINT,
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY,
        region_name=REGION,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=2,
            read_timeout=5,
            retries={"max_attempts": 1},
        ),
    )


def rustfs_status() -> tuple[bool, str]:
    """返回 (是否可用, 说明)。RustFS 可连接且 bucket 存在才算可用。"""
    client = _client()
    if client is None:
        return False, "boto3 未安装"
    try:
        client.head_bucket(Bucket=BUCKET)
        return True, f"{ENDPOINT} / bucket {BUCKET}"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def put_object(object_key: str, data: bytes) -> tuple[str, str]:
    """存对象；返回 (后端名, object_key)。RustFS 可用就进 RustFS，否则落本地目录。"""
    ok, _ = rustfs_status()
    if ok:
        _client().put_object(Bucket=BUCKET, Key=object_key, Body=data)
        return "RustFS", object_key
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    (LOCAL_DIR / object_key).write_bytes(data)
    return "本地目录", object_key


def get_object(object_key: str) -> bytes:
    ok, _ = rustfs_status()
    if ok:
        return _client().get_object(Bucket=BUCKET, Key=object_key)["Body"].read()
    return (LOCAL_DIR / object_key).read_bytes()


def delete_object(object_key: str) -> None:
    ok, _ = rustfs_status()
    if ok:
        _client().delete_object(Bucket=BUCKET, Key=object_key)
    else:
        try:
            (LOCAL_DIR / object_key).unlink()
        except FileNotFoundError:
            pass


def list_objects() -> list[str]:
    ok, _ = rustfs_status()
    if ok:
        resp = _client().list_objects_v2(Bucket=BUCKET)
        return [o["Key"] for o in resp.get("Contents", [])]
    if LOCAL_DIR.exists():
        return [p.name for p in LOCAL_DIR.iterdir() if p.is_file()]
    return []
