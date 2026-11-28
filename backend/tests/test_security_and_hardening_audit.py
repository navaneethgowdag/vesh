"""
Security, Ownership, SSRF, Hardening & Regression Tests for TailorBird Architecture Audit.
"""

import io
import uuid
import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.core.security import create_access_token, get_password_hash
from app.core.config import settings
from app.core.url_safety import validate_external_image_url
from app.models.user import User
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.outfit import Outfit
from app.services.batch_upload_service import BatchUploadService
from app.services.clothing_image_service import ClothingImageService
from app.services.google_oauth_service import is_allowed_frontend_origin
from app.services.outfit_service import OutfitService
from app.services.wardrobe_gap_service import WardrobeGapService


client = TestClient(app)


def _cleanup_user(db, user_id):
    try:
        db.rollback()
    except Exception:
        pass
    try:
        u = db.query(User).filter(User.id == user_id).first()
        if u:
            db.delete(u)
            db.commit()
    except Exception:
        db.rollback()


def _make_user(db, prefix="sec_user", is_admin=False):
    uid = uuid.uuid4()
    uname = f"{prefix}_{uid.hex[:8]}"
    u = User(
        id=uid,
        username=uname,
        email=f"{uname}@example.com",
        password_hash=get_password_hash("TestPass123!"),
        first_name="Test",
        last_name="User",
        is_active=True,
        is_verified=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    role = "admin" if is_admin else "user"
    tok = create_access_token(subject=str(u.id), role=role)
    return u, {"Authorization": f"Bearer {tok}"}


def test_security_headers_and_cors_origin_validation():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in (resp.headers.get("permissions-policy") or "")

    assert is_allowed_frontend_origin("https://tailorbird.tech") is True
    assert is_allowed_frontend_origin("http://localhost:5173") is True
    assert is_allowed_frontend_origin("http://localhost:5173.attacker.com") is False
    assert is_allowed_frontend_origin("https://attacker.onrender.com") is False
    assert is_allowed_frontend_origin("javascript:alert(1)") is False


def test_reserved_admin_registration_and_prod_fail_closed(monkeypatch):
    uid = uuid.uuid4().hex[:6]
    r1 = client.post("/api/v1/auth/register", json={
        "username": "admin",
        "email": f"attacker_{uid}@example.com",
        "password": "StrongPassword123!",
    })
    assert r1.status_code == 403

    r2 = client.post("/api/v1/auth/register", json={
        "username": f"attacker_{uid}",
        "email": f"attacker_{uid}@tailorbird.internal",
        "password": "StrongPassword123!",
    })
    assert r2.status_code == 403

    # Generic "admin" alias must fail when ADMIN_USERNAME is configured differently
    monkeypatch.setattr(settings, "ADMIN_USERNAME", "super_tailor_admin")
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "")
    r3 = client.post("/api/v1/admin/auth/login", json={
        "username": "admin",
        "password": "AdminSecure2026!",
    })
    assert r3.status_code == 401

    r4 = client.post("/api/v1/admin/auth/login", json={
        "username": "super_tailor_admin",
        "password": "AdminSecure2026!",
    })
    assert r4.status_code == 503


def test_model_learning_promotion_and_rollback_require_admin():
    db = SessionLocal()
    try:
        user, headers = _make_user(db)
        r_prom = client.post(
            "/api/v1/model-learning/versions/v99.0.0/promote",
            json={"confirm": True},
            headers=headers,
        )
        assert r_prom.status_code == 403

        r_rej = client.post(
            "/api/v1/model-learning/versions/v99.0.0/reject",
            headers=headers,
        )
        assert r_rej.status_code == 403

        r_rb = client.post(
            "/api/v1/model-learning/rollback",
            json={"confirm": True, "target_version": "v1.0.0"},
            headers=headers,
        )
        assert r_rb.status_code == 403
    finally:
        db.close()


def test_ssrf_url_validation_and_clothing_ai_ownership():
    for bad in [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8000/health",
        "http://localhost:5432/",
        "http://10.0.0.1/internal",
        "file:///etc/passwd",
        "http://user:pass@example.com/img.jpg",
    ]:
        with pytest.raises(ValueError):
            validate_external_image_url(bad)

    db = SessionLocal()
    try:
        owner, _ = _make_user(db, "own")
        attacker, attacker_headers = _make_user(db, "atk")
        garment = Clothing(user_id=owner.id, name="Owner Shirt", category="Tops", color="White")
        db.add(garment)
        db.commit()

        ssrf_resp = client.post(
            "/api/v1/clothing-ai/predict",
            data={"image_url": "http://169.254.169.254/latest/meta-data/"},
            headers=attacker_headers,
        )
        assert ssrf_resp.status_code == 400

        idor_job = client.post(
            "/api/v1/clothing-ai/jobs",
            json={"clothing_id": str(garment.id)},
            headers=attacker_headers,
        )
        assert idor_job.status_code == 403
    finally:
        db.close()


