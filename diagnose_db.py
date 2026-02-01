
import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.media import Media, MediaStatus
import json
import sys

async def check():
    async with AsyncSessionLocal() as session:
        stmt = select(Media).order_by(Media.created_at.desc()).limit(10)
        result = await session.execute(stmt)
        medias = result.scalars().all()
        
        print(f"Checking last 10 media items...")
        for m in medias:
            print(f"ID: {m.id} | Status: {m.status.value}")
            if m.ai_metadata:
                err = m.ai_metadata.get('error')
                err_type = m.ai_metadata.get('error_type')
                if err:
                    print(f"  Error: {err} ({err_type})")
                else:
                    # Print summary of metadata
                    meta = m.ai_metadata
                    print(f"  Mode: {meta.get('processing_mode')}")
                    print(f"  Face Count: {meta.get('local_face_count')}")
                    print(f"  Matches: {len(meta.get('matched_students', []))}")
                    if meta.get('local_blur_scores'):
                        print(f"  Blur Scores: {meta.get('local_blur_scores')}")
            print("-" * 40)

if __name__ == '__main__':
    asyncio.run(check())
