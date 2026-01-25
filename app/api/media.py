"""Media API endpoints."""

import math
from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Query
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.validation_helpers import ValidationHelper
from app.core.permissions import EntityType, Action
from app.core.storage import storage, FileValidator
from app.services.media_service import MediaFolderService, MediaService
from app.services.branch_service import BranchService
from app.services.student_service import StudentService
from app.schemas.media import (
    MediaFolderCreate, MediaFolderUpdate, MediaFolderResponse, MediaFolderListResponse,
    MediaFolderListParams, MediaResponse, MediaListResponse, MediaListParams,
    MediaUploadResponse, MediaDownloadResponse, MediaCreate, MediaUpdate
)
from app.models.media import MediaType, MediaStatus
from app.models.user import UserRole
from app.services.ai_service import AIService, run_media_processing_background
from fastapi import BackgroundTasks


# Create router
router = APIRouter(prefix="/media", tags=["media"])


# ==================== MEDIA FOLDER ENDPOINTS ====================

@router.post("/folders/", response_model=MediaFolderResponse)
async def create_media_folder(
    folder_data: MediaFolderCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new media folder.
    
    **Permissions:** Teachers and above can create folders in their branch.
    """
    # Check permissions using centralized approach
    user_context = await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA_FOLDER, Action.CREATE
    )
    
    folder_service = MediaFolderService(session)
    branch_service = BranchService(session)
    
    # Check if user has access to the branch
    branch = await branch_service.get_branch_by_id(folder_data.branch_id)
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )
    
    # Validate branch access using centralized validation
    await ValidationHelper.validate_branch_access_for_role(
        user_context, folder_data.branch_id, session
    )
    
    folder = await folder_service.create_folder(folder_data, UUID(current_user["sub"]))
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create media folder"
        )
    
    # Add media count
    media_count = await folder_service.get_folder_media_count(folder.id)
    folder_response = MediaFolderResponse.from_orm(folder)
    folder_response.media_count = media_count
    
    return folder_response


@router.get("/folders/", response_model=MediaFolderListResponse)
async def list_media_folders(
    params: MediaFolderListParams = Depends(),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List media folders with pagination and filtering.
    
    **Permissions:** Users can see folders from branches they have access to.
    """
    # Check permissions and get user context
    user_context = await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA_FOLDER, Action.LIST
    )
    
    folder_service = MediaFolderService(session)
    
    # Get accessible branch IDs using centralized validation
    branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session)
    
    # Handle empty access case
    if branch_ids is not None and len(branch_ids) == 0:
        return MediaFolderListResponse(
            folders=[],
            total=0,
            page=params.page,
            page_size=params.page_size,
            total_pages=0
        )
    
    folders, total = await folder_service.get_all_folders(params, branch_ids)
    
    # Add media counts
    for folder in folders:
        media_count = await folder_service.get_folder_media_count(folder.id)
        folder.media_count = media_count
    
    total_pages = math.ceil(total / params.page_size) if total > 0 else 0
    
    return MediaFolderListResponse(
        folders=[MediaFolderResponse.from_orm(f) for f in folders],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages
    )


@router.get("/folders/{folder_id}", response_model=MediaFolderResponse)
async def get_media_folder(
    folder_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get media folder by ID.
    
    **Permissions:** Users can access folders from branches they have access to.
    """
    folder_service = MediaFolderService(session)
    
    folder = await folder_service.get_folder_by_id(folder_id)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media folder not found"
        )
    
    # Check access permissions
    user_role = current_user.get("role")
    user_branch_id = current_user.get("branch_id")
    
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
        if user_branch_id != str(folder.branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this media folder"
            )
    
    # Add media count
    media_count = await folder_service.get_folder_media_count(folder.id)
    folder_response = MediaFolderResponse.from_orm(folder)
    folder_response.media_count = media_count
    
    return folder_response


@router.put("/folders/{folder_id}", response_model=MediaFolderResponse)
async def update_media_folder(
    folder_id: UUID,
    folder_data: MediaFolderUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update media folder.
    
    **Permissions:** Teachers and above can update folders in their branch.
    """
    folder_service = MediaFolderService(session)
    
    # Get and verify folder exists
    folder = await folder_service.get_folder_by_id(folder_id)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media folder not found"
        )
    
    # Check access permissions
    user_role = current_user.get("role")
    user_branch_id = current_user.get("branch_id")
    
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
        if user_branch_id != str(folder.branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update folders in your assigned branch"
            )
    
    updated_folder = await folder_service.update_folder(folder_id, folder_data)
    if not updated_folder:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update media folder"
        )
    
    # Add media count
    media_count = await folder_service.get_folder_media_count(updated_folder.id)
    folder_response = MediaFolderResponse.from_orm(updated_folder)
    folder_response.media_count = media_count
    
    return folder_response


