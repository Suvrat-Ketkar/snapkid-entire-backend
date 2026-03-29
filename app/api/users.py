"""User management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import EntityType, Action
from app.core.validation_helpers import ValidationHelper, create_consolidated_validator
from app.services.user_service import UserService
from app.services.branch_service import BranchService
from app.services.school_service import SchoolService
from app.services.branch_assignment_service import BranchAssignmentService
from app.services.class_assignment_service import ClassAssignmentService
from app.models.user import UserRole
from app.schemas.entities import (
    UserCreateRequest,
    UserUpdateRequest,
    UserRoleUpdateRequest,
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
    - **school_id**: Optional - auto-populated from JWT for non-global-admin users
    - **branch_id**: Required for branch_admin, teacher, and parent roles
    - **email**: Optional email address
    - **is_active**: Whether user account is active (default: true)
    
    **Note:** 
    - Frontend no longer needs to send school_id - it's automatically extracted from JWT
    - GLOBAL_ADMIN users must still explicitly provide school_id when creating users
    """
    # Consolidated permission + management check for user creation
    user_context = await ValidationHelper.validate_user_create_permissions(
        current_user, session, user_data.role
    )

    # Auto-populate school_id from JWT context if not provided
    if not user_data.school_id:
        current_user_school_id = current_user.get("school_id")
        if current_user_school_id:
            # For OWNER, BRANCH_ADMIN, TEACHER, PARENT - use their school from JWT
            user_data.school_id = UUID(current_user_school_id)
        elif user_data.role != UserRole.GLOBAL_ADMIN:
            # If no school_id in JWT and not creating GLOBAL_ADMIN, this is an error
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"school_id is required when creating {user_data.role.value} users"
            )

    # Role management rules already enforced by validate_user_create_permissions
    
    # Validate school exists if provided
    if user_data.school_id:
        school_service = SchoolService(session)
        school = await school_service.get_school_by_id(user_data.school_id)
        if not school:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="School not found"
            )
        
        # Validate OWNER can only create users in their own school
        await ValidationHelper.validate_owner_school_access_for_entity(
            user_context, current_user, session, user_data.school_id, "user"
        )
    
    # Validate branch exists if provided (used for assignment creation)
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
    # For branch-level roles, do not persist branch_id on the user; use branch_assignment instead
    branch_id_for_assignment = user_data.branch_id if user_data.role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] else None

    user = await user_service.create_user(
        name=user_data.name,
        phone=user_data.phone,
        role=user_data.role,
        school_id=user_data.school_id,
        email=user_data.email
    )
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create user. Phone number might already exist."
        )
    
    # If branch-level role, create a branch assignment entry
    if user and branch_id_for_assignment:
        assignment_service = BranchAssignmentService(session)
        success = await assignment_service.assign_branches_to_user(user.id, [branch_id_for_assignment])
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create branch assignment for the user"
            )

    # Assign classes to teacher if class_ids provided
    if user and user.role == UserRole.TEACHER and user_data.class_ids:
        from app.services.class_assignment_service import ClassAssignmentService
        class_service = ClassAssignmentService(session)
        await class_service.assign_classes_to_user(user.id, user_data.class_ids)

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
    _validator = create_consolidated_validator(EntityType.USER, Action.LIST)
    user_context = await _validator(current_user, session)
    
    # Get branch filtering based on user role
    branch_ids_filter = await ValidationHelper.get_user_filtered_branch_ids(
        current_user, session
    )
    
    # Handle empty access case for BRANCH_ADMIN with no assignments
    if branch_ids_filter is not None and len(branch_ids_filter) == 0:
        return UserListResponse(
            users=[],
            total=0,
            page=page,
            page_size=page_size,
            total_pages=0
        )
    
    # Apply role-based school and branch filtering
    filtered_school_id = school_id
    filtered_branch_id = branch_id
    
    if user_context["user_role"] == UserRole.BRANCH_ADMIN and branch_ids_filter:
        # BRANCH_ADMIN: Use first assigned branch's school if no school filter provided
        if not filtered_school_id:
            from app.services.branch_service import BranchService
            branch_service = BranchService(session)
            first_branch = await branch_service.get_branch_by_id(branch_ids_filter[0])
            if first_branch:
                filtered_school_id = first_branch.school_id
    elif user_context["user_role"] == UserRole.OWNER and user_context["user_school_id"]:
        # OWNER: Apply their school if no school filter provided
        if not filtered_school_id:
            filtered_school_id = UUID(user_context["user_school_id"])
    # For teacher/parent, JWT may include branch_id; fallback to it for filtering
    elif user_context["user_role"] in [UserRole.TEACHER, UserRole.PARENT] and user_context["user_branch_id"]:
        filtered_branch_id = UUID(user_context["user_branch_id"]) 
    
    # Get users using the service
    # When no specific role filter is requested (i.e. the Staff Directory view),
    # automatically exclude parent and global_admin accounts.
    STAFF_EXCLUDED_ROLES = [UserRole.PARENT, UserRole.GLOBAL_ADMIN]
    exclude_roles = STAFF_EXCLUDED_ROLES if role is None else None

    user_service = UserService(session)
    users, total = await user_service.list_users_with_branch_filter(
        page=page,
        page_size=page_size,
        search=search,
        role=role,
        school_id=filtered_school_id,
        branch_ids_filter=branch_ids_filter,
        is_active=is_active,
        exclude_roles=exclude_roles
    )
    # Attach a single assigned_branch_id to each user (batched lookup to avoid N+1)
    users_out = []
    if users:
        assignment_service = BranchAssignmentService(session)
        user_ids = [u.id for u in users]
        assign_map = await assignment_service.get_assignments_for_user_ids(user_ids)

        # Batch-fetch class assignments for all teachers in the page
        class_assignment_service = ClassAssignmentService(session)
        teacher_ids = [u.id for u in users if u.role == UserRole.TEACHER]
        class_map = await class_assignment_service.get_class_assignments_for_user_ids(teacher_ids)

        for u in users:
            assigned_list = assign_map.get(u.id) or []
            selected_branch = None
            if assigned_list:
                # prefer explicit branch_id query param if it matches
                if branch_id and any(str(b) == str(branch_id) for b in assigned_list):
                    selected_branch = branch_id
                elif branch_ids_filter:
                    inter = [b for b in assigned_list if b in branch_ids_filter]
                    if inter:
                        selected_branch = inter[0]
                if selected_branch is None:
                    selected_branch = assigned_list[0]

            # Build a Pydantic response object instead of mutating the ORM instance
            u_data = u.dict()
            u_data['assigned_branch_id'] = selected_branch
            u_data['assigned_class_ids'] = class_map.get(u.id, [])
            users_out.append(UserResponse(**u_data))
    else:
        users_out = []
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return UserListResponse(
        users=users_out,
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
    # Check permissions and get user context
    _validator = create_consolidated_validator(EntityType.USER, Action.READ)
    user_context = await _validator(current_user, session)
    
    # Get user
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Users can always view their own profile
    if str(user_id) == current_user.get("sub"):
        # Attach assigned branch id for the returned user and return Pydantic response
        assignment_service = BranchAssignmentService(session)
        assigned = await assignment_service.get_user_assigned_branches(user.id)
        assigned_branch_id = assigned[0].id if assigned else None
        user_data = user.dict()
        user_data['assigned_branch_id'] = assigned_branch_id
        return UserResponse(**user_data)
    
    # Validate access based on user role
    if user.school_id:
        await ValidationHelper.validate_owner_school_access_for_entity(
            user_context, current_user, session, user.school_id, "user"
        )
    elif user_context["user_role"] == UserRole.BRANCH_ADMIN:
        # BRANCH_ADMIN can view only users whose assigned branches intersect theirs
        from app.services.branch_assignment_service import BranchAssignmentService
        assignment_service = BranchAssignmentService(session)
        target_user_branches = await assignment_service.get_user_assigned_branches(user.id)
        my_branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session)
        if my_branch_ids is None:
            my_branch_ids = []
        target_branch_ids = [b.id for b in target_user_branches]
        if len(set(target_branch_ids).intersection(set(my_branch_ids))) == 0:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this user"
            )
    
    # Attach assigned branch id for the returned user (if any)
    assignment_service = BranchAssignmentService(session)
    assigned = await assignment_service.get_user_assigned_branches(user.id)
    assigned_branch_id = assigned[0].id if assigned else None
    setattr(user, 'assigned_branch_id', assigned_branch_id)

    # Attach assigned branch id for the returned user (if any) and return Pydantic response
    assignment_service = BranchAssignmentService(session)
    assigned = await assignment_service.get_user_assigned_branches(user.id)
    assigned_branch_id = assigned[0].id if assigned else None
    user_data = user.dict()
    user_data['assigned_branch_id'] = assigned_branch_id
    return UserResponse(**user_data)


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
    - **branch assignments** are managed separately
    """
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
        # Check permissions using centralized approach
        _validator = create_consolidated_validator(EntityType.USER, Action.UPDATE)
        user_context = await _validator(current_user, session)
        
        # OWNER can only update users in their own school
        if user.school_id:
            await ValidationHelper.validate_owner_school_access_for_entity(
                user_context, current_user, session, user.school_id, "user"
            )
    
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
    # branch assignment changes should be handled via dedicated endpoints or role update
    
    # Update the user
    updated_user = await user_service.update_user(
        user_id=user_id,
        name=user_data.name,
        phone=user_data.phone,
        email=user_data.email,
        is_active=user_data.is_active,
        school_id=user_data.school_id,
        
    )
    
    if not updated_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update user. Phone number might already exist."
        )
    
    return updated_user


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
    # Check permissions using centralized approach
    _validator = create_consolidated_validator(EntityType.USER, Action.DELETE)
    user_context = await _validator(current_user, session)
    
    current_user_id = current_user.get("id")
    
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
    
    # OWNER can only delete users in their own school
    if user.school_id:
        await ValidationHelper.validate_owner_school_access_for_entity(
            user_context, current_user, session, user.school_id, "user"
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
    Returns user details including branch and class assignments.
    """
    user_id = UUID(current_user["sub"])
    
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found"
        )
    
    # Get branch assignment
    from app.services.branch_assignment_service import BranchAssignmentService
    branch_assignment_service = BranchAssignmentService(session)
    assigned_branches = await branch_assignment_service.get_user_assigned_branches(user.id)
    assigned_branch_id = assigned_branches[0].id if assigned_branches else None
    
    # Get class assignments (for TEACHER role)
    assigned_class_ids = []
    if user.role == UserRole.TEACHER:
        from app.services.class_assignment_service import ClassAssignmentService
        class_assignment_service = ClassAssignmentService(session)
        assigned_classes = await class_assignment_service.get_user_assigned_classes(user.id)
        assigned_class_ids = [cls.id for cls in assigned_classes]
    
    # Prepare response data
    user_data = user.dict()
    user_data['assigned_branch_id'] = assigned_branch_id
    user_data['assigned_class_ids'] = assigned_class_ids
    
    return UserResponse(**user_data)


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
    print("=== Current User ===")
    print(current_user)   # just prints the dict
    print("===================")
    user_id = UUID(current_user["sub"])
    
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
    
    # Update the user's profile
    updated_user = await user_service.update_user(
        user_id=user_id,
        name=profile_data.name,
        email=profile_data.email
    )
    
    if not updated_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update profile"
        )
    
    return updated_user


