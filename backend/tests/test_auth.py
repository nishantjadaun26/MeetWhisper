import io
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import Settings
from app.core.security import generate_secure_token, hash_token
from app.db.models import AuthToken, User

DUMMY_WAV = (
    b"RIFF\x24\x00\x00\x00WAVEfmt "
    b"\x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00"
    b"data\x00\x00\x00\x00"
)


@pytest.mark.asyncio
async def test_auth_register_login_me_flow(client: AsyncClient):
    client.cookies.clear()
    # Register
    reg_res = await client.post(
        "/api/auth/register",
        json={
            "email": "alice@meetwhisper.dev",
            "full_name": "Alice Smith",
            "password": "password123",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert "access_token" in reg_data
    assert reg_data["user"]["email"] == "alice@meetwhisper.dev"
    assert "mw_access_token" in client.cookies
    assert "mw_csrf_token" in client.cookies
    token = reg_data["access_token"]

    # Duplicate email returns 409
    dup_res = await client.post(
        "/api/auth/register",
        json={
            "email": "alice@meetwhisper.dev",
            "full_name": "Alice Duplicate",
            "password": "password123",
        },
    )
    assert dup_res.status_code == 409

    # Protected /me with cookie works
    me_cookie = await client.get("/api/auth/me")
    assert me_cookie.status_code == 200
    assert me_cookie.json()["full_name"] == "Alice Smith"

    # Protected /me without cookie or token returns 401
    client.cookies.clear()
    unauth_res = await client.get("/api/auth/me")
    assert unauth_res.status_code == 401

    # Protected /me with Bearer token works
    me_res = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Alice Smith"

    # Login with valid credentials
    login_res = await client.post(
        "/api/auth/login",
        json={"email": "alice@meetwhisper.dev", "password": "password123"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

    # Login with wrong password returns 401
    bad_login = await client.post(
        "/api/auth/login",
        json={"email": "alice@meetwhisper.dev", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401


@pytest.mark.asyncio
async def test_csrf_protection_and_refresh_rotation(client: AsyncClient):
    client.cookies.clear()
    await client.post(
        "/api/auth/register",
        json={
            "email": "csrf@meetwhisper.dev",
            "full_name": "CSRF Tester",
            "password": "password123",
        },
    )
    old_refresh = client.cookies.get("mw_refresh_token")
    csrf_token = client.cookies.get("mw_csrf_token")
    assert old_refresh and csrf_token

    # Refresh without X-CSRF-Token header must be rejected with 403
    no_csrf = await client.post("/api/auth/refresh")
    assert no_csrf.status_code == 403

    # Refresh with valid X-CSRF-Token rotates refresh token
    ok_refresh = await client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf_token})
    assert ok_refresh.status_code == 200
    new_refresh = client.cookies.get("mw_refresh_token")
    assert new_refresh and new_refresh != old_refresh

    # Reusing the old refresh token must fail (with the current CSRF token)
    rotated_csrf = client.cookies.get("mw_csrf_token")
    client.cookies.set("mw_refresh_token", old_refresh)
    reuse = await client.post("/api/auth/refresh", headers={"X-CSRF-Token": rotated_csrf})
    assert reuse.status_code == 401


@pytest.mark.asyncio
async def test_legacy_pbkdf2_rehash_on_login(client: AsyncClient, db_session):
    from app.core.security import _b64url_encode
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", b"legacyPass99", salt, 100_000)
    legacy_hash = f"pbkdf2_sha256$100000${_b64url_encode(salt)}${_b64url_encode(dk)}"

    user = User(
        email="legacy@meetwhisper.dev",
        full_name="Legacy User",
        hashed_password=legacy_hash,
        auth_provider="local",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    client.cookies.clear()
    res = await client.post(
        "/api/auth/login",
        json={"email": "legacy@meetwhisper.dev", "password": "legacyPass99"},
    )
    assert res.status_code == 200

    await db_session.refresh(user)
    assert user.hashed_password.startswith("$argon2id$")


@pytest.mark.asyncio
async def test_email_verification_and_password_reset(client: AsyncClient, db_session):
    client.cookies.clear()
    reg = await client.post(
        "/api/auth/register",
        json={
            "email": "verify@meetwhisper.dev",
            "full_name": "Verify User",
            "password": "OldPassword123!",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]

    # Create explicit verification token & verify
    raw_verify = generate_secure_token()
    db_session.add(
        AuthToken(
            user_id=user_id,
            purpose="verify_email",
            token_hash=hash_token(raw_verify),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    await db_session.commit()

    v_res = await client.post("/api/auth/verify-email", json={"token": raw_verify})
    assert v_res.status_code == 200

    # Token is single-use
    v_reuse = await client.post("/api/auth/verify-email", json={"token": raw_verify})
    assert v_reuse.status_code == 400

    u_res = await db_session.execute(select(User).where(User.id == user_id))
    assert u_res.scalar_one().email_verified is True

    # Password reset flow
    raw_reset = generate_secure_token()
    db_session.add(
        AuthToken(
            user_id=user_id,
            purpose="reset_password",
            token_hash=hash_token(raw_reset),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    await db_session.commit()

    r_res = await client.post(
        "/api/auth/reset-password",
        json={"token": raw_reset, "new_password": "NewPassword456!"},
    )
    assert r_res.status_code == 200

    # Login with new password succeeds
    login_new = await client.post(
        "/api/auth/login",
        json={"email": "verify@meetwhisper.dev", "password": "NewPassword456!"},
    )
    assert login_new.status_code == 200


@pytest.mark.asyncio
async def test_cross_user_meeting_isolation(client: AsyncClient):
    client.cookies.clear()
    a_reg = await client.post(
        "/api/auth/register",
        json={"email": "usera@meetwhisper.dev", "full_name": "User A", "password": "Password123!"},
    )
    a_headers = {"Authorization": f"Bearer {a_reg.json()['access_token']}"}
    client.cookies.clear()

    b_reg = await client.post(
        "/api/auth/register",
        json={"email": "userb@meetwhisper.dev", "full_name": "User B", "password": "Password123!"},
    )
    b_headers = {"Authorization": f"Bearer {b_reg.json()['access_token']}"}
    client.cookies.clear()

    # User A uploads a meeting
    files = {"file": ("secret_a.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    up = await client.post(
        "/api/meetings/upload",
        files=files,
        data={"title": "User A Private Board Meeting"},
        headers=a_headers,
    )
    assert up.status_code == 201
    meeting_id = up.json()["meeting_id"]
    job_id = up.json()["job_id"]

    # User B cannot read, stream, generate, delete, check job, or search User A's meeting
    assert (await client.get(f"/api/meetings/{meeting_id}", headers=b_headers)).status_code == 404
    assert (await client.get(f"/api/meetings/{meeting_id}/audio", headers=b_headers)).status_code == 404
    assert (
        await client.post(
            f"/api/meetings/{meeting_id}/generate",
            json={"mode": "notes"},
            headers=b_headers,
        )
    ).status_code == 404
    assert (await client.delete(f"/api/meetings/{meeting_id}", headers=b_headers)).status_code == 404
    assert (await client.get(f"/api/jobs/{job_id}", headers=b_headers)).status_code == 404

    search_b = await client.get("/api/search?q=Private", headers=b_headers)
    assert search_b.status_code == 200
    assert search_b.json()["results"] == []


def test_production_config_guardrails():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="short",
            TRANSCRIBER_ENGINE="groq",
            GROQ_API_KEY="gsk_test",
            LLM_PROVIDER="gemini",
            GEMINI_API_KEY="gem_test",
        ).validate_production_settings()

    with pytest.raises(RuntimeError, match="TRANSCRIBER_ENGINE"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a" * 40,
            TRANSCRIBER_ENGINE="mock",
            LLM_PROVIDER="gemini",
            GEMINI_API_KEY="gem_test",
        ).validate_production_settings()

    with pytest.raises(RuntimeError, match="LLM_PROVIDER"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a" * 40,
            TRANSCRIBER_ENGINE="groq",
            GROQ_API_KEY="gsk_test",
            LLM_PROVIDER="mock",
        ).validate_production_settings()

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a" * 40,
            TRANSCRIBER_ENGINE="groq",
            GROQ_API_KEY="gsk_test",
            LLM_PROVIDER="gemini",
            GEMINI_API_KEY="",
        ).validate_production_settings()


@pytest.mark.asyncio
async def test_auth_providers_and_invalid_google_token(client: AsyncClient):
    prov_res = await client.get("/api/auth/providers")
    assert prov_res.status_code == 200
    data = prov_res.json()
    assert "google_enabled" in data

    bad_google = await client.post(
        "/api/auth/google",
        json={"id_token": "invalid.google.token.payload"},
    )
    assert bad_google.status_code in (401, 502)
