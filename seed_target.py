import asyncio
import sys
import os
from uuid import uuid4
from sqlalchemy import select

# Add project root to path
sys.path.append(os.getcwd())

from app.models.branch import Branch
from app.models.media import MediaFolder, Media, MediaType, MediaStatus
from app.core.database import AsyncSessionLocal
from app.models.user import User

async def seed_target_branch():
    print("🔍 Finding target branch...")
    async with AsyncSessionLocal() as session:
        # Try to find "Little Monarch"
        # Since I can't use ILIKE easily with just objects in simple select sometimes depending on imports, 
        # I'll fetch all and filter python side to be safe/lazy
        result = await session.execute(select(Branch))
        branches = result.scalars().all()
        
        target_branch = None
        for b in branches:
            print(f" - Found Branch: {b.name} ({b.id})")
            if "Monarch" in b.name or "Little" in b.name:
                target_branch = b
                break
        
        if not target_branch:
            print("⚠️ 'Little Monarch' not found. Using the first available branch.")
            if branches:
                target_branch = branches[0]
            else:
                print("❌ No branches found at all!")
                return

        print(f"✅ Targeting Branch: {target_branch.name} ({target_branch.id})")

        # Find a folder in this branch
        f_res = await session.execute(select(MediaFolder).where(MediaFolder.branch_id == target_branch.id))
        folder = f_res.scalars().first()
        
        if not folder:
            print("creating folder...")
            # We need a user to create a folder usually
            u_res = await session.execute(select(User)) # Any user?
            user = u_res.scalars().first()
            if not user:
                print("No user found, can't create folder properly. Creating dummy user.")
                user = User(id=uuid4(), email="admin@test.com", password_hash="hash", full_name="Admin", role="admin")
                session.add(user)
                await session.flush()
                
            folder = MediaFolder(id=uuid4(), name="Gallery Test Folder", branch_id=target_branch.id, created_by=user.id)
            session.add(folder)
            await session.commit()
            print(f"✅ Created Folder: {folder.name}")
        else:
            print(f"📂 Using Folder: {folder.name}")
            
        # Seed Media into this folder
        print("🌱 Seeding media...")
        statuses = [
            (MediaStatus.REVIEW_REQUIRED, "manual_review.jpg", "Manual Review"),
            (MediaStatus.AI_APPROVED, "accepted.jpg", "Accepted"),
            (MediaStatus.AI_REJECTED, "rejected.jpg", "Rejected"),
            (MediaStatus.PUBLISHED_TO_PARENTS, "shared.jpg", "Shared"),
            (MediaStatus.PENDING, "pending.jpg", "Pending")
        ]

        for status, filename, desc in statuses:
             media_id = uuid4()
             media = Media(
                id=media_id,
                filename=filename,
                original_filename=filename,
                url=f"https://placehold.co/600x400/png?text={desc.replace(' ', '+')}",
                media_type=MediaType.PHOTO,
                folder_id=folder.id,
                uploaded_by=folder.created_by,
                status=status,
                is_blurred=False,
                crying_detected=False,
                faces_detected=1,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
             session.add(media)
        
        await session.commit()
        print("✅ Seeding Complete for Target Branch!")

if __name__ == "__main__":
    from datetime import datetime
    asyncio.run(seed_target_branch())
