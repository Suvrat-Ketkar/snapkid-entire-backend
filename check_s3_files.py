import boto3
import os
from dotenv import load_dotenv

load_dotenv()

def list_s3_files():
    access_key = os.getenv("AWS_ACCESS_KEY_ID")
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
    region = os.getenv("AWS_REGION")
    bucket_name = os.getenv("S3_BUCKET_NAME")

    print(f"Listing files in S3 bucket: {bucket_name}")

    session = boto3.Session(
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region
    )

    s3 = session.client("s3")

    try:
        response = s3.list_objects_v2(Bucket=bucket_name)
        if 'Contents' in response:
            print(f"Total objects found: {len(response['Contents'])}")
            for obj in response['Contents']:
                print(f" - {obj['Key']} ({obj['Size']} bytes)")
        else:
            print("❌ No objects found in bucket.")
    except Exception as e:
        print(f"❌ S3 Error: {e}")

if __name__ == "__main__":
    list_s3_files()
