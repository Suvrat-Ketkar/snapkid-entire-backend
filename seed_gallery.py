import asyncio
import sys
import os
from uuid import uuid4
from datetime import datetime
from sqlalchemy import select

# Add project root to path
sys.path.append(os.getcwd())

from app.models.media import Media, MediaStatus, MediaType, MediaFolder
from app.core.database import AsyncSessionLocal
from app.models.branch import Branch
from app.models.user import User

async def seed_data():
    print("🌱 Seeding Data for Gallery Verification...")
    
    async with AsyncSessionLocal() as session:
        # 1. Ensure a Folder exists (or create one)
        result = await session.execute(select(MediaFolder))
        folder = result.scalars().first()
        
        if not folder:
            print("⚠️ No folder found. Creating dummy folder...")
            # Need a user/branch first usually, but let's see if we can cheat or find one
            # Assuming at least one user branch exists or we fail.
            # Actually, let's just query a branch.
            b_res = await session.execute(select(Branch))
            branch = b_res.scalars().first()
            if not branch:
                 # Create minimal branch/user/folder if completely empty
                 print("Creating Branch...")
                 branch = Branch(id=uuid4(), name="Seed Branch", address="addr", city="city", country="ctry", timezone="UTC", branch_type="School")
                 session.add(branch)
                 await session.flush()
            
            u_res = await session.execute(select(User))
            user = u_res.scalars().first()
            if not user:
                 print("Creating User...")
                 user = User(id=uuid4(), email="seed@test.com", password_hash="hash", full_name="Seed User", role="admin") # user model might differ
                 session.add(user)
                 await session.flush()

            folder = MediaFolder(id=uuid4(), name="Seed Folder", branch_id=branch.id, created_by=user.id)
            session.add(folder)
            await session.commit()
            print(f"✅ Created Folder: {folder.name}")
        
        print(f"📂 Using Folder: {folder.name}")

        # 2. Create Media Items for each status
        statuses = [
            (MediaStatus.REVIEW_REQUIRED, "manual_review.jpg", "Manual Review Image"),
            (MediaStatus.AI_APPROVED, "accepted.jpg", "Accepted Image"),
            (MediaStatus.AI_REJECTED, "rejected.jpg", "Rejected Image"),
            (MediaStatus.PUBLISHED_TO_PARENTS, "shared.jpg", "Shared Image"),
            (MediaStatus.PENDING, "pending.jpg", "Pending Image")
        ]

        for status, filename, desc in statuses:
             media_id = uuid4()
             media = Media(
                id=media_id,
                filename=filename,
                original_filename=filename,
                url=f"https://placehold.co/600x400?text={desc.replace(' ', '+')}",  # Use placeholder image
                media_type=MediaType.PHOTO,
                folder_id=folder.id,
                uploaded_by=folder.created_by, # Assume folder has created_by
                status=status,
                is_blurred=False,
                crying_detected=False,
                faces_detected=1
            )
             session.add(media)
             print(f"   - Added {filename} ({status})")

        await session.commit()
        print("✅ Seeding Complete! Refresh the Gallery.")

if __name__ == "__main__":
    asyncio.run(seed_data())
