import hmac
import os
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
from app.db.base import Base
from app.db.migrate_legacy import migrate_unowned_meetings
from app.db.session import AsyncSessionLocal, engine

settings = get_settings()

_CSRF_EXEMPT_PATHS = {
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/google",
    "/api/auth/forgot-password",
    "/api/auth/reset-password",
    "/api/auth/verify-email",
}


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

    # Ensure SQLite tables exist if running SQLite
    if "sqlite" in str(engine.url):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            res = await conn.execute(text("PRAGMA table_info(meetings)"))
            cols = [row[1] for row in res.fetchall()]
            if "user_id" not in cols:
                await conn.execute(text("ALTER TABLE meetings ADD COLUMN user_id VARCHAR(36)"))
            if "is_hidden" not in cols:
                await conn.execute(text("ALTER TABLE meetings ADD COLUMN is_hidden BOOLEAN NOT NULL DEFAULT 0"))

            user_res = await conn.execute(text("PRAGMA table_info(users)"))
            user_cols = [row[1] for row in user_res.fetchall()]
            if "auth_provider" not in user_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN auth_provider VARCHAR(50) NOT NULL DEFAULT 'local'"))
            if "google_sub" not in user_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN google_sub VARCHAR(255)"))
            if "avatar_url" not in user_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN avatar_url VARCHAR(512)"))
            if "email_verified" not in user_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 0"))

    async with AsyncSessionLocal() as db:
        await migrate_unowned_meetings(db)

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

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CSRFMiddleware)

# Tighten CORS: never allow wildcard origins when credentials are enabled
allowed_origins = [o for o in settings.cors_origins_list if o != "*"]
if not allowed_origins:
    allowed_origins = [settings.FRONTEND_URL]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Range"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length", "Content-Type"],
)

# Mount API routes
app.include_router(api_router, prefix="/api")


@app.get("/api/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "MeetWhisper API",
        "transcriber": settings.TRANSCRIBER_ENGINE,
        "llm_provider": settings.LLM_PROVIDER,
        "mock_mode": settings.is_mock_mode,
    }
