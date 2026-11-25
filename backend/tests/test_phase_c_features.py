import io
import pytest
from httpx import AsyncClient

DUMMY_WAV = (
    b"RIFF\x24\x00\x00\x00WAVEfmt "
    b"\x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00"
    b"data\x00\x00\x00\x00"
)


async def _register(client: AsyncClient, email: str) -> dict:
    client.cookies.clear()
    res = await client.post(
        "/api/auth/register",
        json={"email": email, "full_name": "Phase C User", "password": "Password123!"},
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_share_link_lifecycle_and_privacy(client: AsyncClient):
    headers = await _register(client, "share_owner@meetwhisper.dev")
    files = {"file": ("share.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    up = await client.post("/api/meetings/upload", files=files, data={"title": "Shared Sync"}, headers=headers)
    assert up.status_code == 201
    meeting_id = up.json()["meeting_id"]

    # Create share link without audio
    s_res = await client.post(
        f"/api/meetings/{meeting_id}/share",
        json={"include_audio": False, "expires_in_hours": 24},
        headers=headers,
    )
    assert s_res.status_code == 201
    token = s_res.json()["token"]

    # Public read succeeds and never exposes owner email
    pub = await client.get(f"/api/share/{token}")
    assert pub.status_code == 200
    assert pub.json()["title"] == "Shared Sync"
    assert "share_owner@meetwhisper.dev" not in pub.text
    assert "user_id" not in pub.json()

    # Audio is blocked when include_audio=False
    assert (await client.get(f"/api/share/{token}/audio")).status_code == 403

    # Revoke share link
    rev = await client.delete(f"/api/meetings/{meeting_id}/share", headers=headers)
    assert rev.status_code == 204
    assert (await client.get(f"/api/share/{token}")).status_code == 404


@pytest.mark.asyncio
async def test_bulk_delete_meetings_scoped_to_user(client: AsyncClient):
    headers_a = await _register(client, "bulk_a@meetwhisper.dev")
    headers_b = await _register(client, "bulk_b@meetwhisper.dev")

    files1 = {"file": ("b1.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    up1 = await client.post("/api/meetings/upload", files=files1, headers=headers_a)
    m1 = up1.json()["meeting_id"]

    # User B cannot bulk-delete User A's meeting
    b_del = await client.post("/api/meetings/bulk-delete", json={"meeting_ids": [m1]}, headers=headers_b)
    assert b_del.status_code == 200
    assert b_del.json()["deleted"] == 0

    # User A can bulk-delete
    a_del = await client.post("/api/meetings/bulk-delete", json={"meeting_ids": [m1]}, headers=headers_a)
    assert a_del.status_code == 200
    assert a_del.json()["deleted"] == 1


@pytest.mark.asyncio
async def test_webhook_ssrf_protection(client: AsyncClient):
    headers = await _register(client, "ssrf@meetwhisper.dev")

    for bad_url in ("http://127.0.0.1:8080/hook", "http://169.254.169.254/latest/meta-data"):
        res = await client.put("/api/auth/webhook", json={"webhook_url": bad_url}, headers=headers)
        assert res.status_code == 400


@pytest.mark.asyncio
async def test_usage_and_billing_disabled_by_default(client: AsyncClient):
    headers = await _register(client, "usage@meetwhisper.dev")
    u_res = await client.get("/api/billing/usage", headers=headers)
    assert u_res.status_code == 200
    assert u_res.json()["plan"] == "free"
    assert u_res.json()["billing_enabled"] is False

    c_res = await client.post(
        "/api/billing/checkout",
        json={"success_url": "http://localhost:5173/settings", "cancel_url": "http://localhost:5173/settings"},
        headers=headers,
    )
    assert c_res.status_code == 503
