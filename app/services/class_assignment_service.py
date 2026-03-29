"""Class assignment service for managing TEACHER assignments."""

from typing import Dict, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import and_, delete

from app.models.class_assignment import ClassAssignment
from app.models.school_class import SchoolClass
from app.models.user import User, UserRole


class ClassAssignmentService:
    """Service for managing class assignments for TEACHER users."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def assign_classes_to_user(self, user_id: UUID, class_ids: List[UUID]) -> bool:
        """Assign multiple classes to a TEACHER user.

        This clears existing assignments for the user and replaces with the provided list.
        """
        try:
            user_result = await self.session.execute(select(User).where(User.id == user_id))
            user = user_result.scalar_one_or_none()

            if not user or user.role != UserRole.TEACHER:
                return False

            # Clear existing assignments
            await self.session.execute(delete(ClassAssignment).where(ClassAssignment.user_id == user_id))

            assignments = []
            for class_id in class_ids:
                class_result = await self.session.execute(
                    select(SchoolClass).where(
                        and_(SchoolClass.id == class_id, SchoolClass.school_id == user.school_id)
                    )
                )
                school_class = class_result.scalar_one_or_none()

                if school_class:
                    assignment = ClassAssignment(user_id=user_id, school_class_id=class_id)
                    assignments.append(assignment)

            if assignments:
                self.session.add_all(assignments)

            # Always commit — even if assignments is empty (clears all existing)
            await self.session.commit()
            return True

        except IntegrityError:
            await self.session.rollback()
            return False

    async def get_user_assigned_classes(self, user_id: UUID) -> List[SchoolClass]:
        result = await self.session.execute(
            select(SchoolClass)
            .join(ClassAssignment, SchoolClass.id == ClassAssignment.school_class_id)
            .where((ClassAssignment.user_id == user_id) & (SchoolClass.archived == False))
            .order_by(SchoolClass.name)
        )
        return result.scalars().all()

    async def get_class_assignments_for_user_ids(self, user_ids: List[UUID]) -> Dict[UUID, List[UUID]]:
        """Get class assignment mapping for multiple user IDs.

        Returns a dict mapping user_id -> list of class UUIDs
        """
        if not user_ids:
            return {}

        result = await self.session.execute(
            select(ClassAssignment.user_id, ClassAssignment.school_class_id)
            .where(ClassAssignment.user_id.in_(user_ids))
        )

        mapping: Dict[UUID, List[UUID]] = {}
        for row in result.fetchall():
            uid, cid = row
            mapping.setdefault(uid, []).append(cid)

        return mapping

    async def get_class_assigned_users(self, school_class_id: UUID) -> List[User]:
        result = await self.session.execute(
            select(User)
            .join(ClassAssignment, User.id == ClassAssignment.user_id)
            .where(ClassAssignment.school_class_id == school_class_id)
            .order_by(User.name)
        )
        return result.scalars().all()

    async def is_user_assigned_to_class(self, user_id: UUID, school_class_id: UUID) -> bool:
        result = await self.session.execute(
            select(ClassAssignment).where(
                and_(
                    ClassAssignment.user_id == user_id,
                    ClassAssignment.school_class_id == school_class_id,
                )
            )
        )
        return result.scalar_one_or_none() is not None

    async def remove_user_from_class(self, user_id: UUID, school_class_id: UUID) -> bool:
        try:
            result = await self.session.execute(
                delete(ClassAssignment).where(
                    and_(
                        ClassAssignment.user_id == user_id,
                        ClassAssignment.school_class_id == school_class_id,
                    )
                )
            )

            if result.rowcount > 0:
                await self.session.commit()
                return True
            else:
                await self.session.rollback()
                return False

        except Exception:
            await self.session.rollback()
            return False

    async def get_all_assignments_for_school(self, school_id: UUID) -> List[dict]:
        result = await self.session.execute(
            select(ClassAssignment, User.name, SchoolClass.name)
            .join(User, ClassAssignment.user_id == User.id)
            .join(SchoolClass, ClassAssignment.school_class_id == SchoolClass.id)
            .where(User.school_id == school_id)
            .order_by(User.name, SchoolClass.name)
        )

        assignments = []
        for assignment, user_name, class_name in result.fetchall():
            assignments.append({
                "id": assignment.id,
                "user_id": assignment.user_id,
                "school_class_id": assignment.school_class_id,
                "user_name": user_name,
                "class_name": class_name,
                "created_at": assignment.created_at,
                "updated_at": assignment.updated_at,
            })

        return assignments
