"""Branch model for database operations."""

from typing import Optional, List
from uuid import UUID

from sqlmodel import SQLModel, Field, Relationship

from app.models.base import BaseTable


class Branch(BaseTable, table=True):
    """Branch model representing school branches."""
    
    __tablename__ = "branch"
    
    name: str = Field(max_length=255, index=True)
    address: str = Field(max_length=500)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    archived: bool = Field(default=False, index=True)
    
    # Foreign Keys
    school_id: UUID = Field(foreign_key="school.id", index=True)
    
    # Relationships
    school: Optional["School"] = Relationship(back_populates="branches")  # type: ignore
    students: List["Student"] = Relationship(back_populates="branch")  # type: ignore
    # Removed direct users relationship via user.branch_id; use BranchAssignment instead
    branch_assignments: List["BranchAssignment"] = Relationship(back_populates="branch")  # type: ignore
    media_folders: List["MediaFolder"] = Relationship(back_populates="branch")  # type: ignore
    classes: List["SchoolClass"] = Relationship(back_populates="branch")  # type: ignore