@router.delete("/folders/{folder_id}")
async def delete_media_folder(
    folder_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete media folder (only if empty).
    
    **Permissions:** Branch admins and above can delete folders.
    """
    folder_service = MediaFolderService(session)
    
    # Get and verify folder exists
    folder = await folder_service.get_folder_by_id(folder_id)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media folder not found"
        )
    
    # Check access permissions
    user_role = current_user.get("role")
    user_branch_id = current_user.get("branch_id")
    
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
        if user_branch_id != str(folder.branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only delete folders in your assigned branch"
            )
    
    deleted = await folder_service.delete_folder(folder_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete folder that contains media files"
        )
    
    return {"message": "Media folder deleted successfully"}


# ==================== MEDIA UPLOAD ENDPOINTS ====================

@router.post("/upload/", response_model=MediaUploadResponse)
async def upload_media(
    files: List[UploadFile] = File(...),
    folder_id: UUID = Form(...),
    student_id: Optional[UUID] = Form(None),
    background_tasks: BackgroundTasks = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Upload media files to a folder.
    
    **Permissions:** Teachers and above can upload media to accessible folders.
    """
    if not files or len(files) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files provided"
        )
    
    folder_service = MediaFolderService(session)
    media_service = MediaService(session)
    student_service = StudentService(session)
    
    # Verify folder exists and user has access
    folder = await folder_service.get_folder_by_id(folder_id)
    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media folder not found"
        )
    
    # Check folder access permissions
    user_role = current_user.get("role")
    user_branch_id = current_user.get("branch_id")
    
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
        if user_branch_id != str(folder.branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only upload to folders in your assigned branch"
            )
    
    # Verify student exists if provided
    if student_id:
        student = await student_service.get_student_by_id(student_id)
        if not student:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student not found"
            )
        
        # Check if student belongs to the same branch as folder
        if student.branch_id != folder.branch_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Student must belong to the same branch as the folder"
            )
    
    uploaded_media = []
    failed_files = []
    
    for file in files:
        try:
            # Validate file
            is_valid, error_msg = FileValidator.validate_file(file)
            if not is_valid:
                failed_files.append(f"{file.filename}: {error_msg}")
                continue
            
            # Save file to storage
            filename, url, file_size, mime_type = await storage.save_file(
                file, f"branch_{folder.branch_id}"
            )
            
            # Determine media type
            media_type = FileValidator.get_media_type_from_mime(mime_type)
            
            # Create media record
            media_data = MediaCreate(
                filename=filename,
                original_filename=file.filename or "upload",
                url=url,
                media_type=MediaType(media_type),
                file_size=file_size,
                mime_type=mime_type,
                folder_id=folder_id,
                student_id=student_id,
                uploaded_by=UUID(current_user["sub"])
            )
            
            media = await media_service.create_media(media_data)
            if media:
                uploaded_media.append(media)
                # Trigger AI processing in background
                if background_tasks:
                   # Use the standalone wrapper that manages its own session
                   # Let's keep it simple: The user wants "Background AI Processing".
                   from app.services.ai_service import run_media_processing_background
                   background_tasks.add_task(run_media_processing_background, media.id)

            else:
                failed_files.append(f"{file.filename}: Failed to create database record")
        
        except Exception as e:
            failed_files.append(f"{file.filename}: {str(e)}")
    
    return MediaUploadResponse(
        media=[MediaResponse.from_orm(m) for m in uploaded_media],
        uploaded_count=len(uploaded_media),
        failed_count=len(failed_files),
        failed_files=failed_files
    )


# ==================== MEDIA MANAGEMENT ENDPOINTS ====================

