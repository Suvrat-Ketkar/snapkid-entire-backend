
import asyncio
import boto3
import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.settings import settings

def cleanup_s3():
    """Delete all objects from S3 bucket"""
    print(f"Connecting to S3 bucket: {settings.S3_BUCKET_NAME}")
    s3_client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    
    # List and delete all objects
    print("Listing all objects in S3 bucket...")
    paginator = s3_client.get_paginator('list_objects_v2')
    pages = paginator.paginate(Bucket=settings.S3_BUCKET_NAME)
    
    deleted_count = 0
    for page in pages:
        if 'Contents' not in page:
            continue
            
        objects = [{'Key': obj['Key']} for obj in page['Contents']]
        if objects:
            print(f"Deleting {len(objects)} objects...")
            response = s3_client.delete_objects(
                Bucket=settings.S3_BUCKET_NAME,
                Delete={'Objects': objects}
            )
            deleted_count += len(response.get('Deleted', []))
    
    print(f"✓ S3 Cleanup Complete: {deleted_count} objects deleted")

def cleanup_rekognition():
    """Delete all faces from Rekognition collection"""
    print(f"Connecting to Rekognition collection: {settings.AWS_REKOGNITION_COLLECTION_ID}")
    rekognition_client = boto3.client(
        "rekognition",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )
    
    # List all faces
    print("Listing all faces in Rekognition collection...")
    face_ids = []
    
    try:
        paginator = rekognition_client.get_paginator('list_faces')
        pages = paginator.paginate(CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID)
        
        for page in pages:
            face_ids.extend([face['FaceId'] for face in page.get('Faces', [])])
        
        print(f"Found {len(face_ids)} faces")
        
        # Delete faces in batches of 4096 (AWS limit)
        deleted_count = 0
        batch_size = 4096
        
        for i in range(0, len(face_ids), batch_size):
            batch = face_ids[i:i+batch_size]
            print(f"Deleting batch of {len(batch)} faces...")
            response = rekognition_client.delete_faces(
                CollectionId=settings.AWS_REKOGNITION_COLLECTION_ID,
                FaceIds=batch
            )
            deleted_count += len(response.get('DeletedFaces', []))
        
        print(f"✓ Rekognition Cleanup Complete: {deleted_count} faces deleted")
        
    except rekognition_client.exceptions.ResourceNotFoundException:
        print(f"⚠ Collection '{settings.AWS_REKOGNITION_COLLECTION_ID}' not found")

def main():
    print("=" * 60)
    print("AWS CLEANUP SCRIPT")
    print("=" * 60)
    print(f"S3 Bucket: {settings.S3_BUCKET_NAME}")
    print(f"Rekognition Collection: {settings.AWS_REKOGNITION_COLLECTION_ID}")
    print("=" * 60)
    
    # Confirm
    response = input("\n⚠️  WARNING: This will delete ALL data. Continue? (yes/no): ")
    if response.lower() != 'yes':
        print("Cleanup cancelled.")
        return
    
    print("\nStarting cleanup...")
    
    # Clean S3
    print("\n[1/2] Cleaning S3...")
    cleanup_s3()
    
    # Clean Rekognition
    print("\n[2/2] Cleaning Rekognition...")
    cleanup_rekognition()
    
    print("\n" + "=" * 60)
    print("✓ AWS Cleanup Complete!")
    print("=" * 60)

if __name__ == "__main__":
    main()
