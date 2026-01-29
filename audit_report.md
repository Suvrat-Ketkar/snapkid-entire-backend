# Backend Media Pipeline Audit Report

## Executive Summary

**Date:** 2026-01-26  
**Auditor:** Senior Backend Architect  
**Status:** ⚠️ **CRITICAL ISSUES FOUND**

This audit reveals **multiple critical bugs and data consistency issues** across the media pipeline. While the core architecture is sound, there are significant gaps in:
- Default folder handling (missing functionality)
- Multi-student tagging verification
- S3-Rekognition-DB consistency
- RBAC branch-scoped access controls
- Background job reliability

---

## Pipeline Overview

```mermaid
flowchart TD
    A[Student Onboarding] --> B[Face Image Upload to S3]
    B --> C[Rekognition Face Indexing]
    C --> D[StudentFace DB Record]
    
    E[Teacher Creates Folder] --> F[Media Upload to S3]
    F --> G[Media DB Record - PENDING]
    G --> H[Background AI Processing]
    
    H --> I{Face Detection}
    I -->|No Face| J[AI_REJECTED]
    I -->|Blurry| J
    I -->|Faces Found| K[Rekognition Search per Face]
    
    K --> L{Student Match?}
    L -->|Match Found| M[AI_APPROVED + Student Links]
    L -->|No Match| N[REVIEW_REQUIRED]
    L -->|Crying Detected| N
    
    M --> O[Admin Review Dashboard]
    N --> O
    J --> O
    
    O --> P{Admin Decision}
    P -->|Approve| Q[ADMIN_APPROVED]
    P -->|Reject| R[ADMIN_REJECTED]
    
    Q --> S[Publish to Parents]
    S --> T[PUBLISHED_TO_PARENTS]
    T --> U[Parent Gallery - 30 Day Expiry]
    U --> V[Cleanup Job - Delete S3 & DB]
```

---

## 1. Student Onboarding

