"""School class model representing a classroom or grade-level grouping."""

from typing import Optional, List
from uuid import UUID

from sqlmodel import SQLModel, Field, Relationship

from .base import BaseTable


class SchoolClass(BaseTable, table=True):
    """Model representing a school class (e.g., Nursery A, Grade 1 - Section B).

    Added fields:
    - standard: grade or standard (e.g., 'Nursery', '1', 'KG')
    - division: section/division of the class (e.g., 'A', 'B')
    - academic_year: academic year string (e.g., '2025-2026')
    """

    __tablename__ = "school_class"

    name: str = Field(max_length=255, index=True)
    archived: bool = Field(default=False, index=True)

    # New fields
    standard: Optional[str] = Field(None, max_length=255, index=True)
    division: Optional[str] = Field(None, max_length=50, index=True)
    academic_year: Optional[str] = Field(None, max_length=50, index=True)

    # Foreign Keys
    school_id: UUID = Field(foreign_key="school.id", index=True)
    branch_id: Optional[UUID] = Field(None, foreign_key="branch.id", index=True)

    # Relationships
    school: Optional["School"] = Relationship(back_populates="classes")  # type: ignore
    branch: Optional["Branch"] = Relationship(back_populates="classes")  # type: ignore
    students: List["Student"] = Relationship(back_populates="school_class")  # type: ignore
    class_assignments: List["ClassAssignment"] = Relationship(back_populates="school_class")  # type: ignore
