"""Student management API endpoints."""

import math
from typing import Dict, Any
from uuid import UUID, uuid4

import boto3
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.core.permissions import EntityType, Action
from app.core.validation_helpers import ValidationHelper, create_consolidated_validator
from app.core.storage import storage, FileValidator
from app.core.settings import settings
from app.services.student_service import StudentService
from app.services.branch_service import BranchService
from app.services.school_class_service import SchoolClassService
from app.models.user import UserRole
from app.models.student import StudentFace
from app.schemas.entities import (
    StudentCreate,
    StudentUpdate,
    StudentResponse,
    StudentListResponse,
    EntityListParams,
    StudentFaceResponse,
)

# Create router
router = APIRouter(prefix="/students", tags=["students"])

# Consolidated validators for student entity
_student_create_validator = create_consolidated_validator(EntityType.STUDENT, Action.CREATE)
_student_list_validator = create_consolidated_validator(EntityType.STUDENT, Action.LIST)
_student_read_validator = create_consolidated_validator(EntityType.STUDENT, Action.READ)
_student_update_validator = create_consolidated_validator(EntityType.STUDENT, Action.UPDATE)
_student_delete_validator = create_consolidated_validator(EntityType.STUDENT, Action.DELETE)

async def _student_create_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_create_validator(current_user, session)

async def _student_list_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_list_validator(current_user, session)

async def _student_read_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_read_validator(current_user, session)

async def _student_update_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_update_validator(current_user, session)

