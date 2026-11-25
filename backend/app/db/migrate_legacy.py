import logging
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import Meeting, User

settings = get_settings()

logger = logging.getLogger("meetwhisper.migrate_legacy")


async def migrate_unowned_meetings(db: AsyncSession) -> int:
    """
    Ensure legacy meetings with user_id IS NULL are never exposed globally.
    If LEGACY_OWNER_EMAIL is set and matches an existing user, assign them to that user.
    Otherwise, mark them hidden (is_hidden=True).
    Returns the number of rows updated.
    """
    unowned_check = await db.execute(
        select(Meeting.id).where(Meeting.user_id.is_(None), Meeting.is_hidden.is_(False))
    )
    unowned_ids = [row[0] for row in unowned_check.all()]
    if not unowned_ids:
        return 0

    owner_email = (getattr(settings, "LEGACY_OWNER_EMAIL", "") or "").strip().lower()
    if owner_email:
        user_res = await db.execute(select(User).where(User.email == owner_email))
        owner = user_res.scalar_one_or_none()
        if owner:
            await db.execute(
                update(Meeting)
                .where(Meeting.id.in_(unowned_ids))
                .values(user_id=owner.id, is_hidden=False)
            )
            await db.commit()
            logger.info("Assigned %d legacy unowned meetings to %s", len(unowned_ids), owner_email)
            return len(unowned_ids)
        logger.warning("LEGACY_OWNER_EMAIL=%s not found; hiding %d legacy meetings", owner_email, len(unowned_ids))

    await db.execute(
        update(Meeting)
        .where(Meeting.id.in_(unowned_ids))
        .values(is_hidden=True)
    )
    await db.commit()
    logger.info("Marked %d legacy unowned meetings as hidden", len(unowned_ids))
    return len(unowned_ids)
