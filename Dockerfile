# Single-container build: API + web UI + free local models in one image.
# Works on free CPU hosts such as Hugging Face Spaces (Docker SDK, port 7860) or any VM.
# The LLM is optional here: point INDOPSYCHE_OLLAMA_URL at an Ollama server, otherwise the app uses the offline
# templates + machine translation (no paid services in any configuration).
FROM node:20-alpine AS web
WORKDIR /src
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/package.json
RUN npm ci --workspace apps/web --include-workspace-root=false
COPY apps/web apps/web
RUN npm run build --workspace apps/web

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/models TOKENIZERS_PARALLELISM=false
WORKDIR /app
COPY requirements.txt requirements-ml.txt ./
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
COPY --from=web /src/apps/web/dist /app/static
RUN useradd --create-home --uid 1000 user && mkdir -p /app/data && chown -R user /app/data /models
USER user
ENV INDOPSYCHE_STATIC_DIR=/app/static \
    INDOPSYCHE_DATABASE_URL=sqlite:////app/data/indopsyche.db \
    INDOPSYCHE_AUTO_CREATE_TABLES=false \
    INDOPSYCHE_TRANSLATOR=opus \
    INDOPSYCHE_ENVIRONMENT=production \
    PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn apps.api.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
