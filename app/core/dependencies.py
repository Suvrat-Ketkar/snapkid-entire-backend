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


# REMOVED: require_roles and related dependencies
# Use PermissionChecker + ValidationHelper instead for all permission checking
# This eliminates redundant scattered role-based dependencies


# REMOVED: create_branch_access_checker
# Use ValidationHelper.validate_branch_access_for_role instead


# REMOVED: require_parent_or_admin_for_student
# Use ValidationHelper.validate_student_access instead


# REMOVED: validate_branch_admin_school_access
# Use ValidationHelper.validate_school_access instead


# REMOVED: validate_branch_admin_branch_access
# Use ValidationHelper.validate_branch_access_for_role instead


# REMOVED: get_branch_admin_accessible_branches
# Use ValidationHelper.get_user_filtered_branch_ids instead


def create_entity_access_validator(entity_type, action):
    """
    Factory function to create entity access validators with consistent permission checking.
    Reduces redundant permission validation code across endpoints.
    """
    async def validator(
        current_user: Dict[str, Any] = Depends(get_current_user),
        session: AsyncSession = Depends(get_session)
    ) -> Dict[str, Any]:
        from app.core.permissions import PermissionChecker, EntityType, Action
        from app.models.user import UserRole
        
        user_role = UserRole(current_user["role"])
        PermissionChecker.check_permission(user_role, entity_type, action)
        return current_user
    
    return validator


# REMOVED: validate_branch_admin_access_to_branches
# Use ValidationHelper.validate_branch_access_for_role instead


# REMOVED: validate_branch_admin_access_to_single_branch
# Use ValidationHelper.validate_branch_access_for_role instead


# REMOVED: get_user_accessible_branch_ids
# Use ValidationHelper.get_user_filtered_branch_ids instead


async def get_user_accessible_school_id(
    current_user: Dict[str, Any],
    session: AsyncSession
) -> Optional[UUID]:
    """
    Get the school ID accessible to the current user.
    Returns None for global access, specific UUID for school-restricted access.
    """
    user_role = current_user.get("role")
    user_school_id = current_user.get("school_id")
    user_branch_id = current_user.get("branch_id")
    
    # Global admin has no restrictions
    if user_role == UserRole.GLOBAL_ADMIN.value:
        return None
    
    # Owner and BRANCH_ADMIN have school-level access
    if user_role in [UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value] and user_school_id:
        return UUID(user_school_id)
    
    # Teachers and parents access through their branch's school
    if user_role in [UserRole.TEACHER.value, UserRole.PARENT.value] and user_branch_id:
        from app.services.branch_service import BranchService
        branch_service = BranchService(session)
        branch = await branch_service.get_branch_by_id(UUID(user_branch_id))
        return branch.school_id if branch else None
    
    return None


# REMOVED: create_school_access_checker
# Use ValidationHelper.validate_school_access instead
