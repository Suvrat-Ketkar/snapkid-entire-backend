"""Authentication API endpoints."""

from datetime import datetime
from typing import Dict, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.auth import AuthService
from app.core.dependencies import get_current_user
from app.services.user_service import UserService
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    VerifyOTPRequest,
    TokenResponse,
    RefreshTokenRequest,
    CurrentUser
)
from app.core.settings import settings
from app.models.user import UserRole

# Create router
router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=LoginResponse)
async def login(
    login_data: LoginRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    Initiate login process by sending OTP to phone number.
    
    - **phone**: User's phone number (will be cleaned of non-digits)
    """
    user_service = UserService(session)
    
    # Check if user exists
    user = await user_service.get_user_by_phone(login_data.phone)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found. Please contact your administrator."
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Please contact your administrator."
        )
    
    # Generate and save OTP
    otp = AuthService.generate_otp()
    await user_service.update_user_otp(user, otp)
    
    # TODO: Send OTP via SMS service (for now, we'll log it for development)
    print(f"OTP for {login_data.phone}: {otp}")  # Development only!
    
    return LoginResponse(
        message=f"OTP sent to {login_data.phone}",
        phone=login_data.phone,
        expires_in_minutes=settings.OTP_EXPIRE_MINUTES
    )


@router.post("/verify", response_model=TokenResponse)
async def verify_otp(
    verify_data: VerifyOTPRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    Verify OTP and return JWT tokens.
    
    - **phone**: User's phone number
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
    
    # Compute branch for teacher/parent from assignments (single-branch roles)
    branch_id_claim = None
    if user.role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT]:
        from app.services.branch_assignment_service import BranchAssignmentService
        assignment_service = BranchAssignmentService(session)
        branches = await assignment_service.get_user_assigned_branches(user.id)
        if branches:
            branch_id_claim = str(branches[0].id)

    # Create token data
    token_data = {
        "sub": str(user.id),
        "phone": user.phone,
        "name": user.name,
        "role": user.role.value,
        "school_id": str(user.school_id) if user.school_id else None,
        "branch_id": branch_id_claim,
        "is_active": user.is_active
    }
    
    # Generate tokens
    access_token = AuthService.create_access_token(token_data)
    refresh_token = AuthService.create_refresh_token({"sub": str(user.id)})
    
    # Update last login and clear OTP
    await user_service.update_last_login(user)
    await user_service.clear_user_otp(user)
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60  # Convert to seconds
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    refresh_data: RefreshTokenRequest,
    session: AsyncSession = Depends(get_session)
):
    """
    Refresh access token using refresh token.
    
    - **refresh_token**: Valid refresh token
    """
    # Verify refresh token
    payload = AuthService.verify_token(refresh_data.refresh_token, "refresh")
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token"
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
    
    # Refresh branch for teacher/parent
    branch_id_claim = None
    if user.role in [UserRole.BRANCH_ADMIN, UserRole.TEACHER, UserRole.PARENT]:
        from app.services.branch_assignment_service import BranchAssignmentService
        assignment_service = BranchAssignmentService(session)
        branches = await assignment_service.get_user_assigned_branches(user.id)
        if branches:
            branch_id_claim = str(branches[0].id)

    # Create new token data with fresh user info
    token_data = {
        "sub": str(user.id),
        "phone": user.phone,
        "name": user.name,
        "role": user.role.value,
        "school_id": str(user.school_id) if user.school_id else None,
        "branch_id": branch_id_claim,
        "is_active": user.is_active
    }
    
    # Generate new tokens
    new_access_token = AuthService.create_access_token(token_data)
    new_refresh_token = AuthService.create_refresh_token({"sub": str(user.id)})
    
    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )


@router.post("/logout")
async def logout():
    """
    Logout user (client should discard tokens).
    
    Note: Since we're using stateless JWT tokens, logout is handled client-side
    by discarding the tokens. In production, you might want to maintain a blacklist.
    """
    return {"message": "Successfully logged out"}


# @router.get("/me", response_model=CurrentUser)
# async def get_current_user_info(
#     current_user: Dict[str, Any] = Depends(get_current_user)
# ):
#     """
#     Get current user information.
    
#     Requires valid access token.
#     """
#     return CurrentUser(
#         user_id=current_user["sub"],
#         phone=current_user["phone"],
#         name=current_user["name"],
#         role=current_user["role"],
#         branch_id=current_user.get("branch_id"),
#         is_active=current_user["is_active"]
#     )
