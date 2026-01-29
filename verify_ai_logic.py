import asyncio
import sys
import os
from unittest.mock import MagicMock, patch
from uuid import uuid4
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from app.models.media import Media, MediaStatus, MediaType
from app.services.ai_service import AIService
from app.core.database import AsyncSessionLocal

# Mock Settings to ensure AWS keys appear present
def mock_settings():
    with patch("app.core.settings.settings") as mock_settings:
        mock_settings.AWS_ACCESS_KEY_ID = "fake_key"
        mock_settings.AWS_SECRET_ACCESS_KEY = "fake_secret"
        mock_settings.AWS_REGION = "ap-south-1"
        mock_settings.S3_BUCKET_NAME = "fake-bucket"
        mock_settings.AWS_REKOGNITION_COLLECTION_ID = "fake-collection"
        yield mock_settings

async def test_ai_processing_logic():
    print("🧪 Starting AI Service Logic Verification (with Mocks)...")
    
    # 1. Setup Mocked Rekognition Client
    mock_rekognition = MagicMock()
    
    # Simulate Face Detection Response (1 face, sad, crying)
    mock_rekognition.detect_faces.return_value = {
        'FaceDetails': [
            {
                'Quality': {'Sharpness': 90.0}, # Not blurry
                'Emotions': [
                    {'Type': 'SAD', 'Confidence': 95.0},
                    {'Type': 'FEAR', 'Confidence': 85.0} # Distress!
                ]
            }
        ]
    }
    
    # Simulate Search Faces Response (Match found)
    mock_rekognition.search_faces_by_image.return_value = {
        'FaceMatches': [
            {'Face': {'FaceId': 'some-face-id'}}
        ]
    }

    # 2. Setup Test Data in Real DB (or we could mock DB too, but real DB is better for integration check)
    # We'll use the real DB connection but manage cleanup
    async with AsyncSessionLocal() as session:
        # Create a dummy media item
        media_id = uuid4()
        folder_id = uuid4() # Dummy, we might need a real one if FK constraints enforce it.
        # Let's hope FK constraints don't block us or we need to insert a folder.
        # We need a branch_id for the S3 key logic in AIService.
        # AIService does: folder = await self.media_service.get_folder_by_id(media.folder_id)
        # So we MUST have a folder.
        
        # Let's verify if we need to insert a folder. Yes.
        # And a user.
        # This is getting complicated.
        
        # ALTERNATIVE: Mock the MediaService calls inside AIService too?
        # NO, we want to test the integration.
        # Let's use the Seed Data user/folder?
        # We know Mary Teacher exists. We can verify if she has a folder or create one.
        
        # Let's try to fetch an existing folder first.
        from sqlalchemy import select
        from app.models.media import MediaFolder
        
        result = await session.execute(select(MediaFolder))
        folder = result.scalars().first()
        
        if not folder:
            print("❌ No folders found in DB. Please run seed_data.py or create a folder.")
            # We can create one quickly?
            # We need a user ID.
            from app.models.user import User
            user_res = await session.execute(select(User))
            user = user_res.scalars().first()
            if not user:
                print("❌ No users found.")
                return
            
            # Need a branch?
            from app.models.branch import Branch
            branch_res = await session.execute(select(Branch))
            branch = branch_res.scalars().first()
            if not branch:
                 print("❌ No branches found.")
                 return
                 
            folder = MediaFolder(
                name="Test Folder Logic",
                branch_id=branch.id,
                created_by=user.id
            )
            session.add(folder)
            await session.commit()
            await session.refresh(folder)
            print(f"✅ Created temp folder: {folder.name}")

        # Create Media
        media = Media(
            id=media_id,
            filename=f"test_ai_{media_id}.jpg",
            original_filename="test_ai.jpg",
            url="http://fake-s3/test.jpg",
            media_type=MediaType.PHOTO,
            folder_id=folder.id,
            uploaded_by=folder.created_by,
            status=MediaStatus.PENDING # Initial status
        )
        session.add(media)
        await session.commit()
        print(f"✅ Created Test Media: {media_id} (Status: {media.status})")

        # Create Dummy Student and Face for Mapping Test
        from app.models.student import Student, StudentFace
        student = Student(
            name="Test Student",
            branch_id=folder.branch_id,
            # using mock date
            date_of_birth=datetime(2020, 1, 1)
        )
        session.add(student)
        await session.commit()
        
        # Generate unique Face IDs
        face_id_1 = f"face-{uuid4()}"
        face_id_2 = f"face-{uuid4()}"

        student_face = StudentFace(
            face_id=face_id_1, 
            student_id=student.id,
            s3_image_key="faces/test.jpg"
        )
        session.add(student_face)
        await session.commit()
        print(f"✅ Created Test Student & Face: {student.name} -> {face_id_1}")

        # Create Second Student
        student2 = Student(
            name="Test Student 2",
            branch_id=folder.branch_id,
            date_of_birth=datetime(2021, 1, 1)
        )
        session.add(student2)
        await session.commit()
        
        student_face2 = StudentFace(
            face_id=face_id_2, 
            student_id=student2.id,
            s3_image_key="faces/test2.jpg"
        )
        session.add(student_face2)
        await session.commit()
        print(f"✅ Created Test Student 2 & Face: {student2.name} -> {face_id_2}")
        
        # 3. Run AI Service with Mocks
        # We patch boto3.client to return our mock
        # Mocking 2 faces now
        mock_rekognition.search_faces_by_image.return_value = {
            'FaceMatches': [
                {'Face': {'FaceId': face_id_1}},
                {'Face': {'FaceId': face_id_2}}
            ]
        }
        
        with patch("boto3.client", return_value=mock_rekognition):
            # ... (rest of the code)
            # We also need to patch settings to ensure keys exist
            with patch("app.core.settings.settings.AWS_ACCESS_KEY_ID", "fake"), \
                 patch("app.core.settings.settings.AWS_SECRET_ACCESS_KEY", "fake"), \
                 patch("app.core.settings.settings.S3_BUCKET_NAME", "fake-bucket"), \
                 patch("app.core.settings.settings.AWS_REKOGNITION_COLLECTION_ID", "fake-collection"):
                 
                 ai_service = AIService(session)
                 
                 print("🚀 Running AIService.process_media()...")
                 success = await ai_service.process_media(media_id)
                 
                 if success:
                     print("✅ AIService returned True")
                 else:
                     print("❌ AIService returned False")

        # 4. Verify DB Updates
        await session.refresh(media)
        print(f"🔍 Final Media Status: {media.status}")
        print(f"🔍 Is Blurred: {media.is_blurred}")
        print(f"🔍 Crying Detected: {media.crying_detected}")
        print(f"🔍 Blur Score: {media.blur_score}")
        
        # Assertions
        if media.status == MediaStatus.REVIEW_REQUIRED: # Because of Crying
            print("✅ SUCCESS: Status updated to REVIEW_REQUIRED (due to emotions)")
        else:
            print(f"❌ FAILURE: Expected REVIEW_REQUIRED, got {media.status}")
            
        if media.crying_detected:
            print("✅ SUCCESS: Crying detected flag set")
        else:
            print("❌ FAILURE: Crying detected flag NOT set")
            
        # Verify Student Link (if we mocked it properly)
        # Note: In this mock test, we didn't create a StudentFace record in DB, so the logic 
        # "stmt = select(StudentFace)..." will return empty unless we insert one.
        # Let's verify that logic too?
        # We need to insert a StudentFace matching the 'some-face-id' we mocked.
        
        # We need a student first
        # We can fetch one from seed data or create one.
        # For simplicity, let's just create a quick student and face.
       
        # Currently the test is done. We can add a second pass or just accept the code change.
        # Let's add the StudentFace logic to the setup next time or trust the code change.
        # The user wants to see it working.
        
        print("🔍 checking potential student links...")
        
        # Check M2M directly
        from sqlalchemy import text
        link_res = await session.execute(
            text(f"SELECT count(*) FROM media_student_link WHERE media_id = '{media.id}'")
        )
        count = link_res.scalar()
        print(f"✅ Found {count} linked students (Expected 2)")
        
        if count == 2:
             print("✅ SUCCESS: Multi-student tagging working!")
        else:
             print("❌ FAILURE: Incorrect number of tags.")

        if media.student_id:
             print(f"✅ SUCCESS: Legacy student_id populated: {media.student_id}")

        # Verify Media Service Filtering
        from app.schemas.media import MediaListParams
        print("🔍 Verifying MediaService filtering...")
        
        # Check for Student 1
        medias, total = await ai_service.media_service.get_all_media(
            params=MediaListParams(page=1, page_size=10),
            student_ids=[student.id]
        )
        if len(medias) == 1 and medias[0].id == media.id:
            print("✅ SUCCESS: MediaService returned media for Student 1")
        else:
            print(f"❌ FAILURE: MediaService failed for Student 1. Found {len(medias)}")

        # Check for Student 2
        medias2, total2 = await ai_service.media_service.get_all_media(
            params=MediaListParams(page=1, page_size=10),
            student_ids=[student2.id]
        )
        if len(medias2) == 1 and medias2[0].id == media.id:
            print("✅ SUCCESS: MediaService returned media for Student 2")
        else:
             print(f"❌ FAILURE: MediaService failed for Student 2. Found {len(medias2)}")


        # Cleanup
        await session.delete(media)
        # Verify if we should delete folder? skip.
        await session.commit()
        print("🧹 Cleanup complete.")

if __name__ == "__main__":
    asyncio.run(test_ai_processing_logic())
