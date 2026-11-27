import base64
import logging
from typing import Optional, Tuple, Dict, Any
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import inspect

from app.models.user import User
from app.models.profile_image import ProfileImage
from app.models.user_preference import UserPreference
from app.services.cache_service import cache_service
from app.services.media_service import MediaService

logger = logging.getLogger(__name__)

STORAGE_FALLBACK_KEY = "_profile_image"


class ProfileImageService:
    """
    Profile avatar storage service using Backblaze B2 (primary, < 500 KB 512x512 WebP)
    with read compatibility for historical PostgreSQL BYTEA avatars.
    """

    def __init__(self, db: Session, media_service: Optional[MediaService] = None):
        self.db = db
        self.media_service = media_service or MediaService(db)
        self._has_table = self._check_table_exists()

    def _check_table_exists(self) -> bool:
        try:
            from app.core.database import has_table
            return has_table(self.db, "profile_images")
        except Exception:
            return False

    def store_avatar_with_metadata(
        self,
        user_id: UUID,
        file_bytes: bytes,
        declared_mime: Optional[str] = None,
        upload_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Validates, crops square (<= 512x512), optimizes (< 500 KB), and uploads ONCE
        to Backblaze B2 at `users/{user_id}/profile/{uuid}.webp`.
        Updates `user.avatar_media_id` and sets stable reference `/api/v1/media/{media_id}`.
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        old_media_id = user.avatar_media_id if user else None

        asset, _ = self.media_service.upload_optimized_image(
            user_id=user_id,
            raw_bytes=file_bytes,
            asset_type="profile",
            upload_id=upload_id,
            entity_id=user_id,
            square_crop_size=512,
            commit=False,
        )

        stable_ref = f"/api/v1/media/{asset.id}"
        if user:
            user.avatar_media_id = asset.id
            user.profile_image_url = stable_ref

        self.db.commit()
        self.db.refresh(asset)

        # Clean up previous B2 avatar object if replaced with a new media asset
        if old_media_id and old_media_id != asset.id:
            try:
                self.media_service.delete_media_asset(old_media_id, user_id)
            except Exception as err:
                logger.debug(f"[ProfileImageService] Old avatar cleanup notice: {err}")

        cache_service.delete(f"user:avatar:{user_id}")
        cache_service.delete(f"user:{user_id}")
        if user and user.username:
            cache_service.invalidate_user_profile(user.username)

        signed = self.media_service.storage.generate_signed_get_url(asset.object_key)
        return {
            "avatar_url": stable_ref,
            "media_id": str(asset.id),
            "signed_url": signed["signed_url"],
            "expires_in": signed["expires_in"],
            "expires_at": signed["expires_at"],
            "file_size": asset.file_size,
        }

    def store_avatar(
        self,
        user_id: UUID,
        file_bytes: bytes,
        declared_mime: Optional[str] = None,
        upload_id: Optional[str] = None,
    ) -> str:
        res = self.store_avatar_with_metadata(
            user_id=user_id,
            file_bytes=file_bytes,
            declared_mime=declared_mime,
            upload_id=upload_id,
        )
        return res["avatar_url"]

    def get_avatar_signed_delivery(self, user_id: UUID, viewer_id: Optional[UUID] = None) -> Optional[Dict[str, Any]]:
        user = self.db.query(User).filter(User.id == user_id).first()
        if user and user.avatar_media_id:
            return self.media_service.authorize_and_sign_get(user.avatar_media_id, viewer_id=viewer_id)
        return None

    def get_avatar(self, user_id: UUID) -> Optional[Tuple[bytes, str]]:
        """
        Legacy compatibility helper returning raw bytes if stored in BYTEA or fetching from B2.
        """
        user = self.db.query(User).filter(User.id == user_id).first()
        if user and user.avatar_media_id:
            b2_res = self.media_service.get_object_bytes(user.avatar_media_id, user_id=None)
            if b2_res:
                return b2_res

        if self._has_table:
            row = self.db.query(ProfileImage).filter(ProfileImage.user_id == user_id).first()
            if row and row.image_data:
                return bytes(row.image_data), row.mime_type

        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        if pref and isinstance(pref.preferred_fits, dict):
            fallback = pref.preferred_fits.get(STORAGE_FALLBACK_KEY)
            if fallback and "b64" in fallback:
                try:
                    img_bytes = base64.b64decode(fallback["b64"])
                    return img_bytes, fallback.get("mime", "image/webp")
                except Exception as e:
                    logger.warning(f"Failed to decode fallback avatar for user {user_id}: {e}")

        return None

    def delete_avatar(self, user_id: UUID) -> bool:
        deleted = False
        user = self.db.query(User).filter(User.id == user_id).first()
        if user and user.avatar_media_id:
            try:
                self.media_service.delete_media_asset(user.avatar_media_id, user_id)
                deleted = True
            except Exception as err:
                logger.warning(f"[ProfileImageService] Failed to delete B2 avatar: {err}")
            user.avatar_media_id = None

        if self._has_table:
            row = self.db.query(ProfileImage).filter(ProfileImage.user_id == user_id).first()
            if row:
                self.db.delete(row)
                deleted = True

        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        if pref and isinstance(pref.preferred_fits, dict) and STORAGE_FALLBACK_KEY in pref.preferred_fits:
            data_dict = dict(pref.preferred_fits)
            data_dict.pop(STORAGE_FALLBACK_KEY, None)
            pref.preferred_fits = data_dict
            deleted = True

        if user:
            user.profile_image_url = None
            if user.username:
                cache_service.invalidate_user_profile(user.username)

        self.db.commit()

        cache_service.delete(f"user:avatar:{user_id}")
        cache_service.delete(f"user:{user_id}")

        return deleted
