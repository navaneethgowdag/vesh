"""
Backend Image Validation & 500 KB Optimization Service.

Enforces the strict TailorBird media storage policy:
1. Validates real file content (PIL decode + verify) and blocks decompression bombs.
2. Preserves images already <= 511,999 bytes (< 500 KB) unchanged without unnecessary recompression.
3. For images > 511,999 bytes:
   - Applies EXIF orientation correction (ImageOps.exif_transpose).
   - Strips non-essential EXIF/XMP/ICC metadata.
   - Preserves aspect ratio (never stretches or upscales).
   - Preserves alpha transparency (RGBA / LA / transparent palette).
   - Caps longest dimension at 2000px (or caller override such as 512px for avatars).
   - Converts to WebP starting at quality=85 and steps quality down progressively,
     then steps dimensions proportionally only if quality reduction alone cannot fit < 500 KB.
4. Strictly guarantees the final encoded payload is <= 511,999 bytes; otherwise raises ValueError.
"""

import hashlib
import io
import logging
from dataclasses import dataclass
from typing import Optional, Dict, Any, Tuple
from PIL import Image, ImageOps, ImageFile

from app.core.config import settings

logger = logging.getLogger(__name__)

# Decompression bomb guard (~40 megapixels max)
MAX_DECODED_PIXELS = 40_000_000
MIN_IMAGE_DIMENSION = 16
MAX_LONG_SIDE_DEFAULT = 2000

Image.MAX_IMAGE_PIXELS = MAX_DECODED_PIXELS
ImageFile.LOAD_TRUNCATED_IMAGES = False

