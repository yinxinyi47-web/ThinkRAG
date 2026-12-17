# Log configuration
import logging
import sys

logging.basicConfig(stream=sys.stdout, level=logging.INFO)
logging.getLogger().addHandler(logging.StreamHandler(stream=sys.stdout))

# Configure the Streamlit Web Application
import streamlit as st
from frontend.state import init_state
from frontend.i18n import available_languages, get_language, set_language, t, language_name

if __name__ == '__main__':

    st.set_page_config(
        page_title="ThinkRAG - LLM RAG system runs on laptop",
        page_icon="🧊",
        layout="wide",
        initial_sidebar_state="auto",
        menu_items=None,
    )

    st.logo("frontend/images/ThinkRAG_Logo.png")

    init_state()

    # 界面语言切换（持久化在 SQLite config 的 ui_language）
    with st.sidebar:
        langs = available_languages()
        current = get_language()
        chosen = st.selectbox(
            t("common.language"),
            langs,
            index=langs.index(current) if current in langs else 0,
            format_func=language_name,
            key="ui_language_select",
        )
        if chosen != current:
            set_language(chosen)
            st.rerun()

    pages = {
        t("nav.application"): [
            st.Page("frontend/Document_QA.py", title=t("nav.query"), url_path="query"),
        ],
        t("nav.knowledge_base"): [
            st.Page("frontend/KB_File.py", title=t("nav.file"), url_path="file"),
            st.Page("frontend/KB_Web.py", title=t("nav.web"), url_path="web"),
            st.Page("frontend/KB_Manage.py", title=t("nav.manage"), url_path="manage"),
        ],
        t("nav.model_tool"): [
            st.Page("frontend/Model_LLM.py", title=t("nav.llm"), url_path="llm"),
            st.Page("frontend/Model_Embed.py", title=t("nav.embed"), url_path="embed"),
            st.Page("frontend/Model_Rerank.py", title=t("nav.rerank"), url_path="rerank"),
            st.Page("frontend/Storage.py", title=t("nav.storage"), url_path="storage"),
        ],
        t("nav.settings"): [
            st.Page("frontend/Setting_Advanced.py", title=t("nav.advanced"), url_path="advanced"),
        ],
    }

    pg = st.navigation(pages, position="sidebar")

    pg.run()
