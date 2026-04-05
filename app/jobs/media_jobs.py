"""Background job functions for media maintenance.

Isolated from service files (Issue 17 fix). Each function creates its own
DB session — they are designed to be called from cron triggers or admin
API endpoints, not within a request-scoped session.
"""

import logging
from datetime import datetime, timedelta
from typing import List
from uuid import UUID

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.media import Media, MediaStatus
from app.models.media_student_link import MediaStudentLink

logger = logging.getLogger(__name__)


async def cleanup_expired_media(batch_size: int = 100) -> dict:
    """
    Delete media that has passed its expires_at date (30-day retention policy).

    For each expired item:
    1. Deletes the file from S3 storage
    2. Removes MediaStudentLink associations
    3. Deletes the media DB record
    """
    from app.core.database import AsyncSessionLocal
    from app.core.storage import storage

    success_count = 0
    failed_count = 0
    deleted_ids: List[str] = []
    errors = []

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Media)
            .where(Media.expires_at <= datetime.utcnow())
            .limit(batch_size)
        )
        expired_media = result.scalars().all()
        logger.info(f"Found {len(expired_media)} expired media items to clean up")

        for media in expired_media:
            try:
                if media.branch_id:
                    try:
                        await storage.delete_file(media.filename, f"branch_{media.branch_id}")
                        logger.info(f"Deleted S3 object: branch_{media.branch_id}/{media.filename}")
                    except Exception as s3_err:
                        logger.warning(f"S3 delete failed for media {media.id}: {s3_err}")
                        # Continue — still remove the DB record

                await session.execute(
                    delete(MediaStudentLink).where(MediaStudentLink.media_id == media.id)
                )
                await session.delete(media)
                await session.commit()

                deleted_ids.append(str(media.id))
                success_count += 1

            except Exception as e:
                await session.rollback()
                logger.error(f"Failed to clean up media {media.id}: {e}")
                errors.append({"media_id": str(media.id), "error": str(e)})
                failed_count += 1

    logger.info(f"Cleanup complete: {success_count} deleted, {failed_count} failed")
    return {
        "success_count": success_count,
        "failed_count": failed_count,
        "deleted_ids": deleted_ids,
        "errors": errors,
        "total_processed": success_count + failed_count,
    }


async def retry_stuck_pending_media(
    max_age_minutes: int = 10,
    batch_size: int = 50,
) -> dict:
    """
    Retry AI processing for media stuck in PENDING status.

    Only retries records older than max_age_minutes to avoid racing
    with actively-running background tasks.
    """
    from app.core.database import AsyncSessionLocal
    from app.services.ai_service import get_ai_service

    cutoff_time = datetime.utcnow() - timedelta(minutes=max_age_minutes)
    success_count = 0
    failed_count = 0
    processed_ids: List[str] = []

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Media)
            .where(Media.status == MediaStatus.PENDING, Media.created_at < cutoff_time)
            .order_by(Media.created_at.asc())
            .limit(batch_size)
        )
        stuck_media = result.scalars().all()
        logger.info(f"Found {len(stuck_media)} stuck PENDING media items to retry")

        for media in stuck_media:
            try:
                service = get_ai_service(session)
                success = await service.process_media(media.id)
                if success:
                    success_count += 1
                else:
                    failed_count += 1
                processed_ids.append(str(media.id))
            except Exception as e:
                logger.error(f"Retry failed for media {media.id}: {e}")
                failed_count += 1
                processed_ids.append(str(media.id))

    logger.info(f"Retry complete: {success_count} succeeded, {failed_count} failed")
    return {
        "success_count": success_count,
        "failed_count": failed_count,
        "processed_ids": processed_ids,
        "total_processed": len(processed_ids),
    }
