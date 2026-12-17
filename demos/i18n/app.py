"""多语言界面演示：切换 简体中文 / English，所有可见文案跟着变。

运行：
    .venv\\Scripts\\python.exe -m streamlit run demos/i18n/app.py --server.port 8504
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from i18n import available_languages, get_language, set_language, t

st.set_page_config(page_title="ThinkRAG i18n Demo", layout="wide")

with st.sidebar:
    langs = available_languages()
    current = get_language()
    chosen = st.selectbox(t("lang.label"), langs, index=langs.index(current), key="lang_select")
    if chosen != current:
        set_language(chosen)
        st.rerun()
    st.caption(t("lang.note"))

st.title(t("app.title"))
st.caption(t("app.subtitle"))

tab_query, tab_file, tab_settings = st.tabs(
    [t("nav.query"), t("nav.file"), t("nav.settings")]
)

with tab_query:
    st.subheader(t("query.title"))
    st.text_input(t("query.placeholder"), key="demo_query")
    st.button(t("query.ask"))
    st.info(t("query.demo_answer"))
    st.caption(t("query.note"))

with tab_file:
    st.subheader(t("file.title"))
    st.file_uploader(t("file.upload"))
    c1, c2 = st.columns(2)
    c1.button(t("file.load"), use_container_width=True)
    c2.button(t("file.save"), use_container_width=True)
    st.caption(t("file.hint"))

with tab_settings:
    st.subheader(t("settings.title"))
    st.selectbox(t("settings.language"), available_languages(), key="settings_lang")
    st.text_input(t("settings.model"), value="deepseek-flash", key="settings_model")
    st.text_input(t("settings.api_key"), type="password", key="settings_key")
    st.button(t("settings.save"))
    st.caption(t("settings.note"))

st.divider()
st.caption(t("app.note"))
