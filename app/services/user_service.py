"""User service for database operations."""

from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, or_

from app.models.user import User, UserRole
from app.core.auth import AuthService


class UserService:
    """Service for user-related database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_user_by_phone(self, phone: str) -> Optional[User]:
        """Get user by phone number."""
        result = await self.session.execute(
            select(User).where(User.phone == phone)
        )
        return result.scalar_one_or_none()
    
    async def get_user_by_id(self, user_id: UUID) -> Optional[User]:
        """Get user by ID."""
        result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()
    
    async def create_user(
        self,
        name: str,
        phone: str,
        role: UserRole,
        school_id: Optional[UUID] = None,
        branch_id: Optional[UUID] = None,
        email: Optional[str] = None
    ) -> Optional[User]:
        """Create a new user."""
        try:
            user = User(
                name=name,
                phone=phone,
                role=role,
                school_id=school_id,
                branch_id=branch_id,
                email=email,
                is_active=True
            )
            
            self.session.add(user)
            await self.session.commit()
            await self.session.refresh(user)
            return user
            
        except IntegrityError:
            await self.session.rollback()
            # Phone number already exists
            return None
        
    async def update_user(self, user: User, update_data: dict) -> User:
        """Update user details."""
        for key, value in update_data.items():
            setattr(user, key, value)
        
        await self.session.commit()
        await self.session.refresh(user)
        return user
    
    async def delete_user(self, user: User) -> None:
        """Delete a user."""
        try:
            await self.session.delete(user)
            await self.session.commit()
        except Exception as e:
            await self.session.rollback()
            raise e
    
    async def update_user_otp(self, user: User, otp: str) -> User:
        """Update user's OTP secret."""
        # Hash the OTP before storing (security best practice)
        user.otp_secret = AuthService.get_password_hash(otp)
        await self.session.commit()
        await self.session.refresh(user)
        return user
    
    async def verify_user_otp(self, user: User, otp: str) -> bool:
        """Verify user's OTP."""
        if not user.otp_secret:
            return False
        
        return AuthService.verify_password(otp, user.otp_secret)
    
    async def update_last_login(self, user: User) -> User:
        """Update user's last login timestamp."""
        user.last_login = datetime.utcnow()
        await self.session.commit()
        await self.session.refresh(user)
        return user
    
    async def clear_user_otp(self, user: User) -> User:
        """Clear user's OTP secret after successful login."""
        user.otp_secret = None
        await self.session.commit()
        await self.session.refresh(user)
        return user
    
    async def list_users(
        self,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        role: Optional[UserRole] = None,
        school_id: Optional[UUID] = None,
        branch_id: Optional[UUID] = None,
        is_active: Optional[bool] = None
    ) -> Tuple[List[User], int]:
        """List users with pagination and filtering.
        
        Returns:
            Tuple of (users_list, total_count)
        """
        # Build the base query
        query = select(User)
        count_query = select(func.count(User.id))
        
        # Apply filters
        conditions = []
        
        if search:
            search_term = f"%{search}%"
            conditions.append(
                or_(
                    User.name.ilike(search_term),
                    User.phone.ilike(search_term),
                    User.email.ilike(search_term)
                )
            )
        
        if role is not None:
            conditions.append(User.role == role)
        
        if school_id is not None:
            conditions.append(User.school_id == school_id)
        
        if branch_id is not None:
            conditions.append(User.branch_id == branch_id)
        
        if is_active is not None:
            conditions.append(User.is_active == is_active)
        
        # Apply all conditions to both queries
        if conditions:
            for condition in conditions:
                query = query.where(condition)
                count_query = count_query.where(condition)
        
        # Get total count
        count_result = await self.session.execute(count_query)
        total = count_result.scalar()
        
        # Apply pagination and ordering
        query = query.order_by(User.created_at.desc())
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)
        
        # Execute the query
        result = await self.session.execute(query)
        users = result.scalars().all()
        
        return list(users), total
