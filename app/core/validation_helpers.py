"""
Validation helper functions to eliminate redundant permission checking code.
Centralizes common validation patterns used across multiple API endpoints.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserRole
from app.core.permissions import PermissionChecker, EntityType, Action
from app.services.branch_assignment_service import BranchAssignmentService
from app.services.class_assignment_service import ClassAssignmentService


class ValidationHelper:
    """Central validation helper to reduce code duplication."""
    
    @staticmethod
    async def check_entity_permission_and_get_user_context(
        current_user: Dict[str, Any],
        session: AsyncSession,
        entity_type: EntityType,
        action: Action
    ) -> Dict[str, Any]:
        """
        Standard permission check with user context extraction.
        For BRANCH_ADMIN users, pre-loads assigned branches into the context
        so downstream validators don't repeat the DB call.
        """
        user_role = UserRole(current_user["role"])
        PermissionChecker.check_permission(user_role, entity_type, action)

        context: Dict[str, Any] = {
            "user_role": user_role,
            "user_id": UUID(current_user["sub"]),
            "user_school_id": current_user.get("school_id"),
            "user_branch_id": current_user.get("branch_id"),
            "user_phone": current_user.get("phone")
        }

        # Pre-load BRANCH_ADMIN assigned branches once per request so all
        # downstream validators can read context["assigned_branch_ids"] without
        # hitting the database again.
        if user_role == UserRole.BRANCH_ADMIN:
            assignment_service = BranchAssignmentService(session)
            assigned_branches = await assignment_service.get_user_assigned_branches(context["user_id"])
            if not assigned_branches:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You have no branch assignments. Contact your Owner."
                )
            context["assigned_branches"] = assigned_branches
            context["assigned_branch_ids"] = [b.id for b in assigned_branches]
            # Derive school from first assigned branch (all must share the same school)
            context["user_school_id"] = str(assigned_branches[0].school_id)

        return context
    
    @staticmethod
    async def get_branch_admin_context(
        current_user: Dict[str, Any],
        session: AsyncSession
    ) -> Optional[Dict[str, Any]]:
        """
        Get BRANCH_ADMIN user context including assigned branches.
        Returns None for non-BRANCH_ADMIN users.
        """
        if current_user.get("role") != UserRole.BRANCH_ADMIN.value:
            return None
        
        assignment_service = BranchAssignmentService(session)
        user_id = UUID(current_user["sub"])
        
        assigned_branches = await assignment_service.get_user_assigned_branches(user_id)
        if not assigned_branches:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You have no branch assignments. Contact your Owner."
            )
        
        return {
            "assigned_branches": assigned_branches,
            "assigned_branch_ids": [branch.id for branch in assigned_branches],
            "school_id": assigned_branches[0].school_id  # All branches should be in same school
        }
    
    @staticmethod
    async def validate_branch_access_for_role(
        user_context: Dict[str, Any],
        target_branch_id: UUID,
        session: AsyncSession
    ) -> None:
        """
        Validate if user can access the target branch based on their role.
        Uses branch data pre-loaded into user_context by
        check_entity_permission_and_get_user_context when available.
        """
        user_role = user_context["user_role"]

        if user_role == UserRole.GLOBAL_ADMIN:
            return

        if user_role == UserRole.OWNER:
            user_school_id = user_context.get("user_school_id")
            if not user_school_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="OWNER user has no school assignment"
                )
            from app.services.branch_service import BranchService
            branch = await BranchService(session).get_branch_by_id(target_branch_id)
            if not branch or branch.school_id != UUID(user_school_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access branches in your assigned school"
                )

        elif user_role == UserRole.BRANCH_ADMIN:
            # Use pre-loaded assignments from context; fall back to DB only if context
            # was constructed manually (e.g. inside validate_student_access).
            assigned_ids = user_context.get("assigned_branch_ids")
            if assigned_ids is None:
                branches = await BranchAssignmentService(session).get_user_assigned_branches(
                    user_context["user_id"]
                )
                assigned_ids = [b.id for b in branches]
            if target_branch_id not in assigned_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access branches assigned to you by the Owner"
                )

        elif user_role == UserRole.TEACHER:
            user_branch_id = user_context.get("user_branch_id")
            if user_branch_id and UUID(user_branch_id) == target_branch_id:
                return
            assigned_branches = await BranchAssignmentService(session).get_user_assigned_branches(
                user_context["user_id"]
            )
            if target_branch_id not in {b.id for b in assigned_branches}:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your assigned branch"
                )

        elif user_role == UserRole.PARENT:
            user_branch_id = user_context.get("user_branch_id")
            if not user_branch_id or UUID(user_branch_id) != target_branch_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your assigned branch"
                )
    
    @staticmethod
    async def validate_teacher_class_access(
        teacher_id: UUID,
        class_id: UUID,
        session: AsyncSession
    ) -> None:
        """Validate that a teacher can assign students to the given class."""
        class_assignment_service = ClassAssignmentService(session)
        teacher_classes = await class_assignment_service.get_user_assigned_classes(teacher_id)

        if not teacher_classes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not assigned to any classes"
            )

        teacher_class_ids = {assigned_class.id for assigned_class in teacher_classes}
        if class_id not in teacher_class_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to assign students to this class"
            )

    @staticmethod
    async def get_user_filtered_branch_ids(
        current_user: Dict[str, Any],
        session: AsyncSession,
        requested_branch_id: Optional[UUID] = None,
        user_context: Optional[Dict[str, Any]] = None
    ) -> Optional[List[UUID]]:
        """
        Get branch IDs that should be used for filtering based on user role.
        Returns None for unrestricted access, empty list for no access.

        Args:
            requested_branch_id: If provided, validate user can access this specific branch.
            user_context: Optional pre-loaded context from check_entity_permission_and_get_user_context.
                          When provided for BRANCH_ADMIN, skips the DB lookup for assigned branches.
        """
        user_role = current_user.get("role")
        user_branch_id = current_user.get("branch_id")

        if user_role in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value]:
            return None

        if user_role == UserRole.BRANCH_ADMIN.value:
            # Use pre-loaded branches from context when available
            if user_context and "assigned_branch_ids" in user_context:
                assigned_branch_ids = user_context["assigned_branch_ids"]
            else:
                branch_admin_ctx = await ValidationHelper.get_branch_admin_context(current_user, session)
                if not branch_admin_ctx:
                    return []
                assigned_branch_ids = branch_admin_ctx["assigned_branch_ids"]

            if requested_branch_id:
                if requested_branch_id not in assigned_branch_ids:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access branches assigned to you by the Owner"
                    )
                return [requested_branch_id]
            return assigned_branch_ids

        if user_role in [UserRole.TEACHER.value, UserRole.PARENT.value] and user_branch_id:
            branch_id = UUID(user_branch_id)
            if requested_branch_id and requested_branch_id != branch_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your assigned branch"
                )
            return [branch_id]

        return []
    
    @staticmethod
    async def validate_school_access(
        current_user: Dict[str, Any],
        session: AsyncSession,
        target_school_id: UUID
    ) -> None:
        """
        Validate user can access the target school.
        """
        user_role = current_user.get("role")
        user_school_id = current_user.get("school_id")
        user_branch_id = current_user.get("branch_id")
        
        # Global admin has unrestricted access
        if user_role == UserRole.GLOBAL_ADMIN.value:
            return
        
        # Owner and BRANCH_ADMIN restricted to their school
        elif user_role in [UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
            if not user_school_id or UUID(user_school_id) != target_school_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your assigned school"
                )
        
        # Teachers and parents access through their branch's school
        elif user_role in [UserRole.TEACHER.value, UserRole.PARENT.value] and user_branch_id:
            from app.services.branch_service import BranchService
            branch_service = BranchService(session)
            user_branch = await branch_service.get_branch_by_id(UUID(user_branch_id))
            
            if not user_branch or user_branch.school_id != target_school_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your branch's school"
                )
        
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this school"
            )
    
    @staticmethod
    async def validate_owner_school_access_for_entity(
        user_context: Dict[str, Any],
        current_user: Dict[str, Any],
        session: AsyncSession,
        entity_school_id: UUID,
        entity_name: str = "resource"
    ) -> None:
        """
        Centralized OWNER school access validation helper.
        Validates that OWNER users can only access entities in their own school.
        
        Args:
            user_context: User context from check_entity_permission_and_get_user_context
            current_user: Current user JWT payload
            session: Database session
            entity_school_id: School ID of the entity being accessed
            entity_name: Name of the entity type for error messages
        """
        if user_context["user_role"] == UserRole.OWNER and entity_school_id:
            await ValidationHelper.validate_school_access(current_user, session, entity_school_id)
    
    @staticmethod
    async def validate_student_access(
        current_user: Dict[str, Any],
        session: AsyncSession,
        student_branch_id: UUID,
        student_parent_phones: Optional[object] = None
    ) -> None:
        """
        Validate user can access a student based on branch and parent relationship.
        """
        user_role = current_user.get("role")
        user_phone = current_user.get("phone")
        
        # Global admin can access any student
        if user_role == UserRole.GLOBAL_ADMIN.value:
            return
        
        # OWNER can access students in their school's branches
        elif user_role == UserRole.OWNER.value:
            user_school_id = current_user.get("school_id")
            if user_school_id:
                # Get the branch to check if it belongs to user's school
                from app.services.branch_service import BranchService
                branch_service = BranchService(session)
                branch = await branch_service.get_branch_by_id(student_branch_id)
                
                if not branch or branch.school_id != UUID(user_school_id):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access students in branches of your assigned school"
                    )
            else:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="OWNER user has no school assignment"
                )
        
        # BRANCH_ADMIN can access students in assigned branches
        elif user_role == UserRole.BRANCH_ADMIN.value:
            await ValidationHelper.validate_branch_access_for_role(
                {"user_role": UserRole.BRANCH_ADMIN, "user_id": UUID(current_user["sub"])},
                student_branch_id,
                session
            )
        
        # Teachers can access students in their branch
        elif user_role == UserRole.TEACHER.value:
            user_branch_id = current_user.get("branch_id")
            if not user_branch_id or UUID(user_branch_id) != student_branch_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access students in your branch"
                )
        
        # Parents can only access their own children
        elif user_role == UserRole.PARENT.value:
            # student_parent_phones can be a single string or an iterable of strings
            if not student_parent_phones:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your own children"
                )

            # Normalize to list
            phones = []
            if isinstance(student_parent_phones, (list, tuple, set)):
                phones = [p for p in student_parent_phones if p]
            elif isinstance(student_parent_phones, str):
                phones = [student_parent_phones]

            if user_phone not in phones:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your own children"
                )
        
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this student"
            )
    
    @staticmethod
    def validate_global_admin_backoffice_access(current_user: Dict[str, Any]) -> None:
        """
        Centralized validation for backoffice access - ensures global admin + backoffice platform.
        Eliminates redundant security checks across backoffice endpoints.
        
        Args:
            current_user: Current user JWT payload
        
        Raises:
            HTTPException: If user doesn't have proper backoffice access
        """
        # Check platform (backoffice token validation)
        platform = current_user.get("platform", "")
        if platform != "backoffice":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid token platform. Use backoffice authentication endpoints."
            )
        
        # Check role (global admin validation)
        if current_user.get("role") != UserRole.GLOBAL_ADMIN.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Only global administrators can access backoffice."
            )
    
    @staticmethod
    def validate_owner_role(user_context: Dict[str, Any], action_description: str = "perform this action") -> None:
        """
        Centralized OWNER role validation helper.
        Eliminates repeated manual role checks for OWNER-only operations.
        
        Args:
            user_context: User context from check_entity_permission_and_get_user_context
            action_description: Description of the action for error messages
        
        Raises:
            HTTPException: If user is not an OWNER
        """
        if user_context["user_role"] != UserRole.OWNER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Only OWNER users can {action_description}"
            )
    
    @staticmethod
    def validate_same_school_access(current_user: Dict[str, Any], target_school_id: UUID, entity_description: str = "entity") -> None:
        """
        Centralized same-school validation helper.
        Validates that OWNER users can only access entities in their own school.
        
        Args:
            current_user: Current user JWT payload
            target_school_id: School ID of the target entity
            entity_description: Description of the entity for error messages
        
        Raises:
            HTTPException: If user cannot access the school
        """
        current_user_school_id = current_user.get("school_id")
        if current_user_school_id and str(target_school_id) != current_user_school_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You can only access {entity_description} in your own school"
            )

    @staticmethod
    async def get_user_scoped_school_id(
        current_user: Dict[str, Any],
        session: AsyncSession,
        requested_school_id: Optional[UUID] = None,
        branch_ids_filter: Optional[List[UUID]] = None,
        user_context: Optional[Dict[str, Any]] = None
    ) -> Optional[UUID]:
        """
        Derive and validate the effective school_id for the current user.

        Behavior by role:
        - GLOBAL_ADMIN: returns requested_school_id (no restriction)
        - OWNER: returns requested_school_id or user's school_id; enforces same-school if requested is provided
        - BRANCH_ADMIN: returns the school_id from assigned branches; validates requested_school_id if provided
        - TEACHER/PARENT: returns the school_id from the user's branch; validates requested_school_id if provided
        """
        from app.models.user import UserRole

        role = current_user.get("role")
        # Fast path: global admin is unrestricted
        if role == UserRole.GLOBAL_ADMIN.value:
            return requested_school_id

        # Owner: scope to their own school
        if role == UserRole.OWNER.value:
            user_school_id_str = current_user.get("school_id")
            if not user_school_id_str:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="OWNER user has no school assignment"
                )
            user_school_id = UUID(user_school_id_str)
            if requested_school_id and requested_school_id != user_school_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access entities in your own school"
                )
            return requested_school_id or user_school_id

        # Branch Admin: use assigned branches context
        if role == UserRole.BRANCH_ADMIN.value:
            # Use pre-loaded school_id from context when available
            if user_context and user_context.get("user_school_id"):
                admin_school_id = UUID(user_context["user_school_id"])
            else:
                branch_admin_ctx = await ValidationHelper.get_branch_admin_context(current_user, session)
                if not branch_admin_ctx:
                    return None
                admin_school_id = branch_admin_ctx.get("school_id")
            if requested_school_id and requested_school_id != admin_school_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access branches within your assigned school"
                )
            return admin_school_id

        # Teacher/Parent: use user's branch to derive school
        if role in [UserRole.TEACHER.value, UserRole.PARENT.value]:
            user_branch_id_str = current_user.get("branch_id")
            if not user_branch_id_str:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You have no branch assignment"
                )
            from app.services.branch_service import BranchService
            branch_service = BranchService(session)
            user_branch = await branch_service.get_branch_by_id(UUID(user_branch_id_str))
            if not user_branch:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Branch not found"
                )
            if requested_school_id and requested_school_id != user_branch.school_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only access your branch's school"
                )
            return user_branch.school_id

        # Default: return requested as-is (or None)
        return requested_school_id

    @staticmethod
    async def validate_user_create_permissions(
        current_user: Dict[str, Any],
        session: AsyncSession,
        target_user_role: UserRole
    ) -> Dict[str, Any]:
        """
        Consolidated helper used during user creation and role changes.
        - Verifies the caller has permission to perform USER CREATE/UPDATE actions
        - Verifies the caller is allowed to manage the target role (delegation rules)

        Returns the user_context dictionary produced by
        `check_entity_permission_and_get_user_context` for downstream checks.
        """
        # Check permission and get user context for creating/updating users
        user_context = await ValidationHelper.check_entity_permission_and_get_user_context(
            current_user, session, EntityType.USER, Action.CREATE
        )

        # Enforce role management rules (who can create/manage which roles)
        PermissionChecker.check_user_management_access(
            user_context["user_role"],
            Action.CREATE,
            current_user_id=UUID(current_user.get("sub")),
            target_user_role=target_user_role
        )

        return user_context


def create_consolidated_validator(entity_type: EntityType, action: Action):
    """
    Factory that returns a FastAPI-injectable dependency function.
    The returned function embeds Depends() on its parameters so it can be used
    directly in endpoint signatures without intermediate wrapper functions:

        user_context: Dict = Depends(create_consolidated_validator(EntityType.USER, Action.READ))
    """
    from fastapi import Depends as _Depends
    from app.core.database import get_session as _get_session
    from app.core.dependencies import get_current_user as _get_current_user

    async def validator(
        current_user: Dict[str, Any] = _Depends(_get_current_user),
        session: AsyncSession = _Depends(_get_session)
    ) -> Dict[str, Any]:
        return await ValidationHelper.check_entity_permission_and_get_user_context(
            current_user, session, entity_type, action
        )

    return validator

  