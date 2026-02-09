import asyncio
import boto3
import logging
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core.database import AsyncSessionLocal
from app.models.media import Media, MediaFolder
from app.core.settings import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("cleanup_orphans")

async def cleanup_orphaned_media():
    """
    Iterates through all media records, checks if the file exists in S3,
    and deletes the record if the file is missing.
    """
    print(f"Starting cleanup for Bucket: {settings.S3_BUCKET_NAME}")
    
    if not settings.S3_BUCKET_NAME:
        print("Error: S3_BUCKET_NAME is not set in .env")
        return

    # Initialize S3 client (synchronous boto3 is fine for this script)
    s3_client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )

    async with AsyncSessionLocal() as session:
        # Fetch all media with their folders
        # We need the folder to construct the S3 key: branch_{branch_id}/{filename}
        stmt = select(Media).options(selectinload(Media.folder))
        result = await session.execute(stmt)
        all_media = result.scalars().all()

        print(f"Found {len(all_media)} media records in database. Checking S3...")

        orphaned_count = 0
        error_count = 0

        for media in all_media:
            try:
                # Construct S3 Key
                if not media.folder:
                    print(f"Skipping Media {media.id}: No folder associated.")
                    continue
                
                # Logic from app/services/ai_service.py
                s3_key = f"branch_{media.folder.branch_id}/{media.filename}"
                
                # Check existenc using head_object
                try:
                    s3_client.head_object(Bucket=settings.S3_BUCKET_NAME, Key=s3_key)
                    # output nothing if exists to keep logs clean
                    pass 
                except s3_client.exceptions.ClientError as e:
                    if e.response['Error']['Code'] == "404":
                        # File missing!
                        print(f"MISSING: {s3_key} (Media ID: {media.id}) -> DELETING DB RECORD")
                        await session.delete(media)
                        orphaned_count += 1
                    else:
                        print(f"Error checking {s3_key}: {e}")
                        error_count += 1

            except Exception as e:
                print(f"Unexpected error processing media {media.id}: {e}")
                error_count += 1

        if orphaned_count > 0:
            print(f"Committing deletion of {orphaned_count} records...")
            await session.commit()
            print("SUCCESS: Cleanup complete.")
        else:
            print("No orphaned records found. Database is in sync.")

if __name__ == "__main__":
    asyncio.run(cleanup_orphaned_media())
