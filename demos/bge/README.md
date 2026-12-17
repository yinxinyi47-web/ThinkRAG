# 双 BGE 模型演示 + 文本切分可视化

对应方案：[双BGE模型演示与切分可视化方案.md](file:///E:/双BGE模型演示与切分可视化方案.md)（`E:\双BGE模型演示与切分可视化方案.md`）

不修改主项目任何文件；复用主项目的模型加载、切分、网页读取函数：
`server/models/embedding.py:create_embedding_model()`、`server/models/reranker.py:create_reranker_model()`、
`server/text_splitter.py:create_text_splitter()`、`server/readers/beautiful_soup_web.py:BeautifulSoupWebReader`。

## 三个页签

| 页签 | 内容 |
|---|---|
| ① BGE Embedding 向量化 | 查询句 + 候选文本 → 向量（bge-small-zh-v1.5，512 维）→ 余弦相似度表/柱状图 |
| ② BGE Reranker 重排 | 5 条候选 → 向量召回排序 → Reranker（bge-reranker-base）重新打分排序，对比前后 |
| ③ 文本切分可视化 | 文本/网页 URL → 切块 → 块数、字符数柱状图、逐块内容、与邻块重叠 |

## 运行

在**仓库根目录**执行（复用主项目 `.venv`，模型从 `localmodels/BAAI` 加载）：

```powershell
.\.venv\Scripts\python.exe -m streamlit run demos/bge/app.py --server.port 8502
```

浏览器打开 `http://localhost:8502`。

> 说明：方案里写的默认端口是 8501，但 8501 常被主程序占用，这里固定到 8502。
> 首次点击「加载模型」会加载本地 BGE（Reranker 约 3GB，较慢）；加载后用 `st.cache_resource` 缓存。

## 对应关系

- 入库：`KB_File` / `KB_Web` 点 **Load** 存原文件 → 点 **Save** 才走 `AdvancedIngestionPipeline`：切分 → Embedding → 写 Chroma
- 查询：`Query` → Embedding 编码问题 → 相似度召回 + BM25 → （可选）Reranker 精排 → LLM 回答
- 本演示用 `create_text_splitter()` 传 chunk_size/overlap，绕开模块级默认 2048/512；页面默认 200/50 便于观察
