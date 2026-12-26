# Chat Store（Stage 4：由内存 SimpleChatStore / Redis 迁移到本地 SQLite）
from typing import List, Optional

from llama_index.core.llms import ChatMessage
from llama_index.core.storage.chat_store.base import BaseChatStore

from config import CHAT_STORE_KEY
from server.stores import sqlite_store


class SQLiteChatStore(BaseChatStore):
    """聊天记录持久化到 SQLite 的 chat_messages 表，重启后仍在。"""

    @classmethod
    def class_name(cls) -> str:
        return "SQLiteChatStore"

    def set_messages(self, key: str, messages: List[ChatMessage]) -> None:
        data = []
        for m in messages:
            role = m.role.value if hasattr(m.role, "value") else str(m.role)
            data.append((role, str(m.content)))
        sqlite_store.chat_set(key, data)

    def get_messages(self, key: str) -> List[ChatMessage]:
        rows = sqlite_store.chat_get(key)
        out = []
        for r in rows:
            try:
                out.append(ChatMessage(role=r["role"], content=r["content"]))
            except Exception:  # noqa: BLE001
                continue
        return out

    def add_message(self, key: str, message: ChatMessage) -> None:
        role = message.role.value if hasattr(message.role, "value") else str(message.role)
        sqlite_store.chat_add(key, role, str(message.content))

    def delete_messages(self, key: str) -> Optional[List[ChatMessage]]:
        rows = sqlite_store.chat_delete(key)
        if not rows:
            return None
        return [ChatMessage(role=r["role"], content=r["content"]) for r in rows]

    def delete_message(self, key: str, idx: int) -> Optional[ChatMessage]:
        msgs = self.get_messages(key)
        if idx < 0 or idx >= len(msgs):
            return None
        removed = msgs.pop(idx)
        self.set_messages(key, msgs)
        return removed

    def delete_last_message(self, key: str) -> Optional[ChatMessage]:
        msgs = self.get_messages(key)
        if not msgs:
            return None
        removed = msgs.pop()
        self.set_messages(key, msgs)
        return removed

    def get_keys(self) -> List[str]:
        return sqlite_store.chat_keys()


def get_chat_memory(session_key: str | None = None):
    """按会话键返回 ChatMemoryBuffer；多用户时用 user:<name> 隔离历史。"""
    from llama_index.core.memory import ChatMemoryBuffer
    return ChatMemoryBuffer.from_defaults(
        token_limit=3000,
        chat_store=SQLiteChatStore(),
        chat_store_key=session_key or CHAT_STORE_KEY,
    )


def create_chat_memory():
    return get_chat_memory()


CHAT_MEMORY = get_chat_memory()
