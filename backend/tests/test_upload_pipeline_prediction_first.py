"""
Test Suite for Clothing Upload Pipeline (Predict on Original Image -> User Attribute Review -> Finalize).
"""

import os
import io
import uuid
from PIL import Image, ImageDraw
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.models.user import User
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.clothing_image import ClothingImage
from app.ai.fashion_model import fashion_model_service
from app.services.clothing_image_service import ClothingImageService
from app.services.clothing_processing_service import ClothingProcessingService
from app.services.clothing_prediction_service import prediction_service
from app.api.deps import get_current_user


@pytest.fixture
def test_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_or_create_user(db, email, username):
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            id=uuid.uuid4(),
            email=email,
            username=username,
            password_hash="mock_hashed_pw",
            first_name="Pipeline",
            last_name="Tester",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def _create_synthetic_garment_bytes(color=(30, 80, 160), size=(300, 300)) -> bytes:
    """Create a synthetic shirt garment image bytes buffer with distinct foreground silhouette."""
    img = Image.new("RGB", size, color=(240, 240, 240))
    draw = ImageDraw.Draw(img)
    w, h = size
    draw.rectangle([int(w * 0.25), int(h * 0.20), int(w * 0.75), int(h * 0.85)], fill=color)
    draw.polygon(
        [(int(w * 0.25), int(h * 0.20)), (int(w * 0.10), int(h * 0.40)), (int(w * 0.18), int(h * 0.48)), (int(w * 0.25), int(h * 0.34))],
        fill=color,
    )
    draw.polygon(
        [(int(w * 0.75), int(h * 0.20)), (int(w * 0.90), int(h * 0.40)), (int(w * 0.82), int(h * 0.48)), (int(w * 0.75), int(h * 0.34))],
        fill=color,
    )
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def test_predict_original_garment_runs_on_original_image(test_db):
    """
    Verify model receives the ORIGINAL uploaded image and transitions to review state.
    """
    user = _get_or_create_user(test_db, "pred_first_user@tailorbird.test", "pred_first_user")
    image_svc = ClothingImageService(test_db)
    processor = ClothingProcessingService(test_db)

    # 1. Create clothing record
    clothing = Clothing(
        id=uuid.uuid4(),
        user_id=user.id,
        name="Test Original Blue Shirt",
        category="Tops",
        color="Blue",
        season="All-Season",
        occasion="Casual Daily",
    )
    test_db.add(clothing)
    test_db.flush()

    # 2. Store ORIGINAL optimized image
    orig_bytes = _create_synthetic_garment_bytes(color=(25, 60, 180), size=(250, 250))
    image_svc.store_image(
        clothing_id=clothing.id,
        user_id=user.id,
        image_bytes=orig_bytes,
        image_type="original",
        mime_type="image/jpeg",
    )

    # 3. Execute predict_original_garment directly on original image
    res = processor.predict_original_garment(clothing_id=clothing.id, user_id=user.id)

    assert res["status"] in ("predictions_ready", "ready_for_review")
    assert res["stage"] in ("predictions_ready", "analysis_completed")
    assert res["review_required"] is True
    assert "has_processed" not in res
    assert "prediction" in res

    pred = res["prediction"]
    assert pred["input_image_source"] == "original"
    assert "article_type" in pred["prediction_scores"] or "predicted_category" in pred
    assert pred["predicted_attributes"]["color"] is not None


def test_api_upload_endpoint_returns_predictions_ready_synchronously(test_db):
    """
    Test Step 3 API flow:
    POST /clothing/upload runs predictions on original image and returns
    status='predictions_ready', stage='predictions_ready' with predictions payload.
    """
    user = _get_or_create_user(test_db, "api_upload_test@tailorbird.test", "api_upload_user")

    # Override authentication
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    try:
        img_bytes = _create_synthetic_garment_bytes(color=(40, 140, 60), size=(200, 200))

        response = client.post(
            "/api/v1/clothing/upload",
            files={"file": ("green_top.jpg", img_bytes, "image/jpeg")},
            data={"name": "Green Casual Top", "category": "Tops"},
        )

        assert response.status_code == 202
        data = response.json()
        assert data["status"] in ("predictions_ready", "ready_for_review")
        assert data["stage"] in ("predictions_ready", "analysis_completed")
        assert "item_id" in data
        assert "original_image_url" in data
        assert data["prediction"] is not None
        assert "predicted_attributes" in data["prediction"]

        item_id = data["item_id"]

        # Check processing status via GET /clothing/{id}/processing-status
        status_resp = client.get(f"/api/v1/clothing/{item_id}/processing-status")
        assert status_resp.status_code == 200
        s_data = status_resp.json()
        assert s_data["status"] in ("predictions_ready", "ready_for_review")
        assert s_data["stage"] in ("predictions_ready", "analysis_completed")

    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_api_upload_review_and_finalize_original_image_flow(test_db):
    """
    Verify upload -> attribute patch -> finalize preserves user edits and original image.
    """
    user = _get_or_create_user(test_db, "api_review_flow@tailorbird.test", "api_review_flow_user")
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    try:
        img_bytes = _create_synthetic_garment_bytes(color=(100, 40, 150), size=(200, 200))
        up_resp = client.post(
            "/api/v1/clothing/upload",
            files={"file": ("purple_skirt.jpg", img_bytes, "image/jpeg")},
            data={"name": "Purple Skirt", "category": "Bottoms"},
        )
        assert up_resp.status_code == 202
        item_id = up_resp.json()["item_id"]

        # User updates attributes during review
        patch_resp = client.patch(
            f"/api/v1/clothing/{item_id}/attributes",
            json={"pattern": "Striped", "season": "Spring"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["current_attributes"]["pattern"] == "Striped"

        # Finalize garment directly with original image
        fin_resp = client.post(f"/api/v1/clothing/{item_id}/finalize")
        assert fin_resp.status_code == 200
        assert fin_resp.json()["is_finalized"] is True

        clothing_item = test_db.query(Clothing).filter(Clothing.id == uuid.UUID(item_id)).first()
        assert clothing_item.image_url is not None

    finally:
        app.dependency_overrides.pop(get_current_user, None)
