"""Media services for database operations."""

import math
from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError
from sqlalchemy import and_, or_, func

from app.models.media import MediaFolder, Media, MediaType, MediaStatus
from app.schemas.media import (
    MediaFolderCreate, MediaFolderUpdate, MediaFolderListParams,
    MediaCreate, MediaUpdate, MediaListParams
)
from app.core.storage import storage


class MediaFolderService:
    """Service for media folder-related database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_folder(
        self, 
        folder_data: MediaFolderCreate, 
        created_by: UUID
    ) -> Optional[MediaFolder]:
        """Create a new media folder."""
        try:
            folder = MediaFolder(
                name=folder_data.name,
                description=folder_data.description,
                branch_id=folder_data.branch_id,
                created_by=created_by
            )
            
            self.session.add(folder)
            await self.session.commit()
            await self.session.refresh(folder)
            return folder
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def get_folder_by_id(self, folder_id: UUID) -> Optional[MediaFolder]:
        """Get media folder by ID."""
        result = await self.session.execute(
            select(MediaFolder).where(MediaFolder.id == folder_id)
        )
        return result.scalar_one_or_none()
    
    async def get_folders_by_branch(
        self, 
        branch_id: UUID, 
        params: MediaFolderListParams
    ) -> Tuple[List[MediaFolder], int]:
        """Get media folders for a specific branch with pagination."""
        
        # Build base query
        query = select(MediaFolder).where(MediaFolder.branch_id == branch_id)
        
        # Add search filter
        if params.search:
            query = query.where(
                or_(
                    MediaFolder.name.ilike(f"%{params.search}%"),
                    MediaFolder.description.ilike(f"%{params.search}%")
                )
            )
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Add pagination
        offset = (params.page - 1) * params.page_size
        query = query.offset(offset).limit(params.page_size)
        query = query.order_by(MediaFolder.created_at.desc())
        
        result = await self.session.execute(query)
        folders = result.scalars().all()
        
        return list(folders), total
    
    async def get_all_folders(
        self, 
        params: MediaFolderListParams,
        branch_ids: Optional[List[UUID]] = None
    ) -> Tuple[List[MediaFolder], int]:
        """Get all media folders with optional branch filtering and pagination."""
        
        # Build base query
        query = select(MediaFolder)
        
        # Add branch filter if provided
        if branch_ids:
            query = query.where(MediaFolder.branch_id.in_(branch_ids))
        elif params.branch_id:
            query = query.where(MediaFolder.branch_id == params.branch_id)
        
        # Add search filter
        if params.search:
            query = query.where(
                or_(
                    MediaFolder.name.ilike(f"%{params.search}%"),
                    MediaFolder.description.ilike(f"%{params.search}%")
                )
            )
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Add pagination
        offset = (params.page - 1) * params.page_size
        query = query.offset(offset).limit(params.page_size)
        query = query.order_by(MediaFolder.created_at.desc())
        
        result = await self.session.execute(query)
        folders = result.scalars().all()
        
        return list(folders), total
    
    async def update_folder(
        self, 
        folder_id: UUID, 
        folder_data: MediaFolderUpdate
    ) -> Optional[MediaFolder]:
        """Update media folder."""
        folder = await self.get_folder_by_id(folder_id)
        if not folder:
            return None
        
        # Update fields
        if folder_data.name is not None:
            folder.name = folder_data.name
        if folder_data.description is not None:
            folder.description = folder_data.description
        
        await self.session.commit()
        await self.session.refresh(folder)
        return folder
    
    async def delete_folder(self, folder_id: UUID) -> bool:
        """Delete media folder (only if no media exists)."""
        folder = await self.get_folder_by_id(folder_id)
        if not folder:
            return False
        
        # Check if folder has media
        media_count_result = await self.session.execute(
            select(func.count(Media.id)).where(Media.folder_id == folder_id)
        )
        media_count = media_count_result.scalar()
        
        if media_count > 0:
            return False  # Cannot delete folder with media
        
        await self.session.delete(folder)
        await self.session.commit()
        return True
    
    async def get_or_create_default_folder(
        self, 
        branch_id: UUID, 
        created_by: UUID
    ) -> MediaFolder:
        """
        Get or create the default 'General Photos' folder for a branch.
        
        This folder is created once per branch and reused for all uploads
        that don't specify a folder_id. Provides zero-friction upload UX
        for teachers who don't want to organize photos immediately.
        
        Args:
            branch_id: The branch to get/create folder for
            created_by: User ID to set as folder creator (only used on first creation)
            
        Returns:
            MediaFolder: The default folder (existing or newly created)
        """
        # Try to find existing default folder
        query = select(MediaFolder).where(
            MediaFolder.branch_id == branch_id,
            MediaFolder.name == "General Photos"
        )
        result = await self.session.execute(query)
        existing_folder = result.scalars().first()
        
        if existing_folder:
            return existing_folder
        
        # Create new default folder
        folder_data = MediaFolderCreate(
            name="General Photos",
            description="Auto-created folder for unfiled uploads",
            branch_id=branch_id
        )
        
        new_folder = await self.create_folder(folder_data, created_by)
        return new_folder
    
    async def get_folder_media_count(self, folder_id: UUID) -> int:
        """Get count of media files in a folder."""
        result = await self.session.execute(
            select(func.count(Media.id)).where(Media.folder_id == folder_id)
        )
        return result.scalar()


class MediaService:
    """Service for media-related database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_media(self, media_data: MediaCreate) -> Optional[Media]:
        """Create a new media record."""
        try:
            media = Media(
                filename=media_data.filename,
                original_filename=media_data.original_filename,
                url=media_data.url,
                media_type=media_data.media_type,
                file_size=media_data.file_size,
                mime_type=media_data.mime_type,
                folder_id=media_data.folder_id,
                student_id=media_data.student_id,
                uploaded_by=media_data.uploaded_by,
                status=media_data.status or MediaStatus.PENDING
            )
            
            self.session.add(media)
            await self.session.commit()
            await self.session.refresh(media)
            return media
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def get_media_by_id(self, media_id: UUID) -> Optional[Media]:
        """Get media by ID."""
        result = await self.session.execute(
            select(Media).where(Media.id == media_id)
        )
        media = result.scalar_one_or_none()
        
        return media
    
    async def get_media_by_folder(
        self, 
        folder_id: UUID, 
        params: MediaListParams
    ) -> Tuple[List[Media], int]:
        """Get media for a specific folder with pagination."""
        
        # Build base query
        query = select(Media).where(Media.folder_id == folder_id)
        
        # Add filters
        if params.media_type:
            query = query.where(Media.media_type == params.media_type)
        
        if params.student_id:
            query = query.where(Media.student_id == params.student_id)
        
        if params.search:
            query = query.where(
                Media.original_filename.ilike(f"%{params.search}%")
            )
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Add pagination
        offset = (params.page - 1) * params.page_size
        query = query.offset(offset).limit(params.page_size)
        query = query.order_by(Media.created_at.desc())
        
        result = await self.session.execute(query)
        media = result.scalars().all()
        
        return list(media), total
    
    async def get_all_media(
        self, 
        params: MediaListParams,
        folder_ids: Optional[List[UUID]] = None,
        student_ids: Optional[List[UUID]] = None
    ) -> Tuple[List[Media], int]:
        """Get all media with optional filtering and pagination."""
        
        # Build base query - join with MediaFolder to get branch_id for S3 key
        query = select(Media).join(MediaFolder)
        
        # Add folder filter if provided
        if folder_ids:
            query = query.where(Media.folder_id.in_(folder_ids))
        elif params.folder_id:
            query = query.where(Media.folder_id == params.folder_id)
        
        # Add student filter if provided
        if student_ids:
            from app.models.media_student_link import MediaStudentLink
            query = query.outerjoin(MediaStudentLink).where(
                or_(
                    MediaStudentLink.student_id.in_(student_ids),
                    Media.student_id.in_(student_ids)
                )
            ).distinct()
        elif params.student_id:
            from app.models.media_student_link import MediaStudentLink
            query = query.outerjoin(MediaStudentLink).where(
                or_(
                    MediaStudentLink.student_id == params.student_id,
                    Media.student_id == params.student_id
                )
            ).distinct()
        
        # Add other filters
        if params.media_type:
            query = query.where(Media.media_type == params.media_type)
        
        if params.search:
            query = query.where(
                Media.original_filename.ilike(f"%{params.search}%")
            )

        if params.status:
            query = query.where(Media.status == params.status)
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()
        
        # Add pagination
        offset = (params.page - 1) * params.page_size
        query = query.offset(offset).limit(params.page_size)
        query = query.order_by(Media.created_at.desc())
        query = query.options(selectinload(Media.folder))
        
        result = await self.session.execute(query)
        media_items = result.scalars().all()
        
        return list(media_items), total
    
    async def update_media(
        self, 
        media_id: UUID, 
        media_data: MediaUpdate
    ) -> Optional[Media]:
        """Update media metadata."""
        media = await self.get_media_by_id(media_id)
        if not media:
            return None
        
        # Update fields
        if media_data.student_id is not None:
            media.student_id = media_data.student_id
        if media_data.folder_id is not None:
            media.folder_id = media_data.folder_id
            
        # Update AI/Status fields if provided (need to add to MediaUpdate schema first, assuming it's done)
        if hasattr(media_data, 'status') and media_data.status is not None:
            media.status = media_data.status
        if hasattr(media_data, 'is_blurred') and media_data.is_blurred is not None:
            media.is_blurred = media_data.is_blurred
        if hasattr(media_data, 'crying_detected') and media_data.crying_detected is not None:
            media.crying_detected = media_data.crying_detected
        
        await self.session.commit()
        await self.session.refresh(media)
        return media
    
    async def delete_media(self, media_id: UUID) -> Optional[Media]:
        """Delete media record (returns the deleted media for cleanup)."""
        media = await self.get_media_by_id(media_id)
        if not media:
            return None
        
        await self.session.delete(media)
        await self.session.commit()
        return media
    
    async def get_media_by_student(
        self, 
        student_id: UUID, 
        params: MediaListParams
    ) -> Tuple[List[Media], int]:
        """Get all media for a specific student."""
        # Set student_id in params and use get_all_media
        params.student_id = student_id
        return await self.get_all_media(params)
    
    async def get_expired_media(self, batch_size: int = 100) -> List[Media]:
        """Get media that has expired (for cleanup jobs)."""
        query = select(Media).where(
            Media.expires_at <= datetime.utcnow()
        ).limit(batch_size)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def get_media_for_review(self, branch_id: Optional[UUID] = None) -> List[Media]:
        """Get media items that require review."""
        query = select(Media).where(Media.status == MediaStatus.REVIEW_REQUIRED)
        
        if branch_id:
            # Join with folder to filter by branch
            query = query.join(MediaFolder).where(MediaFolder.branch_id == branch_id)
            
        query = query.order_by(Media.created_at.desc())
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def bulk_create_media(self, media_list: List[MediaCreate]) -> List[Media]:
        """Bulk create media records."""
        try:
            media_objects = []
            for media_data in media_list:
                media = Media(
                    filename=media_data.filename,
                    original_filename=media_data.original_filename,
                    url=media_data.url,
                    media_type=media_data.media_type,
                    file_size=media_data.file_size,
                    mime_type=media_data.mime_type,
                    folder_id=media_data.folder_id,
                    student_id=media_data.student_id,
                    uploaded_by=media_data.uploaded_by,
                    status=media_data.status or MediaStatus.PENDING
                )
                media_objects.append(media)
            
            self.session.add_all(media_objects)
            await self.session.commit()
            
            # Refresh all objects
            for media in media_objects:
                await self.session.refresh(media)
            
            return media_objects
            
        except IntegrityError:
            await self.session.rollback()
            return []


