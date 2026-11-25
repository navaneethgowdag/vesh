"""Tests for weekly planner calendar/routine selection, wear undo, and post-reanalysis approval."""

import json
import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.calendar_event import CalendarEvent
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.google_calendar_connection import GoogleCalendarConnection
from app.models.outfit import Outfit
from app.models.user import User
from app.models.user_preference import UserPreference
from app.models.wear_history import WearHistory
from app.models.weekly_plan import WeeklyPlan, WeeklyPlanDay
from app.services.clothing_prediction_service import prediction_service
from app.services.recommendation_service import RecommendationService
from app.services.weekly_planner_service import WeeklyPlannerService


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _create_user_with_routine(db) -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"tester_{uuid.uuid4().hex[:8]}@example.com",
        username=f"tester_{uuid.uuid4().hex[:8]}",
        password_hash="hashed",
        is_active=True,
    )
    db.add(user)
    db.flush()

    pref = UserPreference(
        id=uuid.uuid4(),
        user_id=user.id,
        preferred_fits={
            "fits": ["regular"],
            "weekly_routine": [
                {"day": "Monday", "activity": "College", "time_range": "09:00-16:00", "dress_code": "Casual"},
                {"day": "Tuesday", "activity": "Gym", "time_range": "07:00-08:30", "dress_code": "Athletic"},
                {"day": "Wednesday", "activity": "Work", "time_range": "09:00-18:00", "dress_code": "Smart Casual"},
            ],
        },
    )
    db.add(pref)
    db.commit()
    db.refresh(user)
    return user


def _monday_of_current_week() -> date:
    today = date.today()
    return today - timedelta(days=today.weekday())


def test_weekly_planner_uses_groq_sentiment_when_google_calendar_connected_and_planned(db_session):
    user = _create_user_with_routine(db_session)
    monday = _monday_of_current_week()
    tuesday = monday + timedelta(days=1)

    conn = GoogleCalendarConnection(
        id=uuid.uuid4(),
        user_id=user.id,
        encrypted_refresh_token="enc-token",
        google_email="user@gmail.com",
        is_connected=True,
    )
    db_session.add(conn)

    # Monday has a calendar event; Tuesday has NO calendar event
    ev = CalendarEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        title="Executive Investor Board Presentation",
        event_date=monday,
        event_source="google",
        google_event_id="gcal_evt_1",
    )
    db_session.add(ev)
    db_session.commit()

    mock_llm = MagicMock()
    mock_llm.provider_name = "groq"
    mock_llm.generate.return_value = json.dumps({
        "occasion": "Business Meeting",
        "sentiment": "confident",
        "dress_code": "formal",
        "formality": 0.9,
        "palette_hint": "Charcoal & Crisp White",
        "rationale": "Sharp tailoring aligns with an executive board presentation.",
    })

    svc = WeeklyPlannerService(db_session)
    assert svc._is_google_calendar_connected(user.id) is True

    with patch("app.services.calendar_sentiment_service.get_llm_provider", return_value=mock_llm):
        monday_ctx = svc._resolve_day_occasion_context(user.id, monday, google_calendar_connected=True)
        tuesday_ctx = svc._resolve_day_occasion_context(user.id, tuesday, google_calendar_connected=True)

    assert mock_llm.generate.called
    assert monday_ctx["occasion"] == "Business Meeting"
    assert monday_ctx["occasion_source"] == "google_calendar_sentiment"
    assert monday_ctx["provider"] == "rag-groq"

    # Tuesday has NO calendar plan -> must fall back to user's Tuesday routine ("Gym")
    assert tuesday_ctx["occasion"] == "Gym"
    assert tuesday_ctx["occasion_source"] == "daily_routine"
    assert tuesday_ctx["google_calendar_connected"] is True


def test_weekly_planner_uses_daily_routine_when_google_calendar_disconnected(db_session):
    user = _create_user_with_routine(db_session)
    monday = _monday_of_current_week()

    # Disconnected state even if an old google event exists in DB
    conn = GoogleCalendarConnection(
        id=uuid.uuid4(),
        user_id=user.id,
        encrypted_refresh_token=None,
        google_email="user@gmail.com",
        is_connected=False,
    )
    db_session.add(conn)
    db_session.add(CalendarEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        title="Old Disconnected Gala",
        event_date=monday,
        event_source="google",
        google_event_id="stale_gcal_evt",
    ))
    db_session.commit()

    svc = WeeklyPlannerService(db_session)
    assert svc._is_google_calendar_connected(user.id) is False

    day_ctx = svc._resolve_day_occasion_context(user.id, monday, google_calendar_connected=False)
    assert day_ctx["occasion"] == "College"
    assert day_ctx["occasion_source"] == "daily_routine"
    assert day_ctx["google_calendar_connected"] is False