@router.get("/", response_model=MediaListResponse)
async def list_media(
    params: MediaListParams = Depends(),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List media with pagination and filtering.
    
    **Permissions:** Users can see media from folders they have access to.
    """
    media_service = MediaService(session)
    folder_service = MediaFolderService(session)
    user_role = current_user.get("role")
    user_branch_id = current_user.get("branch_id")
    
    # Determine accessible folder IDs based on user permissions
    folder_ids = None
    if user_role in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
        # Admins can see all media (filtered by params if provided)
        pass
    else:
        # Teachers and parents can only see media from their branch folders
        if user_branch_id:
            # Get all folders in user's branch
            folder_params = MediaFolderListParams(page=1, page_size=1000, branch_id=UUID(user_branch_id))
            folders, _ = await folder_service.get_all_folders(folder_params)
            folder_ids = [f.id for f in folders]
        else:
            # User not assigned to any branch
            folder_ids = []
    
    # For parents, further filter by their children's media
    student_ids = None
    if user_role == UserRole.PARENT.value:
        # Get parent's children
        from app.services.student_service import StudentService
        student_service = StudentService(session)
        parent_phone = current_user.get("phone")
        children = await student_service.get_students_by_parent_phone(parent_phone)
        student_ids = [child.id for child in children]
    
    media_list, total = await media_service.get_all_media(params, folder_ids, student_ids)
    
    total_pages = math.ceil(total / params.page_size) if total > 0 else 0
    
    return MediaListResponse(
        media=[MediaResponse.from_orm(m) for m in media_list],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages
    )


@router.get("/{media_id}", response_model=MediaResponse)
async def get_media(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get media by ID.
    
    **Permissions:** Users can access media they have permission to view.
    """
    media_service = MediaService(session)
    
    media = await media_service.get_media_by_id(media_id)
    if not media:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media not found"
        )
    
    # Check access permissions
    user_role = current_user.get("role")
    user_branch_id = current_user.get("branch_id")
    
    # Get folder to check branch
    folder_service = MediaFolderService(session)
    folder = await folder_service.get_folder_by_id(media.folder_id)
    
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
        if user_branch_id != str(folder.branch_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this media"
            )
        
        # For parents, check if media belongs to their child
        if user_role == UserRole.PARENT.value:
            parent_phone = current_user.get("phone")
            if media.student_id:
                from app.services.student_service import StudentService
                student_service = StudentService(session)
                student = await student_service.get_student_by_id(media.student_id)
                if not student or student.parent_phone != parent_phone:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied to this media"
                    )
    
    return MediaResponse.from_orm(media)


@router.get("/{media_id}/download", response_model=MediaDownloadResponse)
async def get_media_download_url(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get secure download URL for media.
    
    **Permissions:** Users can download media they have permission to view.
    """
    # First verify access using the get_media endpoint logic
    media_response = await get_media(media_id, current_user, session)
    
    # Get the actual media object
    media_service = MediaService(session)
    media = await media_service.get_media_by_id(media_id)
    
    # Generate download URL
    folder_service = MediaFolderService(session)
    folder = await folder_service.get_folder_by_id(media.folder_id)
    
    download_url = await storage.get_download_url(
        media.filename, 
        f"branch_{folder.branch_id}",
        expires_in_seconds=3600  # 1 hour
    )
    
    return MediaDownloadResponse(
        download_url=download_url,
        expires_at=media.expires_at,
        filename=media.original_filename
    )


@router.put("/{media_id}", response_model=MediaResponse)
async def update_media(
    media_id: UUID,
    media_data: MediaUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update media metadata.
    
    **Permissions:** Teachers and above can update media in their accessible folders.
    """
    media_service = MediaService(session)
    
    # Verify media exists and get current media
    media = await media_service.get_media_by_id(media_id)
    if not media:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media not found"
        )
    
    # Check access permissions (reuse get_media logic)
    await get_media(media_id, current_user, session)
    
    # Validate new folder_id if provided
    if media_data.folder_id:
        folder_service = MediaFolderService(session)
        new_folder = await folder_service.get_folder_by_id(media_data.folder_id)
        if not new_folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="New folder not found"
            )
        
        # Check access to new folder
        user_role = current_user.get("role")
        user_branch_id = current_user.get("branch_id")
        
        if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
            if user_branch_id != str(new_folder.branch_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only move media to folders in your assigned branch"
                )
    
    # Validate new student_id if provided
    if media_data.student_id:
        from app.services.student_service import StudentService
        student_service = StudentService(session)
        student = await student_service.get_student_by_id(media_data.student_id)
        if not student:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Student not found"
            )
    
    updated_media = await media_service.update_media(media_id, media_data)
    if not updated_media:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update media"
        )
    
    return MediaResponse.from_orm(updated_media)


