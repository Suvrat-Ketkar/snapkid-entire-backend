"""Student management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import EntityType, Action
from app.core.validation_helpers import ValidationHelper, create_consolidated_validator
from app.services.student_service import StudentService
from app.services.branch_service import BranchService
from app.models.user import UserRole
from app.schemas.entities import (
    StudentCreate,
    StudentUpdate,
    StudentResponse,
    StudentListResponse,
    EntityListParams
)

# Create router
router = APIRouter(prefix="/students", tags=["students"])

# Consolidated validators for student entity
_student_create_validator = create_consolidated_validator(EntityType.STUDENT, Action.CREATE)
_student_list_validator = create_consolidated_validator(EntityType.STUDENT, Action.LIST)
_student_read_validator = create_consolidated_validator(EntityType.STUDENT, Action.READ)
_student_update_validator = create_consolidated_validator(EntityType.STUDENT, Action.UPDATE)
_student_delete_validator = create_consolidated_validator(EntityType.STUDENT, Action.DELETE)

async def _student_create_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_create_validator(current_user, session)

async def _student_list_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_list_validator(current_user, session)

async def _student_read_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_read_validator(current_user, session)

async def _student_update_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_update_validator(current_user, session)

async def _student_delete_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_delete_validator(current_user, session)


# @router.post("/", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
# async def create_student(
#     student_data: StudentCreate,
#     user_context: Dict[str, Any] = Depends(_student_create_context),
#     current_user: Dict[str, Any] = Depends(get_current_user),
#     session: AsyncSession = Depends(get_session)
# ):
#     """
#     Create a new student.
    
#     **Requires:** Owner or Admin role
#     - **name**: Student name (2-255 chars)
#     - **date_of_birth**: Student's date of birth (cannot be in future)
#     - **parent_phone**: Parent's phone number (10-20 chars)
#     - **parent_email**: Optional parent email
#     - **emergency_contact_name**: Optional emergency contact name
#     - **emergency_contact_phone**: Optional emergency contact phone
#     - **medical_notes**: Optional medical notes (max 1000 chars)
#     - **branch_id**: ID of the branch this student belongs to
#     """
#     # user_context provided by dependency injection
    
#     # Verify branch exists
#     branch_service = BranchService(session)
#     branch = await branch_service.get_branch_by_id(student_data.branch_id)
    
#     if not branch:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="Branch not found"
#         )
    
#     # Validate user can create students in this branch
#     await ValidationHelper.validate_branch_access_for_role(
#         user_context, student_data.branch_id, session
#     )
    
#     # Create student
#     student_service = StudentService(session)
#     student = await student_service.create_student(student_data)
    
#     if not student:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail="Failed to create student."
#         )
    
#     return student


