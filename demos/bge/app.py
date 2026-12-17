"""ThinkRAG 双 BGE 模型演示 + 文本切分可视化

三个页签：
  ① BGE Embedding 向量化：问题/候选文本 → 向量 → 余弦相似度
  ② BGE Reranker 重排：向量召回候选 → Reranker 重新打分排序
  ③ 文本切分可视化：原文/网页 → 分块 → 长度、内容、重叠展示

运行（项目根目录）：
    .venv\\Scripts\\python.exe -m streamlit run demos/bge/app.py --server.port 8502
"""
from __future__ import annotations

import time
from pathlib import Path

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_utils as du

st.set_page_config(page_title="ThinkRAG 双 BGE 演示", page_icon="🧪", layout="wide")

SAMPLE = Path(__file__).resolve().parent / "sample.txt"


@st.cache_resource(show_spinner="正在加载 BGE Embedding 模型…")
def get_embedder():
    t0 = time.time()
    model = du.load_embedder()
    return model, time.time() - t0


@st.cache_resource(show_spinner="正在加载 BGE Reranker 模型（约 3GB，首次较慢）…")
def get_reranker(top_n: int):
    t0 = time.time()
    model = du.load_reranker(top_n=top_n)
    return model, time.time() - t0


def locate_chunks(text: str, chunks: list[str]) -> list[tuple[int, int]]:
    """估算每个 chunk 在原文中的字符区间（用前缀定位）。"""
    spans, pos = [], 0
    for c in chunks:
        probe = c[:30]
        idx = text.find(probe, pos)
        if idx < 0:
            idx = text.find(probe)
        if idx < 0:
            idx = pos
        spans.append((idx, idx + len(c)))
        pos = idx + 1
    return spans


def common_overlap(prev: str, cur: str, cap: int = 200) -> str:
    """相邻两块的重叠部分（prev 的后缀 == cur 的前缀）。"""
    max_n = min(len(prev), len(cur), cap)
    for n in range(max_n, 0, -1):
        if prev[-n:] == cur[:n]:
            return prev[-n:]
    return ""


st.title("ThinkRAG 双 BGE 模型演示 + 文本切分可视化")
st.caption(
    "**入库**（File/Web 点 Save）：切块 → BGE Embedding 给每块生成向量 → 存入 Chroma（Reranker 不参与）。"
    "**查询**（Query）：问题 → BGE Embedding → 相似度召回 + BM25 → BGE Reranker 精排 → LLM 回答。"
)

tab_emb, tab_rer, tab_split = st.tabs(
    ["① BGE Embedding 向量化", "② BGE Reranker 重排", "③ 文本切分可视化"]
)

# ---------------- ① Embedding ----------------
with tab_emb:
    st.subheader("BGE Embedding：把文字变成向量（内容指纹）")
    default_query = "ThinkRAG 默认使用的嵌入模型是什么？"
    default_candidates = "\n".join([
        "ThinkRAG 默认使用的嵌入模型是 BAAI/bge-small-zh-v1.5。",
        "今天天气很好，适合出去散步。",
        "重排模型使用 BAAI/bge-reranker-base，只在查询阶段生效。",
    ])
    query = st.text_input("查询句", value=default_query, key="emb_query")
    cand_text = st.text_area("候选文本（每行一条）", value=default_candidates, height=140, key="emb_cands")

    if st.button("加载 Embedder 并计算相似度", type="primary"):
        candidates = [x.strip() for x in cand_text.splitlines() if x.strip()]
        if not candidates:
            st.warning("请至少输入一条候选文本")
        else:
            with st.spinner("Embedding 计算中…"):
                embedder, load_time = get_embedder()
                t0 = time.time()
                vecs = du.embed_texts(embedder, [query] + candidates)
                calc_time = time.time() - t0
            qvec, cvecs = vecs[0], vecs[1:]
            scores = du.cosine_scores(qvec, cvecs)

            c1, c2, c3 = st.columns(3)
            c1.metric("向量维度", qvec.shape[0])
            c2.metric("模型加载耗时", f"{load_time:.1f} s")
            c3.metric("本次计算耗时", f"{calc_time:.2f} s")
            st.caption(f"模型：{getattr(embedder, 'model_name', 'bge-small-zh-v1.5')}")

            st.markdown("**问题与各候选的余弦相似度（越大越相关）**")
            df = pd.DataFrame({"候选": candidates, "余弦相似度": [round(float(s), 4) for s in scores]})
            st.dataframe(df, hide_index=True, use_container_width=True)
            st.bar_chart(df, x="候选", y="余弦相似度")

            st.markdown("**问题向量的前 32 维（文字被表示成一串小数）**")
            st.bar_chart(pd.DataFrame({"维度": range(1, 33), "数值": qvec[:32]}))

            st.info("入库时用这个模型把每个切块变成向量并保存；查询时用同一个模型把问题变成向量，"
                    "再比较“谁离问题最近”。这就是向量检索的原理。")

