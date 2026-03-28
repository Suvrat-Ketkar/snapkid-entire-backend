from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
import uvicorn
import logging
import time
import json
from pathlib import Path

from .api import auth, schools, branches, students, users, media, backoffice_auth, backoffice_schools, admin, telegram
from .api import school_classes
from .core.settings import settings

# Configure logging for debug mode
if settings.DEBUG:
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),
        ]
    )
    
    # Disable noisy loggers while keeping OTP and other important logs
    logging.getLogger('sqlalchemy.engine').setLevel(logging.WARNING)
    logging.getLogger('passlib.handlers.bcrypt').setLevel(logging.WARNING)
    
    logger = logging.getLogger("snapkid")
else:
    logger = logging.getLogger("snapkid")

app = FastAPI(
    title=settings.APP_NAME,
    description="A FastAPI backend for AI Photos - Preschool platform",
    version=settings.APP_VERSION,
    debug=settings.DEBUG
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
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
        # logger.info(f"\n{'='*80}")
        # logger.info(f"🔄 INCOMING REQUEST")
        # logger.info(f"Method: {request.method}")
        # logger.info(f"URL: {request.url}")
        # logger.info(f"Headers: {dict(request.headers)}")
        
        # Log request body if available and not too large
        request_body = None
        if request.method in ["POST", "PUT", "PATCH"]:
            try:
                body = await request.body()
                if body:
                    if len(body) < 10000:  # Only log if body is less than 10KB
                        try:
                            # Try to parse as JSON for pretty printing
                            request_body = json.loads(body)
                            logger.info(f"Request Body: {json.dumps(request_body, indent=2)}")
                        except (json.JSONDecodeError, UnicodeDecodeError):
                            logger.info(f"Request Body (raw): {body[:1000]}...")  # First 1000 chars
                    else:
                        logger.info(f"Request Body: <Large body - {len(body)} bytes>")
            except Exception as e:
                logger.error(f"Error reading request body: {e}")
        
        # Call the actual endpoint
        response = await call_next(request)
        
        # Calculate processing time
        process_time = time.time() - start_time
        
        # Log response details
        # logger.info(f"\n📤 RESPONSE")
        # logger.info(f"Status Code: {response.status_code}")
        # logger.info(f"Processing Time: {process_time:.4f} seconds")
        # logger.info(f"Response Headers: {dict(response.headers)}")
        
        # Log response body if it's JSON and not too large
        if response.headers.get("content-type", "").startswith("application/json"):
            try:
                # Read response body
                response_body = b""
                async for chunk in response.body_iterator:
                    response_body += chunk
                
                if response_body and len(response_body) < 10000:  # Only log if less than 10KB
                    try:
                        response_data = json.loads(response_body)
                        logger.info(f"Response Body: {json.dumps(response_data, indent=2)}")
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        logger.info(f"Response Body (raw): {response_body[:1000]}...")  # First 1000 chars
                else:
                    logger.info(f"Response Body: <Large response - {len(response_body)} bytes>")
                
                # Create new response with the same body
                response = Response(
                    content=response_body,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    media_type=response.headers.get("content-type")
                )
            except Exception as e:
                logger.error(f"Error reading response body: {e}")
        
        logger.info(f"{'='*80}\n")
        
        return response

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

# Telegram bot webhook and setup
app.include_router(telegram.router, prefix=settings.API_V1_STR)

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
