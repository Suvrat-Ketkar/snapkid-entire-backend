
import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.media import Media, MediaStatus
import json

async def check():
    async with AsyncSessionLocal() as session:
        stmt = select(Media).order_by(Media.created_at.desc()).limit(3)
        result = await session.execute(stmt)
        medias = result.scalars().all()
        
        for m in medias:
            print(f"ID: {m.id} | Status: {m.status.value}")
            if m.ai_metadata:
                err = m.ai_metadata.get('error')
                if err:
                    print(f"  Error: {err}")
                    print(f"  Type: {m.ai_metadata.get('error_type')}")
                else:
                    print(f"  Metadata: {json.dumps(m.ai_metadata)[:100]}...")
            print("---")

if __name__ == '__main__':
    asyncio.run(check())