@router.put("/{user_id}/role", response_model=UserResponse)
async def update_user_role(
    user_id: UUID,
    role_data: UserRoleUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a user's role.
    
    **Requires:** Owner role
    - **role**: New user role
    - **school_id**: Required for all roles except global_admin
    - **branch_id**: Required for branch_admin, teacher, and parent roles (used to create assignments)
    
    **Note:** 
    - Only OWNERs can change user roles
    - Users cannot change their own role
    - Role changes must be accompanied by appropriate school/branch assignments
    """
    # Check permissions using consolidated validator (permission + context)
    _validator = create_consolidated_validator(EntityType.USER, Action.UPDATE)
    user_context = await _validator(current_user, session)

    # Consolidated permission + management check for role update
    # We reuse the same helper but treat this as a management action for the target role
    user_context = await ValidationHelper.validate_user_create_permissions(
        current_user, session, role_data.role
    )
    
    current_user_id = current_user.get("id")
    
    # Prevent changing own role
    if str(user_id) == current_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot change your own role"
        )
    
    # Get the user to be updated
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Check if role is actually changing
    if user.role == role_data.role:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User already has this role"
        )
    
    # Validate school exists if provided
    if role_data.school_id:
        school_service = SchoolService(session)
        school = await school_service.get_school_by_id(role_data.school_id)
        if not school:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="School not found"
            )
        
        # Ensure the owner can only assign users to their own school
        current_user_school_id = current_user.get("school_id")
        if current_user_school_id and str(role_data.school_id) != current_user_school_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only assign users to your own school"
            )
    
    # Validate branch exists if provided
    if role_data.branch_id:
        branch_service = BranchService(session)
        branch = await branch_service.get_branch_by_id(role_data.branch_id)
        if not branch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Branch not found"
            )
        
        # Ensure branch belongs to the specified school
        if role_data.school_id and branch.school_id != role_data.school_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Branch does not belong to the specified school"
            )
        
        # Ensure the owner can only assign users to branches in their school
        current_user_school_id = current_user.get("school_id")
        if current_user_school_id and str(branch.school_id) != current_user_school_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only assign users to branches in your own school"
            )
    
    # Update the user's role
    updated_user = await user_service.update_user_role(
        user_id=user_id,
        role=role_data.role,
        school_id=role_data.school_id,
        branch_id=role_data.branch_id
    )
    
    if not updated_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update user role"
        )
    
    # If branch provided for branch-level roles, (re)assign accordingly
    if updated_user and role_data.role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and role_data.branch_id:
        assignment_service = BranchAssignmentService(session)
        success = await assignment_service.assign_branches_to_user(updated_user.id, [role_data.branch_id])
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to update branch assignment for the user"
            )

    return updated_user


@router.post("/{user_id}/archive")
async def archive_user(
    user_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Deactivate (soft-delete) a user — sets is_active=False.

    The user record is preserved in the database. They lose the ability to log in.

    **Permissions:** OWNER, BRANCH_ADMIN, or GLOBAL_ADMIN.
    - BRANCH_ADMIN can only archive users assigned to their branches.
    **Note:** Users cannot deactivate their own account.
    """
    _validator = create_consolidated_validator(EntityType.USER, Action.DELETE)
    user_context = await _validator(current_user, session)

    # Prevent self-deactivation
    if str(user_id) == current_user.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own account"
        )

    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # OWNER: can only deactivate users in their own school
    if user_context["user_role"] == UserRole.OWNER and user.school_id:
        await ValidationHelper.validate_owner_school_access_for_entity(
            user_context, current_user, session, user.school_id, "user"
        )

    # BRANCH_ADMIN: can only deactivate users assigned to their branches
    if user_context["user_role"] == UserRole.BRANCH_ADMIN:
        my_branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session)
        if my_branch_ids is not None:
            target_branches = await BranchAssignmentService(session).get_user_assigned_branches(user.id)
            target_branch_ids = [b.id for b in target_branches]
            if not any(bid in my_branch_ids for bid in target_branch_ids):
                # Also allow if user has no branch assignments but belongs to same school
                # (e.g. an OWNER-level user in the school — but BRANCH_ADMIN shouldn't archive OWNER)
                if user.role in [UserRole.OWNER, UserRole.GLOBAL_ADMIN]:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Branch Admins cannot deactivate Owner or Global Admin accounts"
                    )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only deactivate users assigned to your branches"
                )

    if not user.is_active:
        return {"message": "User is already deactivated"}

    updated = await user_service.update_user(user_id=user_id, is_active=False)
    if not updated:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to deactivate user")

    return {"message": "User deactivated successfully"}


