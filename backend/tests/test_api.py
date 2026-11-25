import io
import pytest
from httpx import AsyncClient

from app.config import get_settings

DUMMY_WAV = (
    b"RIFF\x24\x00\x00\x00WAVEfmt "
    b"\x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00"
    b"data\x00\x00\x00\x00"
)


async def _register_and_auth_headers(client: AsyncClient, email: str) -> dict:
    client.cookies.clear()
    resp = await client.post(
        "/api/auth/register",
        json={
            "email": email,
            "full_name": "Test User",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "MeetWhisper API"
    assert data["mock_mode"] is True


@pytest.mark.asyncio
async def test_unauthenticated_meeting_endpoints_rejected(client: AsyncClient):
    client.cookies.clear()
    assert (await client.get("/api/meetings")).status_code == 401
    assert (await client.get("/api/search?q=test")).status_code == 401
    files = {"file": ("test.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    assert (await client.post("/api/meetings/upload", files=files)).status_code == 401


@pytest.mark.asyncio
async def test_upload_invalid_file_extension(client: AsyncClient):
    headers = await _register_and_auth_headers(client, "ext@meetwhisper.dev")
    files = {"file": ("document.pdf", b"%PDF-1.4 dummy", "application/pdf")}
    resp = await client.post("/api/meetings/upload", files=files, headers=headers)
    assert resp.status_code == 400
    assert "Unsupported file format" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_upload_spoofed_magic_bytes_rejected(client: AsyncClient):
    headers = await _register_and_auth_headers(client, "spoof@meetwhisper.dev")
    files = {"file": ("fake.wav", b"NOT_A_REAL_WAV_FILE_PAYLOAD", "audio/wav")}
    resp = await client.post("/api/meetings/upload", files=files, headers=headers)
    assert resp.status_code == 400
    assert "valid" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_upload_path_traversal_sanitized(client: AsyncClient):
    headers = await _register_and_auth_headers(client, "traversal@meetwhisper.dev")
    files = {"file": ("../../etc/passwd.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    resp = await client.post("/api/meetings/upload", files=files, headers=headers)
    assert resp.status_code == 201
    meeting_id = resp.json()["meeting_id"]
    detail = await client.get(f"/api/meetings/{meeting_id}", headers=headers)
    assert detail.status_code == 200
    assert ".." not in detail.json()["filename"]
    assert "/" not in detail.json()["filename"]


@pytest.mark.asyncio
async def test_upload_per_user_file_quota(client: AsyncClient, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MAX_USER_FILES", 1)
    headers = await _register_and_auth_headers(client, "quota@meetwhisper.dev")

    files1 = {"file": ("first.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    r1 = await client.post("/api/meetings/upload", files=files1, headers=headers)
    assert r1.status_code == 201

    files2 = {"file": ("second.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    r2 = await client.post("/api/meetings/upload", files=files2, headers=headers)
    assert r2.status_code == 403
    assert "limit" in r2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_meeting_lifecycle_and_audio_streaming(client: AsyncClient):
    headers = await _register_and_auth_headers(client, "lifecycle@meetwhisper.dev")

    # 1. Upload valid dummy WAV audio
    files = {"file": ("test_recording.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    data = {"title": "Sprint 42 Architecture Standup"}

    upload_resp = await client.post("/api/meetings/upload", files=files, data=data, headers=headers)
    assert upload_resp.status_code == 201
    upload_data = upload_resp.json()
    meeting_id = upload_data["meeting_id"]
    job_id = upload_data["job_id"]
    assert upload_data["title"] == "Sprint 42 Architecture Standup"

    # 2. Query Meetings List
    list_resp = await client.get("/api/meetings", headers=headers)
    assert list_resp.status_code == 200
    meetings = list_resp.json()
    assert len(meetings) >= 1
    assert any(m["id"] == meeting_id for m in meetings)

    # 3. Query Meeting Detail
    detail_resp = await client.get(f"/api/meetings/{meeting_id}", headers=headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["id"] == meeting_id
    assert detail["title"] == "Sprint 42 Architecture Standup"

    # 4. Query Job Status
    job_resp = await client.get(f"/api/jobs/{job_id}", headers=headers)
    assert job_resp.status_code == 200
    job = job_resp.json()
    assert job["id"] == job_id
    assert job["meeting_id"] == meeting_id

    # 5. Stream Audio - Full (200 OK)
    audio_full_resp = await client.get(f"/api/meetings/{meeting_id}/audio", headers=headers)
    assert audio_full_resp.status_code == 200
    assert "Accept-Ranges" in audio_full_resp.headers
    assert len(audio_full_resp.content) == len(DUMMY_WAV)

    # 6. Stream Audio - Partial Range Request (206 Partial Content)
    range_headers = {**headers, "Range": "bytes=0-15"}
    audio_range_resp = await client.get(f"/api/meetings/{meeting_id}/audio", headers=range_headers)
    assert audio_range_resp.status_code == 206
    assert audio_range_resp.headers["Content-Range"].startswith("bytes 0-15/")
    assert len(audio_range_resp.content) == 16

    # 7. Search Endpoint
    search_resp = await client.get("/api/search?q=Architecture", headers=headers)
    assert search_resp.status_code == 200
    search_data = search_resp.json()
    assert search_data["query"] == "Architecture"

    # 8. Delete Meeting
    del_resp = await client.delete(f"/api/meetings/{meeting_id}", headers=headers)
    assert del_resp.status_code == 204

    # 9. Verify 404 after deletion
    detail_after_del = await client.get(f"/api/meetings/{meeting_id}", headers=headers)
    assert detail_after_del.status_code == 404
