"""界面多语言：locales/*.json + t(key)；语言偏好存 SQLite config（ui_language）。"""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

LOCALE_DIR = Path(__file__).resolve().parent.parent / "locales"
DEFAULT_LANGUAGE = "zh-CN"


def available_languages() -> list[str]:
    langs = sorted(p.stem for p in LOCALE_DIR.glob("*.json"))
    return langs or [DEFAULT_LANGUAGE]


def get_language() -> str:
    lang = st.session_state.get("ui_language")
    if not lang:
        try:
            from server.stores.config_store import CONFIG_STORE
            stored = CONFIG_STORE.get(key="ui_language")
            if isinstance(stored, dict):
                lang = stored.get("ui_language")
        except Exception:  # noqa: BLE001
            lang = None
        if lang not in available_languages():
            lang = DEFAULT_LANGUAGE
        st.session_state["ui_language"] = lang
    return lang


def set_language(lang: str) -> None:
    if lang in available_languages():
        st.session_state["ui_language"] = lang
        try:
            from server.stores.config_store import CONFIG_STORE
            CONFIG_STORE.put(key="ui_language", val={"ui_language": lang})
        except Exception:  # noqa: BLE001
            pass


@st.cache_data(show_spinner=False)
def _load(lang: str) -> dict:
    return json.loads((LOCALE_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def t(key: str, **kwargs) -> str:
    data = _load(get_language())
    for part in key.split("."):
        if isinstance(data, dict):
            data = data.get(part, {})
        else:
            return key
    if not isinstance(data, str):
        return key
    try:
        return data.format(**kwargs)
    except Exception:  # noqa: BLE001
        return data


def language_name(code: str) -> str:
    """当前语言包里给各语言起的显示名，找不到就返回代码。"""
    data = _load(get_language())
    return (data.get("language_name") or {}).get(code, code)
