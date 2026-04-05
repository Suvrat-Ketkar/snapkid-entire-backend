"""Shared utilities for AI media processing services.

Extracted from ai_service.py and hybrid_ai_service.py to eliminate duplication
across the FULL_REKOGNITION and HYBRID_LOCAL processing modes.
"""

from dataclasses import dataclass, field
from typing import Optional, Set
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.media import Media, MediaStatus
from app.models.student import StudentFace
from app.models.media_student_link import MediaStudentLink


# ---------------------------------------------------------------------------
# Issue 1 fix: single definition of S3 key construction
# ---------------------------------------------------------------------------

def get_s3_key(branch_id: UUID, filename: str) -> str:
    """Construct the S3 object key from branch_id and filename."""
    return f"branch_{branch_id}/{filename}"


# ---------------------------------------------------------------------------
# Issue 2 fix: shared result dataclass for the detection step
# ---------------------------------------------------------------------------

@dataclass
class FaceAnalysisResult:
    """Structured result returned by _detect_and_analyze_faces in both AI services."""
    faces_detected: int
    is_blurred: bool
    blur_score: Optional[float]
    crying_detected: bool
    matched_student_ids: Set[UUID] = field(default_factory=set)
    search_count: int = 0
    raw_metadata: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Issue 3 fix: single, authoritative status determination function
# ---------------------------------------------------------------------------

def determine_media_status(
    is_blurred: bool,
    crying_detected: bool,
    matched_count: int,
    faces_detected: int,
) -> MediaStatus:
    """
    Determine the post-AI MediaStatus from analysis results.

    Rules (in priority order):
    1. Blurry image  → AI_REJECTED
    2. Crying/fear   → REVIEW_REQUIRED  (human should decide)
    3. Student match → AI_APPROVED
    4. Fallthrough   → REVIEW_REQUIRED  (no match or no faces)
    """
    if is_blurred:
        return MediaStatus.AI_REJECTED
    if crying_detected:
        return MediaStatus.REVIEW_REQUIRED
    if matched_count > 0:
        return MediaStatus.AI_APPROVED
    return MediaStatus.REVIEW_REQUIRED


# ---------------------------------------------------------------------------
# Issue 4 fix: single, authoritative student-linking function
# ---------------------------------------------------------------------------

async def link_students_to_media(
    session: AsyncSession,
    media: Media,
    student_ids: Set[UUID],
) -> None:
    """
    Create MediaStudentLink rows (idempotent via ON CONFLICT DO NOTHING)
    and assign the primary student_id on the media record if not already set.
    """
    if not student_ids:
        return

    for sid in student_ids:
        stmt = pg_insert(MediaStudentLink).values(media_id=media.id, student_id=sid)
        stmt = stmt.on_conflict_do_nothing(index_elements=["media_id", "student_id"])
        await session.execute(stmt)

    # Backward-compatibility: keep a deterministic primary student_id
    if not media.student_id:
        media.student_id = sorted(student_ids, key=str)[0]
