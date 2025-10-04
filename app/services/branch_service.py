"""Branch service for database operations."""

from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, desc

from app.models.branch import Branch
from app.models.school import School
from app.models.student import Student
from app.schemas.entities import BranchCreate, BranchUpdate, EntityListParams


class BranchService:
    """Service for branch-related database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_branch(self, branch_data: BranchCreate) -> Optional[Branch]:
        """Create a new branch."""
        try:
            # Verify school exists
            school_exists = await self.session.execute(
                select(func.count(School.id)).where(School.id == branch_data.school_id)
            )
            if school_exists.scalar() == 0:
                return None
            
            branch = Branch(
                name=branch_data.name,
                address=branch_data.address,
                phone=branch_data.phone,
                email=branch_data.email,
                school_id=branch_data.school_id
            )
            
            self.session.add(branch)
            await self.session.commit()
            await self.session.refresh(branch)
            return branch
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def get_branch_by_id(self, branch_id: UUID) -> Optional[Branch]:
        """Get branch by ID."""
        result = await self.session.execute(
            select(Branch).where(Branch.id == branch_id)
        )
        return result.scalar_one_or_none()
    
    async def get_branch_by_name_and_school(
        self, 
        name: str, 
        school_id: UUID
    ) -> Optional[Branch]:
        """Get branch by name within a school."""
        result = await self.session.execute(
            select(Branch).where(
                (Branch.name == name) & 
                (Branch.school_id == school_id)
            )
        )
        return result.scalar_one_or_none()
    
    async def get_branches_with_pagination(
        self, 
        params: EntityListParams,
        school_id: Optional[UUID] = None,
        branch_ids: Optional[List[UUID]] = None,
        include_archived: bool = False
    ) -> Tuple[List[Branch], int]:
        """Get branches with pagination and optional search."""
        # Build base query
        query = select(Branch)
        
        # Filter by school if provided
        if school_id:
            query = query.where(Branch.school_id == school_id)
        
        # Filter by specific branch IDs if provided (for BRANCH_ADMIN)
        if branch_ids:
            query = query.where(Branch.id.in_(branch_ids))
        
        # Filter out archived branches unless explicitly requested
        if not include_archived:
            query = query.where(Branch.archived == False)
        
        # Add search filter if provided
        if params.search:
            search_term = f"%{params.search}%"
            query = query.where(
                (Branch.name.ilike(search_term)) |
                (Branch.address.ilike(search_term)) |
                (Branch.phone.ilike(search_term))
            )
        
        # Get total count for pagination
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.session.execute(count_query)
        total = count_result.scalar()
        
        # Apply pagination and ordering
        query = query.order_by(desc(Branch.created_at))
        query = query.offset((params.page - 1) * params.page_size)
        query = query.limit(params.page_size)
        
        # Execute query
        result = await self.session.execute(query)
        branches = result.scalars().all()
        
        return branches, total
    
    async def get_branch_with_student_count(self, branch_id: UUID) -> Optional[dict]:
        """Get branch with student count as dictionary."""
        # Get branch
        branch = await self.get_branch_by_id(branch_id)
        if not branch:
            return None
        
        # Get student count
        student_count_query = select(func.count(Student.id)).where(Student.branch_id == branch_id)
        count_result = await self.session.execute(student_count_query)
        student_count = count_result.scalar() or 0
        
        # Convert branch to dict and add student_count
        branch_dict = {
            "id": branch.id,
            "name": branch.name,
            "address": branch.address,
            "phone": branch.phone,
            "email": branch.email,
            "school_id": branch.school_id,
            "archived": branch.archived,
            "created_at": branch.created_at,
            "updated_at": branch.updated_at,
            "student_count": student_count
        }
        return branch_dict
    
    async def update_branch(
        self, 
        branch_id: UUID, 
        branch_data: BranchUpdate
    ) -> Optional[Branch]:
        """Update a branch."""
        branch = await self.get_branch_by_id(branch_id)
        if not branch:
            return None
        
        # Update fields that are provided
        update_data = branch_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(branch, field, value)
        
        branch.updated_at = datetime.utcnow()
        
        try:
            await self.session.commit()
            await self.session.refresh(branch)
            return branch
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def delete_branch(self, branch_id: UUID) -> bool:
        """Delete a branch."""
        branch = await self.get_branch_by_id(branch_id)
        if not branch:
            return False
        
        try:
            # Check if branch has students
            student_count_query = select(func.count(Student.id)).where(Student.branch_id == branch_id)
            count_result = await self.session.execute(student_count_query)
            student_count = count_result.scalar() or 0
            
            if student_count > 0:
                # Cannot delete branch with existing students
                return False
            
            await self.session.delete(branch)
            await self.session.commit()
            return True
            
        except IntegrityError:
            await self.session.rollback()
            return False
    
    async def get_branches_by_school(self, school_id: UUID, include_archived: bool = False) -> List[Branch]:
        """Get all branches for a school."""
        query = select(Branch).where(Branch.school_id == school_id)
        
        # Filter out archived branches unless explicitly requested
        if not include_archived:
            query = query.where(Branch.archived == False)
        
        query = query.order_by(Branch.name)
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def get_all_branches(self, include_archived: bool = False) -> List[Branch]:
        """Get all branches (used for selection lists)."""
        query = select(Branch)
        
        # Filter out archived branches unless explicitly requested
        if not include_archived:
            query = query.where(Branch.archived == False)
        
        query = query.order_by(Branch.name)
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def branch_exists(self, branch_id: UUID) -> bool:
        """Check if a branch exists."""
        result = await self.session.execute(
            select(func.count(Branch.id)).where(Branch.id == branch_id)
        )
        count = result.scalar() or 0
        return count > 0
    
    async def branch_belongs_to_school(self, branch_id: UUID, school_id: UUID) -> bool:
        """Check if a branch belongs to a specific school."""
        result = await self.session.execute(
            select(func.count(Branch.id)).where(
                (Branch.id == branch_id) & 
                (Branch.school_id == school_id)
            )
        )
        count = result.scalar() or 0
        return count > 0
    
    async def get_branches_for_user_role(
        self, 
        user_branch_id: Optional[UUID], 
        user_role: str
    ) -> List[Branch]:
        """Get branches based on user role and permissions."""
        if user_role in ['owner', 'admin']:
            # Owners and admins can see all branches
            return await self.get_all_branches()
        else:
            # Teachers and parents can only see their assigned branch
            if user_branch_id:
                branch = await self.get_branch_by_id(user_branch_id)
                return [branch] if branch else []
            return []
    
    async def archive_branch(self, branch_id: UUID) -> bool:
        """Archive a branch (soft delete)."""
        branch = await self.get_branch_by_id(branch_id)
        if not branch:
            return False
        
        try:
            branch.archived = True
            branch.updated_at = datetime.utcnow()
            await self.session.commit()
            await self.session.refresh(branch)
            return True
            
        except Exception:
            await self.session.rollback()
            return False
    
    async def unarchive_branch(self, branch_id: UUID) -> bool:
        """Unarchive a branch (restore from soft delete)."""
        branch = await self.get_branch_by_id(branch_id)
        if not branch:
            return False
        
        try:
            branch.archived = False
            branch.updated_at = datetime.utcnow()
            await self.session.commit()
            await self.session.refresh(branch)
            return True
            
        except Exception:
            await self.session.rollback()
            return False
