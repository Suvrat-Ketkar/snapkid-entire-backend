
import asyncio
import sys
import os
import numpy as np
import cv2
from uuid import uuid4

# Add project root to path
sys.path.append(os.getcwd())

from app.services.hybrid_ai_service import HybridAIService
from app.core.database import AsyncSessionLocal
from app.core.settings import settings

async def test_local_ml_init():
    print("🧪 Testing Local ML Initialization...")
    try:
        from app.services.local_ml.local_face_detector import LocalFaceDetector
        from app.services.local_ml.local_quality_analyzer import LocalQualityAnalyzer
        from app.services.local_ml.local_emotion_detector import LocalEmotionDetector
        
        print("✅ Imports successful")
        
        print(f"Loading Face Detector ({settings.LOCAL_FACE_DETECTION_MODEL})...")
        face_detector = LocalFaceDetector(
            model_name=settings.LOCAL_FACE_DETECTION_MODEL,
            det_size=settings.LOCAL_FACE_DETECTION_SIZE
        )
        
        print(f"Loading Quality Analyzer...")
        quality_analyzer = LocalQualityAnalyzer(
            blur_threshold=settings.LOCAL_BLUR_THRESHOLD
        )
        
        print(f"Loading Emotion Detector ({settings.LOCAL_HSEMOTION_MODEL})...")
        emotion_detector = LocalEmotionDetector(
            model_name=settings.LOCAL_HSEMOTION_MODEL,
            crying_threshold=settings.LOCAL_EMOTION_THRESHOLD
        )
        
        # Create a dummy image (100x100 white square)
        img = np.ones((480, 640, 3), dtype=np.uint8) * 255
        
        print("Running detection on dummy image...")
        faces = face_detector.detect_faces(img)
        print(f"✅ Detection ran (found {len(faces)} faces in white square)")
        
        print("✅ Local ML models initialized and ran successfully!")
        return True
    except Exception as e:
        print(f"❌ Local ML initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    asyncio.run(test_local_ml_init())
