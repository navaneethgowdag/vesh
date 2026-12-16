import io
import time
import uuid
import pytest
import numpy as np
from PIL import Image, ImageDraw

from app.models.user import User
from app.models.clothing import Clothing
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.services.color_extraction_service import color_extractor
from app.services.clothing_processing_service import ClothingProcessingService


def _create_test_garment_image(
    width=600,
    height=600,
    bg_color=(200, 200, 200),
    garment_color=(30, 80, 160),
    include_skin=False,
) -> Image.Image:
    """Create synthetic test image simulating a garment photograph."""
    img = Image.new("RGB", (width, height), color=bg_color)
    draw = ImageDraw.Draw(img)

    # Draw garment body (e.g. shirt)
    draw.rectangle([150, 150, 450, 500], fill=garment_color)
    draw.polygon([(150, 150), (80, 250), (120, 270), (150, 200)], fill=garment_color)
    draw.polygon([(450, 150), (520, 250), (480, 270), (450, 200)], fill=garment_color)

    if include_skin:
        # Draw neck & head with human skin tone (HSV/YCrCb test)
        draw.ellipse([250, 50, 350, 150], fill=(225, 175, 140))
        # Draw hands
        draw.ellipse([60, 250, 100, 290], fill=(225, 175, 140))
        draw.ellipse([500, 250, 540, 290], fill=(225, 175, 140))

    return img


def _img_to_bytes(img: Image.Image, format="JPEG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=format)
    return buf.getvalue()


@pytest.fixture
def test_user(client):
    """Fixture providing a test user and authorization header."""
    db = SessionLocal()
    unique_suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"garment_test_{unique_suffix}@stylesphere.com",
        username=f"tester_{unique_suffix}",
        first_name="Garment",
        last_name="Tester",
        password_hash="mockhash",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=str(user.id))
    headers = {"Authorization": f"Bearer {token}"}
    yield user, headers

    # Cleanup
    try:
        db.query(Clothing).filter(Clothing.user_id == user.id).delete()
        db.query(User).filter(User.id == user.id).delete()
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


@pytest.fixture
def other_user(client):
    """Fixture providing an unauthorized second user."""
    db = SessionLocal()
    unique_suffix = uuid.uuid4().hex[:8]
    user = User(
        email=f"other_{unique_suffix}@stylesphere.com",
        username=f"other_{unique_suffix}",
        first_name="Other",
        last_name="User",
        password_hash="mockhash",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=str(user.id))
    headers = {"Authorization": f"Bearer {token}"}
    yield user, headers

    try:
        db.query(Clothing).filter(Clothing.user_id == user.id).delete()
        db.query(User).filter(User.id == user.id).delete()
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


# -----------------------------------------------------------------------------
# 1. Color Extraction Fallback on Normal (Non-Cutout) Photos
# -----------------------------------------------------------------------------

def test_color_fallback_without_cutout_mask():
    """Verify OpenCV + CIELAB color extraction works on normal photos with non-white backgrounds."""
    # Navy garment on a beige bedroom wall background (no segmentation/cutout mask)
    navy_on_beige = _create_test_garment_image(
        width=400,
        height=400,
        bg_color=(215, 200, 175),
        garment_color=(15, 30, 85),
    )
    res_navy = color_extractor.extract_colors(navy_on_beige, mask_input=None)
    assert res_navy["primary_color"] in ("Navy", "Blue")

    # Black garment on light wood/cream background without cutout mask
    black_on_cream = _create_test_garment_image(
        width=400,
        height=400,
        bg_color=(230, 222, 205),
        garment_color=(16, 16, 18),
    )
    res_black = color_extractor.extract_colors(black_on_cream, mask_input=None)
    assert res_black["primary_color"] in ("Black", "Charcoal")
    assert res_black["is_dark_garment"] is True


# -----------------------------------------------------------------------------
# 2. End-to-End API Integration Tests
# -----------------------------------------------------------------------------

