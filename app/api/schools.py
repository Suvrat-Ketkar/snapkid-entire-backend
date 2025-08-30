"""School management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import PermissionChecker, EntityType, Action
from app.services.school_service import SchoolService
from app.models.user import UserRole
from app.schemas.entities import (
    SchoolCreate,
    SchoolUpdate,
    SchoolResponse,
    SchoolListResponse,
    EntityListParams
)

# Create router
router = APIRouter(prefix="/schools", tags=["schools"])


@router.post("/", response_model=SchoolResponse, status_code=status.HTTP_201_CREATED)
async def create_school(
    school_data: SchoolCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new school with auto-generated owner account.
    
    **Requires:** Global Admin role
    - **name**: School name (2-255 chars)
    - **address**: School address (5-500 chars)  
    - **phone**: School phone number (10-20 chars)
    - **email**: Optional school email
    - **gst_no**: Optional GST number
    - **owner_email**: Email for auto-generated owner account
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions - only Global Admin can create schools
    PermissionChecker.check_permission(user_role, EntityType.SCHOOL, Action.CREATE)
    
    # Create school with auto-generated owner
    school_service = SchoolService(session)
    result = await school_service.create_school(school_data)
    
    if not result:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create school. Name might already exist or owner account creation failed."
        )
    
    school, owner = result
    
    # Get school with branch count
    school_with_count = await school_service.get_school_with_branch_count(school.id)
    
    # Add owner info to response (for confirmation)
    school_with_count["owner_created"] = {
        "id": str(owner.id),
        "name": owner.name,
        "email": owner.email,
        "temp_phone": owner.phone
    }
    
    return school_with_count


@router.get("/", response_model=SchoolListResponse)
async def list_schools(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List schools with pagination.
    
    **Permissions:**
    - **Owner**: Can see all schools
    - **Admin**: Can see all schools
    - **Teacher/Parent**: Can see schools (filtered by their branch)
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.SCHOOL, Action.LIST)
    
    # Get schools
    school_service = SchoolService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    schools, total = await school_service.get_schools_with_pagination(params)
    
    # Add branch counts to each school
    schools_with_counts = []
    for school in schools:
        school_dict = await school_service.get_school_with_branch_count(school.id)
        if school_dict:
            schools_with_counts.append(school_dict)
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return SchoolListResponse(
        schools=schools_with_counts,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{school_id}", response_model=SchoolResponse)
async def get_school(
    school_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get school by ID.
    
    **Permissions:**
    - **Owner**: Can view any school
    - **Admin**: Can view any school
    - **Teacher/Parent**: Can view their associated school only
    """
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.SCHOOL, Action.READ)
    
    # Get school
    school_service = SchoolService(session)
    school = await school_service.get_school_with_branch_count(school_id)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )
    
    # Additional access check for branch-level users
    if user_role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and user_branch_id:
        # Get user's branch to find school_id
        from app.services.branch_service import BranchService
        branch_service = BranchService(session)
        user_branch = await branch_service.get_branch_by_id(UUID(user_branch_id))
        
        if not user_branch or user_branch.school_id != school_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your associated school"
            )
    
    return school


@router.put("/{school_id}", response_model=SchoolResponse)
async def update_school(
    school_id: UUID,
    school_data: SchoolUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a school.
    
    **Requires:** Owner role
    - Updates only provided fields
    - **name**: School name (2-255 chars)
    - **address**: School address (5-500 chars)
    - **phone**: School phone number (10-20 chars)  
    - **email**: Optional school email
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.SCHOOL, Action.UPDATE)
    
    # Update school
    school_service = SchoolService(session)
    school = await school_service.update_school(school_id, school_data)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found or update failed"
        )
    
    # Return with branch count
    school_with_count = await school_service.get_school_with_branch_count(school.id)
    return school_with_count


@router.delete("/{school_id}")
async def delete_school(
    school_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a school.
    
    **Requires:** Owner role
    **Note:** Cannot delete schools that have branches
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.SCHOOL, Action.DELETE)
    
    # Delete school
    school_service = SchoolService(session)
    success = await school_service.delete_school(school_id)
    
    if not success:
        # Check if school exists first
        school = await school_service.get_school_by_id(school_id)
        if not school:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="School not found"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete school. Please delete all branches first."
            )
    
    return {"message": "School deleted successfully"}


@router.get("/{school_id}/branches")
async def get_school_branches(
    school_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get all branches for a school.
    
    **Permissions:**
    - **Owner**: Can view branches for any school
    - **Admin**: Can view branches for any school  
    - **Teacher/Parent**: Can view branches only for their associated school
    """
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    
    # Check school read permission
    PermissionChecker.check_permission(user_role, EntityType.SCHOOL, Action.READ)
    
    # Verify school exists
    school_service = SchoolService(session)
    school = await school_service.get_school_by_id(school_id)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )
    
    # Additional access check for branch-level users
    if user_role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and user_branch_id:
        from app.services.branch_service import BranchService
        branch_service = BranchService(session)
        user_branch = await branch_service.get_branch_by_id(UUID(user_branch_id))
        
        if not user_branch or user_branch.school_id != school_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access branches for your associated school"
            )
    
    # Get branches
    from app.services.branch_service import BranchService
    branch_service = BranchService(session)
    branches = await branch_service.get_branches_by_school(school_id)
    
    # Add student counts
    branches_with_counts = []
    for branch in branches:
        branch_dict = {
            "id": branch.id,
            "name": branch.name,
            "address": branch.address,
            "phone": branch.phone,
            "email": branch.email,
            "school_id": branch.school_id,
            "created_at": branch.created_at,
            "updated_at": branch.updated_at
        }
        # Get student count
        from app.services.student_service import StudentService
        student_service = StudentService(session)
        student_count = await student_service.get_student_count_by_branch(branch.id)
        branch_dict["student_count"] = student_count
        branches_with_counts.append(branch_dict)
    
    return {
        "school_id": school_id,
        "school_name": school.name,
        "branches": branches_with_counts,
        "total_branches": len(branches_with_counts)
    }
