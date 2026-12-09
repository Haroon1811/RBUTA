FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY services ./services
RUN pip install . \
    && groupadd --system --gid 10001 rbuta \
    && useradd --system --uid 10001 --gid rbuta --home-dir /nonexistent rbuta \
    && mkdir -p /data /backups \
    && chown rbuta:rbuta /data /backups

USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "services.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
