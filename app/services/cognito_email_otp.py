import os
import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

load_dotenv()
AWS_REGION = os.getenv("AWS_REGION","ap-south-1")
USER_POOL_ID = os.getenv("USER_POOL_ID")
CLIENT_ID = os.getenv("CLIENT_ID")

cognito = boto3.client("cognito-idp", region_name=AWS_REGION)

def start_email_auth(email: str):
    """Start Cognito email OTP auth flow."""
    try:
        # Check if email exists in user pool
        list_resp = cognito.list_users(
            UserPoolId=USER_POOL_ID,
            Filter=f'email = "{email}"',
            Limit=1
        )
        if not list_resp.get("Users"):
            return None, "email_not_found"

        # Initiate auth with email OTP
        init_resp = cognito.admin_initiate_auth(
            UserPoolId=USER_POOL_ID,
            ClientId=CLIENT_ID,
            AuthFlow="USER_AUTH",
            AuthParameters={
                "USERNAME": email,
                "PREFERRED_CHALLENGE": "EMAIL_OTP"
            }
        )
        return {
            "challenge": init_resp.get("ChallengeName"),
            "session": init_resp.get("Session"),
            "challengeParameters": init_resp.get("ChallengeParameters", {})
        }, None

    except ClientError as e:
        return None, str(e)

def verify_email_otp(email: str, otp: str, session: str):
    """Verify Cognito email OTP."""
    try:
        resp = cognito.admin_respond_to_auth_challenge(
            UserPoolId=USER_POOL_ID,
            ClientId=CLIENT_ID,
            ChallengeName="EMAIL_OTP",
            ChallengeResponses={
                "USERNAME": email,
                "EMAIL_OTP_CODE": otp
            },
            Session=session
        )
        if "AuthenticationResult" in resp:
            return resp["AuthenticationResult"], None
        else:
            return None, "challenge_pending"
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ["CodeMismatchException", "NotAuthorizedException", "ExpiredCodeException"]:
            return None, "invalid_otp"
        return None, str(e)