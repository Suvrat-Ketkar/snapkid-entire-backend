"""Student management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import PermissionChecker, EntityType, Action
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


@router.post("/", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
async def create_student(
    student_data: StudentCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new student.
    
    **Requires:** Owner or Admin role
    - **name**: Student name (2-255 chars)
    - **date_of_birth**: Student's date of birth (cannot be in future)
    - **parent_phone**: Parent's phone number (10-20 chars)
    - **parent_email**: Optional parent email
    - **emergency_contact_name**: Optional emergency contact name
    - **emergency_contact_phone**: Optional emergency contact phone
    - **medical_notes**: Optional medical notes (max 1000 chars)
    - **branch_id**: ID of the branch this student belongs to
    """
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    
    # Check permissions - Owner and Admin can create students
    PermissionChecker.check_permission(user_role, EntityType.STUDENT, Action.CREATE)
    
    # Verify branch exists and user has access to it
    branch_service = BranchService(session)
    branch = await branch_service.get_branch_by_id(student_data.branch_id)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # For branch-level admins, ensure they can only create students in their branch
    if user_role == UserRole.BRANCH_ADMIN and user_branch_id:
        if UUID(user_branch_id) != student_data.branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only create students in your associated branch"
            )
    
    # Create student
    student_service = StudentService(session)
    student = await student_service.create_student(student_data)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create student."
        )
    
    return student


@router.get("/", response_model=StudentListResponse)
async def list_students(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    branch_id: UUID = Query(None, description="Filter by branch ID"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List students with pagination.
    
    **Permissions:**
    - **Owner**: Can see all students
    - **Admin**: Can see all students
    - **Branch Admin/Teacher**: Can see students in their branch
    - **Parent**: Can see only their own children
    """
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    user_phone = current_user.get("phone")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.STUDENT, Action.LIST)
    
    # Determine filters based on user role
    filtered_branch_id = branch_id
    parent_phone_filter = None
    
    if user_role == UserRole.PARENT:
        # Parents can only see their own children
        parent_phone_filter = user_phone
        # If they specify a branch, it must be their branch
        if branch_id and user_branch_id and UUID(user_branch_id) != branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access students from your associated branch"
            )
        filtered_branch_id = UUID(user_branch_id) if user_branch_id else None
    
    elif user_role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER] and user_branch_id:
        # Branch-level users can only see students in their branch
        if branch_id and UUID(user_branch_id) != branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access students from your associated branch"
            )
        filtered_branch_id = UUID(user_branch_id)
    
    # Get students
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    students, total = await student_service.get_students_with_pagination(
        params, filtered_branch_id, parent_phone_filter
    )
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return StudentListResponse(
        students=students,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{student_id}", response_model=StudentResponse)
async def get_student(
    student_id: UUID,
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
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    user_phone = current_user.get("phone")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.STUDENT, Action.READ)
    
    # Get student
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # Additional access checks based on user role
    if user_role == UserRole.PARENT:
        # Parents can only see their own children
        if student.parent_phone != user_phone:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own children"
            )
    
    elif user_role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER] and user_branch_id:
        # Branch-level users can only see students in their branch
        if student.branch_id != UUID(user_branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access students from your associated branch"
            )
    
    return student


@router.put("/{student_id}", response_model=StudentResponse)
async def update_student(
    student_id: UUID,
    student_data: StudentUpdate,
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
    user_role = UserRole(current_user["role"])
    user_branch_id = current_user.get("branch_id")
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.STUDENT, Action.UPDATE)
    
    # Get student first to check access
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # For branch admins, ensure they can only update students in their branch
    if user_role == UserRole.BRANCH_ADMIN and user_branch_id:
        if student.branch_id != UUID(user_branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update students in your associated branch"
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a student.
    
    **Requires:** Owner role
    """
    user_role = UserRole(current_user["role"])
    
    # Check permissions
    PermissionChecker.check_permission(user_role, EntityType.STUDENT, Action.DELETE)
    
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
    
    # Get children by parent phone
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    students, total = await student_service.get_students_with_pagination(
        params, None, user_phone  # Filter by parent phone
    )
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return {
        "parent_phone": user_phone,
        "children": [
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
