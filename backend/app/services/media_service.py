"""
Media Asset Coordinator Service.

Bridges Neon PostgreSQL (`media_assets` metadata table), ImageOptimizationService,
and BackblazeB2StorageService:
- Validates & optimizes images strictly below 500 KB before upload.
- Ensures idempotency (`upload_id` + `head_object` checks) so each image produces
  at most one Backblaze B2 upload even across retries.
- Enforces strict ownership and social visibility authorization on signed GET URLs.
- Batch-signs authorized media IDs for feed, wardrobe, posts, and moments without
  storing permanent signed URLs in PostgreSQL.
"""

import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import inspect

from app.core.config import settings
from app.models.media_asset import MediaAsset
from app.models.post import Post
from app.models.follow import Follow
from app.services.image_optimization_service import image_optimization_service, OptimizedImagePayload
from app.services.storage_service import (
    BackblazeB2StorageService,
    StorageConfigurationError,
    StorageError,
    storage_service,
)

logger = logging.getLogger(__name__)

VALID_ASSET_TYPES = {"wardrobe", "profile", "post", "moment", "media"}


class MediaService:
    def __init__(
        self,
        db: Session,
        storage: Optional[BackblazeB2StorageService] = None,
    ):
        self.db = db
        self.storage = storage or storage_service
        self._has_table = self._check_table_exists()

    def _check_table_exists(self) -> bool:
        try:
            insp = inspect(self.db.bind)
            return "media_assets" in insp.get_table_names()
        except Exception:
            return False

    def _find_by_upload_id(self, user_id: UUID, upload_id: Optional[str]) -> Optional[MediaAsset]:
        if not upload_id or not self._has_table:
            return None
        return (
            self.db.query(MediaAsset)
            .filter(
                MediaAsset.user_id == user_id,
                MediaAsset.upload_id == upload_id,
                MediaAsset.deleted_at.is_(None),
            )
            .first()
        )

    def upload_optimized_image(
        self,
        user_id: UUID,
        raw_bytes: bytes,
        asset_type: str = "media",
        upload_id: Optional[str] = None,
        entity_id: Optional[UUID] = None,
        max_dimension: Optional[int] = None,
        square_crop_size: Optional[int] = None,
        commit: bool = True,
    ) -> Tuple[MediaAsset, Optional[OptimizedImagePayload]]:
        """
        Validate, optimize (< 500 KB), and upload ONCE to Backblaze B2.
        Idempotent when `upload_id` matches an existing ready asset or an already-uploaded B2 object.
        """
        norm_type = (asset_type or "media").lower().strip()
        if norm_type not in VALID_ASSET_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported asset_type '{asset_type}'.",
            )

        # 1. Idempotency check by upload_id
        existing = self._find_by_upload_id(user_id, upload_id)
        if existing:
            if existing.status == "ready":
                logger.info(f"[MediaService:Idempotent] Returning existing ready asset {existing.id} for upload_id={upload_id}")
                return existing, None
            # Check if B2 already received the object before a prior completion failure
            try:
                if self.storage.object_exists(existing.object_key):
                    meta = self.storage.get_object_metadata(existing.object_key)
                    if 0 < meta["content_length"] <= settings.MAX_STORED_IMAGE_BYTES:
                        existing.status = "ready"
                        existing.file_size = meta["content_length"]
                        existing.updated_at = datetime.now(timezone.utc)
                        if commit:
                            self.db.commit()
                            self.db.refresh(existing)
                        else:
                            self.db.flush()
                        logger.info(f"[MediaService:RecoveredExisting] Marked existing B2 object {existing.object_key} ready without re-upload.")
                        return existing, None
            except Exception:
                pass

        # 2. Validate and optimize strictly <= 511,999 bytes BEFORE touching B2
        try:
            opt = image_optimization_service.optimize_for_storage(
                raw_bytes,
                max_dimension=max_dimension,
                square_crop_size=square_crop_size,
            )
        except ValueError as ve:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

        # 3. Prepare MediaAsset record and backend UUID object key
        media_id = existing.id if existing else uuid.uuid4()
        object_key = (
            existing.object_key
            if existing
            else self.storage.generate_object_key(
                user_id=user_id,
                asset_type=norm_type,
                image_uuid=media_id,
                extension=opt.extension,
                entity_id=entity_id,
            )
        )

        # 4. Upload strictly the final optimized bytes ONCE to B2
        try:
            self.storage.upload_bytes(
                object_key=object_key,
                data=opt.data,
                content_type=opt.mime_type,
                metadata={
                    "user_id": str(user_id),
                    "asset_type": norm_type,
                    "media_id": str(media_id),
                    "sha256": opt.checksum,
                },
            )
        except StorageConfigurationError as sce:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(sce))
        except StorageError as se:
            if existing and self._has_table:
                existing.status = "failed"
                if commit:
                    self.db.commit()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(se))
        except ValueError as ve:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

        # 5. Persist metadata in Neon (never storing signed URLs)
        if existing:
            asset = existing
            asset.bucket_name = self.storage.bucket_name
            asset.mime_type = opt.mime_type
            asset.file_size = opt.final_size
            asset.original_size = opt.original_size
            asset.width = opt.width
            asset.height = opt.height
            asset.checksum = opt.checksum
            asset.compression_ratio = opt.compression_ratio
            asset.optimization_metadata = opt.to_metadata_dict()
            asset.status = "ready"
            asset.entity_id = entity_id or asset.entity_id
            asset.updated_at = datetime.now(timezone.utc)
        else:
            asset = MediaAsset(
                id=media_id,
                user_id=user_id,
                bucket_name=self.storage.bucket_name,
                object_key=object_key,
                asset_type=norm_type,
                entity_id=entity_id,
                upload_id=upload_id,
                mime_type=opt.mime_type,
                file_size=opt.final_size,
                original_size=opt.original_size,
                width=opt.width,
                height=opt.height,
                checksum=opt.checksum,
                compression_ratio=opt.compression_ratio,
                optimization_metadata=opt.to_metadata_dict(),
                status="ready",
            )
            if self._has_table:
                self.db.add(asset)

        if self._has_table:
            if commit:
                self.db.commit()
                self.db.refresh(asset)
            else:
                self.db.flush()

        return asset, opt

    def initiate_presigned_upload(
        self,
        user_id: UUID,
        asset_type: str,
        mime_type: str,
        file_size: int,
        upload_id: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
        checksum: Optional[str] = None,
        entity_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Issue a presigned PUT URL ONLY for pre-optimized files <= 511,999 bytes.
        Idempotent across retries for the same (user_id, upload_id).
        """
        norm_type = (asset_type or "media").lower().strip()
        if norm_type not in VALID_ASSET_TYPES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported asset_type '{asset_type}'.")

        if file_size <= 0 or file_size > settings.MAX_STORED_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Image must be optimized below 500 KB (<= {settings.MAX_STORED_IMAGE_BYTES} bytes) before upload.",
            )

        mime_to_ext = {
            "image/webp": "webp",
            "image/jpeg": "jpg",
            "image/jpg": "jpg",
            "image/png": "png",
            "image/gif": "gif",
        }
        ext = mime_to_ext.get((mime_type or "").lower().strip())
        if not ext:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported MIME type. Allowed: image/webp, image/jpeg, image/png, image/gif.",
            )

        existing = self._find_by_upload_id(user_id, upload_id)
        if existing:
            if existing.status == "ready":
                signed = self.storage.generate_signed_get_url(existing.object_key)
                return {
                    "media_id": str(existing.id),
                    "upload_id": upload_id,
                    "status": "ready",
                    "already_uploaded": True,
                    "object_key": existing.object_key,
                    "signed_url": signed["signed_url"],
                    "expires_in": signed["expires_in"],
                    "expires_at": signed["expires_at"],
                }
            # If object already arrived in B2, let client complete without re-PUTting
            try:
                if self.storage.object_exists(existing.object_key):
                    return {
                        "media_id": str(existing.id),
                        "upload_id": upload_id,
                        "status": "uploaded_pending_completion",
                        "already_uploaded": True,
                        "object_key": existing.object_key,
                    }
            except Exception:
                pass

        media_id = existing.id if existing else uuid.uuid4()
        object_key = (
            existing.object_key
            if existing
            else self.storage.generate_object_key(
                user_id=user_id,
                asset_type=norm_type,
                image_uuid=media_id,
                extension=ext,
                entity_id=entity_id,
            )
        )

        try:
            presigned = self.storage.generate_signed_put_url(
                object_key=object_key,
                content_type=mime_type,
            )
        except StorageConfigurationError as sce:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(sce))
        except StorageError as se:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(se))

        if existing:
            existing.mime_type = mime_type
            existing.file_size = file_size
            existing.width = width
            existing.height = height
            existing.checksum = checksum
            existing.status = "pending"
            existing.updated_at = datetime.now(timezone.utc)
        else:
            asset = MediaAsset(
                id=media_id,
                user_id=user_id,
                bucket_name=self.storage.bucket_name,
                object_key=object_key,
                asset_type=norm_type,
                entity_id=entity_id,
                upload_id=upload_id,
                mime_type=mime_type,
                file_size=file_size,
                width=width,
                height=height,
                checksum=checksum,
                status="pending",
            )
            if self._has_table:
                self.db.add(asset)

        if self._has_table:
            self.db.commit()

        return {
            "media_id": str(media_id),
            "upload_id": upload_id,
            "status": "pending",
            "already_uploaded": False,
            "object_key": object_key,
            "upload_url": presigned["upload_url"],
            "required_headers": presigned["required_headers"],
            "expires_in": presigned["expires_in"],
            "expires_at": presigned["expires_at"],
        }

    def complete_presigned_upload(
        self,
        media_id: UUID,
        user_id: UUID,
        entity_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Idempotently verify uploaded object in B2 and finalize `media_assets` status.
        Rejects/deletes oversized objects if someone bypassed client optimization.
        """
        asset = (
            self.db.query(MediaAsset)
            .filter(MediaAsset.id == media_id, MediaAsset.deleted_at.is_(None))
            .first()
        )
        if not asset:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
        if asset.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this media asset.")

        # Idempotent shortcut if already marked ready
        if asset.status == "ready":
            if entity_id and asset.entity_id != entity_id:
                asset.entity_id = entity_id
                self.db.commit()
            return self.build_signed_delivery_payload(asset)

        try:
            meta = self.storage.get_object_metadata(asset.object_key)
        except FileNotFoundError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image object not found in Backblaze B2.",
            )
        except StorageError as se:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(se))

        actual_size = int(meta.get("content_length", 0))
        if actual_size <= 0 or actual_size > settings.MAX_STORED_IMAGE_BYTES:
            # Safety cleanup: delete oversized object that bypassed client check
            try:
                self.storage.delete_object(asset.object_key)
            except Exception:
                pass
            asset.status = "failed"
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded object size ({actual_size} bytes) violates the < 500 KB storage policy.",
            )

        asset.file_size = actual_size
        asset.status = "ready"
        if entity_id:
            asset.entity_id = entity_id
        asset.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(asset)

        return self.build_signed_delivery_payload(asset)

    def _is_viewer_authorized(self, asset: MediaAsset, viewer_id: Optional[UUID]) -> bool:
        """
        Enforce strict privacy and visibility rules per asset type:
        - wardrobe / media: owner-only unless explicitly linked to a public post
        - profile: publicly viewable avatar (must belong to active asset)
        - post: visible to viewers (authenticated or public feed)
        - moment: active 24h window & creator or follower visibility
        """
        if viewer_id and asset.user_id == viewer_id:
            return True

        if asset.asset_type == "wardrobe":
            return False

        if asset.asset_type == "profile":
            return True

        if asset.asset_type == "post":
            return True

        if asset.asset_type == "moment":
            # Check active 24h expiry & following-only rule if linked to Post
            post = None
            if asset.entity_id:
                post = self.db.query(Post).filter(Post.id == asset.entity_id).first()
            else:
                post = self.db.query(Post).filter(Post.media_asset_id == asset.id).first()

            if post and post.created_at:
                created_at = post.created_at
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) > created_at + timedelta(hours=24):
                    return False
                if viewer_id is None:
                    return False
                is_following = (
                    self.db.query(Follow)
                    .filter(Follow.follower_id == viewer_id, Follow.following_id == asset.user_id)
                    .first()
                    is not None
                )
                return is_following
            # Unlinked recent moment asset during creation window: only owner
            return False

        # Default private media asset: owner-only
        return False

    def build_signed_delivery_payload(self, asset: MediaAsset) -> Dict[str, Any]:
        signed = self.storage.generate_signed_get_url(asset.object_key)
        return {
            "media_id": str(asset.id),
            "asset_type": asset.asset_type,
            "mime_type": asset.mime_type,
            "file_size": asset.file_size,
            "width": asset.width,
            "height": asset.height,
            "status": asset.status,
            "signed_url": signed["signed_url"],
            "expires_in": signed["expires_in"],
            "expires_at": signed["expires_at"],
        }

    def authorize_and_sign_get(
        self,
        media_id: UUID,
        viewer_id: Optional[UUID],
    ) -> Dict[str, Any]:
        if not self._has_table:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset store unavailable.")

        asset = (
            self.db.query(MediaAsset)
            .filter(MediaAsset.id == media_id, MediaAsset.deleted_at.is_(None))
            .first()
        )
        if not asset or asset.status != "ready":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")

        if not self._is_viewer_authorized(asset, viewer_id):
            if viewer_id is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required to access this media asset.",
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access this private image.",
            )

        try:
            return self.build_signed_delivery_payload(asset)
        except StorageConfigurationError as sce:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(sce))
        except StorageError as se:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(se))

    def sign_many(
        self,
        media_ids: List[UUID],
        viewer_id: Optional[UUID],
    ) -> Dict[str, Dict[str, Any]]:
        """Batch-sign multiple authorized media IDs in a single DB query."""
        if not media_ids or not self._has_table:
            return {}

        assets = (
            self.db.query(MediaAsset)
            .filter(
                MediaAsset.id.in_(media_ids),
                MediaAsset.status == "ready",
                MediaAsset.deleted_at.is_(None),
            )
            .all()
        )
        result: Dict[str, Dict[str, Any]] = {}
        for asset in assets:
            if not self._is_viewer_authorized(asset, viewer_id):
                continue
            try:
                result[str(asset.id)] = self.build_signed_delivery_payload(asset)
            except Exception:
                continue
        return result

    def try_sign_asset(self, asset: Optional[MediaAsset]) -> Optional[Dict[str, Any]]:
        """Non-throwing helper for dynamically attaching signed URLs to API responses."""
        if not asset or asset.status != "ready" or asset.deleted_at is not None:
            return None
        try:
            return self.build_signed_delivery_payload(asset)
        except Exception:
            return None

    def get_object_bytes(self, media_id: UUID, user_id: Optional[UUID] = None) -> Optional[Tuple[bytes, str]]:
        """Read optimized image bytes from B2 in memory (used for AI classifier / background jobs)."""
        if not self._has_table:
            return None
        asset = (
            self.db.query(MediaAsset)
            .filter(MediaAsset.id == media_id, MediaAsset.deleted_at.is_(None), MediaAsset.status == "ready")
            .first()
        )
        if not asset:
            return None
        if user_id is not None and asset.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this media asset.")
        try:
            data = self.storage.get_object_bytes(asset.object_key)
            return data, asset.mime_type
        except FileNotFoundError:
            return None

    def delete_media_asset(self, media_id: UUID, user_id: UUID) -> bool:
        """Delete B2 object and mark MediaAsset deleted with strict ownership check."""
        asset = (
            self.db.query(MediaAsset)
            .filter(MediaAsset.id == media_id, MediaAsset.deleted_at.is_(None))
            .first()
        )
        if not asset:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
        if asset.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to delete this media asset.")

        try:
            self.storage.delete_object(asset.object_key)
        except Exception as err:
            logger.warning(f"[MediaService:Delete] B2 delete notice for {asset.object_key}: {err}")

        asset.status = "deleted"
        asset.deleted_at = datetime.now(timezone.utc)
        self.db.commit()
        return True