def test_undo_wear_restores_wear_history_laundry_and_planner_status(db_session):
    user = _create_user_with_routine(db_session)
    today = date.today()

    shirt = Clothing(
        id=uuid.uuid4(),
        user_id=user.id,
        name="Oxford White Shirt",
        category="topwear",
        color="White",
        wear_count=0,
        wear_count_since_wash=0,
        laundry_status="clean",
    )
    chinos = Clothing(
        id=uuid.uuid4(),
        user_id=user.id,
        name="Navy Chinos",
        category="bottomwear",
        color="Navy",
        wear_count=0,
        wear_count_since_wash=0,
        laundry_status="clean",
    )
    db_session.add_all([shirt, chinos])
    db_session.flush()

    outfit = Outfit(
        id=uuid.uuid4(),
        user_id=user.id,
        name="Smart Work Fit",
        occasion="Office",
    )
    outfit.clothing_items = [shirt, chinos]
    db_session.add(outfit)
    db_session.flush()

    plan = WeeklyPlan(
        id=uuid.uuid4(),
        user_id=user.id,
        week_start_date=today - timedelta(days=today.weekday()),
        week_end_date=today - timedelta(days=today.weekday()) + timedelta(days=6),
        wardrobe_fingerprint="fp-test",
    )
    day = WeeklyPlanDay(
        id=uuid.uuid4(),
        weekly_plan_id=plan.id,
        plan_date=today,
        outfit_id=outfit.id,
        status="planned",
    )
    plan.days = [day]
    db_session.add(plan)
    db_session.commit()

    planner_svc = WeeklyPlannerService(db_session)
    updated_worn = planner_svc.update_day_status(user.id, plan.id, day.id, "worn")
    assert updated_worn.status == "worn"
    assert db_session.query(WearHistory).filter(WearHistory.user_id == user.id).count() == 1
    db_session.refresh(shirt)
    assert shirt.wear_count >= 1
    assert shirt.wear_count_since_wash == 1

    # Undo wore via planner status transition back to planned
    reverted = planner_svc.update_day_status(user.id, plan.id, day.id, "planned")
    assert reverted.status == "planned"
    assert db_session.query(WearHistory).filter(WearHistory.user_id == user.id).count() == 0
    db_session.refresh(shirt)
    assert shirt.wear_count_since_wash == 0
    assert shirt.laundry_status == "clean"

    # Also verify standalone recommendation wear + undo_mark_outfit_as_worn
    rec_svc = RecommendationService(db_session)
    rec_svc.mark_outfit_as_worn(user_id=user.id, outfit_id=outfit.id)
    assert db_session.query(WearHistory).filter(WearHistory.user_id == user.id).count() == 1
    undo_res = rec_svc.undo_mark_outfit_as_worn(user_id=user.id, outfit_id=outfit.id)
    assert undo_res["success"] is True
    assert db_session.query(WearHistory).filter(WearHistory.user_id == user.id).count() == 0
    db_session.refresh(shirt)
    assert shirt.wear_count_since_wash == 0


def test_reanalyze_requires_explicit_user_approval_before_finalization(db_session):
    user = _create_user_with_routine(db_session)
    clothing = Clothing(
        id=uuid.uuid4(),
        user_id=user.id,
        name="Linen Shirt",
        category="topwear",
        color="Beige",
        processing_status="completed",
        processing_stage="completed",
        review_required=False,
    )
    db_session.add(clothing)
    db_session.flush()

    analysis = ClothingAnalysis(
        id=uuid.uuid4(),
        clothing_id=clothing.id,
        feature_vector={"is_finalized": True, "verified_attributes": {"name": "Linen Shirt"}},
    )
    db_session.add(analysis)
    db_session.commit()

    # Simulate re-analyze route calling save_prediction(..., force_refresh=True) + metadata update
    pred_payload = {
        "model_name": "multitask_efficientnet_b0",
        "model_version": "2.0",
        "input_image_source": "original",
        "predicted_category": "Shirts",
        "category_group": "topwear",
        "category_score": 0.94,
        "predicted_attributes": {
            "article_type": "Shirts",
            "master_category": "Apparel",
            "sub_category": "Topwear",
            "base_colour": "Beige",
            "pattern": "Solid",
            "season": "Summer",
            "usage": "Casual",
        },
        "prediction_scores": {"article_type": {"label": "Shirts", "confidence": 0.94}},
    }

    saved = prediction_service.save_prediction(
        db_session,
        clothing,
        pred_payload,
        user.id,
        force_refresh=True,
    )
    from app.services.clothing_processing_service import ClothingProcessingService
    ClothingProcessingService(db_session)._update_metadata(
        clothing=clothing,
        status="ready_for_review",
        stage="analysis_completed",
        review_required=True,
        commit=True,
    )

    attrs = prediction_service.get_attributes(db_session, clothing, user.id)
    assert saved["predicted_category"] == "Shirts"
    assert clothing.review_required is True
    assert clothing.processing_status == "ready_for_review"
    assert attrs["is_finalized"] is False

    # User explicitly approves / finalizes
    finalized = prediction_service.finalize_clothing(db_session, clothing, user.id)
    assert finalized["is_finalized"] is True
    assert clothing.review_required is False
    assert clothing.processing_status == "completed"