async def cleanup_expired_media(batch_size: int = 100) -> dict:
    """
    P1 FIX: Cleanup expired media (30-day retention policy).
    
    This function should be called periodically (e.g., daily via cron).
    It finds media that has passed its expires_at date and:
    1. Deletes the file from S3 storage
    2. Deletes associated MediaStudentLink records
    3. Deletes the media record from database
    
    Args:
        batch_size: Maximum number of media items to process per run
        
    Returns:
        Dict with success_count, failed_count, and processed details
    """
    import logging
    from app.core.database import AsyncSessionLocal
    from app.core.storage import storage
    from app.models.media_student_link import MediaStudentLink
    from sqlalchemy import delete
    
    logger = logging.getLogger(__name__)
    
    success_count = 0
    failed_count = 0
    deleted_ids = []
    errors = []
    
    async with AsyncSessionLocal() as session:
        media_service = MediaService(session)
        folder_service = MediaFolderService(session)
        
        # Get expired media
        expired_media = await media_service.get_expired_media(batch_size)
        
        logger.info(f"Found {len(expired_media)} expired media items to cleanup")
        
        for media in expired_media:
            try:
                # Get folder for S3 path
                folder = await folder_service.get_folder_by_id(media.folder_id)
                if not folder:
                    logger.warning(f"Folder not found for media {media.id}, skipping S3 cleanup")
                else:
                    # Delete from S3
                    s3_folder = f"branch_{folder.branch_id}"
                    try:
                        await storage.delete_file(media.filename, s3_folder)
                        logger.info(f"Deleted S3 object: {s3_folder}/{media.filename}")
                    except Exception as s3_err:
                        logger.warning(f"Failed to delete S3 file for media {media.id}: {s3_err}")
                        # Continue anyway - we still want to clean DB
                
                # Delete MediaStudentLink associations
                await session.execute(
                    delete(MediaStudentLink).where(MediaStudentLink.media_id == media.id)
                )
                
                # Delete media record
                await session.delete(media)
                await session.commit()
                
                deleted_ids.append(str(media.id))
                success_count += 1
                logger.info(f"Successfully cleaned up expired media {media.id}")
                
            except Exception as e:
                await session.rollback()
                logger.error(f"Failed to cleanup media {media.id}: {e}")
                errors.append({"media_id": str(media.id), "error": str(e)})
                failed_count += 1
    
    logger.info(f"Cleanup complete: {success_count} deleted, {failed_count} failed")
    
    return {
        "success_count": success_count,
        "failed_count": failed_count,
        "deleted_ids": deleted_ids,
        "errors": errors,
        "total_processed": len(expired_media)
    }
