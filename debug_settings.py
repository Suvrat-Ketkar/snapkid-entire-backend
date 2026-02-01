import sys
import os

# Add current directory to path so we can import app
sys.path.append(os.getcwd())

from app.core.settings import settings

def debug_settings():
    print("🔍 Debugging App Settings Loading...")
    print(f"Current Working Directory: {os.getcwd()}")
    
    # Check what pydantic Loaded
    print(f"\n[Settings Object Values]")
    print(f"AWS_REGION: '{settings.AWS_REGION}'")
    
    key = settings.AWS_ACCESS_KEY_ID
    if key:
        print(f"AWS_ACCESS_KEY_ID: '{key}' (Length: {len(key)})")
        print(f"  -> First char: '{key[0]}', Last char: '{key[-1]}'")
    else:
        print("AWS_ACCESS_KEY_ID: None")

    secret = settings.AWS_SECRET_ACCESS_KEY
    if secret:
        print(f"AWS_SECRET_ACCESS_KEY: '{secret[:4]}...{secret[-4:]}'")
    else:
        print("AWS_SECRET_ACCESS_KEY: None")
        
    print(f"S3_BUCKET_NAME: '{settings.S3_BUCKET_NAME}'")
    print(f"AWS_REKOGNITION_COLLECTION_ID: '{settings.AWS_REKOGNITION_COLLECTION_ID}'")

    print(f"\n[Environment Variables (os.environ)]")
    # Check raw env vars
    raw_key = os.environ.get("AWS_ACCESS_KEY_ID")
    if raw_key:
         print(f"Raw AWS_ACCESS_KEY_ID: '{raw_key}'")
    else:
         print("Raw AWS_ACCESS_KEY_ID: Not in os.environ")

if __name__ == "__main__":
    debug_settings()
