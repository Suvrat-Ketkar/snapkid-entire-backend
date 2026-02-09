"""Application settings and configuration."""

from typing import List, Optional
from pydantic import Field, validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Database
    DATABASE_URL: str = Field(..., env="DATABASE_URL")
    
    # Application
    APP_NAME: str = Field("SnapKid Backend", env="APP_NAME")
    APP_VERSION: str = Field("1.0.0", env="APP_VERSION")
    DEBUG: bool = Field(False, env="DEBUG")
    SECRET_KEY: str = Field(..., env="SECRET_KEY")
    
    # API
    API_V1_STR: str = Field("/api/v1", env="API_V1_STR")
    CORS_ORIGINS: List[str] = Field(
        ["http://localhost:3000", "http://localhost:8080"], 
        env="CORS_ORIGINS"
    )
    
    # Security
    JWT_SECRET_KEY: str = Field(..., env="JWT_SECRET_KEY")
    JWT_ALGORITHM: str = Field("HS256", env="JWT_ALGORITHM")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(15, env="ACCESS_TOKEN_EXPIRE_MINUTES")
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(7, env="REFRESH_TOKEN_EXPIRE_DAYS")
    
    # OTP
    OTP_EXPIRE_MINUTES: int = Field(5, env="OTP_EXPIRE_MINUTES")
    OTP_LENGTH: int = Field(6, env="OTP_LENGTH")
    
    # Storage (optional for now)
    AWS_ACCESS_KEY_ID: Optional[str] = Field(None, env="AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY: Optional[str] = Field(None, env="AWS_SECRET_ACCESS_KEY")
    AWS_REGION: str = Field("ap-south-1", env="AWS_REGION")
    AWS_S3_BUCKET: Optional[str] = Field(None, env="AWS_S3_BUCKET")
    S3_BUCKET_NAME: Optional[str] = Field(None, env="S3_BUCKET_NAME")

    @validator("S3_BUCKET_NAME", pre=True, always=True)
    def set_s3_bucket(cls, v, values):
        """Fallback to AWS_S3_BUCKET if S3_BUCKET_NAME is not set."""
        if v:
            return v
        return values.get("AWS_S3_BUCKET")
    AWS_REKOGNITION_COLLECTION_ID: Optional[str] = Field(None, env="AWS_REKOGNITION_COLLECTION_ID")
    
    # AI Processing Mode
    # Options: "FULL_REKOGNITION" (use AWS for everything) | "HYBRID_LOCAL" (local detection + AWS matching)
    AI_PROCESSING_MODE: str = Field("FULL_REKOGNITION", env="AI_PROCESSING_MODE")
    
    # Local ML Settings (only used when AI_PROCESSING_MODE=HYBRID_LOCAL)
    LOCAL_FACE_DETECTION_MODEL: str = Field("buffalo_sc", env="LOCAL_FACE_DETECTION_MODEL")
    LOCAL_FACE_DETECTION_SIZE: int = Field(640, env="LOCAL_FACE_DETECTION_SIZE")
    LOCAL_BLUR_THRESHOLD: float = Field(100.0, env="LOCAL_BLUR_THRESHOLD")
    LOCAL_EMOTION_THRESHOLD: float = Field(50.0, env="LOCAL_EMOTION_THRESHOLD")
    LOCAL_HSEMOTION_MODEL: str = Field("enet_b0_8_best_afew", env="LOCAL_HSEMOTION_MODEL")
    
    # SMS Provider (optional for now)
    SMS_PROVIDER: str = Field("twilio", env="SMS_PROVIDER")
    TWILIO_ACCOUNT_SID: Optional[str] = Field(None, env="TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN: Optional[str] = Field(None, env="TWILIO_AUTH_TOKEN")
    TWILIO_PHONE_NUMBER: Optional[str] = Field(None, env="TWILIO_PHONE_NUMBER")
    
    @validator("CORS_ORIGINS", pre=True)
    def assemble_cors_origins(cls, v):
        """Parse CORS origins from string or list."""
        if isinstance(v, str):
            return [i.strip() for i in v.split(",")]
        return v
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"


# Global settings instance
settings = Settings()
