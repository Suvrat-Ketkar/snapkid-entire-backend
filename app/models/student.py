"""Student model for database operations."""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID
from datetime import datetime
from sqlmodel import Field, SQLModel, Column, Relationship
from sqlalchemy import DateTime

from .base import BaseTable


class Student(BaseTable, table=True):
    """Student model representing preschool children."""
    
    __tablename__ = "student"
    
    name: str = Field(max_length=255, index=True)
    date_of_birth: datetime = Field(
        sa_column=Column(DateTime(timezone=True), index=True)
    )

    # New parent/guardian fields
    gender: Optional[str] = Field(None, max_length=20, index=True)
    father_name: Optional[str] = Field(None, max_length=255)
    father_phone: Optional[str] = Field(None, max_length=20, index=True)
    mother_name: Optional[str] = Field(None, max_length=255)
    mother_phone: Optional[str] = Field(None, max_length=20, index=True)
    medical_notes: Optional[str] = Field(None, max_length=1000)
    
    # Foreign Keys
    branch_id: UUID = Field(foreign_key="branch.id", index=True)
    school_id: Optional[UUID] = Field(None, foreign_key="school.id", index=True)
    school_class_id: Optional[UUID] = Field(None, foreign_key="school_class.id", index=True)
    # ----------------------
    # Soft Delete Flag ✅
    # ----------------------
    archived: bool = Field(default=False, index=True)
    # Relationships
    branch: Optional["Branch"] = Relationship(back_populates="students")  # type: ignore
    school_class: Optional["SchoolClass"] = Relationship(back_populates="students")  # type: ignore
    media: List["Media"] = Relationship(back_populates="student")  # type: ignore
