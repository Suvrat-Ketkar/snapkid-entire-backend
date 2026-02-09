"""AI Service for media processing using AWS Rekognition.

This module provides two processing modes:
1. FULL_REKOGNITION (default): Uses AWS Rekognition for all AI tasks
2. HYBRID_LOCAL: Uses local ML models for detection/emotion + AWS for face matching

Set AI_PROCESSING_MODE in environment to switch between modes.
"""

import boto3
from botocore.exceptions import ClientError
from typing import Dict, Any, List, Optional, Set
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.settings import settings
from app.models.media import Media, MediaStatus
from app.models.student import StudentFace
from app.models.media_student_link import MediaStudentLink
from app.services.media_service import MediaService, MediaFolderService

logger = logging.getLogger(__name__)


def get_s3_key_from_media(media, folder):
    """
    Construct S3 key for media file.
    
    P0 FIX Issue 4.3: Helper function to ensure consistent S3 key construction.
    
    S3 key format: branch_{branch_id}/{filename}
    where filename is the UUID-generated name from storage service.
    
    Args:
        media: Media object with filename attribute
        folder: MediaFolder object with branch_id attribute
    
    Returns:
        str: S3 key in format "branch_{branch_id}/{filename}"
    """
    return f"branch_{folder.branch_id}/{media.filename}"


