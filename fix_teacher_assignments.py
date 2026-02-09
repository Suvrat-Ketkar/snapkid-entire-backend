
import asyncio
import sys
import os
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.user import User, UserRole
from app.models.branch import Branch
from app.services.branch_assignment_service import BranchAssignmentService

sys.path.append(os.getcwd())

async def fix_teacher_assignments():
    async with AsyncSessionLocal() as session:
        print("Checking for teachers with no branch assignments...")
        
        # Get all teachers
        result = await session.execute(select(User).where(User.role == UserRole.TEACHER))
        teachers = result.scalars().all()
        
        assignment_service = BranchAssignmentService(session)
        
        for teacher in teachers:
            # Check if already assigned
            assignments = await assignment_service.get_user_assigned_branches(teacher.id)
            if assignments:
                print(f"Teacher {teacher.name} already assigned to: {[b.name for b in assignments]}")
                continue
                
            print(f"Teacher {teacher.name} has NO assignments. Attempting to assign...")
            
            if not teacher.school_id:
                print(f"WARNING: Teacher {teacher.name} has no school_id!")
                continue
                
            # Get branches for this school
            branches_result = await session.execute(
                select(Branch).where(Branch.school_id == teacher.school_id)
            )
            branches = branches_result.scalars().all()
            
            if not branches:
                print(f"WARNING: No branches found for school {teacher.school_id}")
                continue
                
            # Assign to the first branch found
            target_branch = branches[0]
            print(f"Assigning {teacher.name} to {target_branch.name} ({target_branch.id})")
            
            success = await assignment_service.assign_branches_to_user(teacher.id, [target_branch.id])
            if success:
                print(f"SUCCESS: Assigned {teacher.name} to {target_branch.name}")
            else:
                print(f"FAILED: Could not assign {teacher.name}")

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(fix_teacher_assignments())
