import asyncio
import logging
from datetime import datetime, timezone
from app.config import get_settings

settings = get_settings()
logger = logging.getLogger("meetwhisper.celery")

try:
    from celery import Celery
    from celery.signals import worker_ready

    celery = Celery(
        "meetwhisper_tasks",
        broker=settings.REDIS_URL,
        backend=settings.REDIS_URL,
    )

    celery.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
        task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
    )

    @worker_ready.connect
    def recover_orphaned_jobs(**kwargs):
        """Mark any in-progress jobs left behind by a crashed worker as failed."""
        async def _mark_orphaned():
            from sqlalchemy import select
            from app.db.session import AsyncSessionLocal
            from app.db.models import Job

            active_statuses = ("queued", "normalizing", "transcribing", "chunking", "extracting", "extracting_graph")
            async with AsyncSessionLocal() as db:
                res = await db.execute(select(Job).where(Job.status.in_(active_statuses)))
                orphaned = res.scalars().all()
                if not orphaned:
                    return
                now = datetime.now(timezone.utc)
                for job in orphaned:
                    job.status = "failed"
                    job.stage_message = "Worker restarted before job completed"
                    job.error_message = "Worker restarted while job was in progress. Please retry."
                    job.completed_at = now
                await db.commit()
                logger.warning("Marked %d orphaned in-progress jobs as failed on worker startup", len(orphaned))

        try:
            asyncio.run(_mark_orphaned())
        except Exception as exc:
            logger.error("Failed to recover orphaned jobs on worker startup: %s", exc)

except ImportError:
    # Graceful fallback when celery is not installed in local environment
    class MockCelery:
        def task(self, *args, **kwargs):
            def decorator(fn):
                fn.delay = fn
                return fn
            return decorator

    celery = MockCelery()
