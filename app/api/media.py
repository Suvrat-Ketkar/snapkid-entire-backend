"""Media API endpoints."""

import math
from typing import Dict, Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Query
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
import logging

logger = logging.getLogger(__name__)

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
    # Add media counts and convert to response objects
    folder_responses = []
    for folder in folders:
        media_count = await folder_service.get_folder_media_count(folder.id)
        response_item = MediaFolderResponse.from_orm(folder)
        response_item.media_count = media_count
        folder_responses.append(response_item)
    
    total_pages = math.ceil(total / params.page_size) if total > 0 else 0
    
    return MediaFolderListResponse(
        folders=folder_responses,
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
    
    
    # P0 FIX Issue 2.3: Use centralized ValidationHelper to prevent cross-branch data leakage
    # Check entity permission and get user context
    user_context = await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA_FOLDER, Action.READ
    )
    
    # Validate branch access using centralized validation
    await ValidationHelper.validate_branch_access_for_role(
        user_context, folder.branch_id, session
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
    folder_id: Optional[UUID] = Form(None),
    student_id: Optional[UUID] = Form(None),
    background_tasks: BackgroundTasks = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Upload media files to a folder.
    
    **folder_id:** Optional - If not provided, a default "General Photos" folder 
    will be auto-created/reused for the teacher's branch. Teachers can upload 
    immediately without creating folders first.
    
    **Permissions:** Teachers and above can upload media to accessible folders.
    """
    print(f"DEBUG: upload_media endpoint called. Files: {len(files)}") # FORCE PRINT
    if not files or len(files) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files provided"
        )
    
    folder_service = MediaFolderService(session)
    media_service = MediaService(session)
    student_service = StudentService(session)
    
    # Auto-create default folder if folder_id not provided
    if not folder_id:
        user_role = current_user.get("role")
        
        if user_role == UserRole.TEACHER.value:
            # Get teacher's assigned branch
            from app.services.branch_assignment_service import BranchAssignmentService
            branch_assignment_service = BranchAssignmentService(session)
            teacher_branches = await branch_assignment_service.get_user_assigned_branches(
                UUID(current_user["sub"])
            )
            
            if not teacher_branches:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Teacher not assigned to any branch"
                )
            
            branch_id = teacher_branches[0].id
        elif user_role in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
            # For admins, branch_id could be derived from student or require explicit folder
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="folder_id required for admin/owner roles (or create a folder first)"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Parents cannot upload media"
            )
        
        # Get or create default folder for this branch
        default_folder = await folder_service.get_or_create_default_folder(
            branch_id, UUID(current_user["sub"])
        )
        folder_id = default_folder.id
        logger.info(f"Auto-created/reused default folder {folder_id} for teacher {current_user['sub']}")
    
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
    uploaded_s3_files = []  # Track S3 files for rollback cleanup
    
    for file in files:
        filename = None
        s3_folder = f"branch_{folder.branch_id}"
        
        try:
            # Validate file
            is_valid, error_msg = FileValidator.validate_file(file)
            if not is_valid:
                failed_files.append(f"{file.filename}: {error_msg}")
                continue
            
            # Save file to storage
            filename, url, file_size, mime_type = await storage.save_file(
                file, s3_folder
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
                # Track uploaded S3 file for potential rollback
                uploaded_s3_files.append((filename, s3_folder))
                
                # P0 FIX Issue 4.1: Commit immediately to avoid race condition
                # The background job needs to find this media record in the database
                try:
                    await session.commit()
                    await session.refresh(media)
                except Exception as commit_err:
                    # P0 FIX Issue 3.1: Cleanup S3 file if commit fails
                    logger.error(f"Failed to commit media record: {commit_err}")
                    await session.rollback()
                    try:
                        await storage.delete_file(filename, s3_folder)
                    except Exception as cleanup_err:
                        logger.warning(f"Failed to cleanup S3 file after commit failure: {cleanup_err}")
                    failed_files.append(f"{file.filename}: Database commit failed")
                    continue
                
                uploaded_media.append(media)
                uploaded_media.append(media)
                # Trigger AI processing in background
                if background_tasks:
                   logger.info(f"Queuing AI background task for media {media.id}")
                   from app.services.ai_service import run_media_processing_background
                   background_tasks.add_task(run_media_processing_background, media.id)
                else:
                   logger.warning("No background_tasks object available!")
            else:
                # DB creation failed - cleanup S3 file
                if filename:
                    try:
                        await storage.delete_file(filename, s3_folder)
                    except Exception as cleanup_err:
                        logger.warning(f"Failed to cleanup S3 file {filename}: {cleanup_err}")
                failed_files.append(f"{file.filename}: Failed to create database record")
        
        except Exception as e:
            # P0 FIX Issue 3.1: Rollback session on exception
            logger.error(f"Upload failed for {file.filename}: {str(e)}")
            await session.rollback()
            
            # Exception during upload - cleanup S3 file if it was created
            if filename:
                try:
                    await storage.delete_file(filename, s3_folder)
                except Exception as cleanup_err:
                    logger.warning(f"Failed to cleanup S3 file {filename}: {cleanup_err}")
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
            folder_params = MediaFolderListParams(page=1, page_size=100, branch_id=UUID(user_branch_id))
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

    # Generate presigned URLs for S3 media (Defensive Wrapper)
    try:
        # Since get_all_media doesn't eager load folder, we fetch unique folders first to avoid N+1
        unique_folder_ids = list(set([m.folder_id for m in media_list if m.folder_id]))
        folder_map = {}
        
        if unique_folder_ids and settings.S3_BUCKET_NAME:
            # Fetch folders to get branch_ids
            try:
                from sqlalchemy import select
                from app.models.media import MediaFolder
                result = await session.execute(select(MediaFolder).where(MediaFolder.id.in_(unique_folder_ids)))
                folders = result.scalars().all()
                folder_map = {f.id: f for f in folders}
            except Exception as import_db_err:
                 logger.error(f"Failed to fetch folders for presigned URLs: {import_db_err}")

        media_responses = []
        for media in media_list:
            response_item = MediaResponse.from_orm(media)
            
            # Check if S3 is configured and if the media URL is not a local path
            if settings.S3_BUCKET_NAME and not media.url.startswith("/uploads"):
                folder = folder_map.get(media.folder_id)
                if folder:
                    s3_folder_prefix = f"branch_{folder.branch_id}"
                    try:
                        presigned_url = await storage.get_download_url(media.filename, s3_folder_prefix)
                        response_item.presigned_url = presigned_url
                    except Exception as e:
                        logger.warning(f"Error generating presigned URL for media {media.id}: {e}")
            
            media_responses.append(response_item)
            
        return MediaListResponse(
            media=media_responses,
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages
        )

    except Exception as critical_err:
        logger.error(f"CRITICAL ERROR in list_media presigned URL generation: {critical_err}", exc_info=True)
        # Fallback to returning media without presigned URLs to avoid 500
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
    
    # Get media for all children (only PUBLISHED_TO_PARENTS photos)
    student_ids = [child.id for child in children]
    
    # Enforce status filter for parents - only see published media
    params.status = MediaStatus.PUBLISHED_TO_PARENTS
    
    media_service = MediaService(session)
    media_list, total = await media_service.get_all_media(params, student_ids=student_ids)
    
    total_pages = math.ceil(total / params.page_size) if total > 0 else 0

    # Generate presigned URLs for S3 media (Defensive Wrapper)
    try:
        unique_folder_ids = list(set([m.folder_id for m in media_list if m.folder_id]))
        folder_map = {}
        
        if unique_folder_ids and settings.S3_BUCKET_NAME:
            try:
                from sqlalchemy import select
                from app.models.media import MediaFolder
                result = await session.execute(select(MediaFolder).where(MediaFolder.id.in_(unique_folder_ids)))
                folders = result.scalars().all()
                folder_map = {f.id: f for f in folders}
            except Exception as e:
                logger.error(f"Failed to fetch folders in get_my_children_media: {e}")

        media_responses = []
        for media in media_list:
            response_item = MediaResponse.from_orm(media)
            if settings.S3_BUCKET_NAME and not media.url.startswith("/uploads"):
                folder = folder_map.get(media.folder_id)
                if folder:
                    s3_folder_prefix = f"branch_{folder.branch_id}"
                    try:
                        presigned_url = await storage.get_download_url(media.filename, s3_folder_prefix)
                        response_item.presigned_url = presigned_url
                    except Exception as e:
                        logger.warning(f"Error generating presigned URL for media {media.id}: {e}")
            media_responses.append(response_item)
        
        return MediaListResponse(
            media=media_responses,
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages
        )
    except Exception as critical_err:
        logger.error(f"CRITICAL ERROR in get_my_children_media: {critical_err}", exc_info=True)
        return MediaListResponse(
            media=[MediaResponse.from_orm(m) for m in media_list],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages
        )


# ==================== ADMIN REVIEW ENDPOINTS ====================

@router.get("/review/", response_model=MediaListResponse)
async def get_media_for_review(
    branch_id: Optional[UUID] = Query(None, description="Filter by branch"),
    folder_id: Optional[UUID] = Query(None, description="Filter by folder"),
    status: Optional[List[MediaStatus]] = Query(None, description="Filter by specific statuses"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get media items awaiting Admin review.
    
    Returns media with status: AI_APPROVED, AI_REJECTED, REVIEW_REQUIRED, PENDING.
    
    **Permissions:** Global Admin, Owner, Branch Admin (No Teachers/Parents).
    """
    user_role = current_user.get("role")
    
    # Permission check: Strict RBAC
    allowed_roles = [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]
    if user_role not in allowed_roles:
        raise HTTPException(
            status_code=403, 
            detail="Not authorized. Only Admins can review media."
        )
    
    # Get accessible branch IDs for this user
    branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session, branch_id)
    
    if branch_ids is not None and len(branch_ids) == 0:
        return MediaListResponse(media=[], total=0, page=page, page_size=page_size, total_pages=0)
    
    # Define reviewable statuses
    reviewable_statuses = [
        MediaStatus.AI_APPROVED,
        MediaStatus.AI_REJECTED,
        MediaStatus.REVIEW_REQUIRED,
        MediaStatus.PENDING
    ]
    
    # Build query
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.media import Media, MediaFolder
    
    query = select(Media).join(MediaFolder).options(selectinload(Media.folder))
    
    # Filter by statuses
    if status:
        # Filter by provided statuses
        query = query.where(Media.status.in_(status))
    else:
        # Default reviewable set
        query = query.where(Media.status.in_(reviewable_statuses))
    
    # Filter by branch
    if branch_ids:
        query = query.where(MediaFolder.branch_id.in_(branch_ids))
    elif branch_id:
        query = query.where(MediaFolder.branch_id == branch_id)
    
    # Filter by folder
    if folder_id:
        query = query.where(Media.folder_id == folder_id)
    
    # Count total
    from sqlalchemy import func
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await session.execute(count_query)
    total = total_result.scalar()
    
    # Pagination
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(Media.created_at.desc())
    
    result = await session.execute(query)
    media_list = result.scalars().all()
    
    # Generate presigned URLs for S3 media
    from app.core.storage import storage
    from app.core.settings import settings
    media_responses = []
    
    for media in media_list:
        response_item = MediaResponse.from_orm(media)
        
        # Check if S3 is configured and if the media URL is not a local path
        if settings.S3_BUCKET_NAME and not media.url.startswith("/uploads"):
            # This is an S3 media item. Generate a presigned URL.
            # We need the S3 folder prefix, which is derived from the branch_id.
            # The folder relationship is eager-loaded, so media.folder should be available.
            if media.folder:
                s3_folder_prefix = f"branch_{media.folder.branch_id}"
                try:
                    presigned_url = await storage.get_download_url(media.filename, s3_folder_prefix)
                    response_item.presigned_url = presigned_url
                except Exception as e:
                    # Log error but don't fail the request
                    # In a real app we might want to log this properly
                    print(f"Error generating presigned URL for media {media.id}: {e}")
            else:
                # Fallback if folder somehow wasn't loaded or is missing (shouldn't happen with selectinload)
                print(f"Warning: Media {media.id} has no associated folder for S3 URL generation.")

        media_responses.append(response_item)
    
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    
    return MediaListResponse(
        media=media_responses,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.post("/{media_id}/approve", response_model=MediaResponse)
async def approve_media(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Admin approves media (Set status to ADMIN_APPROVED).
    
    Next step: Call /publish to make visible to parents.
    
    """
    await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA, Action.APPROVE
    )
        
    media_service = MediaService(session)
    folder_service = MediaFolderService(session)
    
    media = await media_service.get_media_by_id(media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Media not found")
    
    # P1 FIX: Validate user has access to this media's branch
    folder = await folder_service.get_folder_by_id(media.folder_id)    
    # P0 FIX Issue 5.4: Proper branch access validation
    # Check branch access with proper handling of empty branch lists
    branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session)
    
    # branch_ids can be:
    # - None: unrestricted access (GLOBAL_ADMIN/OWNER)
    # - []: no accessible branches (should deny)
    # - [id1, id2, ...]: specific branches accessible
    if branch_ids is not None:  # Branch-scoped user
        if not branch_ids:  # No accessible branches
            raise HTTPException(
                status_code=403,
                detail="You have no accessible branches"
            )
        if folder.branch_id not in branch_ids:
            raise HTTPException(
                status_code=403,
                detail="You can only approve media in your accessible branches"
            )
    
    # Validate current status
    valid_statuses = [MediaStatus.AI_APPROVED, MediaStatus.AI_REJECTED, MediaStatus.REVIEW_REQUIRED]
    if media.status not in valid_statuses:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot approve media with status '{media.status.value}'"
        )
        
    media.status = MediaStatus.ADMIN_APPROVED
    await session.commit()
    await session.refresh(media)
    return media


@router.post("/{media_id}/reject", response_model=MediaResponse)
async def reject_media(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Admin rejects media (Set status to ADMIN_REJECTED).
    
    **Permissions:** Global Admin, Owner, Branch Admin.
    """
    await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA, Action.APPROVE
    )
        
    media_service = MediaService(session)
    folder_service = MediaFolderService(session)
    
    media = await media_service.get_media_by_id(media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Media not found")
    
    # P1 FIX: Validate user has access to this media's branch
    folder = await folder_service.get_folder_by_id(media.folder_id)
    
    # P0 FIX Issue 5.4: Proper branch access validation (same logic as approve_media)
    branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session)
    if branch_ids is not None:  # Branch-scoped user
        if not branch_ids:  # No accessible branches
            raise HTTPException(
                status_code=403,
                detail="You have no accessible branches"
            )
        if folder.branch_id not in branch_ids:
            raise HTTPException(
                status_code=403,
                detail="You can only reject media in your accessible branches"
            )
    
    # Validate current status
    valid_statuses = [MediaStatus.AI_APPROVED, MediaStatus.AI_REJECTED, MediaStatus.REVIEW_REQUIRED, MediaStatus.ADMIN_APPROVED]
    if media.status not in valid_statuses:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot reject media with status '{media.status.value}'"
        )
        
    media.status = MediaStatus.ADMIN_REJECTED
    await session.commit()
    await session.refresh(media)
    return media


