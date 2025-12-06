"""Database models package."""

# Import all models to ensure they're registered with SQLModel
from .base import BaseTable
from .school import School
from .branch import Branch
from .user import User, UserRole
from .student import Student, StudentFace
from .branch_assignment import BranchAssignment
from .school_class import SchoolClass
from .class_assignment import ClassAssignment
from .media import Media, MediaFolder, MediaType
from .audit import AuditLog

__all__ = [
    "BaseTable",
    "School",
    "Branch", 
    "User",
    "UserRole",
    "Student",
    "BranchAssignment",
    "SchoolClass",
    "ClassAssignment",
    "Media",
    "MediaFolder",
    "MediaType",
    "AuditLog",
]
