"""
Backblaze B2 S3-Compatible Private Object Storage Service.

Implements a clean storage provider abstraction using boto3 with Signature Version 4
against Backblaze B2 (`https://s3.us-east-005.backblazeb2.com`, region `us-east-005`).

Security & Architecture invariants:
- Credentials stay strictly backend-only (read from environment Settings).
- Never logs secret keys or signed URL query signatures.
- Generates backend-controlled UUID object keys scoped to user/asset type.
- Refuses to upload any object exceeding `MAX_STORED_IMAGE_BYTES` (511,999 bytes).
- Keeps bucket private; delivery is exclusively via short-lived signed GET URLs.
"""

import logging
import re
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
from uuid import UUID
import uuid

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings

logger = logging.getLogger(__name__)


class StorageError(RuntimeError):
    """Base error for object storage failures."""


class StorageConfigurationError(StorageError):
    """Raised when Backblaze B2 configuration or scoped credentials are missing/invalid."""


class BackblazeB2StorageService:
    """
    S3-compatible object storage adapter targeting Backblaze B2 private bucket.
    Supports dependency injection of an S3-compatible client for offline unit testing.
    """

    def __init__(self, s3_client: Optional[Any] = None):
        self._injected_client = s3_client
        self._client = None

    @property
    def bucket_name(self) -> str:
        return (settings.B2_BUCKET_NAME or "tailorbird-media-production").strip()

    @property
    def endpoint_url(self) -> str:
        return (settings.B2_ENDPOINT_URL or "https://s3.us-east-005.backblazeb2.com").strip()

    @property
    def region_name(self) -> str:
        return (settings.B2_REGION or "us-east-005").strip()

    def _validate_configuration(self) -> None:
        if self._injected_client is not None:
            return
        if (settings.STORAGE_PROVIDER or "").strip().lower() != "backblaze_b2":
            raise StorageConfigurationError(
                f"Unsupported STORAGE_PROVIDER '{settings.STORAGE_PROVIDER}'. Expected 'backblaze_b2'."
            )
        if not settings.B2_APPLICATION_KEY_ID.strip() or not settings.B2_APPLICATION_KEY.strip():
            raise StorageConfigurationError(
                "Backblaze B2 credentials (B2_APPLICATION_KEY_ID / B2_APPLICATION_KEY) are not configured."
            )
        if not self.bucket_name or not self.endpoint_url:
            raise StorageConfigurationError(
                "Backblaze B2 bucket name or endpoint URL is missing."
            )

    def _get_client(self):
        if self._injected_client is not None:
            return self._injected_client

        self._validate_configuration()
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                region_name=self.region_name,
                aws_access_key_id=settings.B2_APPLICATION_KEY_ID.strip(),
                aws_secret_access_key=settings.B2_APPLICATION_KEY.strip(),
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "virtual"},
                    connect_timeout=5,
                    read_timeout=15,
                    retries={"max_attempts": 2, "mode": "standard"},
                ),
            )
        return self._client

    @staticmethod
    def _sanitize_ext(extension: str) -> str:
        clean = re.sub(r"[^a-z0-9]", "", (extension or "webp").lower().lstrip("."))
        return clean if clean in ("webp", "jpg", "jpeg", "png", "gif") else "webp"

    @classmethod
    def generate_object_key(
        cls,
        user_id: UUID,
        asset_type: str,
        image_uuid: Optional[UUID] = None,
        extension: str = "webp",
        entity_id: Optional[UUID] = None,
    ) -> str:
        """
        Construct backend-controlled UUID-based object keys.
        Never trusts or embeds client-supplied filenames.
        """
        uid = str(user_id)
        img_id = str(image_uuid or uuid.uuid4())
        ext = cls._sanitize_ext(extension)
        atype = (asset_type or "media").lower().strip()

        if atype == "wardrobe":
            return f"users/{uid}/wardrobe/{img_id}.{ext}"
        if atype == "profile":
            return f"users/{uid}/profile/{img_id}.{ext}"
        return f"users/{uid}/media/{img_id}.{ext}"

    def upload_bytes(
        self,
        object_key: str,
        data: bytes,
        content_type: str,
        metadata: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Upload a single optimized image byte payload to private B2 bucket.
        Enforces MAX_STORED_IMAGE_BYTES (511,999 bytes) unconditionally.
        """
        if not data:
            raise ValueError("Cannot upload empty image payload.")

        max_allowed = settings.MAX_STORED_IMAGE_BYTES
        if len(data) > max_allowed:
            raise ValueError(
                f"Refusing B2 upload: payload ({len(data)} bytes) exceeds strict {max_allowed} byte limit."
            )

        client = self._get_client()
        put_kwargs: Dict[str, Any] = {
            "Bucket": self.bucket_name,
            "Key": object_key,
            "Body": data,
            "ContentType": content_type,
        }
        if metadata:
            # S3 metadata values must be ASCII strings
            put_kwargs["Metadata"] = {str(k): str(v) for k, v in metadata.items() if v is not None}

        try:
            resp = client.put_object(**put_kwargs)
            logger.info(
                f"[B2Storage:PutObject] key={object_key} size_bytes={len(data)} content_type={content_type}"
            )
            return {
                "bucket": self.bucket_name,
                "object_key": object_key,
                "etag": (resp.get("ETag") or "").strip('"') if isinstance(resp, dict) else None,
                "size_bytes": len(data),
            }
        except (ClientError, BotoCoreError) as err:
            logger.error(f"[B2Storage:PutError] key={object_key} err={type(err).__name__}")
            raise StorageError("Failed to store image object in Backblaze B2.") from err

    def generate_signed_get_url(
        self,
        object_key: str,
        expires_in: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Generate a short-lived SigV4 presigned GET URL for private object delivery.
        Never logs the signed URL query string.
        """
        ttl = int(expires_in or settings.B2_SIGNED_URL_EXPIRY_SECONDS or 300)
        ttl = max(30, min(ttl, 3600))
        client = self._get_client()
        try:
            url = client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": object_key},
                ExpiresIn=ttl,
            )
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
            logger.debug(f"[B2Storage:SignedGet] key={object_key} expires_in={ttl}s")
            return {
                "signed_url": url,
                "expires_in": ttl,
                "expires_at": expires_at,
            }
        except (ClientError, BotoCoreError) as err:
            logger.error(f"[B2Storage:SignGetError] key={object_key} err={type(err).__name__}")
            raise StorageError("Failed to generate signed image URL.") from err

    def generate_signed_put_url(
        self,
        object_key: str,
        content_type: str,
        expires_in: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Generate a short-lived SigV4 presigned PUT URL for direct optimized browser upload.
        """
        ttl = int(expires_in or settings.B2_UPLOAD_URL_EXPIRY_SECONDS or 600)
        ttl = max(60, min(ttl, 1800))
        client = self._get_client()
        try:
            url = client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self.bucket_name,
                    "Key": object_key,
                    "ContentType": content_type,
                },
                ExpiresIn=ttl,
            )
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
            logger.debug(f"[B2Storage:SignedPut] key={object_key} expires_in={ttl}s")
            return {
                "upload_url": url,
                "expires_in": ttl,
                "expires_at": expires_at,
                "required_headers": {"Content-Type": content_type},
            }
        except (ClientError, BotoCoreError) as err:
            logger.error(f"[B2Storage:SignPutError] key={object_key} err={type(err).__name__}")
            raise StorageError("Failed to generate signed upload URL.") from err

    def object_exists(self, object_key: str) -> bool:
        """Check whether object_key exists in B2 without downloading bytes."""
        try:
            self.get_object_metadata(object_key)
            return True
        except FileNotFoundError:
            return False

    def get_object_metadata(self, object_key: str) -> Dict[str, Any]:
        """Retrieve object metadata (ContentLength, ContentType, ETag, LastModified)."""
        client = self._get_client()
        try:
            resp = client.head_object(Bucket=self.bucket_name, Key=object_key)
            return {
                "bucket": self.bucket_name,
                "object_key": object_key,
                "content_length": int(resp.get("ContentLength", 0)),
                "content_type": resp.get("ContentType", "application/octet-stream"),
                "etag": (resp.get("ETag") or "").strip('"'),
                "last_modified": resp.get("LastModified"),
            }
        except ClientError as ce:
            code = str(ce.response.get("Error", {}).get("Code", ""))
            if code in ("404", "NoSuchKey", "NotFound"):
                raise FileNotFoundError(f"Object not found in B2: {object_key}") from ce
            logger.error(f"[B2Storage:HeadError] key={object_key} code={code}")
            raise StorageError("Failed to inspect object metadata in Backblaze B2.") from ce
        except BotoCoreError as err:
            logger.error(f"[B2Storage:HeadError] key={object_key} err={type(err).__name__}")
            raise StorageError("Failed to inspect object metadata in Backblaze B2.") from err

    def get_object_bytes(self, object_key: str) -> bytes:
        """
        Download object bytes from Backblaze B2 for backend AI inference / image processing.
        Never used for ordinary frontend image delivery when signed URLs are available.
        """
        client = self._get_client()
        try:
            resp = client.get_object(Bucket=self.bucket_name, Key=object_key)
            body = resp["Body"].read()
            return body
        except ClientError as ce:
            code = str(ce.response.get("Error", {}).get("Code", ""))
            if code in ("404", "NoSuchKey", "NotFound"):
                raise FileNotFoundError(f"Object not found in B2: {object_key}") from ce
            message = str(ce.response.get("Error", {}).get("Message", "")).lower()
            if code == "AccessDenied" and "cap" in message and ("bandwidth" in message or "transaction" in message):
                raise StorageError("Image storage has reached its download or transaction limit. Retry after the limit resets. You do not need to upload again.") from ce
            if code == "AccessDenied":
                raise StorageError("Image storage denied read access. Ask the administrator to check storage permissions.") from ce
            raise StorageError("Failed to retrieve image object from Backblaze B2.") from ce
        except BotoCoreError as err:
            raise StorageError("Failed to retrieve image object from Backblaze B2.") from err

    def delete_object(self, object_key: str) -> bool:
        """Delete an object from private B2 bucket."""
        client = self._get_client()
        try:
            client.delete_object(Bucket=self.bucket_name, Key=object_key)
            logger.info(f"[B2Storage:DeleteObject] key={object_key}")
            return True
        except (ClientError, BotoCoreError) as err:
            logger.error(f"[B2Storage:DeleteError] key={object_key} err={type(err).__name__}")
            raise StorageError("Failed to delete object from Backblaze B2.") from err


storage_service = BackblazeB2StorageService()
