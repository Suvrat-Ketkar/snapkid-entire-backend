"""AI Service for media processing using AWS Rekognition."""

import boto3
from typing import Dict, Any, List, Optional, Tuple
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import settings
from app.models.media import Media, MediaStatus
from app.models.student import StudentFace
from app.services.media_service import MediaService

logger = logging.getLogger(__name__)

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
        1. Detect Faces (Count, Blur, Emotions)
        2. Recognize Faces (Match against Student Collection)
        3. Update Media Status & Metadata
        """
        media = await self.media_service.get_media_by_id(media_id)
        if not media:
            logger.error(f"Media {media_id} not found for AI processing")
            return False

        if not self.rekognition or not self.bucket_name or not self.collection_id:
            logger.warning("AWS Rekognition not configured. Skipping AI processing.")
            return False

        # S3 Key construction (assuming default storage pattern)
        # Expected pattern from storage.py: "{folder}/{filename}"
        # We need to reconstruct the S3 key. 
        # MediaService doesn't store the exact S3 key in 'url', but 'filename' is the unique name.
        # We need to know the folder prefix.
        # Looking at storage.py, it uses `f"branch_{folder.branch_id}"` as folder for media uploads.
        # But here we only have media object. We need to fetch folder to get branch_id.
        
        # But here we only have media object. We need to fetch folder to get branch_id.
        
        from app.services.media_service import MediaFolderService
        folder_service = MediaFolderService(self.session)
        folder = await folder_service.get_folder_by_id(media.folder_id)
        if not folder:
             logger.error(f"Folder parent for media {media_id} not found")
             return False

        s3_key = f"branch_{folder.branch_id}/{media.filename}"

        try:
            # 1. Detect Faces (Emotion, Quality/Blur)
            detect_response = self.rekognition.detect_faces(
                Image={'S3Object': {'Bucket': self.bucket_name, 'Name': s3_key}},
                Attributes=['ALL']
            )
            
            face_details = detect_response.get('FaceDetails', [])
            faces_detected = len(face_details)
            
            is_blurred = False
            crying_detected = False
            blur_scores = []
            
            for face in face_details:
                # Check Quality (Brightness/Sharpness)
                quality = face.get('Quality', {})
                sharpness = quality.get('Sharpness', 100)
                blur_scores.append(sharpness)
                
                # Simple threshold for blur (Sharpness < 50 is often blurry)
                if sharpness < 50: 
                    is_blurred = True
                    
                # Check Emotions
                emotions = face.get('Emotions', [])
                for emotion in emotions:
                    # Heuristic: High confidence SAD or FEAR might indicate crying/distress
                    if emotion['Type'] in ['SAD', 'FEAR'] and emotion['Confidence'] > 80:
                        crying_detected = True
            
            avg_blur_score = sum(blur_scores) / len(blur_scores) if blur_scores else None
            
            # 2. Recognize Faces (Identify Students)
            # 2. Recognize Faces (Identify Students)
            # We search the whole image against the collection
            search_response = self.rekognition.search_faces_by_image(
                CollectionId=self.collection_id,
                Image={'S3Object': {'Bucket': self.bucket_name, 'Name': s3_key}},
                FaceMatchThreshold=90.0,
                MaxFaces=10
            )
            
            face_matches = search_response.get('FaceMatches', [])
            matched_face_ids = [match['Face']['FaceId'] for match in face_matches]
            
            # Map matched_face_ids to Student IDs
            if matched_face_ids:
                from sqlalchemy import select
                stmt = select(StudentFace).where(StudentFace.face_id.in_(matched_face_ids))
                result = await self.session.execute(stmt)
                known_faces = result.scalars().all()
                
                if known_faces:
                    # For now, we only link the first identified student to the media
                    # Ideally we should support multiple tagging (Many-to-Many)
                    found_student_id = known_faces[0].student_id
                    media.student_id = found_student_id
                    logger.info(f"Matched media {media_id} to student {found_student_id}")
            
            # 3. Determine Status
            status = MediaStatus.ACCEPTED
            
            if is_blurred:
                status = MediaStatus.REJECTED  # Auto-reject blurry images? Or review?
            elif crying_detected:
                status = MediaStatus.REVIEW_REQUIRED
            # elif not matched_face_ids:
                 # status = MediaStatus.REVIEW_REQUIRED # Unknown faces?
            
            # Update Media record
            media.status = status
            media.is_blurred = is_blurred
            media.blur_score = avg_blur_score
            media.crying_detected = crying_detected
            media.faces_detected = faces_detected
            media.ai_metadata = {
                "rekognition_detect": detect_response,
                "rekognition_search": search_response
            }
            
            await self.session.commit()
            await self.session.refresh(media)
            
            logger.info(f"AI Processing complete for {media_id}. Status: {status}")
            return True

        except Exception as e:
            logger.error(f"Error in AI processing for media {media_id}: {str(e)}")
            return False


async def run_media_processing_background(media_id: UUID):
    """
    Background task wrapper to ensure a fresh session is used.
    """
    from app.core.database import AsyncSessionLocal
    
    async with AsyncSessionLocal() as session:
        service = AIService(session)
        await service.process_media(media_id)

