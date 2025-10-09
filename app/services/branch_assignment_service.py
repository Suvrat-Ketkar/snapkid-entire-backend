"""Branch assignment service for managing BRANCH_ADMIN assignments."""

from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import and_, delete

from app.models.branch_assignment import BranchAssignment
from app.models.branch import Branch
from app.models.user import User, UserRole
from typing import Dict


class BranchAssignmentService:
    """Service for managing branch assignments for BRANCH_ADMIN users."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def assign_branches_to_user(
        self, 
        user_id: UUID, 
        branch_ids: List[UUID]
    ) -> bool:
        """Assign multiple branches to a BRANCH_ADMIN user."""
        try:
            # First verify user exists and is BRANCH_ADMIN
            user_result = await self.session.execute(
                select(User).where(User.id == user_id)
            )
            user = user_result.scalar_one_or_none()
            
            # Allow assignments for branch-level roles
            if not user or user.role not in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT]:
                return False
            
            # Clear existing assignments for this user
            await self.session.execute(
                delete(BranchAssignment).where(BranchAssignment.user_id == user_id)
            )
            
            # Create new assignments
            assignments = []
            for branch_id in branch_ids:
                # Verify branch exists and belongs to the same school as the user
                branch_result = await self.session.execute(
                    select(Branch).where(
                        and_(Branch.id == branch_id, Branch.school_id == user.school_id)
                    )
                )
                branch = branch_result.scalar_one_or_none()
                
                if branch:
                    assignment = BranchAssignment(
                        user_id=user_id,
                        branch_id=branch_id
                    )
                    assignments.append(assignment)
            
            if assignments:
                self.session.add_all(assignments)
                await self.session.commit()
                return True
            else:
                await self.session.rollback()
                return False
                
        except IntegrityError:
            await self.session.rollback()
            return False
    
    async def get_user_assigned_branches(self, user_id: UUID) -> List[Branch]:
        """Get all branches assigned to a specific user."""
        result = await self.session.execute(
            select(Branch)
            .join(BranchAssignment, Branch.id == BranchAssignment.branch_id)
            .where(
                (BranchAssignment.user_id == user_id) &
                (Branch.archived == False)
            )
            .order_by(Branch.name)
        )
        return result.scalars().all()
    
    async def get_branch_assigned_users(self, branch_id: UUID) -> List[User]:
        """Get all BRANCH_ADMIN users assigned to a specific branch."""
        result = await self.session.execute(
            select(User)
            .join(BranchAssignment, User.id == BranchAssignment.user_id)
            .where(BranchAssignment.branch_id == branch_id)
            .order_by(User.name)
        )
        return result.scalars().all()
    
    async def is_user_assigned_to_branch(self, user_id: UUID, branch_id: UUID) -> bool:
        """Check if a user is assigned to a specific branch."""
        result = await self.session.execute(
            select(BranchAssignment)
            .where(
                and_(
                    BranchAssignment.user_id == user_id,
                    BranchAssignment.branch_id == branch_id
                )
            )
        )
        return result.scalar_one_or_none() is not None
    
    async def remove_user_from_branch(self, user_id: UUID, branch_id: UUID) -> bool:
        """Remove a user's assignment to a specific branch."""
        try:
            result = await self.session.execute(
                delete(BranchAssignment)
                .where(
                    and_(
                        BranchAssignment.user_id == user_id,
                        BranchAssignment.branch_id == branch_id
                    )
                )
            )
            
            if result.rowcount > 0:
                await self.session.commit()
                return True
            else:
                await self.session.rollback()
                return False
                
        except Exception:
            await self.session.rollback()
            return False
    
    async def get_all_assignments_for_school(self, school_id: UUID) -> List[dict]:
        """Get all branch assignments for users in a specific school."""
        result = await self.session.execute(
            select(BranchAssignment, User.name, Branch.name)
            .join(User, BranchAssignment.user_id == User.id)
            .join(Branch, BranchAssignment.branch_id == Branch.id)
            .where(User.school_id == school_id)
            .order_by(User.name, Branch.name)
        )
        
        assignments = []
        for assignment, user_name, branch_name in result.fetchall():
            assignments.append({
                "id": assignment.id,
                "user_id": assignment.user_id,
                "branch_id": assignment.branch_id,
                "user_name": user_name,
                "branch_name": branch_name,
                "created_at": assignment.created_at,
                "updated_at": assignment.updated_at
            })
        
        return assignments

    async def get_assignments_for_user_ids(self, user_ids: List[UUID]) -> Dict[UUID, List[UUID]]:
        """Get branch assignment mapping for multiple user IDs.

        Returns a dict mapping user_id -> list of branch UUIDs
        """
        if not user_ids:
            return {}

        result = await self.session.execute(
            select(BranchAssignment.user_id, BranchAssignment.branch_id)
            .where(BranchAssignment.user_id.in_(user_ids))
        )

        mapping: Dict[UUID, List[UUID]] = {}
        for row in result.fetchall():
            uid, bid = row
            mapping.setdefault(uid, []).append(bid)

        return mapping
