# Config Store（Stage 4：由 storage/config_store.json 迁移到 SQLite）
# 对外接口保持不变：CONFIG_STORE.get(key=...) / put(key=..., val=...) / delete(key)
from server.stores import sqlite_store


class SQLiteConfigStore:
    """把配置存到 SQLite 的 config 表；旧 storage/config_store.json 会自动导入一次。"""

    def get(self, key: str):
        return sqlite_store.config_get(key)

    def put(self, key: str, val: dict) -> None:
        sqlite_store.config_put(key, val)

    def delete(self, key: str) -> bool:
        return sqlite_store.config_delete(key)


CONFIG_STORE = SQLiteConfigStore()
