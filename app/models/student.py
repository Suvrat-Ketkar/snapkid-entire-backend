"""Student model for database operations."""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID
from datetime import datetime
from sqlmodel import Field, SQLModel, Column, Relationship
from sqlalchemy import DateTime

from .base import BaseTable
from .media_student_link import MediaStudentLink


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
    
    # Relationships
    branch: Optional["Branch"] = Relationship(back_populates="students")  # type: ignore
    school_class: Optional["SchoolClass"] = Relationship(back_populates="students")  # type: ignore
    media: List["Media"] = Relationship(back_populates="student")  # type: ignore
    faces: List["StudentFace"] = Relationship(back_populates="student")  # type: ignore
    
    # Many-to-Many Relationship
    tagged_in_media: List["Media"] = Relationship(back_populates="students", link_model=MediaStudentLink)


class StudentFace(SQLModel, table=True):
    """Mapping between AWS Rekognition FaceId entries and students."""

    __tablename__ = "student_faces"

    # AWS Rekognition FaceId
    face_id: str = Field(primary_key=True, index=True, max_length=255)

    # Foreign Keys
    student_id: UUID = Field(foreign_key="student.id", index=True)

    # S3 object key for the source face image
    s3_image_key: str = Field(max_length=1000)
    s3_image_url: Optional[str] = Field(default=None, max_length=1000)

    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    is_active: bool = Field(default=True, index=True)

    # Relationships
    student: Optional["Student"] = Relationship(back_populates="faces")  # type: ignore
