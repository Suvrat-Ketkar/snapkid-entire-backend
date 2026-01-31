"""Storage abstraction layer for handling file uploads and downloads."""

import os
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO, Optional, Tuple
import mimetypes
import logging

import boto3
from fastapi import UploadFile
from app.core.settings import settings


logger = logging.getLogger(__name__)


class StorageBackend(ABC):
    """Abstract base class for storage backends."""
    
    @abstractmethod
    async def save_file(
        self, 
        file: UploadFile, 
        folder: str = "uploads"
    ) -> Tuple[str, str, int, Optional[str]]:
        """
        Save uploaded file and return (filename, url, file_size, mime_type).
        
        Args:
            file: The uploaded file
            folder: Folder/prefix to store the file in
            
        Returns:
            Tuple of (unique_filename, access_url, file_size_bytes, mime_type)
        """
        pass
    
    @abstractmethod
    async def delete_file(self, filename: str, folder: str = "uploads") -> bool:
        """
        Delete a file from storage.
        
        Args:
            filename: The file to delete
            folder: The folder/prefix the file is in
            
        Returns:
            True if deleted successfully, False otherwise
        """
        pass
    
    @abstractmethod
    async def get_download_url(
        self, 
        filename: str, 
        folder: str = "uploads",
        expires_in_seconds: int = 3600
    ) -> str:
        """
        Get a download URL for a file.
        
        Args:
            filename: The file to get URL for
            folder: The folder/prefix the file is in  
            expires_in_seconds: How long the URL should be valid
            
        Returns:
            A URL to download the file
        """
        pass
    
    @abstractmethod
    async def file_exists(self, filename: str, folder: str = "uploads") -> bool:
        """Check if a file exists in storage."""
        pass


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage backend for development."""
    
    def __init__(self, base_path: str = "uploads"):
        self.base_path = Path(base_path)
        self.base_path.mkdir(exist_ok=True)
        
    def _get_file_path(self, filename: str, folder: str) -> Path:
        """Get the full file path."""
        folder_path = self.base_path / folder
        folder_path.mkdir(parents=True, exist_ok=True)
        return folder_path / filename
    
    def _generate_unique_filename(self, original_filename: str) -> str:
        """Generate a unique filename while preserving extension."""
        name, ext = os.path.splitext(original_filename)
        unique_id = str(uuid.uuid4())
        return f"{unique_id}{ext}"
    
    async def save_file(
        self, 
        file: UploadFile, 
        folder: str = "uploads"
    ) -> Tuple[str, str, int, Optional[str]]:
        """Save uploaded file to local filesystem."""
        try:
            # Generate unique filename
            unique_filename = self._generate_unique_filename(file.filename or "upload")
            file_path = self._get_file_path(unique_filename, folder)
            
            # Read file content
            content = await file.read()
            file_size = len(content)
            
            # Detect MIME type
            mime_type, _ = mimetypes.guess_type(file.filename or "")
            
            # Save to filesystem
            with open(file_path, "wb") as f:
                f.write(content)
            
            # Generate access URL (for development, just the relative path)
            url = f"/uploads/{folder}/{unique_filename}"
            
            logger.info(f"Saved file {file.filename} as {unique_filename} ({file_size} bytes)")
            
            return unique_filename, url, file_size, mime_type
            
        except Exception as e:
            logger.error(f"Failed to save file {file.filename}: {e}")
            raise
    
    async def delete_file(self, filename: str, folder: str = "uploads") -> bool:
        """Delete file from local filesystem."""
        try:
            file_path = self._get_file_path(filename, folder)
            if file_path.exists():
                file_path.unlink()
                logger.info(f"Deleted file {filename}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete file {filename}: {e}")
            return False
    
    async def get_download_url(
        self, 
        filename: str, 
        folder: str = "uploads",
        expires_in_seconds: int = 3600
    ) -> str:
        """Get download URL for local file."""
        # For local storage, return the static file URL
        # In production, this would need proper authentication
        return f"/uploads/{folder}/{filename}"
    
    async def file_exists(self, filename: str, folder: str = "uploads") -> bool:
        """Check if file exists locally."""
        file_path = self._get_file_path(filename, folder)
        return file_path.exists()


class S3StorageBackend(StorageBackend):
    """AWS S3 storage backend for production."""
    
    def __init__(self):
        self.bucket_name = settings.S3_BUCKET_NAME
        self.region = settings.AWS_REGION
        if not self.bucket_name:
            raise ValueError("S3_BUCKET_NAME must be configured for S3StorageBackend")
        self.s3_client = boto3.client(
            "s3",
            region_name=self.region,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
        )

    def _generate_unique_filename(self, original_filename: str) -> str:
        """Generate a unique filename while preserving extension."""
        name, ext = os.path.splitext(original_filename)
        unique_id = str(uuid.uuid4())
        return f"{unique_id}{ext}"
    
    async def save_file(
        self, 
        file: UploadFile, 
        folder: str = "uploads"
    ) -> Tuple[str, str, int, Optional[str]]:
        """Save uploaded file to S3."""
        try:
            unique_filename = self._generate_unique_filename(file.filename or "upload")
            object_key = f"{folder}/{unique_filename}"

            content = await file.read()
            file_size = len(content)

            mime_type, _ = mimetypes.guess_type(file.filename or "")

            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=object_key,
                Body=content,
                ContentType=mime_type or "application/octet-stream",
            )

            # Issue 3.3 FIX: Verify S3 object was created successfully
            try:
                head_response = self.s3_client.head_object(
                    Bucket=self.bucket_name,
                    Key=object_key
                )
                s3_size = head_response.get('ContentLength', 0)
                
                if s3_size != file_size:
                    logger.error(
                        f"S3 verification failed: uploaded {file_size} bytes but S3 reports {s3_size} bytes"
                    )
                    # Attempt cleanup
                    self.s3_client.delete_object(Bucket=self.bucket_name, Key=object_key)
                    raise Exception(f"S3 upload verification failed: size mismatch")
                    
                logger.debug(f"S3 upload verified: {object_key} ({s3_size} bytes)")
                
            except self.s3_client.exceptions.ClientError as verify_err:
                error_code = verify_err.response.get('Error', {}).get('Code', '')
                if error_code == '404':
                    logger.error(f"S3 verification failed: object {object_key} not found after put")
                    raise Exception("S3 upload verification failed: object not found")
                raise

            url = f"https://{self.bucket_name}.s3.{self.region}.amazonaws.com/{object_key}"

            logger.info(f"Uploaded file {file.filename} to S3 as {object_key} ({file_size} bytes)")

            return unique_filename, url, file_size, mime_type

        except Exception as e:
            logger.error(f"Failed to upload file {file.filename} to S3: {e}")
            raise
    
    async def delete_file(self, filename: str, folder: str = "uploads") -> bool:
        """Delete file from S3."""
        object_key = f"{folder}/{filename}"
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=object_key)
            logger.info(f"Deleted S3 object {object_key}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete S3 object {object_key}: {e}")
            return False
    
    async def get_download_url(
        self, 
        filename: str, 
        folder: str = "uploads",
        expires_in_seconds: int = 3600
    ) -> str:
        """Get signed download URL for S3 file."""
        object_key = f"{folder}/{filename}"
        try:
            url = self.s3_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": object_key},
                ExpiresIn=expires_in_seconds,
            )
            return url
        except Exception as e:
            logger.error(f"Failed to generate presigned URL for {object_key}: {e}")
            raise
    
    async def file_exists(self, filename: str, folder: str = "uploads") -> bool:
        """Check if file exists in S3."""
        object_key = f"{folder}/{filename}"
        try:
            self.s3_client.head_object(Bucket=self.bucket_name, Key=object_key)
            return True
        except self.s3_client.exceptions.ClientError:
            return False
        except Exception as e:
            logger.error(f"Error checking existence of S3 object {object_key}: {e}")
            return False


# Storage backend factory
def get_storage_backend() -> StorageBackend:
    """Get the appropriate storage backend based on settings."""
    # For now, always return local storage
    # In production, this would check environment variables
    # and return S3Backend if configured
    if settings.S3_BUCKET_NAME:
        return S3StorageBackend()
    return LocalStorageBackend()


# File validation utilities
class FileValidator:
    """Utility class for validating uploaded files."""
    
    # Allowed file types
    ALLOWED_IMAGE_TYPES = {
        "image/jpeg", "image/jpg", "image/png", "image/gif", "image/webp"
    }
    ALLOWED_VIDEO_TYPES = {
        "video/mp4", "video/avi", "video/mov", "video/wmv", "video/webm"
    }
    ALLOWED_EXTENSIONS = {
        ".jpg", ".jpeg", ".png", ".gif", ".webp",  # Images
        ".mp4", ".avi", ".mov", ".wmv", ".webm"    # Videos
    }
    
    # File size limits (in bytes)
    MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10MB
    MAX_VIDEO_SIZE = 100 * 1024 * 1024  # 100MB
    
    @classmethod
    def validate_file(cls, file: UploadFile) -> Tuple[bool, Optional[str]]:
        """
        Validate uploaded file.
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not file.filename:
            return False, "Filename is required"
        
        # Check file extension
        _, ext = os.path.splitext(file.filename.lower())
        if ext not in cls.ALLOWED_EXTENSIONS:
            return False, f"File extension {ext} not allowed"
        
        # Check file size (this is approximate, actual size checked during upload)
        if hasattr(file, 'size') and file.size:
            if ext in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
                if file.size > cls.MAX_IMAGE_SIZE:
                    return False, f"Image files must be smaller than {cls.MAX_IMAGE_SIZE // (1024*1024)}MB"
            else:
                if file.size > cls.MAX_VIDEO_SIZE:
                    return False, f"Video files must be smaller than {cls.MAX_VIDEO_SIZE // (1024*1024)}MB"
        
        return True, None
    
    @classmethod
    def get_media_type_from_mime(cls, mime_type: Optional[str]) -> str:
        """Determine media type from MIME type."""
        if not mime_type:
            return "photo"  # Default to photo
        
        if mime_type.startswith("video/"):
            return "video"
        else:
            return "photo"


# Global storage instance
storage = get_storage_backend()
