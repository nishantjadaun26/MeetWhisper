from datetime import datetime, timedelta, timezone
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_user,
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    CSRF_COOKIE_NAME,
)
from app.config import get_settings
from app.core.limiter import limiter
from app.core.security import (
    hash_password,
    verify_password,
    password_needs_rehash,
    create_access_token,
    generate_secure_token,
    hash_token,
)
from app.db.models import User, RefreshToken, AuthToken
from app.db.session import get_db
from app.schemas.auth import (
    UserRegisterRequest,
    UserLoginRequest,
    GoogleAuthRequest,
    VerifyEmailRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserResponse,
    TokenResponse,
)
from app.services.email import get_email_sender

router = APIRouter()
settings = get_settings()


async def _issue_session_cookies(
    response: Response,
    user: User,
    db: AsyncSession,
) -> str:
    """Create short-lived access JWT, rotate/store refresh token, and set httpOnly + CSRF cookies."""
    access_token = create_access_token({"sub": user.id, "email": user.email})
    raw_refresh = generate_secure_token(32)
    csrf_token = generate_secure_token(24)

    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(rt)
    await db.commit()

    secure = settings.is_cookie_secure
    samesite = "none" if secure else "lax"
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/api/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite=samesite,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/",
    )
    return access_token


def _clear_session_cookies(response: Response) -> None:
    secure = settings.is_cookie_secure
    samesite = "none" if secure else "lax"
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/", secure=secure, samesite=samesite)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth", secure=secure, samesite=samesite)
    response.delete_cookie(CSRF_COOKIE_NAME, path="/", secure=secure, samesite=samesite)


async def _create_and_send_auth_token(
    user: User,
    purpose: str,
    expires_hours: int,
    db: AsyncSession,
) -> None:
    raw_token = generate_secure_token(32)
    record = AuthToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        purpose=purpose,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=expires_hours),
    )
    db.add(record)
    await db.commit()

    email_sender = get_email_sender()
    base = settings.FRONTEND_URL.rstrip("/")
    if purpose == "verify_email":
        link = f"{base}/?verify_token={raw_token}"
        await email_sender.send_email(
            user.email,
            "Verify your MeetWhisper email",
            f"Hi {user.full_name},\n\nVerify your email by opening:\n{link}\n\nThis link expires in {expires_hours} hours.",
        )
    else:
        link = f"{base}/?reset_token={raw_token}"
        await email_sender.send_email(
            user.email,
            "Reset your MeetWhisper password",
            f"Hi {user.full_name},\n\nReset your password by opening:\n{link}\n\nThis link expires in {expires_hours} hour(s).",
        )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def register_user(
    request: Request,
    response: Response,
    payload: UserRegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create a new user account, send verification email, and issue session cookies."""
    stmt = select(User).where(User.email == payload.email)
    res = await db.execute(stmt)
    if res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        auth_provider="local",
        email_verified=False,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    await _create_and_send_auth_token(user, "verify_email", 24, db)
    token = await _issue_session_cookies(response, user, db)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse)
@limiter.limit("15/minute")
async def login_user(
    request: Request,
    response: Response,
    payload: UserLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate an existing user, rehash legacy PBKDF2 passwords to Argon2id, and set cookies."""
    stmt = select(User).where(User.email == payload.email)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account uses Google Sign-In. Please continue with Google.",
        )

    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    # Transparently upgrade legacy PBKDF2-SHA256 hashes to Argon2id
    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(payload.password)
        await db.commit()
        await db.refresh(user)

    token = await _issue_session_cookies(response, user, db)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/refresh", response_model=TokenResponse)
async def refresh_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Rotate refresh token and issue a fresh short-lived access token."""
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token missing")

    token_hash = hash_token(raw_refresh)
    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    res = await db.execute(stmt)
    rt = res.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    expires_at = rt.expires_at.replace(tzinfo=timezone.utc) if rt and rt.expires_at.tzinfo is None else (rt.expires_at if rt else now)
    if not rt or rt.revoked or expires_at < now:
        _clear_session_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    user_res = await db.execute(select(User).where(User.id == rt.user_id))
    user = user_res.scalar_one_or_none()
    if not user or not user.is_active:
        _clear_session_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    # Revoke used refresh token (rotation)
    rt.revoked = True
    await db.commit()

    token = await _issue_session_cookies(response, user, db)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated user profile."""
    return UserResponse.model_validate(current_user)