async def _student_delete_context(current_user: Dict[str, Any] = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await _student_delete_validator(current_user, session)


# @router.post("/", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
# async def create_student(
#     student_data: StudentCreate,
#     user_context: Dict[str, Any] = Depends(_student_create_context),
#     current_user: Dict[str, Any] = Depends(get_current_user),
#     session: AsyncSession = Depends(get_session)
# ):
#     """
#     Create a new student.
    
#     **Requires:** Owner or Admin role
#     - **name**: Student name (2-255 chars)
#     - **date_of_birth**: Student's date of birth (cannot be in future)
#     - **parent_phone**: Parent's phone number (10-20 chars)
#     - **parent_email**: Optional parent email
#     - **emergency_contact_name**: Optional emergency contact name
#     - **emergency_contact_phone**: Optional emergency contact phone
#     - **medical_notes**: Optional medical notes (max 1000 chars)
#     - **branch_id**: ID of the branch this student belongs to
#     """
#     # user_context provided by dependency injection
    
#     # Verify branch exists
#     branch_service = BranchService(session)
#     branch = await branch_service.get_branch_by_id(student_data.branch_id)
    
#     if not branch:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="Branch not found"
#         )
    
#     # Validate user can create students in this branch
#     await ValidationHelper.validate_branch_access_for_role(
#         user_context, student_data.branch_id, session
#     )
    
#     # Create student
#     student_service = StudentService(session)
#     student = await student_service.create_student(student_data)
    
#     if not student:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail="Failed to create student."
#         )
    
#     return student


@router.post("/", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
async def create_student(
    student_data: StudentCreate,
    user_context: Dict[str, Any] = Depends(_student_create_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Create a new student.

    Permissions:
    - GLOBAL_ADMIN: Can create students for any branch
    - OWNER: Can only create students in branches of their own school
    - BRANCH_ADMIN / TEACHER: Can only create students in their assigned branch

    If the user is a TEACHER and no school_class_id is provided, the student will
    be created without a class. The teacher must explicitly assign a class.
    """
    # --- 1️⃣ Get branch_id based on user role ---
    branch_service = BranchService(session)

    # For teachers, get their assigned branch
    if current_user["role"] == UserRole.TEACHER:
        # Get teacher's assigned branches
        from app.services.branch_assignment_service import BranchAssignmentService
        branch_assignment_service = BranchAssignmentService(session)
        teacher_branches = await branch_assignment_service.get_user_assigned_branches(UUID(current_user["sub"]))
        
        if not teacher_branches:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Teacher is not assigned to any branch"
            )
        
        # If branch_id was provided, verify it matches teacher's branch
        if student_data.branch_id and student_data.branch_id != teacher_branches[0].id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only create students in your assigned branch"
            )
        
        # Use teacher's branch
        student_data.branch_id = teacher_branches[0].id

    # Now verify the branch exists
    branch = await branch_service.get_branch_by_id(student_data.branch_id)
    if not branch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found"
        )

    # --- 2️⃣ Set school_id from current user if not provided ---
    if not student_data.school_id and current_user.get("school_id"):
        student_data.school_id = UUID(current_user["school_id"])

    # --- 3️⃣ Validate school access (same as branch_create pattern) ---
    # Ensure OWNERs cannot create students in another school
    ValidationHelper.validate_same_school_access(
        current_user,
        branch.school_id,
        "students"
    )

    # --- 4️⃣ Validate branch access based on role ---
    await ValidationHelper.validate_branch_access_for_role(
        user_context,
        student_data.branch_id,
        session
    )

    # P0 FIX Issue 1.1: Validate Student-Branch-School Consistency
    # Ensure student.school_id matches branch.school_id to prevent data corruption
    if student_data.school_id and student_data.school_id != branch.school_id:
        raise HTTPException(
            status_code=400,
            detail="Student school_id must match the branch's school_id"
        )

    # --- 5️⃣ Handle class assignment validation ---
    if student_data.school_class_id:
        class_service = SchoolClassService(session)
        school_class = await class_service.get_class_by_id(student_data.school_class_id)
        
        if not school_class:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Class with ID {student_data.school_class_id} not found"
            )
        
        # Verify class belongs to the student's school
        if school_class.school_id != branch.school_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected class does not belong to the student's school"
            )
        
        # If teacher, also validate teacher has access to this class
        if current_user["role"] == UserRole.TEACHER:
            await ValidationHelper.validate_teacher_class_access(
                UUID(current_user["sub"]),
                student_data.school_class_id,
                session
            )

    # --- 6️⃣ Create student ---
    student_service = StudentService(session)
    student = await student_service.create_student(student_data)

    if not student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create student."
        )

    return student

# @router.get("/", response_model=StudentListResponse)
# async def list_students(
#     page: int = Query(1, ge=1, description="Page number"),
#     page_size: int = Query(20, ge=1, le=100, description="Items per page"),
#     search: str = Query(None, description="Search term"),
#     branch_id: UUID = Query(None, description="Filter by branch ID"),
#     user_context: Dict[str, Any] = Depends(_student_list_context),
#     current_user: Dict[str, Any] = Depends(get_current_user),
#     session: AsyncSession = Depends(get_session)
# ):
#     """
#     List students with pagination.
    
#     **Permissions:**
#     - **Owner**: Can see all students
#     - **Admin**: Can see all students
#     - **Branch Admin/Teacher**: Can see students in their branch
#     - **Parent**: Can see only their own children
#     """
#     # user_context provided by dependency injection
    
#     user_role = user_context["user_role"]
#     user_phone = user_context["user_phone"]
    
#     # Get filtered branch IDs using centralized helper
#     accessible_branch_ids = await ValidationHelper.get_user_filtered_branch_ids(
#         current_user, session, branch_id
#     )
    
#     # Determine filtering parameters
#     filtered_branch_id = None
#     branch_ids_filter = None
#     parent_phone_filter = None
    
#     # Handle role-specific filtering
#     if user_role == UserRole.PARENT:
#         parent_phone_filter = user_phone
    
#     if accessible_branch_ids is None:
#         # Unrestricted access (OWNER/GLOBAL_ADMIN)
#         filtered_branch_id = branch_id
#     elif not accessible_branch_ids:
#         # No access - return empty result
#         return StudentListResponse(
#             students=[], total=0, page=page, page_size=page_size, total_pages=0
#         )
#     elif len(accessible_branch_ids) == 1:
#         # Single branch access
#         filtered_branch_id = accessible_branch_ids[0] if not branch_id else branch_id
#     else:
#         # Multiple branch access (BRANCH_ADMIN)
#         if branch_id:
#             filtered_branch_id = branch_id
#         else:
#             branch_ids_filter = accessible_branch_ids
    
#     # Get students
#     student_service = StudentService(session)
#     params = EntityListParams(page=page, page_size=page_size, search=search)
#     students, total = await student_service.get_students_with_branch_filter(
#         params, filtered_branch_id, branch_ids_filter, parent_phone_filter
#     )
    
#     # Calculate pagination info
#     total_pages = math.ceil(total / page_size) if total > 0 else 1
    
#     return StudentListResponse(
#         students=students,
#         total=total,
#         page=page,
#         page_size=page_size,
#         total_pages=total_pages
#     )

@router.get("/", response_model=StudentListResponse)
async def list_students(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    branch_id: UUID = Query(None, description="Filter by branch ID"),
    school_id: UUID = Query(None, description="Filter by school ID"),
    user_context: Dict[str, Any] = Depends(_student_list_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    List students with pagination.

    **Permissions:**
    - **GLOBAL_ADMIN**: Can see students across all schools.
    - **OWNER**: Can only see students of their own school.
    - **BRANCH_ADMIN / TEACHER**: Can see students in their branch.
    - **PARENT**: Can see only their own children.
    """
    user_role = user_context["user_role"]
    user_phone = user_context["user_phone"]

    # --- 1️⃣ Derive effective school scope ---
    effective_school_id = await ValidationHelper.get_user_scoped_school_id(
        current_user,
        session,
        requested_school_id=school_id
    )

    # --- 2️⃣ Get Accessible Branches for this User ---
    accessible_branch_ids = await ValidationHelper.get_user_filtered_branch_ids(
        current_user, session, branch_id
    )

    # --- 3️⃣ Determine Filtering Strategy ---
    filtered_branch_id = None
    branch_ids_filter = None
    parent_phone_filter = None

    if user_role == UserRole.PARENT:
        parent_phone_filter = user_phone

    if accessible_branch_ids is None:
        # Unrestricted access (GLOBAL_ADMIN)
        filtered_branch_id = branch_id
    elif not accessible_branch_ids:
        # No accessible branches → return empty result
        return StudentListResponse(
            students=[], total=0, page=page, page_size=page_size, total_pages=0
        )
    elif len(accessible_branch_ids) == 1:
        # Single-branch access
        filtered_branch_id = branch_id or accessible_branch_ids[0]
    else:
        # Multi-branch access (e.g., Branch Admin with several branches)
        branch_ids_filter = (
            [branch_id] if branch_id else accessible_branch_ids
        )

    # --- 4️⃣ Fetch Students via Service ---
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)

    students, total = await student_service.get_students_with_branch_filter(
        params,
        filtered_branch_id,
        branch_ids_filter,
        parent_phone_filter,
        school_id=effective_school_id
    )

    # --- 5️⃣ Pagination Metadata ---
    total_pages = math.ceil(total / page_size) if total > 0 else 1

    return StudentListResponse(
        students=students,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{student_id}", response_model=StudentResponse)
async def get_student(
    student_id: UUID,
    user_context: Dict[str, Any] = Depends(_student_read_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get student by ID.
    
    **Permissions:**
    - **Owner**: Can view any student
    - **Admin**: Can view any student
    - **Branch Admin/Teacher**: Can view students in their branch
    - **Parent**: Can view only their own children
    """
    # user_context provided by dependency injection
    
    # Get student
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # Use centralized student access validation
    await ValidationHelper.validate_student_access(
        current_user, session, student.branch_id, (student.father_phone, student.mother_phone)
    )
    
    return student

@router.post("/{student_id}/faces/upload", response_model=StudentFaceResponse, status_code=status.HTTP_201_CREATED)
async def upload_student_face(
    student_id: UUID,
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Upload a face image for student recognition.
    
    P1 FIX: Now properly cleans up S3 file if Rekognition indexing fails.
    """
    import logging
    logger = logging.getLogger(__name__)
    
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )

    await ValidationHelper.validate_student_access(
        current_user, session, student.branch_id, (student.father_phone, student.mother_phone)
    )

    is_valid, error_msg = FileValidator.validate_file(file)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error_msg or "Invalid file"
        )

    folder = f"students_images/{student_id}"
    filename = None
    face_id = None
    
    collection_id = settings.AWS_REKOGNITION_COLLECTION_ID
    bucket_name = settings.S3_BUCKET_NAME

    if not collection_id or not bucket_name:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Face recognition is not configured"
        )
    
    rekognition = boto3.client(
        "rekognition",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    
    try:
        # Step 1: Save file to S3
        filename, url, file_size, mime_type = await storage.save_file(file, folder)
        s3_image_key = f"{folder}/{filename}"

        if mime_type and not mime_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only image files are allowed"
            )

        # Issue 1.2 FIX: Check for face uniqueness before indexing
        # Search for existing faces that match this image
        try:
            search_response = rekognition.search_faces_by_image(
                CollectionId=collection_id,
                Image={"S3Object": {"Bucket": bucket_name, "Name": s3_image_key}},
                FaceMatchThreshold=95.0,  # High threshold for deduplication
                MaxFaces=1
            )
            
            face_matches = search_response.get("FaceMatches", [])
            if face_matches:
                # Check if the matched face belongs to the same student
                matched_face_id = face_matches[0]["Face"]["FaceId"]
                matched_external_id = face_matches[0]["Face"].get("ExternalImageId", "")
                
                if matched_external_id == str(student_id):
                    logger.info(f"Face already indexed for student {student_id} (face_id: {matched_face_id})")
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This face is already registered for this student. Upload a different photo or continue with existing registration."
                    )
                else:
                    # Face matches a different student - this could be a sibling or error
                    logger.warning(f"Face matches different student {matched_external_id}, proceeding with indexing for {student_id}")
                    
        except rekognition.exceptions.InvalidParameterException:
            # No face detected in search - will fail at index step
            pass
        except Exception as search_err:
            # Search failed, proceed with indexing (better to have duplicate than fail upload)
            logger.warning(f"Face search failed, proceeding with indexing: {search_err}")

        # Step 2: Index face in Rekognition
        try:
            rekognition_response = rekognition.index_faces(
                CollectionId=collection_id,
                ExternalImageId=str(student_id),
                Image={
                    "S3Object": {
                        "Bucket": bucket_name,
                        "Name": s3_image_key,
                    }
                },
                MaxFaces=1,
                QualityFilter="AUTO",
                DetectionAttributes=[],
            )
        except Exception as rek_err:
            logger.error(f"Rekognition index_faces failed for student {student_id}: {rek_err}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to index face in recognition service"
            )

        face_records = rekognition_response.get("FaceRecords", [])
        if not face_records:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No face detected in image"
            )

        face_id = face_records[0]["Face"]["FaceId"]

        # Step 3: Save to database
        student_face = StudentFace(
            face_id=face_id,
            student_id=student_id,
            s3_image_key=s3_image_key,
            s3_image_url=url,
            is_active=True
        )

        session.add(student_face)
        try:
            await session.commit()
            await session.refresh(student_face)
        except IntegrityError:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to save student face (duplicate or constraint violation)"
            )

        return student_face
        
    except HTTPException:
        # P1 FIX: Cleanup S3 file on any HTTP exception (validation, Rekognition, DB failure)
        if filename:
            try:
                await storage.delete_file(filename, folder)
                logger.info(f"Cleaned up S3 file {folder}/{filename} after face upload failure")
            except Exception as cleanup_err:
                logger.warning(f"Failed to cleanup S3 file {folder}/{filename}: {cleanup_err}")
        
        # Also cleanup Rekognition face if it was indexed
        if face_id:
            try:
                rekognition.delete_faces(CollectionId=collection_id, FaceIds=[face_id])
                logger.info(f"Cleaned up Rekognition face {face_id} after DB failure")
            except Exception as rek_cleanup_err:
                logger.warning(f"Failed to cleanup Rekognition face {face_id}: {rek_cleanup_err}")
        
        raise
    
    except Exception as e:
        # P1 FIX: Cleanup S3 file on any unexpected exception
        logger.error(f"Unexpected error in face upload for student {student_id}: {e}")
        if filename:
            try:
                await storage.delete_file(filename, folder)
            except Exception:
                pass
        if face_id:
            try:
                rekognition.delete_faces(CollectionId=collection_id, FaceIds=[face_id])
            except Exception:
                pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during face upload"
        )


@router.put("/{student_id}", response_model=StudentResponse)
async def update_student(
    student_id: UUID,
    student_data: StudentUpdate,
    user_context: Dict[str, Any] = Depends(_student_update_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Update a student.
    
    **Requires:** Owner or Admin role
    - Updates only provided fields
    - **name**: Student name (2-255 chars)
    - **date_of_birth**: Student's date of birth
    - **parent_phone**: Parent's phone number (10-20 chars)
    - **parent_email**: Optional parent email
    - **emergency_contact_name**: Optional emergency contact name
    - **emergency_contact_phone**: Optional emergency contact phone
    - **medical_notes**: Optional medical notes
    """
    # user_context provided by dependency injection
    
    # Get student first to check access
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # Validate user can access and update this student
    await ValidationHelper.validate_student_access(
        current_user, session, student.branch_id, (student.father_phone, student.mother_phone)
    )
    
    # Validate school_class_id if provided
    if student_data.school_class_id:
        class_service = SchoolClassService(session)
        school_class = await class_service.get_class_by_id(student_data.school_class_id)
        
        if not school_class:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Class with ID {student_data.school_class_id} not found"
            )
        
        # Verify class belongs to student's school
        if school_class.school_id != student.school_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected class does not belong to the student's school"
            )
    
    # Update student
    updated_student = await student_service.update_student(student_id, student_data)
    
    if not updated_student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to update student"
        )
    
    return updated_student


@router.delete("/{student_id}")
async def delete_student(
    student_id: UUID,
    user_context: Dict[str, Any] = Depends(_student_delete_context),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Delete a student.
    
    **Requires:** Owner role
    """
    # user_context provided by dependency injection
    
    # Get student to check access before deletion
    student_service = StudentService(session)
    student = await student_service.get_student_by_id(student_id)
    
    if not student:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    # Validate user can access this student
    await ValidationHelper.validate_student_access(
        current_user, session, student.branch_id, (student.father_phone, student.mother_phone)
    )
    
    # Delete student
    student_service = StudentService(session)
    success = await student_service.delete_student(student_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found"
        )
    
    return {"message": "Student deleted successfully"}


@router.get("/my-children/")
async def get_my_children(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    search: str = Query(None, description="Search term"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Get children for the current parent user.
    
    **Requires:** Parent role
    This is a convenience endpoint for parents to easily get their children.
    """
    user_role = UserRole(current_user["role"])
    user_phone = current_user.get("phone")
    
    # Only parents can use this endpoint
    if user_role != UserRole.PARENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only available for parents"
        )
    
    # Get children by parent phone (match either father or mother)
    student_service = StudentService(session)
    params = EntityListParams(page=page, page_size=page_size, search=search)
    students, total = await student_service.get_students_with_pagination(
        params, None, user_phone  # Filter by parent phone (father or mother)
    )
    
    # Calculate pagination info
    total_pages = math.ceil(total / page_size) if total > 0 else 1
    
    return {
        "parent_phone": user_phone,
        "children": [
            {
                "id": student.id,
                "name": student.name,
                "date_of_birth": student.date_of_birth,
                "gender": student.gender,
                "father_name": student.father_name,
                "father_phone": student.father_phone,
                "mother_name": student.mother_name,
                "mother_phone": student.mother_phone,
                "medical_notes": student.medical_notes,
                "branch_id": student.branch_id,
                "school_id": student.school_id,
                "created_at": student.created_at,
                "updated_at": student.updated_at
            }
            for student in students
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages
    }
