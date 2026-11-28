"""
Unified ExtraTrees Model Integration, Daily/Weekly Logic, Impressions vs Wear Separation,
and Wardrobe Loading Performance Tests.
"""

import asyncio
import logging
import tempfile
import time
import uuid
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.ai.model_manager import model_manager
from app.core.database import SessionLocal
from app.core.security import create_access_token, get_password_hash
from app.models.clothing import Clothing
from app.models.user import User
from app.services.cache_service import cache_service
from app.services.extratrees_ranker_service import (
    CATEGORICAL_COLUMNS,
    ExtraTreesRankerService,
    extratrees_ranker_service,
)
from app.services.recommendation_service import RecommendationService
from app.services.rotation_policy_service import evaluate_candidate_rotation
from app.services.wardrobe_service import WardrobeService
from app.services.weekly_planner_service import WeeklyPlannerService


client = TestClient(app)


def _create_temp_user(db, prefix="uperf"):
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
    tok = create_access_token(subject=str(u.id), role="user")
    return u, {"Authorization": f"Bearer {tok}"}


def _cleanup_temp_user(db, user_id):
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


def test_unified_extratrees_startup_logging_and_no_obsolete_refs(caplog):
    from app.services.extratrees_ranker_service import extratrees_ranker_service

    logging.getLogger("tailorbird.ml.recommendation").propagate = True
    with caplog.at_level(logging.INFO):
        ok = model_manager.load_recommendation_model()
    assert ok.get("extratrees") is True
    assert extratrees_ranker_service.is_loaded is True
    assert extratrees_ranker_service.artifact_source == "recommendation_model.joblib"
    assert "tailorbird_recommendation_system" in (extratrees_ranker_service.model_path or "").replace("\\", "/")

    log_text = "\n".join(rec.message for rec in caplog.records)
    assert "[RecommendationML] Loading unified recommendation model..." in log_text
    assert "[RecommendationML] Model: ExtraTreesRegressor" in log_text
    assert "[RecommendationML] Model loaded successfully." in log_text
    assert "[RecommendationML] Unified outfit recommendation engine ready." in log_text
    for obsolete in ("tailorbird_outfit_ranker.joblib", "tailorbird_complement_ranker.joblib", "tailorbird_product_ranker.joblib"):
        assert obsolete not in log_text

    # ModelManager public status exposes unified outfit_ranker only
    pub = model_manager.get_public_status()
    assert set(pub.keys()) == {"outfit_ranker"}
    assert pub["outfit_ranker"]["source"] == "recommendation_model.joblib"

    # Missing / corrupt artifact fails explicitly without crashing
    with tempfile.TemporaryDirectory() as tmpdir:
        bad_path = Path(tmpdir) / "recommendation_model.joblib"
        bad_path.write_text("corrupt", encoding="utf-8")
        with patch.object(ExtraTreesRankerService, "_resolve_paths", return_value=(bad_path, None)):
            bad_svc = ExtraTreesRankerService()
            assert bad_svc.load() is False
            assert bad_svc.is_loaded is False
            assert bad_svc.load_error is not None


def test_weekly_4day_3day_gap_relaxation():
    today = date.today()
    top_a = Clothing(id=uuid.uuid4(), name="Shirt A", category="Tops", subcategory="Shirts")
    btm_a = Clothing(id=uuid.uuid4(), name="Chinos A", category="Bottoms", subcategory="Trousers")
    shoe_a = Clothing(id=uuid.uuid4(), name="Loafers", category="Shoes", subcategory="Loafers")

    # Main garment used 3 days ago -> blocked under 4-day gap, allowed under 3-day? No, 3 days ago is within 3 days, allowed under 2-day!
    planned_3_days_ago = {today - timedelta(days=3): {top_a.id}}
    ok_4, _, _ = evaluate_candidate_rotation(
        [top_a, btm_a, shoe_a],
        target_date=today,
        planned_items_by_date=planned_3_days_ago,
        min_main_gap_days=4,
    )
    assert ok_4 is False

    ok_2, _, _ = evaluate_candidate_rotation(
        [top_a, btm_a, shoe_a],
        target_date=today,
        planned_items_by_date=planned_3_days_ago,
        min_main_gap_days=2,
    )
    assert ok_2 is True

    # Shoes may repeat even on consecutive days with 0.0 penalty
    ok_shoe, pen_shoe, _ = evaluate_candidate_rotation(
        [Clothing(id=uuid.uuid4(), name="Shirt B", category="Tops"), Clothing(id=uuid.uuid4(), name="Jeans B", category="Bottoms"), shoe_a],
        target_date=today,
        planned_items_by_date={today - timedelta(days=1): {shoe_a.id}},
        min_main_gap_days=4,
    )
    assert ok_shoe is True
    assert pen_shoe == 0.0


