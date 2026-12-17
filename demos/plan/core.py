"""RAG 演示核心：文本切分、Embedder（向量化）、Reranker（重排）。

这些函数与 ThinkRAG 的运行机制保持一致：
- 切分：llama-index 的 SentenceSplitter（系统在 KB_File 里设置 chunk_size/chunk_overlap）
- Embedder：BAAI/bge-small-zh-v1.5（SentenceTransformer）
- Reranker：BAAI/bge-reranker-base（CrossEncoder）
"""
from __future__ import annotations

import io
import os
import re
from pathlib import Path

import numpy as np
import requests
from bs4 import BeautifulSoup
from llama_index.core.node_parser import SentenceSplitter
from pypdf import PdfReader

# 仓库根目录（demo 的上一级），模型默认从这里找
ROOT = Path(__file__).resolve().parent.parent
EMBED_MODEL = Path(os.getenv("EMBED_MODEL_PATH", str(ROOT / "localmodels" / "BAAI" / "bge-small-zh-v1.5")))
RERANK_MODEL = Path(os.getenv("RERANK_MODEL_PATH", str(ROOT / "localmodels" / "BAAI" / "bge-reranker-base")))


# ---------- 输入 ----------
def read_upload(filename: str, data: bytes) -> str:
    """读取上传的 txt / md / pdf。"""
    name = filename.lower()
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    return data.decode("utf-8", errors="ignore")


def fetch_url(url: str, timeout: int = 20) -> str:
    """抓取网页正文（去掉脚本、样式、标签）。"""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) rag-demo/1.0"}
    resp = requests.get(url, timeout=timeout, headers=headers)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or resp.encoding
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    text = soup.get_text("\n")
    text = re.sub(r"[ \t\r]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


# ---------- 1. 文本切分 ----------
def split_text(text: str, chunk_size: int = 512, chunk_overlap: int = 64) -> list[str]:
    """与系统一致：SentenceSplitter（chunk_size 按 token 计，这里用默认分词器）。"""
    if not text or not text.strip():
        return []
    splitter = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return [c for c in splitter.split_text(text) if c.strip()]


# ---------- 2. Embedder / 3. Reranker ----------
def embed_texts(embedder, texts: list[str]) -> np.ndarray:
    """把一组文本转成归一化的向量矩阵，形状 (n, dim)。"""
    vecs = embedder.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vecs, dtype=np.float32)


def cosine_top_k(query_vec: np.ndarray, matrix: np.ndarray, k: int) -> list[tuple[int, float]]:
    """向量检索：返回 (chunk 下标, 余弦相似度) 列表，按相似度降序。"""
    scores = matrix @ query_vec
    order = np.argsort(-scores)[:k]
    return [(int(i), float(scores[i])) for i in order]


def rerank_scores(reranker, query: str, candidates: list[str]) -> list[float]:
    """Reranker 给 (query, 候选片段) 打分，分数越高越相关。"""
    if not candidates:
        return []
    scores = reranker.predict([(query, c) for c in candidates])
    return [float(s) for s in scores]
