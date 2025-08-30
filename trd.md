# Technical Requirement Document (TRD)  
**Product:** AI Photos – Preschool Backend  
**Focus:** Backend APIs & Database (Python 3.13, FastAPI, SQLModel, Alembic)

---

## 1. Tech Stack
- **Language:** Python 3.13  
- **Framework:** FastAPI  
- **ORM:** SQLModel  
- **Migrations:** Alembic  
- **Database:** Postgres 15+  
- **Auth:** JWT (short expiry) + OTP via SMS  
- **Task Scheduling:** APScheduler / Celery (for retention jobs)  
- **Storage:** S3 (prod), local disk (dev)  
- **Testing:** Pytest + HTTPX  

---

## 2. System Architecture
- REST API layer (FastAPI).  
- Database schema with versioned migrations.  
- Service layer for business logic.  
- Background scheduler for retention cleanup.  
- Role-based access middleware.  
- Logging & monitoring hooks.  

---

## 3. Data Model (Enhanced)
### School
- id (UUID, PK)  
- name, address, gst_no  
- owner_email (for auto-generated owner account)
- is_active (bool, default: true)
- created_at, updated_at  

### Branch
- id (UUID, PK)  
- school_id (FK)  
- name, address  
- is_active (bool, default: true)
- created_at, updated_at

### User
- id (UUID, PK)  
- name, phone (unique), email (nullable)
- role (enum: Global Admin, Owner, School Admin, Branch Admin, Teacher, Parent)
- school_id (FK, 0 for Global Admin, specific for others)
- branch_id (nullable FK, 0 for school-level roles, specific for branch-level roles)  
- is_active (bool, default: true)
- otp_secret (varchar 100), last_login

### Student
- id (UUID, PK)  
- name, dob, gender  
- branch_id (FK), class, division  
- parent_phone_father, parent_phone_mother  
- archived (bool)  

### MediaFolder
- id (UUID, PK)  
- branch_id (FK), name, created_by  
- created_at  

### Media
- id (UUID, PK)  
- folder_id (FK)  
- student_id (FK, nullable)  
- url (S3/local ref), type (photo/video)  
- uploaded_by (FK user)  
- created_at, expires_at  

### AuditLog
- id (UUID, PK)  
- user_id (FK)  
- action, entity, timestamp, metadata  

---

## 4. Role-Based Permission System

### Permission Hierarchy
- **Global Admin**: Full system access, can manage all entities across all schools
- **Owner**: Full access within their school, can create School Admins
- **School Admin**: Can create branches and Branch Admins within their school
- **Branch Admin**: Can manage teachers, students, and folders within their branch
- **Teacher**: Can upload media and view students in their branch
- **Parent**: Can only view/download media of their children

### School Creation & Owner Auto-Generation
1. **Global Admin** creates school via POST `/schools` with:
   ```json
   {
     "name": "ABC School",
     "address": "123 Main St",
     "gst_no": "GST123",
     "owner_email": "owner@abcschool.com"
   }
   ```
2. **System** automatically:
   - Creates School record
   - Generates Owner user with:
     - Temporary phone number (format: `temp_${school_id}@placeholder.com`)
     - Email from request
     - Role = "owner"
     - school_id = new school ID
     - branch_id = 0
   - Sends email notification to owner_email
3. **Owner** receives email with login instructions and can update their profile

### User-School Relationship Rules
- **Global Admin**: school_id = 0, branch_id = 0
- **Owner**: school_id = specific, branch_id = 0
- **School Admin**: school_id = specific, branch_id = 0
- **Branch Admin**: school_id = specific, branch_id = specific
- **Teacher**: school_id = specific, branch_id = specific
- **Parent**: school_id = specific, branch_id = specific (inherited from children)

---

## 5. API Endpoints (Phase 1)
- **Auth**: `/auth/login`, `/auth/otp/verify`, `/auth/refresh`  
- **School Mgmt**: `/schools`, `/schools/{id}/branches`  
- **User Mgmt**: `/users`, `/users/{id}`  
- **Student Mgmt**: `/students`, `/students/upload`  
- **Media Mgmt**: `/media/folders`, `/media/upload`, `/media/gallery`  
- **Parent**: `/parent/gallery`, `/parent/download/{media_id}`  

---

## 6. Milestones & Test Strategy
| Milestone | Technical Tasks | Verification |
|-----------|----------------|--------------|
| M1: Setup | Repo init, SQLModel config, Alembic baseline | Run migrations + health check endpoint |
| M2: Auth/RBAC | OTP flow, JWT, middleware | Unit tests for login & role permissions |
| M3: Entities | SQLModel models + CRUD APIs | API tests for create/update/delete |
| M4: Media Mgmt | Folder/media APIs, S3 integration | Upload + list media works |
| M5: Parent View | Restricted gallery APIs | Parent sees only their child’s media |
| M6: Retention/Audit | APScheduler job + Audit logs | Media >30 days auto-deleted + logs stored |

---

## 7. Security & Compliance
- All passwords/secrets stored hashed/encrypted.  
- OTP expiry = 5 min.  
- JWT expiry = 15 min + refresh tokens.  
- S3 URLs signed with expiry.  
- GDPR-style retention enforcement (30 days).  

---

## 8. Monitoring & Logging
- Request/response logs with correlation IDs.  
- Error tracking (Sentry/Elastic).  
- DB health metrics.  
- API latency, error % tracked.  

---

## 9. Future Considerations (Not in v1)
- AI tagging pipeline.  
- WebSockets for real-time updates.  
- Multi-tenant scaling (school chains).  

