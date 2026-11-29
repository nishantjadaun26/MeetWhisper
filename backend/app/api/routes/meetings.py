import asyncio
import os
import mimetypes
from typing import List, Optional
from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    File,
    Form,
    HTTPException,
    Request,
    status
)
from fastapi.responses import StreamingResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.limiter import limiter
from app.db.session import get_db
from app.db.models import Meeting, Job, User, TranscriptSegment, MeetingAnalysis
from app.schemas.meeting import (
    MeetingResponse,
    MeetingDetailResponse,
    MeetingTitleUpdateRequest,
    SpeakerRenameRequest,
    TranscriptSegmentUpdateRequest,
    TranscriptSegmentResponse,
    MeetingAnalysisUpdateRequest,
    MeetingAnalysisResponse,
)
from app.services.storage import storage_service, sanitize_filename
from app.services.audio import (
    is_supported_audio_extension,
    verify_media_file_content,
    get_audio_duration_seconds,
    range_requests_response_generator
)
from app.config import get_settings

router = APIRouter()
settings = get_settings()


async def _get_owned_meeting(
    meeting_id: str,
    user_id: str,
    db: AsyncSession,
    with_details: bool = False,
) -> Meeting:
    stmt = select(Meeting).where(
        Meeting.id == meeting_id,
        Meeting.user_id == user_id,
        Meeting.is_hidden == False,  # noqa: E712
    )
    if with_details:
        stmt = stmt.options(
            selectinload(Meeting.jobs),
            selectinload(Meeting.transcript_segments),
            selectinload(Meeting.topic_segments),
            selectinload(Meeting.analysis),
        )
    else:
        stmt = stmt.options(selectinload(Meeting.jobs))

    res = await db.execute(stmt)
    meeting = res.scalar_one_or_none()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


@router.post("/upload", status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
async def upload_meeting(
    request: Request,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    output_mode: Optional[str] = Form("both"),  # 'flowchart' | 'notes' | 'both'
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file has no filename")

    safe_name = sanitize_filename(file.filename)
    if not is_supported_audio_extension(safe_name):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{safe_name}'. Allowed: mp3, wav, m4a, mp4, webm, mov, mkv, avi, ogg, flac, aac"
        )

    # Check per-user file count and storage quota
    quota_stmt = select(
        func.count(Meeting.id),
        func.coalesce(func.sum(Meeting.file_size_bytes), 0),
    ).where(Meeting.user_id == current_user.id, Meeting.is_hidden == False)  # noqa: E712
    quota_res = await db.execute(quota_stmt)
    file_count, used_bytes = quota_res.one()

    if file_count >= settings.MAX_USER_FILES:
        raise HTTPException(
            status_code=403,
            detail=f"File count limit reached ({settings.MAX_USER_FILES} recordings). Please delete old recordings first.",
        )

    max_user_bytes = settings.MAX_USER_STORAGE_MB * 1024 * 1024
    if used_bytes >= max_user_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Storage quota exceeded ({settings.MAX_USER_STORAGE_MB} MB).",
        )

    # Save to disk
    default_title = os.path.splitext(safe_name)[0].replace("_", " ").title()
    meeting_title = title.strip()[:255] if title and title.strip() else default_title
    mime = file.content_type or mimetypes.guess_type(safe_name)[0] or "audio/mpeg"
    meeting = Meeting(
        user_id=current_user.id,
        title=meeting_title,
        filename=safe_name,
        file_path="",
        file_size_bytes=0,
        mime_type=mime,
        duration_seconds=0.0,
    )
    db.add(meeting)
    await db.flush()

    try:
        saved_path, file_size = await storage_service.save_uploaded_file(file, meeting.id)
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")

    # Check max upload size and total user quota after streaming to disk
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file_size > max_bytes:
        storage_service.delete_meeting_files(meeting.id)
        await db.rollback()
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB}MB"
        )

    if used_bytes + file_size > max_user_bytes:
        storage_service.delete_meeting_files(meeting.id)
        await db.rollback()
        raise HTTPException(
            status_code=413,
            detail=f"Upload would exceed your {settings.MAX_USER_STORAGE_MB} MB storage quota."
        )

    # Verify content via magic bytes / ffprobe
    is_valid_media, media_msg = await asyncio.to_thread(verify_media_file_content, saved_path, safe_name)
    if not is_valid_media:
        storage_service.delete_meeting_files(meeting.id)
        await db.rollback()
        raise HTTPException(status_code=400, detail=media_msg)

    duration = await asyncio.to_thread(get_audio_duration_seconds, saved_path)
    stored_locator = storage_service.persist_local_file(saved_path, meeting.id, safe_name)
    meeting.file_path = stored_locator
    meeting.file_size_bytes = file_size
    meeting.duration_seconds = duration

    # Create Initial Job
    mode = (output_mode or "both").lower()
    if mode not in ("flowchart", "notes", "both"):
        mode = "both"

    job = Job(
        meeting_id=meeting.id,
        status="queued",
        progress_percent=0,
        stage_message=f"Job queued for processing ({mode} mode)"
    )
    db.add(job)
    await db.commit()
    await db.refresh(meeting)
    await db.refresh(job)

    # Trigger processing pipeline hook
    from app.worker.pipeline import trigger_meeting_processing
    trigger_meeting_processing(job.id, meeting.id, output_mode=mode)

    return {
        "meeting_id": meeting.id,
        "job_id": job.id,
        "title": meeting.title,
        "filename": meeting.filename,
        "file_size_bytes": meeting.file_size_bytes,
        "duration_seconds": meeting.duration_seconds,
        "output_mode": mode,
        "status": job.status
    }


