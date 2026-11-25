import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.models import Meeting, MeetingAnalysis, TopicSegment, TranscriptSegment


async def _register_user(client: AsyncClient, email: str, name: str) -> tuple[str, dict]:
    client.cookies.clear()
    res = await client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "Password123!"},
    )
    assert res.status_code == 201
    data = res.json()
    client.cookies.clear()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


async def _seed_meeting_with_analysis(db_session, user_id: str, title: str = "Q4 Architecture Review"):
    meeting = Meeting(
        user_id=user_id,
        title=title,
        filename="arch.wav",
        file_path="",
        file_size_bytes=0,
        mime_type="audio/wav",
        duration_seconds=120.0,
    )
    db_session.add(meeting)
    await db_session.flush()

    seg = TranscriptSegment(
        meeting_id=meeting.id,
        speaker="SPEAKER_A",
        start_time=10.0,
        end_time=24.0,
        text="We decided to standardize on PostgreSQL 16 with pgvector for embeddings.",
        segment_order=0,
    )
    topic = TopicSegment(
        meeting_id=meeting.id,
        title="Database Standardization",
        summary="Team agreed to standardize on PostgreSQL 16 with pgvector for vector embeddings.",
        start_time=10.0,
        end_time=24.0,
        segment_order=0,
    )
    analysis = MeetingAnalysis(
        meeting_id=meeting.id,
        executive_summary="The team standardized on PostgreSQL 16.",
        decisions_json=[
            {
                "statement": "Use PostgreSQL 16 with pgvector",
                "context": "Vector search and relational data in one store",
                "speaker": "SPEAKER_A",
                "timestamp_start": 10.0,
                "timestamp_end": 24.0,
            }
        ],
        action_items_json=[
            {
                "task": "Configure WAL shipping to S3",
                "owner": "SPEAKER_A",
                "deadline": "Thursday",
                "timestamp_start": 30.0,
                "timestamp_end": 40.0,
                "completed": False,
            }
        ],
        open_questions_json=[
            {
                "question": "What is our target disaster recovery RPO?",
                "raised_by": "SPEAKER_A",
                "timestamp_start": 45.0,
                "timestamp_end": 55.0,
            }
        ],
        topics_json=[],
        graph_type="flowchart",
        graph_json={
            "nodes": [
                {
                    "id": "n1",
                    "label": "SPEAKER_A: Standardize on pgvector",
                    "node_type": "decision",
                    "timestamp_start": 10.0,
                    "timestamp_end": 24.0,
                    "speaker": "SPEAKER_A",
                }
            ],
            "edges": [],
        },
        validation_attempts=1,
    )
    db_session.add_all([seg, topic, analysis])
    await db_session.commit()
    return meeting, seg, topic, analysis


