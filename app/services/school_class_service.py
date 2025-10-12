"""Service for SchoolClass CRUD operations."""

from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, desc

from app.models.school_class import SchoolClass
from app.models.school import School
from app.schemas.entities import SchoolClassCreate, SchoolClassUpdate, EntityListParams


class SchoolClassService:
    """Service for managing school classes."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_class(self, class_data: SchoolClassCreate) -> Optional[SchoolClass]:
        try:
            # Verify school exists
            school_exists = await self.session.execute(
                select(func.count(School.id)).where(School.id == class_data.school_id)
            )
            if school_exists.scalar() == 0:
                return None

            school_class = SchoolClass(
                name=class_data.name,
                archived=class_data.archived or False,
                standard=getattr(class_data, 'standard', None),
                division=getattr(class_data, 'division', None),
                academic_year=getattr(class_data, 'academic_year', None),
                school_id=class_data.school_id,
                branch_id=class_data.branch_id
            )
            self.session.add(school_class)
            await self.session.commit()
            await self.session.refresh(school_class)
            return school_class

        except IntegrityError:
            await self.session.rollback()
            return None

    async def get_class_by_id(self, class_id: UUID) -> Optional[SchoolClass]:
        result = await self.session.execute(select(SchoolClass).where(SchoolClass.id == class_id))
        return result.scalar_one_or_none()

    async def get_classes_with_pagination(
        self,
        params: EntityListParams,
        school_id: Optional[UUID] = None,
        branch_id: Optional[UUID] = None,
        include_archived: bool = False
    ) -> Tuple[List[SchoolClass], int]:
        query = select(SchoolClass)

        if school_id:
            query = query.where(SchoolClass.school_id == school_id)

        if branch_id:
            query = query.where(SchoolClass.branch_id == branch_id)

        if not include_archived:
            query = query.where(SchoolClass.archived == False)

        if params.search:
            search_term = f"%{params.search}%"
            query = query.where(SchoolClass.name.ilike(search_term))

        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.session.execute(count_query)
        total = count_result.scalar() or 0

        query = query.order_by(desc(SchoolClass.created_at))
        query = query.offset((params.page - 1) * params.page_size)
        query = query.limit(params.page_size)

        result = await self.session.execute(query)
        classes = result.scalars().all()

        return classes, total

    async def update_class(self, class_id: UUID, class_data: SchoolClassUpdate) -> Optional[SchoolClass]:
        school_class = await self.get_class_by_id(class_id)
        if not school_class:
            return None

        update_data = class_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(school_class, field, value)

        school_class.updated_at = datetime.utcnow()

        try:
            await self.session.commit()
            await self.session.refresh(school_class)
            return school_class
        except IntegrityError:
            await self.session.rollback()
            return None

    async def archive_class(self, class_id: UUID) -> bool:
        school_class = await self.get_class_by_id(class_id)
        if not school_class:
            return False

        try:
            school_class.archived = True
            school_class.updated_at = datetime.utcnow()
            await self.session.commit()
            await self.session.refresh(school_class)
            return True
        except Exception:
            await self.session.rollback()
            return False

    async def unarchive_class(self, class_id: UUID) -> bool:
        school_class = await self.get_class_by_id(class_id)
        if not school_class:
            return False

        try:
            school_class.archived = False
            school_class.updated_at = datetime.utcnow()
            await self.session.commit()
            await self.session.refresh(school_class)
            return True
        except Exception:
            await self.session.rollback()
            return False
