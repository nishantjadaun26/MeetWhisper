import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.deps import get_current_user
from app.db.session import get_db, AsyncSessionLocal
from app.db.models import Job, Meeting, User
from app.schemas.job import JobResponse
from app.services.events import job_broadcaster

router = APIRouter()


async def _get_owned_job(job_id: str, user_id: str, db: AsyncSession) -> Job:
    stmt = (
        select(Job)
        .join(Meeting, Job.meeting_id == Meeting.id)
        .where(
            Job.id == job_id,
            Meeting.user_id == user_id,
            Meeting.is_hidden == False,  # noqa: E712
        )
    )
    result = await db.execute(stmt)
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{job_id}", response_model=JobResponse)
async def get_job_status(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await _get_owned_job(job_id, current_user.id, db)


@router.get("/{job_id}/stream")
async def stream_job_progress(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Streams real-time job progress events using Server-Sent Events (SSE) for the owning user.
    """
    job = await _get_owned_job(job_id, current_user.id, db)
    initial_status = {
        "job_id": job.id,
        "status": job.status,
        "progress_percent": job.progress_percent,
        "stage_message": job.stage_message,
        "error_message": job.error_message,
    }

    async def event_generator():
        yield f"event: progress\ndata: {json.dumps(initial_status)}\n\n"
        if initial_status["status"] in ("completed", "failed"):
            return

        async for chunk in job_broadcaster.subscribe(job_id):
            yield chunk

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )
