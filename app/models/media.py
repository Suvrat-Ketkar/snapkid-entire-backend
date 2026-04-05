"""Media related models."""

from datetime import datetime, timedelta
from enum import Enum
from typing import List, Optional
from uuid import UUID

from sqlmodel import SQLModel, Field, Relationship
from sqlalchemy import JSON, Column

from .base import BaseTable
from ..core.settings import settings
from .media_student_link import MediaStudentLink


class MediaType(str, Enum):
    """Media type enumeration."""
    PHOTO = "photo"
    VIDEO = "video"


class MediaStatus(str, Enum):
    """Media status enumeration representing the lifecycle of media items."""
    # Initial state - AI is processing
    PENDING = "pending"
    
    # AI Processing Results
    AI_APPROVED = "ai_approved"       # AI found no issues
    AI_REJECTED = "ai_rejected"       # AI auto-rejected (e.g., too blurry)
    REVIEW_REQUIRED = "review_required"  # AI flagged for human review
    
    # Admin Review Results
    ADMIN_APPROVED = "admin_approved"   # Admin explicitly approved
    ADMIN_REJECTED = "admin_rejected"   # Admin explicitly rejected
    
    # Final Published State
    PUBLISHED_TO_PARENTS = "published_to_parents"  # Visible to parents


class MediaFolder(BaseTable, table=True):
    """Media folder model for organizing media files."""
    
    __tablename__ = "mediafolder"
    
    name: str = Field(max_length=255, index=True)
    description: Optional[str] = Field(None, max_length=1000)
    
    # Foreign Keys
    branch_id: UUID = Field(foreign_key="branch.id", index=True)
    created_by: UUID = Field(foreign_key="user.id", index=True)
    
    # Relationships
    branch: Optional["Branch"] = Relationship(back_populates="media_folders")  # type: ignore
    created_by_user: Optional["User"] = Relationship(back_populates="created_folders")  # type: ignore
    media: List["Media"] = Relationship(back_populates="folder")  # type: ignore


class Media(BaseTable, table=True):
    """Media model for photos and videos."""
    
    __tablename__ = "media"
    
    filename: str = Field(max_length=255)
    original_filename: str = Field(max_length=255)
    url: str = Field(max_length=1000)  # S3 URL or local path
    media_type: MediaType = Field(index=True)
    file_size: Optional[int] = Field(None)  # in bytes
    mime_type: Optional[str] = Field(None, max_length=100)
    
    # AI Analysis & Status
    status: MediaStatus = Field(default=MediaStatus.PENDING, index=True)
    is_blurred: bool = Field(default=False)
    blur_score: Optional[float] = Field(None)
    crying_detected: bool = Field(default=False)
    faces_detected: int = Field(default=0)
    ai_metadata: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    
    # Expiry (30-day retention policy)
    expires_at: datetime = Field(
        default_factory=lambda: datetime.utcnow() + timedelta(days=30),
        index=True
    )
    
    # Foreign Keys
    folder_id: UUID = Field(foreign_key="mediafolder.id", index=True)
    # Denormalized branch_id — mirrors folder.branch_id for O(1) S3-key and URL
    # construction without a folder join (Issue 6 fix).
    branch_id: Optional[UUID] = Field(None, foreign_key="branch.id", index=True)
    student_id: Optional[UUID] = Field(None, foreign_key="student.id", index=True)
    uploaded_by: UUID = Field(foreign_key="user.id", index=True)
    
    # Relationships
    folder: Optional[MediaFolder] = Relationship(back_populates="media")  # type: ignore
    student: Optional["Student"] = Relationship(back_populates="media")  # type: ignore
    uploaded_by_user: Optional["User"] = Relationship(back_populates="uploaded_media")  # type: ignore
    
    # Many-to-Many Relationship
    students: List["Student"] = Relationship(back_populates="tagged_in_media", link_model=MediaStudentLink)
