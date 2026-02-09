
import asyncio
import sys
import os
from unittest.mock import MagicMock, patch
from uuid import uuid4
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from app.models.media import Media, MediaStatus, MediaType
from app.services.hybrid_ai_service import HybridAIService
from app.core.database import AsyncSessionLocal

async def verify_hybrid_logic():
    print("🧪 Verifying HybridAIService Logic...")
    
    async with AsyncSessionLocal() as session:
        # Create a dummy media item
        from app.models.media import MediaFolder
        from sqlalchemy import select
        
        result = await session.execute(select(MediaFolder))
        folder = result.scalars().first()
        
        if not folder:
            print("❌ No folders found. Run seed_data.py first.")
            return

        media_id = uuid4()
        media = Media(
            id=media_id,
            filename=f"verify_hybrid_{media_id}.jpg",
            original_filename="test.jpg",
            url="http://fake/test.jpg",
            media_type=MediaType.PHOTO,
            folder_id=folder.id,
            uploaded_by=folder.created_by,
            status=MediaStatus.PENDING
        )
        session.add(media)
        await session.commit()
        
        print(f"✅ Created media {media_id}")

        service = HybridAIService(session)
        
        # Test Case 1: Blur should trigger REVIEW_REQUIRED, not AI_REJECTED
        print("\nTest 1: Blur Rejection Check")
        with patch.object(service, '_initialize_models'), \
             patch("boto3.client"), \
             patch("cv2.imdecode", return_value=MagicMock()), \
             patch.object(service._face_detector, 'detect_faces', return_value=[{
                 'BoundingBox': {'Left': 0, 'Top': 0, 'Width': 1, 'Height': 1},
                 'Confidence': 99,
                 '_raw_bbox': (0,0,1,1)
             }]), \
             patch.object(service._quality_analyzer, 'analyze_quality', return_value={'Sharpness': 5.0, 'Brightness': 50.0}), \
             patch.object(service._emotion_detector, 'detect_emotions', return_value=[]), \
             patch.object(service.rekognition, 'search_faces_by_image', return_value={'FaceMatches': []}):
            
            await service.process_media(media_id)
            await session.refresh(media)
            print(f"Status after blur: {media.status}")
            if media.status == MediaStatus.REVIEW_REQUIRED:
                print("✅ SUCCESS: Blur results in REVIEW_REQUIRED")
            else:
                print(f"❌ FAILURE: Expected REVIEW_REQUIRED, got {media.status}")

        # Reset for next test
        media.status = MediaStatus.PENDING
        await session.commit()

        # Test Case 2: System Error should trigger REVIEW_REQUIRED, not AI_REJECTED
        print("\nTest 2: System Error Handling Check")
        with patch("boto3.client", side_effect=Exception("Simulated System Error")):
            await service.process_media(media_id)
            await session.refresh(media)
            print(f"Status after error: {media.status}")
            if media.status == MediaStatus.REVIEW_REQUIRED:
                print("✅ SUCCESS: System error results in REVIEW_REQUIRED")
            else:
                print(f"❌ FAILURE: Expected REVIEW_REQUIRED, got {media.status}")

        # Cleanup
        await session.delete(media)
        await session.commit()
        print("\nCleanup complete.")

if __name__ == "__main__":
    asyncio.run(verify_hybrid_logic())
