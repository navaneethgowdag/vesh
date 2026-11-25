"""
Automated test suite for Backblaze B2 Private Image Storage & < 500 KB Optimization:
- Image optimization (< 500 KB untouched, > 500 KB WebP progressive compression,
  proportional resize only when needed, EXIF orientation, transparency, corruption,
  unsupported formats, hard 511,999-byte ceiling)
- Single-upload enforcement (original never uploaded, exactly 1 B2 PUT per image,
  upload_id idempotency, recovery of interrupted completion without duplicate PUT)
- Signed URL delivery & security (300s expiry, never persisted in DB, private wardrobe
  authorization, 24h follower-only moment rules, AI classifier in-memory B2 read)
"""

import io
import os
import pathlib
import uuid
from datetime import datetime, timezone, timedelta

import pytest
from botocore.exceptions import ClientError
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base
from app.models.clothing import Clothing
from app.models.follow import Follow
from app.models.media_asset import MediaAsset
from app.models.post import Post
from app.models.user import User
from app.services.clothing_image_service import ClothingImageService
from app.services.feed_service import FeedService
from app.services.image_optimization_service import ImageOptimizationService
from app.services.media_service import MediaService
from app.services.profile_image_service import ProfileImageService
from app.services.storage_service import BackblazeB2StorageService, StorageConfigurationError


# ---------------------------------------------------------------------------
# In-memory fake boto3 S3 client simulating private Backblaze B2 bucket
# ---------------------------------------------------------------------------
class FakeB2S3Client:
    def __init__(self):
        self.objects = {}  # (bucket, key) -> {"Body": bytes, "ContentType": str, "Metadata": dict, "ETag": str}
        self.put_calls = []
        self.get_calls = []
        self.head_calls = []
        self.delete_calls = []
        self.sign_counter = 0
        self.fail_next_put = False

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str, Metadata=None):
        self.put_calls.append({"Bucket": Bucket, "Key": Key, "Size": len(Body), "ContentType": ContentType})
        if self.fail_next_put:
            self.fail_next_put = False
            raise ClientError({"Error": {"Code": "500", "Message": "Simulated network blip"}}, "PutObject")
        etag = f'"{uuid.uuid4().hex}"'
        self.objects[(Bucket, Key)] = {
            "Body": bytes(Body),
            "ContentType": ContentType,
            "Metadata": Metadata or {},
            "ETag": etag,
            "LastModified": datetime.now(timezone.utc),
        }
        return {"ETag": etag}

    def head_object(self, Bucket: str, Key: str):
        self.head_calls.append((Bucket, Key))
        obj = self.objects.get((Bucket, Key))
        if not obj:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        return {
            "ContentLength": len(obj["Body"]),
            "ContentType": obj["ContentType"],
            "ETag": obj["ETag"],
            "LastModified": obj["LastModified"],
        }

    def get_object(self, Bucket: str, Key: str):
        self.get_calls.append((Bucket, Key))
        obj = self.objects.get((Bucket, Key))
        if not obj:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(obj["Body"]), "ContentType": obj["ContentType"]}

    def delete_object(self, Bucket: str, Key: str):
        self.delete_calls.append((Bucket, Key))
        self.objects.pop((Bucket, Key), None)
        return {}

    def generate_presigned_url(self, ClientMethod: str, Params: dict, ExpiresIn: int = 300):
        self.sign_counter += 1
        bucket = Params["Bucket"]
        key = Params["Key"]
        return (
            f"https://{bucket}.s3.us-east-005.backblazeb2.com/{key}"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Expires={ExpiresIn}&X-Amz-Signature=sig{self.sign_counter}"
        )


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def users(db_session):
    owner = User(id=uuid.uuid4(), username="owner", email="owner@example.com", password_hash="hashed")
    other = User(id=uuid.uuid4(), username="other", email="other@example.com", password_hash="hashed")
    follower = User(id=uuid.uuid4(), username="follower", email="follower@example.com", password_hash="hashed")
    db_session.add_all([owner, other, follower])
    db_session.flush()
    db_session.add(Follow(follower_id=follower.id, following_id=owner.id))
    db_session.commit()
    return owner, other, follower


