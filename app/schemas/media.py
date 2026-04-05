"""Pydantic schemas for media and media folder operations."""

from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field, validator

from app.models.media import MediaType, MediaStatus


class MediaFolderBase(BaseModel):
    """Base schema for media folder data."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)


class MediaFolderCreate(MediaFolderBase):
    """Schema for creating a new media folder."""
    branch_id: UUID


class MediaFolderUpdate(BaseModel):
    """Schema for updating a media folder."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)


class MediaFolderResponse(MediaFolderBase):
    """Schema for media folder response data."""
    id: UUID
    branch_id: UUID
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    media_count: Optional[int] = None

    class Config:
        from_attributes = True


class MediaBase(BaseModel):
    """Base schema for media data."""
    original_filename: str = Field(..., min_length=1, max_length=255)
    media_type: MediaType


class MediaCreate(BaseModel):
    """Schema for creating media (used internally after upload)."""
    filename: str
    original_filename: str
    url: str
    media_type: MediaType
    file_size: Optional[int] = None
    mime_type: Optional[str] = None
    folder_id: UUID
    branch_id: Optional[UUID] = None  # Denormalized from folder; set on upload
    student_id: Optional[UUID] = None
    uploaded_by: UUID
    status: MediaStatus = MediaStatus.PENDING


class MediaUpdate(BaseModel):
    """Schema for updating media metadata."""
    student_id: Optional[UUID] = None
    folder_id: Optional[UUID] = None


class MediaResponse(BaseModel):
    """Schema for media response data."""
    id: UUID
    filename: str
    original_filename: str
    url: str
    presigned_url: Optional[str] = None  # Pre-signed S3 URL for direct access
    media_type: MediaType
    file_size: Optional[int]
    mime_type: Optional[str]
    folder_id: UUID
    branch_id: Optional[UUID] = None  # Branch ID for convenience
    student_id: Optional[UUID]
    uploaded_by: UUID
    
    # AI Analysis & Status
    status: MediaStatus
    is_blurred: bool
    crying_detected: bool
    ai_metadata: Optional[dict] = None  # Full AI analysis metadata
    
    expires_at: datetime
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MediaUploadResponse(BaseModel):
    """Schema for media upload response."""
    media: List[MediaResponse]
    uploaded_count: int
    failed_count: int
    failed_files: List[str] = []


class MediaFolderListResponse(BaseModel):
    """Schema for paginated media folder list response."""
    folders: List[MediaFolderResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class MediaListResponse(BaseModel):
    """Schema for paginated media list response."""
    media: List[MediaResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class MediaListParams(BaseModel):
    """Schema for media list query parameters."""
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
    search: Optional[str] = Field(None, max_length=255)
    media_type: Optional[MediaType] = None
    folder_id: Optional[UUID] = None
    student_id: Optional[UUID] = None
    status: Optional[MediaStatus] = None


class MediaFolderListParams(BaseModel):
    """Schema for media folder list query parameters."""
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
    search: Optional[str] = Field(None, max_length=255)
    branch_id: Optional[UUID] = None


class MediaDownloadResponse(BaseModel):
    """Schema for media download URL response."""
    download_url: str
    expires_at: datetime
    filename: str


# ---------------------------------------------------------------------------
# Bulk action schemas (Issue 15 fix — moved from app/api/media.py)
# ---------------------------------------------------------------------------

class BulkMediaRequest(BaseModel):
    """Request body for bulk media actions."""
    media_ids: List[UUID]


class BulkActionResponse(BaseModel):
    """Response for bulk approve/reject/publish operations."""
    success_count: int
    failed_ids: List[UUID]


# ---------------------------------------------------------------------------
# Admin maintenance job schemas (Issue 15 fix — moved from app/api/media.py)
# ---------------------------------------------------------------------------

class RetryPendingResponse(BaseModel):
    success_count: int
    failed_count: int
    processed_ids: List[str]
    total_processed: int


class CleanupExpiredResponse(BaseModel):
    success_count: int
    failed_count: int
    deleted_ids: List[str]
    errors: List[dict]
    total_processed: int
