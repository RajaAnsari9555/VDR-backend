import hashlib
import logging
import os
import shutil

import boto3
from botocore.config import Config
from django.conf import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Detect whether to use MinIO/S3 or local filesystem
# ---------------------------------------------------------------------------
USE_LOCAL_STORAGE = getattr(settings, "USE_LOCAL_STORAGE", False)

# Auto-detect: if MinIO endpoint is unreachable, fall back to local
if not USE_LOCAL_STORAGE:
    try:
        client = boto3.client(
            "s3",
            endpoint_url=settings.AWS_S3_ENDPOINT_URL,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME,
            config=Config(signature_version="s3v4", connect_timeout=2, read_timeout=2),
        )
        client.list_buckets()
        logger.info("MinIO/S3 connection OK — using S3 storage.")
    except Exception:
        USE_LOCAL_STORAGE = True
        logger.warning("MinIO/S3 unreachable — falling back to local filesystem storage.")


# Local storage directory
LOCAL_STORAGE_DIR = os.path.join(settings.BASE_DIR, "media", "uploads")


# =============================================================================
# S3/MinIO functions
# =============================================================================


def get_s3_client():
    """Get a configured S3 client for MinIO."""
    return boto3.client(
        "s3",
        endpoint_url=settings.AWS_S3_ENDPOINT_URL,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_S3_REGION_NAME,
        config=Config(signature_version="s3v4"),
    )


# =============================================================================
# Unified storage API (works with both S3 and local filesystem)
# =============================================================================


def ensure_bucket_exists():
    """Ensure the storage bucket/directory exists."""
    if USE_LOCAL_STORAGE:
        os.makedirs(LOCAL_STORAGE_DIR, exist_ok=True)
        return
    client = get_s3_client()
    try:
        client.head_bucket(Bucket=settings.AWS_STORAGE_BUCKET_NAME)
    except client.exceptions.ClientError:
        client.create_bucket(Bucket=settings.AWS_STORAGE_BUCKET_NAME)
        logger.info(f"Created bucket: {settings.AWS_STORAGE_BUCKET_NAME}")


def upload_file_to_storage(file_obj, file_key, content_type):
    """Upload a file to storage (MinIO or local)."""
    if USE_LOCAL_STORAGE:
        dest_path = os.path.join(LOCAL_STORAGE_DIR, file_key)
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        with open(dest_path, "wb") as f:
            for chunk in file_obj.chunks():
                f.write(chunk)
        logger.info(f"Uploaded file locally: {file_key}")
        return

    client = get_s3_client()
    client.upload_fileobj(
        file_obj,
        settings.AWS_STORAGE_BUCKET_NAME,
        file_key,
        ExtraArgs={"ContentType": content_type},
    )
    logger.info(f"Uploaded file to S3: {file_key}")


def delete_file_from_storage(file_key):
    """Delete a file from storage (MinIO or local)."""
    if USE_LOCAL_STORAGE:
        dest_path = os.path.join(LOCAL_STORAGE_DIR, file_key)
        if os.path.exists(dest_path):
            os.remove(dest_path)
            logger.info(f"Deleted local file: {file_key}")
        return

    client = get_s3_client()
    client.delete_object(
        Bucket=settings.AWS_STORAGE_BUCKET_NAME,
        Key=file_key,
    )
    logger.info(f"Deleted file from S3: {file_key}")


def generate_download_url(file_key, expires_in=3600):
    """Generate a download URL for a file."""
    if USE_LOCAL_STORAGE:
        # Return a local URL that Django can serve
        return f"/api/v1/filesystem/local-download/{file_key}"

    client = get_s3_client()
    url = client.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": settings.AWS_STORAGE_BUCKET_NAME,
            "Key": file_key,
        },
        ExpiresIn=expires_in,
    )
    return url


def calculate_checksum(file_obj):
    """Calculate SHA-256 checksum of a file."""
    sha256 = hashlib.sha256()
    for chunk in file_obj.chunks():
        sha256.update(chunk)
    file_obj.seek(0)
    return sha256.hexdigest()