def _make_noisy_image_bytes(width=1800, height=2400, fmt="PNG", mode="RGB") -> bytes:
    """Generate a high-entropy image > 500 KB that actually challenges compressors."""
    raw = os.urandom(width * height * (4 if mode == "RGBA" else 3))
    img = Image.frombytes(mode, (width, height), raw)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_small_image_bytes(width=300, height=400, fmt="JPEG") -> bytes:
    img = Image.new("RGB", (width, height), color=(140, 110, 90))
    buf = io.BytesIO()
    img.save(buf, format=fmt, quality=85)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Optimization Policy Tests
# ---------------------------------------------------------------------------
def test_small_image_below_500kb_preserved_unchanged():
    opt = ImageOptimizationService()
    small_bytes = _make_small_image_bytes(300, 400, fmt="JPEG")
    assert len(small_bytes) <= 511_999

    res = opt.optimize_for_storage(small_bytes)
    assert res.data == small_bytes
    assert res.was_compressed is False
    assert res.final_size == len(small_bytes)
    assert res.mime_type == "image/jpeg"
    assert res.extension == "jpg"


def test_large_image_above_500kb_optimized_strictly_below_limit():
    opt = ImageOptimizationService()
    large_bytes = _make_noisy_image_bytes(1600, 2000, fmt="PNG", mode="RGB")
    assert len(large_bytes) > 511_999

    res = opt.optimize_for_storage(large_bytes)
    assert res.was_compressed is True
    assert res.final_size <= 511_999
    assert res.mime_type == "image/webp"
    assert res.extension == "webp"
    assert res.width <= 2000 and res.height <= 2000
    # Aspect ratio ~ 1600:2000 = 0.8 preserved closely
    assert abs((res.width / res.height) - (1600 / 2000)) < 0.02


def test_dimensions_not_reduced_if_quality_compression_sufficient():
    opt = ImageOptimizationService()
    # Smooth gradient at 1400x1400 saved with low PNG compression -> > 511,999 bytes input,
    # while WebP quality=85 compresses cleanly below 500 KB at native 1400x1400 without resizing
    img = Image.effect_mandelbrot((1400, 1400), (-2.0, -1.5, 1.0, 1.5), 64).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=0)
    raw = buf.getvalue()
    assert len(raw) > 511_999

    res = opt.optimize_for_storage(raw)
    assert res.final_size <= 511_999
    assert res.width == 1400 and res.height == 1400


def test_corrupted_and_unsupported_images_rejected():
    opt = ImageOptimizationService()
    with pytest.raises(ValueError, match="corrupted|Invalid"):
        opt.optimize_for_storage(b"not-an-image-payload-at-all")

    bmp_img = Image.new("RGB", (100, 100), (10, 20, 30))
    bmp_buf = io.BytesIO()
    bmp_img.save(bmp_buf, format="BMP")
    with pytest.raises(ValueError, match="Unsupported image format"):
        opt.optimize_for_storage(bmp_buf.getvalue())


