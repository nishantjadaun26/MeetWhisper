import os
import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Meeting, Job
from app.db.session import AsyncSessionLocal
from app.worker.pipeline import execute_processing_pipeline


@pytest.mark.asyncio
async def test_execute_processing_pipeline(db_session):
    test_file = "./uploads/test_pipeline_meeting.wav"
    os.makedirs("./uploads", exist_ok=True)
    with open(test_file, "wb") as f:
        f.write(b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00")

    async with AsyncSessionLocal() as session:
        meeting = Meeting(
            title="Sample Architecture Review",
            filename="test_pipeline_meeting.wav",
            file_path=test_file,
            file_size_bytes=len(test_file),
            mime_type="audio/wav",
            duration_seconds=66.0
        )
        session.add(meeting)
        await session.flush()

        job = Job(
            meeting_id=meeting.id,
            status="queued",
            progress_percent=0,
            stage_message="Queued"
        )
        session.add(job)
        await session.commit()
        meeting_id = meeting.id
        job_id = job.id

    # Execute full pipeline
    await execute_processing_pipeline(job_id, meeting_id)

    # Check outcomes with fresh session
    async with AsyncSessionLocal() as session:
        stmt = (
            select(Meeting)
            .where(Meeting.id == meeting_id)
            .options(
                selectinload(Meeting.jobs),
                selectinload(Meeting.transcript_segments),
                selectinload(Meeting.topic_segments),
                selectinload(Meeting.analysis)
            )
        )
        res = await session.execute(stmt)
        m = res.scalar_one()

        # Verify job completed
        assert m.jobs[0].status == "completed"
        assert m.jobs[0].progress_percent == 100

        # Verify transcript segments
        assert len(m.transcript_segments) > 0
        assert m.transcript_segments[0].speaker != ""

        # Verify topic segments
        assert len(m.topic_segments) > 0

        # Verify analysis & graph
        assert m.analysis is not None
        assert len(m.analysis.decisions_json) > 0
        assert len(m.analysis.action_items_json) > 0
        assert len(m.analysis.graph_json["nodes"]) > 0
        assert len(m.analysis.graph_json["edges"]) > 0


@pytest.mark.asyncio
async def test_silent_video_uses_gemini_multimodal_fallback(db_session, monkeypatch):
    test_video = "./uploads/test_silent_demo.mp4"
    os.makedirs("./uploads", exist_ok=True)
    # Minimal MP4 ftyp header
    with open(test_video, "wb") as f:
        f.write(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")

    async with AsyncSessionLocal() as session:
        meeting = Meeting(
            title="Silent Product Demo Video",
            filename="test_silent_demo.mp4",
            file_path=test_video,
            file_size_bytes=os.path.getsize(test_video),
            mime_type="video/mp4",
            duration_seconds=20.0,
        )
        session.add(meeting)
        await session.flush()

        job = Job(
            meeting_id=meeting.id,
            status="queued",
            progress_percent=0,
            stage_message="Queued",
        )
        session.add(job)
        await session.commit()
        meeting_id = meeting.id
        job_id = job.id

    from app.ml.models import TranscriptResult
    from app.ml.transcriber import BaseTranscriber
    from app.ml.llm_provider import GeminiProvider
    from app.worker import pipeline as pipeline_mod

    class SilentTranscriber(BaseTranscriber):
        async def transcribe(self, audio_path: str, title=None):
            return TranscriptResult(text="", language="en", duration=20.0, segments=[])

    async def fake_generate_json_from_video(self, video_path, mime_type, prompt, system_prompt=None):
        if "Break down the entire video" in prompt:
            return {
                "segments": [
                    {
                        "speaker": "Visual Scene",
                        "start_time": 0.0,
                        "end_time": 10.0,
                        "text": "User opens dashboard and clicks Upload Recording button.",
                    },
                    {
                        "speaker": "Visual Scene",
                        "start_time": 10.0,
                        "end_time": 20.0,
                        "text": "Processing finishes and displays summary and decision flowchart.",
                    },
                ]
            }
        return {
            "executive_summary": "The video demonstrates uploading a recording and generating a summary and flowchart.",
            "decisions": [
                {
                    "statement": "Use automated video scene analysis for recordings without narration",
                    "context": "Ensures visual demos still produce structured outputs",
                    "speaker": "Visual Scene",
                    "timestamp_start": 0.0,
                    "timestamp_end": 10.0,
                }
            ],
            "action_items": [
                {
                    "task": "Verify generated flowchart nodes against video timestamps",
                    "owner": "Reviewer",
                    "deadline": None,
                    "timestamp_start": 10.0,
                    "timestamp_end": 20.0,
                }
            ],
            "open_questions": [],
            "topic_segments": [
                {
                    "title": "Upload Workflow",
                    "summary": "Demonstrates opening the dashboard and uploading media.",
                    "timestamp_start": 0.0,
                    "timestamp_end": 10.0,
                },
                {
                    "title": "Results Review",
                    "summary": "Shows generated summary and visual flowchart.",
                    "timestamp_start": 10.0,
                    "timestamp_end": 20.0,
                },
            ],
            "graph_type": "flowchart",
            "graph": {
                "nodes": [
                    {
                        "id": "node_1",
                        "label": "Open Upload Modal",
                        "node_type": "topic",
                        "timestamp_start": 0.0,
                        "timestamp_end": 10.0,
                    },
                    {
                        "id": "node_2",
                        "label": "Review Summary & Flowchart",
                        "node_type": "milestone",
                        "timestamp_start": 10.0,
                        "timestamp_end": 20.0,
                    },
                ],
                "edges": [
                    {"id": "edge_1_2", "source": "node_1", "target": "node_2", "label": "completes"}
                ],
            },
        }

    monkeypatch.setattr(pipeline_mod.settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(pipeline_mod.settings, "GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setattr("app.ml.transcriber.get_transcriber", lambda: SilentTranscriber())
    monkeypatch.setattr("app.ml.llm_provider.get_llm_provider", lambda: GeminiProvider())
    monkeypatch.setattr("app.ml.extractor.get_llm_provider", lambda: GeminiProvider())
    monkeypatch.setattr(GeminiProvider, "generate_json_from_video", fake_generate_json_from_video)
    monkeypatch.setattr("app.services.audio.normalize_to_wav", lambda src, dst: (True, "ok"))

    await execute_processing_pipeline(job_id, meeting_id)

    async with AsyncSessionLocal() as session:
        stmt = (
            select(Meeting)
            .where(Meeting.id == meeting_id)
            .options(
                selectinload(Meeting.jobs),
                selectinload(Meeting.transcript_segments),
                selectinload(Meeting.topic_segments),
                selectinload(Meeting.analysis),
            )
        )
        res = await session.execute(stmt)
        m = res.scalar_one()

        assert m.jobs[0].status == "completed"
        assert len(m.transcript_segments) == 2
        assert "Upload Recording" in m.transcript_segments[0].text
        assert m.analysis is not None
        assert "demonstrates uploading" in m.analysis.executive_summary
        assert len(m.analysis.decisions_json) == 1
        assert len(m.analysis.action_items_json) == 1
        assert len(m.analysis.graph_json["nodes"]) == 2
        assert len(m.analysis.graph_json["edges"]) == 1