@router.post("/{meeting_id}/generate")
async def generate_artifact_on_demand(
    meeting_id: str,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Allows generating flowchart, notes, or both on-demand after upload.
    """
    meeting = await _get_owned_meeting(meeting_id, current_user.id, db)
    mode = body.get("mode", "both")
    if mode not in ("flowchart", "notes", "both"):
        mode = "both"

    job = Job(
        meeting_id=meeting.id,
        status="queued",
        progress_percent=0,
        stage_message=f"Generating {mode}..."
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    from app.worker.pipeline import trigger_meeting_processing
    trigger_meeting_processing(job.id, meeting.id, output_mode=mode)

    return {"job_id": job.id, "meeting_id": meeting_id, "mode": mode}


@router.get("", response_model=List[MeetingResponse])
async def list_meetings(
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    stmt = (
        select(Meeting)
        .where(Meeting.user_id == current_user.id, Meeting.is_hidden == False)  # noqa: E712
        .options(selectinload(Meeting.jobs))
        .order_by(desc(Meeting.created_at))
        .offset(safe_offset)
        .limit(safe_limit)
    )
    result = await db.execute(stmt)
    meetings = result.scalars().all()

    response = []
    for m in meetings:
        latest_job = sorted(m.jobs, key=lambda j: j.created_at, reverse=True)[0] if m.jobs else None
        response.append(
            MeetingResponse(
                id=m.id,
                title=m.title,
                filename=m.filename,
                file_size_bytes=m.file_size_bytes,
                mime_type=m.mime_type,
                duration_seconds=m.duration_seconds,
                created_at=m.created_at,
                updated_at=m.updated_at,
                status=latest_job.status if latest_job else "completed",
                progress_percent=latest_job.progress_percent if latest_job else 100
            )
        )
    return response


@router.get("/{meeting_id}", response_model=MeetingDetailResponse)
async def get_meeting(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    meeting = await _get_owned_meeting(meeting_id, current_user.id, db, with_details=True)
    latest_job = sorted(meeting.jobs, key=lambda j: j.created_at, reverse=True)[0] if meeting.jobs else None

    return MeetingDetailResponse(
        id=meeting.id,
        title=meeting.title,
        filename=meeting.filename,
        file_size_bytes=meeting.file_size_bytes,
        mime_type=meeting.mime_type,
        duration_seconds=meeting.duration_seconds,
        normalized_audio_path=meeting.normalized_audio_path,
        speaker_map_json=meeting.speaker_map_json or {},
        created_at=meeting.created_at,
        updated_at=meeting.updated_at,
        status=latest_job.status if latest_job else "completed",
        progress_percent=latest_job.progress_percent if latest_job else 100,
        transcript_segments=meeting.transcript_segments,
        topic_segments=meeting.topic_segments,
        analysis=meeting.analysis
    )


@router.post("/bulk-delete", status_code=status.HTTP_200_OK)
async def bulk_delete_meetings(
    payload: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ids = payload.get("meeting_ids") or []
    if not isinstance(ids, list):
        raise HTTPException(status_code=400, detail="meeting_ids must be a list")
    deleted = 0
    for mid in ids:
        res = await db.execute(
            select(Meeting).where(
                Meeting.id == mid,
                Meeting.user_id == current_user.id,
                Meeting.is_hidden == False,  # noqa: E712
            )
        )
        m = res.scalar_one_or_none()
        if m:
            storage_service.delete_meeting_files(m.id)
            await db.delete(m)
            deleted += 1
    await db.commit()
    return {"deleted": deleted}


@router.patch("/{meeting_id}", response_model=MeetingResponse)
async def update_meeting_title(
    meeting_id: str,
    payload: MeetingTitleUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    meeting = await _get_owned_meeting(meeting_id, current_user.id, db)
    meeting.title = payload.title.strip()
    await db.commit()
    await db.refresh(meeting)
    return meeting


@router.patch("/{meeting_id}/speakers")
async def rename_meeting_speakers(
    meeting_id: str,
    payload: SpeakerRenameRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Persist speaker rename mapping and propagate it across transcript, summary, action items, and graph nodes."""
    meeting = await _get_owned_meeting(meeting_id, current_user.id, db)
    clean_map = {k.strip(): v.strip() for k, v in payload.mapping.items() if k.strip() and v.strip()}
    if not clean_map:
        raise HTTPException(status_code=400, detail="Speaker mapping cannot be empty")

    existing_map = dict(meeting.speaker_map_json or {})
    existing_map.update(clean_map)
    meeting.speaker_map_json = existing_map

    def _map_name(name: Optional[str]) -> Optional[str]:
        if not name:
            return name
        return clean_map.get(name, name)

    segs_res = await db.execute(select(TranscriptSegment).where(TranscriptSegment.meeting_id == meeting_id))
    for seg in segs_res.scalars().all():
        if seg.speaker in clean_map:
            seg.speaker = clean_map[seg.speaker]

    analysis_res = await db.execute(select(MeetingAnalysis).where(MeetingAnalysis.meeting_id == meeting_id))
    analysis = analysis_res.scalar_one_or_none()
    if analysis:
        if isinstance(analysis.decisions_json, list):
            analysis.decisions_json = [
                {**d, "speaker": _map_name(d.get("speaker"))} if isinstance(d, dict) else d
                for d in analysis.decisions_json
            ]
        if isinstance(analysis.action_items_json, list):
            analysis.action_items_json = [
                {**a, "owner": _map_name(a.get("owner"))} if isinstance(a, dict) else a
                for a in analysis.action_items_json
            ]
        if isinstance(analysis.open_questions_json, list):
            analysis.open_questions_json = [
                {**q, "raised_by": _map_name(q.get("raised_by"))} if isinstance(q, dict) else q
                for q in analysis.open_questions_json
            ]
        if isinstance(analysis.graph_json, dict):
            nodes = analysis.graph_json.get("nodes", [])
            updated_nodes = []
            for n in nodes:
                if isinstance(n, dict):
                    n_copy = dict(n)
                    if n_copy.get("speaker") in clean_map:
                        n_copy["speaker"] = clean_map[n_copy["speaker"]]
                    label = n_copy.get("label", "")
                    for old_spk, new_spk in clean_map.items():
                        if old_spk in label:
                            label = label.replace(old_spk, new_spk)
                    n_copy["label"] = label
                    updated_nodes.append(n_copy)
                else:
                    updated_nodes.append(n)
            analysis.graph_json = {**analysis.graph_json, "nodes": updated_nodes}

    await db.commit()
    return {"status": "ok", "speaker_map_json": existing_map}


@router.patch("/{meeting_id}/segments/{segment_id}", response_model=TranscriptSegmentResponse)
async def update_transcript_segment(
    meeting_id: str,
    segment_id: str,
    payload: TranscriptSegmentUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _get_owned_meeting(meeting_id, current_user.id, db)
    res = await db.execute(
        select(TranscriptSegment).where(
            TranscriptSegment.id == segment_id,
            TranscriptSegment.meeting_id == meeting_id,
        )
    )
    segment = res.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Transcript segment not found")

    segment.text = payload.text.strip()
    segment.is_edited = True
    await db.commit()
    await db.refresh(segment)
    return segment


@router.patch("/{meeting_id}/analysis", response_model=MeetingAnalysisResponse)
async def update_meeting_analysis(
    meeting_id: str,
    payload: MeetingAnalysisUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _get_owned_meeting(meeting_id, current_user.id, db)
    res = await db.execute(
        select(MeetingAnalysis).where(MeetingAnalysis.meeting_id == meeting_id)
    )
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Meeting analysis not found")

    edited = dict(analysis.edited_fields_json or {})
    if payload.executive_summary is not None:
        analysis.executive_summary = payload.executive_summary.strip()
        edited["executive_summary"] = True
    if payload.decisions_json is not None:
        analysis.decisions_json = payload.decisions_json
        edited["decisions_json"] = True
    if payload.action_items_json is not None:
        analysis.action_items_json = payload.action_items_json
        edited["action_items_json"] = True
    if payload.open_questions_json is not None:
        analysis.open_questions_json = payload.open_questions_json
        edited["open_questions_json"] = True

    analysis.edited_fields_json = edited
    await db.commit()
    await db.refresh(analysis)
    return analysis


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meeting(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    meeting = await _get_owned_meeting(meeting_id, current_user.id, db)

    storage_service.delete_meeting_files(meeting_id)
    await db.delete(meeting)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{meeting_id}/audio")
async def stream_meeting_audio(
    meeting_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Streams audio/video with HTTP Range header support for scrubbing in audio waveforms.
    """
    meeting = await _get_owned_meeting(meeting_id, current_user.id, db)
    if not meeting.file_path or not storage_service.file_exists(meeting.file_path):
        raise HTTPException(status_code=404, detail="Audio file not found")

    file_locator = meeting.file_path
    file_size = storage_service.get_file_size(file_locator)
    mime_type = meeting.mime_type or "audio/mpeg"

    range_header = request.headers.get("range")
    if not range_header:
        headers = {
            "Content-Length": str(file_size),
            "Accept-Ranges": "bytes",
            "Content-Type": mime_type,
        }
        return StreamingResponse(
            storage_service.iter_range(file_locator, 0, file_size - 1),
            headers=headers,
            status_code=status.HTTP_200_OK
        )

    # Partial Range Request
    try:
        range_val = range_header.strip().lower()
        if not range_val.startswith("bytes="):
            raise ValueError("Invalid range prefix")

        parts = range_val.replace("bytes=", "").split("-")
        start = int(parts[0]) if parts[0] else 0
        end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1

        if start >= file_size or end >= file_size or start > end:
            return Response(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                headers={"Content-Range": f"bytes */{file_size}"}
            )

        content_length = end - start + 1
        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(content_length),
            "Content-Type": mime_type,
        }

        return StreamingResponse(
            storage_service.iter_range(file_locator, start, end),
            headers=headers,
            status_code=status.HTTP_206_PARTIAL_CONTENT
        )
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Range header")
