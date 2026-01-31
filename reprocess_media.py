"""Reprocess a single media item that was already processed."""
import asyncio
from uuid import UUID
from app.core.database import AsyncSessionLocal
from app.services.ai_service import get_ai_service
from app.services.media_service import MediaService
from app.models.media import MediaStatus

# The media ID to reprocess
MEDIA_ID = "14dc8e10-62ac-4f4b-bea6-efcc7f9c0131"


async def reprocess_media():
    print(f"Reprocessing media: {MEDIA_ID}")
    
    async with AsyncSessionLocal() as session:
        # Step 1: Reset status to PENDING
        media_service = MediaService(session)
        media = await media_service.get_media_by_id(UUID(MEDIA_ID))
        
        if not media:
            print("❌ Media not found!")
            return
            
        print(f"Current status: {media.status}, is_blurred: {media.is_blurred}")
        
        # Reset to PENDING so it can be reprocessed
        media.status = MediaStatus.PENDING
        media.is_blurred = False
        media.ai_metadata = None
        await session.commit()
        print("✅ Status reset to PENDING")
        
        # Step 2: Run AI processing again
        service = get_ai_service(session)
        result = await service.process_media(UUID(MEDIA_ID))
        
        if result:
            await session.refresh(media)
            print(f"\n✅ Reprocessing complete!")
            print(f"📸 New Status: {media.status}")
            print(f"👤 Student ID: {media.student_id}")
            print(f"🔍 Faces Detected: {media.faces_detected}")
            print(f"🔄 Is Blurred: {media.is_blurred}")
            print(f"📊 Blur Score: {media.blur_score}")
        else:
            print("❌ Reprocessing failed!")


if __name__ == "__main__":
    asyncio.run(reprocess_media())
