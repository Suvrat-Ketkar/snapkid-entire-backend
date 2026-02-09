
import asyncio
import sys
import os
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.user import User, UserRole
from app.models.branch_assignment import BranchAssignment
from app.models.branch import Branch

sys.path.append(os.getcwd())

async def debug_teacher():
    async with AsyncSessionLocal() as session:
        print("\n--- TEACHERS ---")
        # Find all teachers
        result = await session.execute(select(User).where(User.role == UserRole.TEACHER))
        teachers = result.scalars().all()
        
        for t in teachers:
            print(f"Teacher: {t.name} | ID: {t.id} | SchoolID: {t.school_id}")
            
            # Check for assignments
            assign_result = await session.execute(
                select(BranchAssignment).where(BranchAssignment.user_id == t.id)
            )
            assignments = assign_result.scalars().all()
            
            if assignments:
                for a in assignments:
                    print(f"  -> Assigned to Branch: {a.branch_id}")
            else:
                print("  -> NO BRANCH ASSIGNMENTS")
                
                # Check if we should auto-assign to main branch (if single branch exists in school)
                if t.school_id:
                     branches_result = await session.execute(
                         select(Branch).where(Branch.school_id == t.school_id)
                     )
                     branches = branches_result.scalars().all()
                     print(f"  -> Available Branches in School: {[b.name for b in branches]}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(debug_teacher())