def test_garment_images_require_owner_auth_and_public_profile_hides_email():
    db = SessionLocal()
    try:
        owner, owner_headers = _make_user(db, "imgown")
        other, other_headers = _make_user(db, "imgoth")
        garment = Clothing(user_id=owner.id, name="Private Coat", category="Outerwear", color="Navy")
        db.add(garment)
        db.commit()

        assert client.get(f"/api/v1/clothing/{garment.id}/image/original").status_code == 401
        assert client.get(f"/api/v1/clothing/{garment.id}/image/processed", headers=other_headers).status_code == 403
        assert client.get(f"/api/v1/clothing/{garment.id}/image/thumbnail").status_code == 401

        pub = client.get(f"/api/v1/users/{owner.username}")
        assert pub.status_code == 200
        assert pub.json().get("email") is None

        pub_other = client.get(f"/api/v1/users/{owner.username}", headers=other_headers)
        assert pub_other.status_code == 200
        assert pub_other.json().get("email") is None

        self_profile = client.get(f"/api/v1/users/{owner.username}", headers=owner_headers)
        assert self_profile.status_code == 200
        assert self_profile.json().get("email") == owner.email

        me_resp = client.get("/api/v1/auth/me", headers=owner_headers)
        assert me_resp.status_code == 200
        assert me_resp.json().get("email") == owner.email
    finally:
        for uid in [u.id for u in (locals().get("owner"), locals().get("other")) if u is not None]:
            _cleanup_user(db, uid)
        db.close()


def test_outfit_update_delete_and_batch_retry_cancel_ownership():
    db = SessionLocal()
    try:
        owner, owner_headers = _make_user(db, "outown")
        other, other_headers = _make_user(db, "outoth")
        item1 = Clothing(user_id=owner.id, name="Top 1", category="Tops", color="Black")
        foreign_item = Clothing(user_id=other.id, name="Other Top", category="Tops", color="Red")
        db.add_all([item1, foreign_item])
        db.commit()

        outfit_svc = OutfitService(db)
        outfit = outfit_svc.create_outfit(
            user_id=owner.id,
            clothing_item_ids=[item1.id],
            name="Owner Look",
        )

        # Foreign update/delete via API must cleanly return 403 (not 500 TypeError)
        assert client.patch(f"/api/v1/outfits/{outfit.id}", json={"name": "Hacked"}, headers=other_headers).status_code == 403
        assert client.delete(f"/api/v1/outfits/{outfit.id}", headers=other_headers).status_code == 403

        # Owner update works & cannot attach foreign clothing item
        updated = outfit_svc.update_outfit(outfit.id, owner.id, name="Updated Look", clothing_item_ids=[item1.id, foreign_item.id])
        assert updated.name == "Updated Look"
        assert [c.id for c in updated.clothing_items] == [item1.id]

        # Batch retry/cancel must fail BEFORE mutating status if wrong user
        batch_id = uuid.uuid4()
        b_item = Clothing(user_id=owner.id, name="Batch Shirt", category="Tops", color="Blue")
        db.add(b_item)
        db.flush()
        ba = ClothingAnalysis(
            clothing_id=b_item.id,
            feature_vector={"batch_id": str(batch_id), "processing_status": "failed", "sequence_order": 0},
        )
        db.add(ba)
        db.commit()

        batch_svc = BatchUploadService(db)
        with pytest.raises(PermissionError):
            batch_svc.retry_failed_items(batch_id, other.id)
        db.refresh(ba)
        assert ba.feature_vector["processing_status"] == "failed"

        with pytest.raises(PermissionError):
            batch_svc.cancel_batch(batch_id, other.id)
    finally:
        db.close()


def test_wardrobe_gap_cache_invalidates_on_item_edit():
    db = SessionLocal()
    try:
        user, _ = _make_user(db, "gap")
        item = Clothing(
            user_id=user.id,
            name="Shirt",
            category="Tops",
            color="Black",
            processing_status="completed",
            review_required=False,
        )
        db.add(item)
        db.commit()

        svc = WardrobeGapService(db)
        res1 = svc.analyze_wardrobe(user.id)
        assert res1["category_distribution"].get("Tops") == 1

        # Mutate metadata without changing item count
        item.category = "Bottoms"
        item.color = "Blue"
        db.commit()

        res2 = svc.analyze_wardrobe(user.id)
        assert res2["category_distribution"].get("Bottoms") == 1
        assert res2["category_distribution"].get("Tops", 0) == 0
    finally:
        db.close()