# ---------------- ② Reranker ----------------
with tab_rer:
    st.subheader("BGE Reranker：对召回候选重新打分排序（ChatGPT 的“审稿专家”）")
    r_query = st.text_input("查询句", value="ThinkRAG 的嵌入模型和重排模型分别是什么？", key="rer_query")
    r_cands = st.text_area(
        "5 条候选片段（每行一条，含相关/无关混合）",
        value="\n".join([
            "ThinkRAG 默认使用 BAAI/bge-small-zh-v1.5 作为嵌入模型。",
            "今天的股票市场波动较大，投资者需要谨慎。",
            "重排模型 BAAI/bge-reranker-base 只在查询阶段使用。",
            "周末去公园散步是一件很放松的事情。",
            "模型配置在 config.py 中，EMBEDDING_MODEL_PATH 和 RERANKER_MODEL_PATH 分别指定嵌入和重排模型。",
        ]),
        height=170, key="rer_cands",
    )
    top_n = st.slider("重排后保留条数 Top N", 1, 5, 2, key="rer_topn")

    if st.button("加载两个模型并演示重排", type="primary"):
        candidates = [x.strip() for x in r_cands.splitlines() if x.strip()]
        if len(candidates) < 2:
            st.warning("请至少输入两条候选片段")
        else:
            with st.spinner("加载 Embedder 并计算向量召回…"):
                embedder, _ = get_embedder()
                vecs = du.embed_texts(embedder, [r_query] + candidates)
                emb_scores = du.cosine_scores(vecs[0], vecs[1:])
            with st.spinner("加载 Reranker 并精排…"):
                reranker, rerank_load = get_reranker(top_n)
                t0 = time.time()
                reranked = du.rerank(reranker, r_query, candidates)
                rerank_time = time.time() - t0

            order_before = sorted(range(len(candidates)), key=lambda i: -float(emb_scores[i]))
            before_df = pd.DataFrame({
                "向量排名": range(1, len(order_before) + 1),
                "余弦相似度": [round(float(emb_scores[i]), 4) for i in order_before],
                "候选片段": [candidates[i][:80] for i in order_before],
            })
            st.markdown("**重排前：向量召回（按余弦相似度排序，取 Top K 进入重排）**")
            st.dataframe(before_df, hide_index=True, use_container_width=True)

            after_df = pd.DataFrame({
                "Reranker 排名": range(1, len(reranked) + 1),
                "精排分数": [round(s, 4) for _, s in reranked],
                "候选片段": [t[:80] for t, _ in reranked],
            })
            st.markdown(f"**重排后：Reranker 精排结果（Top N = {top_n}）**")
            st.dataframe(after_df, hide_index=True, use_container_width=True)
            st.caption(f"Reranker 加载耗时 {rerank_load:.1f} 秒，打分耗时 {rerank_time:.2f} 秒")

            st.info("Embedding 是 bi-encoder（先各自编码再比较）；Reranker 是 cross-encoder，把“问题 + 候选”配对后一起打分。"
                    "Reranker 位于检索之后、LLM 之前，只在查询阶段使用，不参与入库。")

