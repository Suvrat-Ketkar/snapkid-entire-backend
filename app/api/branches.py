"""Branch management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import PermissionChecker, EntityType, Action
from app.services.branch_service import BranchService
from app.services.school_service import SchoolService
from app.models.user import UserRole
from app.schemas.entities import (
    BranchCreate,
    BranchUpdate,
    BranchResponse,
    BranchListResponse,
    EntityListParams
)

# Create router
router = APIRouter(prefix="/branches", tags=["branches"])


@router.post("/", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
async def create_branch(
    branch_data: BranchCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new branch.
    
    **Requires:** Owner role
    - **name**: Branch name (2-255 chars)
    - **address**: Branch address (5-500 chars)  
    - **phone**: Optional branch phone number (10-20 chars)
    - **email**: Optional branch email
    - **school_id**: ID of the school this branch belongs to
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions - only Owner can create branches
    PermissionChecker.check_permission(user_role, EntityType.BRANCH, Action.CREATE)
    
    # Verify school exists and user has access to it
    school_service = SchoolService(session)
    school = await school_service.get_school_by_id(branch_data.school_id)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )
    
    # Create branch
    branch_service = BranchService(session)
    branch = await branch_service.create_branch(branch_data)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create branch. Name might already exist within the school."
        )
    
    # Get branch with student count
    branch_with_count = await branch_service.get_branch_with_student_count(branch.id)
    return branch_with_count


@router.get("/", response_model=BranchListResponse)
async def list_branches(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    school_id: UUID = Query(None, description="Filter by school ID"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List branches with pagination.
    
    **Permissions:**
    - **Owner**: Can see all branches
    - **Admin**: Can see all branches
    - **Teacher/Parent**: Can see only their own branch
    """
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.BRANCH, Action.LIST)
    
    # For branch-level users, restrict to their branch only
    filtered_school_id = school_id
    if user_role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and user_branch_id:
        # Get user's branch to find school_id
        branch_service = BranchService(session)
        user_branch = await branch_service.get_branch_by_id(UUID(user_branch_id))
        
        if user_branch:
            filtered_school_id = user_branch.school_id
    
    # Get branches
    branch_service = BranchService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    branches, total = await branch_service.get_branches_with_pagination(params, filtered_school_id)
    
    # Add student counts to each branch
    branches_with_counts = []
    for branch in branches:
        branch_dict = await branch_service.get_branch_with_student_count(branch.id)
        if branch_dict:
            branches_with_counts.append(branch_dict)
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return BranchListResponse(
        branches=branches_with_counts,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{branch_id}", response_model=BranchResponse)
async def get_branch(
    branch_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get branch by ID.
    
    **Permissions:**
    - **Owner**: Can view any branch
    - **Admin**: Can view any branch
    - **Teacher/Parent**: Can view only their associated branch
    """
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.BRANCH, Action.READ)
    
    # Get branch
    branch_service = BranchService(session)
    branch = await branch_service.get_branch_with_student_count(branch_id)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Additional access check for branch-level users
    if user_role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and user_branch_id:
        if UUID(user_branch_id) != branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your associated branch"
            )
    
    return branch


@router.put("/{branch_id}", response_model=BranchResponse)
async def update_branch(
    branch_id: UUID,
    branch_data: BranchUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a branch.
    
    **Requires:** Owner role
    - Updates only provided fields
    - **name**: Branch name (2-255 chars)
    - **address**: Branch address (5-500 chars)
    - **phone**: Optional branch phone number (10-20 chars)  
    - **email**: Optional branch email
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.BRANCH, Action.UPDATE)
    
    # Update branch
    branch_service = BranchService(session)
    branch = await branch_service.update_branch(branch_id, branch_data)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found or update failed"
        )
    
    # Return with student count
    branch_with_count = await branch_service.get_branch_with_student_count(branch.id)
    return branch_with_count


@router.delete("/{branch_id}")
async def delete_branch(
    branch_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a branch.
    
    **Requires:** Owner role
    **Note:** Cannot delete branches that have students
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.BRANCH, Action.DELETE)
    
    # Delete branch
    branch_service = BranchService(session)
    success = await branch_service.delete_branch(branch_id)
    
    if not success:
        # Check if branch exists first
        branch = await branch_service.get_branch_by_id(branch_id)
        if not branch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Branch not found"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete branch. Please delete all students first."
            )
    
    return {"message": "Branch deleted successfully"}


@router.get("/{branch_id}/students")
async def get_branch_students(
    branch_id: UUID,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get all students for a branch.
    
    **Permissions:**
    - **Owner**: Can view students for any branch
    - **Admin**: Can view students for any branch  
    - **Teacher**: Can view students only for their associated branch
    - **Parent**: Can view only their own children (filtered automatically)
    """
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    user_phone = current_user.get("phone")
    
    # Check branch read permission
    PermissionChecker.check_permission(user_role, EntityType.BRANCH, Action.READ)
    
    # Verify branch exists
    branch_service = BranchService(session)
    branch = await branch_service.get_branch_by_id(branch_id)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Additional access check for branch-level users
    if user_role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and user_branch_id:
        if UUID(user_branch_id) != branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access students for your associated branch"
            )
    
    # Get students
    from app.services.student_service import StudentService
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    
    # For parents, filter by their phone number
    parent_phone_filter = user_phone if user_role == UserRole.PARENT else None
    
    students, total = await student_service.get_students_with_pagination(
        params, branch_id, parent_phone_filter
    )
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return {
        "branch_id": branch_id,
        "branch_name": branch.name,
        "students": [
            {
                "id": student.id,
                "name": student.name,
                "date_of_birth": student.date_of_birth,
                "parent_phone": student.parent_phone,
                "parent_email": student.parent_email,
                "emergency_contact_name": student.emergency_contact_name,
                "emergency_contact_phone": student.emergency_contact_phone,
                "medical_notes": student.medical_notes,
                "branch_id": student.branch_id,
                "created_at": student.created_at,
                "updated_at": student.updated_at
            }
            for student in students
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages
    }