def test_upload_garment_invalid_mime(client, test_user):
    """Uploading non-image files must fail with HTTP 400."""
    _, headers = test_user
    files = {"file": ("test.txt", b"plain text is not an image", "text/plain")}
    res = client.post("/api/v1/clothing/upload", files=files, headers=headers)
    assert res.status_code == 400
    assert "Invalid image format" in res.json()["detail"]


def test_upload_garment_corrupt_data(client, test_user):
    """Uploading corrupt image bytes must fail with HTTP 400."""
    _, headers = test_user
    files = {"file": ("fake.jpg", b"not-a-jpeg-payload", "image/jpeg")}
    res = client.post("/api/v1/clothing/upload", files=files, headers=headers)
    assert res.status_code == 400
    assert "corrupt" in res.json()["detail"].lower()


def test_end_to_end_garment_upload_and_pipeline(client, test_user, other_user):
    """
    Complete end-to-end flow:
    1. Upload valid garment photograph
    2. Check processing status and enforce ownership authorization
    3. Fetch original optimized image from storage
    4. Execute processing pipeline on original image
    5. Finalize item after attribute review
    """
    user, headers = test_user
    _, other_headers = other_user

    test_img = _create_test_garment_image(width=400, height=400, garment_color=(40, 120, 200))
    img_bytes = _img_to_bytes(test_img, format="JPEG")

    # 1. Upload photo
    files = {"file": ("navy_shirt.jpg", img_bytes, "image/jpeg")}
    data = {
        "name": "Classic Linen Overshirt",
        "category": "Tops",
        "color": "Navy",
        "brand": "COS",
    }
    upload_res = client.post("/api/v1/clothing/upload", files=files, data=data, headers=headers)
    assert upload_res.status_code == 202
    resp_data = upload_res.json()
    item_id = resp_data["item_id"]
    assert resp_data["status"] in ("predictions_ready", "ready_for_review", "queued")
    assert "original_image_url" in resp_data

    # 2. Get processing status (Authorized)
    status_res = client.get(f"/api/v1/clothing/{item_id}/processing-status", headers=headers)
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["item_id"] == item_id
    assert "is_processed_available" not in status_data

    # 3. Ownership security check: Unauthorized user gets 403 Forbidden
    other_status_res = client.get(f"/api/v1/clothing/{item_id}/processing-status", headers=other_headers)
    assert other_status_res.status_code == 403

    # 4. Fetch original binary image (authenticated owner)
    orig_img_res = client.get(f"/api/v1/clothing/{item_id}/image/original", headers=headers, follow_redirects=False)
    assert orig_img_res.status_code in (200, 307)

    # 5. Execute processing via ClothingProcessingService
    db = SessionLocal()
    try:
        proc = ClothingProcessingService(db)
        pipeline_res = proc.process_clothing_item(uuid.UUID(item_id), user.id)
        assert pipeline_res["status"] in ("ready_for_review", "manual_review_required", "completed")
    finally:
        db.close()

    # 6. Verify processing status is updated cleanly
    updated_status_res = client.get(f"/api/v1/clothing/{item_id}/processing-status", headers=headers)
    assert updated_status_res.status_code == 200
    u_data = updated_status_res.json()
    assert u_data["stage"] in ("analysis_completed", "manual_review_required", "completed")

    # 7. Finalize item directly with original image
    fin_res = client.post(f"/api/v1/clothing/{item_id}/finalize", headers=headers)
    assert fin_res.status_code == 200
    assert fin_res.json()["is_finalized"] is True

    # Unauthorized finalize fails with 403
    other_fin = client.post(f"/api/v1/clothing/{item_id}/finalize", headers=other_headers)
    assert other_fin.status_code == 403

    # Background-removal endpoints are removed
    assert client.post(f"/api/v1/clothing/{item_id}/remove-background", headers=headers).status_code == 404
    assert client.get(f"/api/v1/clothing/{item_id}/image/processed", headers=headers).status_code == 404
