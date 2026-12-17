import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "Yapay Zekâ Destekli Kariyer Gelişim Platformu API"
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://kariyer:kariyer_secret@postgres:5432/kariyer_db",
    )
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/0")
    celery_broker_url: str = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/1")
    celery_result_backend: str = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/2")
    llm_provider: str = os.getenv("LLM_PROVIDER", "heuristic")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_embedding_model: str = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    gemini_llm_model: str = os.getenv("GEMINI_LLM_MODEL", "gemini-3.5-flash-lite")
    gemini_fallback_llm_model: str = os.getenv("GEMINI_FALLBACK_LLM_MODEL", "gemini-4-hydrogen")
    embedding_provider: str = os.getenv("EMBEDDING_PROVIDER", "auto")
    freemium_submission_limit: int = int(os.getenv("FREEMIUM_SUBMISSION_LIMIT", "3"))
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "kariyer-ai-dev-secret-change-in-prod")
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    use_inmemory_fallback: bool = os.getenv("USE_INMEMORY_FALLBACK", "true").lower() == "true"
    use_celery: bool = os.getenv("USE_CELERY", "false").lower() == "true"
    embedding_dim: int = 384


settings = Settings()
