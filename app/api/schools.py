"""School management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import EntityType, Action
from app.core.validation_helpers import ValidationHelper, create_consolidated_validator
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

# Consolidated validators for school entity
_school_create_validator = create_consolidated_validator(EntityType.SCHOOL, Action.CREATE)
_school_list_validator = create_consolidated_validator(EntityType.SCHOOL, Action.LIST)
_school_read_validator = create_consolidated_validator(EntityType.SCHOOL, Action.READ)
_school_update_validator = create_consolidated_validator(EntityType.SCHOOL, Action.UPDATE)
_school_delete_validator = create_consolidated_validator(EntityType.SCHOOL, Action.DELETE)

async def _school_create_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _school_create_validator(current_user, session)

async def _school_list_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _school_list_validator(current_user, session)

async def _school_read_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _school_read_validator(current_user, session)

async def _school_update_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _school_update_validator(current_user, session)

async def _school_delete_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _school_delete_validator(current_user, session)


@router.post("/", response_model=SchoolResponse, status_code=status.HTTP_201_CREATED)
async def create_school(
    school_data: SchoolCreate,
    user_context: Dict[str, Any] = Depends(_school_create_context),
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
    # user_context provided by dependency
    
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
    - **GLOBAL_ADMIN**: Can see all schools in the system
    - **OWNER**: Can only see their own school (filtered automatically)
    - **BRANCH_ADMIN**: Can see their assigned school through branch context
    - **TEACHER/PARENT**: Can see their school through branch context
    
    **Access Control:**
    - OWNER users are automatically filtered to only see their own school
    - Other roles see schools based on their branch assignments
    """
    user_context = await _school_list_context()
    
    # Apply role-based filtering for OWNER users
    school_id_filter = None
    if user_context["user_role"] == UserRole.OWNER and user_context["user_school_id"]:
        # OWNER users can only see their own school
        school_id_filter = UUID(user_context["user_school_id"])
    
    # Get schools with role-based filtering
    school_service = SchoolService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    schools, total = await school_service.get_schools_with_pagination(params, school_id_filter)
    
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
    user_context: Dict[str, Any] = Depends(_school_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get school by ID.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can view any school in the system
    - **OWNER**: Can only view their own school (validated automatically)
    - **BRANCH_ADMIN**: Can view their school through branch assignments
    - **TEACHER/PARENT**: Can view their school through branch context
    
    **Access Control:**
    - School access is validated based on user's role and assignments
    - Returns school details with branch count
    """
    # user_context provided by dependency injection
    
    # Get school
    school_service = SchoolService(session)
    school = await school_service.get_school_with_branch_count(school_id)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )
    
    # Validate user can access this school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, school_id, "school"
    )
    
    return school


@router.put("/{school_id}", response_model=SchoolResponse)
async def update_school(
    school_id: UUID,
    school_data: SchoolUpdate,
    user_context: Dict[str, Any] = Depends(_school_update_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a school.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can update any school
    - **OWNER**: Can only update their own school
    
    **Request Body:**
    - **name**: School name (2-255 chars) - optional
    - **address**: School address (5-500 chars) - optional
    - **phone**: School phone number (10-20 chars) - optional
    - **email**: School email address - optional
    - **gst_no**: GST number - optional
    
    **Access Control:**
    - OWNER users can only update their assigned school
    - Updates only provided fields (partial updates allowed)
    """
    # user_context provided by dependency injection
    
    # Validate OWNER can only update their own school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, school_id, "school"
    )
    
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
    user_context: Dict[str, Any] = Depends(_school_delete_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a school.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can delete any school
    - **OWNER**: Can only delete their own school
    
    **Business Rules:**
    - Cannot delete schools that have branches
    - Must delete all branches first before deleting school
    - Cannot delete school if it has active users
    
    **Access Control:**
    - OWNER users can only delete their assigned school
    """
    # user_context provided by dependency injection
    
    # Validate OWNER can only delete their own school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, school_id, "school"
    )
    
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
    user_context: Dict[str, Any] = Depends(_school_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get all branches for a school.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can view branches for any school
    - **OWNER**: Can only view branches for their own school
    - **BRANCH_ADMIN**: Can view branches for their assigned school
    - **TEACHER/PARENT**: Can view branches for their school
    
    **Response:**
    - Returns list of branches with student counts
    - Includes branch details: id, name, address, phone, email
    - Shows total branch count for the school
    
    **Access Control:**
    - School access is validated based on user's role
    - OWNER users are restricted to their own school
    """
    # user_context provided by dependency injection
    
    # Verify school exists
    school_service = SchoolService(session)
    school = await school_service.get_school_by_id(school_id)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )
    
    # Validate user can access this school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, school_id, "school"
    )
    
    # Get branches
    from app.services.branch_service import BranchService
    branch_service = BranchService(session)
    branches = await branch_service.get_branches_by_school(school_id, include_archived=False)
    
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
