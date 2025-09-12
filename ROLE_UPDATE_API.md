# User Role Update API Documentation

This document outlines the new user role update functionality added to the SnapKid backend system.

## Overview

The system now allows OWNER users to update the roles of other users in their school, with proper validation and security controls.

## API Endpoints

### 1. Update User Role
**Endpoint:** `PUT /users/{user_id}/role`
**Permission:** OWNER only
**Content-Type:** `application/json`

Updates a user's role and associated school/branch assignments.

#### Request Body
```json
{
    "role": "branch_admin|teacher|parent|owner",
    "school_id": "uuid-string",      // Required for non-global_admin roles
    "branch_id": "uuid-string"       // Required for branch_admin, teacher, parent roles
}
```

#### Response
```json
{
    "id": "uuid-string",
    "name": "User Name",
    "phone": "1234567890",
    "role": "branch_admin",
    "email": "user@example.com",
    "is_active": true,
    "school_id": "uuid-string",
    "branch_id": "uuid-string",
    "last_login": "2024-01-01T00:00:00Z",
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-01T00:00:00Z"
}
```

#### Validation Rules
1. **Permission Check**: Only OWNER role can update user roles
2. **Self-Update Prevention**: Users cannot change their own role  
3. **Role Change Validation**: The new role must be different from current role
4. **School Assignment**: 
   - Required for all roles except global_admin
   - OWNER can only assign users to their own school
5. **Branch Assignment**:
   - Required for branch_admin, teacher, and parent roles
   - Branch must belong to the specified school
   - OWNER can only assign users to branches in their own school

#### Error Responses
- **400 Bad Request**: Invalid request data, role validation failed
- **403 Forbidden**: Insufficient permissions, trying to change own role, or school/branch restrictions
- **404 Not Found**: User, school, or branch not found

### 2. Update User (Enhanced)
**Endpoint:** `PUT /users/{user_id}`
**Permission:** OWNER (or self-update for limited fields)

This existing endpoint has been enhanced to use the new UserService methods.

#### Self-Update Fields (All roles)
- `name`: User's full name
- `email`: User's email address

#### OWNER Update Fields
- All self-update fields plus:
- `phone`: User's phone number
- `is_active`: Account status
- `school_id`: Associated school
- `branch_id`: Associated branch

### 3. Update My Profile (Enhanced)
**Endpoint:** `PUT /users/me/profile`
**Permission:** All authenticated users

Enhanced to use the new UserService methods for updating user profiles.

## Database Changes

### UserService Methods Added

#### `update_user()`
```python
async def update_user(
    self,
    user_id: UUID,
    name: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    is_active: Optional[bool] = None,
    school_id: Optional[UUID] = None,
    branch_id: Optional[UUID] = None
) -> Optional[User]
```

#### `update_user_role()`
```python
async def update_user_role(
    self,
    user_id: UUID,
    role: UserRole,
    school_id: Optional[UUID] = None,
    branch_id: Optional[UUID] = None
) -> Optional[User]
```

## Schema Changes

### New Schema: UserRoleUpdateRequest
```python
class UserRoleUpdateRequest(BaseModel):
    """Schema for updating a user's role."""
    role: UserRole
    school_id: Optional[UUID] = None
    branch_id: Optional[UUID] = None
    
    # Includes validators for role-specific requirements
```

## Security Features

1. **Permission Matrix**: Uses the existing PermissionChecker system
2. **School Isolation**: OWNERs can only modify users in their own school
3. **Branch Validation**: Ensures branch assignments are within the owner's school
4. **Self-Protection**: Prevents users from modifying their own roles
5. **Data Integrity**: Validates all foreign key relationships

## Usage Examples

### Promote a user to Branch Admin
```bash
curl -X PUT http://localhost:8000/users/{user_id}/role \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer {owner_token}" \
  -d '{
    "role": "branch_admin",
    "school_id": "school-uuid",
    "branch_id": "branch-uuid"
  }'
```

### Change a user to Teacher
```bash
curl -X PUT http://localhost:8000/users/{user_id}/role \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer {owner_token}" \
  -d '{
    "role": "teacher",
    "school_id": "school-uuid",
    "branch_id": "branch-uuid"
  }'
```

## Implementation Notes

1. **Atomic Operations**: All database updates are wrapped in transactions
2. **Timestamp Updates**: The `updated_at` field is automatically updated
3. **Error Handling**: Comprehensive error messages for validation failures
4. **Branch Assignment Integration**: Works seamlessly with the existing branch assignment system
5. **Audit Trail**: All changes are reflected in the user's `updated_at` timestamp

## Testing Considerations

When testing this functionality, ensure:

1. **Authentication**: Test with valid OWNER tokens
2. **Authorization**: Verify non-OWNER users cannot access the endpoints  
3. **Validation**: Test all validation rules (school/branch requirements)
4. **Edge Cases**: Test self-update prevention, duplicate role assignment
5. **Data Integrity**: Verify foreign key constraints are enforced
6. **Cross-School Access**: Ensure OWNERs cannot modify users from other schools

This completes the user role management functionality for the SnapKid backend system.
