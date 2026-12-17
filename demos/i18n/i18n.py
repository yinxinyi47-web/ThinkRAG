"""界面多语言演示（独立于 ThinkRAG，只依赖 streamlit）

用法：
    from i18n import t, set_language, get_language, available_languages
    st.title(t("app.title"))

正式接入时：把 LOCALE_DIR 改为仓库根目录 locales/，
状态从 session_state.ui_language 读写 CONFIG_STORE（见《多语言方案.md》）。
"""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

LOCALE_DIR = Path(__file__).resolve().parent / "locales"
DEFAULT_LANGUAGE = "zh-CN"


def available_languages() -> list[str]:
    return sorted(p.stem for p in LOCALE_DIR.glob("*.json"))


def get_language() -> str:
    lang = st.session_state.get("ui_language", DEFAULT_LANGUAGE)
    return lang if lang in available_languages() else DEFAULT_LANGUAGE


def set_language(lang: str) -> None:
    if lang in available_languages():
        st.session_state["ui_language"] = lang


@st.cache_data(show_spinner=False)
def _load_locale(lang: str) -> dict:
    return json.loads((LOCALE_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def t(key: str, **kwargs) -> str:
    """按 ui_language 取文案；找不到 key 时原样返回 key，方便发现漏翻译。"""
    data = _load_locale(get_language())
    for part in key.split("."):
        if isinstance(data, dict):
            data = data.get(part, {})
        else:
            return key
    text = data if isinstance(data, str) else key
    try:
        return text.format(**kwargs)
    except Exception:  # noqa: BLE001
        return text
