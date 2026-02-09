from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
import uvicorn
import logging
import time
import json
from pathlib import Path

from .api import auth, schools, branches, students, users, media, backoffice_auth, backoffice_schools, admin
from .api import school_classes
from .core.settings import settings

def log_to_file(message: str):
    """Directly append to a debug file to bypass stdout buffering issues."""
    try:
        with open("server_debug.log", "a", encoding="utf-8") as f:
            timestamp = datetime.now().isoformat()
            f.write(f"[{timestamp}] {message}\n")
    except Exception:
        pass

# Configure logging
# Force configuration even if uvicorn has touched it
import sys

# Create formatter
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# Create console handler and set level to debug
ch = logging.StreamHandler(sys.stdout)
ch.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)
ch.setFormatter(formatter)

# Get logger
logger = logging.getLogger("snapkid")
logger.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)

# Clear existing handlers to avoid duplicates and add the new one
if logger.hasHandlers():
    logger.handlers.clear()
logger.addHandler(ch)

# Propagate to root logger to capture library logs if unexpected
logger.propagate = False

print("----------------------------------------------------------------")
print(f"[{settings.APP_NAME}] STDOUT LOGGING ENABLED. DEBUG={settings.DEBUG}")
print("----------------------------------------------------------------")
logger.info("Logger initialized successfully.")

app = FastAPI(
    title=settings.APP_NAME,
    description="A FastAPI backend for AI Photos - Preschool platform",
    version=settings.APP_VERSION,
    debug=settings.DEBUG
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request and Response logging middleware (only in debug mode)
if settings.DEBUG:
    @app.middleware("http")
    async def log_requests_and_responses(request: Request, call_next):
        start_time = time.time()
        
        # Log request details
        log_to_file(f"CTRL: INCOMING REQUEST: {request.method} {request.url}")
        
        if request.method in ["POST", "PUT", "PATCH"]:
            log_to_file("CTRL: Request has body. Skipping body read.")
        
        # Call the actual endpoint
        response = await call_next(request)
        
        # Calculate processing time
        process_time = time.time() - start_time
        
        log_to_file(f"CTRL: RESPONSE: {response.status_code} ({process_time:.4f}s)")
        
        return response

# ... (omitting intermediate code) ...

@app.get("/health")
async def health_check():
    print("DEBUG: /health endpoint hit!", flush=True)
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": "development" if settings.DEBUG else "production"
    }

# Include routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(schools.router, prefix=settings.API_V1_STR)
app.include_router(branches.router, prefix=settings.API_V1_STR)
app.include_router(students.router, prefix=settings.API_V1_STR)
app.include_router(users.router, prefix=settings.API_V1_STR)
# Branch assignment endpoints deprecated in favor of user APIs
app.include_router(media.router, prefix=settings.API_V1_STR)
app.include_router(school_classes.router, prefix=settings.API_V1_STR)

# Backoffice routers (Global Admin only)
app.include_router(backoffice_auth.router, prefix=settings.API_V1_STR)
app.include_router(backoffice_schools.router, prefix=settings.API_V1_STR)

# Admin utilities (Global Admin only)
app.include_router(admin.router, prefix=settings.API_V1_STR)

# Serve uploaded files (for development)
uploads_dir = Path("uploads")
uploads_dir.mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

@app.get("/")
async def root():
    return {
        "message": "Welcome to SnapKid Backend API",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": "development" if settings.DEBUG else "production"
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
