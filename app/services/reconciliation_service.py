"""Reconciliation service for S3-DB-Rekognition consistency."""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from uuid import UUID

import boto3
from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import settings
from app.models.media import Media
from app.models.student import StudentFace
from app.core.database import AsyncSessionLocal

logger = logging.getLogger(__name__)


async def reconcile_s3_media(dry_run: bool = True) -> Dict[str, any]:
    """
    P0 FIX Issue 7.1: Reconcile S3 objects with Media records.
    
    Finds and optionally cleans up orphaned S3 objects that have no corresponding
    database records.
    
    Args:
        dry_run: If True, only report orphans without deleting
        
    Returns:
        Dict with counts of orphaned objects and actions taken
    """
    if not settings.AWS_ACCESS_KEY_ID or not settings.S3_BUCKET_NAME:
        logger.warning("S3 not configured, skipping reconciliation")
        return {"error": "S3 not configured"}
    
    s3_client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
       aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    
    orphaned_objects = []
    total_s3_objects = 0
    
    async with AsyncSessionLocal() as session:
        try:
            # List all objects in S3 bucket
            paginator = s3_client.get_paginator('list_objects_v2')
            pages = paginator.paginate(Bucket=settings.S3_BUCKET_NAME)
            
            for page in pages:
                if 'Contents' not in page:
                    continue
                    
                for obj in page['Contents']:
                    key = obj['Key']
                    total_s3_objects += 1
                    
                    # Skip folder markers and non-media files
                    if key.endswith('/') or key.startswith('students_images/'):
                        continue
                    
                    # Extract filename from key (format: branch_id/filename)
                    parts = key.split('/')
                    if len(parts) != 2:
                        continue
                    
                    filename = parts[1]
                    
                    # Check if Media record exists
                    result = await session.execute(
                        select(Media).where(Media.filename == filename)
                    )
                    media = result.scalar_one_or_none()
                    
                    if not media:
                        orphaned_objects.append({
                            'key': key,
                            'size': obj['Size'],
                            'last_modified': obj['LastModified']
                        })
            
            # Optionally delete orphaned objects
            deleted_count = 0
            if not dry_run and orphaned_objects:
                for obj in orphaned_objects:
                    try:
                        s3_client.delete_object(Bucket=settings.S3_BUCKET_NAME, Key=obj['key'])
                        deleted_count += 1
                        logger.info(f"Deleted orphaned S3 object: {obj['key']}")
                    except Exception as e:
                        logger.error(f"Failed to delete {obj['key']}: {e}")
            
            return {
                "total_s3_objects": total_s3_objects,
                "orphaned_count": len(orphaned_objects),
                "deleted_count": deleted_count,
                "dry_run": dry_run,
                "orphaned_objects": orphaned_objects[:100]  # Limit to first 100
            }
            
        except Exception as e:
            logger.error(f"S3 reconciliation failed: {e}")
            return {"error": str(e)}


async def reconcile_rekognition_faces(dry_run: bool = True) -> Dict[str, any]:
    """
    P0 FIX Issue 7.1: Reconcile Rekognition faces with StudentFace records.
    
    Finds and optionally cleans up orphaned Rekognition faces that have no
    corresponding database records.
    
    Args:
        dry_run: If True, only report orphans without deleting
        
    Returns:
        Dict with counts of orphaned faces and actions taken
    """
    if not settings.AWS_ACCESS_KEY_ID or not settings.AWS_REKOGNITION_COLLECTION_ID:
        logger.warning("Rekognition not configured, skipping reconciliation")
        return {"error": "Rekognition not configured"}
    
    rekognition = boto3.client(
        "rekognition",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    
    orphaned_faces = []
    total_rekognition_faces = 0
    
    async with AsyncSessionLocal() as session:
        try:
            # List all faces in Rekognition collection
            response = rekognition.list_faces(
                CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
                MaxResults=1000
            )
            
            faces = response.get('Faces', [])
            total_rekognition_faces = len(faces)
            
            # Handle pagination if more than 1000 faces
            while 'NextToken' in response:
                response = rekognition.list_faces(
                    CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
                    NextToken=response['NextToken'],
                    MaxResults=1000
                )
                faces.extend(response.get('Faces', []))
                total_rekognition_faces = len(faces)
            
            # Check each face against database
            for face in faces:
                face_id = face['FaceId']
                
                result = await session.execute(
                    select(StudentFace).where(StudentFace.face_id == face_id)
                )
                student_face = result.scalar_one_or_none()
                
                if not student_face:
                    orphaned_faces.append({
                        'face_id': face_id,
                        'external_image_id': face.get('ExternalImageId')
                    })
            
            # Optionally delete orphaned faces
            deleted_count = 0
            if not dry_run and orphaned_faces:
                # Delete in batches of 4096 (AWS limit)
                batch_size = 4096
                for i in range(0, len(orphaned_faces), batch_size):
                    batch = orphaned_faces[i:i+batch_size]
                    face_ids = [f['face_id'] for f in batch]
                    
                    try:
                        rekognition.delete_faces(
                            CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
                            FaceIds=face_ids
                        )
                        deleted_count += len(face_ids)
                        logger.info(f"Deleted {len(face_ids)} orphaned Rekognition faces")
                    except Exception as e:
                        logger.error(f"Failed to delete Rekognition faces batch: {e}")
            
            return {
                "total_rekognition_faces": total_rekognition_faces,
                "orphaned_count": len(orphaned_faces),
                "deleted_count": deleted_count,
                "dry_run": dry_run,
                "orphaned_faces": orphaned_faces[:100]  # Limit to first 100
            }
            
        except ClientError as e:
            logger.error(f"Rekognition reconciliation failed: {e}")
            return {"error": str(e)}


async def run_full_reconciliation(dry_run: bool = True) -> Dict[str, any]:
    """
    P0 FIX Issue 7.1: Run complete reconciliation across S3 and Rekognition.
    
    This function should be scheduled to run periodically (e.g., weekly).
    
    Args:
        dry_run: If True, only report orphans without deleting
        
    Returns:
        Combined results from all reconciliation checks
    """
    logger.info(f"Starting full reconciliation (dry_run={dry_run})")
    
    s3_results = await reconcile_s3_media(dry_run)
    rekognition_results = await reconcile_rekognition_faces(dry_run)
    
    return {
        "timestamp": datetime.utcnow().isoformat(),
        "dry_run": dry_run,
        "s3": s3_results,
        "rekognition": rekognition_results
    }
