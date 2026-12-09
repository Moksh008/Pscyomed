"""IndoPsyche Adapt API: application factory."""
import logging
import os
import sys
import time
from contextlib import asynccontextmanager

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402

from apps.api import models  # noqa: E402
from apps.api.config import get_settings  # noqa: E402
from apps.api.database import Base, SessionLocal, engine  # noqa: E402
from apps.api.routers import (adaptations, auth, experiments, instruments, jobs, knowledge, projects,  # noqa: E402
                             psychometrics, training)
from apps.api.security import hash_password  # noqa: E402
from apps.api.services import get_ai  # noqa: E402
from packages.ingestion.extractor import IngestionError  # noqa: E402
from packages.llm.base import ProviderError, ProviderUnsupported  # noqa: E402
from packages.psychometrics.engine import PsychometricError  # noqa: E402

VERSION = "2.0.0"
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("indopsyche")


def _bootstrap(settings) -> None:
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
            if not db.scalar(select(func.count(models.User.id))):
                db.add(models.User(email=settings.bootstrap_admin_email.lower(), full_name="Administrator",
                                   hashed_password=hash_password(settings.bootstrap_admin_password),
                                   role=models.Role.ADMIN))
                db.commit()
                log.info("Bootstrap administrator created: %s", settings.bootstrap_admin_email)
        get_ai().load_knowledge_documents(db)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_for_production()
    _bootstrap(settings)
    ai = get_ai()
    log.info("IndoPsyche Adapt %s started (env=%s, llm=%s, translator=%s, embeddings=%s, kb_docs=%d)", VERSION,
             settings.environment, settings.llm_provider, ai.translator.name, settings.embedding_model or "off",
             len(ai.kb.corpus))
    worker = None
    if settings.run_job_worker:
        from apps.api.jobs import JobWorker
        worker = JobWorker(settings.job_poll_seconds)
        worker.start()
    yield
    if worker:
        worker.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="IndoPsyche Adapt API",
        description="Evidence-grounded, human-validated agentic AI platform for the cross-cultural adaptation and "
                    "psychometric validation of psychological assessment instruments in India. AI outputs are "
                    "research candidates, not clinically validated instruments.",
        version=VERSION, lifespan=lifespan,
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url=None,
    )
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/api"):
            response.headers.setdefault("Cache-Control", "no-store")
            log.info("%s %s %d %.0fms", request.method, request.url.path, response.status_code,
                     (time.perf_counter() - start) * 1000)
        return response

    @app.exception_handler(ProviderUnsupported)
    async def _unsupported(_: Request, exc: ProviderUnsupported):
        return JSONResponse(status_code=422, content={"detail": str(exc), "code": "provider_unsupported"})

    @app.exception_handler(ProviderError)
    async def _provider(_: Request, exc: ProviderError):
        log.error("LLM provider error: %s", exc)
        return JSONResponse(status_code=502, content={"detail": str(exc), "code": "provider_error"})

    @app.exception_handler(IngestionError)
    async def _ingest(_: Request, exc: IngestionError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(PsychometricError)
    async def _psy(_: Request, exc: PsychometricError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/api/health", tags=["system"])
    def health():
        db_ok = True
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        ai = get_ai()
        return {"status": "ok" if db_ok else "degraded", "service": "IndoPsyche Adapt API", "version": VERSION,
                "database": "ok" if db_ok else "unavailable", "kb_documents": len(ai.kb.corpus),
                "registration_open": settings.allow_registration, **ai.status()}

    for r in (auth, projects, instruments, adaptations, jobs, knowledge, psychometrics, experiments, training):
        app.include_router(r.router)

    if settings.static_dir and os.path.isdir(settings.static_dir):
        _mount_spa(app, settings.static_dir)
    return app


def _mount_spa(app: FastAPI, static_dir: str) -> None:
    """Serve the built React app from the API process (single-container hosting)."""
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    assets = os.path.join(static_dir, "assets")
    if os.path.isdir(assets):
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    index = os.path.join(static_dir, "index.html")
    root = os.path.realpath(static_dir)

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        candidate = os.path.realpath(os.path.join(root, path))
        if path and candidate.startswith(root + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


app = create_app()
