# SnapKid Backend

A FastAPI-based backend service for the SnapKid AI Photos - Preschool platform. This is a multi-tenant system managing schools, branches, students, and users with role-based authentication via OTP.

## Features

- **Multi-tenant Architecture**: Support for multiple schools and branches
- **Role-based Access Control**: 6 user roles with hierarchical permissions
- **OTP-based Authentication**: Secure phone number-based login with JWT tokens
- **RESTful API**: Comprehensive CRUD operations for all entities
- **Database Management**: PostgreSQL with async SQLAlchemy and Alembic migrations
- **Request/Response Logging**: Comprehensive debug logging in development mode
- **Phone Validation**: Strict 10-digit phone number validation

## User Roles

1. **GLOBAL_ADMIN**: Full system access
2. **OWNER**: Full access to their school and all branches
3. **SCHOOL_ADMIN**: Access to school and all its branches
4. **BRANCH_ADMIN**: Access to specific branch
5. **TEACHER**: Access to specific branch
6. **PARENT**: Limited access to their child's data

## Tech Stack

- **Framework**: FastAPI
- **Database**: PostgreSQL with asyncpg
- **ORM**: SQLModel (SQLAlchemy)
- **Migrations**: Alembic
- **Authentication**: JWT tokens with OTP verification
- **Validation**: Pydantic v2
- **Package Management**: uv

## Project Structure

```
app/
├── main.py              # FastAPI app initialization and routing
├── api/                 # API route handlers
│   ├── auth.py         # Authentication endpoints
│   ├── users.py        # User management endpoints
│   ├── schools.py      # School management endpoints
│   ├── branches.py     # Branch management endpoints
│   └── students.py     # Student management endpoints
├── core/               # Core application components
│   ├── settings.py     # Configuration and environment variables
│   ├── database.py     # Database setup and session management
│   ├── auth.py         # JWT token handling and OTP generation
│   ├── dependencies.py # FastAPI dependencies
│   └── permissions.py  # Permission checking logic
├── models/             # SQLModel database models
├── schemas/            # Pydantic schemas for API requests/responses
└── services/           # Business logic layer
```

## Getting Started

### Prerequisites

- Python 3.11+
- PostgreSQL
- uv (Python package manager)

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/x44-consult/snapkid-backend.git
   cd snapkid-backend
   ```

2. Install dependencies:
   ```bash
   uv sync
   ```

3. Setup environment:
   ```bash
   cp .env.example .env
   # Edit .env with your database and configuration values
   ```

4. Run database migrations:
   ```bash
   uv run alembic upgrade head
   ```

5. Seed test data:
   ```bash
   uv run python seed_data.py
   ```

### Running the Application

#### Development Mode (with auto-reload and detailed logging)
```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --log-level debug --access-log
```

#### Alternative Development Methods
```bash
# Using the development script (Linux/Mac/WSL)
./run_dev.sh

# Direct Python execution
uv run python app/main.py

# Simple uvicorn (minimal logging)
uv run uvicorn app.main:app --reload
```

#### Production Mode
```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### API Documentation

Once the server is running, you can access:
- **Interactive API docs**: http://localhost:8000/docs
- **Alternative docs**: http://localhost:8000/redoc
- **Health check**: http://localhost:8000/health

## Development

### Database Operations

```bash
# Run migrations
uv run alembic upgrade head

# Create new migration after model changes
uv run alembic revision --autogenerate -m "description"

# Seed test data
uv run python seed_data.py
```

### Code Quality

```bash
# Install dev dependencies
uv sync --group dev

# Run linting
uv run ruff check .
uv run ruff format .

# Type checking
uv run mypy .
```

### Testing

```bash
# Install test dependencies and run tests
uv sync --group test
uv run pytest

# Run tests with coverage
uv run pytest --cov=app --cov-report=html
```

## Authentication Flow

1. **Login**: POST `/api/v1/auth/login` with phone number → receives OTP
2. **Verify**: POST `/api/v1/auth/verify` with phone + OTP → receives JWT tokens
3. **Access**: Use Bearer token in Authorization header for protected endpoints
4. **Refresh**: POST `/api/v1/auth/refresh` to get new access token

## Test Users

The seed script creates test users with these phone numbers:
- Global Admin: `0000000000`
- Owner: `1111111111`
- School Admin: `1234567890`
- Branch Admin: `2222222222`
- Teacher: `3333333333`
- Parent: `4444444444`

## Environment Configuration

