import json
import os
import uuid
from minio import Minio

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin123")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "social-media-assets")
MINIO_PUBLIC_URL = os.getenv("MINIO_PUBLIC_URL", "http://localhost:9000")

minio_client = Minio(
    MINIO_ENDPOINT,
    access_key=MINIO_ACCESS_KEY,
    secret_key=MINIO_SECRET_KEY,
    secure=False,
)


def ensure_bucket() -> None:
    if not minio_client.bucket_exists(MINIO_BUCKET):
        minio_client.make_bucket(MINIO_BUCKET)
        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": ["*"]},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{MINIO_BUCKET}/*"],
                }
            ],
        }
        minio_client.set_bucket_policy(MINIO_BUCKET, json.dumps(policy))


def upload_video_file(local_path: str, folder: str = "videos") -> str:
    ensure_bucket()
    object_name = f"{folder}/{uuid.uuid4().hex}.mp4"
    minio_client.fput_object(
        MINIO_BUCKET,
        object_name,
        local_path,
        content_type="video/mp4",
    )
    return f"{MINIO_PUBLIC_URL}/{MINIO_BUCKET}/{object_name}"