@router.post("/{media_id}/publish", response_model=MediaResponse)
async def publish_media(
    media_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Publish media to parents (Set status to PUBLISHED_TO_PARENTS).
    
    **Prerequisite:** Media must be ADMIN_APPROVED.
    **Permissions:** Global Admin, Owner, Branch Admin.
    """
    await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA, Action.PUBLISH
    )
        
    media_service = MediaService(session)
    
    media = await media_service.get_media_by_id(media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Media not found")
    
    if media.status != MediaStatus.ADMIN_APPROVED:
        raise HTTPException(
            status_code=400, 
            detail=f"Only ADMIN_APPROVED media can be published. Current status: '{media.status.value}'"
        )
    
    # P0 FIX Issue 6.2: Reset expiry to +30 days from publish date
    from datetime import datetime, timedelta
    media.status = MediaStatus.PUBLISHED_TO_PARENTS
    media.expires_at = datetime.utcnow() + timedelta(days=30)
    
    await session.commit()
    await session.refresh(media)
    return media


# ==================== BULK ACTION ENDPOINTS ====================

from pydantic import BaseModel

class BulkMediaRequest(BaseModel):
    media_ids: List[UUID]

class BulkActionResponse(BaseModel):
    success_count: int
    failed_ids: List[UUID]


@router.post("/bulk-approve", response_model=BulkActionResponse)
async def bulk_approve_media(
    request: BulkMediaRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Bulk approve multiple media items (Admin/Owner only)."""
    await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA, Action.APPROVE
    )
    
    media_service = MediaService(session)
    success_count = 0
    failed_ids = []
    
    valid_statuses = [MediaStatus.AI_APPROVED, MediaStatus.AI_REJECTED, MediaStatus.REVIEW_REQUIRED]
    
    for media_id in request.media_ids:
        media = await media_service.get_media_by_id(media_id)
        if media and media.status in valid_statuses:
            media.status = MediaStatus.ADMIN_APPROVED
            success_count += 1
        else:
            failed_ids.append(media_id)
    
    await session.commit()
    return BulkActionResponse(success_count=success_count, failed_ids=failed_ids)


