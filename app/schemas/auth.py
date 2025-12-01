"""Pydantic schemas for authentication API."""

from typing import Optional
from fastapi import Request
from pydantic import BaseModel, Field, validator
import re

from app.models.user import UserRole


class LoginRequest(BaseModel):
    """Login request with phone number."""
    phone: str = Field(..., min_length=10, max_length=20)
    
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


class LoginResponse(BaseModel):
    """Login response with OTP sent confirmation."""
    message: str
    phone: str
    expires_in_minutes: int


class VerifyOTPRequest(BaseModel):
    """OTP verification request."""
    phone: str = Field(..., min_length=10, max_length=20)
    otp: str = Field(..., min_length=4, max_length=8)
    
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


class TokenResponse(BaseModel):
    """Token response after successful authentication."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str


class UserInfo(BaseModel):
    """User information for token payload."""
    user_id: str
    phone: str
    name: str
    role: UserRole
    branch_id: Optional[str] = None
    is_active: bool


class CurrentUser(BaseModel):
    """Current authenticated user information."""
    user_id: str
    phone: str
    name: str
    role: UserRole
    branch_id: Optional[str] = None
    is_active: bool
    
    class Config:
        from_attributes = True


class EmailLoginRequest(BaseModel):
    """Request schema for starting email OTP login."""
    email: str


class EmailOTPVerifyRequest(BaseModel):
    """Request schema for verifying email OTP."""
    email: str
    otp: str
    session: str