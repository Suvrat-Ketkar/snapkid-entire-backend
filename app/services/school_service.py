"""School service for database operations."""

from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID
import secrets
import string

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, desc

from app.models.school import School
from app.models.branch import Branch
from app.models.user import User, UserRole
from app.schemas.entities import SchoolCreate, SchoolUpdate, EntityListParams
from app.services.user_service import UserService


class SchoolService:
    """Service for school-related database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_school(self, school_data: SchoolCreate) -> Optional[Tuple[School, User]]:
        """Create a new school with auto-generated owner account."""
        try:
            # Create the school
            school = School(
                name=school_data.name,
                address=school_data.address,
                phone=school_data.phone,
                email=school_data.email,
                gst_no=school_data.gst_no,
                owner_email=school_data.owner_email,
                is_active=True
            )
            
            self.session.add(school)
            await self.session.commit()
            await self.session.refresh(school)
            
            # Auto-generate owner account
            owner = await self._create_owner_account(school)
            if not owner:
                # Rollback school creation if owner creation fails
                await self.session.delete(school)
                await self.session.commit()
                return None
            
            return school, owner
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def _create_owner_account(self, school: School) -> Optional[User]:
        """Create auto-generated owner account for a school."""
        try:
            # Generate a temporary unique phone number
            temp_phone = self._generate_temp_phone(str(school.id)[:8])
            
            # Create owner user
            user_service = UserService(self.session)
            owner = await user_service.create_user(
                name=f"{school.name} Owner",
                phone=temp_phone,
                role=UserRole.OWNER,
                school_id=school.id,
                email=school.owner_email
            )
            
            if owner:
                # TODO: Send email notification to owner_email with login instructions
                # This would integrate with an email service
                print(f"✅ Auto-generated Owner account for {school.name}")
                print(f"   Email: {school.owner_email}")
                print(f"   Temp Phone: {temp_phone}")
                print(f"   Note: Owner should update their phone number after first login")
            
            return owner
            
        except Exception as e:
            print(f"❌ Failed to create owner account: {e}")
            return None
    
    def _generate_temp_phone(self, school_prefix: str) -> str:
        """Generate a temporary unique phone number for owner account."""
        # Use format: temp_{school_id_prefix}_{random_4_digits}
        random_suffix = ''.join(secrets.choice(string.digits) for _ in range(4))
        return f"temp{school_prefix}{random_suffix}"
    
    async def get_school_by_id(self, school_id: UUID) -> Optional[School]:
        """Get school by ID."""
        result = await self.session.execute(
            select(School).where(School.id == school_id)
        )
        return result.scalar_one_or_none()
    
    async def get_school_by_name(self, name: str) -> Optional[School]:
        """Get school by name."""
        result = await self.session.execute(
            select(School).where(School.name == name)
        )
        return result.scalar_one_or_none()
    
    async def get_schools_with_pagination(
        self, 
        params: EntityListParams,
        school_id_filter: Optional[UUID] = None
    ) -> Tuple[List[School], int]:
        """Get schools with pagination, optional search, and role-based filtering."""
        # Build base query
        query = select(School)
        
        # Add school_id filter for OWNER users (they can only see their own school)
        if school_id_filter:
            query = query.where(School.id == school_id_filter)
        
        # Add search filter if provided
        if params.search:
            search_term = f"%{params.search}%"
            query = query.where(
                (School.name.ilike(search_term)) |
                (School.address.ilike(search_term)) |
                (School.phone.ilike(search_term))
            )
        
        # Get total count for pagination
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.session.execute(count_query)
        total = count_result.scalar()
        
        # Apply pagination and ordering
        query = query.order_by(desc(School.created_at))
        query = query.offset((params.page - 1) * params.page_size)
        query = query.limit(params.page_size)
        
        # Execute query
        result = await self.session.execute(query)
        schools = result.scalars().all()
        
        return schools, total
    
    async def get_school_with_branch_count(self, school_id: UUID) -> Optional[dict]:
        """Get school with branch count as dict."""
        # Get school
        school = await self.get_school_by_id(school_id)
        if not school:
            return None
        
        # Get branch count
        branch_count_query = select(func.count(Branch.id)).where(Branch.school_id == school_id)
        count_result = await self.session.execute(branch_count_query)
        branch_count = count_result.scalar() or 0
        
        # Convert to dict and add branch_count
        school_dict = {
            "id": school.id,
            "name": school.name,
            "address": school.address,
            "phone": school.phone,
            "email": school.email,
            "gst_no": school.gst_no,
            "owner_email": school.owner_email,
            "is_active": school.is_active,
            "created_at": school.created_at,
            "updated_at": school.updated_at,
            "branch_count": branch_count
        }
        return school_dict
    
    async def update_school(
        self, 
        school_id: UUID, 
        school_data: SchoolUpdate
    ) -> Optional[School]:
        """Update a school."""
        school = await self.get_school_by_id(school_id)
        if not school:
            return None
        
        # Update fields that are provided
        update_data = school_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(school, field, value)
        
        school.updated_at = datetime.utcnow()
        
        try:
            await self.session.commit()
            await self.session.refresh(school)
            return school
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def delete_school(self, school_id: UUID) -> bool:
        """Delete a school."""
        school = await self.get_school_by_id(school_id)
        if not school:
            return False
        
        try:
            # Check if school has branches
            branch_count_query = select(func.count(Branch.id)).where(Branch.school_id == school_id)
            count_result = await self.session.execute(branch_count_query)
            branch_count = count_result.scalar() or 0
            
            if branch_count > 0:
                # Cannot delete school with existing branches
                return False
            
            await self.session.delete(school)
            await self.session.commit()
            return True
            
        except IntegrityError:
            await self.session.rollback()
            return False
    
    async def get_all_schools(self) -> List[School]:
        """Get all schools (used for selection lists)."""
        result = await self.session.execute(
            select(School).order_by(School.name)
        )
        return result.scalars().all()
    
    async def school_exists(self, school_id: UUID) -> bool:
        """Check if a school exists."""
        result = await self.session.execute(
            select(func.count(School.id)).where(School.id == school_id)
        )
        count = result.scalar() or 0
        return count > 0