class AIService:
    """Service for AI processing of media."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.media_service = MediaService(session)
        self.rekognition = boto3.client(
            "rekognition", 
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
        ) if settings.AWS_ACCESS_KEY_ID else None
        
        self.collection_id = settings.AWS_REKOGNITION_COLLECTION_ID
        self.bucket_name = settings.S3_BUCKET_NAME

    async def process_media(self, media_id: UUID) -> bool:
        """
        Run full AI processing pipeline on a media item.
        
        Pipeline (P0 FIX - Stateless):
        1. Download image from S3 to memory.
        2. Detect ALL faces (get bounding boxes).
        3. For EACH face:
           - Crop the face from the image in memory.
           - Search the cropped face against the student collection.
        4. Match found students to the media.
        5. Update status.
        """
        import io
        from PIL import Image, ImageOps

        media = await self.media_service.get_media_by_id(media_id)
        if not media:
            logger.error(f"Media {media_id} not found for AI processing")
            return False
        
        # P0 FIX Issue 4.2: Deduplication check - skip if already processed
        if media.status != MediaStatus.PENDING:
            logger.warning(f"Media {media_id} already processed (status: {media.status.value}). Skipping.")
            return True  # Already done - not an error

        if not self.rekognition or not self.bucket_name or not self.collection_id:
            logger.warning("AWS Rekognition not configured. Skipping AI processing.")
            return False

        # Get folder to construct S3 key
        folder_service = MediaFolderService(self.session)
        folder = await folder_service.get_folder_by_id(media.folder_id)
        if not folder:
            logger.error(f"Folder for media {media_id} not found")
            return False

        s3_key = get_s3_key_from_media(media, folder)

        try:
            # ============================================================
            # STEP 1: Download Image to Memory
            # ============================================================
            s3_client = boto3.client(
                "s3",
                region_name=settings.AWS_REGION,
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
            )
            
            image_obj = s3_client.get_object(Bucket=self.bucket_name, Key=s3_key)
            image_bytes = image_obj['Body'].read()
            original_image = Image.open(io.BytesIO(image_bytes))
            
            # P0 FIX: Handle EXIF orientation
            # Rekognition auto-rotates, so we must too otherwise cropping coordinates are wrong
            original_image = ImageOps.exif_transpose(original_image)
            
            img_width, img_height = original_image.size

            # ============================================================
            # STEP 2: Detect ALL faces in the image
            # ============================================================
            detect_response = self.rekognition.detect_faces(
                Image={'Bytes': image_bytes},
                Attributes=['ALL']
            )
            
            face_details = detect_response.get('FaceDetails', [])
            faces_detected = len(face_details)
            
            is_blurred = False
            crying_detected = False
            blur_scores = []
            
            all_matched_student_ids: Set[UUID] = set()
            search_responses = []

            logger.info(f"Media {media_id}: Detected {faces_detected} faces")

            for face in face_details:
                # Check Quality
                quality = face.get('Quality', {})
                sharpness = quality.get('Sharpness', 100)
                blur_scores.append(sharpness)
                
                # Blur Check
                if sharpness < 50: 
                    is_blurred = True
                    
                # Emotion Check
                emotions = face.get('Emotions', [])
                for emotion in emotions:
                    if emotion['Type'] in ['SAD', 'FEAR'] and emotion['Confidence'] > 80:
                        crying_detected = True

                # ============================================================
                # STEP 3: Crop & Search (Stateless)
                # ============================================================
                bounding_box = face.get('BoundingBox')
                if bounding_box:
                    # Calculate pixel coordinates
                    left = int(bounding_box['Left'] * img_width)
                    top = int(bounding_box['Top'] * img_height)
                    width = int(bounding_box['Width'] * img_width)
                    height = int(bounding_box['Height'] * img_height)
                    
                    # Add margin/padding to improve recognition (optional, 10%)
                    margin_w = int(width * 0.1)
                    margin_h = int(height * 0.1)
                    
                    left = max(0, left - margin_w)
                    top = max(0, top - margin_h)
                    right = min(img_width, left + width + 2 * margin_w)
                    bottom = min(img_height, top + height + 2 * margin_h)
                    
                    # Crop the face
                    face_crop = original_image.crop((left, top, right, bottom))
                    
                    # Convert crop back to bytes
                    crop_byte_arr = io.BytesIO()
                    face_crop.save(crop_byte_arr, format=original_image.format or 'JPEG')
                    crop_bytes = crop_byte_arr.getvalue()
                    
                    try:
                        # Search this specific face crop
                        search_response = self.rekognition.search_faces_by_image(
                            CollectionId=self.collection_id,
                            Image={'Bytes': crop_bytes},
                            FaceMatchThreshold=70.0, # Lowered from 90.0 for better recall
                            MaxFaces=1  # We only expect 1 face in this crop
                        )
                        search_responses.append(search_response)
                        
                        face_matches = search_response.get('FaceMatches', [])
                        
                        # Process Matches
                        matched_face_ids = [match['Face']['FaceId'] for match in face_matches]
                        if matched_face_ids:
                             stmt = select(StudentFace).where(
                                StudentFace.face_id.in_(matched_face_ids),
                                StudentFace.is_active == True
                            )
                             result = await self.session.execute(stmt)
                             known_faces = result.scalars().all()
                             for f in known_faces:
                                 all_matched_student_ids.add(f.student_id)
                                 
                    except ClientError as e:
                        # If crop is too small or invalid, just log and continue
                        logger.warning(f"Search failed for a face crop in {media_id}: {e}")
            
            avg_blur_score = sum(blur_scores) / len(blur_scores) if blur_scores else None

            # ============================================================
            # STEP 4: Create Media-Student links
            # ============================================================
            if all_matched_student_ids:
                for sid in all_matched_student_ids:
                    # Use ON CONFLICT DO NOTHING for idempotency
                    stmt = pg_insert(MediaStudentLink).values(media_id=media.id, student_id=sid)
                    stmt = stmt.on_conflict_do_nothing(index_elements=['media_id', 'student_id'])
                    await self.session.execute(stmt)
                    
                # P0 FIX Issue 4.4: Log matched student details for auditing
                logger.info(f"Matched media {media_id} to {len(all_matched_student_ids)} students: {sorted([str(sid) for sid in all_matched_student_ids])}")

                # P0 FIX Issue 4.5: Backward Compatibility with deterministic order
                # Only set if not already assigned, and use sorted() for determinism
                if not media.student_id:
                    media.student_id = sorted(all_matched_student_ids, key=str)[0]
            
            # ============================================================
            # STEP 5: Determine Status
            # ============================================================
            status = MediaStatus.AI_APPROVED
            
            if is_blurred:
                status = MediaStatus.AI_REJECTED
            elif crying_detected:
                status = MediaStatus.REVIEW_REQUIRED
            elif faces_detected > 0 and len(all_matched_student_ids) == 0:
                # Faces found but no students matched -> Needs review
                status = MediaStatus.REVIEW_REQUIRED
                logger.info(f"Media {media_id}: {faces_detected} faces detected, none matched - flagging for review")
            
            media.status = status
            media.is_blurred = is_blurred
            media.blur_score = avg_blur_score
            media.crying_detected = crying_detected
            media.faces_detected = faces_detected
            media.ai_metadata = {
                "rekognition_detect": detect_response,
                "rekognition_search_count": len(search_responses),
                "matched_students": [str(sid) for sid in all_matched_student_ids]
            }
            
            await self.session.commit()
            await self.session.refresh(media)
            
            return True

        except ClientError as e:
            error_code = e.response.get('Error', {}).get('Code', '')
            if error_code == 'InvalidParameterException':
                # No face in image - mark as AI_REJECTED
                logger.warning(f"No face detected in media {media_id}")
                media.status = MediaStatus.AI_REJECTED
                media.faces_detected = 0
                media.ai_metadata = {"error": "No face detected in image"}
                await self.session.commit()
                return True
            else:
                logger.error(f"Rekognition error for media {media_id}: {e}")
                return False
                
        except Exception as e:
            logger.error(f"Error in AI processing for media {media_id}: {str(e)}")
            # P0 FIX: Set error status instead of leaving PENDING forever
            try:
                media.status = MediaStatus.AI_REJECTED
                media.ai_metadata = {
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "processing_failed": True
                }
                await self.session.commit()
            except Exception as commit_err:
                logger.error(f"Failed to update error status for media {media_id}: {commit_err}")
            return False


def get_ai_service(session: AsyncSession):
    """
    Factory function to get the appropriate AI service based on configuration.
    
    Returns:
        AIService if AI_PROCESSING_MODE=FULL_REKOGNITION (default)
        HybridAIService if AI_PROCESSING_MODE=HYBRID_LOCAL
    """
    mode = settings.AI_PROCESSING_MODE
    
    print(f"DEBUG: get_ai_service called. Mode={mode}") # FORCE PRINT
    
    if mode == "HYBRID_LOCAL":
        logger.info("Using HYBRID_LOCAL AI processing mode")
        print("DEBUG: Initializing HybridAIService...")
        from app.services.hybrid_ai_service import HybridAIService
        return HybridAIService(session)
    else:
        # Default: FULL_REKOGNITION
        logger.debug("Using FULL_REKOGNITION AI processing mode")
        print("DEBUG: Initializing Default AIService (Full Rekognition)...")
        return AIService(session)


async def run_media_processing_background(media_id: UUID):
    """
    Background task wrapper to ensure a fresh session is used.
    
    Uses the factory pattern to select the appropriate AI service
    based on the AI_PROCESSING_MODE environment variable.
    """
    print(f"DEBUG: run_media_processing_background started for {media_id}") # FORCE PRINT
    from app.core.database import AsyncSessionLocal
    
    async with AsyncSessionLocal() as session:
        try:
            service = get_ai_service(session)
            print(f"DEBUG: Calling process_media on service {service}") # FORCE PRINT
            await service.process_media(media_id)
        except Exception as e:
            print(f"DEBUG: Critical error in background task: {e}") # FORCE PRINT
            logger.error(f"Critical error in background media processing for {media_id}: {e}")
            
            # Attempt to update status to AI_REJECTED so it doesn't stay PENDING
            try:
                from app.models.media import Media, MediaStatus
                stmt = select(Media).where(Media.id == media_id)
                result = await session.execute(stmt)
                media = result.scalars().first()
                if media:
                    media.status = MediaStatus.AI_REJECTED
                    media.ai_metadata = {
                        "error": f"Initialization Failed: {str(e)}", 
                        "processing_failed": True
                    }
                    session.add(media)
                    await session.commit()
            except Exception as db_err:
                logger.error(f"Failed to update error status for media {media_id}: {db_err}")


async def retry_stuck_pending_media(max_age_minutes: int = 10, batch_size: int = 50) -> dict:
    """
    P0 FIX: Retry AI processing for media stuck in PENDING status.
    
    This function should be called periodically (e.g., every 5 minutes via cron or scheduler).
    It finds media that has been in PENDING status for longer than max_age_minutes
    and retries AI processing.
    
    Args:
        max_age_minutes: Only retry media older than this (to avoid interfering with active processing)
        batch_size: Maximum number of media items to process per run
        
    Returns:
        Dict with success_count, failed_count, and processed_ids
    """
    from datetime import datetime, timedelta
    from app.core.database import AsyncSessionLocal
    
    cutoff_time = datetime.utcnow() - timedelta(minutes=max_age_minutes)
    
    success_count = 0
    failed_count = 0
    processed_ids = []
    
    async with AsyncSessionLocal() as session:
        # Find stuck PENDING media
        query = select(Media).where(
            Media.status == MediaStatus.PENDING,
            Media.created_at < cutoff_time
        ).limit(batch_size).order_by(Media.created_at.asc())
        
        result = await session.execute(query)
        stuck_media = result.scalars().all()
        
        logger.info(f"Found {len(stuck_media)} stuck PENDING media items to retry")
        
        for media in stuck_media:
            processed_ids.append(str(media.id))
            try:
                # Create fresh session for each media to avoid transaction issues
                async with AsyncSessionLocal() as retry_session:
                    service = get_ai_service(retry_session)
                    result = await service.process_media(media.id)
                    if result:
                        success_count += 1
                    else:
                        failed_count += 1
            except Exception as e:
                logger.error(f"Retry failed for media {media.id}: {e}")
                failed_count += 1
    
    logger.info(f"Retry complete: {success_count} succeeded, {failed_count} failed")
    
    return {
        "success_count": success_count,
        "failed_count": failed_count,
        "processed_ids": processed_ids,
        "total_processed": len(processed_ids)
    }

