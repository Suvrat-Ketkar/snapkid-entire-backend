"""AI Service for media processing using AWS Rekognition.

Provides two processing modes selectable via AI_PROCESSING_MODE env var:
  FULL_REKOGNITION (default) — RekognitionAIService: all steps via AWS
  HYBRID_LOCAL              — HybridAIService: local detection + AWS matching

Both implementations share a common pipeline in BaseAIService; only the
face-detection/analysis step differs (Issue 2 fix).
"""

import io
import logging
from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID

import boto3
from botocore.exceptions import ClientError
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.settings import settings
from app.models.media import Media, MediaStatus
from app.models.student import StudentFace
from app.services.media_service import MediaService, MediaFolderService
from app.services.ai_utils import (
    FaceAnalysisResult,
    get_s3_key,
    determine_media_status,
    link_students_to_media,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Issue 2 fix: shared pipeline base class
# ---------------------------------------------------------------------------

class BaseAIService(ABC):
    """
    Abstract base for AI media processing.

    Subclasses implement _detect_and_analyze_faces(); everything else
    (S3 download, student linking, status writing, error handling) lives here.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.media_service = MediaService(session)
        # Issue 16 fix: both AWS clients initialised once in __init__
        if settings.AWS_ACCESS_KEY_ID:
            aws_kwargs = dict(
                region_name=settings.AWS_REGION,
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            )
            self.rekognition = boto3.client("rekognition", **aws_kwargs)
            self.s3_client = boto3.client("s3", **aws_kwargs)
        else:
            self.rekognition = None
            self.s3_client = None

        self.collection_id = settings.AWS_REKOGNITION_COLLECTION_ID
        self.bucket_name = settings.S3_BUCKET_NAME

    @abstractmethod
    async def _detect_and_analyze_faces(
        self, image_bytes: bytes, media_id: UUID
    ) -> FaceAnalysisResult:
        """Detect faces, assess quality/emotion, and match students."""

    async def process_media(self, media_id: UUID) -> bool:
        """
        Shared pipeline (Issues 2, 3, 4 fix):
        1. Guard checks (exists, not already processed, AWS configured)
        2. Download image from S3
        3. Delegate to _detect_and_analyze_faces (subclass-specific)
        4. Link matched students (shared)
        5. Determine and write status (shared)
        """
        media = await self.media_service.get_media_by_id(media_id)
        if not media:
            logger.error(f"Media {media_id} not found for AI processing")
            return False

        if media.status != MediaStatus.PENDING:
            logger.warning(
                f"Media {media_id} already processed (status: {media.status.value}). Skipping."
            )
            return True

        if not self.rekognition or not self.bucket_name or not self.collection_id:
            logger.warning("AWS Rekognition not configured. Skipping AI processing.")
            return False

        folder_service = MediaFolderService(self.session)
        folder = await folder_service.get_folder_by_id(media.folder_id)
        if not folder:
            logger.error(f"Folder for media {media_id} not found")
            return False

        s3_key = get_s3_key(folder.branch_id, media.filename)

        try:
            # Step 1: Download image (Issue 16 fix: reuse self.s3_client)
            image_obj = self.s3_client.get_object(Bucket=self.bucket_name, Key=s3_key)
            image_bytes = image_obj["Body"].read()

            # Step 2: Subclass-specific detection
            result = await self._detect_and_analyze_faces(image_bytes, media_id)

            # Step 3: Link students (Issue 4 fix)
            await link_students_to_media(self.session, media, result.matched_student_ids)

            # Step 4: Determine status (Issue 3 fix)
            new_status = determine_media_status(
                is_blurred=result.is_blurred,
                crying_detected=result.crying_detected,
                matched_count=len(result.matched_student_ids),
                faces_detected=result.faces_detected,
            )

            media.status = new_status
            media.is_blurred = result.is_blurred
            media.blur_score = result.blur_score
            media.crying_detected = result.crying_detected
            media.faces_detected = result.faces_detected
            media.ai_metadata = result.raw_metadata

            await self.session.commit()
            await self.session.refresh(media)
            logger.info(
                f"Media {media_id} processed: status={new_status.value}, "
                f"faces={result.faces_detected}, matches={len(result.matched_student_ids)}"
            )
            return True

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "InvalidParameterException":
                logger.warning(f"No face detected in media {media_id}")
                media.status = MediaStatus.AI_REJECTED
                media.faces_detected = 0
                media.ai_metadata = {"error": "No face detected in image"}
                await self.session.commit()
                return True
            logger.error(f"Rekognition error for media {media_id}: {e}")
            return False

        except Exception as e:
            logger.error(f"Error in AI processing for media {media_id}: {e}")
            try:
                media.status = MediaStatus.AI_REJECTED
                media.ai_metadata = {
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "processing_failed": True,
                }
                await self.session.commit()
            except Exception as commit_err:
                logger.error(f"Failed to write error status for media {media_id}: {commit_err}")
            return False


# ---------------------------------------------------------------------------
# Full Rekognition implementation
# ---------------------------------------------------------------------------

class RekognitionAIService(BaseAIService):
    """Uses AWS Rekognition for all AI steps (detection, quality, matching)."""

    async def _detect_and_analyze_faces(
        self, image_bytes: bytes, media_id: UUID
    ) -> FaceAnalysisResult:
        original_image = Image.open(io.BytesIO(image_bytes))
        img_width, img_height = original_image.size

        detect_response = self.rekognition.detect_faces(
            Image={"Bytes": image_bytes}, Attributes=["ALL"]
        )
        face_details = detect_response.get("FaceDetails", [])
        faces_detected = len(face_details)
        logger.info(f"Media {media_id}: Rekognition detected {faces_detected} faces")

        is_blurred = False
        crying_detected = False
        blur_scores = []
        matched_student_ids = set()
        search_responses = []

        for face in face_details:
            quality = face.get("Quality", {})
            sharpness = quality.get("Sharpness", 100)
            blur_scores.append(sharpness)
            if sharpness < 50:
                is_blurred = True

            for emotion in face.get("Emotions", []):
                if emotion["Type"] in ["SAD", "FEAR"] and emotion["Confidence"] > 80:
                    crying_detected = True

            bounding_box = face.get("BoundingBox")
            if not bounding_box:
                continue

            left = int(bounding_box["Left"] * img_width)
            top = int(bounding_box["Top"] * img_height)
            width = int(bounding_box["Width"] * img_width)
            height = int(bounding_box["Height"] * img_height)
            margin_w = int(width * 0.1)
            margin_h = int(height * 0.1)
            left = max(0, left - margin_w)
            top = max(0, top - margin_h)
            right = min(img_width, left + width + 2 * margin_w)
            bottom = min(img_height, top + height + 2 * margin_h)

            face_crop = original_image.crop((left, top, right, bottom))
            crop_buf = io.BytesIO()
            face_crop.save(crop_buf, format=original_image.format or "JPEG")
            crop_bytes = crop_buf.getvalue()

            try:
                search_response = self.rekognition.search_faces_by_image(
                    CollectionId=self.collection_id,
                    Image={"Bytes": crop_bytes},
                    FaceMatchThreshold=90.0,
                    MaxFaces=1,
                )
                search_responses.append(search_response)
                matched_face_ids = [
                    m["Face"]["FaceId"]
                    for m in search_response.get("FaceMatches", [])
                ]
                if matched_face_ids:
                    db_result = await self.session.execute(
                        select(StudentFace).where(
                            StudentFace.face_id.in_(matched_face_ids),
                            StudentFace.is_active == True,
                        )
                    )
                    for sf in db_result.scalars().all():
                        matched_student_ids.add(sf.student_id)
            except ClientError as e:
                logger.warning(f"Face search failed for a crop in {media_id}: {e}")

        avg_blur = sum(blur_scores) / len(blur_scores) if blur_scores else None

        return FaceAnalysisResult(
            faces_detected=faces_detected,
            is_blurred=is_blurred,
            blur_score=avg_blur,
            crying_detected=crying_detected,
            matched_student_ids=matched_student_ids,
            search_count=len(search_responses),
            raw_metadata={
                "processing_mode": "FULL_REKOGNITION",
                "rekognition_detect": detect_response,
                "rekognition_search_count": len(search_responses),
                "matched_students": [str(s) for s in matched_student_ids],
            },
        )


# ---------------------------------------------------------------------------
# Factory + background task wrapper
# ---------------------------------------------------------------------------

def get_ai_service(session: AsyncSession) -> BaseAIService:
    """Return the appropriate AI service based on AI_PROCESSING_MODE."""
    mode = settings.AI_PROCESSING_MODE
    if mode == "HYBRID_LOCAL":
        logger.info("Using HYBRID_LOCAL AI processing mode")
        from app.services.hybrid_ai_service import HybridAIService
        return HybridAIService(session)
    logger.debug("Using FULL_REKOGNITION AI processing mode")
    return RekognitionAIService(session)


# Keep AIService as alias so existing imports continue to work
AIService = RekognitionAIService


async def run_media_processing_background(media_id: UUID) -> None:
    """Background task wrapper — creates a fresh session per invocation."""
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        service = get_ai_service(session)
        await service.process_media(media_id)

