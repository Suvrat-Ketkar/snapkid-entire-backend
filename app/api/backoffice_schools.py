"""Backoffice school management API endpoints - Global Admin Only."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.services.school_service import SchoolService
from app.models.user import UserRole
from app.schemas.entities import (
    SchoolListResponse,
    SchoolResponse,
    EntityListParams
)

# Create router with backoffice prefix
router = APIRouter(prefix="/backoffice/schools", tags=["backoffice-schools"])


def require_backoffice_global_admin(current_user: Dict[str, Any]) -> Dict[str, Any]:
    """Helper function to ensure user is global admin with backoffice token."""
    # Check platform (ensure it's a backoffice token)
    platform = current_user.get("platform", "")
    if platform != "backoffice":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Use backoffice authentication endpoints."
        )
    
    # Ensure user is GLOBAL ADMIN
    if current_user.get("role") != UserRole.GLOBAL_ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Only global administrators can access backoffice."
        )
    
    return current_user


@router.get("/", response_model=SchoolListResponse)
async def backoffice_list_schools(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List all schools in the system - BACKOFFICE ONLY.
    
    **Requires:** Global Admin with backoffice token
    
    **Features:**
    - View all schools in the system (no restrictions)
    - Pagination support
    - Search by school name, address, or phone
    - Includes branch counts for each school
    
    **Query Parameters:**
    - **page**: Page number (default: 1)
    - **page_size**: Items per page (default: 20, max: 100)
    - **search**: Optional search term
    """
    # Validate backoffice access
    require_backoffice_global_admin(current_user)
    
    # Global admins can see all schools (no filtering)
    school_service = SchoolService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    schools, total = await school_service.get_schools_with_pagination(params)
    
    # Add branch counts to each school (reusing existing logic)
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
async def backoffice_get_school(
    school_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get school by ID - BACKOFFICE ONLY.
    
    **Requires:** Global Admin with backoffice token
    
    **Features:**
    - View any school in the system
    - Returns school details with branch count
    - No access restrictions (global admin can see all)
    """
    # Validate backoffice access
    require_backoffice_global_admin(current_user)
    
    # Get school (no access validation needed for global admin)
    school_service = SchoolService(session)
    school = await school_service.get_school_with_branch_count(school_id)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )
    
    return school


@router.get("/{school_id}/branches")
async def backoffice_get_school_branches(
    school_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get all branches for a school - BACKOFFICE ONLY.
    
    **Requires:** Global Admin with backoffice token
    
    **Features:**
    - View branches for any school in the system
    - Returns list of branches with student counts
    - No access restrictions (global admin can see all)
    """
    # Validate backoffice access
    require_backoffice_global_admin(current_user)
    
    # Verify school exists
    school_service = SchoolService(session)
    school = await school_service.get_school_by_id(school_id)
    
    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )
    
    # Get branches (reusing existing logic from schools.py)
    from app.services.branch_service import BranchService
    branch_service = BranchService(session)
    branches = await branch_service.get_branches_by_school(school_id, include_archived=False)
    
    # Add student counts (reusing existing logic)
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
        "total_branches": len(branches_with_counts),
        "platform": "backoffice"  # Indicates this is from backoffice
    }


@router.get("/stats/overview")
async def backoffice_get_schools_overview(
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get schools overview statistics - BACKOFFICE ONLY.
    
    **Requires:** Global Admin with backoffice token
    
    **Returns:**
    - Total number of schools
    - Total number of branches across all schools
    - Total number of students across all schools
    - Active vs inactive schools count
    """
    # Validate backoffice access
    require_backoffice_global_admin(current_user)
    
    school_service = SchoolService(session)
    
    # Get all schools
    all_schools = await school_service.get_all_schools()
    total_schools = len(all_schools)
    active_schools = len([s for s in all_schools if s.is_active])
    inactive_schools = total_schools - active_schools
    
    # Count total branches and students
    total_branches = 0
    total_students = 0
    
    from app.services.branch_service import BranchService
    from app.services.student_service import StudentService
    branch_service = BranchService(session)
    student_service = StudentService(session)
    
    for school in all_schools:
        # Count branches for this school
        school_branches = await branch_service.get_branches_by_school(school.id)
        total_branches += len(school_branches)
        
        # Count students for each branch in this school
        for branch in school_branches:
            branch_students = await student_service.get_student_count_by_branch(branch.id)
            total_students += branch_students
    
    return {
        "total_schools": total_schools,
        "active_schools": active_schools,
        "inactive_schools": inactive_schools,
        "total_branches": total_branches,
        "total_students": total_students,
        "platform": "backoffice"
    }
