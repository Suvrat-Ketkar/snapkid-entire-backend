import boto3
import os
from dotenv import load_dotenv

def verify_auth():
    load_dotenv()
    
    # Debug: print loaded values (partially masked)
    key = os.getenv("AWS_ACCESS_KEY_ID", "")
    secret = os.getenv("AWS_SECRET_ACCESS_KEY", "")
    print(f"Loaded Access Key: '{key}' (Length: {len(key)})")
    print(f"Loaded Secret Key: '{secret[:4]}...{secret[-4:]}' (Length: {len(secret)})")
    
    try:
        sts = boto3.client(
            'sts', 
            aws_access_key_id=key,
            aws_secret_access_key=secret,
            region_name=os.getenv('AWS_REGION')
        )
        identity = sts.get_caller_identity()
        print("\n✅ Authentication Successful!")
        print(f"Account: {identity['Account']}")
        print(f"ARN: {identity['Arn']}")
        print(f"UseId: {identity['UserId']}")
    except Exception as e:
        print(f"\n❌ Authentication Failed: {e}")

if __name__ == "__main__":
    verify_auth()
