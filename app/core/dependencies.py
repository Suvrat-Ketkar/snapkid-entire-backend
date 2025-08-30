"""Authentication and authorization dependencies."""

from typing import List, Dict, Any, Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.auth import AuthService
from app.services.user_service import UserService
from app.models.user import UserRole

# Security scheme
security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_session)
) -> Dict[str, Any]:
    """
    Get current authenticated user from JWT token.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        # Verify the token
        payload = AuthService.verify_token(credentials.credentials, "access")
        if payload is None:
            raise credentials_exception
        
        # Extract user ID
        user_id_str = payload.get("sub")
        if user_id_str is None:
            raise credentials_exception
        
        # Verify user still exists and is active
        user_service = UserService(session)
        user_id = UUID(user_id_str)
        user = await user_service.get_user_by_id(user_id)
        
        if user is None or not user.is_active:
            raise credentials_exception
        
        return payload
        
    except Exception:
        raise credentials_exception


def require_roles(allowed_roles: List[UserRole]):
    """
    Create a dependency that requires specific roles.
    
    Usage:
        @app.get("/admin-only")
        async def admin_endpoint(
            current_user: dict = Depends(require_roles([UserRole.OWNER, UserRole.ADMIN]))
        ):
            ...
    """
    async def role_checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_role = current_user.get("role")
        
        if user_role not in [role.value for role in allowed_roles]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {[role.value for role in allowed_roles]}"
            )
        
        return current_user
    
    return role_checker


# Common role dependencies for easy use
require_global_admin = require_roles([UserRole.GLOBAL_ADMIN])
require_owner = require_roles([UserRole.OWNER])
require_school_admin = require_roles([UserRole.OWNER, UserRole.SCHOOL_ADMIN])
require_branch_admin = require_roles([UserRole.OWNER, UserRole.SCHOOL_ADMIN, UserRole.BRANCH_ADMIN])
require_admin = require_roles([UserRole.OWNER, UserRole.SCHOOL_ADMIN, UserRole.BRANCH_ADMIN])
require_teacher = require_roles([UserRole.OWNER, UserRole.SCHOOL_ADMIN, UserRole.BRANCH_ADMIN, UserRole.TEACHER])
require_parent = require_roles([UserRole.PARENT])

# All authenticated users
require_auth = get_current_user


def require_same_branch_or_admin(current_user: Dict[str, Any] = Depends(get_current_user)):
    """
    Dependency for checking if user can access branch-specific data.
    Owners and Admins can access any branch, others only their own branch.
    """
    user_role = current_user.get("role")
    
    # Global Admin, Owner, and School Admin can access any branch
    if user_role in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.SCHOOL_ADMIN.value]:
        return current_user
    
    # Teachers and Parents can only access their own branch
    user_branch_id = current_user.get("branch_id")
    if not user_branch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User not assigned to any branch"
        )
    
    return current_user


def create_branch_access_checker(target_branch_id: UUID):
    """
    Create a dependency that checks if user can access specific branch data.
    """
    async def branch_checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_role = current_user.get("role")
        
        # Global Admin, Owner, and School Admin can access any branch
        if user_role in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.SCHOOL_ADMIN.value]:
            return current_user
        
        # Teachers and Parents can only access their own branch
        user_branch_id = current_user.get("branch_id")
        if user_branch_id != str(target_branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. You can only access data from your branch."
            )
        
        return current_user
    
    return branch_checker


def require_parent_or_admin_for_student(student_phone_parent: str):
    """
    Create a dependency that allows access only to parents of the student or admins.
    Used for parent gallery access.
    """
    async def parent_checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_role = current_user.get("role")
        user_phone = current_user.get("phone")
        
        # Admins can access any student data
        if user_role in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.SCHOOL_ADMIN.value, UserRole.BRANCH_ADMIN.value]:
            return current_user
        
        # Parents can only access their own child's data
        if user_role == UserRole.PARENT.value and user_phone == student_phone_parent:
            return current_user
        
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Parents can only access their own child's data."
        )
    
    return parent_checker
