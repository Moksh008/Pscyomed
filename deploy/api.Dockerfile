FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/models TOKENIZERS_PARALLELISM=false
WORKDIR /app
COPY requirements.txt requirements-ml.txt ./
# CPU-only PyTorch keeps the image small; the LLM runs in the separate Ollama container (which can use a GPU).
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-ml.txt
# Bake the free embedding + Opus-MT models into an early layer (code changes don't re-download them).
# Set --build-arg PRELOAD_MODELS=false for a smaller image that downloads on first use.
ARG PRELOAD_MODELS=true
RUN mkdir -p /models
COPY scripts/preload_models.py /tmp/preload_models.py
RUN if [ "$PRELOAD_MODELS" = "true" ]; then python /tmp/preload_models.py; fi
COPY apps/__init__.py apps/__init__.py
COPY apps/api apps/api
COPY packages packages
COPY migrations migrations
COPY scripts scripts
COPY alembic.ini .
RUN useradd --create-home --uid 10001 indopsyche && mkdir -p /app/data && chown -R indopsyche /app/data /models
USER indopsyche
ENV INDOPSYCHE_ENVIRONMENT=production INDOPSYCHE_AUTO_CREATE_TABLES=false WEB_CONCURRENCY=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4).status==200 else 1)"
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn apps.api.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY} --proxy-headers --forwarded-allow-ips='*'"]
