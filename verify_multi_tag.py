import asyncio
import sys
import os
from unittest.mock import MagicMock, patch
from uuid import uuid4
from datetime import datetime
from sqlalchemy import text, select

# Add project root to path
sys.path.append(os.getcwd())

from app.models.media import Media, MediaStatus, MediaType, MediaFolder
from app.models.user import User
from app.models.student import Student, StudentFace
from app.models.branch import Branch
from app.services.ai_service import AIService
from app.core.database import AsyncSessionLocal
from app.schemas.media import MediaListParams

# Mock Settings
def mock_settings():
    pass # We mock inline

async def test_multi_tagging():
    print("🧪 Starting Multi-Tagging Verification...")
    
    # Generate Unique IDs for this run
    run_id = str(uuid4())[:8]
    media_id = uuid4()
    face_id_1 = f"face1-{run_id}"
    face_id_2 = f"face2-{run_id}"
    
    # Setup Mock Rekognition
    mock_rekognition = MagicMock()
    mock_rekognition.detect_faces.return_value = {'FaceDetails': [{'Quality': {'Sharpness': 90}}]}
    mock_rekognition.search_faces_by_image.return_value = {
        'FaceMatches': [
            {'Face': {'FaceId': face_id_1}},
            {'Face': {'FaceId': face_id_2}}
        ]
    }

    async with AsyncSessionLocal() as session:
        # 1. Ensure Folder Exists
        result = await session.execute(select(MediaFolder))
        folder = result.scalars().first()
        
        if not folder:
            # Need to create dependency chain
            # For simplicity, assume seed_data.py ran. 
            # If not, fail fast.
            print("❌ No folders found. Please run 'uv run --extra test seed_data.py' first.")
            return

        print(f"✅ Using Folder: {folder.name}")

        # 2. Create Media
        media = Media(
            id=media_id,
            filename=f"test_multi_{run_id}.jpg",
            original_filename="test_multi.jpg",
            url="http://fake-s3/test.jpg",
            media_type=MediaType.PHOTO,
            folder_id=folder.id,
            uploaded_by=folder.created_by,
            status=MediaStatus.PENDING
        )
        session.add(media)
        # Commit to ensure separate transaction doesn't lock? No, same session.
        
        # 3. Create Students and Faces
        s1 = Student(name=f"Student 1 {run_id}", branch_id=folder.branch_id, date_of_birth=datetime(2020,1,1))
        session.add(s1)
        # Flush to get ID
        await session.flush()
        
        sf1 = StudentFace(face_id=face_id_1, student_id=s1.id, s3_image_key="faces/1.jpg")
        session.add(sf1)
        
        s2 = Student(name=f"Student 2 {run_id}", branch_id=folder.branch_id, date_of_birth=datetime(2020,1,1))
        session.add(s2)
        await session.flush()
        
        sf2 = StudentFace(face_id=face_id_2, student_id=s2.id, s3_image_key="faces/2.jpg")
        session.add(sf2)
        
        await session.commit()
        print(f"✅ Created Media & 2 Students ({s1.name}, {s2.name})")
        
        # Clear session to avoid Identity Map conflicts
        session.expunge_all() # Expunge everything including students/media

        # 4. Run AI Service
        with patch("boto3.client", return_value=mock_rekognition), \
             patch("app.core.settings.settings.AWS_ACCESS_KEY_ID", "fake"), \
             patch("app.core.settings.settings.AWS_SECRET_ACCESS_KEY", "fake"), \
             patch("app.core.settings.settings.S3_BUCKET_NAME", "fake-bucket"), \
             patch("app.core.settings.settings.AWS_REKOGNITION_COLLECTION_ID", "fake-collection"):
             
             ai_service = AIService(session)
             print("🚀 Processing Media...")
             success = await ai_service.process_media(media_id)
             
             if not success:
                 print("❌ AI Service failed.")
                 return

        # 5. Verify Results
        # Refetch fresh object
        result = await session.execute(select(Media).where(Media.id == media_id))
        media = result.scalar_one()
        
        # Check Link Table
        res = await session.execute(
             text(f"SELECT count(*) FROM media_student_link WHERE media_id = '{media_id}'")
        )
        count = res.scalar()
        print(f"📊 Link Count: {count}")
        
        if count == 2:
            print("✅ SUCCESS: 2 Students Linked!")
        else:
            print(f"❌ FAILURE: Expected 2 links, got {count}")

        # Check Legacy Column
        if media.student_id:
            print(f"✅ Legacy student_id: {media.student_id}")
        else:
            print("⚠️ Legacy student_id is NULL")

        # 6. Verify MediaService Filtering
        print("🔍 Testing MediaService.get_all_media...")
        
        service = ai_service.media_service
        
        # Test 1
        m_list, _ = await service.get_all_media(MediaListParams(page=1), student_ids=[s1.id])
        if any(m.id == media_id for m in m_list):
            print("✅ Found media via Student 1")
        else:
            print("❌ Failed to find media via Student 1")

        # Test 2
        m_list2, _ = await service.get_all_media(MediaListParams(page=1), student_ids=[s2.id])
        if any(m.id == media_id for m in m_list2):
            print("✅ Found media via Student 2")
        else:
            print("❌ Failed to find media via Student 2")

        # Cleanup
        await session.delete(media)
        # Should we delete student faces? 
        # await session.delete(sf1) 
        # await session.delete(sf2)
        # await session.delete(s1)
        # await session.delete(s2)
        await session.commit()
        print("🧹 Cleanup Done")

if __name__ == "__main__":
    asyncio.run(test_multi_tagging())
