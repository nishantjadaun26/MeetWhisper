from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_SECRET = "meetwhisper-dev-secret-key-change-in-production-2026"


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_PORT: int = 8000
    FRONTEND_PORT: int = 5173
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # Auth, Cookies & Security
    SECRET_KEY: str = DEFAULT_DEV_SECRET
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: Optional[bool] = None
    GOOGLE_CLIENT_ID: str = ""

    # Email Verification & Password Reset
    EMAIL_BACKEND: str = "console"  # console | smtp
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@meetwhisper.local"

    # Storage & Quotas
    STORAGE_BACKEND: str = "local"  # local | s3
    UPLOAD_DIR: str = "./uploads"
    S3_BUCKET: str = ""
    S3_REGION: str = "us-east-1"
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_PRESIGNED_URL_TTL: int = 3600
    RETENTION_DAYS: int = 0  # 0 = disabled
    MAX_UPLOAD_SIZE_MB: int = 250
    MAX_USER_STORAGE_MB: int = 1024
    MAX_USER_FILES: int = 100
    LEGACY_OWNER_EMAIL: Optional[str] = None

    # Worker & Processing
    INLINE_PROCESSING: bool = False
    CELERY_TASK_SOFT_TIME_LIMIT: int = 900
    CELERY_TASK_TIME_LIMIT: int = 1020
    JOB_TIMEOUT_SECONDS: int = 900

    # Observability
    SENTRY_DSN: str = ""
    LOG_FORMAT: str = "json"  # json | text

    # Billing & Usage Limits
    BILLING_ENABLED: bool = False
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRO_PRICE_ID: str = ""
    FREE_MONTHLY_MINUTES: int = 120
    PRO_MONTHLY_MINUTES: int = 2000

    # Database & Cache
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/meetwhisper"
    TEST_DATABASE_URL: str = "sqlite+aiosqlite:///:memory:"
    REDIS_URL: str = "redis://localhost:6379/0"
    RATE_LIMIT_STORAGE_URI: str = ""

    # ML & Audio
    TRANSCRIBER_ENGINE: str = "faster_whisper"  # faster_whisper | groq | deepgram | mock
    WHISPER_MODEL_SIZE: str = "base"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"
    ENABLE_DIARIZATION: bool = False
    HF_TOKEN: str = ""
    GROQ_API_KEY: str = ""
    DEEPGRAM_API_KEY: str = ""
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # LLM Settings
    LLM_PROVIDER: str = "gemini"  # gemini | openai | ollama | mock
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-flash-lite-latest"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def is_cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.is_production

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_mock_mode(self) -> bool:
        t = self.TRANSCRIBER_ENGINE.lower()
        l = self.LLM_PROVIDER.lower()
        if t == "mock" or l == "mock":
            return True
        if t == "groq" and not self.GROQ_API_KEY:
            return True
        if t == "deepgram" and not self.DEEPGRAM_API_KEY:
            return True
        if l == "gemini" and not self.GEMINI_API_KEY:
            return True
        if l == "openai" and not self.OPENAI_API_KEY:
            return True
        return False

    def validate_production_settings(self) -> None:
        if not self.is_production:
            return

        errors = []
        if self.SECRET_KEY == DEFAULT_DEV_SECRET or len(self.SECRET_KEY) < 32:
            errors.append("SECRET_KEY must be set to a unique value of at least 32 characters in production.")

        if "*" in self.cors_origins_list:
            errors.append("CORS_ORIGINS cannot contain wildcard '*' when credentials are enabled in production.")

        t = self.TRANSCRIBER_ENGINE.lower()
        if t == "mock":
            errors.append("TRANSCRIBER_ENGINE cannot be 'mock' in production.")
        elif t == "groq" and not self.GROQ_API_KEY:
            errors.append("GROQ_API_KEY is required when TRANSCRIBER_ENGINE=groq in production.")
        elif t == "deepgram" and not self.DEEPGRAM_API_KEY:
            errors.append("DEEPGRAM_API_KEY is required when TRANSCRIBER_ENGINE=deepgram in production.")

        l = self.LLM_PROVIDER.lower()
        if l == "mock":
            errors.append("LLM_PROVIDER cannot be 'mock' in production.")
        elif l == "gemini" and not self.GEMINI_API_KEY:
            errors.append("GEMINI_API_KEY is required when LLM_PROVIDER=gemini in production.")
        elif l == "openai" and not self.OPENAI_API_KEY:
            errors.append("OPENAI_API_KEY is required when LLM_PROVIDER=openai in production.")

        if errors:
            raise RuntimeError("Invalid production configuration:\n- " + "\n- ".join(errors))


@lru_cache()
def get_settings() -> Settings:
    return Settings()