@router.post("/bulk-reject", response_model=BulkActionResponse)
async def bulk_reject_media(
    request: BulkMediaRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Bulk reject multiple media items (Admin/Owner only)."""
    await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA, Action.APPROVE
    )
    
    media_service = MediaService(session)
    success_count = 0
    failed_ids = []
    
    valid_statuses = [MediaStatus.AI_APPROVED, MediaStatus.AI_REJECTED, MediaStatus.REVIEW_REQUIRED, MediaStatus.ADMIN_APPROVED]
    
    for media_id in request.media_ids:
        media = await media_service.get_media_by_id(media_id)
        if media and media.status in valid_statuses:
            media.status = MediaStatus.ADMIN_REJECTED
            success_count += 1
        else:
            failed_ids.append(media_id)
    
    await session.commit()
    return BulkActionResponse(success_count=success_count, failed_ids=failed_ids)


@router.post("/bulk-publish", response_model=BulkActionResponse)
async def bulk_publish_media(
    request: BulkMediaRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Bulk publish multiple ADMIN_APPROVED media items to parents."""
    await ValidationHelper.check_entity_permission_and_get_user_context(
        current_user, session, EntityType.MEDIA, Action.PUBLISH
    )
    
    media_service = MediaService(session)
    success_count = 0
    failed_ids = []
    
    from datetime import datetime, timedelta
    
    for media_id in request.media_ids:
        media = await media_service.get_media_by_id(media_id)
        if media and media.status == MediaStatus.ADMIN_APPROVED:
            media.status = MediaStatus.PUBLISHED_TO_PARENTS
            # P0 FIX Issue 6.2: Reset expiry to +30 days from publish date
            media.expires_at = datetime.utcnow() + timedelta(days=30)
            success_count += 1
        else:
            failed_ids.append(media_id)
    
    await session.commit()
    return BulkActionResponse(success_count=success_count, failed_ids=failed_ids)


# ==================== ADMIN MAINTENANCE ENDPOINTS ====================

class RetryPendingResponse(BaseModel):
    success_count: int
    failed_count: int
    processed_ids: List[str]
    total_processed: int

@router.post("/admin/retry-pending", response_model=RetryPendingResponse)
async def retry_pending_ai_jobs(
    max_age_minutes: int = Query(10, ge=1, le=1440, description="Only retry media older than X minutes"),
    batch_size: int = Query(50, ge=1, le=200, description="Max items to process"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    P0 FIX: Retry AI processing for media stuck in PENDING status.
    
    This endpoint finds media that has been stuck in PENDING status for longer than
    `max_age_minutes` and retries AI processing. Useful for recovering from 
    background task failures.
    
    **Permissions:** Branch admins and above only.
    
    **Usage:**
    - Call manually via API when needed
    - Or set up an external cron job to call this every 5 minutes:
      `curl -X POST "http://api/v1/media/admin/retry-pending" -H "Authorization: Bearer $TOKEN"`
    """
    user_role = current_user.get("role")
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value, UserRole.BRANCH_ADMIN.value]:
        raise HTTPException(status_code=403, detail="Only admins can trigger retry jobs")
    
    from app.services.ai_service import retry_stuck_pending_media
    
    result = await retry_stuck_pending_media(max_age_minutes=max_age_minutes, batch_size=batch_size)
    return RetryPendingResponse(**result)


class CleanupExpiredResponse(BaseModel):
    success_count: int
    failed_count: int
    deleted_ids: List[str]
    errors: List[Dict[str, Any]]
    total_processed: int

@router.post("/admin/cleanup-expired", response_model=CleanupExpiredResponse)
async def cleanup_expired_media_endpoint(
    batch_size: int = Query(100, ge=1, le=500, description="Max items to process"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    P1 FIX: Cleanup expired media (30-day retention policy).
    
    This endpoint finds media past its expires_at date and:
    1. Deletes the file from S3 storage
    2. Removes MediaStudentLink associations  
    3. Deletes the database record
    
    **Permissions:** Global Admin and Owner only.
    
    **Usage:**
    - Call manually via API when needed
    - Or set up a daily cron job:
      `curl -X POST "http://api/v1/media/admin/cleanup-expired" -H "Authorization: Bearer $TOKEN"`
    """
    user_role = current_user.get("role")
    if user_role not in [UserRole.GLOBAL_ADMIN.value, UserRole.OWNER.value]:
        raise HTTPException(status_code=403, detail="Only global admins and owners can run cleanup jobs")
    
    from app.services.media_service import cleanup_expired_media
    
    result = await cleanup_expired_media(batch_size=batch_size)
    return CleanupExpiredResponse(**result)

