import asyncio
import sys
import os
from sqlalchemy import select

# Add project root to path
sys.path.append(os.getcwd())

from app.models.branch import Branch
from app.models.media import MediaFolder
from app.core.database import AsyncSessionLocal

async def list_branches():
    print("🔍 Searching for Branches and Folders...")
    async with AsyncSessionLocal() as session:
        # List Branches
        result = await session.execute(select(Branch))
        branches = result.scalars().all()
        print(f"Found {len(branches)} branches:")
        for b in branches:
            print(f" - [Branch] {b.name} (ID: {b.id})")
            
            # List Folders in this branch
            f_res = await session.execute(select(MediaFolder).where(MediaFolder.branch_id == b.id))
            folders = f_res.scalars().all()
            for f in folders:
                 print(f"   -> [Folder] {f.name} (ID: {f.id})")

if __name__ == "__main__":
    asyncio.run(list_branches())
