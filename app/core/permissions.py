"""Role-based access control (RBAC) permission system."""

from enum import Enum
from typing import Dict, Any, Optional
from uuid import UUID

from fastapi import HTTPException, status

from app.models.user import UserRole


class EntityType(str, Enum):
    """Types of entities in the system."""
    SCHOOL = "school"
    BRANCH = "branch"
    STUDENT = "student"
    USER = "user"
    SCHOOL_CLASS = "school_class"
    MEDIA = "media"
    MEDIA_FOLDER = "media_folder"


class Action(str, Enum):
    """Actions that can be performed on entities."""
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    LIST = "list"
    APPROVE = "approve"
    PUBLISH = "publish"


class PermissionChecker:
    """Check permissions for different user roles and actions."""
    
    # Permission matrix: role -> entity_type -> actions
    PERMISSIONS = {
        UserRole.GLOBAL_ADMIN: {
            # Global Admin has full access to everything across all schools
            EntityType.SCHOOL: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.BRANCH: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.STUDENT: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.USER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST, Action.APPROVE, Action.PUBLISH],
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.SCHOOL_CLASS: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
        },
        UserRole.OWNER: {
            # Owner has full access within their school and ALL its branches
            EntityType.SCHOOL: [Action.READ, Action.UPDATE, Action.LIST],  # Cannot create/delete schools
            EntityType.BRANCH: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # ALL branches in their school
            EntityType.STUDENT: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # ALL students in their school
            EntityType.USER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # ALL users in their school
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST, Action.APPROVE, Action.PUBLISH],  # ALL media in their school
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # ALL folders in their school
            EntityType.SCHOOL_CLASS: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # ALL classes in their school
        },
        UserRole.BRANCH_ADMIN: {
            # Branch Admin manages only branches assigned to them by the Owner
            EntityType.SCHOOL: [Action.READ],
            EntityType.BRANCH: [Action.READ, Action.UPDATE, Action.LIST],  # Only assigned branches
            EntityType.STUDENT: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # Only in assigned branches
            EntityType.USER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # Can manage Teachers, Parents in assigned branches
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST, Action.APPROVE, Action.PUBLISH],  # Only in assigned branches
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # Only in assigned branches
            EntityType.SCHOOL_CLASS: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],  # Classes in assigned branches
        },
        UserRole.TEACHER: {
            EntityType.SCHOOL: [Action.READ],
            EntityType.BRANCH: [Action.READ, Action.LIST],  # Only their own branch
            EntityType.STUDENT: [Action.CREATE, Action.READ, Action.UPDATE, Action.LIST],  # Only in their branch
            EntityType.USER: [Action.READ],  # Only themselves
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.SCHOOL_CLASS: [Action.READ, Action.UPDATE, Action.LIST],  # Can view/list and update classes in their branch
        },
        UserRole.PARENT: {
            EntityType.SCHOOL: [Action.READ],
            EntityType.BRANCH: [Action.READ, Action.LIST],  # Only their child's branch
            EntityType.STUDENT: [Action.READ, Action.UPDATE],  # Only their own children, limited update
            EntityType.USER: [Action.READ, Action.UPDATE],  # Only themselves
            EntityType.MEDIA: [Action.READ, Action.LIST],  # Only their children's media
            EntityType.MEDIA_FOLDER: [Action.READ, Action.LIST],  # Only folders containing their children's media
        }
    }
    
    @classmethod
    def has_permission(
        self,
        user_role: UserRole,
        entity_type: EntityType,
        action: Action
    ) -> bool:
        """Check if a user role has permission for an action on an entity type."""
        role_permissions = self.PERMISSIONS.get(user_role, {})
        entity_permissions = role_permissions.get(entity_type, [])
        return action in entity_permissions
    
    @classmethod
    def check_permission(
        self,
        user_role: UserRole,
        entity_type: EntityType,
        action: Action,
        error_message: Optional[str] = None
    ) -> None:
        """Check permission and raise HTTPException if not allowed."""
        if not self.has_permission(user_role, entity_type, action):
            if not error_message:
                error_message = f"Insufficient permissions for {action.value} on {entity_type.value}"
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=error_message
            )
    
    @classmethod
    def check_school_access(
        self,
        user_role: UserRole,
        action: Action,
        target_school_id: Optional[UUID] = None,
        user_branch_school_id: Optional[UUID] = None
    ) -> None:
        """Check access to school resources with additional context validation."""
        self.check_permission(user_role, EntityType.SCHOOL, action)
        
        # Additional checks based on role hierarchy
        if user_role == UserRole.GLOBAL_ADMIN:
            # Global Admin has no restrictions
            pass
        elif user_role == UserRole.OWNER:
            # Owner can only access their own school
            if target_school_id and user_branch_school_id:
                if target_school_id != user_branch_school_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access your associated school"
                    )
        elif user_role == UserRole.BRANCH_ADMIN:
            # Branch Admins can only read schools, no additional restrictions
            if action not in [Action.READ, Action.LIST]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Branch Admins can only view school information"
                )
        elif user_role in [UserRole.TEACHER, UserRole.PARENT]:
            # Teachers and parents can only view their associated school
            if target_school_id and user_branch_school_id:
                if target_school_id != user_branch_school_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access your associated school"
                    )
    
    @classmethod
    def check_branch_access(
        self,
        user_role: UserRole,
        action: Action,
        target_branch_id: Optional[UUID] = None,
        user_branch_id: Optional[UUID] = None
    ) -> None:
        """Check access to branch resources with additional context validation."""
        self.check_permission(user_role, EntityType.BRANCH, action)
        
        # Additional checks for teachers and parents
        if user_role in [UserRole.TEACHER, UserRole.PARENT]:
            if target_branch_id and user_branch_id:
                if target_branch_id != user_branch_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access your associated branch"
                    )
    
    @classmethod
    def check_student_access(
        self,
        user_role: UserRole,
        action: Action,
        target_student_branch_id: Optional[UUID] = None,
        target_student_parent_phone: Optional[str] = None,
        user_branch_id: Optional[UUID] = None,
        user_phone: Optional[str] = None
    ) -> None:
        """Check access to student resources with additional context validation."""
        self.check_permission(user_role, EntityType.STUDENT, action)
        
        # Additional checks based on role
        if user_role == UserRole.TEACHER:
            # Teachers can only access students in their branch
            if target_student_branch_id and user_branch_id:
                if target_student_branch_id != user_branch_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access students in your branch"
                    )
        elif user_role == UserRole.PARENT:
            # Parents can only access their own children
            if target_student_parent_phone and user_phone:
                # target_student_parent_phone may be a string or an iterable
                phones = []
                if isinstance(target_student_parent_phone, (list, tuple, set)):
                    phones = [p for p in target_student_parent_phone if p]
                elif isinstance(target_student_parent_phone, str):
                    phones = [target_student_parent_phone]

                if user_phone not in phones:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access your own children"
                    )
    
    @classmethod
    def check_user_management_access(
        self,
        user_role: UserRole,
        action: Action,
        target_user_id: Optional[UUID] = None,
        current_user_id: Optional[UUID] = None,
        target_user_role: Optional[UserRole] = None
    ) -> None:
        """Check access to user management with additional context validation."""
        self.check_permission(user_role, EntityType.USER, action)
        
        # Additional checks based on role hierarchy
        if user_role == UserRole.BRANCH_ADMIN:
            # Branch Admins cannot delete users
            if action == Action.DELETE:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Branch Admins cannot delete users"
                )
            
            # Branch Admins can create Teachers and other Branch Admins
            if action == Action.CREATE and target_user_role not in [UserRole.TEACHER, UserRole.BRANCH_ADMIN]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Branch Admins can only create Teachers and Branch Admins"
                )
        
        elif user_role in [UserRole.TEACHER, UserRole.PARENT]:
            # Teachers and parents can only read their own user info
            if target_user_id and current_user_id:
                if target_user_id != current_user_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You can only access your own user information"
                    )