Key environment variables:
- `DATABASE_URL`: PostgreSQL connection string
- `SECRET_KEY`, `JWT_SECRET_KEY`: Cryptographic keys
- `DEBUG`: Enables detailed logging and development features
- `API_V1_STR`: API version prefix (default: "/api/v1")

---

# 🔧 Troubleshooting Guide

This section documents common errors encountered during setup and their solutions.

## Error 1: Database Connection Authentication Failed

### Issue Description
When running `uv run alembic upgrade head`, you may encounter:
```
psycopg2.OperationalError: connection to server at "localhost" (::1), port 5432 failed: 
FATAL: password authentication failed for user "user"
```

### Root Cause
- Postgres database credentials in `DATABASE_URL` are incorrect
- Database user doesn't exist or has wrong password
- Database doesn't exist

### Solution
1. **Check your `.env` file** for correct `DATABASE_URL` format:
   ```
   DATABASE_URL=postgresql+asyncpg://username:password@localhost:5432/database_name
   ```

2. **Ensure PostgreSQL user and database exist**:
   ```sql
   CREATE USER your_username WITH PASSWORD 'your_password';
   CREATE DATABASE your_database OWNER your_username;
   GRANT ALL PRIVILEGES ON DATABASE your_database TO your_username;
   ```

3. **URL-encode special characters** in passwords:
   - `@` becomes `%40`
   - `:` becomes `%3A` 
   - `/` becomes `%2F`

## Error 2: Missing Alembic Versions Directory

### Issue Description
When running `uv run alembic revision --autogenerate`, you may see:
```
FileNotFoundError: [Errno 2] No such file or directory: 
'...\alembic\versions\xxx_initial_migration.py'
```

### Root Cause
The `alembic/versions` directory doesn't exist, which is required for storing migration files.

### Solution
```bash
mkdir alembic/versions
```

Then retry the migration generation:
```bash
uv run alembic revision --autogenerate -m "Initial migration"
```

## Error 3: SQLModel Import Error in Migration

### Issue Description
When running `uv run alembic upgrade head` after generating migrations:
```
NameError: name 'sqlmodel' is not defined
```

### Root Cause
Auto-generated migration files use `sqlmodel.sql.sqltypes.AutoString` but don't import `sqlmodel`.

### Solution
Edit the generated migration file in `alembic/versions/` and add the import:

```python
from alembic import op
import sqlalchemy as sa
import sqlmodel  # Add this line
```

## Error 4: Table Does Not Exist (Seed Data)

### Issue Description
When running `uv run python seed_data.py`:
```
asyncpg.exceptions.UndefinedTableError: relation "school" does not exist
```

### Root Cause
Database tables haven't been created yet because migrations weren't properly applied.

### Solution
Follow this sequence:
```bash
# 1. Create versions directory if missing
mkdir alembic/versions

# 2. Generate initial migration
uv run alembic revision --autogenerate -m "Initial migration"

# 3. Fix the generated migration file (add 'import sqlmodel')
# Edit the file in alembic/versions/ to add the import

# 4. Apply migration
uv run alembic upgrade head

# 5. Now seed data will work
uv run python seed_data.py
```

## Quick Setup Verification

After setup, verify everything works:

1. **Check database connection**:
   ```bash
   uv run alembic current
   ```

2. **Verify tables exist**:
   ```bash
   uv run python -c "
   import asyncio
   from app.core.database import engine
   from sqlmodel import text
   
   async def check():
       async with engine.begin() as conn:
           result = await conn.execute(text('SELECT tablename FROM pg_tables WHERE schemaname = \'public\';'))
           print('Tables:', [row[0] for row in result.fetchall()])
   
   asyncio.run(check())
   "
   ```

3. **Start development server**:
   ```bash
   uv run uvicorn app.main:app --reload
   ```

4. **Test API**:
   Visit http://localhost:8000/docs

## Windows-Specific Notes

- Use PowerShell instead of Command Prompt for better Unicode support
- The `./run_dev.sh` script won't work on Windows - use the direct uvicorn command instead
- Ensure your PostgreSQL service is running before attempting database operations

## Getting Help

If you encounter other issues:
1. Check the detailed logs when running with `--log-level debug`
2. Verify your `.env` configuration matches the required format
3. Ensure PostgreSQL is running and accessible
4. Check that all dependencies are installed with `uv sync`

---

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Run the test suite
6. Submit a pull request

## License

This project is proprietary software developed for the SnapKid platform.
