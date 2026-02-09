import boto3
import os
import sys
import logging
from botocore.exceptions import ClientError, NoCredentialsError

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

# Load env vars safely (assuming they are already loaded in environment or .env file is handled by uv/user)
# For this script we rely on os.environ. usually 'uv run' loads .env if python-dotenv is there or we can explicit load it.
# Let's try to load .env manually to be safe if python-dotenv is installed, otherwise rely on system env.
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

def verify_rekognition():
    print("="*60)
    print("SnapKid AWS Rekognition Verification")
    print("="*60)

    # 1. Check Credentials
    print("\n[1/4] Checking AWS Credentials...")
    aws_access_key = os.getenv("AWS_ACCESS_KEY_ID")
    aws_secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
    aws_region = os.getenv("AWS_REGION", "ap-south-1")
    collection_id = os.getenv("AWS_REKOGNITION_COLLECTION_ID")

    if not aws_access_key or not aws_secret_key:
        print("❌ ERROR: AWS Credentials not found in environment variables.")
        return False
    
    print(f"Region: {aws_region}")
    print(f"Collection ID: {collection_id}")
    print("✅ Credentials Present")

    # 2. Initialize Client
    print("\n[2/4] Connecting to AWS Rekognition...")
    try:
        rekognition = boto3.client(
            "rekognition",
            region_name=aws_region,
            aws_access_key_id=aws_access_key,
            aws_secret_access_key=aws_secret_key
        )
        # Simple call to verify auth
        rekognition.list_collections(MaxResults=1)
        print("✅ Connection Established")
    except NoCredentialsError:
        print("❌ ERROR: Invalid Credentials.")
        return False
    except ClientError as e:
        print(f"❌ ERROR: Connection failed: {e}")
        return False
    except Exception as e:
        print(f"❌ ERROR: Unexpected error: {e}")
        return False

    # 3. Check Collection
    print(f"\n[3/4] Verifying Collection '{collection_id}'...")
    if not collection_id:
        print("❌ ERROR: AWS_REKOGNITION_COLLECTION_ID not set.")
        return False

    try:
        # List collections to see if ours exists
        # Note: list_collections returns a list of collection IDs
        found = False
        paginator = rekognition.get_paginator('list_collections')
        for page in paginator.paginate():
            if collection_id in page['CollectionIds']:
                found = True
                break
        
        if found:
            print(f"✅ Collection '{collection_id}' exists.")
        else:
            print(f"❌ ERROR: Collection '{collection_id}' NOT found.")
            print("Tip: You may need to create it using aws cli or code.")
            return False
            
    except ClientError as e:
        print(f"❌ ERROR: Failed to list collections: {e}")
        return False

    # 4. Test Face Detection (Functional Test)
    print("\n[4/4] Testing Face Detection API...")
    try:
        # Use PIL to generate a valid JPEG in memory
        from PIL import Image
        import io
        
        # Create a new RGB image
        img = Image.new('RGB', (100, 100), color = 'white')
        
        # Save to BytesIO object as JPEG
        img_byte_arr = io.BytesIO()
        img.save(img_byte_arr, format='JPEG')
        dummy_jpeg = img_byte_arr.getvalue()
        
        response = rekognition.detect_faces(
            Image={'Bytes': dummy_jpeg},
            Attributes=['DEFAULT']
        )
        print("✅ detect_faces() call successful (HTTP 200).")
        print(f"Faces detected: {len(response['FaceDetails'])}")
        
    except ImportError:
        print("❌ ERROR: Pillow not installed. Cannot generate test image.")
        return False
    except ClientError as e:
        print(f"❌ ERROR: detect_faces failed: {e}")
        return False

    print("\n" + "="*60)
    print("🎉 SUCCESS: AWS Rekognition is correctly configured and working!")
    print("="*60)
    return True

if __name__ == "__main__":
    if verify_rekognition():
        sys.exit(0)
    else:
        sys.exit(1)
