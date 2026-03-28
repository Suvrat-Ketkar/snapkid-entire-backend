"""Student service for database operations."""

from datetime import datetime
from typing import Optional, List, Tuple
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, desc, and_

from app.models.student import Student
from app.models.branch import Branch
from app.models.user import User, UserRole
from app.schemas.entities import StudentCreate, StudentUpdate, EntityListParams
from app.core.phone_utils import normalize_phone


class StudentService:
    """Service for student-related database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_student(self, student_data: StudentCreate) -> Optional[Student]:
        """Create a new student and ensure parent User accounts exist."""
        try:
            # Verify branch exists
            branch_exists = await self.session.execute(
                select(func.count(Branch.id)).where(Branch.id == student_data.branch_id)
            )
            if branch_exists.scalar() == 0:
                return None
            
            # Create student with class assignment if provided
            student = Student(
                name=student_data.name,
                date_of_birth=student_data.date_of_birth,
                gender=getattr(student_data, 'gender', None),
                father_name=getattr(student_data, 'father_name', None),
                father_phone=getattr(student_data, 'father_phone', None),
                mother_name=getattr(student_data, 'mother_name', None),
                mother_phone=getattr(student_data, 'mother_phone', None),
                medical_notes=student_data.medical_notes,
                branch_id=student_data.branch_id,
                school_id=getattr(student_data, 'school_id', None),
                school_class_id=getattr(student_data, 'school_class_id', None)
            )
            
            self.session.add(student)
            await self.session.flush()  # get student.id without committing yet

            # Auto-create parent User accounts for each parent phone provided.
            # Existing accounts (same phone) are left untouched.
            parent_pairs = []
            father_phone = getattr(student_data, 'father_phone', None)
            father_name  = getattr(student_data, 'father_name', None)
            mother_phone = getattr(student_data, 'mother_phone', None)
            mother_name  = getattr(student_data, 'mother_name', None)

            if father_phone:
                parent_pairs.append((father_phone, father_name or "Father"))
            if mother_phone:
                parent_pairs.append((mother_phone, mother_name or "Mother"))

            for phone, name in parent_pairs:
                # Check whether a user with this phone already exists
                existing = await self.session.execute(
                    select(User).where(User.phone == phone)
                )
                if existing.scalar_one_or_none() is None:
                    parent_user = User(
                        name=name,
                        phone=phone,
                        role=UserRole.PARENT,
                        school_id=getattr(student_data, 'school_id', None),
                        is_active=True,
                    )
                    self.session.add(parent_user)

            await self.session.commit()
            await self.session.refresh(student)
            return student
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def get_student_by_id(self, student_id: UUID) -> Optional[Student]:
        """Get student by ID."""
        result = await self.session.execute(
            select(Student).where(Student.id == student_id)
        )
        return result.scalar_one_or_none()
    
    async def get_students_with_pagination(
        self, 
        params: EntityListParams,
        branch_id: Optional[UUID] = None,
    parent_phone: Optional[str] = None
    ) -> Tuple[List[Student], int]:
        """Get students with pagination and optional filters."""
        # Build base query
        query = select(Student)
        
        # Filter by branch if provided
        if branch_id:
            query = query.where(Student.branch_id == branch_id)
        
        # Filter by parent phone if provided (for parent access)
        if parent_phone:
            query = query.where(
                (Student.father_phone == parent_phone) | (Student.mother_phone == parent_phone)
            )
        
        # Add search filter if provided
        if params.search:
            search_term = f"%{params.search}%"
            query = query.where(
                (Student.name.ilike(search_term)) |
                (Student.father_phone.ilike(search_term)) |
                (Student.mother_phone.ilike(search_term))
            )
        
        # Get total count for pagination
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.session.execute(count_query)
        total = count_result.scalar()
        
        # Apply pagination and ordering
        query = query.order_by(Student.name)  # Order by student name
        query = query.offset((params.page - 1) * params.page_size)
        query = query.limit(params.page_size)
        
        # Execute query
        result = await self.session.execute(query)
        students = result.scalars().all()
        
        return students, total
    
    async def get_students_with_branch_filter(
        self, 
        params: EntityListParams,
        branch_id: Optional[UUID] = None,
        branch_ids_filter: Optional[List[UUID]] = None,
        parent_phone: Optional[str] = None,
        school_id: Optional[UUID] = None  # Optional school scoping
    ) -> Tuple[List[Student], int]:
        """Get students with pagination and optional filters, including branch IDs filter.
        
        Args:
            branch_ids_filter: If provided, filter students to only those in the specified branch IDs
            branch_id: Single branch ID filter (overridden by branch_ids_filter)
        
        Returns:
            Tuple of (students_list, total_count)
        """
        # Build base query
        query = select(Student)
        
        # Branch filtering - either single branch_id or list of branch_ids
        if branch_ids_filter is not None:
            query = query.where(Student.branch_id.in_(branch_ids_filter))
        elif branch_id:
            query = query.where(Student.branch_id == branch_id)

        # School filtering - restrict to a specific school when provided
        if school_id:
            query = query.where(Student.school_id == school_id)
        
        # Filter by parent phone if provided (for parent access)
        if parent_phone:
            query = query.where(
                (Student.father_phone == parent_phone) | (Student.mother_phone == parent_phone)
            )
        
        # Add search filter if provided
        if params.search:
            search_term = f"%{params.search}%"
            query = query.where(
                (Student.name.ilike(search_term)) |
                (Student.father_phone.ilike(search_term)) |
                (Student.mother_phone.ilike(search_term))
            )
        
        # Get total count for pagination
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.session.execute(count_query)
        total = count_result.scalar()
        
        # Apply pagination and ordering
        query = query.order_by(Student.name)  # Order by student name
        query = query.offset((params.page - 1) * params.page_size)
        query = query.limit(params.page_size)
        
        # Execute query
        result = await self.session.execute(query)
        students = result.scalars().all()
        
        return students, total
    
    async def update_student(
        self, 
        student_id: UUID, 
        student_data: StudentUpdate
    ) -> Optional[Student]:
        """Update a student, ensuring parent User accounts exist for any new phones."""
        student = await self.get_student_by_id(student_id)
        if not student:
            return None
        
        # Update fields that are provided
        update_data = student_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(student, field, value)
        
        student.updated_at = datetime.utcnow()
        
        try:
            # Auto-create parent User accounts for any new/changed phones
            parent_pairs = []
            if 'father_phone' in update_data and update_data['father_phone']:
                parent_pairs.append((
                    update_data['father_phone'],
                    update_data.get('father_name') or student.father_name or "Father"
                ))
            if 'mother_phone' in update_data and update_data['mother_phone']:
                parent_pairs.append((
                    update_data['mother_phone'],
                    update_data.get('mother_name') or student.mother_name or "Mother"
                ))

            for phone, name in parent_pairs:
                existing = await self.session.execute(
                    select(User).where(User.phone == phone)
                )
                if existing.scalar_one_or_none() is None:
                    parent_user = User(
                        name=name,
                        phone=phone,
                        role=UserRole.PARENT,
                        school_id=student.school_id,
                        is_active=True,
                    )
                    self.session.add(parent_user)

            await self.session.commit()
            await self.session.refresh(student)
            return student
            
        except IntegrityError:
            await self.session.rollback()
            return None
    
    async def delete_student(self, student_id: UUID) -> bool:
        """Delete a student.
        
        P0 FIX Issue 1.2: Also cleanup Rekognition faces to prevent orphaned faces.
        """
        student = await self.get_student_by_id(student_id)
        if not student:
            return False
        
        try:
            # P0 FIX Issue 1.2: Cleanup Rekognition faces before deleting student
            from app.core.settings import settings
            import boto3
            import logging
            
            logger = logging.getLogger(__name__)
            
            # Fetch all faces for this student
            from app.models.student import StudentFace
            from sqlalchemy import select
            
            result = await self.session.execute(
                select(StudentFace).where(StudentFace.student_id == student_id)
            )
            faces = result.scalars().all()
            
            # Delete faces from Rekognition collection
            if faces and settings.AWS_ACCESS_KEY_ID and settings.AWS_REKOGNITION_COLLECTION_ID:
                try:
                    rekognition = boto3.client(
                        "rekognition",
                        region_name=settings.AWS_REGION,
                        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
                    )
                    
                    face_ids = [face.face_id for face in faces]
                    if face_ids:
                        rekognition.delete_faces(
                            CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
                            FaceIds=face_ids
                        )
                        logger.info(f"Deleted {len(face_ids)} Rekognition faces for student {student_id}")
                except Exception as rek_error:
                    # Log error but don't fail the deletion
                    logger.warning(f"Failed to delete Rekognition faces for student {student_id}: {rek_error}")
            
            # Delete student (DB cascade will delete StudentFace records)
            await self.session.delete(student)
            await self.session.commit()
            return True
            
        except IntegrityError:
            await self.session.rollback()
            return False
    
    async def get_students_by_branch(self, branch_id: UUID) -> List[Student]:
        """Get all students for a branch."""
        result = await self.session.execute(
            select(Student)
            .where(Student.branch_id == branch_id)
            .order_by(Student.name)
        )
        return result.scalars().all()
    
    async def get_students_by_parent_phone(self, parent_phone: str) -> List[Student]:
        """Get all students for a parent (by phone number).
        
        Uses phone normalization to handle different formats (e.g., +919876543210 vs 9876543210).
        """
        from app.core.phone_utils import normalize_phone
        
        # Normalize the parent phone number for comparison
        normalized_parent_phone = normalize_phone(parent_phone)
        
        if not normalized_parent_phone:
            return []
        
        # Get all students and filter by normalized phone numbers
        result = await self.session.execute(
            select(Student).order_by(Student.name)
        )
        all_students = result.scalars().all()
        
        # Filter students whose father or mother phone matches (after normalization)
        matched_students = []
        for student in all_students:
            father_normalized = normalize_phone(student.father_phone)
            mother_normalized = normalize_phone(student.mother_phone)
            
            if (father_normalized == normalized_parent_phone or 
                mother_normalized == normalized_parent_phone):
                matched_students.append(student)
        
        return matched_students
    
    async def student_exists(self, student_id: UUID) -> bool:
        """Check if a student exists."""
        result = await self.session.execute(
            select(func.count(Student.id)).where(Student.id == student_id)
        )
        count = result.scalar() or 0
        return count > 0
    
    async def student_belongs_to_branch(self, student_id: UUID, branch_id: UUID) -> bool:
        """Check if a student belongs to a specific branch."""
        result = await self.session.execute(
            select(func.count(Student.id)).where(
                and_(Student.id == student_id, Student.branch_id == branch_id)
            )
        )
        count = result.scalar() or 0
        return count > 0
    
    async def student_belongs_to_parent(self, student_id: UUID, parent_phone: str) -> bool:
        """Check if a student belongs to a specific parent."""
        result = await self.session.execute(
            select(func.count(Student.id)).where(
                and_(
                    Student.id == student_id,
                    ((Student.father_phone == parent_phone) | (Student.mother_phone == parent_phone))
                )
            )
        )
        count = result.scalar() or 0
        return count > 0
    
    async def get_students_for_user_role(
        self, 
        user_branch_id: Optional[UUID], 
        user_phone: str,
        user_role: str,
        params: EntityListParams
    ) -> Tuple[List[Student], int]:
        """Get students based on user role and permissions.
        
        Note: This method is deprecated. Use get_students_with_branch_filter instead.
        """
        if user_role == 'owner':
            # Owners can see all students
            return await self.get_students_with_pagination(params)
        elif user_role == 'admin':
            # Admins can see all students
            return await self.get_students_with_pagination(params)
        elif user_role == 'branch_admin':
            # Branch admins can only see students in their assigned branches
            # This method doesn't support branch assignments, use get_students_with_branch_filter
            if user_branch_id:
                return await self.get_students_with_pagination(params, branch_id=user_branch_id)
            return [], 0
        elif user_role == 'teacher':
            # Teachers can only see students in their branch
            if user_branch_id:
                return await self.get_students_with_pagination(params, branch_id=user_branch_id)
            return [], 0
        elif user_role == 'parent':
            # Parents can only see their own children
            return await self.get_students_with_pagination(params, parent_phone=user_phone)
        else:
            return [], 0
    
    async def get_student_count_by_branch(self, branch_id: UUID) -> int:
        """Get the count of students in a branch."""
        result = await self.session.execute(
            select(func.count(Student.id)).where(Student.branch_id == branch_id)
        )
        return result.scalar() or 0
    
    async def search_students_by_name(
        self, 
        name_query: str, 
        branch_id: Optional[UUID] = None
    ) -> List[Student]:
        """Search students by name with optional branch filter."""
        query = select(Student)
        
        # Add name search
        search_term = f"%{name_query}%"
        query = query.where(Student.name.ilike(search_term))
        
        # Filter by branch if provided
        if branch_id:
            query = query.where(Student.branch_id == branch_id)
        
        # Order by name and limit results
        query = query.order_by(Student.name).limit(50)
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def get_students_by_age_range(
        self, 
        min_age: int, 
        max_age: int, 
        branch_id: Optional[UUID] = None
    ) -> List[Student]:
        """Get students within an age range."""
        from datetime import timedelta
        
        # Calculate date range for the age range
        today = datetime.utcnow()
        min_birth_date = today - timedelta(days=(max_age + 1) * 365)
        max_birth_date = today - timedelta(days=min_age * 365)
        
        query = select(Student).where(
            and_(
                Student.date_of_birth >= min_birth_date,
                Student.date_of_birth <= max_birth_date
            )
        )
        
        # Filter by branch if provided
        if branch_id:
            query = query.where(Student.branch_id == branch_id)
        
        query = query.order_by(Student.name)
        
        result = await self.session.execute(query)
        return result.scalars().all()
