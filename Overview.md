# WARP.md

This file provides guidance to WARP (warp.dev) when working with code in this repository.

## Project Overview

SnapKid Backend is a FastAPI-based application for AI Photos - Preschool platform. It's a multi-tenant system managing schools, branches, students, and users with role-based authentication via OTP.

## Development Commands

### Environment Setup
```bash
# Install dependencies
uv sync

# Copy environment template and configure
cp .env.example .env
# Edit .env with your database and configuration values
```

### Running the Application
```bash
# Development mode (with auto-reload)
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Using the convenience script
./run_dev.sh

# Production mode
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000

# Direct Python execution
uv run python app/main.py
```

### Database Management
```bash
# Run database migrations
uv run alembic upgrade head

# Create new migration after model changes
uv run alembic revision --autogenerate -m "description"

# Seed test data
uv run python seed_data.py
```

### Testing and Development Tools
```bash
# Install dev dependencies
uv sync --group dev

# Run linting (if configured)
uv run ruff check .
uv run ruff format .

# Type checking (if configured)
uv run mypy .

# Install test dependencies and run tests
uv sync --group test
uv run pytest

# Run specific test file
uv run pytest tests/test_specific.py

# Run tests with coverage
uv run pytest --cov=app --cov-report=html
```

## Architecture Overview

### Directory Structure
```
app/
├── main.py              # FastAPI app initialization and routing
├── api/                 # API route handlers
│   ├── auth.py         # Authentication endpoints (login, verify OTP, refresh)
│   ├── users.py        # User management endpoints
│   ├── schools.py      # School management endpoints
│   ├── branches.py     # Branch management endpoints
│   └── students.py     # Student management endpoints
├── core/               # Core application components
│   ├── settings.py     # Pydantic settings with environment variables
│   ├── database.py     # SQLAlchemy async setup and session management
│   ├── auth.py         # JWT token handling and OTP generation
│   ├── dependencies.py # FastAPI dependencies for auth and role checking
│   └── permissions.py  # Permission checking logic
├── models/             # SQLModel database models
│   ├── base.py         # BaseTable with common fields (id, created_at, updated_at)
│   ├── user.py         # User model with role-based access
│   ├── school.py       # School model
│   ├── branch.py       # Branch model
│   ├── student.py      # Student model
│   └── media.py        # Media and folder models
├── schemas/            # Pydantic schemas for API requests/responses
│   ├── auth.py         # Authentication-related schemas
│   └── entities.py     # Entity schemas for API operations
└── services/           # Business logic layer
    ├── user_service.py    # User CRUD operations
    ├── school_service.py  # School CRUD operations
    ├── branch_service.py  # Branch CRUD operations
    └── student_service.py # Student CRUD operations
```

### Authentication Architecture
- **OTP-based authentication**: Users login with phone number, receive OTP, verify to get JWT tokens
- **Role-based access control**: 6 user roles with hierarchical permissions:
  - `GLOBAL_ADMIN`: Full system access
  - `OWNER`: Full access to their school and all branches
  - `SCHOOL_ADMIN`: Access to school and all its branches
  - `BRANCH_ADMIN`: Access to specific branch
  - `TEACHER`: Access to specific branch
  - `PARENT`: Limited access to their child's data

### Multi-tenancy Model
- **Schools**: Top-level organizations
- **Branches**: School subdivisions with their own students and staff
- **Users**: Assigned to school/branch based on role
- **Students**: Belong to specific branches

### Database Patterns
- **Base Model**: All models inherit from `BaseTable` (UUID primary keys, timestamps)
- **Async SQLAlchemy**: Uses async database operations throughout
- **Alembic migrations**: Database schema versioning in `alembic/versions/`
- **Foreign Key Relationships**: Properly defined with back_populates

### API Design Patterns
- **Service Layer**: Business logic separated from route handlers
- **Dependency Injection**: Uses FastAPI's dependency system for auth and database sessions
- **Role-based Dependencies**: Pre-built dependencies for common permission checks
- **Async/Await**: Consistent async patterns throughout

## Key Development Notes

### Authentication Flow
1. POST `/api/v1/auth/login` with phone number → receives OTP (printed to console in dev)
2. POST `/api/v1/auth/verify` with phone + OTP → receives JWT access + refresh tokens
3. Use Bearer token in Authorization header for protected endpoints
4. POST `/api/v1/auth/refresh` to get new access token using refresh token

### Environment Configuration
The app uses Pydantic settings with environment variables. Key settings:
- `DATABASE_URL`: PostgreSQL connection string
- `SECRET_KEY`, `JWT_SECRET_KEY`: Cryptographic keys
- `DEBUG`: Enables SQL query logging and development features
- `API_V1_STR`: API version prefix (default: "/api/v1")

### Database Session Management
- Use `get_session()` dependency to inject AsyncSession
- Sessions are automatically closed after request completion
- Service classes take session as constructor parameter

### Adding New Features
1. Create/update models in `app/models/`
2. Run `uv run alembic revision --autogenerate -m "description"`
3. Create service class in `app/services/` for business logic
4. Add API routes in `app/api/` using appropriate role dependencies
5. Update main.py to include new router

### Role Permission Helpers
Use pre-built dependencies for common access patterns:
- `require_global_admin`: Global admin only
- `require_owner`: School owner or above
- `require_school_admin`: School admin level or above
- `require_branch_admin`: Branch admin level or above
- `require_teacher`: Teacher level or above
- `require_same_branch_or_admin`: Branch-specific access control

### Development Database
Run `uv run python seed_data.py` to create test users with known phone numbers:
- Global Admin: 0000000000
- Owner: 1111111111  
- School Admin: 1234567890
- Branch Admin: 2222222222
- Teacher: 3333333333
- Parent: 4444444444

### API Documentation
- Interactive docs: `http://localhost:8000/docs`
- Alternative docs: `http://localhost:8000/redoc`
- Health check: `http://localhost:8000/health`
