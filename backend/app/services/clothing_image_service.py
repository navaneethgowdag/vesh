import io
import base64
import logging
from typing import Optional, Tuple, Dict, Any
from uuid import UUID
from datetime import datetime, timezone
from PIL import Image
from sqlalchemy.orm import Session
from sqlalchemy import inspect
from fastapi import HTTPException, status

from app.models.clothing import Clothing
from app.models.clothing_image import ClothingImage
from app.models.clothing_analysis import ClothingAnalysis
from app.models.media_asset import MediaAsset
from app.services.media_service import MediaService

logger = logging.getLogger(__name__)


class ClothingImageService:
    """
    Garment image storage service backed by Backblaze B2 (primary) and
    legacy Neon PostgreSQL BYTEA fallback (read-only compatibility for historical items).
    """

    def __init__(self, db: Session, media_service: Optional[MediaService] = None):
        self.db = db
        self.media_service = media_service or MediaService(db)
        self._has_table = self._check_table_exists()

    def _check_table_exists(self) -> bool:
        try:
            from app.core.database import has_table
            return has_table(self.db, "clothing_images")
        except Exception:
            return False

    def store_image(
        self,
        clothing_id: UUID,
        user_id: UUID,
        image_bytes: bytes,
        image_type: str = "original",
        mime_type: Optional[str] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        upload_id: Optional[str] = None,
        commit: bool = True,
    ) -> MediaAsset:
        """
        Validate, optimize (< 500 KB), and upload ONCE to Backblaze B2 for `image_type='original'`.
        Links `clothing.media_asset_id` and sets stable `/api/v1/media/{media_id}` reference.
        Does NOT store image binaries in PostgreSQL.
        """
        clothing = self.db.query(Clothing).filter(Clothing.id == clothing_id).first()
        if not clothing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
        if clothing.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

        asset, _ = self.media_service.upload_optimized_image(
            user_id=user_id,
            raw_bytes=image_bytes,
            asset_type="wardrobe",
            upload_id=upload_id,
            entity_id=clothing_id,
            commit=False,
        )

        # Link primary media_asset to Clothing without storing any signed URL
        if image_type == "original" or not clothing.media_asset_id:
            clothing.media_asset_id = asset.id
            clothing.image_url = f"/api/v1/media/{asset.id}"
        elif image_type == "processed":
            analysis = (
                self.db.query(ClothingAnalysis)
                .filter(ClothingAnalysis.clothing_id == clothing_id)
                .first()
            )
            if analysis:
                fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
                fv["processed_media_asset_id"] = str(asset.id)
                analysis.feature_vector = fv

        if commit:
            self.db.commit()
            self.db.refresh(asset)
        else:
            self.db.flush()

        return asset

    def _resolve_media_asset_id(self, clothing: Clothing, image_type: str) -> Optional[UUID]:
        if image_type == "processed":
            analysis = (
                self.db.query(ClothingAnalysis)
                .filter(ClothingAnalysis.clothing_id == clothing.id)
                .first()
            )
            if analysis and isinstance(analysis.feature_vector, dict):
                raw_proc_id = analysis.feature_vector.get("processed_media_asset_id")
                if raw_proc_id:
                    try:
                        return UUID(str(raw_proc_id))
                    except (ValueError, TypeError):
                        return None
            return None
        return clothing.media_asset_id

    def get_image(
        self,
        clothing_id: UUID,
        user_id: Optional[UUID] = None,
        image_type: str = "original",
    ) -> Optional[Tuple[bytes, str]]:
        """
        Retrieve image bytes for backend processing (e.g., AI classifier / reanalysis / segmentation).
        Prioritizes Backblaze B2 `media_asset_id`, with read fallback to legacy BYTEA rows.
        Requires authenticated owner `user_id`.
        """
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to access garment images",
            )
        clothing = self.db.query(Clothing).filter(Clothing.id == clothing_id).first()
        if not clothing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
        if clothing.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

        # 1. Primary path: fetch from Backblaze B2 via role-specific media_asset_id
        target_asset_id = self._resolve_media_asset_id(clothing, image_type)
        if target_asset_id:
            b2_res = self.media_service.get_object_bytes(
                media_id=target_asset_id,
                user_id=clothing.user_id,
            )
            if b2_res:
                return b2_res

        # 2. Legacy compatibility fallback for historical items stored before B2 migration
        if self._has_table:
            img_record = (
                self.db.query(ClothingImage)
                .filter(ClothingImage.clothing_id == clothing_id, ClothingImage.image_type == image_type)
                .first()
            )
            if img_record and img_record.image_data:
                return bytes(img_record.image_data), img_record.mime_type
        else:
            analysis = self.db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing_id).first()
            if analysis and isinstance(analysis.feature_vector, dict):
                b64_data = analysis.feature_vector.get(f"{image_type}_data")
                mime = analysis.feature_vector.get(f"{image_type}_mime", "image/jpeg")
                if b64_data:
                    return base64.b64decode(b64_data), mime

        return None

    def get_signed_delivery(
        self,
        clothing_id: UUID,
        user_id: Optional[UUID] = None,
        image_type: str = "original",
    ) -> Optional[Dict[str, Any]]:
        """
        Generate a short-lived signed GET URL for an owned garment stored in Backblaze B2.
        """
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to access garment images",
            )
        clothing = self.db.query(Clothing).filter(Clothing.id == clothing_id).first()
        if not clothing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
        if clothing.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")
        target_asset_id = self._resolve_media_asset_id(clothing, image_type)
        if not target_asset_id:
            return None
        return self.media_service.authorize_and_sign_get(
            media_id=target_asset_id,
            viewer_id=user_id,
        )

    def has_image(self, clothing_id: UUID, user_id: UUID, image_type: str = "processed") -> bool:
        """
        Check if a garment image exists without loading binary payloads.
        """
        clothing = self.db.query(Clothing).filter(Clothing.id == clothing_id).first()
        if not clothing or clothing.user_id != user_id:
            return False
        if image_type == "original" and clothing.media_asset_id:
            return True
        if image_type == "processed" and self._resolve_media_asset_id(clothing, "processed"):
            return True

        if self._has_table:
            count = (
                self.db.query(ClothingImage)
                .filter(ClothingImage.clothing_id == clothing_id, ClothingImage.image_type == image_type)
                .count()
            )
            return count > 0
        else:
            analysis = self.db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing_id).first()
            if analysis and isinstance(analysis.feature_vector, dict):
                return bool(analysis.feature_vector.get(f"{image_type}_data") or analysis.feature_vector.get("processed_media_asset_id"))
            return False

    def delete_images_for_clothing(self, clothing_id: UUID, user_id: UUID) -> None:
        """
        Clean up Backblaze B2 media asset and any legacy BYTEA rows for a clothing item.
        """
        clothing = self.db.query(Clothing).filter(Clothing.id == clothing_id, Clothing.user_id == user_id).first()
        if clothing and clothing.media_asset_id:
            try:
                self.media_service.delete_media_asset(clothing.media_asset_id, user_id)
            except Exception as err:
                logger.warning(f"[ClothingImageService] Failed to delete B2 media {clothing.media_asset_id}: {err}")
            clothing.media_asset_id = None

        if self._has_table:
            self.db.query(ClothingImage).filter(
                ClothingImage.clothing_id == clothing_id,
                ClothingImage.user_id == user_id,
            ).delete()
            self.db.commit()

    def get_or_create_thumbnail(
        self,
        clothing_id: UUID,
        user_id: Optional[UUID] = None,
        max_size: Tuple[int, int] = (360, 480),
    ) -> Optional[Tuple[bytes, str]]:
        """
        Legacy helper: for B2-backed garments, callers should use signed delivery directly.
        Falls back to legacy BYTEA thumbnails when no `media_asset_id` is linked.
        """
        thumb = self.get_image(clothing_id=clothing_id, user_id=user_id, image_type="thumbnail")
        if thumb:
            return thumb

        base = self.get_image(clothing_id=clothing_id, user_id=user_id, image_type="processed")
        if not base:
            base = self.get_image(clothing_id=clothing_id, user_id=user_id, image_type="original")
        if not base:
            return None

        base_bytes, _ = base
        try:
            with Image.open(io.BytesIO(base_bytes)) as pil_img:
                if pil_img.mode in ("RGBA", "LA") or (pil_img.mode == "P" and "transparency" in pil_img.info):
                    img_rgba = pil_img.convert("RGBA")
                else:
                    img_rgba = pil_img.convert("RGB")
                img_rgba.thumbnail(max_size, Image.Resampling.LANCZOS)
                out_io = io.BytesIO()
                img_rgba.save(out_io, format="WEBP", quality=80, method=4)
                return out_io.getvalue(), "image/webp"
        except Exception as e:
            logger.warning(f"Thumbnail generation failed for clothing {clothing_id}: {e}")
            return base
