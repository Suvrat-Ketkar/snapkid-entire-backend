# Auto-Folder Creation Feature - Manual Verification Script

## Prerequisites
1. Backend running on http://localhost:8000
2. Have a **teacher user** created and assigned to a branch
3. Have at least one **student** in the teacher's branch
4. Have a test image file: `test_photo.jpg`

## Get Teacher Token

### Step 1: Request OTP
```bash
curl -X POST "http://localhost:8000/api/v1/auth/request-otp" \
  -H "Content-Type: application/json" \
  -d '{"phone": "+919876543210"}'
```

**Expected Output:**
```json
{
  "message": "OTP sent successfully",
  "phone": "+919876543210"
}
```

### Step 2: Verify OTP (Get Token)
```bash
curl -X POST "http://localhost:8000/api/v1/auth/verify-otp" \
  -H "Content-Type: application/json" \
  -d '{"phone": "+919876543210", "otp": "123456"}'
```

**Expected Output:**
```json
{
  "access_token": "eyJ...<your_token>...",
  "refresh_token": "...",
  "token_type": "bearer",
  "user": {...}
}
```

**Save the access_token** for next steps.

---

## Test Suite

### Test 1: Upload Without folder_id (Auto-Create)

```bash
export TEACHER_TOKEN="<your_access_token_here>"

curl -X POST "http://localhost:8000/api/v1/media/upload/" \
  -H "Authorization: Bearer $TEACHER_TOKEN" \
  -F "files=@test_photo.jpg"
```

**Expected Behavior:**
- ✅ HTTP 200 OK
- ✅ Response includes `uploaded_count: 1`
- ✅ Response includes folder information
- ✅ Media uploaded successfully

**Expected Response:**
```json
{
  "media": [
    {
      "id": "uuid...",
      "filename": "uuid.jpg",
      "original_filename": "test_photo.jpg",
      "folder_id": "uuid...",  // Auto-created folder ID
      "status": "pending",
      ...
    }
  ],
  "uploaded_count": 1,
  "failed_count": 0,
  "failed_files": []
}
```

**Verification Steps:**
1. **Check folder was created:**
```bash
curl -X GET "http://localhost:8000/api/v1/media/folders/?page=1&page_size=20" \
  -H "Authorization: Bearer $TEACHER_TOKEN"
```

**Expected:**
- ✅ One folder named **"General Photos"**
- ✅ Description: **"Auto-created folder for unfiled uploads"**

2. **Check media in folder:**
```bash
curl -X GET "http://localhost:8000/api/v1/media/?page=1&page_size=20" \
  -H "Authorization: Bearer $TEACHER_TOKEN"
```

**Expected:**
- ✅ One media item
- ✅ `folder_id` matches "General Photos" folder

---

### Test 2: Second Upload Without folder_id (Reuse Existing)

```bash
curl -X POST "http://localhost:8000/api/v1/media/upload/" \
  -H "Authorization: Bearer $TEACHER_TOKEN" \
  -F "files=@test_photo2.jpg"
```

**Expected Behavior:**
- ✅ HTTP 200 OK
- ✅ Upload succeeds
- ✅ Uses **same** folder_id as Test 1

**Verification:**
```bash
curl -X GET "http://localhost:8000/api/v1/media/folders/?page=1&page_size=20" \
  -H "Authorization: Bearer $TEACHER_TOKEN"
```

**Expected:**
- ✅ Still only **ONE** "General Photos" folder (no duplicates)
- ✅ Folder contains **TWO** media items

---

### Test 3: Upload With Explicit folder_id (Manual Folder Selection)

**Step 1: Create a custom folder**
```bash
# Get branch_id first
curl -X GET "http://localhost:8000/api/v1/branches/?page=1&page_size=1" \
  -H "Authorization: Bearer $TEACHER_TOKEN"

# Use the branch_id from response
export BRANCH_ID="<your_branch_id>"

curl -X POST "http://localhost:8000/api/v1/media/folders/" \
  -H "Authorization: Bearer $TEACHER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Sports Day 2024",
    "description": "Annual sports event",
    "branch_id": "'"$BRANCH_ID"'"
  }'
```

**Save the folder_id** from response.

**Step 2: Upload to specific folder**
```bash
export SPORTS_FOLDER_ID="<folder_id_from_step1>"

curl -X POST "http://localhost:8000/api/v1/media/upload/" \
  -H "Authorization: Bearer $TEACHER_TOKEN" \
  -F "files=@test_photo3.jpg" \
  -F "folder_id=$SPORTS_FOLDER_ID"
```

**Expected Behavior:**
- ✅ HTTP 200 OK
- ✅ Media uploaded to "Sports Day 2024" folder (not "General Photos")

**Verification:**
```bash
# List all folders
curl -X GET "http://localhost:8000/api/v1/media/folders/?page=1&page_size=20" \
  -H "Authorization: Bearer $TEACHER_TOKEN"
```

**Expected:**
- ✅ Two folders total:
  1. "General Photos" (with 2 media items)
  2. "Sports Day 2024" (with 1 media item)

---

### Test 4: Admin Requires folder_id

Get an admin/owner token and try upload without folder_id:

```bash
export ADMIN_TOKEN="<admin_access_token>"

curl -X POST "http://localhost:8000/api/v1/media/upload/" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -F "files=@test_photo.jpg"
```

**Expected Behavior:**
- ❌ HTTP 400 Bad Request
- ❌ Error: "folder_id required for admin/owner roles (or create a folder first)"

---

## Success Criteria

✅ **Test 1:** Teacher can upload without folder_id → auto-creates "General Photos"  
✅ **Test 2:** Second upload reuses existing "General Photos" folder  
✅ **Test 3:** Teacher can still upload to specific folders  
✅ **Test 4:** Admin gets clear error when folder_id missing  
✅ **Database:** Only ONE "General Photos" folder per branch  
✅ **Logs:** Backend logs show "Auto-created/reused default folder" message

---

## Troubleshooting

### Issue: "Teacher not assigned to any branch"
**Fix:** Assign teacher to a branch via:
```sql
INSERT INTO branch_assignment (user_id, branch_id) VALUES ('<user_id>', '<branch_id>');
```

### Issue: "No files provided"
**Fix:** Ensure you're using `-F "files=@test_photo.jpg"` (not `-d`)

### Issue: "Media folder not found" (unexpected)
**Debug:** Check logs for the auto-created folder_id and verify it exists in DB

---

## Cleanup After Testing

```bash
# Delete test media
curl -X DELETE "http://localhost:8000/api/v1/media/<media_id>" \
  -H "Authorization: Bearer $TEACHER_TOKEN"

# Delete folders (only if empty)
curl -X DELETE "http://localhost:8000/api/v1/media/folders/<folder_id>" \
  -H "Authorization: Bearer $TEACHER_TOKEN"
```
