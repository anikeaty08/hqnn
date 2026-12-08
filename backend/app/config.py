"""Settings, read once from the environment. Secrets come from Secrets Manager via IAM in AWS,
never from files committed to the repo."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["local", "test", "staging", "production"] = "local"
    database_url: str = "postgresql+asyncpg://hqnn:hqnn@localhost:5432/hqnn"

    # dev: HS256 tokens, password sign-up plus the passwordless dev sign-in (never in production)
    # local: email + password accounts only, HS256 tokens tied to revocable sessions
    # cognito: tokens from the Cognito user pool (JWKS)
    auth_mode: Literal["dev", "local", "cognito"] = "dev"
    dev_jwt_secret: str = "change-me-dev-only"  # HS256 signing key for dev and local modes
    session_days_remember: int = 30
    session_hours_default: int = 12
    cognito_region: str = "us-east-1"
    cognito_user_pool_id: str = ""
    cognito_app_client_id: str = ""

    storage_backend: Literal["local", "aws"] = "local"
    queue_backend: Literal["local", "redis", "aws"] = "local"
    local_storage_dir: str = "./.data/storage"
    s3_bucket: str = "hqnn-dev"
    sqs_cpu_queue_url: str = ""
    sqs_heavy_queue_url: str = ""
    sqs_retro_queue_url: str = ""
    presign_expiry_seconds: int = 15 * 60
    max_upload_bytes: int = 50 * 1024 * 1024

    openai_api_key: str = ""  # OPENAI_API_KEY; set in the environment or Secrets Manager, never committed
    openai_model: str = "gpt-4.1"
    bedrock_embed_model_id: str = "amazon.titan-embed-text-v2:0"
    embedding_dim: int = 1024
    embedding_backend: Literal["bedrock", "hash"] = "hash"  # "hash" = deterministic offline embedder for dev/tests
    search_provider: Literal["tavily", "brave"] = "tavily"
    tavily_api_key: str = ""
    brave_api_key: str = ""
    ask_max_turns: int = 8
    agent_max_steps: int = 60  # model calls one agent run may make (a plain chat is capped by ask_max_turns)
    agent_max_nudges: int = 3  # times auto mode is sent back to work while its task list still has open items
    agent_runs_at_once: int = 8  # paused runs the server resumes at the same time, across all users

    # long-term memory backend: "native" (built-in extractor) or "mem0" (the mem0 library on our Postgres)
    memory_backend: Literal["native", "mem0"] = "native"
    mem0_llm_model: str = ""  # LiteLLM model id for mem0's fact extraction; empty = OPENAI_MODEL
    mem0_embedder: Literal["fastembed", "aws_bedrock"] = "fastembed"  # local CPU model, or Titan in AWS
    mem0_embed_model: str = "BAAI/bge-small-en-v1.5"
    mem0_embed_dims: int = 384
    mem0_collection: str = "mem0_memories"
    mem0_history_path: str = "/tmp/mem0_history.db"
    literature_autogrow: bool = True  # papers found by a live PubMed search are added to the RAG index in the background
    prepared_dir: str = "./data/prepared"  # output of `python -m app.ml.cli build`
    platform_admin_emails: str = ""  # comma-separated; the only people who may promote a model for everyone
    registry_dir: str = ""  # model registry root; default <local_storage_dir>/models
    redis_url: str = ""  # local Docker: Redis-backed queues; realtime fan-out stays on Postgres NOTIFY everywhere
    # shared cache (app/core/cache.py): ElastiCache in AWS; empty → REDIS_URL; both empty → per-process memory
    cache_url: str = ""
    cache_ttl_pubchem_s: int = 7 * 24 * 3600  # a compound's structure does not change
    cache_ttl_pubchem_miss_s: int = 3600  # "no such compound": short, PubChem adds names
    cache_ttl_search_s: int = 6 * 3600  # web results go stale
    cache_ttl_prediction_s: int = 30 * 24 * 3600  # keyed by model version, so a new model never reads old entries

    # limits (jobs.md "cost controls")
    inline_validation_rows: int = 5_000
    max_upload_rows: int = 100_000
    chunk_size: int = 500
    max_attempts: int = 3
    per_user_concurrent_jobs: int = 4
    daily_token_cap: int = 500_000  # AI tokens per user per rolling 24 hours (all sources)
    token_cap_overrides: str = ""  # "email=limit,email=limit": a higher (or lower) daily cap for named people
    monthly_token_allowance: int = 0  # AI tokens per user per calendar month; 0 = no monthly allowance (plans not set yet)
    daily_gpu_minutes_cap: int = 120
    daily_quantum_shots_cap: int = 20_000
    api_rate_limit_per_minute: int = 120
    # browser origins allowed to call the API; empty outside local development (the ALB serves one origin)
    cors_origins: list[str] = []
    ws_rate_limit_per_minute: int = 240
    ws_ping_seconds: int = 25
    trash_retention_days: int = 30

    # job alerts by email (app/clients/email.py)
    email_backend: Literal["none", "console", "smtp", "resend", "ses"] = "console"
    email_from: str = "EntangleBio <alerts@entangle.bio>"
    email_min_job_seconds: int = 60  # only jobs that ran at least this long send an email (short ones would be noise)
    app_url: str = "http://localhost:3000"  # links in emails
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    ses_region: str = ""
    resend_api_key: str = ""
    upload_retention_days: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
