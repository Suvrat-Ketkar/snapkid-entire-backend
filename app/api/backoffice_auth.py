"""Backoffice authentication API endpoints - Global Admin Only."""

from datetime import datetime
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.auth import AuthService
from app.core.dependencies import get_current_user
from app.core.validation_helpers import ValidationHelper
from app.services.user_service import UserService
from app.models.user import UserRole
from app.schemas.backoffice_auth import (
    BackofficeLoginRequest,
    BackofficeLoginResponse,
    BackofficeVerifyOTPRequest,
    BackofficeTokenResponse,
    BackofficeRefreshTokenRequest,
    BackofficeCurrentUser,
    BackofficeUserInfo
)
from app.core.settings import settings

# Create router with backoffice prefix
router = APIRouter(prefix="/backoffice/auth", tags=["backoffice-authentication"])


@router.post("/login", response_model=BackofficeLoginResponse)
async def backoffice_login(
    login_data: BackofficeLoginRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    Initiate backoffice login process - GLOBAL ADMIN ONLY.
    
    This endpoint is specifically for the backoffice frontend and only allows
    global admin users to authenticate. School-specific users should use
    the regular /auth/login endpoint.
    
    - **phone**: Global admin phone number (will be cleaned of non-digits)
    """
    user_service = UserService(session)
    
    # Check if user exists
    user = await user_service.get_user_by_phone(login_data.phone)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found. Only global administrators can access the backoffice."
        )
    
    # CRITICAL: Check if user is GLOBAL ADMIN
    if user.role != UserRole.GLOBAL_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Only global administrators can access the backoffice."
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Please contact the system administrator."
        )
    
    # Generate and save OTP
    otp = AuthService.generate_otp()
    await user_service.update_user_otp(user, otp)
    
    # TODO: Send OTP via SMS service (for now, we'll log it for development)
    print(f"🔐 BACKOFFICE OTP for {login_data.phone}: {otp}")  # Development only!
    print(f"👤 User: {user.name} (Global Admin)")
    
    return BackofficeLoginResponse(
        message=f"OTP sent to {login_data.phone} for backoffice access",
        phone=login_data.phone,
        expires_in_minutes=settings.OTP_EXPIRE_MINUTES,
        platform="backoffice"
    )


@router.post("/verify", response_model=BackofficeTokenResponse)
async def backoffice_verify_otp(
    verify_data: BackofficeVerifyOTPRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    Verify OTP and return JWT tokens for backoffice access.
    
    This endpoint issues tokens specifically marked for backoffice use
    and ensures only global admin users can complete authentication.
    
    - **phone**: Global admin phone number
    - **otp**: The OTP code received
    """
    user_service = UserService(session)
    
    # Get user
    user = await user_service.get_user_by_phone(verify_data.phone)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Double-check user is GLOBAL ADMIN (security redundancy)
    if user.role != UserRole.GLOBAL_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Only global administrators can access the backoffice."
        )
    
    # Check if OTP exists
    if not user.otp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No OTP found. Please request a new one."
        )
    
    # Check OTP expiry
    if AuthService.is_otp_expired(user.updated_at):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP has expired. Please request a new one."
        )
    
    # Verify OTP
    if not await user_service.verify_user_otp(user, verify_data.otp):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OTP"
        )
    
    # Create token data with backoffice platform indicator
    token_data = {
        "sub": str(user.id),
        "phone": user.phone,
        "name": user.name,
        "role": user.role.value,
        "school_id": None,  # Global admin has no specific school
        "branch_id": None,  # Global admin has no specific branch
        "is_active": user.is_active,
        "platform": "backoffice"  # Important: distinguishes from school frontend tokens
    }
    
    # Generate tokens
    access_token = AuthService.create_access_token(token_data)
    refresh_token = AuthService.create_refresh_token({
        "sub": str(user.id),
        "platform": "backoffice"
    })
    
    # Update last login and clear OTP
    await user_service.update_last_login(user)
    await user_service.clear_user_otp(user)
    
    return BackofficeTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # Convert to seconds
        platform="backoffice",
        user_role="global_admin"
    )


@router.post("/refresh", response_model=BackofficeTokenResponse)
async def backoffice_refresh_token(
    refresh_data: BackofficeRefreshTokenRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    Refresh access token using backoffice refresh token.
    
    Only accepts refresh tokens that were issued for backoffice use
    and ensures the user is still a global admin.
    
    - **refresh_token**: Valid backoffice refresh token
    """
    # Verify refresh token
    payload = AuthService.verify_token(refresh_data.refresh_token, "refresh")
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token"
        )
    
    # Check platform (ensure it's a backoffice token)
    if payload.get("platform") != "backoffice":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token platform. This token is not for backoffice use."
        )
    
    # Get user ID from token
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )
    
    try:
        user_id = UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token"
        )
    
    # Get fresh user data
    user_service = UserService(session)
    user = await user_service.get_user_by_id(user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive"
        )
    
    # Ensure user is still GLOBAL ADMIN
    if user.role != UserRole.GLOBAL_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access denied. User is no longer a global administrator."
        )
    
    # Create new token data with fresh user info
    token_data = {
        "sub": str(user.id),
        "phone": user.phone,
        "name": user.name,
        "role": user.role.value,
        "school_id": None,
        "branch_id": None,
        "is_active": user.is_active,
        "platform": "backoffice"
    }
    
    # Generate new tokens
    new_access_token = AuthService.create_access_token(token_data)
    new_refresh_token = AuthService.create_refresh_token({
        "sub": str(user.id),
        "platform": "backoffice"
    })
    
    return BackofficeTokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        platform="backoffice",
        user_role="global_admin"
    )


@router.post("/logout")
async def backoffice_logout():
    """
    Logout from backoffice (client should discard tokens).
    
    Note: Since we're using stateless JWT tokens, logout is handled client-side
    by discarding the tokens. In production, you might want to maintain a blacklist.
    """
    return {
        "message": "Successfully logged out from backoffice",
        "platform": "backoffice"
    }


@router.get("/me", response_model=BackofficeCurrentUser)
async def get_backoffice_current_user(
    current_user: Dict[str, Any] = Depends(get_current_user)
):
    """
    Get current global admin user information for backoffice.
    
    Requires valid backoffice access token and ensures user is global admin.
    """
    # Centralized backoffice access validation
    ValidationHelper.validate_global_admin_backoffice_access(current_user)
    
    return BackofficeCurrentUser(
        user_id=current_user["sub"],
        phone=current_user["phone"],
        name=current_user["name"],
        role="global_admin",
        is_active=current_user["is_active"],
        platform="backoffice"
    )


@router.get("/dashboard-info", response_model=BackofficeUserInfo)
async def get_backoffice_dashboard_info(
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get dashboard information for backoffice global admin.
    
    Includes statistics like total schools managed, etc.
    """
    # Centralized backoffice access validation
    ValidationHelper.validate_global_admin_backoffice_access(current_user)
    
    # Get full user data
    user_service = UserService(session)
    user_id = UUID(current_user["sub"])
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Get total schools count for dashboard
    from app.services.school_service import SchoolService
    school_service = SchoolService(session)
    all_schools = await school_service.get_all_schools()
    total_schools = len(all_schools)
    
    return BackofficeUserInfo(
        user_id=str(user.id),
        phone=user.phone,
        name=user.name,
        role="global_admin",
        is_active=user.is_active,
        email=user.email,
        last_login=user.last_login.isoformat() if user.last_login else None,
        created_at=user.created_at.isoformat() if user.created_at else None,
        updated_at=user.updated_at.isoformat() if user.updated_at else None,
        total_schools_managed=total_schools
    )
