"""Hybrid AI Service: Local ML for detection + AWS Rekognition for face matching.

Extends BaseAIService, overriding only _detect_and_analyze_faces().
All pipeline orchestration (download, student linking, status, DB write) is
inherited from BaseAIService (Issues 2, 3, 4 fix).

Local ML models are singletons so they are loaded once per process.
"""

import logging
from typing import Optional
from uuid import UUID

from botocore.exceptions import ClientError
import numpy as np
import cv2
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.settings import settings
from app.models.student import StudentFace
from app.services.ai_service import BaseAIService
from app.services.ai_utils import FaceAnalysisResult

# Local ML imports
from app.services.local_ml.local_face_detector import LocalFaceDetector
from app.services.local_ml.local_quality_analyzer import LocalQualityAnalyzer
from app.services.local_ml.local_emotion_detector import LocalEmotionDetector

logger = logging.getLogger(__name__)


class HybridAIService(BaseAIService):
    """
    Hybrid AI: local ML for detection/quality/emotion + AWS for face matching.

    Only _detect_and_analyze_faces() is overridden; all pipeline orchestration
    is inherited from BaseAIService.
    """

    # Class-level singletons so ML models are loaded once per process
    _face_detector: Optional[LocalFaceDetector] = None
    _emotion_detector: Optional[LocalEmotionDetector] = None
    _quality_analyzer: Optional[LocalQualityAnalyzer] = None
    _models_initialized: bool = False

    @classmethod
    def _initialize_models(cls) -> None:
        if cls._models_initialized:
            return
        logger.info("Initializing local ML models for HybridAIService...")
        cls._face_detector = LocalFaceDetector(
            model_name=settings.LOCAL_FACE_DETECTION_MODEL,
            det_size=settings.LOCAL_FACE_DETECTION_SIZE,
        )
        cls._quality_analyzer = LocalQualityAnalyzer(
            blur_threshold=settings.LOCAL_BLUR_THRESHOLD
        )
        cls._emotion_detector = LocalEmotionDetector(
            model_name=settings.LOCAL_HSEMOTION_MODEL,
            crying_threshold=settings.LOCAL_EMOTION_THRESHOLD,
        )
        cls._models_initialized = True
        logger.info("Local ML models initialized successfully")

    def __init__(self, session: AsyncSession):
        # Issue 16 fix: AWS clients initialised in BaseAIService.__init__
        super().__init__(session)
        self._initialize_models()
    
    async def _detect_and_analyze_faces(
        self, image_bytes: bytes, media_id: UUID
    ) -> FaceAnalysisResult:
        """Local detection (SCRFD + quality + emotions) + AWS face matching."""
        nparr = np.frombuffer(image_bytes, np.uint8)
        original_image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        face_details = self._face_detector.detect_faces(original_image)
        faces_detected = len(face_details)
        logger.info(f"Media {media_id}: LOCAL detected {faces_detected} faces")

        is_blurred = False
        crying_detected = False
        blur_scores = []
        all_emotions = []
        matched_student_ids = set()
        search_responses = []
        normalized_threshold = (settings.LOCAL_BLUR_THRESHOLD / 500.0) * 100.0

        for i, face in enumerate(face_details):
            face_crop = self._face_detector.crop_face(original_image, face, margin_percent=0.1)
            if face_crop is None or face_crop.size == 0:
                logger.warning(f"Failed to crop face {i} in media {media_id}")
                continue

            # Quality
            quality = self._quality_analyzer.analyze_quality(face_crop)
            sharpness = quality["Sharpness"]
            blur_scores.append(sharpness)
            if sharpness < normalized_threshold:
                is_blurred = True

            # Emotions
            emotions = self._emotion_detector.detect_emotions(face_crop)
            all_emotions.append(emotions)
            emotions_dict = {e["Type"]: e["Confidence"] for e in emotions}
            if emotions_dict.get("SAD", 0) > 80 or emotions_dict.get("FEAR", 0) > 80:
                crying_detected = True

            # AWS face matching (Issue 16 fix: reuse self.rekognition)
            try:
                _, crop_buffer = cv2.imencode(".jpg", face_crop)
                crop_bytes = crop_buffer.tobytes()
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
                logger.warning(f"AWS face search failed for face {i} in {media_id}: {e}")

        avg_blur = sum(blur_scores) / len(blur_scores) if blur_scores else None

        return FaceAnalysisResult(
            faces_detected=faces_detected,
            is_blurred=is_blurred,
            blur_score=avg_blur,
            crying_detected=crying_detected,
            matched_student_ids=matched_student_ids,
            search_count=len(search_responses),
            raw_metadata={
                "processing_mode": "HYBRID_LOCAL",
                "local_face_count": faces_detected,
                "local_blur_scores": blur_scores,
                "local_emotions": all_emotions,
                "rekognition_search_count": len(search_responses),
                "matched_students": [str(s) for s in matched_student_ids],
            },
        )
