"""Simplified multi-tagging verification test."""
import asyncio
import sys
import os
import traceback
from unittest.mock import MagicMock, patch
from uuid import uuid4
from datetime import datetime
from sqlalchemy import text, select

sys.path.append(os.getcwd())

from app.models.media import Media, MediaStatus, MediaType, MediaFolder
from app.models.student import Student, StudentFace
from app.services.ai_service import AIService
from app.core.database import AsyncSessionLocal
from app.schemas.media import MediaListParams

async def test():
    print('[TEST] Starting Simplified Multi-Tagging Test...')
    run_id = str(uuid4())[:8]
    media_id = uuid4()
    face_id_1 = f'face1-{run_id}'
    face_id_2 = f'face2-{run_id}'
    
    mock_rekognition = MagicMock()
    mock_rekognition.detect_faces.return_value = {'FaceDetails': [{'Quality': {'Sharpness': 90}}]}
    mock_rekognition.search_faces_by_image.return_value = {
        'FaceMatches': [
            {'Face': {'FaceId': face_id_1}},
            {'Face': {'FaceId': face_id_2}}
        ]
    }

    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(select(MediaFolder))
            folder = result.scalars().first()
            
            if not folder:
                print('[FAIL] No folders found. Run seed_data.py first.')
                return
            
            print(f'[OK] Using Folder: {folder.name}')
            
            # Create Media
            media = Media(
                id=media_id,
                filename=f'test_multi_{run_id}.jpg',
                original_filename='test_multi.jpg',
                url='http://fake-s3/test.jpg',
                media_type=MediaType.PHOTO,
                folder_id=folder.id,
                uploaded_by=folder.created_by,
                status=MediaStatus.PENDING
            )
            session.add(media)
            
            # Create Students and Faces
            s1 = Student(name=f'Student 1 {run_id}', branch_id=folder.branch_id, date_of_birth=datetime(2020,1,1))
            session.add(s1)
            await session.flush()
            
            sf1 = StudentFace(face_id=face_id_1, student_id=s1.id, s3_image_key='faces/1.jpg')
            session.add(sf1)
            
            s2 = Student(name=f'Student 2 {run_id}', branch_id=folder.branch_id, date_of_birth=datetime(2020,1,1))
            session.add(s2)
            await session.flush()
            
            sf2 = StudentFace(face_id=face_id_2, student_id=s2.id, s3_image_key='faces/2.jpg')
            session.add(sf2)
            
            await session.commit()
            print(f'[OK] Created Media and 2 Students ({s1.name}, {s2.name})')
            
            # Save IDs for later use
            s1_id = s1.id
            s2_id = s2.id
            
            session.expunge_all()
            
            # Run AI Service
            with patch('boto3.client', return_value=mock_rekognition), \
                 patch('app.core.settings.settings.AWS_ACCESS_KEY_ID', 'fake'), \
                 patch('app.core.settings.settings.AWS_SECRET_ACCESS_KEY', 'fake'), \
                 patch('app.core.settings.settings.S3_BUCKET_NAME', 'fake-bucket'), \
                 patch('app.core.settings.settings.AWS_REKOGNITION_COLLECTION_ID', 'fake-collection'):
                 
                 ai_service = AIService(session)
                 print('[RUN] Processing Media...')
                 success = await ai_service.process_media(media_id)
                 
                 if not success:
                     print('[FAIL] AI Service failed.')
                     return
                 
                 print('[OK] AI Service processing completed')

            # Verify Results
            result = await session.execute(select(Media).where(Media.id == media_id))
            media = result.scalar_one()
            
            # Check Link Table
            res = await session.execute(
                 text(f"SELECT count(*) FROM media_student_link WHERE media_id = '{media_id}'")
            )
            count = res.scalar()
            print(f'[INFO] Link Count: {count}')
            
            if count == 2:
                print('[PASS] => 2 Students Linked!')
            else:
                print(f'[FAIL] => Expected 2 links, got {count}')
            
            # Check Legacy Column  
            if media.student_id:
                print(f'[OK] Legacy student_id: {media.student_id}')
            else:
                print('[WARN] Legacy student_id is NULL')
            
            # Test MediaService filtering using a fresh session and service
            print('[RUN] Testing MediaService.get_all_media...')
            
        # Use a NEW session for the MediaService test (to avoid issues)
        async with AsyncSessionLocal() as session2:
            from app.services.media_service import MediaService
            media_service = MediaService(session2)
            
            # Test 1: Find via Student 1
            try:
                m_list, _ = await media_service.get_all_media(MediaListParams(page=1), student_ids=[s1_id])
                if any(m.id == media_id for m in m_list):
                    print('[PASS] Found media via Student 1')
                else:
                    print('[FAIL] Failed to find media via Student 1')
            except Exception as e:
                print(f'[ERROR] Error finding via Student 1: {e}')
                traceback.print_exc()
            
            # Test 2: Find via Student 2
            try:
                m_list2, _ = await media_service.get_all_media(MediaListParams(page=1), student_ids=[s2_id])
                if any(m.id == media_id for m in m_list2):
                    print('[PASS] Found media via Student 2')
                else:
                    print('[FAIL] Failed to find media via Student 2')
            except Exception as e:
                print(f'[ERROR] Error finding via Student 2: {e}')
                traceback.print_exc()
        
        # Cleanup
        async with AsyncSessionLocal() as session3:
            result = await session3.execute(select(Media).where(Media.id == media_id))
            media = result.scalar_one_or_none()
            if media:
                await session3.delete(media)
                await session3.commit()
            print('[OK] Cleanup Done')
            
    except Exception as e:
        print(f'[ERROR] {e}')
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test())
