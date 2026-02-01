import asyncio
import sys
import os
from uuid import UUID

# Add current directory to path
sys.path.append(os.getcwd())

from app.core.database import AsyncSessionLocal
from app.models.media import Media, MediaFolder
from app.models.user import User
from app.models.branch import Branch
from app.models.branch_assignment import BranchAssignment
from sqlalchemy.future import select

async def check_alignment():
    async with AsyncSessionLocal() as session:
        print("--- START ---")
        branches = (await session.execute(select(Branch))).scalars().all()
        for b in branches:
            print(f"BRANCH|{b.name}|{b.id}")
            
        folders = (await session.execute(select(MediaFolder))).scalars().all()
        for f in folders:
            print(f"FOLDER|{f.name}|{f.branch_id}|{f.id}")
            
        users = (await session.execute(select(User))).scalars().all()
        for u in users:
            print(f"USER|{u.name}|{u.role.value}|{u.id}")
            
        assignments = (await session.execute(select(BranchAssignment))).scalars().all()
        for a in assignments:
            print(f"ASSIGN|{a.user_id}|{a.branch_id}")
            
        media = (await session.execute(select(Media))).scalars().all()
        for m in media:
            f = (await session.execute(select(MediaFolder).where(MediaFolder.id == m.folder_id))).scalar_one_or_none()
            bid = f.branch_id if f else "NONE"
            print(f"MEDIA|{m.id}|{m.status.value}|{bid}|{m.filename}|{m.original_filename}")
        print("--- END ---")

if __name__ == "__main__":
    asyncio.run(check_alignment())
