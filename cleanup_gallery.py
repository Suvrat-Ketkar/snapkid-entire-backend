import asyncio
import sys
import os
from sqlalchemy import select, delete

# Add project root to path
sys.path.append(os.getcwd())

from app.models.media import Media
from app.core.database import AsyncSessionLocal

async def cleanup_data():
    print("🧹 Cleaning up placeholder data...")
    async with AsyncSessionLocal() as session:
        # Find all media with placehold.co URL
        query = delete(Media).where(Media.url.like("%placehold.co%"))
        result = await session.execute(query)
        await session.commit()
        
        print(f"✅ Deleted {result.rowcount} placeholder items.")

if __name__ == "__main__":
    asyncio.run(cleanup_data())
