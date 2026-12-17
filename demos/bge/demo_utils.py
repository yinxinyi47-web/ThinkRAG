"""双 BGE 模型演示用工具函数。

按《双BGE模型演示与切分可视化方案.md》实现：复用主项目函数，
不复制模型加载/切分/网页抓取逻辑。

- Embedder：server/models/embedding.py:create_embedding_model()
- Reranker：server/models/reranker.py:create_reranker_model()
- 切分：server/text_splitter.py:create_text_splitter()
- 网页：server/readers/beautiful_soup_web.py:BeautifulSoupWebReader
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]  # ThinkRAG 仓库根目录
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # create_embedding_model 用相对路径 ./localmodels/...

from llama_index.core import Document  # noqa: E402
from llama_index.core.schema import NodeWithScore, TextNode  # noqa: E402

from server.models.embedding import create_embedding_model  # noqa: E402
from server.models.reranker import create_reranker_model  # noqa: E402
from server.readers.beautiful_soup_web import BeautifulSoupWebReader  # noqa: E402
from server.text_splitter import create_text_splitter  # noqa: E402


def load_embedder():
    """加载 BGE Embedding（默认 bge-small-zh-v1.5，本地 localmodels 优先）。"""
    return create_embedding_model()


def load_reranker(top_n: int = 2):
    """加载 BGE Reranker（默认 bge-reranker-base，CrossEncoder 精排）。"""
    return create_reranker_model(top_n=top_n)


def embed_texts(embedder, texts: list[str]) -> np.ndarray:
    """把一组文本转成向量矩阵 (n, dim)。"""
    return np.asarray([embedder.get_text_embedding(t) for t in texts], dtype=np.float32)


def cosine_scores(query_vec, matrix: np.ndarray) -> np.ndarray:
    """归一化后点积 = 余弦相似度。"""
    q = np.asarray(query_vec, dtype=np.float32)
    q = q / (np.linalg.norm(q) + 1e-12)
    m = matrix / (np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-12)
    return m @ q


def split_chunks(text: str, chunk_size: int = 200, chunk_overlap: int = 50) -> list[str]:
    """用主项目同款切分器（dev 模式为 SentenceSplitter）。"""
    splitter = create_text_splitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    nodes = splitter.get_nodes_from_documents([Document(text=text)])
    return [n.text for n in nodes if n.text.strip()]


def fetch_url_text(url: str) -> str:
    """复用主项目网页 reader 抓正文。"""
    docs = BeautifulSoupWebReader().load_data([url])
    return "\n".join(d.get_content() for d in docs)


def rerank(reranker, query: str, candidates: list[str]) -> list[tuple[str, float]]:
    """用 SentenceTransformerRerank 对候选逐对打分并排序（取 top_n）。"""
    nodes = [NodeWithScore(node=TextNode(text=c), score=0.0) for c in candidates]
    out = reranker.postprocess_nodes(nodes, query_str=query)
    return [(o.node.text, float(o.score if o.score is not None else 0.0)) for o in out]
