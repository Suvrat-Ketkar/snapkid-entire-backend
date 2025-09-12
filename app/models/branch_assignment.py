"""Branch assignment model for BRANCH_ADMIN users."""

from uuid import UUID
from sqlmodel import SQLModel, Field, Relationship
from .base import BaseTable


class BranchAssignment(BaseTable, table=True):
    """Model to track which branches are assigned to BRANCH_ADMIN users."""
    
    __tablename__ = "branch_assignment"
    
    # Foreign Keys
    user_id: UUID = Field(foreign_key="user.id", index=True, description="BRANCH_ADMIN user ID")
    branch_id: UUID = Field(foreign_key="branch.id", index=True, description="Assigned branch ID")
    
    # Relationships
    user: "User" = Relationship(back_populates="branch_assignments")  # type: ignore
    branch: "Branch" = Relationship(back_populates="branch_assignments")  # type: ignore
    
    class Config:
        # Ensure a user can only have one assignment per branch
        unique_together = ["user_id", "branch_id"]
