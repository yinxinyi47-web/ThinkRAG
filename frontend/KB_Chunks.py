"""多用户知识库的切片观察与重新切片。

- 只读取当前登录用户自己的索引（storage/users/...）
- 列表显示每个引用文档的切片（节点）数量、文本
- 对本人上传的文件，可按新的 chunk_size / chunk_overlap 删除旧切片并重建索引
"""
import time

import streamlit as st

from frontend.i18n import t
from server.stores import sqlite_store

index_manager = st.session_state.get("index_manager")
if index_manager is None:
    st.warning(t("auth.login_required"))
    st.stop()

st.header(t("chunks.title"))
st.caption(t("chunks.caption"))

flash = st.session_state.pop("chunks_flash", None)
if flash:
    st.success(flash)

storage_ctx = index_manager.storage_context
if index_manager.index is None:
    try:
        if index_manager.check_index_exists():
            index_manager.load_index()
    except Exception as exc:  # noqa: BLE001
        print(f"[chunks] load index skipped: {exc}")

refs = storage_ctx.docstore.get_all_ref_doc_info()


def _meta(rid, info):
    return getattr(info, "metadata", None) or {}


def _label(rid, info):
    md = _meta(rid, info)
    name = md.get("file_name") or md.get("title") or md.get("url_source") or rid
    try:
        count = len(getattr(info, "node_ids", None) or [])
    except Exception:  # noqa: BLE001
        count = 0
    return t("chunks.doc_option", name=name, count=count)


if not refs:
    st.info(t("chunks.empty"))
    st.stop()

items = sorted(refs.items(), key=lambda kv: _label(kv[0], kv[1]))
rids = [rid for rid, _ in items]
select_key = "chunks_doc_select"
# 重新切片会删除该文档的旧 ref_doc_id；若控件仍保留旧 id，必须先重置，否则会 KeyError
if st.session_state.get(select_key) not in rids:
    st.session_state[select_key] = rids[0]
selected = st.selectbox(
    t("chunks.select_doc"), rids, key=select_key,
    format_func=lambda rid: _label(rid, refs[rid]),
)
info = refs.get(selected) or refs[rids[0]]
node_ids = list(getattr(info, "node_ids", None) or [])
st.markdown(f"**{t('chunks.chunks_count', count=len(node_ids))}**")

chunks = []
for nid in node_ids:
    try:
        node = storage_ctx.docstore.get_node(nid)
        chunks.append((nid, getattr(node, "text", "") or ""))
    except Exception:  # noqa: BLE001
        continue

if not chunks:
    st.info(t("chunks.no_chunks"))
else:
    for i, (nid, text) in enumerate(chunks[:100], start=1):
        with st.expander(f"{t('chunks.chunk_n', n=i)} · {len(text)} {t('chunks.chars_suffix')}"):
            st.caption(f"node_id: {nid}")
            st.text(text)
    if len(chunks) > 100:
        st.caption(t("chunks.more", n=100))

# ---------------- 重新切片（仅本人上传的文件） ----------------
md = _meta(selected, info)
file_name = md.get("file_name")
user = st.session_state.get("auth_user")

st.divider()
st.subheader(t("chunks.reslice_title"))
st.caption(t("chunks.reslice_hint"))
c1, c2 = st.columns(2)
chunk_size = c1.number_input(
    t("file.chunk_size"), 64, 4096, int(st.session_state.get("chunk_size", 2048)), 32, key="chunks_size"
)
chunk_overlap = c2.number_input(
    t("file.chunk_overlap"), 0, 2048, int(st.session_state.get("chunk_overlap", 512)), 16, key="chunks_overlap"
)

docs = []
if file_name and user:
    docs = [
        row for row in sqlite_store.doc_list(owner=user)
        if row["filename"] == file_name and row["object_key"]
    ]

if not docs:
    st.info(t("chunks.only_files"))
    st.stop()

doc = docs[0]
if st.button(t("chunks.rebuild_btn"), type="primary", key="chunks_rebuild_btn"):
    with st.spinner(t("chunks.rebuilding")):
        try:
            current_refs = storage_ctx.docstore.get_all_ref_doc_info()
            for rid, inf in list(current_refs.items()):
                if (_meta(rid, inf) or {}).get("file_name") == file_name:
                    index_manager.delete_ref_doc(rid)
            meta = {
                "name": file_name,
                "type": doc["file_type"],
                "size": doc["size"],
                "object_key": doc["object_key"],
            }
            nodes = index_manager.load_files([meta], int(chunk_size), int(chunk_overlap))
            st.session_state["chunks_flash"] = t("chunks.rebuild_ok", count=len(nodes))
            time.sleep(0.5)
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(t("chunks.rebuild_fail", error=exc))
