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
./run_dev.sh
```

#### Production Mode
```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

#### Direct Python Execution
```bash
uv run python app/main.py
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

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Run the test suite
6. Submit a pull request

## License

This project is proprietary software developed for the SnapKid platform.