def get_filtered_entity_params(
    user_role: UserRole,
    user_branch_id: Optional[UUID],
    user_phone: Optional[str],
    entity_type: EntityType
) -> Dict[str, Any]:
    """Get filtered parameters for entity queries based on user role."""
    filters = {}
    
    if entity_type == EntityType.BRANCH:
        if user_role in [UserRole.TEACHER, UserRole.PARENT]:
            filters["branch_id"] = user_branch_id
    
    elif entity_type == EntityType.STUDENT:
        if user_role == UserRole.TEACHER:
            filters["branch_id"] = user_branch_id
        elif user_role == UserRole.PARENT:
            filters["parent_phone"] = user_phone

    elif entity_type == EntityType.SCHOOL_CLASS:
        # Branch-scoped roles should only see classes in their branch
        if user_role == UserRole.TEACHER:
            filters["branch_id"] = user_branch_id
        elif user_role == UserRole.PARENT:
            # Parents see classes for their child's branch
            filters["branch_id"] = user_branch_id
        elif user_role == UserRole.BRANCH_ADMIN:
            # BRANCH_ADMIN will be further filtered by assigned branches in validation helpers
            filters["branch_id"] = user_branch_id
    
    return filters


def require_global_admin(current_user: Dict[str, Any]) -> None:
    """Decorator helper to require global admin role."""
    user_role = UserRole(current_user.get("role"))
    if user_role != UserRole.GLOBAL_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This operation requires global admin privileges"
        )


def require_owner_or_admin(current_user: Dict[str, Any]) -> None:
    """Decorator helper to require owner or branch admin role."""
    user_role = UserRole(current_user.get("role"))
    if user_role not in [UserRole.OWNER, UserRole.BRANCH_ADMIN]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This operation requires owner or admin privileges"
        )


def require_owner(current_user: Dict[str, Any]) -> None:
    """Decorator helper to require owner role."""
    user_role = UserRole(current_user.get("role"))
    if user_role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This operation requires owner privileges"
        )