# ---------------- ③ 切分可视化 ----------------
with tab_split:
    st.subheader("文本切分：原文 → 分块，可视化块长与重叠")
    fs = st.slider("切片文字字号（px）", 14, 30, 18, key="split_font")
    st.markdown(
        f"<style>div[data-testid='stExpander'] pre, div[data-testid='stExpander'] code "
        f"{{font-size:{fs}px !important; line-height:1.75 !important; white-space:pre-wrap;}} "
        f"div[data-testid='stExpander'] p {{font-size:{fs}px !important;}} "
        f"textarea {{font-size:{fs}px !important;}}</style>",
        unsafe_allow_html=True,
    )
    mode = st.radio("输入来源", ["文本", "网页 URL"], horizontal=True, key="split_mode")

    source_text = ""
    if mode == "文本":
        default_text = SAMPLE.read_text(encoding="utf-8") if SAMPLE.exists() else ""
        source_text = st.text_area("原文", value=default_text, height=160, key="split_text")
    else:
        url = st.text_input("网页地址", placeholder="https://...", key="split_url")
        if st.button("抓取网页正文", key="split_fetch"):
            try:
                st.session_state["bge_url_text"] = du.fetch_url_text(url)
                st.success("抓取成功（复用主项目 BeautifulSoupWebReader）")
            except Exception as exc:  # noqa: BLE001
                st.error(f"抓取失败：{type(exc).__name__}: {exc}。可换一个 URL 再试。")
        source_text = st.session_state.get("bge_url_text", "")
        if source_text:
            st.text_area("抓取到的正文", value=source_text, height=140, disabled=True, key="split_url_text")

    sc1, sc2 = st.columns(2)
    with sc1:
        chunk_size = st.slider("chunk_size（token）", 50, 1000, 200, 10, key="split_size")
    with sc2:
        chunk_overlap = st.slider("chunk_overlap（token）", 0, 300, 50, 10, key="split_overlap")

    # 大文件保护：切片演示只取前 3 万字
    MAX_CHARS = 30000
    raw_len = len(source_text)
    if raw_len > MAX_CHARS:
        st.warning(f"文本较大（{raw_len:,} 字符）：切片演示只取前 {MAX_CHARS:,} 字符，避免页面卡顿。")
        source_text = source_text[:MAX_CHARS]

    if st.button("切分", type="primary", key="split_go"):
        if not source_text.strip():
            st.warning("请先输入文本或抓取网页")
        else:
            chunks = du.split_chunks(source_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            st.session_state["bge_chunks"] = chunks
            st.session_state["bge_chunks_text"] = source_text
            st.session_state["bge_chunks_params"] = (chunk_size, chunk_overlap)

    chunks: list[str] = st.session_state.get("bge_chunks", [])
    if chunks:
        origin = st.session_state.get("bge_chunks_text", "")
        c_size, c_overlap = st.session_state.get("bge_chunks_params", (chunk_size, chunk_overlap))
        st.success(f"切分完成：{len(chunks)} 块（SentenceSplitter，chunk_size={c_size}，overlap={c_overlap}）")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("原文字符数", len(origin))
        m2.metric("分块数", len(chunks))
        m3.metric("平均块长", int(sum(len(c) for c in chunks) / len(chunks)))
        m4.metric("重叠设置", f"{c_overlap} token")

        length_df = pd.DataFrame({"块": [f"块{i+1}" for i in range(len(chunks))], "字符数": [len(c) for c in chunks]})
        st.markdown("**各块字符数**")
        st.bar_chart(length_df, x="块", y="字符数")

        spans = locate_chunks(origin, chunks)
        st.markdown("**分块明细（展开看内容与相邻块重叠）**")
        for i, ch in enumerate(chunks[:50]):
            prev = chunks[i - 1] if i > 0 else ""
            overlap_text = common_overlap(prev, ch) if prev else ""
            start, end = spans[i]
            label = f"块 {i+1} · 字符区间 [{start}:{end}] · {len(ch)} 字"
            if overlap_text:
                label += f" · 与上一块重叠 {len(overlap_text)} 字"
            with st.expander(label):
                st.code(ch, language=None)
                if overlap_text:
                    st.caption("与上一块重叠部分：")
                    st.code(overlap_text, language=None)
        if len(chunks) > 50:
            st.caption(f"共 {len(chunks)} 块，仅显示前 50 块")

        st.info("DEV 模式用 SentenceSplitter（生产模式为 SpacyTextSplitter）。"
                "摄入流水线顺序：text_splitter → embed_model → ChineseTitleExtractor。"
                "chunk_size 越大块越长、检索粒度越粗；overlap 越大相邻块上下文越连续、冗余越多。")
