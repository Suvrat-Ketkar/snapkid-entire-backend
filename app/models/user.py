"""User related models."""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from uuid import UUID

from sqlalchemy import Column, Enum as SQLEnum
from sqlmodel import SQLModel, Field, Relationship

from .base import BaseTable


class UserRole(str, Enum):
    """User role enumeration."""
    GLOBAL_ADMIN = "global_admin"
    OWNER = "owner"
    BRANCH_ADMIN = "branch_admin"
    TEACHER = "teacher"
    PARENT = "parent"


class User(BaseTable, table=True):
    """User model for authentication and authorization."""
    
    __tablename__ = "user"
    
    name: str = Field(max_length=255, index=True)
    phone: str = Field(max_length=20, unique=True, index=True)
    email: Optional[str] = Field(None, max_length=255)
    role: UserRole = Field(
        sa_column=Column(
            SQLEnum(UserRole, values_callable=lambda obj: [e.value for e in obj]), 
            index=True
        )
    )
    is_active: bool = Field(default=True)
    
    # Authentication
    otp_secret: Optional[str] = Field(None, max_length=100)  # Increased for bcrypt hashes
    last_login: Optional[datetime] = Field(None)
    
    # Foreign Keys with proper constraints based on role  
    # For Global Admin, school_id will be NULL, for others it will reference actual schools
    school_id: Optional[UUID] = Field(None, foreign_key="school.id", index=True, description="NULL for Global Admin, specific school ID for others")
    branch_id: Optional[UUID] = Field(None, foreign_key="branch.id", index=True, description="NULL for school-level roles, specific branch ID for branch-level roles")
    
    # Relationships
    school: Optional["School"] = Relationship(back_populates="users")  # type: ignore
    branch: Optional["Branch"] = Relationship(back_populates="users")  # type: ignore
    branch_assignments: List["BranchAssignment"] = Relationship(back_populates="user")  # type: ignore
    audit_logs: List["AuditLog"] = Relationship(back_populates="user")  # type: ignore
    uploaded_media: List["Media"] = Relationship(back_populates="uploaded_by_user")  # type: ignore
    created_folders: List["MediaFolder"] = Relationship(back_populates="created_by_user")  # type: ignore
