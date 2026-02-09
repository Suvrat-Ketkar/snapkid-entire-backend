
import asyncio
import os
import sys
import json
import argparse
import boto3
import mimetypes
from pathlib import Path
from uuid import uuid4
from datetime import datetime

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import AsyncSessionLocal
from app.core.settings import settings
from app.models.media import Media, MediaFolder, MediaType, MediaStatus
from app.models.branch import Branch
from sqlalchemy import select

# Setup Logging
import logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configuration
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REFERENCE_IMAGES_DIR = os.path.join(BASE_DIR, "Benchmarking", "reference")
REF_NEW_DIR = os.path.join(BASE_DIR, "Benchmarking", "ref_new")

class UUIDEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, uuid4().__class__):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return json.JSONEncoder.default(self, obj)

async def get_or_create_benchmark_folder(session):
    from app.models.user import User # Import here for availability in both branches

    # Find a branch first
    result = await session.execute(select(Branch).limit(1))
    branch = result.scalars().first()
    if not branch:
        logger.error("No branch found. Seed data first.")
        return None, None

    # Check for "Benchmarking" folder
    result = await session.execute(select(MediaFolder).where(MediaFolder.name == "Benchmarking"))
    folder = result.scalars().first()
    
    if not folder:
        # Create it
        # We need a user ID for created_by. Let's find a user.
        user_result = await session.execute(select(User).limit(1))
        user = user_result.scalars().first()
        if not user:
             logger.error("No user found.")
             return None, None

        folder = MediaFolder(
            name="Benchmarking",
            description="Folder for AI benchmarking",
            branch_id=branch.id,
            created_by=user.id
        )
        session.add(folder)
        await session.commit()
        await session.refresh(folder)
        logger.info(f"Created Benchmarking folder: {folder.id}")
    else:
        # Need to know the user for uploaded_by in Media
        # Just grab the user who created the folder or any user
        user = await session.get(User, folder.created_by)
        if not user:
             # Fallback
             user_result = await session.execute(select(User).limit(1))
             user = user_result.scalars().first()

    return folder, user

async def process_image(session, folder, user, image_path, mode, s3_client):
    filename = os.path.basename(image_path)
    file_ext = os.path.splitext(filename)[1]
    
    # Unique filename for S3 to avoid collisions if re-running
    unique_filename = f"{uuid4()}{file_ext}"
    s3_key = f"branch_{folder.branch_id}/{unique_filename}"
    
    # Upload to S3
    try:
        s3_client.upload_file(image_path, settings.S3_BUCKET_NAME, s3_key, ExtraArgs={'ContentType': mimetypes.guess_type(image_path)[0]})
        s3_url = f"https://{settings.S3_BUCKET_NAME}.s3.{settings.AWS_REGION}.amazonaws.com/{s3_key}"
    except Exception as e:
        logger.error(f"Failed to upload {filename}: {e}")
        return None

    # Create Media Record
    media = Media(
        filename=unique_filename,
        original_filename=filename,
        url=s3_url,
        media_type=MediaType.PHOTO,
        folder_id=folder.id,
        uploaded_by=user.id,
        status=MediaStatus.PENDING,
        mime_type=mimetypes.guess_type(image_path)[0]
    )
    session.add(media)
    await session.commit()
    await session.refresh(media)

    # Run AI Processing
    try:
        if mode == "HYBRID_LOCAL":
            from app.services.hybrid_ai_service import HybridAIService
            service = HybridAIService(session)
        else:
            from app.services.ai_service import AIService
            service = AIService(session)
            
        start_time = datetime.now()
        success = await service.process_media(media.id)
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        # Refresh to get updated metadata
        await session.refresh(media)
        
        result = {
            "image": filename,
            "media_id": str(media.id),
            "status": media.status,
            "processing_time_seconds": duration,
            "success": success,
            "ai_metadata": media.ai_metadata,
            "faces_detected": media.faces_detected,
            "is_blurred": media.is_blurred,
            "crying_detected": media.crying_detected
        }
        return result

    except Exception as e:
        logger.error(f"Error processing {filename}: {e}")
        import traceback
        traceback.print_exc()
        return {
            "image": filename,
            "error": str(e),
            "success": False
        }

async def main():
    parser = argparse.ArgumentParser(description="Benchmark AI Pipeline")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    args = parser.parse_args()

    output_file = args.output
    output_dir = os.path.dirname(os.path.abspath(output_file))
    if output_dir and not os.path.exists(output_dir):
         os.makedirs(output_dir)

    # S3 Client
    s3_client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )

    mode = settings.AI_PROCESSING_MODE
    logger.info(f"Starting Benchmark using Mode: {mode}")
    
    results = []
    
    async with AsyncSessionLocal() as session:
        from app.models.user import User

        folder, user = await get_or_create_benchmark_folder(session)
        if not folder or not user:
            return

        # Get images from ref_new directory (100 multi-person reference images)
        images_to_process = []
        
        if os.path.exists(REF_NEW_DIR):
            for f in os.listdir(REF_NEW_DIR):
                if f.lower().endswith(('.jpg', '.jpeg', '.png')):
                     images_to_process.append(os.path.join(REF_NEW_DIR, f))
        else:
            logger.error(f"ref_new directory not found: {REF_NEW_DIR}")
            return

        images_to_process.sort()
        logger.info(f"Found {len(images_to_process)} images to process from ref_new.")
        
        for i, image_path in enumerate(images_to_process):
            filename = os.path.basename(image_path)
            logger.info(f"Processing {i+1}/{len(images_to_process)}: {filename}")
            
            res = await process_image(session, folder, user, image_path, mode, s3_client)
            if res:
                results.append(res)
    
    # Save Results
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2, cls=UUIDEncoder)
    
    logger.info(f"Benchmark complete. Results saved to {output_file}")

if __name__ == "__main__":
    asyncio.run(main())
