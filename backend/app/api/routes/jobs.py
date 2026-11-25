import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.api.deps import get_current_user
from app.db.session import get_db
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


@router.post("/{job_id}/cancel", response_model=JobResponse)
async def cancel_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel an in-progress or queued job owned by the current user."""
    job = await _get_owned_job(job_id, current_user.id, db)
    if job.status in ("completed", "failed", "cancelled"):
        raise HTTPException(status_code=400, detail=f"Job cannot be cancelled in '{job.status}' state")

    job.status = "cancelled"
    job.stage_message = "Cancelled by user"
    job.error_message = "Cancelled by user"
    job.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(job)

    if job.celery_task_id:
        try:
            from app.worker.celery_app import celery
            if hasattr(celery, "control"):
                celery.control.revoke(job.celery_task_id, terminate=True, signal="SIGTERM")
        except Exception:
            pass

    await job_broadcaster.broadcast(
        job_id=job.id,
        status="cancelled",
        progress_percent=job.progress_percent,
        stage_message="Cancelled by user",
        error="Cancelled by user",
    )
    return job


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
        if initial_status["status"] in ("completed", "failed", "cancelled"):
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
