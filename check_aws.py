import boto3
import os
from dotenv import load_dotenv

load_dotenv()

def check_aws():
    access_key = os.getenv("AWS_ACCESS_KEY_ID")
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
    region = os.getenv("AWS_REGION")
    collection_id = os.getenv("AWS_REKOGNITION_COLLECTION_ID")
    bucket_name = os.getenv("S3_BUCKET_NAME")

    print(f"Checking AWS Configuration...")
    print(f"Region: {region}")
    print(f"Bucket: {bucket_name}")
    print(f"Collection: {collection_id}")

    session = boto3.Session(
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region
    )

    rekognition = session.client("rekognition")
    s3 = session.client("s3")

    try:
        # Check S3
        print(f"\nChecking S3 bucket '{bucket_name}'...")
        s3.head_bucket(Bucket=bucket_name)
        print(f"✅ S3 Bucket '{bucket_name}' exists and is accessible.")
    except Exception as e:
        print(f"❌ S3 Bucket error: {e}")

    try:
        # Check Rekognition Collections
        print(f"\nListing Rekognition collections...")
        response = rekognition.list_collections()
        collections = response.get("CollectionIds", [])
        print(f"Collections found: {collections}")

        if collection_id in collections:
            print(f"✅ Collection '{collection_id}' exists.")
        else:
            print(f"❌ Collection '{collection_id}' NOT found.")
            # Try to create it?
            # rekognition.create_collection(CollectionId=collection_id)
    except Exception as e:
        print(f"❌ Rekognition error: {e}")

if __name__ == "__main__":
    check_aws()