@router.delete("/me", status_code=status.HTTP_200_OK)
async def delete_my_account(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Permanently delete the current user's account, recordings, transcripts, and tokens."""
    from app.db.models import Meeting
    from app.services.storage import storage_service

    meetings_res = await db.execute(select(Meeting).where(Meeting.user_id == current_user.id))
    for meeting in meetings_res.scalars().all():
        storage_service.delete_meeting_files(meeting.id)
        await db.delete(meeting)

    await db.delete(current_user)
    await db.commit()
    _clear_session_cookies(response)
    return {"status": "ok", "message": "Account and all associated data permanently deleted"}


@router.put("/webhook")
async def update_webhook_settings(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services.webhook import validate_webhook_url
    url = (payload.get("webhook_url") or "").strip()
    secret = (payload.get("webhook_secret") or "").strip() or None
    if url:
        try:
            url = validate_webhook_url(url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        current_user.webhook_url = url
        current_user.webhook_secret = secret
    else:
        current_user.webhook_url = None
        current_user.webhook_secret = None
    await db.commit()
    return {"status": "ok", "webhook_url": current_user.webhook_url}


@router.post("/logout")
async def logout_user(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """Revoke active refresh token and clear session cookies."""
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        token_hash = hash_token(raw_refresh)
        await db.execute(
            update(RefreshToken).where(RefreshToken.token_hash == token_hash).values(revoked=True)
        )
        await db.commit()
    _clear_session_cookies(response)
    return {"status": "ok", "message": "Logged out successfully"}


@router.post("/verify-email")
async def verify_email(
    payload: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
):
    """Consume a single-use email verification token."""
    token_hash = hash_token(payload.token)
    stmt = select(AuthToken).where(
        AuthToken.token_hash == token_hash,
        AuthToken.purpose == "verify_email",
    )
    res = await db.execute(stmt)
    record = res.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    exp = record.expires_at.replace(tzinfo=timezone.utc) if record and record.expires_at.tzinfo is None else (record.expires_at if record else now)
    if not record or record.used_at is not None or exp < now:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")

    user_res = await db.execute(select(User).where(User.id == record.user_id))
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    record.used_at = now
    user.email_verified = True
    await db.commit()
    return {"status": "ok", "message": "Email verified successfully"}


@router.post("/resend-verification")
@limiter.limit("5/minute")
async def resend_verification(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.email_verified:
        return {"status": "ok", "message": "Email is already verified"}
    await _create_and_send_auth_token(current_user, "verify_email", 24, db)
    return {"status": "ok", "message": "Verification email sent"}


@router.post("/forgot-password")
@limiter.limit("5/minute")
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Always returns 200 to prevent email enumeration; sends reset token if account exists."""
    stmt = select(User).where(User.email == payload.email)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if user and user.is_active:
        await _create_and_send_auth_token(user, "reset_password", 1, db)
    return {
        "status": "ok",
        "message": "If an account with that email exists, a password reset link has been sent.",
    }


@router.post("/reset-password")
@limiter.limit("10/minute")
async def reset_password(
    request: Request,
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Consume a single-use password reset token, update password with Argon2id, and revoke refresh tokens."""
    token_hash = hash_token(payload.token)
    stmt = select(AuthToken).where(
        AuthToken.token_hash == token_hash,
        AuthToken.purpose == "reset_password",
    )
    res = await db.execute(stmt)
    record = res.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    exp = record.expires_at.replace(tzinfo=timezone.utc) if record and record.expires_at.tzinfo is None else (record.expires_at if record else now)
    if not record or record.used_at is not None or exp < now:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token")

    user_res = await db.execute(select(User).where(User.id == record.user_id))
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    record.used_at = now
    user.hashed_password = hash_password(payload.new_password)
    await db.execute(
        update(RefreshToken).where(RefreshToken.user_id == user.id).values(revoked=True)
    )
    await db.commit()
    return {"status": "ok", "message": "Password reset successfully"}


@router.get("/providers")
async def get_auth_providers():
    """Return enabled OAuth provider configuration for the frontend."""
    return {
        "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
        "google_client_id": settings.GOOGLE_CLIENT_ID or None,
    }


@router.post("/google", response_model=TokenResponse)
@limiter.limit("15/minute")
async def google_login(
    request: Request,
    response: Response,
    payload: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Verify a Google Identity Services ID token and sign in or create the user."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": payload.id_token},
            )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach Google authentication servers",
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Google credential")

    info = resp.json()
    if settings.GOOGLE_CLIENT_ID and info.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google token audience mismatch")

    if str(info.get("email_verified", "")).lower() != "true" or not info.get("email"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google account email is not verified")

    email = info["email"].strip().lower()
    sub = info.get("sub")
    full_name = info.get("name") or email.split("@")[0]
    avatar_url = info.get("picture")

    stmt = select(User).where(
        or_(User.google_sub == sub, User.email == email) if sub else (User.email == email)
    )
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()

    if not user:
        user = User(
            email=email,
            full_name=full_name,
            hashed_password=None,
            auth_provider="google",
            google_sub=sub,
            avatar_url=avatar_url,
            email_verified=True,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    else:
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")
        if sub and not user.google_sub:
            user.google_sub = sub
        if avatar_url and not user.avatar_url:
            user.avatar_url = avatar_url
        user.email_verified = True
        await db.commit()
        await db.refresh(user)

    token = await _issue_session_cookies(response, user, db)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))