@router.delete("/{media_id}")
async def delete_media(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete media file.
    
    **Permissions:** Teachers and above can delete media from their accessible folders.
    """
    media_service = MediaService(session)
    
    # Verify access first
    await get_media(media_id, current_user, session)
    
    # Delete from database (returns the media object for cleanup)
    deleted_media = await media_service.delete_media(media_id)
    if not deleted_media:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media not found"
        )
    
    # Delete from storage
    try:
        folder_service = MediaFolderService(session)
        folder = await folder_service.get_folder_by_id(deleted_media.folder_id)
        await storage.delete_file(
            deleted_media.filename, 
            f"branch_{folder.branch_id}"
        )
    except Exception as e:
        # Log error but don't fail the request since DB record is already deleted
        print(f"Warning: Failed to delete file from storage: {e}")
    
    return {"message": "Media deleted successfully"}


# ==================== PARENT GALLERY ENDPOINTS ====================

@router.get("/my-children/", response_model=MediaListResponse)
async def get_my_children_media(
    params: MediaListParams = Depends(),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get media for parent's children.
    
    **Permissions:** Parents can only see media of their own children.
    """
    user_role = current_user.get("role")
    if user_role != UserRole.PARENT.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only for parents"
        )
    
    # Get parent's children
    from app.services.student_service import StudentService
    student_service = StudentService(session)
    parent_phone = current_user.get("phone")
    children = await student_service.get_students_by_parent_phone(parent_phone)
    
    if not children:
        return MediaListResponse(
            media=[],
            total=0,
            page=params.page,
            page_size=params.page_size,
            total_pages=0
        )
    
    # Get media for all children (only ACCEPTED photos)
    student_ids = [child.id for child in children]
    
    # Enforce status filter for parents
    params.status = MediaStatus.ACCEPTED
    
    media_service = MediaService(session)
    media_list, total = await media_service.get_all_media(params, student_ids=student_ids)
    
    total_pages = math.ceil(total / params.page_size) if total > 0 else 0
    
    return MediaListResponse(
        media=[MediaResponse.from_orm(m) for m in media_list],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages
    )


# ==================== ADMIN REVIEW ENDPOINTS ====================

@router.get("/review/", response_model=List[MediaResponse])
async def get_media_for_review(
    branch_id: Optional[UUID] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get media items waiting for review.
    
    **Permissions:** Teachers and above.
    """
    user_role = current_user.get("role")
    user_branch_id = current_user.get("branch_id")
    
    # Permission check
    if user_role == UserRole.PARENT:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    # Teachers/Branch Admins can only see their branch
    if user_role in [UserRole.TEACHER, UserRole.BRANCH_ADMIN]:
        if branch_id and str(branch_id) != user_branch_id:
             raise HTTPException(status_code=403, detail="Cannot view other branches")
        branch_id = UUID(user_branch_id)
        
    media_service = MediaService(session)
    return await media_service.get_media_for_review(branch_id)


@router.post("/{media_id}/approve", response_model=MediaResponse)
async def approve_media(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Approve media (Set status to ACCEPTED)."""
    user_role = current_user.get("role")
    if user_role == UserRole.PARENT:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    media_service = MediaService(session)
    # Check existence
    media = await media_service.get_media_by_id(media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Media not found")
        
    media.status = MediaStatus.ACCEPTED
    await session.commit()
    await session.refresh(media)
    return media


@router.post("/{media_id}/reject", response_model=MediaResponse)
async def reject_media(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Reject media (Set status to REJECTED)."""
    user_role = current_user.get("role")
    if user_role == UserRole.PARENT:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    media_service = MediaService(session)
    media = await media_service.get_media_by_id(media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Media not found")
        
    media.status = MediaStatus.REJECTED
    await session.commit()
    await session.refresh(media)
    return media
