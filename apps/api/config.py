"""Runtime configuration, loaded from environment variables (or a .env file)."""
from functools import lru_cache
from typing import Annotated, List, Literal, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="INDOPSYCHE_", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./data/indopsyche.db"
    # Dev/test convenience. In production run `alembic upgrade head` instead (the Docker image does this).
    auto_create_tables: bool = True

    # --- Security ---
    secret_key: str = Field(default="dev-insecure-change-me", min_length=16)
    access_token_expire_minutes: int = 60 * 12
    allow_registration: bool = True
    # Comma-separated in env (e.g. "https://a.org,https://b.org"); NoDecode skips JSON parsing.
    cors_origins: Annotated[List[str], NoDecode] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    # Serve the built web UI from the API (single-container deployments, e.g. Hugging Face Spaces)
    static_dir: Optional[str] = None
    max_upload_mb: int = 10

    # --- AI / LLM (all free and local; no paid APIs) ---
    # auto         = Ollama when reachable, otherwise offline (default)
    # offline      = reviewed Hindi templates for GAD-7/PHQ-9 (no downloads; demos and tests)
    # ollama       = any open model served by Ollama (recommended, e.g. gemma3:4b, qwen3:8b)
    # transformers = Hugging Face model run in-process, optionally with a LoRA adapter from training/
    llm_provider: Literal["auto", "offline", "ollama", "transformers"] = "auto"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:4b"
    ollama_num_ctx: int = 4096
    llm_timeout_seconds: float = 300.0
    llm_critic: bool = True  # second LLM pass that judges candidates (blended into the reward)
    hf_model: str = "Qwen/Qwen2.5-1.5B-Instruct"
    hf_adapter_path: Optional[str] = None
    num_candidates: int = Field(default=3, ge=1, le=5)

    # Machine translation: auto (IndicTrans2 -> Opus-MT), indictrans2, opus, none
    translator: Literal["auto", "indictrans2", "opus", "none"] = "auto"
    include_mt_baseline: bool = True

    # Multilingual sentence embeddings for semantic scoring + hybrid retrieval ("" disables)
    embedding_model: Optional[str] = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    # Background job worker for whole-instrument adaptation
    run_job_worker: bool = True
    job_poll_seconds: float = 2.0

    # --- Reward weights (PRD §13) ---
    weight_semantic: float = 0.35
    weight_cultural: float = 0.25
    weight_linguistic: float = 0.20
    weight_psychometric: float = 0.20
    weight_risk: float = 0.30

    # --- Bootstrap admin (created on startup if no users exist) ---
    bootstrap_admin_email: Optional[str] = None
    bootstrap_admin_password: Optional[str] = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            if v.strip().startswith("["):
                import json
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    def validate_for_production(self) -> None:
        if self.environment != "production":
            return
        problems = []
        if self.secret_key.startswith("dev-insecure"):
            problems.append("INDOPSYCHE_SECRET_KEY must be set to a strong random value")
        if "*" in self.cors_origins:
            problems.append("INDOPSYCHE_CORS_ORIGINS must not contain '*' in production")
        if problems:
            raise RuntimeError("Invalid production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
