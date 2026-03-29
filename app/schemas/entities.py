"""Pydantic schemas for core entity CRUD operations."""

from datetime import datetime,timezone
from typing import Optional, List
from uuid import UUID
import re

from pydantic import BaseModel, Field, validator

from app.models.user import UserRole


class SchoolBase(BaseModel):
    """Base schema for school data."""
    name: str = Field(..., min_length=2, max_length=255)
    address: str = Field(..., min_length=5, max_length=500)
    phone: str = Field(..., min_length=10, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    gst_no: Optional[str] = Field(None, max_length=50)


class SchoolCreate(SchoolBase):
    """Schema for creating a new school."""
    owner_email: str = Field(..., max_length=255, description="Email for auto-generated owner account")


class SchoolUpdate(BaseModel):
    """Schema for updating a school."""
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    address: Optional[str] = Field(None, min_length=5, max_length=500)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    gst_no: Optional[str] = Field(None, max_length=50)
    owner_email: Optional[str] = Field(None, max_length=255)


class SchoolResponse(SchoolBase):
    """Schema for school response data."""
    id: UUID
    owner_email: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    branch_count: Optional[int] = None

    class Config:
        from_attributes = True


class BranchBase(BaseModel):
    """Base schema for branch data."""
    name: str = Field(..., min_length=2, max_length=255)
    address: str = Field(..., min_length=5, max_length=500)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    email: Optional[str] = Field(None, max_length=255)


class BranchCreate(BranchBase):
    """Schema for creating a new branch."""
    school_id: Optional[UUID] = None


class BranchUpdate(BaseModel):
    """Schema for updating a branch."""
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    address: Optional[str] = Field(None, min_length=5, max_length=500)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    email: Optional[str] = Field(None, max_length=255)


class BranchResponse(BranchBase):
    """Schema for branch response data."""
    id: UUID
    school_id: UUID
    archived: bool
    created_at: datetime
    updated_at: datetime
    student_count: Optional[int] = None

    class Config:
        from_attributes = True


class StudentBase(BaseModel):
    """Base schema for student data."""
    name: str = Field(..., min_length=2, max_length=255)
    date_of_birth: datetime
    gender: Optional[str] = Field(None, max_length=20)
    father_name: Optional[str] = Field(None, max_length=255)
    father_phone: Optional[str] = Field(None, min_length=10, max_length=20)
    mother_name: Optional[str] = Field(None, max_length=255)
    mother_phone: Optional[str] = Field(None, min_length=10, max_length=20)
    medical_notes: Optional[str] = Field(None, max_length=1000)


class StudentCreate(StudentBase):
    """Schema for creating a new student."""
    branch_id: Optional[UUID] = Field(
        None,
        description="Branch ID for the student. Will be auto-filled for TEACHER role."
    )
    school_id: Optional[UUID] = Field(
        None,
        description="Optional school ID. If not provided, will use the current user's school."
    )
    school_class_id: Optional[UUID] = Field(
        None, 
        description="Optional class ID to assign the student to. Teachers must have access to this class."
    )

    @validator('date_of_birth')
    def validate_date_of_birth(cls, v):
        """Validate that date of birth is not in the future."""
        if v and v > datetime.now(timezone.utc):
            raise ValueError('Date of birth cannot be in the future')
        return v


class StudentUpdate(BaseModel):
    """Schema for updating a student."""
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    date_of_birth: Optional[datetime] = None
    gender: Optional[str] = Field(None, max_length=20)
    father_name: Optional[str] = Field(None, max_length=255)
    father_phone: Optional[str] = Field(None, min_length=10, max_length=20)
    mother_name: Optional[str] = Field(None, max_length=255)
    mother_phone: Optional[str] = Field(None, min_length=10, max_length=20)
    medical_notes: Optional[str] = Field(None, max_length=1000)
    school_class_id: Optional[UUID] = Field(
        None,
        description="Optional class ID to assign the student to."
    )

    @validator('date_of_birth')
    def validate_date_of_birth(cls, v):
        """Validate that date of birth is not in the future."""
        if v and v > datetime.now(timezone.utc):
            raise ValueError('Date of birth cannot be in the future')
        return v


class StudentResponse(StudentBase):
    """Schema for student response data."""
    id: UUID
    branch_id: UUID
    school_id: Optional[UUID]
    school_class_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class StudentFaceResponse(BaseModel):
    """Schema for student face response data."""
    face_id: str
    student_id: UUID
    s3_image_key: str
    s3_image_url: Optional[str] = None
    created_at: datetime
    is_active: bool

    class Config:
        from_attributes = True


class UserCreateRequest(BaseModel):
    """Schema for creating a new user."""
    name: str = Field(..., min_length=2, max_length=255)
    phone: str = Field(..., min_length=10, max_length=20)
    role: UserRole
    school_id: Optional[UUID] = None
    branch_id: Optional[UUID] = None
    email: Optional[str] = Field(None, max_length=255)
    is_active: bool = True
    class_ids: Optional[List[UUID]] = Field(None, description="Class IDs to assign (for TEACHER role only)")

    @validator('phone')
    def validate_phone(cls, v):
        """Validate phone number format."""
        # Remove any spaces, dashes, or other non-digit characters
        phone = re.sub(r'\D', '', v)
        
        # Check if it's exactly 10 digits
        if len(phone) != 10:
            raise ValueError("Phone number must be exactly 10 digits")
        
        # Check if it contains only digits
        if not phone.isdigit():
            raise ValueError("Phone number must contain only digits")
        
        return phone

    @validator('branch_id')
    def validate_branch_for_role(cls, v, values):
        """Validate that branch_id is provided for branch-level roles."""
        role = values.get('role')
        if role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and not v:
            raise ValueError(f'{role.value} users must be assigned to a branch')
        return v
    
    @validator('school_id')
    def validate_school_for_role(cls, v, values):
        """Allow school_id to be optional - will be populated from JWT in endpoint logic."""
        return v


class UserUpdateRequest(BaseModel):
    """Schema for updating a user."""
    name: Optional[str] = Field(None, min_length=2, max_length=255)
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = None
    school_id: Optional[UUID] = None

    @validator('phone')
    def validate_phone(cls, v):
        """Validate phone number format."""
        if v is None:
            return v
        
        # Remove any spaces, dashes, or other non-digit characters
        phone = re.sub(r'\D', '', v)
        
        # Check if it's exactly 10 digits
        if len(phone) != 10:
            raise ValueError("Phone number must be exactly 10 digits")
        
        # Check if it contains only digits
        if not phone.isdigit():
            raise ValueError("Phone number must contain only digits")
        
        return phone


class UserRoleUpdateRequest(BaseModel):
    """Schema for updating a user's role."""
    role: UserRole
    school_id: Optional[UUID] = None
    branch_id: Optional[UUID] = None

    @validator('branch_id')
    def validate_branch_for_role(cls, v, values):
        """Validate that branch_id is provided for branch-level roles."""
        role = values.get('role')
        if role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT] and not v:
            raise ValueError(f'{role.value} users must be assigned to a branch')
        return v
    
    @validator('school_id')
    def validate_school_for_role(cls, v, values):
        """Validate that school_id is provided for non-global admin roles."""
        role = values.get('role')
        if role != UserRole.GLOBAL_ADMIN and not v:
            raise ValueError(f'{role.value} users must be assigned to a school')
        return v


