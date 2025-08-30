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
    MEDIA = "media"
    MEDIA_FOLDER = "media_folder"


class Action(str, Enum):
    """Actions that can be performed on entities."""
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    LIST = "list"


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
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
        },
        UserRole.OWNER: {
            # Owner has full access within their school
            EntityType.SCHOOL: [Action.READ, Action.UPDATE, Action.LIST],  # Cannot create/delete schools
            EntityType.BRANCH: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.STUDENT: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.USER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
        },
        UserRole.SCHOOL_ADMIN: {
            # School Admin can manage branches and school-level operations
            EntityType.SCHOOL: [Action.READ, Action.LIST],
            EntityType.BRANCH: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.STUDENT: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.USER: [Action.CREATE, Action.READ, Action.UPDATE, Action.LIST],  # Can create Branch Admins, Teachers, Parents
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
        },
        UserRole.BRANCH_ADMIN: {
            # Branch Admin manages their specific branch
            EntityType.SCHOOL: [Action.READ],
            EntityType.BRANCH: [Action.READ, Action.UPDATE],  # Only their own branch
            EntityType.STUDENT: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.USER: [Action.CREATE, Action.READ, Action.UPDATE, Action.LIST],  # Can create Teachers, Parents in their branch
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
        },
        UserRole.TEACHER: {
            EntityType.SCHOOL: [Action.READ],
            EntityType.BRANCH: [Action.READ],  # Only their own branch
            EntityType.STUDENT: [Action.READ, Action.UPDATE, Action.LIST],  # Only in their branch
            EntityType.USER: [Action.READ],  # Only themselves
            EntityType.MEDIA: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
            EntityType.MEDIA_FOLDER: [Action.CREATE, Action.READ, Action.UPDATE, Action.DELETE, Action.LIST],
        },
        UserRole.PARENT: {
            EntityType.SCHOOL: [Action.READ],
            EntityType.BRANCH: [Action.READ],  # Only their child's branch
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
        elif user_role in [UserRole.SCHOOL_ADMIN, UserRole.BRANCH_ADMIN]:
            # School/Branch Admins can only read schools, no additional restrictions
            if action not in [Action.READ, Action.LIST]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="School and Branch Admins can only view school information"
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
                if target_student_parent_phone != user_phone:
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
        if user_role == UserRole.SCHOOL_ADMIN:
            # School Admins cannot delete users
            if action == Action.DELETE:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="School Admins cannot delete users"
                )
            
            # School Admins cannot create or modify owner accounts
            if target_user_role in [UserRole.GLOBAL_ADMIN, UserRole.OWNER] and action in [Action.CREATE, Action.UPDATE]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot create or modify Global Admin or Owner accounts"
                )
        
        elif user_role == UserRole.BRANCH_ADMIN:
            # Branch Admins cannot delete users
            if action == Action.DELETE:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Branch Admins cannot delete users"
                )
            
            # Branch Admins can only create Teachers and Parents
            if target_user_role not in [UserRole.TEACHER, UserRole.PARENT] and action == Action.CREATE:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Branch Admins can only create Teachers and Parents"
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
    """Decorator helper to require owner or any admin role."""
    user_role = UserRole(current_user.get("role"))
    if user_role not in [UserRole.OWNER, UserRole.SCHOOL_ADMIN, UserRole.BRANCH_ADMIN]:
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
