"""Pydantic schemas for backoffice authentication API - Global Admin only."""

from typing import Optional
from pydantic import BaseModel, Field, validator
import re

from app.models.user import UserRole


class BackofficeLoginRequest(BaseModel):
    """Backoffice login request - only accepts global admin phone numbers."""
    phone: str = Field(..., min_length=10, max_length=20, description="Global admin phone number")
    
    @validator("phone")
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


class BackofficeLoginResponse(BaseModel):
    """Backoffice login response with OTP sent confirmation."""
    message: str
    phone: str
    expires_in_minutes: int
    platform: str = "backoffice"  # Distinguishes from school frontend


class BackofficeVerifyOTPRequest(BaseModel):
    """Backoffice OTP verification request."""
    phone: str = Field(..., min_length=10, max_length=20, description="Global admin phone number")
    otp: str = Field(..., min_length=4, max_length=8, description="OTP code received")
    
    @validator("phone")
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
    
    @validator("otp")
    def validate_otp(cls, v):
        """Validate OTP format."""
        if not v.isdigit():
            raise ValueError("OTP must contain only digits")
        return v


class BackofficeTokenResponse(BaseModel):
    """Backoffice token response after successful authentication."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    platform: str = "backoffice"
    user_role: str = "global_admin"  # Always global_admin for backoffice


class BackofficeRefreshTokenRequest(BaseModel):
    """Backoffice refresh token request."""
    refresh_token: str = Field(..., description="Valid backoffice refresh token")


class BackofficeCurrentUser(BaseModel):
    """Current authenticated global admin user information for backoffice."""
    user_id: str
    phone: str
    name: str
    role: str = "global_admin"  # Always global_admin for backoffice
    is_active: bool
    platform: str = "backoffice"
    last_login: Optional[str] = None
    
    class Config:
        from_attributes = True


class BackofficeUserInfo(BaseModel):
    """Global admin user information for backoffice dashboard."""
    user_id: str
    phone: str
    name: str
    role: str = "global_admin"
    is_active: bool
    email: Optional[str] = None
    last_login: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    total_schools_managed: Optional[int] = None  # Count of schools in system
    
    class Config:
        from_attributes = True