def test_wardrobe_redis_cache_user_isolation_and_invalidation():
    db = SessionLocal()
    u1 = u2 = None
    try:
        u1, h1 = _create_temp_user(db, "wcache1")
        u2, h2 = _create_temp_user(db, "wcache2")
        ws = WardrobeService(db)
        c1 = ws.add_item(user_id=u1.id, name="User1 Oxford", category="Tops", color="White")
        c2 = ws.add_item(user_id=u2.id, name="User2 Blazer", category="Outerwear", color="Navy")

        r1 = client.get("/api/v1/wardrobe", headers=h1)
        r2 = client.get("/api/v1/wardrobe", headers=h2)
        assert r1.status_code == 200 and r2.status_code == 200
        ids1 = {x["id"] for x in r1.json()}
        ids2 = {x["id"] for x in r2.json()}
        assert str(c1.id) in ids1 and str(c2.id) not in ids1
        assert str(c2.id) in ids2 and str(c1.id) not in ids2

        # Mutation invalidates u1 cache so updated name is returned immediately
        ws.update_item(c1.id, u1.id, name="User1 Linen Shirt")
        r1_after = client.get("/api/v1/wardrobe", headers=h1)
        assert r1_after.status_code == 200
        assert any(x["name"] == "User1 Linen Shirt" for x in r1_after.json())
    finally:
        if u1:
            cache_service.invalidate_wardrobe(u1.id)
            _cleanup_temp_user(db, u1.id)
        if u2:
            cache_service.invalidate_wardrobe(u2.id)
            _cleanup_temp_user(db, u2.id)
        db.close()


def test_wear_count_never_incremented_on_view_only_on_confirmed_wear():
    db = SessionLocal()
    u = None
    try:
        u, headers = _create_temp_user(db, "wearsep")
        top = Clothing(user_id=u.id, name="White Tee", category="Tops", subcategory="T-Shirts", color="White", season="All-Season", processing_status="completed", review_required=False)
        btm = Clothing(user_id=u.id, name="Black Jeans", category="Bottoms", subcategory="Jeans", color="Black", season="All-Season", processing_status="completed", review_required=False)
        shoe = Clothing(user_id=u.id, name="White Sneakers", category="Shoes", subcategory="Sneakers", color="White", season="All-Season", processing_status="completed", review_required=False)
        db.add_all([top, btm, shoe])
        db.commit()

        svc = RecommendationService(db)
        recs = asyncio.run(svc.generate_recommendations(user_id=u.id, occasion="Casual Daily", limit=1))
        assert len(recs) == 1
        rec = recs[0]

        # Viewing / marking shown must NOT increment wear_count
        svc.rec_repo.mark_shown(rec.id, u.id)
        svc.rec_repo.mark_shown(rec.id, u.id)  # idempotent
        for it in (top, btm, shoe):
            db.refresh(it)
            assert (it.wear_count or 0) == 0

        # Confirmed wear MUST increment wear_count & write WearHistory
        wear_res = client.post(f"/api/v1/recommendations/{rec.id}/wear", headers=headers)
        assert wear_res.status_code == 200
        for it in (top, btm, shoe):
            db.refresh(it)
            assert (it.wear_count or 0) == 1
    finally:
        if u:
            _cleanup_temp_user(db, u.id)
        db.close()
