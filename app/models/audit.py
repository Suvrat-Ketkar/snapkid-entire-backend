"""Audit log model for tracking user actions."""

from datetime import datetime
from typing import Dict, Optional
from uuid import UUID

from sqlalchemy import Column, JSON
from sqlmodel import SQLModel, Field, Relationship

from .base import BaseTable


class AuditLog(BaseTable, table=True):
    """Audit log model for tracking user actions."""
    
    __tablename__ = "auditlog"
    
    action: str = Field(max_length=100, index=True)
    entity: str = Field(max_length=100, index=True)  # e.g., "user", "student", "media"
    entity_id: Optional[UUID] = Field(None, index=True)
    
    # Store additional context as JSON
    extra_data: Optional[Dict] = Field(None, sa_column=Column(JSON))
    
    # IP and User Agent for security tracking
    ip_address: Optional[str] = Field(None, max_length=45)  # IPv6 compatible
    user_agent: Optional[str] = Field(None, max_length=500)
    
    # Foreign Keys
    user_id: UUID = Field(foreign_key="user.id", index=True)
    
    # Relationships
    user: Optional["User"] = Relationship(back_populates="audit_logs")  # type: ignore
