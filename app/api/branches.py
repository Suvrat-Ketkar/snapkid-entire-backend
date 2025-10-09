"""Branch management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import EntityType, Action
from app.core.validation_helpers import ValidationHelper, create_consolidated_validator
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

# Consolidated validators (use as Depends in endpoint signatures)
_branch_create_validator = create_consolidated_validator(EntityType.BRANCH, Action.CREATE)
_branch_list_validator = create_consolidated_validator(EntityType.BRANCH, Action.LIST)
_branch_read_validator = create_consolidated_validator(EntityType.BRANCH, Action.READ)
_branch_update_validator = create_consolidated_validator(EntityType.BRANCH, Action.UPDATE)
_branch_delete_validator = create_consolidated_validator(EntityType.BRANCH, Action.DELETE)

async def _branch_create_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _branch_create_validator(current_user, session)

async def _branch_list_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _branch_list_validator(current_user, session)

async def _branch_read_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _branch_read_validator(current_user, session)

async def _branch_update_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _branch_update_validator(current_user, session)

async def _branch_delete_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _branch_delete_validator(current_user, session)


# @router.post("/", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
# async def create_branch(
#     branch_data: BranchCreate,
#     current_user: Dict[str, Any] = Depends(get_current_user),
#     session: AsyncSession = Depends(get_session)
# ):
#     """
#     Create a new branch.
    
#     **Permissions:**
#     - **GLOBAL_ADMIN**: Can create branches for any school
#     - **OWNER**: Can only create branches for their own school
    
#     **Request Body:**
#     - **name**: Branch name (2-255 chars, unique within school)
#     - **address**: Branch address (5-500 chars)
#     - **phone**: Branch phone number (10-20 chars) - optional
#     - **email**: Branch email address - optional
#     - **school_id**: ID of the school this branch belongs to (required)
    
#     **Access Control:**
#     - OWNER users can only create branches within their assigned school
#     - School existence is validated before branch creation
#     """
#     # Check permissions and get user context
#     user_context = await ValidationHelper.check_entity_permission_and_get_user_context(
#         current_user, session, EntityType.BRANCH, Action.CREATE
#     )
    
#     # Verify school exists and user has access to it
#     school_service = SchoolService(session)
#     school = await school_service.get_school_by_id(branch_data.school_id)
    
#     if not school:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="School not found"
#         )
    
#     # Validate OWNER can only create branches in their own school
#     await ValidationHelper.validate_owner_school_access_for_entity(
#         user_context, current_user, session, branch_data.school_id, "branch"
#     )
    
#     # Create branch
#     branch_service = BranchService(session)
#     branch = await branch_service.create_branch(branch_data)
    
#     if not branch:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail="Failed to create branch. Name might already exist within the school."
#         )
    