@pytest.mark.asyncio
async def test_speaker_rename_persists_across_artifacts(client: AsyncClient, db_session):
    user_id, headers = await _register_user(client, "spk@meetwhisper.dev", "Speaker Owner")
    meeting, seg, _, _ = await _seed_meeting_with_analysis(db_session, user_id)

    res = await client.patch(
        f"/api/meetings/{meeting.id}/speakers",
        json={"mapping": {"SPEAKER_A": "Priya"}},
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["speaker_map_json"]["SPEAKER_A"] == "Priya"

    detail = (await client.get(f"/api/meetings/{meeting.id}", headers=headers)).json()
    assert detail["speaker_map_json"]["SPEAKER_A"] == "Priya"
    assert detail["transcript_segments"][0]["speaker"] == "Priya"
    assert detail["analysis"]["decisions_json"][0]["speaker"] == "Priya"
    assert detail["analysis"]["action_items_json"][0]["owner"] == "Priya"
    assert detail["analysis"]["open_questions_json"][0]["raised_by"] == "Priya"
    assert detail["analysis"]["graph_json"]["nodes"][0]["speaker"] == "Priya"
    assert "Priya" in detail["analysis"]["graph_json"]["nodes"][0]["label"]


@pytest.mark.asyncio
async def test_editable_outputs_preserve_timestamps_and_mark_edited(client: AsyncClient, db_session):
    user_id, headers = await _register_user(client, "edit@meetwhisper.dev", "Editor")
    _, other_headers = await _register_user(client, "other_edit@meetwhisper.dev", "Other")
    meeting, seg, _, _ = await _seed_meeting_with_analysis(db_session, user_id)

    # Other user cannot edit
    assert (
        await client.patch(f"/api/meetings/{meeting.id}", json={"title": "Hacked"}, headers=other_headers)
    ).status_code == 404

    # Edit title
    t_res = await client.patch(f"/api/meetings/{meeting.id}", json={"title": "Renamed Review"}, headers=headers)
    assert t_res.status_code == 200
    assert t_res.json()["title"] == "Renamed Review"

    # Edit transcript segment text (keeps start_time / end_time)
    s_res = await client.patch(
        f"/api/meetings/{meeting.id}/segments/{seg.id}",
        json={"text": "Updated transcript text about PostgreSQL 16."},
        headers=headers,
    )
    assert s_res.status_code == 200
    s_data = s_res.json()
    assert s_data["is_edited"] is True
    assert s_data["start_time"] == 10.0
    assert s_data["end_time"] == 24.0

    # Edit analysis summary & action items
    a_res = await client.patch(
        f"/api/meetings/{meeting.id}/analysis",
        json={
            "executive_summary": "Edited summary.",
            "action_items_json": [
                {
                    "task": "Configure WAL shipping to S3",
                    "owner": "Priya",
                    "deadline": "Friday",
                    "timestamp_start": 30.0,
                    "timestamp_end": 40.0,
                    "completed": True,
                }
            ],
        },
        headers=headers,
    )
    assert a_res.status_code == 200
    a_data = a_res.json()
    assert a_data["executive_summary"] == "Edited summary."
    assert a_data["edited_fields_json"]["executive_summary"] is True
    assert a_data["edited_fields_json"]["action_items_json"] is True
    assert a_data["action_items_json"][0]["completed"] is True
    assert a_data["action_items_json"][0]["timestamp_start"] == 30.0


@pytest.mark.asyncio
async def test_ask_rag_single_global_isolation_and_unknown_guard(client: AsyncClient, db_session):
    user_a, headers_a = await _register_user(client, "rag_a@meetwhisper.dev", "RAG A")
    user_b, headers_b = await _register_user(client, "rag_b@meetwhisper.dev", "RAG B")

    meeting_a, _, _, _ = await _seed_meeting_with_analysis(db_session, user_a, "A's Postgres Meeting")

    # Single-meeting ask returns grounded answer with citation
    ask_ok = await client.post(
        f"/api/meetings/{meeting_a.id}/ask",
        json={"question": "What database did we standardize on with pgvector?"},
        headers=headers_a,
    )
    assert ask_ok.status_code == 200
    data_ok = ask_ok.json()
    assert "PostgreSQL" in data_ok["answer"]
    assert len(data_ok["citations"]) >= 1
    assert data_ok["citations"][0]["start_time"] == 10.0

    # Unrelated question must say it doesn't know
    ask_unknown = await client.post(
        f"/api/meetings/{meeting_a.id}/ask",
        json={"question": "What was the catering lunch budget for Tokyo?"},
        headers=headers_a,
    )
    assert ask_unknown.status_code == 200
    assert "don't know" in ask_unknown.json()["answer"].lower()
    assert ask_unknown.json()["citations"] == []

    # User B cannot ask User A's meeting (404) and global /api/ask does not leak User A's data
    assert (
        await client.post(
            f"/api/meetings/{meeting_a.id}/ask",
            json={"question": "PostgreSQL"},
            headers=headers_b,
        )
    ).status_code == 404

    global_b = await client.post(
        "/api/ask",
        json={"question": "PostgreSQL pgvector"},
        headers=headers_b,
    )
    assert global_b.status_code == 200
    assert "don't know" in global_b.json()["answer"].lower()
    assert global_b.json()["citations"] == []

    # Streaming SSE response works
    stream_res = await client.post(
        f"/api/meetings/{meeting_a.id}/ask",
        json={"question": "What database did we standardize on?", "stream": True},
        headers=headers_a,
    )
    assert stream_res.status_code == 200
    assert "event: citations" in stream_res.text
    assert "event: token" in stream_res.text
    assert "event: done" in stream_res.text
