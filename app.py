# Log configuration
import logging
import sys

logging.basicConfig(stream=sys.stdout, level=logging.INFO)
logging.getLogger().addHandler(logging.StreamHandler(stream=sys.stdout))

# Configure the Streamlit Web Application
import streamlit as st
from frontend.state import init_state
from frontend.i18n import available_languages, get_language, set_language, t, language_name
from server.stores import sqlite_store
from server.user_context import get_user_index_manager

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

    # 界面语言 + 登录/注册（均持久化在 SQLite）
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

        st.divider()
        auth_user = st.session_state.get("auth_user")
        if not auth_user:
            tab_login, tab_reg = st.tabs([t("auth.login"), t("auth.register")])
            with tab_login:
                u = st.text_input(t("auth.username"), key="auth_login_u")
                p = st.text_input(t("auth.password"), type="password", key="auth_login_p")
                if st.button(t("auth.login_btn"), key="auth_login_btn", use_container_width=True):
                    if sqlite_store.user_verify(u, p):
                        st.session_state.auth_user = u.strip()
                        for k in ("query_engine", "uploaded_files", "selected_files", "_index_user", "index_manager"):
                            st.session_state.pop(k, None)
                        st.rerun()
                    else:
                        st.error(t("auth.login_failed"))
            with tab_reg:
                nu = st.text_input(t("auth.username"), key="auth_reg_u")
                np1 = st.text_input(t("auth.password"), type="password", key="auth_reg_p")
                if st.button(t("auth.register_btn"), key="auth_reg_btn", use_container_width=True):
                    ok, msg = sqlite_store.user_add(nu, np1)
                    if ok:
                        st.success(t("auth.register_ok"))
                    elif msg == "exists":
                        st.error(t("auth.user_exists"))
                    else:
                        st.error(t("auth.empty_fields"))
        else:
            st.success(t("auth.welcome", user=auth_user))
            if st.button(t("auth.logout"), key="auth_logout_btn", use_container_width=True):
                for k in ("auth_user", "index_manager", "_index_user", "query_engine",
                          "uploaded_files", "selected_files"):
                    st.session_state.pop(k, None)
                st.rerun()

    auth_user = st.session_state.get("auth_user")
    if not auth_user:
        st.info(t("auth.login_required"))
        st.stop()

    # 每个用户独立的知识库索引（storage/users/...）
    if st.session_state.get("_index_user") != auth_user or st.session_state.get("index_manager") is None:
        st.session_state.index_manager = get_user_index_manager(auth_user)
        st.session_state._index_user = auth_user
        st.session_state.user_id = auth_user
        st.session_state.query_engine = None

    pages = {
        t("nav.application"): [
            st.Page("frontend/Document_QA.py", title=t("nav.query"), url_path="query"),
        ],
        t("nav.knowledge_base"): [
            st.Page("frontend/KB_File.py", title=t("nav.file"), url_path="file"),
            st.Page("frontend/KB_Web.py", title=t("nav.web"), url_path="web"),
            st.Page("frontend/KB_Manage.py", title=t("nav.manage"), url_path="manage"),
            st.Page("frontend/KB_Chunks.py", title=t("nav.chunks"), url_path="chunks"),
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
