import time
import pandas as pd
import streamlit as st
from frontend.i18n import t

from server.stores import object_store


def handle_file():

    st.header(t("file.title"))
    st.caption(t("file.caption"))
    owner = st.session_state.get("auth_user")

    # 显示当前文件存储后端（RustFS / 本地目录）及状态
    ok, info = object_store.rustfs_status()
    st.info(t("file.storage_backend", backend=f"{object_store.backend_name()}（{info}）"))

    with st.form("my-form", clear_on_submit=True):
        st.session_state.selected_files = st.file_uploader(t("file.upload"), accept_multiple_files=True, label_visibility="hidden")
        submitted = st.form_submit_button(t("file.load"), help=t("file.load_help"))
        if len(st.session_state.selected_files) > 0 and submitted:
            print("Starting to upload files...")
            for selected_file in st.session_state.selected_files:
                with st.spinner(t("file.uploading", name=selected_file.name)):
                    try:
                        meta = object_store.save_upload(selected_file, owner=owner)
                        st.session_state.uploaded_files.append({
                            "name": meta["name"],
                            "type": meta["type"],
                            "size": meta["size"],
                            "object_key": meta["object_key"],
                        })
                    except Exception as exc:  # noqa: BLE001
                        st.error(t("file.upload_failed", error=exc))
            st.toast(t("file.upload_success"), icon="🎉")

    if len(st.session_state.uploaded_files) > 0:
        with st.expander(t("file.uploaded_files"), expanded=True):
            df = pd.DataFrame(st.session_state.uploaded_files)
            st.dataframe(
                df,
                column_config={
                    "name": "File name",
                    "size": st.column_config.NumberColumn("size", format="%d byte"),
                    "type": "type",
                    "object_key": "object_key",
                },
                hide_index=True,
            )

    with st.expander(t("file.splitter_settings"), expanded=True):
        cols = st.columns(2)
        chunk_size = cols[0].number_input(t("file.chunk_size"), 1, 4096, st.session_state.chunk_size)
        chunk_overlap = cols[1].number_input(t("file.chunk_overlap"), 0, st.session_state.chunk_size, st.session_state.chunk_overlap)

    if st.button(t("file.save"), disabled=len(st.session_state.uploaded_files) == 0, help=t("file.save_help")):
        print("Generating index...")
        with st.spinner(text=t("file.building")):
            st.session_state.index_manager.load_files(st.session_state.uploaded_files, chunk_size, chunk_overlap)
            st.toast(t("file.build_done"), icon="🎉")
            st.session_state.uploaded_files = []
            time.sleep(4)
            st.rerun()


handle_file()
