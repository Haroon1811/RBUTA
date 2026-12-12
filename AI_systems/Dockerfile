FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system --gid 10001 rag \
    && useradd --system --uid 10001 --gid rag --home-dir /nonexistent rag \
    && mkdir -p /data /models \
    && chown -R rag:rag /data /models

COPY rag ./rag
COPY profiles ./profiles
COPY data/knowledge_base ./data/knowledge_base

USER 10001:10001
EXPOSE 8001
CMD ["uvicorn", "rag.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001", "--workers", "1"]