
import asyncio
import sys
import os
import boto3
import mimetypes
from pathlib import Path
from uuid import uuid4
from sqlalchemy.future import select
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from app.core.settings import settings
from app.models.student import Student, StudentFace
from app.models.branch import Branch

import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MULTIID_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Benchmarking", "data", "multiid-bench", "images")

async def check_if_duplicate(rekognition, image_bytes, threshold=90.0):
    """Check if face already exists in Rekognition collection"""
    try:
        response = rekognition.search_faces_by_image(
            CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
            Image={'Bytes': image_bytes},
            MaxFaces=1,
            FaceMatchThreshold=threshold
        )
        matches = response.get('FaceMatches', [])
        return len(matches) > 0
    except rekognition.exceptions.InvalidParameterException:
        return False
    except Exception as e:
        logger.warning(f"Duplicate check failed: {e}")
        return False

async def register_student_if_unique(session, branch_id, school_id, folder_name, image_path, suffix, rekognition, s3_client):
    """Register student only if face is unique"""
    
    # Read image
    with open(image_path, 'rb') as f:
        image_bytes = f.read()
    
    # Check for duplicate
    if await check_if_duplicate(rekognition, image_bytes):
        logger.info(f"  DUPLICATE: {folder_name}/{suffix} - skipping")
        return False
    
    # Create student
    student_name = f"MultiID {suffix} {folder_name}"
    
    try:
        student = Student(
            name=student_name,
            date_of_birth=datetime(2015, 1, 1),
            gender="Male" if "A" in suffix else "Female",
            father_name=f"Parent {folder_name}",
            father_phone=f"98{folder_name[-8:]}",
            branch_id=branch_id,
            school_id=school_id,
            medical_notes="MultiID Benchmarking"
        )
        session.add(student)
        await session.commit()
        await session.refresh(student)
        
    except Exception as e:
        logger.error(f"Failed to create student {student_name}: {e}")
        await session.rollback()
        return False
    
    # Upload to S3
    file_ext = os.path.splitext(image_path)[1]
    filename = f"{uuid4()}{file_ext}"
    s3_key = f"students_images/{student.id}/{filename}"
    
    try:
        s3_client.upload_file(
            image_path, 
            settings.S3_BUCKET_NAME, 
            s3_key,
            ExtraArgs={'ContentType': mimetypes.guess_type(image_path)[0]}
        )
        s3_url = f"https://{settings.S3_BUCKET_NAME}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}"
    except Exception as e:
        logger.error(f"Failed to upload {image_path}: {e}")
        return False
    
    # Index in Rekognition
    try:
        response = rekognition.index_faces(
            CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
            Image={'S3Object': {'Bucket': settings.S3_BUCKET_NAME, 'Name': s3_key}},
            ExternalImageId=str(student.id),
            MaxFaces=1,
            QualityFilter="AUTO",
            DetectionAttributes=['ALL']
        )
        
        face_records = response.get('FaceRecords', [])
        if not face_records:
            logger.warning(f"No face detected in {image_path}")
            return False
        
        face_id = face_records[0]['Face']['FaceId']
        
        student_face = StudentFace(
            face_id=face_id,
            student_id=student.id,
            s3_image_key=s3_key,
            s3_image_url=s3_url,
            is_active=True
        )
        session.add(student_face)
        await session.commit()
        
        logger.info(f"  OK: {student.name} registered (Face: {face_id})")
        return True
        
    except Exception as e:
        logger.error(f"Failed to index face for {student_name}: {e}")
        return False

async def main():
    if not os.path.exists(MULTIID_DIR):
        logger.error(f"Directory not found: {MULTIID_DIR}")
        return
    
    rekognition = boto3.client(
        "rekognition",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    s3_client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Branch).limit(1))
        branch = result.scalars().first()
        
        if not branch:
            logger.error("No branch found. Please seed data first.")
            return
        
        logger.info("=" * 60)
        logger.info(f"Branch: {branch.name}")
        logger.info("Duplicate threshold: 90%")
        logger.info("=" * 60)
        
        folders = sorted([f for f in os.listdir(MULTIID_DIR) if os.path.isdir(os.path.join(MULTIID_DIR, f))])
        
        registered = 0
        skipped = 0
        
        for folder_name in folders:
            folder_path = os.path.join(MULTIID_DIR, folder_name)
            logger.info(f"\n[{folder_name}]")
            
            # Person A (test_1)
            test_1 = os.path.join(folder_path, "test_1.jpg")
            if os.path.exists(test_1):
                success = await register_student_if_unique(
                    session, branch.id, branch.school_id, folder_name, test_1, "Person A", rekognition, s3_client
                )
                if success:
                    registered += 1
                else:
                    skipped += 1
            
            # Person B (test_2)
            test_2 = os.path.join(folder_path, "test_2.jpg")
            if os.path.exists(test_2):
                success = await register_student_if_unique(
                    session, branch.id, branch.school_id, folder_name, test_2, "Person B", rekognition, s3_client
                )
                if success:
                    registered += 1
                else:
                    skipped += 1
        
        logger.info("\n" + "=" * 60)
        logger.info(f"Registered: {registered} students")
        logger.info(f"Skipped (duplicates): {skipped}")
        logger.info("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())

