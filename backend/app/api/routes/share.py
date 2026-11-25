import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.limiter import limiter
from app.db.models import Meeting, ShareLink, User
from app.db.session import get_db
from app.services.storage import storage_service

router = APIRouter()


class CreateShareRequest(BaseModel):
    include_audio: bool = False
    expires_in_hours: Optional[int] = Field(None, ge=1, le=24 * 365)


@router.post("/meetings/{meeting_id}/share", status_code=status.HTTP_201_CREATED)
async def create_share_link(
    meeting_id: str,
    payload: CreateShareRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    m_res = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.user_id == current_user.id,
            Meeting.is_hidden == False,  # noqa: E712
        )
    )
    if not m_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Meeting not found")

    expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)
        if payload.expires_in_hours
        else None
    )
    link = ShareLink(
        meeting_id=meeting_id,
        token=secrets.token_urlsafe(32),
        include_audio=payload.include_audio,
        expires_at=expires_at,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    return {
        "token": link.token,
        "include_audio": link.include_audio,
        "expires_at": link.expires_at,
    }


@router.delete("/meetings/{meeting_id}/share", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_share_links(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    m_res = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.user_id == current_user.id,
            Meeting.is_hidden == False,  # noqa: E712
        )
    )
    if not m_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Meeting not found")

    links_res = await db.execute(select(ShareLink).where(ShareLink.meeting_id == meeting_id))
    for link in links_res.scalars().all():
        link.revoked = True
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _get_valid_share_link(token: str, db: AsyncSession) -> ShareLink:
    res = await db.execute(select(ShareLink).where(ShareLink.token == token, ShareLink.revoked == False))  # noqa: E712
    link = res.scalar_one_or_none()
    if not link:
        raise HTTPException(status_code=404, detail="Share link not found or revoked")
    if link.expires_at:
        exp = link.expires_at.replace(tzinfo=timezone.utc) if link.expires_at.tzinfo is None else link.expires_at
        if exp < datetime.now(timezone.utc):
            raise HTTPException(status_code=404, detail="Share link has expired")
    return link


@router.get("/share/{token}")
@limiter.limit("60/minute")
async def get_public_shared_meeting(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
):
    link = await _get_valid_share_link(token, db)
    m_res = await db.execute(
        select(Meeting)
        .where(Meeting.id == link.meeting_id, Meeting.is_hidden == False)  # noqa: E712
        .options(
            selectinload(Meeting.transcript_segments),
            selectinload(Meeting.analysis),
        )
    )
    meeting = m_res.scalar_one_or_none()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")

    # Never expose owner email or user_id
    return {
        "title": meeting.title,
        "duration_seconds": meeting.duration_seconds,
        "detected_language": meeting.detected_language,
        "include_audio": link.include_audio,
        "created_at": meeting.created_at,
        "transcript_segments": [
            {
                "id": s.id,
                "speaker": s.speaker,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "text": s.text,
            }
            for s in meeting.transcript_segments
        ],
        "analysis": {
            "executive_summary": meeting.analysis.executive_summary,
            "decisions_json": meeting.analysis.decisions_json,
            "action_items_json": meeting.analysis.action_items_json,
            "open_questions_json": meeting.analysis.open_questions_json,
            "graph_type": meeting.analysis.graph_type,
            "graph_json": meeting.analysis.graph_json,
        }
        if meeting.analysis
        else None,
    }


@router.get("/share/{token}/audio")
@limiter.limit("60/minute")
async def stream_public_shared_audio(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
):
    link = await _get_valid_share_link(token, db)
    if not link.include_audio:
        raise HTTPException(status_code=403, detail="Audio sharing is disabled for this link")

    m_res = await db.execute(select(Meeting).where(Meeting.id == link.meeting_id))
    meeting = m_res.scalar_one_or_none()
    if not meeting or not meeting.file_path or not storage_service.file_exists(meeting.file_path):
        raise HTTPException(status_code=404, detail="Audio file not found")

    file_size = storage_service.get_file_size(meeting.file_path)
    return StreamingResponse(
        storage_service.iter_range(meeting.file_path, 0, file_size - 1),
        headers={"Content-Length": str(file_size), "Accept-Ranges": "bytes", "Content-Type": meeting.mime_type or "audio/mpeg"},
        status_code=status.HTTP_200_OK,
    )
