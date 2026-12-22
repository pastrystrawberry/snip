import os
from io import BytesIO
from pathlib import Path

from dotenv import load_dotenv
from minio import Minio

# Load backend/.env explicitly
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(env_path)

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY")
BUCKET_NAME = os.getenv("MINIO_BUCKET_NAME")

if not all([MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY, BUCKET_NAME]):
    raise ValueError("Missing MinIO configuration in .env")

minio_client = Minio(
    MINIO_ENDPOINT,
    access_key=MINIO_ACCESS_KEY,
    secret_key=MINIO_SECRET_KEY,
    secure=os.getenv("MINIO_SECURE", "False").lower() == "true"
)


def create_bucket():
    if not minio_client.bucket_exists(BUCKET_NAME):
        minio_client.make_bucket(BUCKET_NAME)


def upload_bytes(object_name: str, data: bytes, content_type: str) -> None:
    minio_client.put_object(
        BUCKET_NAME,
        object_name,
        BytesIO(data),
        length=len(data),
        content_type=content_type
    )
def generate_presigned_download_url(
    object_name: str,
    expires_seconds: int = 3600
) -> str:
    from datetime import timedelta

    return minio_client.presigned_get_object(
        BUCKET_NAME,
        object_name,
        expires=timedelta(seconds=expires_seconds)
    )
from datetime import timedelta


def generate_presigned_download_url(
    object_name: str,
    expires_seconds: int = 3600
) -> str:
    return minio_client.presigned_get_object(
        BUCKET_NAME,
        object_name,
        expires=timedelta(seconds=expires_seconds)
    )