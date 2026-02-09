"""Hybrid AI Service: Local ML for detection + AWS Rekognition for face matching.

This service uses local ML models for face detection, quality analysis, and emotion
detection, while still leveraging AWS Rekognition for face matching against the
indexed student collection.

This reduces AWS API costs significantly while maintaining matching accuracy.
"""

import boto3
from botocore.exceptions import ClientError
from typing import Dict, Any, Set, Optional
from uuid import UUID
import io
import logging

from PIL import Image
import numpy as np
import cv2

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.debug_logger import log_to_file

from app.core.settings import settings
from app.models.media import Media, MediaStatus
from app.models.student import StudentFace
from app.models.media_student_link import MediaStudentLink
from app.services.media_service import MediaService, MediaFolderService

# Local ML imports
from app.services.local_ml.local_face_detector import LocalFaceDetector
from app.services.local_ml.local_quality_analyzer import LocalQualityAnalyzer
from app.services.local_ml.local_emotion_detector import LocalEmotionDetector

logger = logging.getLogger(__name__)


def get_s3_key_from_media(media, folder):
    """Construct S3 key for media file."""
    return f"branch_{folder.branch_id}/{media.filename}"


class HybridAIService:
    """
    Hybrid AI processing: Local detection + AWS face matching.
    
    Pipeline:
    1. Download image from S3
    2. LOCAL: Detect faces using SCRFD (InsightFace)
    3. LOCAL: Analyze quality using Laplacian variance
    4. LOCAL: Detect emotions using HSEmotion
    5. AWS: Match each cropped face to student collection
    6. Update media status in database
    
    This provides the same output as AIService but uses local processing
    for detection, quality, and emotion analysis.
    """
    
    # Singleton instances for ML models (avoid reloading)
    _face_detector: Optional[LocalFaceDetector] = None
    _emotion_detector: Optional[LocalEmotionDetector] = None
    _quality_analyzer: Optional[LocalQualityAnalyzer] = None
    _models_initialized: bool = False
    
    @classmethod
    def _initialize_models(cls):
        """Initialize local ML models (lazy, singleton)."""
        if cls._models_initialized:
            return
        
        logger.info("Initializing local ML models for HybridAIService...")
        
        try:
            cls._face_detector = LocalFaceDetector(
                model_name=settings.LOCAL_FACE_DETECTION_MODEL,
                det_size=settings.LOCAL_FACE_DETECTION_SIZE
            )
            cls._quality_analyzer = LocalQualityAnalyzer(
                blur_threshold=settings.LOCAL_BLUR_THRESHOLD
            )
            cls._emotion_detector = LocalEmotionDetector(
                model_name=settings.LOCAL_HSEMOTION_MODEL,
                crying_threshold=settings.LOCAL_EMOTION_THRESHOLD
            )
            cls._models_initialized = True
            logger.info("Local ML models initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize local ML models: {e}")
            raise
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.media_service = MediaService(session)
        
        # Initialize local models (singleton)
        self._initialize_models()
        
        # AWS client for face matching only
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
        Run hybrid AI processing pipeline on a media item.
        
        This method has the same interface as AIService.process_media()
        for drop-in replacement.
        
        Pipeline:
        1. Download image from S3 to memory
        2. LOCAL: Detect ALL faces using SCRFD
        3. For EACH face:
           - LOCAL: Analyze quality (blur)
           - LOCAL: Detect emotions
           - AWS: Search cropped face against student collection
        4. Match found students to the media
        5. Update status based on quality, emotions, and matches
        
        Returns:
            bool: True if processing succeeded, False otherwise
        """
        media = await self.media_service.get_media_by_id(media_id)
        if not media:
            logger.error(f"Media {media_id} not found for AI processing")
            return False
        
        # Skip if already processed
        if media.status != MediaStatus.PENDING:
            logger.warning(f"Media {media_id} already processed (status: {media.status.value}). Skipping.")
            return True
        
        if not self.rekognition or not self.bucket_name or not self.collection_id:
            logger.warning("AWS Rekognition not configured. Skipping face matching.")
            # Note: We could still do local detection, but matching requires AWS
            return False
        
        log_to_file(f"AI: Processing media {media_id} ...")
        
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
            
            from PIL import Image, ImageOps
            
            image_obj = s3_client.get_object(Bucket=self.bucket_name, Key=s3_key)
            image_bytes = image_obj['Body'].read()
            
            # P0 FIX: Handle EXIF orientation using PIL
            pil_image = Image.open(io.BytesIO(image_bytes))
            pil_image = ImageOps.exif_transpose(pil_image)
            
            # Convert to OpenCV format (BGR)
            original_image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
            img_height, img_width = original_image.shape[:2]
            
            # ============================================================
            # STEP 2: LOCAL Face Detection using SCRFD
            # ============================================================
            face_details = self._face_detector.detect_faces(original_image)
            faces_detected = len(face_details)
            log_to_file(f"AI: Face Detection - Found {faces_detected} faces")
            
            logger.info(f"Media {media_id}: LOCAL detected {faces_detected} faces")
            
            is_blurred = False
            crying_detected = False
            blur_scores = []
            all_emotions = []
            
            all_matched_student_ids: Set[UUID] = set()
            search_responses = []
            
            # ============================================================
            # STEP 3: Process EACH Face
            # ============================================================
            for i, face in enumerate(face_details):
                # Crop the face
                face_crop = self._face_detector.crop_face(original_image, face, margin_percent=0.1)
                
                if face_crop is None or face_crop.size == 0:
                    logger.warning(f"Failed to crop face {i} in media {media_id}")
                    continue
                
                # ----- LOCAL: Quality Analysis -----
                quality = self._quality_analyzer.analyze_quality(face_crop)
                sharpness = quality['Sharpness']
                blur_scores.append(sharpness)
                
                # Check for blur
                normalized_threshold = (settings.LOCAL_BLUR_THRESHOLD / 500.0) * 100.0
                if sharpness < normalized_threshold:
                    is_blurred = True
                    logger.info(f"Face {i} blurred: score {sharpness:.2f} < {normalized_threshold:.2f}")
                
                # ----- LOCAL: Emotion Detection -----
                emotions = self._emotion_detector.detect_emotions(face_crop)
                all_emotions.append(emotions)
                
                top_emotion = emotions[0] if emotions else {'Type': 'None', 'Confidence': 0}
                
                # Check for crying (SAD or FEAR > threshold)
                emotions_dict = {e['Type']: e['Confidence'] for e in emotions}
                if emotions_dict.get('SAD', 0) > 80 or emotions_dict.get('FEAR', 0) > 80:
                    crying_detected = True
                    logger.info(f"Face {i} crying detected: {emotions_dict}")
                
                # ============================================================
                # STEP 4: AWS Face Matching
                # ============================================================
                try:
                    # Convert cropped face to bytes for Rekognition
                    _, crop_buffer = cv2.imencode('.jpg', face_crop)
                    crop_bytes = crop_buffer.tobytes()
                    
                    # Search this face against student collection
                    # DEBUG: Set threshold very low (5%) to see ALL potential matches in logs
                    search_response = self.rekognition.search_faces_by_image(
                        CollectionId=self.collection_id,
                        Image={'Bytes': crop_bytes},
                        FaceMatchThreshold=5.0,
                        MaxFaces=5
                    )
                    search_responses.append(search_response)
                    
                    face_matches = search_response.get('FaceMatches', [])
                    
                    # Log ALL matches for debugging
                    logger.info(f"--- Face {i} Match Candidates ---")
                    for match in face_matches:
                        similarity = match['Similarity']
                        face_id = match['Face']['FaceId']
                        logger.info(f"Candidate: FaceID={face_id}, Similarity={similarity:.2f}%")
                    
                    # Filter for actual logic (Threshold 70%)
                    valid_matches = [m for m in face_matches if m['Similarity'] >= 90.0]
                    matched_face_ids = [match['Face']['FaceId'] for match in valid_matches]
                    
                    logger.info(f"Face {i} Valid Matches (>70%): {len(matched_face_ids)}")
                    
                    if matched_face_ids:
                        stmt = select(StudentFace).where(
                            StudentFace.face_id.in_(matched_face_ids),
                            StudentFace.is_active == True
                        )
                        result = await self.session.execute(stmt)
                        known_faces = result.scalars().all()
                        for f in known_faces:
                            all_matched_student_ids.add(f.student_id)
                            logger.info(f"-> Matched Student {f.student_id} (FaceID: {f.face_id})")
                        
                        if not known_faces:
                            logger.warning(f"Face {i} matched Rekognition IDs {matched_face_ids} but no StudentFace records found in DB.")
                            
                except ClientError as e:
                    logger.warning(f"AWS face search failed for face {i} in {media_id}: {e}")
            
            # Calculate average blur score
            avg_blur_score = sum(blur_scores) / len(blur_scores) if blur_scores else None
            
            # ============================================================
            # STEP 4: Create Media-Student Links
            # ============================================================
            if all_matched_student_ids:
                for sid in all_matched_student_ids:
                    stmt = pg_insert(MediaStudentLink).values(media_id=media.id, student_id=sid)
                    stmt = stmt.on_conflict_do_nothing(index_elements=['media_id', 'student_id'])
                    await self.session.execute(stmt)
                
                logger.info(f"Matched media {media_id} to {len(all_matched_student_ids)} students: {sorted([str(sid) for sid in all_matched_student_ids])}")
                
                # Backward compatibility: set primary student_id
                if not media.student_id:
                    media.student_id = sorted(all_matched_student_ids, key=str)[0]
            
            # ============================================================
            # STEP 5: Determine Status
            # ============================================================
            status = MediaStatus.AI_APPROVED
            
            if is_blurred:
                status = MediaStatus.AI_REJECTED
                log_to_file(f"AI: REJECTING due to Blur (Score {avg_blur_score:.2f} < Threshold)")
            elif crying_detected:
                status = MediaStatus.REVIEW_REQUIRED
                log_to_file(f"AI: FLAGGED due to Crying Detection")
            elif faces_detected > 0 and len(all_matched_student_ids) == 0:
                status = MediaStatus.REVIEW_REQUIRED
                log_to_file(f"AI: FLAGGED - {faces_detected} faces found but NONE matched.")
            elif faces_detected == 0:
                 # Optional: Reject if no faces? Current logic approves scenery.
                 log_to_file("AI: No faces detected. Approving as scenery/object.")

            log_to_file(f"AI: Final Status determined: {status}")
            
            # ============================================================
            # STEP 6: Update Media Record
            # ============================================================
            media.status = status
            media.is_blurred = is_blurred
            media.blur_score = avg_blur_score
            media.crying_detected = crying_detected
            media.faces_detected = faces_detected
            media.ai_metadata = {
                "processing_mode": "HYBRID_LOCAL",
                "local_face_count": faces_detected,
                "local_blur_scores": blur_scores,
                "local_emotions": all_emotions,
                "rekognition_search_count": len(search_responses),
                "matched_students": [str(sid) for sid in all_matched_student_ids]
            }
            
            await self.session.commit()
            await self.session.refresh(media)
            
            logger.info(f"Media {media_id} processed (HYBRID): status={status.value}, faces={faces_detected}, matches={len(all_matched_student_ids)}")
            return True
            
        except ClientError as e:
            error_code = e.response.get('Error', {}).get('Code', '')
            if error_code == 'InvalidParameterException':
                logger.warning(f"Invalid image for media {media_id}")
                media.status = MediaStatus.AI_REJECTED
                media.faces_detected = 0
                media.ai_metadata = {
                    "processing_mode": "HYBRID_LOCAL",
                    "error": "Invalid image or no face detected"
                }
                await self.session.commit()
                return True
            else:
                logger.error(f"AWS error for media {media_id}: {e}")
                return False
                
        except Exception as e:
            logger.error(f"Error in hybrid AI processing for media {media_id}: {str(e)}")
            try:
                media.status = MediaStatus.AI_REJECTED
                media.ai_metadata = {
                    "processing_mode": "HYBRID_LOCAL",
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "processing_failed": True
                }
                await self.session.commit()
            except Exception as commit_err:
                logger.error(f"Failed to update error status for media {media_id}: {commit_err}")
            return False


async def run_hybrid_processing_background(media_id: UUID):
    """Background task wrapper for hybrid processing."""
    from app.core.database import AsyncSessionLocal
    
    async with AsyncSessionLocal() as session:
        service = HybridAIService(session)
        await service.process_media(media_id)