FORMAT_TO_MIME: Dict[str, str] = {
    "JPEG": "image/jpeg",
    "JPG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}

FORMAT_TO_EXT: Dict[str, str] = {
    "JPEG": "jpg",
    "JPG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
    "GIF": "gif",
}


@dataclass
class OptimizedImagePayload:
    data: bytes
    mime_type: str
    extension: str
    width: int
    height: int
    original_size: int
    final_size: int
    compression_ratio: float
    checksum: str
    was_compressed: bool
    exif_corrected: bool
    had_alpha: bool

    def to_metadata_dict(self) -> Dict[str, Any]:
        return {
            "original_size": self.original_size,
            "final_size": self.final_size,
            "compression_ratio": self.compression_ratio,
            "format": self.mime_type,
            "width": self.width,
            "height": self.height,
            "was_compressed": self.was_compressed,
            "exif_corrected": self.exif_corrected,
            "had_alpha": self.had_alpha,
            "checksum": self.checksum,
        }


def _has_transparency(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA"):
        alpha = img.getchannel("A")
        extrema = alpha.getextrema()
        return extrema[0] < 255
    if img.mode == "P" and "transparency" in img.info:
        rgba = img.convert("RGBA")
        alpha = rgba.getchannel("A")
        return alpha.getextrema()[0] < 255
    return False


def _has_non_default_exif_orientation(img: Image.Image) -> bool:
    try:
        exif = img.getexif()
        if not exif:
            return False
        orientation = exif.get(274)  # 0x0112 Orientation tag
        return orientation not in (None, 1)
    except Exception:
        return False


def _compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ImageOptimizationService:
    """
    Validates and optimizes images so that every stored object is strictly <= 511,999 bytes.
    """

    def __init__(
        self,
        max_upload_bytes: Optional[int] = None,
        max_stored_bytes: Optional[int] = None,
        max_long_side: int = MAX_LONG_SIDE_DEFAULT,
    ):
        self.max_upload_bytes = max_upload_bytes or settings.MAX_IMAGE_UPLOAD_BYTES
        self.max_stored_bytes = max_stored_bytes or settings.MAX_STORED_IMAGE_BYTES
        self.max_long_side = max_long_side

    def validate_decoded_image(self, raw_bytes: bytes) -> Tuple[str, int, int]:
        """
        Validate non-empty image bytes, enforce upload limit, verify against corruption
        and decompression bombs, and return (FORMAT, width, height).
        """
        if not raw_bytes:
            raise ValueError("Uploaded image file is empty.")

        if len(raw_bytes) > self.max_upload_bytes:
            max_mb = round(self.max_upload_bytes / (1024 * 1024), 2)
            raise ValueError(f"Uploaded image exceeds maximum input limit of {max_mb} MB.")

        try:
            with Image.open(io.BytesIO(raw_bytes)) as verify_img:
                verify_img.verify()
        except Image.DecompressionBombError as bomb_err:
            raise ValueError(f"Image rejected due to excessive pixel dimensions: {bomb_err}")
        except Exception as err:
            raise ValueError(f"Invalid or corrupted image file: {err}")

        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                fmt = (img.format or "").upper()
                width, height = img.size
        except Image.DecompressionBombError as bomb_err:
            raise ValueError(f"Image rejected due to excessive pixel dimensions: {bomb_err}")
        except Exception as err:
            raise ValueError(f"Unable to read image dimensions: {err}")

        if fmt not in FORMAT_TO_MIME:
            raise ValueError(
                f"Unsupported image format '{fmt or 'UNKNOWN'}'. Supported formats: JPEG, PNG, WebP, GIF."
            )

        if width < MIN_IMAGE_DIMENSION or height < MIN_IMAGE_DIMENSION:
            raise ValueError(
                f"Image dimensions ({width}x{height}) are below the minimum {MIN_IMAGE_DIMENSION}x{MIN_IMAGE_DIMENSION}."
            )

        if width * height > MAX_DECODED_PIXELS:
            raise ValueError(
                f"Image pixel count ({width * height:,}) exceeds safety limit ({MAX_DECODED_PIXELS:,})."
            )

        return fmt, width, height

    def optimize_for_storage(
        self,
        raw_bytes: bytes,
        max_dimension: Optional[int] = None,
        square_crop_size: Optional[int] = None,
    ) -> OptimizedImagePayload:
        """
        Validate and optimize an image to strictly fit below 500 KB (<= 511,999 bytes).

        - If original bytes <= 511,999 and no forced crop is requested, preserves exact original bytes!
        - Otherwise decodes, applies EXIF transpose, strips metadata, preserves aspect ratio & alpha,
          converts to WebP starting at quality 85, and progressively optimizes quality and (if needed)
          dimensions until <= 511,999 bytes.
        """
        fmt, orig_w, orig_h = self.validate_decoded_image(raw_bytes)
        original_size = len(raw_bytes)

        # Case 1: Image already strictly below 500 KB -> preserve original bytes untouched
        if original_size <= self.max_stored_bytes and square_crop_size is None:
            mime_type = FORMAT_TO_MIME[fmt]
            ext = FORMAT_TO_EXT[fmt]
            with Image.open(io.BytesIO(raw_bytes)) as img:
                has_alpha = _has_transparency(img)
                exif_needed = _has_non_default_exif_orientation(img)
                # Note: If image is <= 500KB and already valid, preserve original bytes without recompressing.
                # Only report dimensions cleanly.
                w, h = img.size

            return OptimizedImagePayload(
                data=raw_bytes,
                mime_type=mime_type,
                extension=ext,
                width=w,
                height=h,
                original_size=original_size,
                final_size=original_size,
                compression_ratio=0.0,
                checksum=_compute_sha256(raw_bytes),
                was_compressed=False,
                exif_corrected=False if exif_needed else True,
                had_alpha=has_alpha,
            )

        # Animated GIF protection when oversized
        if fmt == "GIF":
            with Image.open(io.BytesIO(raw_bytes)) as gif_img:
                if getattr(gif_img, "is_animated", False) and original_size > self.max_stored_bytes:
                    raise ValueError(
                        "Animated GIF exceeds the 500 KB storage limit. Please upload an image or shorter GIF under 500 KB."
                    )

        # Case 2: Image > 511,999 bytes (or avatar square crop requested) -> decode, orient, strip, optimize
        with Image.open(io.BytesIO(raw_bytes)) as src_img:
            exif_corrected = _has_non_default_exif_orientation(src_img)
            oriented = ImageOps.exif_transpose(src_img)
            has_alpha = _has_transparency(oriented)

            if has_alpha:
                working = oriented.convert("RGBA")
            else:
                working = oriented.convert("RGB")

            if square_crop_size is not None:
                # Center-square crop for profile avatars without stretching
                w, h = working.size
                min_side = min(w, h)
                left = (w - min_side) // 2
                top = (h - min_side) // 2
                working = working.crop((left, top, left + min_side, top + min_side))
                cap = min(square_crop_size, min_side)  # Never upscale smaller avatars
                if min_side > cap:
                    working = working.resize((cap, cap), Image.Resampling.LANCZOS)
            else:
                long_cap = max_dimension or self.max_long_side
                w, h = working.size
                if max(w, h) > long_cap:
                    scale = long_cap / float(max(w, h))
                    new_w = max(1, round(w * scale))
                    new_h = max(1, round(h * scale))
                    working = working.resize((new_w, new_h), Image.Resampling.LANCZOS)

            # Progressive quality-first WebP encoding starting at quality=85
            quality_steps = [85, 80, 75, 70, 65, 60, 55]
            best_bytes: Optional[bytes] = None
            best_w, best_h = working.size

            for q in quality_steps:
                buf = io.BytesIO()
                # Saving without exif= strips EXIF/XMP metadata cleanly
                working.save(buf, format="WEBP", quality=q, method=5)
                candidate = buf.getvalue()
                best_bytes = candidate
                best_w, best_h = working.size
                if len(candidate) <= self.max_stored_bytes:
                    break

            # If still above limit, reduce dimensions proportionally and re-encode
            if best_bytes is not None and len(best_bytes) > self.max_stored_bytes:
                cur_w, cur_h = working.size
                max_cur = max(cur_w, cur_h)
                dimension_steps = [1600, 1440, 1280, 1024, 800, 640]
                for target_max in dimension_steps:
                    if target_max >= max_cur:
                        continue
                    scale = target_max / float(max_cur)
                    nw = max(1, round(cur_w * scale))
                    nh = max(1, round(cur_h * scale))
                    resized = working.resize((nw, nh), Image.Resampling.LANCZOS)
                    for q in (82, 74, 66, 58):
                        buf = io.BytesIO()
                        resized.save(buf, format="WEBP", quality=q, method=5)
                        candidate = buf.getvalue()
                        if best_bytes is None or len(candidate) < len(best_bytes):
                            best_bytes = candidate
                            best_w, best_h = nw, nh
                        if len(candidate) <= self.max_stored_bytes:
                            break
                    if best_bytes is not None and len(best_bytes) <= self.max_stored_bytes:
                        break

        if best_bytes is None or len(best_bytes) > self.max_stored_bytes:
            raise ValueError(
                f"Image could not be optimized below 500 KB ({self.max_stored_bytes} bytes) "
                "without unacceptable visual degradation. Please choose a simpler or smaller image."
            )

        final_size = len(best_bytes)
        ratio = round((original_size - final_size) / float(original_size), 4) if original_size > 0 else 0.0

        return OptimizedImagePayload(
            data=best_bytes,
            mime_type="image/webp",
            extension="webp",
            width=best_w,
            height=best_h,
            original_size=original_size,
            final_size=final_size,
            compression_ratio=ratio,
            checksum=_compute_sha256(best_bytes),
            was_compressed=True,
            exif_corrected=exif_corrected,
            had_alpha=has_alpha,
        )


image_optimization_service = ImageOptimizationService()
