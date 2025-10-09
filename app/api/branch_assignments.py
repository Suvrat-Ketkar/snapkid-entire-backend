"""Branch assignment management API endpoints for BRANCH_ADMIN users."""

from typing import Dict, Any, List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import EntityType, Action
from app.core.validation_helpers import ValidationHelper, create_consolidated_validator
from app.services.branch_assignment_service import BranchAssignmentService
from app.services.user_service import UserService
from app.services.branch_service import BranchService
from app.models.user import UserRole
from pydantic import BaseModel

# Create router
router = APIRouter(prefix="/branch-assignments", tags=["branch-assignments"])

# Consolidated validators
_user_update_validator = create_consolidated_validator(EntityType.USER, Action.UPDATE)
_user_read_validator = create_consolidated_validator(EntityType.USER, Action.READ)
_branch_read_validator = create_consolidated_validator(EntityType.BRANCH, Action.READ)
_school_read_validator = create_consolidated_validator(EntityType.SCHOOL, Action.READ)
_user_delete_validator = create_consolidated_validator(EntityType.USER, Action.DELETE)

async def _user_update_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _user_update_validator(current_user, session)

async def _user_read_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _user_read_validator(current_user, session)

async def _branch_read_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _branch_read_validator(current_user, session)

async def _school_read_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _school_read_validator(current_user, session)

async def _user_delete_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _user_delete_validator(current_user, session)


class BranchAssignmentRequest(BaseModel):
    """Schema for assigning branches to a BRANCH_ADMIN user."""
    user_id: UUID
    branch_ids: List[UUID]


class BranchAssignmentResponse(BaseModel):
    """Schema for branch assignment response."""
    id: UUID
    user_id: UUID
    branch_id: UUID
    user_name: str
    branch_name: str
    created_at: str
    updated_at: str


@router.post("/assign", status_code=status.HTTP_201_CREATED)
async def assign_branches_to_user(
    assignment_data: BranchAssignmentRequest,
    user_context: Dict[str, Any] = Depends(_user_update_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Assign branches to a BRANCH_ADMIN user.
    
    **Requires:** Owner role
    - **user_id**: ID of the BRANCH_ADMIN user
    - **branch_ids**: List of branch IDs to assign to the user
    """
    # user_context provided by dependency
    ValidationHelper.validate_owner_role(user_context, "assign branches to BRANCH_ADMIN users")
    
    # Verify user exists and is BRANCH_ADMIN
    user_service = UserService(session)
    user = await user_service.get_user_by_id(assignment_data.user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    if user.role != UserRole.BRANCH_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must be a BRANCH_ADMIN to assign branches"
        )
    
    # Verify user belongs to the same school as current user
    ValidationHelper.validate_same_school_access(current_user, user.school_id, "users")
    
    # Verify all branches belong to the same school
    branch_service = BranchService(session)
    for branch_id in assignment_data.branch_ids:
        if not await branch_service.branch_belongs_to_school(branch_id, user.school_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Branch {branch_id} does not belong to the user's school"
            )
    
    # Perform the assignment
    assignment_service = BranchAssignmentService(session)
    success = await assignment_service.assign_branches_to_user(
        assignment_data.user_id, 
        assignment_data.branch_ids
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to assign branches to user"
        )
    
    return {"message": "Branches assigned successfully"}


@router.get("/user/{user_id}/branches")
async def get_user_assigned_branches(
    user_id: UUID,
    user_context: Dict[str, Any] = Depends(_user_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get all branches assigned to a specific BRANCH_ADMIN user.
    
    **Requires:** Owner role
    """
    # user_context provided by dependency
    ValidationHelper.validate_owner_role(user_context, "view branch assignments")
    
    # Verify user exists
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Verify user belongs to the same school as current user
    ValidationHelper.validate_same_school_access(current_user, user.school_id, "users")
    
    # Get assigned branches
    assignment_service = BranchAssignmentService(session)
    branches = await assignment_service.get_user_assigned_branches(user_id)
    
    return {
        "user_id": user_id,
        "user_name": user.name,
        "branches": [
            {
                "id": branch.id,
                "name": branch.name,
                "address": branch.address,
                "phone": branch.phone,
                "email": branch.email,
                "school_id": branch.school_id
            }
            for branch in branches
        ]
    }


@router.get("/branch/{branch_id}/users")
async def get_branch_assigned_users(
    branch_id: UUID,
    user_context: Dict[str, Any] = Depends(_branch_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get all BRANCH_ADMIN users assigned to a specific branch.
    
    **Requires:** Owner role
    """
    # user_context provided by dependency
    ValidationHelper.validate_owner_role(user_context, "view branch assignments")
    
    # Verify branch exists and belongs to user's school
    branch_service = BranchService(session)
    branch = await branch_service.get_branch_by_id(branch_id)
    
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    ValidationHelper.validate_same_school_access(current_user, branch.school_id, "branches")
    
    # Get assigned users
    assignment_service = BranchAssignmentService(session)
    users = await assignment_service.get_branch_assigned_users(branch_id)
    
    return {
        "branch_id": branch_id,
        "branch_name": branch.name,
        "users": [
            {
                "id": user.id,
                "name": user.name,
                "phone": user.phone,
                "email": user.email,
                "role": user.role.value
            }
            for user in users
        ]
    }


@router.get("/school/{school_id}")
async def get_school_assignments(
    school_id: UUID,
    user_context: Dict[str, Any] = Depends(_school_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get all branch assignments for a specific school.
    
    **Requires:** Owner role
    """
    # user_context provided by dependency
    ValidationHelper.validate_owner_role(user_context, "view school assignments")
    
    # Verify user can access this school
    ValidationHelper.validate_same_school_access(current_user, school_id, "schools")
    
    # Get all assignments
    assignment_service = BranchAssignmentService(session)
    assignments = await assignment_service.get_all_assignments_for_school(school_id)
    
    return {
        "school_id": school_id,
        "assignments": assignments
    }


@router.delete("/user/{user_id}/branch/{branch_id}")
async def remove_user_from_branch(
    user_id: UUID,
    branch_id: UUID,
    user_context: Dict[str, Any] = Depends(_user_delete_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Remove a user's assignment from a specific branch.
    
    **Requires:** Owner role
    """
    # user_context provided by dependency
    ValidationHelper.validate_owner_role(user_context, "remove branch assignments")
    
    # Verify user exists and belongs to current user's school
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    ValidationHelper.validate_same_school_access(current_user, user.school_id, "users")
    
    # Remove assignment
    assignment_service = BranchAssignmentService(session)
    success = await assignment_service.remove_user_from_branch(user_id, branch_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found"
        )
    
    return {"message": "Branch assignment removed successfully"}
