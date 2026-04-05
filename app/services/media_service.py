"""Media services for database operations."""

import math
from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import and_, or_, func

from app.models.media import MediaFolder, Media, MediaType, MediaStatus
from app.schemas.media import (
    MediaFolderCreate, MediaFolderUpdate, MediaFolderListParams,
    MediaCreate, MediaUpdate, MediaListParams
)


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
                branch_id=media_data.branch_id,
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
        return result.scalar_one_or_none()
    
    async def get_all_media(
        self, 
        params: MediaListParams,
        folder_ids: Optional[List[UUID]] = None,
        student_ids: Optional[List[UUID]] = None
    ) -> Tuple[List[Media], int]:
        """Get all media with optional filtering and pagination."""
        
        # Build base query
        query = select(Media)
        
        # Add folder filter if provided
        if folder_ids:
            query = query.where(Media.folder_id.in_(folder_ids))
        elif params.folder_id:
            query = query.where(Media.folder_id == params.folder_id)
        
        # Add student filter if provided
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
        
        result = await self.session.execute(query)
        media = result.scalars().all()
        
        return list(media), total
    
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
    
    async def get_expired_media(self, batch_size: int = 100) -> List[Media]:
        """Get media that has expired (for cleanup jobs)."""
        query = select(Media).where(
            Media.expires_at <= datetime.utcnow()
        ).limit(batch_size)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def get_media_for_review(
        self,
        status: Optional[MediaStatus] = None,
        folder_id: Optional[UUID] = None,
        branch_ids: Optional[List[UUID]] = None,
        params: Optional[MediaListParams] = None,
    ) -> Tuple[List[Media], int]:
        """Get media for review with optional status, folder, and branch filtering."""
        effective_status = status or MediaStatus.REVIEW_REQUIRED
        query = select(Media).where(Media.status == effective_status)

        if folder_id:
            query = query.where(Media.folder_id == folder_id)

        if branch_ids:
            # Issue 10 fix: filter by branch_id column (no join required)
            query = query.where(Media.branch_id.in_(branch_ids))

        if params and params.media_type:
            query = query.where(Media.media_type == params.media_type)
        if params and params.search:
            query = query.where(Media.original_filename.ilike(f"%{params.search}%"))

        query = query.order_by(Media.created_at.desc())

        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar()

        if params:
            offset = (params.page - 1) * params.page_size
            query = query.offset(offset).limit(params.page_size)

        result = await self.session.execute(query)
        return list(result.scalars().all()), total
    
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

