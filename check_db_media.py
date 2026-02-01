import asyncio
import sys
import os

# Add current directory to path
sys.path.append(os.getcwd())

from app.core.database import AsyncSessionLocal
from app.models.media import Media, MediaFolder
from sqlalchemy.future import select
from sqlalchemy import func

async def check_db_media():
    async with AsyncSessionLocal() as session:
        print("--- DATABASE SUMMARY ---")
        
        # Count all media
        total_media = await session.execute(select(func.count(Media.id)))
        print(f"TOTAL_MEDIA_COUNT: {total_media.scalar()}")
        
        # Count by status
        from app.models.media import MediaStatus
        for status in MediaStatus:
            count = await session.execute(select(func.count(Media.id)).where(Media.status == status))
            print(f"COUNT_{status.value}: {count.scalar()}")
            
        # Check folders
        total_folders = await session.execute(select(func.count(MediaFolder.id)))
        print(f"TOTAL_FOLDERS: {total_folders.scalar()}")
        print("--- END ---")

if __name__ == "__main__":
    asyncio.run(check_db_media())
