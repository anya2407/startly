
import os
from pathlib import Path

import boto3
from botocore.config import Config

BASE_DIR = Path(__file__).resolve().parent
STORAGE_SOURCES = (
    (BASE_DIR / "media", ""),
    (BASE_DIR / "_private_fundraising", "_private_fundraising"),
    (
        BASE_DIR / "_private_investor_documents",
        "_private_investor_documents",
    ),
)

s3 = boto3.client(
    "s3",
    endpoint_url=os.environ["AWS_S3_ENDPOINT_URL"],
    region_name=os.environ["AWS_S3_REGION_NAME"],
    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    config=Config(s3={"addressing_style": "path"}),
)

bucket = os.environ["AWS_STORAGE_BUCKET_NAME"]

uploaded = 0

for source_dir, prefix in STORAGE_SOURCES:
    if not source_dir.is_dir():
        continue

    for file_path in source_dir.rglob("*"):
        if not file_path.is_file():
            continue

        relative_path = file_path.relative_to(source_dir).as_posix()
        object_key = f"{prefix}/{relative_path}" if prefix else relative_path
        s3.upload_file(str(file_path), bucket, object_key)

        uploaded += 1
        print(f"Uploaded: {object_key}")

print(f"\nSuccessfully uploaded {uploaded} files.")
