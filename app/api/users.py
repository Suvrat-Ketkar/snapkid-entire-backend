"""User management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import PermissionChecker, EntityType, Action
from app.services.user_service import UserService
from app.services.branch_service import BranchService
from app.services.school_service import SchoolService
from app.models.user import UserRole
from app.schemas.entities import (
    UserCreateRequest,
    UserUpdateRequest,
    UserResponse,
    UserListResponse,
    EntityListParams
)

# Create router
router = APIRouter(prefix="/users", tags=["users"])


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new user.
    
    **Requires:** Owner role
    - **name**: User's full name (2-255 chars)
    - **phone**: User's phone number (10-20 chars, must be unique)
    - **role**: User role (owner, admin, branch_admin, teacher, parent)
    - **school_id**: Required for all roles except global_admin
    - **branch_id**: Required for branch_admin, teacher, and parent roles
    - **email**: Optional email address
    - **is_active**: Whether user account is active (default: true)
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions - only Owner can create users
    PermissionChecker.check_permission(user_role, EntityType.USER, Action.CREATE)
    
    # Validate school exists if provided
    if user_data.school_id:
        school_service = SchoolService(session)
        school = await school_service.get_school_by_id(user_data.school_id)
        if not school:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="School not found"
            )
    
    # Validate branch exists if provided
    if user_data.branch_id:
        branch_service = BranchService(session)
        branch = await branch_service.get_branch_by_id(user_data.branch_id)
        if not branch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Branch not found"
            )
        
        # Ensure branch belongs to the specified school
        if user_data.school_id and branch.school_id != user_data.school_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Branch does not belong to the specified school"
            )
    
    # Create user
    user_service = UserService(session)
    user = await user_service.create_user(
        name=user_data.name,
        phone=user_data.phone,
        role=user_data.role,
        school_id=user_data.school_id,
        branch_id=user_data.branch_id,
        email=user_data.email
    )
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create user. Phone number might already exist."
        )
    
    return user


@router.get("/", response_model=UserListResponse)
async def list_users(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    role: UserRole = Query(None, description="Filter by role"),
    school_id: UUID = Query(None, description="Filter by school ID"),
    branch_id: UUID = Query(None, description="Filter by branch ID"),
    is_active: bool = Query(None, description="Filter by active status"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List users with pagination and filters.
    
    **Permissions:**
    - **Owner**: Can see all users
    - **Admin**: Can see all users in their context
    - **Branch Admin**: Can see users in their branch only
    """
    user_role = UserRole(current_user["role"])
    user_school_id = current_user.get("school_id")
    user_branch_id = current_user.get("branch_id")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.USER, Action.LIST)
    
    # Apply role-based filtering
    if user_role == UserRole.BRANCH_ADMIN and user_branch_id:
        # Branch admins can only see users in their branch
        branch_id = UUID(user_branch_id)
    elif user_role in [UserRole.SCHOOL_ADMIN, UserRole.OWNER] and user_school_id:
        # School admins and owners can only see users in their school
        if not school_id:  # If no school filter was provided, apply the user's school
            school_id = UUID(user_school_id)
    
    # Get users using the service
    user_service = UserService(session)
    users, total = await user_service.list_users(
        page=page,
        page_size=page_size,
        search=search,
        role=role,
        school_id=school_id,
        branch_id=branch_id,
        is_active=is_active
    )
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return UserListResponse(
        users=users,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get user by ID.
    
    **Permissions:**
    - **Owner**: Can view any user
    - **Admin**: Can view users in their context
    - **Branch Admin**: Can view users in their branch only
    - **All roles**: Can view their own profile
    """
    user_role = UserRole(current_user["role"])
    current_user_id = current_user.get("id")
    user_branch_id = current_user.get("branch_id")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.USER, Action.READ)
    
    # Get user
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Additional access checks
    if str(user_id) == current_user_id:
        # Users can always view their own profile
        return user
    
    if user_role == UserRole.BRANCH_ADMIN and user_branch_id:
        # Branch admins can only view users in their branch
        if not user.branch_id or user.branch_id != UUID(user_branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access users in your associated branch"
            )
    
    return user


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    user_data: UserUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a user.
    
    **Requires:** Owner role (or users updating their own profile for limited fields)
    - **name**: User's full name
    - **phone**: User's phone number
    - **email**: User's email address
    - **is_active**: Whether user account is active
    - **school_id**: User's associated school
    - **branch_id**: User's associated branch
    """
    user_role = UserRole(current_user["role"])
    current_user_id = current_user.get("id")
    
    # Get user first to check access
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Check if user is updating their own profile
    is_self_update = str(user_id) == current_user_id
    
    if is_self_update:
        # Users can update their own limited fields
        allowed_fields = {"name", "email"}
        update_dict = user_data.dict(exclude_unset=True)
        forbidden_fields = set(update_dict.keys()) - allowed_fields
        
        if forbidden_fields:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You can only update these fields: {', '.join(allowed_fields)}"
            )
    else:
        # Check permissions for updating other users
        PermissionChecker.check_permission(user_role, EntityType.USER, Action.UPDATE)
    
    # Validate school exists if being updated
    if user_data.school_id:
        school_service = SchoolService(session)
        school = await school_service.get_school_by_id(user_data.school_id)
        if not school:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="School not found"
            )
    
    # Validate branch exists if being updated
    if user_data.branch_id:
        branch_service = BranchService(session)
        branch = await branch_service.get_branch_by_id(user_data.branch_id)
        if not branch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Branch not found"
            )
        
        # Ensure branch belongs to the user's school
        if user.school_id and branch.school_id != user.school_id:
            # If school_id is also being updated, check against new school
            target_school_id = user_data.school_id or user.school_id
            if branch.school_id != target_school_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Branch does not belong to the user's school"
                )
    
    # TODO: Implement user update in UserService
    # This is a placeholder implementation
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="User update functionality not yet implemented"
    )


@router.delete("/{user_id}")
async def delete_user(
    user_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a user.
    
    **Requires:** Owner role
    **Note:** Users cannot delete themselves
    """
    user_role = UserRole(current_user["role"])
    current_user_id = current_user.get("id")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.USER, Action.DELETE)
    
    # Prevent self-deletion
    if str(user_id) == current_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot delete your own account"
        )
    
    # Get user
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # TODO: Implement user deletion in UserService
    # This should include checks for:
    # - Don't delete users who have created content
    # - Maybe soft delete instead of hard delete
    
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="User deletion functionality not yet implemented"
    )


@router.get("/me/profile", response_model=UserResponse)
async def get_my_profile(
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get current user's profile.
    
    **Accessible to all authenticated users**
    """
    user_id = UUID(current_user["id"])
    
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found"
        )
    
    return user


@router.put("/me/profile", response_model=UserResponse)
async def update_my_profile(
    profile_data: UserUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update current user's profile.
    
    **Accessible to all authenticated users**
    Users can only update: name, email
    """
    user_id = UUID(current_user["id"])
    
    # Restrict to allowed fields only
    allowed_fields = {"name", "email"}
    update_dict = profile_data.dict(exclude_unset=True)
    forbidden_fields = set(update_dict.keys()) - allowed_fields
    
    if forbidden_fields:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You can only update these fields: {', '.join(allowed_fields)}"
        )
    
    # Get user
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found"
        )
    
    # TODO: Implement user update in UserService
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Profile update functionality not yet implemented"
    )
