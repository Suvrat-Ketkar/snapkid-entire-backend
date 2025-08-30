# Product Requirement Document (PRD)  
**Product:** AI Photos – Preschool Backend  
**Focus:** Backend APIs & Database (Python 3.13, FastAPI, SQLModel, Alembic)  
**Scope:** Core backend for Admin, Teacher, Parent workflows. ML pipeline excluded for now.  

---

## 1. Product Overview
The backend powers the preschool photo-sharing platform, enabling secure onboarding of schools, users, students, and controlled media sharing between teachers and parents.  

---

## 2. Goals
- Enable seamless onboarding of schools, branches, users, and students.  
- Provide secure OTP login for parents, teachers, and all admin types.
- Allow Global Admin users to create schools with auto-generated Owner accounts.
- Enable School Owners to oversee entire school operations.
- Enable School Admins to create branches and manage school-level operations.
- Enable Branch Admins to manage teachers, students, and class folders.
- Allow teachers to capture/upload photos and organize them in folders.  
- Allow parents to securely view/download their child's media.  
- Ensure role-based access control with proper hierarchical permissions.  
- Enforce 30-day media retention policy.

---

## 3. In Scope (Backend v1)
- Authentication (OTP-based login).  
- RBAC (Global Admin, Owner, School Admin, Branch Admin, Teacher, Parent).
- CRUD APIs for:
  - School, Branch, User, Student.  
  - Media folders & uploads.  
- Automated Owner account creation when schools are created by Global Admin.
- Email notifications for new Owner accounts.
- User-School relationship management (users linked to specific schools).
- Hierarchical permission system (Global Admin > Owner > School Admin > Branch Admin > Teacher/Parent).
- Media retention scheduler (30 days).  
- Notifications (basic hooks for SMS/Push integration).  
- Audit logs for key actions.

---

## 4. Role Hierarchy & Permissions

### Global Admin (school_id: 0, branch_id: 0)
- **Purpose**: Platform administrators who manage the entire system
- **Permissions**: 
  - Create new schools with automated Owner account generation
  - View and manage all schools, branches, and users across the platform
  - System-wide settings and configuration
  - Access to all audit logs and analytics

### Owner (school_id: specific, branch_id: 0)
- **Purpose**: School owners who oversee entire school operations
- **Creation**: Auto-generated when Global Admin creates a school (with email notification)
- **Permissions**:
  - Full control over their school and all its branches
  - Create and manage School Admins
  - View all school-wide analytics and reports
  - Manage school-level settings and policies

### School Admin (school_id: specific, branch_id: 0)
- **Purpose**: Administrative staff managing school-level operations
- **Permissions**:
  - Create and manage branches within their school
  - Create and manage Branch Admins
  - View school-wide reports and analytics
  - Cannot modify Owner accounts

### Branch Admin (school_id: specific, branch_id: specific)
- **Purpose**: Administrative staff managing specific branch operations
- **Permissions**:
  - Manage teachers and students within their branch
  - Create and manage media folders for classes
  - Review and approve photos uploaded by teachers
  - Manage student enrollment and parent associations
  - Cannot create other Branch Admins or access other branches

### Teacher (school_id: specific, branch_id: specific)
- **Purpose**: Educators who capture and upload student media
- **Permissions**:
  - Upload photos to folders they have access to
  - View students in their classes
  - Limited access to media management features

### Parent (school_id: specific, branch_id: specific)
- **Purpose**: Parents who view their children's media
- **Permissions**:
  - View and download media of their children only
  - Receive notifications about new media
  - Very limited system access

---

## 5. School Creation Workflow
1. Global Admin user creates a new school via API
2. System automatically generates an Owner account with:
   - Random phone number (can be updated later)
   - Email address provided during school creation
   - Owner role assigned
   - Associated with the new school (school_id)
3. Email notification sent to the new Owner with login instructions
4. Owner can then log in and start setting up their school structure

---

## 6. Out of Scope (Future Milestones)
- AI face recognition, tagging, auto-review pipeline.  
- Advanced analytics dashboards.  
- Hardware integration (cameras, kiosks).  
- Multi-language support.  

---

## 7. Success Metrics
- School setup < 1 day.  
- Parent onboarding completion > 90%.  
- Media retention compliance = 100%.  
- Daily API uptime ≥ 99.5%.  

---

## 8. Milestones

| Milestone | Scope | Deliverables | Testability |
|-----------|-------|--------------|-------------|
| M1: Project Setup | Base FastAPI project, DB migrations with Alembic | Repo + working migrations | Can run `alembic upgrade head` successfully |
| M2: Auth & RBAC | OTP login, roles (Global Admin, Owner, School Admin, Branch Admin, Teacher, Parent) | Auth APIs, JWT tokens, RBAC middleware | Unit tests for role restrictions |
| M3: Core Entities | CRUD for School, Branch, User, Student | API endpoints + DB models | Create/Update/Delete verified in DB |
| M4: Media Management | Folder creation, upload references (no ML yet) | APIs + file metadata in DB | Upload → appears in gallery |
| M5: Parent Gallery | Parent endpoints for viewing/downloading | Gallery API | Only parent can see own child’s media |
| M6: Retention & Audit | Auto-delete >30 days, log user actions | Scheduled job + audit logs | Expired media removed + logs verified |

---

## 9. Edge Cases
- Duplicate phone/email → handled with uniqueness constraints.  
- OTP resend/expiry.  
- Archived students/users retain history but no active access.  
- Network failure during upload → retry support.  

---

## 10. Dependencies
- SMS/WhatsApp provider for OTP + notifications.  
- Storage (S3/local for dev).  
- Deployment infra (AWS/Azure, TBD).  

