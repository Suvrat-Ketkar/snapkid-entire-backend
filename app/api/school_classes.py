"""School class management API endpoints."""

from typing import Dict, Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import EntityType, Action
from app.core.validation_helpers import ValidationHelper, create_consolidated_validator
from app.services.school_class_service import SchoolClassService
from app.services.branch_service import BranchService
from app.services.school_service import SchoolService
from app.schemas.entities import (
    SchoolClassCreate,
    SchoolClassUpdate,
    SchoolClassResponse,
    SchoolClassListResponse,
    EntityListParams
)
from app.models.user import UserRole


router = APIRouter(prefix="/classes", tags=["classes"])


@router.post("/", response_model=SchoolClassResponse, status_code=status.HTTP_201_CREATED)
async def create_class(
    class_data: SchoolClassCreate,
    user_context: Dict[str, Any] = Depends(lambda current_user=Depends(get_current_user), session=Depends(get_session): None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new class.

    Permissions:
    - OWNER: Must provide `school_id` and `branch_id` in the request body. `school_id` is validated against token.
    - BRANCH_ADMIN: `branch_id` will be taken from the JWT token and `school_id` inferred from that branch.

    Request body:
    - name: class name
    - school_id: required for OWNER
    - branch_id: required for OWNER; ignored for BRANCH_ADMIN
    """
    # Check permissions and get user context
    # Use consolidated validator: create_consolidated_validator(EntityType.SCHOOL_CLASS, Action.CREATE)
    _validator = create_consolidated_validator(EntityType.SCHOOL_CLASS, Action.CREATE)
    user_context = await _validator(current_user, session)

    # Owner must specify school_id and branch_id in body; but ensure owner school matches token
    user_role = user_context.get("user_role")

    if user_role == UserRole.OWNER:
        # Validate owner school access
        if not class_data.school_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="school_id required for OWNER")

        await ValidationHelper.validate_owner_school_access_for_entity(
            user_context, current_user, session, class_data.school_id, "class"
        )

    elif user_role == UserRole.BRANCH_ADMIN:
        # BRANCH_ADMIN cannot specify arbitrary branch; take user's branch from token
        user_branch_id = user_context.get("user_branch_id")
        if not user_branch_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No branch assignment found for BRANCH_ADMIN")
        # Override the branch_id and school_id in the payload
        class_data = class_data.model_copy(update={"branch_id": UUID(user_branch_id)})
        # Derive school_id from branch
        branch_service = BranchService(session)
        branch = await branch_service.get_branch_by_id(UUID(user_branch_id))
        if not branch:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assigned branch not found")
        class_data = class_data.model_copy(update={"school_id": branch.school_id})
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to create classes")

    # Validate school and branch exist
    school_service = SchoolService(session)
    school = await school_service.get_school_by_id(class_data.school_id)
    if not school:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="School not found")

    branch_service = BranchService(session)
    if class_data.branch_id and not await branch_service.branch_belongs_to_school(class_data.branch_id, class_data.school_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Branch does not belong to the specified school")

    class_service = SchoolClassService(session)
    school_class = await class_service.create_class(class_data)

    if not school_class:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to create class")

    return school_class


@router.get("/", response_model=SchoolClassListResponse)
async def list_classes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    school_id: Optional[UUID] = Query(None),
    branch_id: Optional[UUID] = Query(None),
    include_archived: bool = Query(False),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List classes with pagination.

    - OWNER: can filter by school_id or will be scoped to their school
    - BRANCH_ADMIN: will be scoped to their assigned branch (branch_id ignored)
    """
    _validator = create_consolidated_validator(EntityType.SCHOOL_CLASS, Action.LIST)
    user_context = await _validator(current_user, session)

    params = EntityListParams(page=page, page_size=page_size, search=search)

    user_role = user_context.get("user_role")

    # Owner scoping
    filtered_school_id = school_id
    if user_role == UserRole.OWNER and user_context.get("user_school_id"):
        if not filtered_school_id:
            filtered_school_id = UUID(user_context.get("user_school_id"))

    # Branch admin scoping
    filtered_branch_id = branch_id
    if user_role == UserRole.BRANCH_ADMIN and user_context.get("user_branch_id"):
        filtered_branch_id = UUID(user_context.get("user_branch_id"))

    class_service = SchoolClassService(session)
    classes, total = await class_service.get_classes_with_pagination(
        params, filtered_school_id, filtered_branch_id, include_archived=include_archived
    )

    total_pages = (total + page_size - 1) // page_size if total > 0 else 1

    return SchoolClassListResponse(
        classes=classes,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{class_id}", response_model=SchoolClassResponse)
async def get_class(
    class_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Get a class by ID."""
    _validator = create_consolidated_validator(EntityType.SCHOOL_CLASS, Action.READ)
    user_context = await _validator(current_user, session)

    class_service = SchoolClassService(session)
    school_class = await class_service.get_class_by_id(class_id)
    if not school_class:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

    # If archived and user is not owner/global admin, treat as not found
    if school_class.archived and user_context.get("user_role") not in [UserRole.GLOBAL_ADMIN, UserRole.OWNER]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

    # Branch admin validation: ensure class belongs to their branch
    if user_context.get("user_role") == UserRole.BRANCH_ADMIN:
        user_branch = user_context.get("user_branch_id")
        if user_branch and str(school_class.branch_id) != str(user_branch):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this class")

    return school_class


@router.put("/{class_id}", response_model=SchoolClassResponse)
async def update_class(
    class_id: UUID,
    class_data: SchoolClassUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Update an existing class."""
    _validator = create_consolidated_validator(EntityType.SCHOOL_CLASS, Action.UPDATE)
    user_context = await _validator(current_user, session)

    # Only OWNER or BRANCH_ADMIN (for their branch) can update
    if user_context.get("user_role") not in [UserRole.OWNER, UserRole.BRANCH_ADMIN, UserRole.GLOBAL_ADMIN]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")

    class_service = SchoolClassService(session)
    school_class = await class_service.get_class_by_id(class_id)
    if not school_class:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

    # BRANCH_ADMIN check
    if user_context.get("user_role") == UserRole.BRANCH_ADMIN:
        user_branch = user_context.get("user_branch_id")
        if user_branch and str(school_class.branch_id) != str(user_branch):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot update class from another branch")

    updated = await class_service.update_class(class_id, class_data)
    if not updated:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to update class")

    return updated


@router.post("/{class_id}/archive")
async def archive_class(
    class_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Archive (soft-delete) a class — sets archived=True, class remains in database."""
    _validator = create_consolidated_validator(EntityType.SCHOOL_CLASS, Action.DELETE)
    user_context = await _validator(current_user, session)

    # Only OWNER or GLOBAL_ADMIN can archive classes
    if user_context.get("user_role") not in [UserRole.OWNER, UserRole.GLOBAL_ADMIN]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to archive classes")

    class_service = SchoolClassService(session)
    success = await class_service.archive_class(class_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found or archive failed")

    return {"message": "Class archived successfully"}


@router.post("/{class_id}/unarchive")
async def unarchive_class(
    class_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Unarchive (restore) a class — sets archived=False, making it active again."""
    _validator = create_consolidated_validator(EntityType.SCHOOL_CLASS, Action.UPDATE)
    user_context = await _validator(current_user, session)

    # Only OWNER or GLOBAL_ADMIN can unarchive classes
    if user_context.get("user_role") not in [UserRole.OWNER, UserRole.GLOBAL_ADMIN]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions to unarchive classes")

    class_service = SchoolClassService(session)

    # Confirm the class exists
    school_class = await class_service.get_class_by_id(class_id)
    if not school_class:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Class not found")

    if not school_class.archived:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Class is not archived")

    success = await class_service.unarchive_class(class_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to unarchive class")

    return {"message": "Class unarchived successfully"}