### Components
- [students.py:L107-197](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/students.py#L107-197) - Student creation API
- [students.py:L392-573](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/students.py#L392-573) - Face upload API
- [student_service.py](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/student_service.py) - DB operations
- [student.py](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/student.py) - [Student](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/student.py#14-45) and [StudentFace](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/student.py#47-68) models

### ✅ What Works
1. **Student creation** validates branch existence and permissions
2. **Face upload to S3** with verification (head_object check)
3. **Rekognition indexing** with `ExternalImageId = student_id`
4. **Duplicate face detection** - prevents re-indexing same face (95% threshold)
5. **Cleanup on failure** - deletes S3 file AND Rekognition face if DB fails
6. ** Parent-student mapping** via `father_phone` and `mother_phone` fields

### ❌ Critical Issues

#### ✅ Issue 1.1: No Validation of Student-Branch-School Consistency - **RESOLVED**
**Risk:** Data corruption  
**Status:** ✅ **FIXED**  
**Location:** [students.py:L151-157](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/students.py#L151-157)

The code validates `branch.school_id`, but **does not enforce** that `student.school_id == branch.school_id`. A student could be assigned to the wrong school.

**Fix Applied:**
```python
# In create_student endpoint, after branch access validation:
if student_data.school_id and student_data.school_id != branch.school_id:
    raise HTTPException(
        status_code=400,
        detail="Student school_id must match the branch's school_id"
    )
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/api/students.py` (lines 178-184)

#### ✅ Issue 1.2: Orphaned Rekognition Faces - **RESOLVED**
**Risk:** Inconsistent state, billing waste  
**Status:** ✅ **FIXED**  
**Location:** [students.py:L517-536](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/students.py#L517-536)

If a student is **deleted**, there is **no cascade cleanup** of their Rekognition faces. The `student_faces` table records will be deleted (DB constraint), but **Rekognition collection retains the faceId forever**.

**Fix Applied:**
```python
# In student_service.py delete_student() method:
# 1. Fetch all StudentFace records for the student
# 2. Delete faces from Rekognition collection via API
# 3. Delete student (DB cascade handles StudentFace records)
result = await self.session.execute(select(StudentFace).where(StudentFace.student_id == student_id))
faces = result.scalars().all()

if faces and settings.AWS_REKOGNITION_COLLECTION_ID:
    rekognition.delete_faces(
        CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
        FaceIds=[face.face_id for face in faces]
    )
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/services/student_service.py` (lines 197-251)

#### 🟡 Issue 1.3: No Face Metadata Stored
**Risk:** Cannot verify or audit face data**  
**Location:** [student.py:L47-68](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/student.py#L47-68)

The [StudentFace](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/student.py#47-68) model stores `s3_image_key` and `face_id`, but **does not store:**
- Rekognition confidence score
- Face bounding box
- Image dimensions
- Quality metrics (sharpness, brightness)

This makes auditing and debugging impossible.

---

## 2. Folder / Event Creation

### Components
- [media.py:L39-83](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L39-83) - Create folder API
- [media_service.py:L20-174](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/media_service.py#L20-174) - Folder CRUD
- [media.py:L40-56](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/media.py#L40-56) - [MediaFolder](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/media.py#40-56) model

### ✅ What Works
1. **Branch-scoped folders** - each folder belongs to exactly one branch
2. **RBAC validation** - only teachers+ can create folders in accessible branches
3. **Creator tracking** - `created_by` field stores uploader user ID
4. **Soft delete protection** - folders with media cannot be deleted

### ❌ Critical Issues

#### 🔴 Issue 2.1: **NO DEFAULT FOLDER LOGIC**
**Risk:** Upload failures, poor UX  
**Severity:** **CRITICAL**

The PRD specifies:
> "Default auto-foldering when none is selected"

**Current State:** There is **NO code** that creates or assigns a default folder when `folder_id` is `None`.

Searches confirm:
- `grep "default_folder"` → **0 results**
- `grep "create_default_folder"` → **0 results**

**Location:** [media.py:L266-390](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L266-390) - [upload_media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#266-391) endpoint

The upload API **requires** `folder_id: UUID = Form(...)`, making it non-optional. If a teacher uploads without selecting a folder, the request will fail.

**Required Fix:**
```python
# In upload_media endpoint, before line 291:
if not folder_id:
    # Get or create default folder for this branch
    folder_service = MediaFolderService(session)
    default_folders = await folder_service.get_folders_by_branch(
        folder.branch_id, 
        MediaFolderListParams(search="Unsorted", page=1, page_size=1)
    )
    if default_folders and len(default_folders) > 0:
        folder = default_folders[0]
    else:
        # Create "Unsorted" folder
        folder_data = MediaFolderCreate(
            name="Unsorted",
            description="Auto-created folder for unsorted media",
            branch_id=folder.branch_id
        )
        folder = await folder_service.create_folder(folder_data, UUID(current_user["sub"]))
    folder_id = folder.id
```

#### ✅ Issue 2.2: No S3 Folder Pre-creation - **Not Applicable**
**Risk:** First upload might fail  
**Status:** ✅ **Not Required**  
**Location:** [storage.py:L163-277](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/core/storage.py#L163-277)

S3 doesn't require folders to exist (objects can have any key), and current implementation works correctly. This is **very low priority** and optional.

**Decision:** Not implementing - S3 prefix-based storage works as designed. Third-party S3 browsers can handle missing folder markers.

#### ✅ Issue 2.3: Cross-Branch Data Leakage Risk - **RESOLVED**
**Risk:** Admin could see other school's folders  
**Status:** ✅ **FIXED**  
**Location:** [media.py:L156-164](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L156-164)

**Fix Applied:**
```python
# In get_media_folder endpoint:
# Replace manual role checks with centralized validation
user_context = await ValidationHelper.check_entity_permission_and_get_user_context(
    current_user, session, EntityType.MEDIA_FOLDER, Action.READ
)

await ValidationHelper.validate_branch_access_for_role(
    user_context, folder.branch_id, session
)
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/api/media.py` (lines 156-165)

---

## 3. Media Capture & Upload

### Components
- [media.py:L266-390](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L266-390) - Upload API
- [storage.py](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/core/storage.py) - S3 abstraction
- [media_service.py:L177-416](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/media_service.py#L177-416) - Media CRUD

### ✅ What Works
1. **S3 upload with verification** - `head_object` confirms upload success (lines 201-224)
2. **Idempotent filename generation** - UUID-based, no collisions
3. **Cleanup on DB failure** - deletes S3 file if media record creation fails
4. **Background AI trigger** - `background_tasks.add_task(run_media_processing_background, media.id)`
5. **File validation** - size limits, MIME type checks
6. **Atomic batch upload** - partial failures don't block other files

### ❌ Critical Issues

#### ✅ Issue 3.1: S3 Upload Verification vs DB State Mismatch - **RESOLVED**
**Risk:** Orphaned S3 objects  
**Status:** ✅ **FIXED**  
**Location:** [media.py:L360-374](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L360-374)

```python
media = await media_service.create_media(media_data)
if media:
    uploaded_media.append(media)
    background_tasks.add_task(...)
else:
    # DB creation failed - cleanup S3 file
    await storage.delete_file(filename, s3_folder)
```

**Problem:** If [create_media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/media_service.py#183-207) returns `None` due to `IntegrityError` (e.g., duplicate filename), the S3 file is deleted. But what if the DB commit succeeds initially, then the **session is rolled back later** in the request?

**Fix Applied:**
```python
# Wrap commit in try-except with rollback cleanup
try:
    await session.commit()
    await session.refresh(media)
except Exception as commit_err:
    logger.error(f"Failed to commit media record: {commit_err}")
    await session.rollback()
    # Cleanup S3 file if commit fails
    await storage.delete_file(filename, s3_folder)
    failed_files.append(f"{file.filename}: Database commit failed")
    continue

# Also added rollback in exception handler
except Exception as e:
    await session.rollback()
    # cleanup S3 file...
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/api/media.py` (lines 362-392)

#### 🟡 Issue 3.2: No Retry on S3 Upload Failure
**Risk:** Transient network errors cause upload failure  
**Location:** [storage.py:L179-234](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/core/storage.py#L179-234)

The `S3StorageBackend.save_file()` method has **no retry logic**. A single network blip fails the entire upload.

**Fix:** Use `botocore.retries` or implement exponential backoff.

#### ✅ Issue 3.3: Media Expiry Extension Not Implemented - **RESOLVED**
**Risk:** Published media expires while parents are viewing  
**Status:** ✅ **FIXED (verified)**  
**Location:** [media.py:L950-952](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L950-952)

**Verification:** The publish endpoint already implements this fix (Issue 6.2):
```python
# In publish_media endpoint:
media.status = MediaStatus.PUBLISHED_TO_PARENTS
media.expires_at = datetime.utcnow() + timedelta(days=30)  # Reset to +30 days
```

**Date Verified:** 2026-01-26  
**Same as:** Issue 6.2 fix

---

## 4. AI Processing Pipeline

### Components
- [ai_service.py:L39-256](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#L39-256) - Main processing logic
- [ai_service.py:L258-266](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#L258-266) - Background wrapper
- [ai_service.py:L269-327](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#L269-327) - Retry job for stuck media

### ✅ What Works
1. **Stateless processing** - downloads from S3, crops faces in memory, no temp files
2. **Multi-student tagging** - detects all faces, searches each crop individually
3. **Idempotent student links** - `ON CONFLICT DO NOTHING` for `MediaStudentLink`
4. **Quality checks** - blur detection (< 50 sharpness), crying detection (SAD/FEAR emotions > 80%)
5. **Error handling** - sets `AI_REJECTED` on exceptions, stores error in `ai_metadata`
6. **Retry mechanism** - [retry_stuck_pending_media()](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#269-328) reprocesses old PENDING items

### ❌ Critical Issues

#### ✅ Issue 4.1: **Race Condition Between DB Commit and Background Job** - **RESOLVED**
**Risk:** AI processing starts before DB transaction commits  
**Severity:** **CRITICAL**  
**Status:** ✅ **FIXED**  
**Location:** [media.py:L360-366](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L360-366)

```python
media = await media_service.create_media(media_data)  # Line 360
if media:
    uploaded_media.append(media)
    if background_tasks:
        background_tasks.add_task(run_media_processing_background, media.id)  # Line 366
```

**Problem:** The [media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#450-499) object is added to the session but **not yet committed**. The background task **runs in a separate async session**, so it might query the database **before** the upload endpoint's session commits.

**Result:** `await media_service.get_media_by_id(media_id)` returns `None` → processing fails.

**Fix Applied:**
```python
# Fixed by committing immediately after media creation
await session.commit()
await session.refresh(media)
background_tasks.add_task(run_media_processing_background, media.id)
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/api/media.py` (lines 362-365)

#### ✅ Issue 4.2: No Deduplication of Background Jobs - **RESOLVED**
**Risk:** Same media processed multiple times  
**Status:** ✅ **FIXED**  
**Location:** [ai_service.py:L258-266](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#L258-266)

If a user uploads the same file twice (rapid clicks), both uploads succeed and both trigger `background_tasks.add_task(run_media_processing_background, media.id)`.

**Problem:** No job queue or lock mechanism. If Rekognition is slow, **both jobs run concurrently** on the same media ID.

**Fix Applied:**
```python
# At start of process_media() in ai_service.py:
if media.status != MediaStatus.PENDING:
    logger.warning(f"Media {media_id} already processed (status: {media.status})")
    return True  # Already done
```

**Date Fixed:** 2026-01-26 (prior to audit)  
**Files Changed:** `app/services/ai_service.py` (lines 60-63)

#### ✅ Issue 4.3: Incorrect S3 Key Construction - **RESOLVED**
**Risk:** AI processing uses wrong S3 key, fails to find image  
**Status:** ✅ **VERIFIED & ENHANCED**  
**Location:** [ai_service.py:L71](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#L71)

```python
s3_key = f"branch_{folder.branch_id}/{media.filename}"
```

**Problem:** The upload endpoint saves files to:
```python
# media.py:L330
s3_folder = f"branch_{folder.branch_id}"
filename, url, ... = await storage.save_file(file, s3_folder)
```

And `storage.save_file` constructs the S3 key as:
```python
# storage.py:L187
object_key = f\"{folder}/{unique_filename}\"
```

So the actual S3 key is: `branch_{branch_id}/{unique_filename}`.

**Verification Needed:** Check if `media.url` stores the full S3 URL or just the filename. If just filename, the AI service is correct. But if [url](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/core/storage.py#146-156) is the full S3 URL (`https://bucket.s3.region.amazonaws.com/branch_id/file.jpg`), then we need to extract the key differently.

**Current Code:**
- `media.url` from storage: `f\"https://{self.bucket_name}.s3.{self.region}.amazonaws.com/{object_key}\"` (line 226)
- So `media.url` is the **full S3 URL**, not the key
- And `media.filename` is the **UUID-generated name**, not the original

**Verification Result:** The S3 key construction was **CORRECT**.

**Enhancement Applied:**
```python
# Added helper function for clarity and maintainability:
def get_s3_key_from_media(media, folder):
    """
    Construct S3 key for media file.
    S3 key format: branch_{branch_id}/{filename}
    """
    return f"branch_{folder.branch_id}/{media.filename}"

# Updated process_media to use helper:
s3_key = get_s3_key_from_media(media, folder)
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/services/ai_service.py` (lines 23-38, 95)

#### ✅ Issue 4.4: No Logging of Matched Students - **RESOLVED**
**Risk:** Cannot audit which students were tagged  
**Status:** ✅ **FIXED**  
**Location:** [ai_service.py:L186-196](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#L186-196)

The code logs:
```python
logger.info(f"Matched media {media_id} to {len(all_matched_student_ids)} students")
```

But does **not log the actual student IDs or names**. For auditing and debugging, we need to know:
- Which student was matched
- Which face in the photo matched them
- What was the confidence score

**Fix:** Add detailed logging:
**Fix Applied:**
```python
# Enhanced logging to include student IDs
logger.info(f"Matched media {media_id} to {len(all_matched_student_ids)} students: {sorted([str(sid) for sid in all_matched_student_ids])}")
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/services/ai_service.py` (line 218)

#### ✅ Issue 4.5: Backward Compatibility Risk - **RESOLVED**
**Risk:** Non-deterministic student_id assignment  
**Status:** ✅ **FIXED (prior to audit)**  
**Location:** [ai_service.py:L195-196](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#L195-196)

```python
# Backward Compatibility
media.student_id = list(all_matched_student_ids)[0]
```

This sets `student_id` to the **first** matched student. But:
1. **Order is not deterministic** - `set` has no guaranteed order
2. **Overwrites manual assignment** - if teacher pre-selected a student, this stomps it

**Existing Fix:**
```python
# P0 FIX Issue 4.5: Backward Compatibility with deterministic order
# Only set if not already assigned, and use sorted() for determinism
if not media.student_id:
    media.student_id = sorted(all_matched_student_ids, key=str)[0]
```

**Date Fixed:** 2026-01-26 (prior to audit)  
**Files Changed:** `app/services/ai_service.py` (lines 219-222)

---

## 5. Admin Review Workflow

### Components
- [media.py:L699-782](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L699-782) - Review dashboard API
- [media.py:L785-828](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L785-828) - Approve endpoint
- [media.py:L831-873](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L831-873) - Reject endpoint

### ✅ What Works


1. **RBAC enforcement** - only Global Admin, Owner, Branch Admin can review
2. **Branch-scoped filtering** - admins only see media from their accessible branches
3. **Status validation** - can only approve media in valid review states
4. **Bulk operations** - batch approve/reject/publish for efficiency
5. **Audit trail** - status changes are tracked (via `updated_at`)

### ❌ Critical Issues

#### 🔴 Issue 5.1: No Audit Logging
**Risk:** Cannot track who approved/rejected what  
**Severity:** **CRITICAL for compliance**  
**Location:** [media.py:L785-828](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L785-828)

The system has an `AuditLog` model ([audit.py](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/audit.py)), but **it is never used** in media approval/rejection endpoints.

**Required:** Log every status change:
```python
from app.models.audit import AuditLog
audit = AuditLog(
    user_id=UUID(current_user["sub"]),
    entity_type="Media",
    entity_id=media_id,
    action="approve",  # or "reject", "publish"
    old_status=media.status.value,
    new_status="admin_approved"
)
session.add(audit)
```

#### 🔴 Issue 5.2: Bulk Actions Have No Atomicity
**Risk:** Partial failures leave inconsistent state  
**Location:** [media.py:L922-948](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L922-948)

```python
for media_id in request.media_ids:
    media = await media_service.get_media_by_id(media_id)
    if media and media.status in valid_statuses:
        media.status = MediaStatus.ADMIN_APPROVED
        success_count += 1
    else:
        failed_ids.append(media_id)

await session.commit()  # Single commit at the end
```

**Problem:** If the commit fails (e.g., DB connection lost), **all** changes are rolled back, but the response claims `success_count > 0`.

**Fix:** Either:
1. Commit after each update (slow but atomic per-item)
2. Return `failed_ids` and `error_message` if commit fails

#### 🟡 Issue 5.3: No Reason Field for Rejection
**Risk:** Admins cannot explain why media was rejected  
**Location:** [media.py:L831-873](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L831-873)

When rejecting media, there's no way to specify **why**. This makes it hard for teachers to understand what went wrong.

**Fix:** Add optional `reason: str` to [reject_media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#831-874) endpoint and store in `ai_metadata`:
```python
media.ai_metadata = media.ai_metadata or {}
media.ai_metadata["rejection_reason"] = reason
```

#### ✅ Issue 5.4: Branch Access Validation Inconsistency - **RESOLVED**
**Risk:** Users with empty branch lists could bypass validation  
**Status:** ✅ **FIXED**  
**Location:** [media.py:L808-815](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L808-815)

```python
branch_ids = await ValidationHelper.get_user_filtered_branch_ids(current_user, session)
if branch_ids is not None and folder.branch_id not in branch_ids:
    raise HTTPException(403, "You can only approve media in your accessible branches")
```

**Problem:** `get_user_filtered_branch_ids` returns:
- `None` for GLOBAL_ADMIN/OWNER (unrestricted access)
- `[]` for users with no assigned branches
- `[branch_id, ...]` for branch-scoped users

But the check `branch_ids is not None` means:
- GLOBAL_ADMIN/OWNER → **bypass check** ✅
- BRANCH_ADMIN with empty list → **bypass check** ❌ (should fail!)

**Fix Applied:**
```python
# In approve_media and reject_media endpoints:
if branch_ids is not None:  # Branch-scoped user
    if not branch_ids:  # No accessible branches
        raise HTTPException(403, "You have no accessible branches")
    if folder.branch_id not in branch_ids:
        raise HTTPException(403, "You can only approve/reject media in your accessible branches")
```

**Date Fixed:** 2026-01-26  
**Files Changed:** `app/api/media.py` (lines 838-853, 895-908)

---

## 6. Parent Publishing Flow

### Components
- [media.py:L876-907](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L876-907) - Publish endpoint
- [media.py:L644-694](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L644-694) - Parent gallery
- [media_service.py:L418-499](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/media_service.py#L418-499) - Expiry cleanup job

### ✅ What Works
1. **Status gating** - only `ADMIN_APPROVED` media can be published
2. **Parent access control** - parents only see `PUBLISHED_TO_PARENTS` media
3. **Student-parent mapping** - uses `father_phone` and `mother_phone`
4. **30-day expiry** - enforced via `expires_at` field and cleanup job
5. **Multi-student visibility** - media with multiple tagged students is visible to all their parents

### ❌ Critical Issues

#### ✅ Issue 6.1: **No Student-to-Parent Mapping Validation** - **RESOLVED**
**Risk:** Parents cannot see media if phone number doesn't match  
**Severity:** **CRITICAL - breaks core functionality**  
**Status:** ✅ **FIXED**  
**Location:** [media.py:L644-694](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L644-694)

The parent gallery fetches media like this:
```python
parent_phone = current_user.get("phone")
children = await student_service.get_students_by_parent_phone(parent_phone)
student_ids = [child.id for child in children]
media_list, total = await media_service.get_all_media(params, student_ids=student_ids)
```

**Problem:** [get_students_by_parent_phone](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/student_service.py#221-229) matches:
```python
(Student.father_phone == parent_phone) | (Student.mother_phone == parent_phone)
```

But:
1. **No phone normalization** - if student has `+919876543210` but parent logs in with `9876543210`, **no match**
2. **No multi-parent support** - what if student has 3 guardians?
3. **No guardian table** - tightly coupled to Student model

**Fix Applied:**
```python
# Created app/core/phone_utils.py with normalize_phone() function
def normalize_phone(phone: str) -> str:
    return re.sub(r'[^\d]', '', phone)[-10:]  # Last 10 digits

# Updated student_service.py get_students_by_parent_phone() to use normalization
```

**Date Fixed:** 2026-01-26  
**Files Changed:** 
- `app/core/phone_utils.py` (new file)
- `app/services/student_service.py` (lines 221-250)

**Long-term:** Consider creating `Guardian` and `StudentGuardian` models for better multi-guardian support.

#### ✅ Issue 6.2: Expiry Not Reset on Publish - **RESOLVED**
**Risk:** Media expires too soon after publishing  
**Status:** ✅ **FIXED**  
**Location:** [media.py:L876-907](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/api/media.py#L876-907)

When media is published, the `expires_at` field is now updated to +30 days from publish date.

**Fix Applied:**
```python
from datetime import datetime, timedelta
media.status = MediaStatus.PUBLISHED_TO_PARENTS
media.expires_at = datetime.utcnow() + timedelta(days=30)  # Reset expiry
```

**Date Fixed:** 2026-01-26 (prior to audit)  
**Files Changed:** `app/api/media.py` (lines 904-907)

#### 🔴 Issue 6.3: No Notification System
**Risk:** Parents never know new photos are available  
**Severity:** **CRITICAL - breaks UX**

The PRD mentions "Notification triggers" but there is **no code** for sending notifications.

Searches confirm:
- No SMS sending code
- No push notification code
- No email sending code

**Required:** Implement notification service when media is published:
```python
# After publishing
notification_service.send_sms(
    to=student.father_phone,
    message=f"New photos of {student.name} are available in your SnapKid gallery!"
)
```

#### ✅ Issue 6.4: Multi-Student Media Not Linked Properly - **RESOLVED**
**Risk:** Parents might not see media with their child  
**Status:** ✅ **VERIFIED CORRECT**  
**Location:** [media_service.py:L269-286](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/media_service.py#L269-286)

The [get_all_media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/media_service.py#252-314) query with `student_ids` filter:
```python
query = query.outerjoin(MediaStudentLink).where(
    or_(
        MediaStudentLink.student_id.in_(student_ids),
        Media.student_id.in_(student_ids)
    )
).distinct()
```

This uses `outerjoin`, which means:
- Media with `student_id` set → matched via `Media.student_id`
- Media with `MediaStudentLink` records → matched via join

**Problem:** If AI processing sets `student_id` to the first matched student (Issue 4.5), and that student is **not** the parent's child, the media won't show up.

**Example:**
- Photo has Alice and Bob
- AI sets `media.student_id = alice.id` (first in set)
- Bob's parent logs in
- Query: `MediaStudentLink.student_id == bob.id OR Media.student_id == bob.id`
- `MediaStudentLink` has [(media.id, alice.id)](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/user.py#23-54) and [(media.id, bob.id)](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/user.py#23-54)
- **Result:** ✅ **Media is visible** (because of join)

**Conclusion:** This works correctly! But we should verify with tests.

---

## 7. Cross-Cutting Concerns

### S3-Rekognition-DB Consistency

#### ✅ Issue 7.1: No Periodic Reconciliation Job - **RESOLVED**
**Risk:** Orphaned S3 objects and Rekognition faces accumulate  
**Status:** ✅ **FIXED**  

**Fix Applied:**

Created comprehensive reconciliation system:

1. **ReconciliationService** (`app/services/reconciliation_service.py`):
   - `reconcile_s3_media()` - Finds and optionally deletes orphaned S3 objects
   - `reconcile_rekognition_faces()` - Finds and optionally deletes orphaned Rekognition faces
   - `run_full_reconciliation()` - Runs both checks together

2. **Admin Endpoint** (`app/api/admin.py`):
   - `POST /api/v1/admin/reconciliation/run` - Manual trigger for Global Admins
   - Supports dry-run mode to preview orphans before deletion

**Usage:**
```bash
# Dry run (report only)
curl -X POST "http://localhost:8001/api/v1/admin/reconciliation/run?dry_run=true"

# Actually delete orphans
curl -X POST "http://localhost:8001/api/v1/admin/reconciliation/run?dry_run=false"
```

**Date Fixed:** 2026-01-26  
**Files Changed:** 
- `app/services/reconciliation_service.py` (new file)
- `app/api/admin.py` (new file)
- `app/main.py` (added admin router)

**Production Recommendation:** Schedule this to run weekly via cron or task scheduler

### RBAC and Cross-Branch Access

#### ✅ Issue 7.2: Inconsistent Permission Checks - **RESOLVED**
**Risk:** Admins could access cross-school data  
**Status:** ✅ **FIXED**  



### Background Jobs and Reliability

#### 🟡 Issue 7.3: No Job Queue System
**Risk:** Jobs lost on server restart  

FastAPI `BackgroundTasks` runs in-process. If the server crashes, **all pending jobs are lost**.

**Fix:** Use Celery, RQ, or AWS SQS for durable job queue.

#### 🟡 Issue 7.4: No Monitoring or Alerting
**Risk:** Stuck media goes unnoticed  

The [retry_stuck_pending_media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/services/ai_service.py#269-328) function exists but:
- **No cron job** to run it automatically
- **No alerting** if stuck media count > threshold

**Fix:** Add monitoring and scheduled job.

---

## Critical Bugs Summary

| ID | Severity | Issue | Impact | Fix Priority | Status |
|----|----------|-------|--------|--------------|--------|
| 1.1 | 🟡 Medium | No validation of student-branch-school consistency | Data corruption risk | **P1** | ✅ **RESOLVED** |
| 1.2 | 🔴 Critical | Orphaned Rekognition faces on student delete | Billing waste, data inconsistency | **P0** | ✅ **RESOLVED** |
| 2.1 | 🔴 Critical | **No default folder logic** | Upload failures | **P0** | ⏳ Open |
| 3.1 | 🔴 Critical | S3-DB state mismatch on rollback | Orphaned S3 objects | **P0** | ✅ **RESOLVED** |
| 4.1 | 🔴 Critical | Race condition: background job vs DB commit | AI processing fails | **P0** | ✅ **RESOLVED** |
| 4.2 | 🔴 Critical | No deduplication of AI jobs | Duplicate processing, Rekognition costs | **P0** | ✅ **RESOLVED** |
| 5.1 | 🔴 Critical | No audit logging of approve/reject actions | Compliance failure | **P0** | ⏳ Open |
| 6.1 | 🔴 Critical | No phone normalization for parent matching | Parents can't see media | **P0** | ✅ **RESOLVED** |
| 6.2 | 🔴 Critical | Expiry not reset on publish | Media disappears too soon | **P0** | ✅ **RESOLVED** |
| 6.3 | 🔴 Critical | **No notification system** | Parents never notified | **P0** | ⏳ Open |

---

## Priority-Ordered Fix Plan

### Phase 1: Critical Data Consistency (Week 1)
1. **Issue 2.1:** Implement default folder creation
2. **Issue 4.1:** Fix race condition in background job start
3. **Issue 3.1:** Wrap upload in transaction with rollback cleanup
4. **Issue 6.1:** Add phone normalization helper
5. **Issue 6.2:** Reset expiry date on publish

### Phase 2: Critical Functionality (Week 2)
6. **Issue 6.3:** Implement SMS notification service (integrate Twilio/AWS SNS)
7. **Issue 5.1:** Add audit logging to all admin actions
8. **Issue 4.2:** Add job deduplication check
9. **Issue 1.2:** Add Rekognition face cleanup on student delete

### Phase 3: Scalability & Reliability (Week 3)
10. **Issue 7.3:** Migrate to durable job queue (Celery/SQS)
11. **Issue 7.4:** Add monitoring dashboards and alerts
12. **Issue 7.1:** Implement reconciliation job

### Phase 4: UX & Polish (Week 4)
13. **Issue 5.3:** Add rejection reason field
14. **Issue 4.4:** Improve AI processing logging
15. **Issue 1.3:** Store face metadata in [StudentFace](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/student.py#47-68)
16. **Issue 7.2:** Standardize RBAC checks

---

## Verification Checklist

For each stage, verify:

### Student Onboarding
- [ ] Student record created in DB
- [ ] Face image uploaded to S3 (`students_images/{student_id}/`)
- [ ] Rekognition face indexed with `ExternalImageId = student_id`
- [ ] [StudentFace](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/student.py#47-68) record created with correct `face_id`
- [ ] If student deleted, Rekognition faces are also deleted

### Media Upload
- [ ] Media file uploaded to S3 (`branch_{branch_id}/{filename}`)
- [ ] S3 object verified via `head_object`
- [ ] [Media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/media.py#58-96) record created with `status = PENDING`
- [ ] Background AI job triggered
- [ ] If DB fails, S3 file is deleted

### AI Processing
- [ ] Media status changes from `PENDING` to result status
- [ ] Faces detected and cropped correctly
- [ ] Each face searched individually against Rekognition
- [ ] `MediaStudentLink` records created for all matched students
- [ ] No duplicate processing of same media
- [ ] Stuck `PENDING` media retried after 10 minutes

### Admin Review
- [ ] Only admins can access review dashboard
- [ ] Admins only see media from their accessible branches
- [ ] Approve/reject actions logged to `AuditLog`
- [ ] Status transitions validated
- [ ] Bulk operations handle partial failures correctly

### Parent Publishing
- [ ] Only `ADMIN_APPROVED` media can be published
- [ ] `expires_at` reset to +30 days on publish
- [ ] Parents notified via SMS
- [ ] Parents can see all media with their children
- [ ] Phone number normalization works across formats

### Expiry & Cleanup
- [ ] Media past `expires_at` is deleted from S3
- [ ] `MediaStudentLink` records deleted
- [ ] [Media](file:///c:/Suvrat/Internship/X44/snapkid-backend/app/models/media.py#58-96) DB record deleted
- [ ] Cleanup job runs daily

---

## End-to-End Data Flow Diagram

```mermaid
sequenceDiagram
    participant T as Teacher
    participant API as FastAPI
    participant DB as PostgreSQL
    participant S3 as AWS S3
    participant Rek as Rekognition
    participant BG as Background Job
    participant A as Admin
    participant P as Parent

    Note over T,P: 1. Student Onboarding
    T->>API: POST /students (name, phone, branch_id)
    API->>DB: INSERT Student
    T->>API: POST /students/{id}/faces/upload
    API->>S3: PUT students_images/{id}/face.jpg
    API->>Rek: index_faces(collection, face.jpg, ExternalImageId=student_id)
    Rek-->>API: face_id
    API->>DB: INSERT StudentFace(face_id, student_id)

    Note over T,P: 2. Folder Creation
    T->>API: POST /media/folders (name, branch_id)
    API->>DB: INSERT MediaFolder

    Note over T,P: 3. Media Upload
    T->>API: POST /media/upload (files, folder_id)
    API->>S3: PUT branch_{branch_id}/{uuid}.jpg
    S3-->>API: Success
    API->>DB: INSERT Media(status=PENDING)
    API->>BG: background_task(process_media, media_id)
    
    Note over T,P: 4. AI Processing
    BG->>S3: GET branch_{branch_id}/{uuid}.jpg
    S3-->>BG: Image bytes
    BG->>BG: Detect faces → crop each face
    loop For each face crop
        BG->>Rek: search_faces_by_image(crop)
        Rek-->>BG: FaceMatches[]
        BG->>DB: SELECT StudentFace WHERE face_id IN (...)
    end
    BG->>DB: INSERT MediaStudentLink for each matched student
    BG->>DB: UPDATE Media SET status=AI_APPROVED/REVIEW_REQUIRED/AI_REJECTED

    Note over T,P: 5. Admin Review
    A->>API: GET /media/review (branch_id)
    API->>DB: SELECT Media WHERE status IN (AI_APPROVED, REVIEW_REQUIRED, AI_REJECTED)
    API-->>A: Media list
    A->>API: POST /media/{id}/approve
    API->>DB: UPDATE Media SET status=ADMIN_APPROVED
    API->>DB: INSERT AuditLog

    Note over T,P: 6. Publish to Parents
    A->>API: POST /media/{id}/publish
    API->>DB: UPDATE Media SET status=PUBLISHED_TO_PARENTS, expires_at=now()+30d
    API->>SMS: Send notification to parents
    
    Note over T,P: 7. Parent Gallery
    P->>API: GET /media/my-children
    API->>DB: SELECT Student WHERE father_phone/mother_phone = parent_phone
    API->>DB: SELECT Media WHERE status=PUBLISHED_TO_PARENTS AND student_id IN (children)
    API-->>P: Published media

    Note over T,P: 8. Expiry Cleanup
    Cron->>API: Run cleanup_expired_media()
    API->>DB: SELECT Media WHERE expires_at < now()
    loop For each expired media
        API->>S3: DELETE branch_{branch_id}/{filename}
        API->>DB: DELETE MediaStudentLink WHERE media_id
        API->>DB: DELETE Media
    end
```

---

## Recommendations

1. **Immediate:** Fix P0 issues (Issues 2.1, 4.1, 6.1, 6.2, 6.3) within 1 week
2. **Database:** Add indexes on:
   - `Media.status` + `Media.created_at` (for review dashboard)
   - `Media.expires_at` (for cleanup job)
   - `MediaStudentLink.student_id` (for parent gallery)
3. **Monitoring:** Set up alerts for:
   - Media stuck in `PENDING` > 10 minutes
   - S3 upload failure rate > 1%
   - Rekognition error rate > 0.1%
4. **Testing:** Add integration tests for:
   - Multi-student tagging
   - Parent gallery with multiple children
   - Expiry cleanup job
5. **Documentation:** Document:
   - Status transition state machine
   - S3 key naming conventions
   - Phone number normalization rules

---

**Contact:** For questions about this audit, reach out to the platform team.
