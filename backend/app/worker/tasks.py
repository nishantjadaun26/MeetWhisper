import asyncio
import logging
from app.config import get_settings
from app.worker.celery_app import celery
from app.worker.pipeline import JobCancelledError, execute_processing_pipeline

logger = logging.getLogger(__name__)
settings = get_settings()


@celery.task(
    bind=True,
    name="process_meeting_task",
    autoretry_for=(Exception,),
    dont_autoretry_for=(JobCancelledError, ValueError),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=2,
    soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
    time_limit=settings.CELERY_TASK_TIME_LIMIT,
)
def process_meeting_task(self, job_id: str, meeting_id: str, output_mode: str = "both"):
    logger.info(
        "Starting celery task %s for job %s, meeting %s (attempt %s)",
        getattr(self.request, "id", "local"),
        job_id,
        meeting_id,
        getattr(self.request, "retries", 0) + 1,
    )
    try:
        asyncio.run(execute_processing_pipeline(job_id, meeting_id, output_mode=output_mode))
        return {"status": "success", "job_id": job_id}
    except JobCancelledError:
        logger.info("Job %s was cancelled; skipping retry.", job_id)
        return {"status": "cancelled", "job_id": job_id}
    except Exception as e:
        logger.exception("Celery task execution failed for job %s: %s", job_id, e)
        raise e