def test_transparent_image_preserves_alpha():
    opt = ImageOptimizationService()
    # Create > 500 KB RGBA image with transparent region
    raw_rgb = bytearray(os.urandom(1400 * 1400 * 4))
    img = Image.frombytes("RGBA", (1400, 1400), bytes(raw_rgb))
    # Ensure corners are genuinely transparent
    for x in range(100):
        for y in range(100):
            img.putpixel((x, y), (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()
    assert len(raw) > 511_999

    res = opt.optimize_for_storage(raw)
    assert res.final_size <= 511_999
    assert res.had_alpha is True
    with Image.open(io.BytesIO(res.data)) as out_img:
        assert "A" in out_img.getbands()
        assert out_img.getpixel((5, 5))[3] < 20


def test_exif_orientation_corrected_and_metadata_stripped():
    opt = ImageOptimizationService()
    # 1200x1800 noisy image with EXIF Orientation=6 (90 deg rotation -> becomes 1800x1200)
    raw = os.urandom(1200 * 1800 * 3)
    img = Image.frombytes("RGB", (1200, 1800), raw)
    exif = img.getexif()
    exif[274] = 6  # Rotate 270 CW / 90 CCW
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=98, exif=exif.tobytes())
    raw_bytes = buf.getvalue()
    assert len(raw_bytes) > 511_999

    res = opt.optimize_for_storage(raw_bytes)
    assert res.exif_corrected is True
    assert res.final_size <= 511_999
    # Transposed dimensions must have width > height
    assert res.width > res.height
    with Image.open(io.BytesIO(res.data)) as out_img:
        assert len(out_img.getexif()) == 0


# ---------------------------------------------------------------------------
# 2. Storage Boundary & Single-Upload Idempotency Tests
# ---------------------------------------------------------------------------
def test_storage_refuses_oversized_payload_and_missing_config(monkeypatch):
    fake_client = FakeB2S3Client()
    storage = BackblazeB2StorageService(s3_client=fake_client)

    oversized = b"x" * 512_000
    with pytest.raises(ValueError, match="exceeds strict"):
        storage.upload_bytes("users/u/wardrobe/1.webp", oversized, "image/webp")
    assert len(fake_client.put_calls) == 0

    # Unconfigured real client raises StorageConfigurationError cleanly
    monkeypatch.setattr(settings, "B2_APPLICATION_KEY_ID", "")
    monkeypatch.setattr(settings, "B2_APPLICATION_KEY", "")
    unconfigured = BackblazeB2StorageService()
    with pytest.raises(StorageConfigurationError):
        unconfigured.generate_signed_get_url("users/u/wardrobe/1.webp")


def test_single_optimized_upload_idempotent_and_safe_retry(db_session, users):
    owner, _, _ = users
    fake_client = FakeB2S3Client()
    storage = BackblazeB2StorageService(s3_client=fake_client)
    media_svc = MediaService(db_session, storage=storage)

    raw_large = _make_noisy_image_bytes(1400, 1800, fmt="PNG", mode="RGB")
    assert len(raw_large) > 511_999

    upload_id = "upl-unique-001"
    asset1, opt1 = media_svc.upload_optimized_image(
        user_id=owner.id,
        raw_bytes=raw_large,
        asset_type="wardrobe",
        upload_id=upload_id,
    )

    # Exactly 1 PUT occurred, payload <= 511,999, UUID key (not filename)
    assert len(fake_client.put_calls) == 1
    assert fake_client.put_calls[0]["Size"] <= 511_999
    assert fake_client.put_calls[0]["Size"] == asset1.file_size
    assert asset1.object_key.startswith(f"users/{owner.id}/wardrobe/")
    assert asset1.status == "ready"

    # Retry with same upload_id does NOT upload a second time
    asset2, opt2 = media_svc.upload_optimized_image(
        user_id=owner.id,
        raw_bytes=raw_large,
        asset_type="wardrobe",
        upload_id=upload_id,
    )
    assert asset2.id == asset1.id
    assert len(fake_client.put_calls) == 1
    assert opt2 is None

    # Test failed upload recovery & safe retry
    fake_client.fail_next_put = True
    with pytest.raises(HTTPException) as exc_info:
        media_svc.upload_optimized_image(
            user_id=owner.id,
            raw_bytes=raw_large,
            asset_type="post",
            upload_id="upl-retry-002",
        )
    assert exc_info.value.status_code == 502

    # Retry succeeds with single stored object
    asset3, _ = media_svc.upload_optimized_image(
        user_id=owner.id,
        raw_bytes=raw_large,
        asset_type="post",
        upload_id="upl-retry-002",
    )
    assert asset3.status == "ready"
    assert len(fake_client.objects) == 2


def test_presigned_upload_completion_idempotent_and_rejects_oversized(db_session, users):
    owner, _, _ = users
    fake_client = FakeB2S3Client()
    storage = BackblazeB2StorageService(s3_client=fake_client)
    media_svc = MediaService(db_session, storage=storage)

    # Reject presigned initiation > 511,999 bytes
    with pytest.raises(HTTPException):
        media_svc.initiate_presigned_upload(
            user_id=owner.id,
            asset_type="wardrobe",
            mime_type="image/webp",
            file_size=600_000,
            upload_id="pre-big",
        )

    init_res = media_svc.initiate_presigned_upload(
        user_id=owner.id,
        asset_type="wardrobe",
        mime_type="image/webp",
        file_size=250_000,
        upload_id="pre-ok-1",
    )
    assert init_res["already_uploaded"] is False
    assert "upload_url" in init_res

    # Simulate client PUT directly to B2
    fake_client.put_object(
        Bucket=storage.bucket_name,
        Key=init_res["object_key"],
        Body=b"w" * 240_000,
        ContentType="image/webp",
    )

    comp1 = media_svc.complete_presigned_upload(uuid.UUID(init_res["media_id"]), owner.id)
    assert comp1["status"] == "ready"
    assert comp1["file_size"] == 240_000
    assert "X-Amz-Signature=" in comp1["signed_url"]

    # Repeated completion call is idempotent and does NOT re-PUT
    comp2 = media_svc.complete_presigned_upload(uuid.UUID(init_res["media_id"]), owner.id)
    assert comp2["media_id"] == comp1["media_id"]
    assert len(fake_client.put_calls) == 1


# ---------------------------------------------------------------------------
# 3. Signed Delivery, Ownership, Social Visibility & Non-Persistence Tests
# ---------------------------------------------------------------------------
def test_signed_delivery_authorization_and_non_persistence(db_session, users):
    owner, other, follower = users
    fake_client = FakeB2S3Client()
    storage = BackblazeB2StorageService(s3_client=fake_client)
    media_svc = MediaService(db_session, storage=storage)

    small_bytes = _make_small_image_bytes()
    wardrobe_asset, _ = media_svc.upload_optimized_image(
        user_id=owner.id,
        raw_bytes=small_bytes,
        asset_type="wardrobe",
        upload_id="priv-w1",
    )

    # Owner gets 300s signed URL; signed URL is NEVER saved in MediaAsset row
    d1 = media_svc.authorize_and_sign_get(wardrobe_asset.id, owner.id)
    assert d1["expires_in"] == 300
    assert "X-Amz-Signature=" in d1["signed_url"]
    assert "X-Amz-Signature" not in wardrobe_asset.object_key

    # Renewal returns a fresh signed URL without re-uploading
    d2 = media_svc.authorize_and_sign_get(wardrobe_asset.id, owner.id)
    assert d2["signed_url"] != d1["signed_url"]
    assert len(fake_client.put_calls) == 1

    # Unauthorized & unauthenticated access to private wardrobe item blocked
    with pytest.raises(HTTPException) as exc_unauth:
        media_svc.authorize_and_sign_get(wardrobe_asset.id, None)
    assert exc_unauth.value.status_code == 401

    with pytest.raises(HTTPException) as exc_forbid:
        media_svc.authorize_and_sign_get(wardrobe_asset.id, other.id)
    assert exc_forbid.value.status_code == 403

    # Moment visibility: active moment visible to follower, blocked from non-follower `other`
    moment_asset, _ = media_svc.upload_optimized_image(
        user_id=owner.id,
        raw_bytes=small_bytes,
        asset_type="moment",
        upload_id="mom-1",
    )
    moment_post = Post(
        id=uuid.uuid4(),
        user_id=owner.id,
        caption="[MOMENT:24H:Casual Daily]OOTD",
        image_url=f"/api/v1/media/{moment_asset.id}",
        media_asset_id=moment_asset.id,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(moment_post)
    moment_asset.entity_id = moment_post.id
    db_session.commit()

    assert media_svc.authorize_and_sign_get(moment_asset.id, follower.id)["media_id"] == str(moment_asset.id)
    with pytest.raises(HTTPException) as exc_mom_other:
        media_svc.authorize_and_sign_get(moment_asset.id, other.id)
    assert exc_mom_other.value.status_code == 403


def test_feed_rejects_persisting_signed_urls(db_session, users):
    owner, _, _ = users
    feed_svc = FeedService(db_session)
    signed = "https://tailorbird-media-production.s3.us-east-005.backblazeb2.com/users/1/posts/a.webp?X-Amz-Signature=abc"
    with pytest.raises(HTTPException) as exc:
        feed_svc.create_post(user_id=owner.id, caption="Look", image_url=signed)
    assert exc.value.status_code == 400


# ---------------------------------------------------------------------------
# 4. Clothing, AI Read Compatibility & Profile Avatar Regression Tests
# ---------------------------------------------------------------------------
def test_clothing_and_profile_b2_integration_without_duplicate_upload(db_session, users):
    owner, _, _ = users
    fake_client = FakeB2S3Client()
    storage = BackblazeB2StorageService(s3_client=fake_client)
    media_svc = MediaService(db_session, storage=storage)
    cloth_img_svc = ClothingImageService(db_session, media_service=media_svc)
    prof_img_svc = ProfileImageService(db_session, media_service=media_svc)

    # Clothing upload
    clothing = Clothing(id=uuid.uuid4(), user_id=owner.id, name="Silk Blouse", category="Tops", color="Cream")
    db_session.add(clothing)
    db_session.commit()

    raw_garment = _make_noisy_image_bytes(1200, 1600, fmt="PNG")
    asset = cloth_img_svc.store_image(
        clothing_id=clothing.id,
        user_id=owner.id,
        image_bytes=raw_garment,
        upload_id="cloth-upl-1",
    )
    assert clothing.media_asset_id == asset.id
    assert clothing.image_url == f"/api/v1/media/{asset.id}"
    assert "X-Amz-Signature" not in clothing.image_url

    # Classifier / processing reads bytes from B2 in memory without adding a second B2 object
    fetched_bytes, fetched_mime = cloth_img_svc.get_image(clothing.id, owner.id, image_type="original")
    assert len(fetched_bytes) <= 511_999
    assert fetched_mime == "image/webp"
    assert len(fake_client.put_calls) == 1

    # Profile avatar upload (512x512 square WebP < 500KB) and cleanup on replacement
    avatar_res_1 = prof_img_svc.store_avatar_with_metadata(owner.id, raw_garment, upload_id="av-1")
    assert avatar_res_1["file_size"] <= 511_999
    assert avatar_res_1["avatar_url"].startswith("/api/v1/media/")

    avatar_res_2 = prof_img_svc.store_avatar_with_metadata(owner.id, raw_garment, upload_id="av-2")
    assert avatar_res_2["media_id"] != avatar_res_1["media_id"]
    # Previous avatar deleted cleanly
    assert len(fake_client.delete_calls) == 1


def test_frontend_optimizer_and_delivery_thresholds():
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    prep_ts = (repo_root / "frontend" / "src" / "utils" / "prepareImageForUpload.ts").read_text(encoding="utf-8")
    delivery_ts = (repo_root / "frontend" / "src" / "utils" / "mediaDelivery.ts").read_text(encoding="utf-8")

    assert "511_999" in prep_ts
    assert "DEFAULT_MAX_DIMENSION = 2000" in prep_ts
    assert "imageOrientation: 'from-image'" in prep_ts
    assert "/media/${mediaId}/signed-url" in delivery_ts
    assert "/media/signed-urls" in delivery_ts