class UserResponse(BaseModel):
    """Schema for user response data."""
    id: UUID
    name: str
    phone: str
    role: UserRole
    email: Optional[str]
    is_active: bool
    school_id: Optional[UUID]
    # Single branch assignment id (if any). Use None for school/global users.
    assigned_branch_id: Optional[UUID] = None
    # List of assigned class IDs (for TEACHER role)
    assigned_class_ids: List[UUID] = Field(default_factory=list)
    last_login: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class UserListResponse(BaseModel):
    """Schema for paginated user list response."""
    users: List[UserResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class EntityListParams(BaseModel):
    """Base schema for entity list query parameters."""
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
    search: Optional[str] = Field(None, max_length=255)


class SchoolListResponse(BaseModel):
    """Schema for paginated school list response."""
    schools: List[SchoolResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class BranchListResponse(BaseModel):
    """Schema for paginated branch list response."""
    branches: List[BranchResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class StudentListResponse(BaseModel):
    """Schema for paginated student list response."""
    students: List[StudentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class SchoolClassBase(BaseModel):
    """Base schema for school class data."""
    name: str = Field(..., min_length=1, max_length=255)
    archived: Optional[bool] = False
    standard: Optional[str] = Field(None, min_length=1, max_length=255)
    division: Optional[str] = Field(None, min_length=1, max_length=50)
    academic_year: Optional[str] = Field(None, min_length=4, max_length=50)


class SchoolClassCreate(SchoolClassBase):
    """Schema for creating a new class."""
    school_id: Optional[UUID] = None
    branch_id: Optional[UUID] = None


class SchoolClassUpdate(BaseModel):
    """Schema for updating a class."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    archived: Optional[bool] = None
    standard: Optional[str] = Field(None, min_length=1, max_length=255)
    division: Optional[str] = Field(None, min_length=1, max_length=50)
    academic_year: Optional[str] = Field(None, min_length=4, max_length=50)


class SchoolClassResponse(SchoolClassBase):
    """Schema for class response data."""
    id: UUID
    school_id: UUID
    branch_id: Optional[UUID]
    standard: Optional[str]
    division: Optional[str]
    academic_year: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SchoolClassListResponse(BaseModel):
    """Schema for paginated class list response."""
    classes: List[SchoolClassResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class DashboardStatsResponse(BaseModel):
    """Schema for school dashboard statistics."""
    photos_this_month: int
    total_active_students: int
    total_active_staff: int
