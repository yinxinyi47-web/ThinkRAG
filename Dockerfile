# ThinkRAG 容器镜像
# 基础镜像用 python:3.11-slim：容器自带解释器，不受虚机 Ubuntu 20.04 的 Python 3.8 限制；
# 选 3.11 是因为 chroma-hnswlib 等扩展在该版本有预编译轮子。
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LANG=C.UTF-8 \
    PYTHONIOENCODING=utf-8

# 部分依赖含 C++ 扩展，需要编译器；curl 供 HEALTHCHECK 使用
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Linux 版 PyPI 的 torch 默认带 CUDA 依赖，体积很大；这里装 CPU 版。
# 优先用国内镜像（阿里云 pytorch-wheels），失败再回退到 PyTorch 官方源。
# 这一层不依赖 requirements/constraints，改约束时不会重新下载 torch。
RUN pip install --no-cache-dir "torch==2.15.0" \
        --index-url https://mirrors.aliyun.com/pytorch-wheels/cpu/ \
        --default-timeout=120 --retries 5 \
    || pip install --no-cache-dir "torch==2.15.0" \
        --index-url https://download.pytorch.org/whl/cpu \
        --default-timeout=120 --retries 5

# 依赖清单放在 torch 之后：改约束只影响这一层
COPY requirements.txt constraints.txt ./

ARG PIP_INDEX=https://mirrors.huaweicloud.com/repository/pypi/simple/
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt \
        -i ${PIP_INDEX} --trusted-host mirrors.huaweicloud.com \
        --default-timeout=120 --retries 5

# 代码放在最后：改代码只需重建这一层
COPY . .

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8501/_stcore/health || exit 1

# 必须监听 0.0.0.0，否则容器外访问不到
CMD ["streamlit", "run", "app.py", \
     "--server.address", "0.0.0.0", \
     "--server.port", "8501", \
     "--server.headless", "true"]
