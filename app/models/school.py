"""School model for database operations."""

from typing import List, Optional
from uuid import UUID

from sqlmodel import SQLModel, Field, Relationship

from .base import BaseTable


class School(BaseTable, table=True):
    """School model representing educational institutions."""
    
    __tablename__ = "school"
    
    name: str = Field(max_length=255, index=True)
    address: str = Field(max_length=500)
    phone: str = Field(max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    gst_no: Optional[str] = Field(None, max_length=50)
    owner_email: str = Field(max_length=255, description="Email for auto-generated owner account")
    is_active: bool = Field(default=True)
    
    # Relationships
    branches: List["Branch"] = Relationship(back_populates="school")  # type: ignore
    users: List["User"] = Relationship(back_populates="school")  # type: ignore
    classes: List["SchoolClass"] = Relationship(back_populates="school")  # type: ignore
