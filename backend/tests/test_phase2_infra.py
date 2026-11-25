import io
from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import get_settings
from app.db.models import Job, Meeting
from app.services.retention import cleanup_expired_meetings
from app.worker.pipeline import trigger_meeting_processing

DUMMY_WAV = (
    b"RIFF\x24\x00\x00\x00WAVEfmt "
    b"\x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00"
    b"data\x00\x00\x00\x00"
)


@pytest.mark.asyncio
async def test_readiness_endpoint(client: AsyncClient):
    res = await client.get("/api/ready")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ready"
    assert data["checks"]["database"] == "ok"
    assert data["checks"]["storage"] == "ok"


@pytest.mark.asyncio
async def test_job_cancel_endpoint_and_ownership(client: AsyncClient, db_session):
    client.cookies.clear()
    reg_a = await client.post(
        "/api/auth/register",
        json={"email": "cancel_a@meetwhisper.dev", "full_name": "Cancel A", "password": "Password123!"},
    )
    a_headers = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}
    client.cookies.clear()

    reg_b = await client.post(
        "/api/auth/register",
        json={"email": "cancel_b@meetwhisper.dev", "full_name": "Cancel B", "password": "Password123!"},
    )
    b_headers = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
    client.cookies.clear()

    # Create a queued job directly in DB for User A's meeting
    meeting = Meeting(
        user_id=reg_a.json()["user"]["id"],
        title="Cancellable Job Meeting",
        filename="cancel.wav",
        file_path="",
        file_size_bytes=0,
        mime_type="audio/wav",
        duration_seconds=10.0,
    )
    db_session.add(meeting)
    await db_session.flush()
    job = Job(meeting_id=meeting.id, status="queued", progress_percent=0, stage_message="Queued")
    db_session.add(job)
    await db_session.commit()

    # User B cannot cancel User A's job
    other = await client.post(f"/api/jobs/{job.id}/cancel", headers=b_headers)
    assert other.status_code == 404

    # User A can cancel
    ok = await client.post(f"/api/jobs/{job.id}/cancel", headers=a_headers)
    assert ok.status_code == 200
    assert ok.json()["status"] == "cancelled"

    # Cancelling again returns 400
    again = await client.post(f"/api/jobs/{job.id}/cancel", headers=a_headers)
    assert again.status_code == 400


@pytest.mark.asyncio
async def test_delete_my_account_and_all_data(client: AsyncClient):
    client.cookies.clear()
    reg = await client.post(
        "/api/auth/register",
        json={"email": "delete_me@meetwhisper.dev", "full_name": "Delete Me", "password": "Password123!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    client.cookies.clear()

    files = {"file": ("to_delete.wav", io.BytesIO(DUMMY_WAV), "audio/wav")}
    up = await client.post("/api/meetings/upload", files=files, headers=headers)
    assert up.status_code == 201
    meeting_id = up.json()["meeting_id"]

    del_res = await client.delete("/api/auth/me", headers=headers)
    assert del_res.status_code == 200

    # Account & meetings are gone
    me_res = await client.get("/api/auth/me", headers=headers)
    assert me_res.status_code == 401
    m_res = await client.get(f"/api/meetings/{meeting_id}", headers=headers)
    assert m_res.status_code == 401


@pytest.mark.asyncio
async def test_retention_cleanup(db_session):
    settings = get_settings()
    old_retention = settings.RETENTION_DAYS
    settings.RETENTION_DAYS = 7
    try:
        old_m = Meeting(
            title="Old Meeting",
            filename="old.wav",
            file_path="",
            file_size_bytes=0,
            mime_type="audio/wav",
            duration_seconds=5.0,
            created_at=datetime.now(timezone.utc) - timedelta(days=10),
        )
        new_m = Meeting(
            title="Recent Meeting",
            filename="new.wav",
            file_path="",
            file_size_bytes=0,
            mime_type="audio/wav",
            duration_seconds=5.0,
            created_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
        db_session.add_all([old_m, new_m])
        await db_session.commit()

        deleted = await cleanup_expired_meetings(db_session)
        assert deleted == 1

        remaining = (await db_session.execute(select(Meeting))).scalars().all()
        assert len(remaining) == 1
        assert remaining[0].title == "Recent Meeting"
    finally:
        settings.RETENTION_DAYS = old_retention


def test_celery_default_dispatch_when_inline_false(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "INLINE_PROCESSING", False)
    called = {}

    from app.worker import tasks
    monkeypatch.setattr(
        tasks.process_meeting_task,
        "delay",
        lambda jid, mid, mode="both": called.update({"job_id": jid, "meeting_id": mid, "mode": mode}),
    )

    trigger_meeting_processing("j1", "m1", "notes")
    assert called == {"job_id": "j1", "meeting_id": "m1", "mode": "notes"}
