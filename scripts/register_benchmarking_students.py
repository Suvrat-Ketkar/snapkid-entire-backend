
import asyncio
import os
import sys
import boto3
import mimetypes
from pathlib import Path
from uuid import uuid4
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession
from botocore.exceptions import ClientError

# Add parent directory to path to allow importing app modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from app.core.settings import settings
from app.models.student import Student, StudentFace
from app.models.branch import Branch
from app.models.school_class import SchoolClass
from app.services.student_service import StudentService
from app.services.branch_assignment_service import BranchAssignmentService

# Configuration
BENCHMARKING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Benchmarking", "data", "multiid-bench", "images")

# Setup Logging
import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def get_first_branch(session: AsyncSession):
    """Get the first available branch to assign students to."""
    result = await session.execute(select(Branch).limit(1))
    branch = result.scalars().first()
    return branch

async def register_student(session: AsyncSession, branch_id, school_id, folder_name, image_path, suffix, rekognition, s3_client):
    """Register a single student and index their face."""
    
    student_name_base = f"Bench Student {folder_name}"
    student_name = f"{student_name_base} {suffix}"
    
    # Check if student already exists (rough check by name to verify idempotency)
    # Ideally we should check by something unique, but for benchmarking names are fine
    # This script assumes clean run or handles duplicates by creating new ones (or we can skip).
    # For now, let's just create new ones to ensure we get the IDs.
    
    from datetime import datetime
    import traceback

    # Create Student
    try:
        student = Student(
            name=student_name,
            date_of_birth=datetime(2020, 1, 1), # Fixed: Use datetime object
            gender="Male" if "test" in suffix else "Female",
            father_name=f"Father {folder_name}",
            father_phone=f"99{folder_name[-8:]}",
            branch_id=branch_id,
            school_id=school_id,
            medical_notes="Benchmarking Entry"
        )
        session.add(student)
        await session.commit()
        await session.refresh(student)
        logger.info(f"Created student: {student.name} ({student.id})")
    except Exception as e:
        logger.error(f"Failed to register student {student_name}: {e}")
        traceback.print_exc()
        await session.rollback()
        return

    # Upload Image to S3
    file_ext = os.path.splitext(image_path)[1]
    filename = f"{uuid4()}{file_ext}"
    s3_key = f"students_images/{student.id}/{filename}"
    
    try:
        s3_client.upload_file(image_path, settings.S3_BUCKET_NAME, s3_key, ExtraArgs={'ContentType': mimetypes.guess_type(image_path)[0]})
        s3_url = f"https://{settings.S3_BUCKET_NAME}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}" # Approximate URL
        logger.info(f"Uploaded image to S3: {s3_key}")
    except Exception as e:
        logger.error(f"Failed to upload image {image_path}: {e}")
        return

    # Index Face in Rekognition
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
            return

        face_id = face_records[0]['Face']['FaceId']
        logger.info(f"Indexed face: {face_id}")

        # Save StudentFace
        student_face = StudentFace(
            face_id=face_id,
            student_id=student.id,
            s3_image_key=s3_key,
            s3_image_url=s3_url,
            is_active=True
        )
        session.add(student_face)
        await session.commit()
        logger.info(f"Linked face {face_id} to student {student.id}")

    except Exception as e:
        logger.error(f"Failed to index face for {student.name}: {e}")


async def main():
    if not os.path.exists(BENCHMARKING_DIR):
        logger.error(f"Benchmarking directory not found: {BENCHMARKING_DIR}")
        return

    # AWS Clients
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
        branch = await get_first_branch(session)
        if not branch:
            logger.error("No branch found in database. Please seed data first.")
            return
        
        logger.info(f"Using Branch: {branch.name} ({branch.id})")
        
        # Iterate folders
        folders = sorted([f for f in os.listdir(BENCHMARKING_DIR) if os.path.isdir(os.path.join(BENCHMARKING_DIR, f))])
        
        for folder_name in folders:
            folder_path = os.path.join(BENCHMARKING_DIR, folder_name)
            
            # Process test_1 and test_2
            for test_file in ["test_1.jpg", "test_2.jpg"]:
                image_path = os.path.join(folder_path, test_file)
                if os.path.exists(image_path):
                    logger.info(f"Processing {folder_name}/{test_file}...")
                    try:
                        await register_student(
                            session, 
                            branch.id, 
                            branch.school_id, 
                            folder_name, 
                            image_path, 
                            test_file.split('.')[0], # "test_1" or "test_2"
                            rekognition, 
                            s3_client
                        )
                    except Exception as e:
                        logger.error(f"Error processing {folder_name}/{test_file}: {e}")
                else:
                    logger.warning(f"File not found: {image_path}")

if __name__ == "__main__":
    asyncio.run(main())