#     # Get branch with student count
#     branch_with_count = await branch_service.get_branch_with_student_count(branch.id)
#     return branch_with_count
@router.post("/", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
async def create_branch(
    branch_data: BranchCreate,
    user_context: Dict[str, Any] = Depends(_branch_create_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new branch.
    
    Permissions:
    - GLOBAL_ADMIN: Can create branches for any school
    - OWNER: Can only create branches for their own school (school_id taken from token)
    """
    # If owner, prefer school_id from token
    user_role = current_user.get("role")
    user_school_id = current_user.get("school_id")
    if user_role == "owner":
        if not user_school_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No school_id found in token for OWNER"
            )
        branch_data = branch_data.model_copy(update={"school_id": UUID(user_school_id)})
    
    # Validate that school exists
    school_service = SchoolService(session)
    school = await school_service.get_school_by_id(branch_data.school_id)

    if not school:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="School not found"
        )

    # OWNER can only create branches in their own school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, branch_data.school_id, "branch"
    )

    # Create branch
    branch_service = BranchService(session)
    branch = await branch_service.create_branch(branch_data)

    if not branch:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create branch. Name might already exist within the school."
        )

    # Return created branch with student count
    branch_with_count = await branch_service.get_branch_with_student_count(branch.id)
    return branch_with_count



@router.get("/", response_model=BranchListResponse)
async def list_branches(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    school_id: UUID = Query(None, description="Filter by school ID"),
    user_context: Dict[str, Any] = Depends(_branch_list_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List branches with pagination.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can see all branches in the system
    - **OWNER**: Can see all branches within their school (filtered automatically)
    - **BRANCH_ADMIN**: Can see only their assigned branches
    - **TEACHER/PARENT**: Can see only their assigned branch
    
    **Query Parameters:**
    - **page**: Page number (default: 1)
    - **page_size**: Items per page (1-100, default: 20)
    - **search**: Search term for branch names
    - **school_id**: Filter by school ID (optional)
    
    **Access Control:**
    - Users see branches based on their role and assignments
    - BRANCH_ADMIN with no assignments will see empty results
    """
    # user_context provided by dependency injection
    
    # Get branch filtering based on user role
    branch_ids_filter = await ValidationHelper.get_user_filtered_branch_ids(
        current_user, session
    )
    
    # Handle empty access case for BRANCH_ADMIN with no assignments
    if branch_ids_filter is not None and len(branch_ids_filter) == 0:
        return BranchListResponse(
            branches=[],
            total=0,
            page=page,
            page_size=page_size,
            total_pages=0
        )
    
    # Set school filter based on user role
    filtered_school_id = school_id
    
    # Apply school-level filtering for OWNER users
    if user_context["user_role"] == UserRole.OWNER and user_context["user_school_id"]:
        # OWNER users can only see branches within their assigned school
        if not filtered_school_id:
            filtered_school_id = UUID(user_context["user_school_id"])
    elif user_context["user_role"] == UserRole.BRANCH_ADMIN and branch_ids_filter:
        # Get school_id from first assigned branch for BRANCH_ADMIN
        branch_service = BranchService(session)
        first_branch = await branch_service.get_branch_by_id(branch_ids_filter[0])
        if first_branch:
            filtered_school_id = first_branch.school_id
    elif user_context["user_role"] in [UserRole.TEACHER, UserRole.PARENT] and user_context["user_branch_id"]:
        # Get school_id from user's branch
        branch_service = BranchService(session)
        user_branch = await branch_service.get_branch_by_id(UUID(user_context["user_branch_id"]))
        if user_branch:
            filtered_school_id = user_branch.school_id
    
    # Get branches
    branch_service = BranchService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    branches, total = await branch_service.get_branches_with_pagination(
        params, filtered_school_id, branch_ids_filter, include_archived=False
    )
    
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
    user_context: Dict[str, Any] = Depends(_branch_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get branch by ID.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can view any branch in the system
    - **OWNER**: Can view branches within their school only
    - **BRANCH_ADMIN**: Can view only their assigned branches
    - **TEACHER/PARENT**: Can view only their assigned branch
    
    **Response:**
    - Returns branch details with student count
    - Includes: id, name, address, phone, email, school_id
    
    **Access Control:**
    - Branch access is validated based on user's role and assignments
    """
    # user_context provided by dependency injection
    
    # Get branch
    branch_service = BranchService(session)
    branch = await branch_service.get_branch_with_student_count(branch_id)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Check if branch is archived and user is not owner/admin
    if branch.get("archived", False) and user_context["user_role"] not in [UserRole.GLOBAL_ADMIN, UserRole.OWNER]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Validate user can access this branch
    await ValidationHelper.validate_branch_access_for_role(
        user_context, branch_id, session
    )
    
    return branch


@router.put("/{branch_id}", response_model=BranchResponse)
async def update_branch(
    branch_id: UUID,
    branch_data: BranchUpdate,
    user_context: Dict[str, Any] = Depends(_branch_update_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a branch.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can update any branch
    - **OWNER**: Can only update branches within their school
    
    **Request Body:**
    - **name**: Branch name (2-255 chars, unique within school) - optional
    - **address**: Branch address (5-500 chars) - optional
    - **phone**: Branch phone number (10-20 chars) - optional
    - **email**: Branch email address - optional
    
    **Access Control:**
    - OWNER users can only update branches in their assigned school
    - Updates only provided fields (partial updates allowed)
    """
    # user_context provided by dependency injection
    
    # Get branch to validate school access for OWNER
    branch_service = BranchService(session)
    existing_branch = await branch_service.get_branch_by_id(branch_id)
    if not existing_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Validate OWNER can only update branches in their own school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, existing_branch.school_id, "branch"
    )
    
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
    user_context: Dict[str, Any] = Depends(_branch_delete_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a branch.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can delete any branch
    - **OWNER**: Can only delete branches within their school
    
    **Business Rules:**
    - Cannot delete branches that have students
    - Cannot delete branches that have active users assigned
    - Must delete all students first before deleting branch
    
    **Access Control:**
    - OWNER users can only delete branches in their assigned school
    """
    # user_context provided by dependency injection
    
    # Get branch to validate school access for OWNER
    branch_service = BranchService(session)
    existing_branch = await branch_service.get_branch_by_id(branch_id)
    if not existing_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Validate OWNER can only delete branches in their own school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, existing_branch.school_id, "branch"
    )
    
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


@router.post("/{branch_id}/archive")
async def archive_branch(
    branch_id: UUID,
    user_context: Dict[str, Any] = Depends(_branch_delete_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Archive a branch (soft delete).
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can archive any branch
    - **OWNER**: Can only archive branches within their school
    
    **Business Rules:**
    - Only owners and global admins can archive branches
    - Archived branches are hidden from normal listings
    - Branch data is preserved for historical records
    
    **Access Control:**
    - OWNER users can only archive branches in their assigned school
    """
    # user_context provided by dependency injection
    
    # Get branch to validate school access for OWNER
    branch_service = BranchService(session)
    existing_branch = await branch_service.get_branch_by_id(branch_id)
    if not existing_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Validate OWNER can only archive branches in their own school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, existing_branch.school_id, "branch"
    )
    
    # Archive branch
    success = await branch_service.archive_branch(branch_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to archive branch"
        )
    
    return {"message": "Branch archived successfully"}


@router.post("/{branch_id}/unarchive")
async def unarchive_branch(
    branch_id: UUID,
    user_context: Dict[str, Any] = Depends(_branch_update_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Unarchive a branch (restore from soft delete).
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can unarchive any branch
    - **OWNER**: Can only unarchive branches within their school
    
    **Business Rules:**
    - Only owners and global admins can unarchive branches
    - Unarchived branches become visible in normal listings again
    - All branch data is restored
    
    **Access Control:**
    - OWNER users can only unarchive branches in their assigned school
    """
    # user_context provided by dependency injection
    
    # Get branch to validate school access for OWNER
    branch_service = BranchService(session)
    existing_branch = await branch_service.get_branch_by_id(branch_id)
    if not existing_branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Validate OWNER can only unarchive branches in their own school
    await ValidationHelper.validate_owner_school_access_for_entity(
        user_context, current_user, session, existing_branch.school_id, "branch"
    )
    
    # Unarchive branch
    success = await branch_service.unarchive_branch(branch_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to unarchive branch"
        )
    
    return {"message": "Branch unarchived successfully"}


@router.get("/archived", response_model=BranchListResponse)
async def list_archived_branches(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    school_id: UUID = Query(None, description="Filter by school ID"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List archived branches with pagination.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can see all archived branches in the system
    - **OWNER**: Can see archived branches within their school only
    
    **Query Parameters:**
    - **page**: Page number (default: 1)
    - **page_size**: Items per page (1-100, default: 20)
    - **search**: Search term for branch names
    - **school_id**: Filter by school ID (optional)
    
    **Access Control:**
    - Only owners and global admins can view archived branches
    - OWNER users see only archived branches from their school
    """
    # Check permissions and get user context
    user_context = await _branch_list_context()
    
    # Only owners and global admins can view archived branches
    if user_context["user_role"] not in [UserRole.GLOBAL_ADMIN, UserRole.OWNER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners and global admins can view archived branches"
        )
    
    # Set school filter based on user role
    filtered_school_id = school_id
    
    # Apply school-level filtering for OWNER users
    if user_context["user_role"] == UserRole.OWNER and user_context["user_school_id"]:
        # OWNER users can only see archived branches within their assigned school
        if not filtered_school_id:
            filtered_school_id = UUID(user_context["user_school_id"])
        elif filtered_school_id != UUID(user_context["user_school_id"]):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only view archived branches from your school"
            )
    
    # Get archived branches
    branch_service = BranchService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    branches, total = await branch_service.get_branches_with_pagination(
        params, filtered_school_id, None, include_archived=True
    )
    
    # Filter to only archived branches
    archived_branches = [branch for branch in branches if branch.archived]
    
    # Add student counts to each branch
    branches_with_counts = []
    for branch in archived_branches:
        branch_dict = await branch_service.get_branch_with_student_count(branch.id)
        if branch_dict:
            branches_with_counts.append(branch_dict)
    
    # Calculate pagination info
    total_pages = math.ceil(len(archived_branches) / page_size) if len(archived_branches) > 0 else 1
    
    return BranchListResponse(
        branches=branches_with_counts,
        total=len(archived_branches),
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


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
    Get all students for a branch with pagination.
    
    **Permissions:**
    - **GLOBAL_ADMIN**: Can view students for any branch
    - **OWNER**: Can view students for branches in their school
    - **BRANCH_ADMIN**: Can view students for their assigned branches
    - **TEACHER**: Can view students only for their assigned branch
    - **PARENT**: Can view only their own children (filtered automatically)
    
    **Query Parameters:**
    - **page**: Page number (default: 1)
    - **page_size**: Items per page (1-100, default: 20)
    - **search**: Search term for student names
    
    **Response:**
    - Returns paginated list of students with full details
    - Includes student info: name, DOB, parent contacts, medical notes
    - Parent users only see their own children regardless of branch
    
    **Access Control:**
    - Branch access is validated based on user's role
    - PARENT role gets additional filtering by phone number
    """
    # Check permissions and validate branch access
    user_context = await _branch_read_context()
    
    # Verify branch exists
    branch_service = BranchService(session)
    branch = await branch_service.get_branch_by_id(branch_id)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Validate user can access this branch
    await ValidationHelper.validate_branch_access_for_role(
        user_context, branch_id, session
    )
    
    # Get students
    from app.services.student_service import StudentService
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    
    # For parents, filter by their phone number
    parent_phone_filter = user_context["user_phone"] if user_context["user_role"] == UserRole.PARENT else None
    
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
