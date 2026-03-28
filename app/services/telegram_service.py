"""Telegram notification service for sending photos to parents."""

import logging
from typing import Optional
from uuid import UUID

import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.settings import settings

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}"


def _bot_url(path: str) -> str:
    """Build a full Telegram Bot API URL."""
    token = settings.TELEGRAM_HTTP_API
    if not token:
        raise RuntimeError("TELEGRAM_HTTP_API is not configured in settings.")
    return f"https://api.telegram.org/bot{token}/{path}"


async def send_photo_to_chat(chat_id: str, photo_url: str, caption: str = "") -> bool:
    """
    Send a photo to a Telegram chat by URL.

    Returns True if the message was accepted by Telegram, False otherwise.
    """
    payload = {
        "chat_id": chat_id,
        "photo": photo_url,
        "caption": caption,
        "parse_mode": "HTML",
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(_bot_url("sendPhoto"), json=payload)
        if response.status_code == 200:
            return True
        logger.warning(
            "Telegram sendPhoto failed for chat_id=%s: %s %s",
            chat_id,
            response.status_code,
            response.text,
        )
    except Exception as exc:
        logger.error("Telegram sendPhoto error for chat_id=%s: %s", chat_id, exc)
    return False


async def notify_parents_for_media(
    media_id: UUID,
    presigned_url: str,
    caption: str,
    session: AsyncSession,
) -> dict:
    """
    Find all parents of students tagged in a media item and send them the photo.

    Steps:
      1. Collect student IDs from MediaStudentLink for this media.
      2. For each student, get father_phone and mother_phone.
      3. Look up User records with those phones and role=PARENT.
      4. Send photo to every user that has a telegram_chat_id registered.

    Returns a summary dict with sent_count and skipped_count (no chat_id).
    """
    from app.models.media_student_link import MediaStudentLink
    from app.models.student import Student
    from app.models.user import User, UserRole
    from app.core.phone_utils import normalize_phone

    # 1. Get all student IDs tagged in this media
    link_result = await session.execute(
        select(MediaStudentLink.student_id).where(
            MediaStudentLink.media_id == media_id
        )
    )
    student_ids = list(link_result.scalars().all())

    if not student_ids:
        logger.info("notify_parents: no students tagged in media %s", media_id)
        return {"sent_count": 0, "skipped_count": 0}

    # 2. Collect parent phone numbers
    student_result = await session.execute(
        select(Student).where(Student.id.in_(student_ids))
    )
    students = student_result.scalars().all()

    parent_phones: set[str] = set()
    for student in students:
        if student.father_phone:
            norm = normalize_phone(student.father_phone)
            if norm:
                parent_phones.add(norm)
        if student.mother_phone:
            norm = normalize_phone(student.mother_phone)
            if norm:
                parent_phones.add(norm)

    if not parent_phones:
        return {"sent_count": 0, "skipped_count": 0}

    # 3. Look up parent users by phone
    user_result = await session.execute(
        select(User).where(
            User.role == UserRole.PARENT,
            User.is_active == True,  # noqa: E712
        )
    )
    all_parent_users = user_result.scalars().all()

    # Match normalized phones
    matched_users = [
        u for u in all_parent_users
        if normalize_phone(u.phone) in parent_phones
    ]

    # 4. Send photos
    sent_count = 0
    skipped_count = 0
    for user in matched_users:
        if not user.telegram_chat_id:
            logger.info(
                "notify_parents: user %s has no telegram_chat_id, skipping", user.id
            )
            skipped_count += 1
            continue
        success = await send_photo_to_chat(
            chat_id=user.telegram_chat_id,
            photo_url=presigned_url,
            caption=caption,
        )
        if success:
            sent_count += 1
        else:
            skipped_count += 1

    logger.info(
        "notify_parents: media=%s sent=%d skipped=%d",
        media_id,
        sent_count,
        skipped_count,
    )
    return {"sent_count": sent_count, "skipped_count": skipped_count}
