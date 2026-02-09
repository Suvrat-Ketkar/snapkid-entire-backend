import asyncio
import sys
import os

# Add project root to path
sys.path.append(os.getcwd())

from app.core.database import AsyncSessionLocal
from app.services.media_service import MediaService
from app.core.storage import storage
from app.services.media_service import MediaFolderService
from sqlalchemy import select
from app.models.media import Media

async def clear_all_media():
    print("Starting media cleanup...")
    async with AsyncSessionLocal() as session:
        # Get all media
        stmt = select(Media)
        result = await session.execute(stmt)
        all_media = result.scalars().all()
        
        print(f"Found {len(all_media)} media items.")
        
        folder_service = MediaFolderService(session)
        media_service = MediaService(session)
        
        for media in all_media:
            print(f"Deleting media {media.id} ({media.filename})...")
            
            # Get folder for S3 key
            folder = await folder_service.get_folder_by_id(media.folder_id)
            if folder:
                s3_folder = f"branch_{folder.branch_id}"
                try:
                    await storage.delete_file(media.filename, s3_folder)
                    print(f"  - Deleted from S3")
                except Exception as e:
                    print(f"  - Failed S3 delete: {e}")
            
            # Delete from DB
            await media_service.delete_media(media.id)
            print(f"  - Deleted from DB")
            
        await session.commit()
        print("Cleanup complete!")

if __name__ == "__main__":
    asyncio.run(clear_all_media())
