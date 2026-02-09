
import asyncio
import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from app.models.student import Student, StudentFace
from app.models.media import Media, MediaFolder
from sqlalchemy import select, delete
import boto3
from app.core.settings import settings

async def cleanup_benchmarking_data():
    """
    Delete all benchmarking students and their associated data:
    - Students with names starting with "Bench Student"
    - Their StudentFace records
    - Their faces from AWS Rekognition
    - Media records from Benchmarking folder
    """
    
    log_file = open('cleanup_log.txt', 'w', encoding='utf-8')
    
    def log(msg):
        print(msg)
        log_file.write(msg + '\n')
    
    log("=" * 60)
    log("Benchmarking Data Cleanup")
    log("=" * 60)
    
    # Setup Rekognition client
    rekognition = boto3.client(
        "rekognition",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    
    async with AsyncSessionLocal() as session:
        # 1. Find all benchmarking students
        log("\n[1/5] Finding benchmarking students...")
        result = await session.execute(
            select(Student).where(Student.name.like("Bench Student%"))
        )
        students = result.scalars().all()
        student_ids = [s.id for s in students]
        
        log(f"Found {len(students)} benchmarking students")
        
        if len(students) == 0:
            log("No benchmarking students found. Nothing to delete.")
            log_file.close()
            return
        
        # 2. Delete Media records FIRST (to avoid foreign key constraint)
        log("\n[2/5] Deleting Media records for these students...")
        media_result = await session.execute(
            select(Media).where(Media.student_id.in_(student_ids))
        )
        media_records = media_result.scalars().all()
        
        if media_records:
            await session.execute(
                delete(Media).where(Media.student_id.in_(student_ids))
            )
            await session.commit()
            log(f"OK: Deleted {len(media_records)} Media records")
        else:
            log("No media records found for these students")
        
        # 3. Delete their faces from Rekognition
        log("\n[3/5] Deleting faces from AWS Rekognition...")
        face_result = await session.execute(
            select(StudentFace).where(StudentFace.student_id.in_(student_ids))
        )
        student_faces = face_result.scalars().all()
        
        face_ids = [sf.face_id for sf in student_faces]
        
        if face_ids:
            log(f"Deleting {len(face_ids)} faces from Rekognition...")
            batch_size = 4096
            deleted_count = 0
            
            for i in range(0, len(face_ids), batch_size):
                batch = face_ids[i:i+batch_size]
                try:
                    response = rekognition.delete_faces(
                        CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
                        FaceIds=batch
                    )
                    deleted_count += len(response.get('DeletedFaces', []))
                except Exception as e:
                    log(f"  Warning: {str(e)}")
            
            log(f"OK: Deleted {deleted_count} faces from Rekognition")
        
        # 4. Delete StudentFace records
        log("\n[4/5] Deleting StudentFace records...")
        await session.execute(
            delete(StudentFace).where(StudentFace.student_id.in_(student_ids))
        )
        await session.commit()
        log(f"OK: Deleted {len(student_faces)} StudentFace records")
        
        # 5. Delete Student records
        log("\n[5/5] Deleting Student records...")
        await session.execute(
            delete(Student).where(Student.name.like("Bench Student%"))
        )
        await session.commit()
        log(f"OK: Deleted {len(students)} Student records")
    
    log("\n" + "=" * 60)
    log("Cleanup Complete!")
    log("=" * 60)
    log_file.close()

if __name__ == "__main__":
    asyncio.run(cleanup_benchmarking_data())
