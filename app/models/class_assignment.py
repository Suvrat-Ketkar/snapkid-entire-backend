"""Class assignment model to map TEACHER users to SchoolClass entries."""

from uuid import UUID
from sqlmodel import SQLModel, Field, Relationship

from .base import BaseTable


class ClassAssignment(BaseTable, table=True):
    """Model to track which classes are assigned to TEACHER users."""

    __tablename__ = "class_assignment"

    # Foreign Keys
    user_id: UUID = Field(foreign_key="user.id", index=True, description="TEACHER user ID")
    school_class_id: UUID = Field(foreign_key="school_class.id", index=True, description="Assigned class ID")

    # Relationships
    user: "User" = Relationship(back_populates="class_assignments")  # type: ignore
    school_class: "SchoolClass" = Relationship(back_populates="class_assignments")  # type: ignore

    class Config:
        # Ensure a user can only have one assignment per class
        unique_together = ["user_id", "school_class_id"]
