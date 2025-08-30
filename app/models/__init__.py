"""Database models package."""

# Import all models to ensure they're registered with SQLModel
from .base import BaseTable
from .school import School
from .branch import Branch
from .user import User, UserRole
from .student import Student
from .media import Media, MediaFolder, MediaType
from .audit import AuditLog

__all__ = [
    "BaseTable",
    "School",
    "Branch", 
    "User",
    "UserRole",
    "Student",
    "Media",
    "MediaFolder",
    "MediaType",
    "AuditLog",
]
