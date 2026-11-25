import logging
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import Meeting
from app.services.storage import storage_service

logger = logging.getLogger("meetwhisper.retention")
settings = get_settings()


async def cleanup_expired_meetings(db: AsyncSession) -> int:
    """
    Delete meetings (and their stored media files) older than RETENTION_DAYS.
    Returns the number of deleted meetings. No-op when RETENTION_DAYS <= 0.
    """
    retention_days = getattr(settings, "RETENTION_DAYS", 0) or 0
    if retention_days <= 0:
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    res = await db.execute(select(Meeting).where(Meeting.created_at < cutoff))
    expired = res.scalars().all()
    if not expired:
        return 0

    count = 0
    for meeting in expired:
        storage_service.delete_meeting_files(meeting.id)
        await db.delete(meeting)
        count += 1

    await db.commit()
    logger.info("Retention cleanup deleted %d meetings older than %d days", count, retention_days)
    return count
