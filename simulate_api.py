import asyncio
import sys
import os
from uuid import UUID

# Add current directory to path
sys.path.append(os.getcwd())

from app.core.database import AsyncSessionLocal
from app.models.user import User
from app.api.media import get_media_for_review
from app.schemas.media import MediaStatus

async def simulate_api():
    async with AsyncSessionLocal() as session:
        # Find the Owner user
        result = await session.execute(select(User).where(User.name == "Owner Sunshine Preschool"))
        user = result.scalar_one_or_none()
        
        if not user:
            print("❌ User not found")
            return
            
        print(f"👤 Simulating for user: {user.name} (ID: {user.id}, Role: {user.role.value})")
        
        # Mock current_user dict as provided by dependency
        current_user = {
            "sub": str(user.id),
            "phone": user.phone,
            "role": user.role.value
        }
        
        # Test 1: REVIEW Tab (Status=None)
        print("\n--- TEST 1: All Reviewable (Status=None) ---")
        try:
            response = await get_media_for_review(
                current_user=current_user,
                session=session
            )
            print(f"Total media returned: {response.total}")
            for m in response.media:
                print(f" - Media: {m.original_filename}, Status: {m.status.value}, PresignedURL: {'✅ Yes' if m.presigned_url else '❌ No'}")
        except Exception as e:
            print(f"❌ Error in Test 1: {e}")
            
        # Test 2: ACCEPTED Tab (Status=ai_approved)
        print("\n--- TEST 2: ACCEPTED Tab (Status=ai_approved) ---")
        try:
            response = await get_media_for_review(
                status=MediaStatus.AI_APPROVED,
                current_user=current_user,
                session=session
            )
            print(f"Total media returned: {response.total}")
        except Exception as e:
            print(f"❌ Error in Test 2: {e}")

if __name__ == "__main__":
    from sqlalchemy.future import select
    asyncio.run(simulate_api())