@router.post("/", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
async def create_student(
    student_data: StudentCreate,
    user_context: Dict[str, Any] = Depends(_student_create_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new student.

    Permissions:
    - GLOBAL_ADMIN: Can create students for any branch
    - OWNER: Can only create students in branches of their own school
    - BRANCH_ADMIN / TEACHER: Can only create students in their assigned branch
    """
    # --- 1️⃣ Verify branch exists ---
    branch_service = BranchService(session)
    branch = await branch_service.get_branch_by_id(student_data.branch_id)
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )

    # --- 2️⃣ Validate school access (same as branch_create pattern) ---
    # Ensure OWNERs cannot create students in another school
    ValidationHelper.validate_same_school_access(
        current_user,
        branch.school_id,
        "students"
    )

    # --- 3️⃣ Validate branch access based on role ---
    await ValidationHelper.validate_branch_access_for_role(
        user_context,
        student_data.branch_id,
        session
    )

    # --- 4️⃣ Create student ---
    student_service = StudentService(session)
    student = await student_service.create_student(student_data)

    if not student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create student."
        )

    return student

# @router.get("/", response_model=StudentListResponse)
# async def list_students(
#     page: int = Query(1, ge=1, description="Page number"),
#     page_size: int = Query(20, ge=1, le=100, description="Items per page"),
#     search: str = Query(None, description="Search term"),
#     branch_id: UUID = Query(None, description="Filter by branch ID"),
#     user_context: Dict[str, Any] = Depends(_student_list_context),
#     current_user: Dict[str, Any] = Depends(get_current_user),
#     session: AsyncSession = Depends(get_session)
# ):
#     """
#     List students with pagination.
    
#     **Permissions:**
#     - **Owner**: Can see all students
#     - **Admin**: Can see all students
#     - **Branch Admin/Teacher**: Can see students in their branch
#     - **Parent**: Can see only their own children
#     """
#     # user_context provided by dependency injection
    
#     user_role = user_context["user_role"]
#     user_phone = user_context["user_phone"]
    
#     # Get filtered branch IDs using centralized helper
#     accessible_branch_ids = await ValidationHelper.get_user_filtered_branch_ids(
#         current_user, session, branch_id
#     )
    
#     # Determine filtering parameters
#     filtered_branch_id = None
#     branch_ids_filter = None
#     parent_phone_filter = None
    
#     # Handle role-specific filtering
#     if user_role == UserRole.PARENT:
#         parent_phone_filter = user_phone
    
#     if accessible_branch_ids is None:
#         # Unrestricted access (OWNER/GLOBAL_ADMIN)
#         filtered_branch_id = branch_id
#     elif not accessible_branch_ids:
#         # No access - return empty result
#         return StudentListResponse(
#             students=[], total=0, page=page, page_size=page_size, total_pages=0
#         )
#     elif len(accessible_branch_ids) == 1:
#         # Single branch access
#         filtered_branch_id = accessible_branch_ids[0] if not branch_id else branch_id
#     else:
#         # Multiple branch access (BRANCH_ADMIN)
#         if branch_id:
#             filtered_branch_id = branch_id
#         else:
#             branch_ids_filter = accessible_branch_ids
    
#     # Get students
#     student_service = StudentService(session)
#     params = EntityListParams(page=page, page_size=page_size, search=search)
#     students, total = await student_service.get_students_with_branch_filter(
#         params, filtered_branch_id, branch_ids_filter, parent_phone_filter
#     )
    
#     # Calculate pagination info
#     total_pages = math.ceil(total / page_size) if total > 0 else 1
    
#     return StudentListResponse(
#         students=students,
#         total=total,
#         page=page,
#         page_size=page_size,
#         total_pages=total_pages
#     )

@router.get("/", response_model=StudentListResponse)
async def list_students(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    branch_id: UUID = Query(None, description="Filter by branch ID"),
    school_id: UUID = Query(None, description="Filter by school ID"),
    user_context: Dict[str, Any] = Depends(_student_list_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List students with pagination.

    **Permissions:**
    - **GLOBAL_ADMIN**: Can see students across all schools.
    - **OWNER**: Can only see students of their own school.
    - **BRANCH_ADMIN / TEACHER**: Can see students in their branch.
    - **PARENT**: Can see only their own children.
    """
    user_role = user_context["user_role"]
    user_phone = user_context["user_phone"]

    # --- 1️⃣ Derive effective school scope ---
    effective_school_id = await ValidationHelper.get_user_scoped_school_id(
        current_user,
        session,
        requested_school_id=school_id
    )

    # --- 2️⃣ Get Accessible Branches for this User ---
    accessible_branch_ids = await ValidationHelper.get_user_filtered_branch_ids(
        current_user, session, branch_id
    )

    # --- 3️⃣ Determine Filtering Strategy ---
    filtered_branch_id = None
    branch_ids_filter = None
    parent_phone_filter = None

    if user_role == UserRole.PARENT:
        parent_phone_filter = user_phone

    if accessible_branch_ids is None:
        # Unrestricted access (GLOBAL_ADMIN)
        filtered_branch_id = branch_id
    elif not accessible_branch_ids:
        # No accessible branches → return empty result
        return StudentListResponse(
            students=[], total=0, page=page, page_size=page_size, total_pages=0
        )
    elif len(accessible_branch_ids) == 1:
        # Single-branch access
        filtered_branch_id = branch_id or accessible_branch_ids[0]
    else:
        # Multi-branch access (e.g., Branch Admin with several branches)
        branch_ids_filter = (
            [branch_id] if branch_id else accessible_branch_ids
        )

    # --- 4️⃣ Fetch Students via Service ---
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)

    students, total = await student_service.get_students_with_branch_filter(
        params,
        filtered_branch_id,
        branch_ids_filter,
        parent_phone_filter,
        school_id=effective_school_id
    )

    # --- 5️⃣ Pagination Metadata ---
    total_pages = math.ceil(total / page_size) if total > 0 else 1

    return StudentListResponse(
        students=students,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )

@router.get("/archived", response_model=StudentListResponse)
async def list_archived_students(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str = Query(None),
    school_id: UUID = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    user_role = UserRole(current_user["role"])

    if user_role not in [UserRole.GLOBAL_ADMIN, UserRole.OWNER]:
        raise HTTPException(status_code=403, detail="Not allowed")

    effective_school_id = await ValidationHelper.get_user_scoped_school_id(
        current_user,
        session,
        requested_school_id=school_id,
    )

    service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)

    students, total = await service.get_students_with_branch_filter(
        params=params,
        school_id=effective_school_id,
        include_archived=True
    )

    # ✅ ONLY archived
    students = [s for s in students if s.archived]

    total_pages = math.ceil(total / page_size) if total else 1

    return StudentListResponse(
        students=students,
        total=len(students),
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{student_id}", response_model=StudentResponse)
async def get_student(
    student_id: UUID,
    user_context: Dict[str, Any] = Depends(_student_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get student by ID.
    
    **Permissions:**
    - **Owner**: Can view any student
    - **Admin**: Can view any student
    - **Branch Admin/Teacher**: Can view students in their branch
    - **Parent**: Can view only their own children
    """
    # user_context provided by dependency injection
    
    # Get student
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # Use centralized student access validation
    await ValidationHelper.validate_student_access(
        current_user, session, student.branch_id, (student.father_phone, student.mother_phone)
    )
    
    return student


@router.put("/{student_id}", response_model=StudentResponse)
async def update_student(
    student_id: UUID,
    student_data: StudentUpdate,
    user_context: Dict[str, Any] = Depends(_student_update_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a student.
    
    **Requires:** Owner or Admin role
    - Updates only provided fields
    - **name**: Student name (2-255 chars)
    - **date_of_birth**: Student's date of birth
    - **parent_phone**: Parent's phone number (10-20 chars)
    - **parent_email**: Optional parent email
    - **emergency_contact_name**: Optional emergency contact name
    - **emergency_contact_phone**: Optional emergency contact phone
    - **medical_notes**: Optional medical notes
    """
    # user_context provided by dependency injection
    
    # Get student first to check access
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # Validate user can access and update this student
    await ValidationHelper.validate_student_access(
        current_user, session, student.branch_id, (student.father_phone, student.mother_phone)
    )
    
    # Update student
    updated_student = await student_service.update_student(student_id, student_data)
    
    if not updated_student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update student"
        )
    
    return updated_student


@router.delete("/{student_id}")
async def delete_student(
    student_id: UUID,
    user_context: Dict[str, Any] = Depends(_student_delete_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a student.
    
    **Requires:** Owner role
    """
    # user_context provided by dependency injection
    
    # Get student to check access before deletion
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # Validate user can access this student
    await ValidationHelper.validate_student_access(
        current_user, session, student.branch_id, (student.father_phone, student.mother_phone)
    )
    
    # Delete student
    student_service = StudentService(session)
    success = await student_service.delete_student(student_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    return {"message": "Student deleted successfully"}


@router.get("/my-children/")
async def get_my_children(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get children for the current parent user.
    
    **Requires:** Parent role
    This is a convenience endpoint for parents to easily get their children.
    """
    user_role = UserRole(current_user["role"])
    user_phone = current_user.get("phone")
    
    # Only parents can use this endpoint
    if user_role != UserRole.PARENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only available for parents"
        )
    
    # Get children by parent phone (match either father or mother)
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    students, total = await student_service.get_students_with_pagination(
        params, None, user_phone  # Filter by parent phone (father or mother)
    )
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
@router.post("/{student_id}/archive")
async def archive_student(
    student_id: UUID,
    user_context: Dict[str, Any] = Depends(_student_delete_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Archive a student (soft delete).

    Permissions:
    - GLOBAL_ADMIN: Can archive any student
    - OWNER: Can archive students within their school only

    Business Rules:
    - Student record is preserved
    - Archived students are hidden from normal listings
    """

    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)

    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )

    # Validate school ownership
    ValidationHelper.validate_same_school_access(
        current_user,
        student.school_id,
        "students"
    )

    # Validate branch access
    await ValidationHelper.validate_student_access(
        current_user,
        session,
        student.branch_id,
        (student.father_phone, student.mother_phone)
    )

    success = await student_service.archive_student(student_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to archive student"
        )

    return {"message": "Student archived successfully"}
@router.post("/{student_id}/unarchive")
async def unarchive_student(
    student_id: UUID,
    user_context: Dict[str, Any] = Depends(_student_update_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Restore an archived student.

    Permissions:
    - GLOBAL_ADMIN
    - OWNER (same school)
    """

    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)

    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )

    ValidationHelper.validate_same_school_access(
        current_user,
        student.school_id,
        "students"
    )

    success = await student_service.unarchive_student(student_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to unarchive student"
        )

    return {"message": "Student unarchived successfully"}