@router.post("/{user_id}/activate")
async def activate_user(
    user_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Re-activate a previously deactivated user — sets is_active=True.

    **Permissions:** OWNER or GLOBAL_ADMIN only.
    """
    _validator = create_consolidated_validator(EntityType.USER, Action.UPDATE)
    user_context = await _validator(current_user, session)

    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # OWNER can only activate users in their own school
    if user.school_id:
        await ValidationHelper.validate_owner_school_access_for_entity(
            user_context, current_user, session, user.school_id, "user"
        )

    if user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User is already active")

    updated = await user_service.update_user(user_id=user_id, is_active=True)
    if not updated:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to activate user")

    return {"message": "User activated successfully"}


from pydantic import BaseModel as _BaseModel
from typing import List as _List

class ClassAssignmentRequest(_BaseModel):
    class_ids: _List[UUID]


@router.post("/{user_id}/assign-classes")
async def assign_classes_to_user(
    user_id: UUID,
    body: ClassAssignmentRequest,
    current_user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Assign (replace) classes for a TEACHER user.

    **Permissions:** OWNER, BRANCH_ADMIN, GLOBAL_ADMIN.
    - Replaces all existing class assignments with the provided list.
    """
    _validator = create_consolidated_validator(EntityType.USER, Action.UPDATE)
    user_context = await _validator(current_user, session)

    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if user.role != UserRole.TEACHER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Class assignments are only applicable to TEACHER users"
        )

    # BRANCH_ADMIN: ensure target user is in one of their branches
    if user_context["user_role"] == UserRole.BRANCH_ADMIN:
        my_branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session)
        if my_branch_ids is not None:
            target_branches = await BranchAssignmentService(session).get_user_assigned_branches(user.id)
            target_branch_ids = [b.id for b in target_branches]
            if not any(bid in my_branch_ids for bid in target_branch_ids):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only manage classes for teachers in your branches"
                )

    from app.services.class_assignment_service import ClassAssignmentService
    class_assignment_service = ClassAssignmentService(session)
    success = await class_assignment_service.assign_classes_to_user(user.id, body.class_ids)

    if not success and body.class_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to assign classes. Ensure the class IDs are valid and belong to the teacher's school."
        )

    return {"message": "Classes assigned successfully"}
