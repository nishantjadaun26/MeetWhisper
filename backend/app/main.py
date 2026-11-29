import hmac
import os
import time
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.deps import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.api.router import api_router
from app.config import get_settings
from app.core.limiter import limiter
from app.core.logging import configure_logging, init_sentry, request_id_ctx
from app.db.base import Base
from app.db.migrate_legacy import migrate_unowned_meetings
from app.db.session import AsyncSessionLocal, engine
from app.services.retention import cleanup_expired_meetings
from app.services.storage import storage_service

settings = get_settings()
configure_logging()
init_sentry()

_CSRF_EXEMPT_PATHS = {
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/google",
    "/api/auth/forgot-password",
    "/api/auth/reset-password",
    "/api/auth/verify-email",
}


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.1f}"
            return response
        finally:
            request_id_ctx.reset(token)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: https:; media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' https://accounts.google.com; "
            "connect-src 'self' https://accounts.google.com;",
        )
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api/"):
            if request.url.path not in _CSRF_EXEMPT_PATHS:
                has_auth_cookie = bool(
                    request.cookies.get(ACCESS_COOKIE_NAME)
                    or request.cookies.get(REFRESH_COOKIE_NAME)
                )
                has_bearer = request.headers.get("authorization", "").lower().startswith("bearer ")
                if has_auth_cookie and not has_bearer:
                    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
                    csrf_header = request.headers.get("x-csrf-token", "")
                    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
                        return JSONResponse(
                            status_code=403,
                            content={"detail": "CSRF token missing or invalid"},
                        )
        return await call_next(request)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_production_settings()
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    # Ensure all tables exist on startup (safe/idempotent for both SQLite and fresh PostgreSQL)
    async with engine.begin() as conn:
        if "postgresql" in str(engine.url):
            from sqlalchemy import text
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        await migrate_unowned_meetings(db)
        await cleanup_expired_meetings(db)

    yield

    await engine.dispose()


app = FastAPI(
    title="MeetWhisper API",
    description="Speech Intelligence, Speaker Diarization, and Interactive Flowchart & Mind Map Generation",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(RequestIDMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CSRFMiddleware)

# Tighten CORS: never allow wildcard origins when credentials are enabled
def _normalize_origin(origin: str) -> str:
    cleaned = origin.strip().rstrip("/")
    if not cleaned or cleaned == "*":
        return cleaned
    if "://" not in cleaned:
        scheme = "http" if cleaned.startswith(("localhost", "127.0.0.1")) else "https"
        cleaned = f"{scheme}://{cleaned}"
    return cleaned


allowed_origins = [
    o for o in (_normalize_origin(item) for item in settings.cors_origins_list) if o and o != "*"
]
frontend_origin = _normalize_origin(settings.FRONTEND_URL)
if frontend_origin and frontend_origin != "*" and frontend_origin not in allowed_origins:
    allowed_origins.append(frontend_origin)
if not allowed_origins:
    allowed_origins = ["http://localhost:5173"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Range"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length", "Content-Type", "X-Request-ID"],
)

# Mount API routes
app.include_router(api_router, prefix="/api")


@app.get("/api/health", tags=["Health"])
async def health_check():
    """Liveness probe."""
    return {
        "status": "ok",
        "service": "MeetWhisper API",
        "transcriber": settings.TRANSCRIBER_ENGINE,
        "llm_provider": settings.LLM_PROVIDER,
        "mock_mode": settings.is_mock_mode,
        "diarization_enabled": bool(settings.ENABLE_DIARIZATION and settings.HF_TOKEN),
    }


@app.get("/api/ready", tags=["Health"])
async def readiness_check():
    """Readiness probe verifying database, storage, and Redis connectivity."""
    checks = {"database": "error", "storage": "error", "redis": "skipped"}
    ready = True

    try:
        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {exc}"
        ready = False

    if storage_service.health_check():
        checks["storage"] = "ok"
    else:
        checks["storage"] = "error"
        ready = False

    if settings.REDIS_URL and (settings.is_production or not settings.INLINE_PROCESSING):
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=1.0)
            await client.ping()
            await client.aclose()
            checks["redis"] = "ok"
        except Exception as exc:
            checks["redis"] = f"error: {exc}"
            if settings.is_production:
                ready = False

    status_code = 200 if ready else 503
    return JSONResponse(
        status_code=status_code,
        content={"status": "ready" if ready else "degraded", "checks": checks},
    )
