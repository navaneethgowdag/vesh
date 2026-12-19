from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.routes.users import initial_profile
from app.schemas.user import InitialProfile
from app.repositories import vault_repository


def test_profile_requires_password_and_is_single_use():
    db = MagicMock()
    user = SimpleNamespace(id=uuid4(), email="sample@example.org", password_hash="!oauth_google_abc")
    pref = SimpleNamespace(preferred_fits={"setup_stage": "profile", "fits": ["regular"]}, onboarding_completed=False)
    db.query.return_value.filter_by.return_value.with_for_update.return_value.first.return_value = pref
    data = InitialProfile(full_name="  Sample   User ", username="SAMPLE_1", gender="female")
    with pytest.raises(HTTPException) as exc:
        initial_profile(data, db, user)
    assert exc.value.status_code == 403
    user.password_hash = "saved"
    with patch("app.repositories.user_repository.UserRepository.get_by_username") as lookup:
        lookup.return_value = SimpleNamespace(id=uuid4())
        with pytest.raises(HTTPException) as exc:
            initial_profile(data, db, user)
        assert exc.value.status_code == 409
        db.commit.assert_not_called()
        lookup.return_value = None
        initial_profile(data, db, user)
        assert user.username == "sample_1" and user.display_name == "Sample User"
        assert pref.preferred_fits == {"setup_stage": "preferences", "fits": ["regular"], "gender": "female"}
        with pytest.raises(HTTPException):
            initial_profile(data, db, user)
        db.commit.assert_called_once()


@pytest.mark.parametrize("indexed", [True, False])
def test_vault_uses_membership_when_available(indexed):
    db = MagicMock()
    query = db.query.return_value
    for method in ("options", "filter", "join", "order_by"):
        getattr(query, method).return_value = query
    item = SimpleNamespace(is_vault_item=True)
    query.all.return_value = [item, SimpleNamespace(is_vault_item=False)]
    with patch.object(vault_repository, "has_table", return_value=indexed):
        assert vault_repository.list_owned_vault(db, uuid4()) == [item]
    assert query.join.called == indexed
    assert query.filter.call_count == 1 + int(indexed)


def test_style_corrections_update_tags_and_preserve_prediction():
    from app.services.clothing_prediction_service import ClothingPredictionService

    service = ClothingPredictionService()
    prediction = {"predicted_attributes": {"style": "Casual"}}
    analysis = SimpleNamespace(feature_vector={"ai_predictions": prediction})
    garment = SimpleNamespace(id=uuid4(), attribute_provenance={}, set_provenance=MagicMock())
    with patch.object(service, "get_or_create_analysis", return_value=analysis), \
         patch.object(service, "_has_table", return_value=False), \
         patch.object(service, "get_attributes", return_value={}):
        service.update_attributes(MagicMock(), garment, uuid4(), {"style": " Classic "})
    assert analysis.style_tags == ["Classic"]
    assert analysis.feature_vector["verified_attributes"]["style"] == "Classic"
    assert analysis.feature_vector["ai_predictions"]["predicted_attributes"]["style"] == "Casual"
    assert garment.attribute_provenance["style"] == "user_confirmed"


def test_weather_off_overrides_saved_city_and_preserves_unrelated_settings():
    from app.schemas.user import StylingProfileUpdate
    from app.services.routine import resolve_weather

    patch_data = StylingProfileUpdate(recommendation_settings={"weather_mode": "off"})
    changes = patch_data.recommendation_settings.model_dump(exclude_unset=True)
    assert changes == {"weather_mode": "off"}
    pref = SimpleNamespace(recommendation_settings={"weather_city": "Mumbai", **changes})
    assert resolve_weather(pref, "Delhi") == (False, None)
    pref.recommendation_settings["weather_mode"] = "city"
    assert resolve_weather(pref, "Delhi") == (True, "Mumbai")
    assert resolve_weather(None, "Delhi") == (True, "Delhi")


@pytest.mark.asyncio
@pytest.mark.parametrize("email,verified,allowed", [
    ("Owner@example.org", True, True),
    ("other@example.org", True, False),
    ("owner@example.org", False, False),
    ("", True, False),
])
async def test_calendar_requires_verified_registered_email(email, verified, allowed):
    from unittest.mock import AsyncMock
    from app.services.google_calendar_service import GoogleCalendarService

    db = MagicMock()
    db.get.return_value.email = "owner@example.org"
    service = GoogleCalendarService(db)
    service.exchange_code = AsyncMock(return_value={"access_token": "access", "refresh_token": "refresh"})
    service._stored_connection = MagicMock(return_value=None)
    service._save_connection_record = MagicMock()
    with patch("app.services.google_calendar_service.httpx.AsyncClient") as client, \
         patch("app.services.google_calendar_service.encrypt_token", return_value="stored"):
        response = MagicMock(status_code=200)
        response.json.return_value = {"email": email, "email_verified": verified}
        client.return_value.__aenter__.return_value.get = AsyncMock(return_value=response)
        if allowed:
            result = await service.complete_connection(uuid4(), "code")
            assert result.google_email == "owner@example.org"
            service._save_connection_record.assert_called_once()
        else:
            with pytest.raises(HTTPException) as exc:
                await service.complete_connection(uuid4(), "code")
            assert exc.value.status_code == 403
            service._save_connection_record.assert_not_called()


def test_old_calendar_mismatch_is_disconnected():
    from app.services.google_calendar_service import GoogleCalendarService

    db = MagicMock()
    db.get.return_value.email = "owner@example.org"
    service = GoogleCalendarService(db)
    service._stored_connection = MagicMock(return_value=SimpleNamespace(
        google_email="another@example.org", is_connected=True, encrypted_refresh_token="unused"))
    assert service.get_status(uuid4())["is_connected"] is False


def test_calendar_manual_wear_undo_and_plan_restore():
    from datetime import date
    from app.services.recommendation_service import RecommendationService
    from app.models.calendar_event import CalendarEvent
    db = MagicMock()
    service = RecommendationService.__new__(RecommendationService)
    service.db = db
    user_id, day = uuid4(), date(2026, 12, 14)
    outfit = SimpleNamespace(id=uuid4(), occasion="Office")
    query = db.query.return_value.filter.return_value
    query.all.return_value = []
    with patch("app.repositories.suggestion_cache_repository.get_known_tables", return_value={"calendar_events"}):
        service._sync_wear_calendar(user_id, outfit, day, True)
        generated = db.add.call_args.args[0]
        assert generated.event_date == day and generated.event_type == "outfit_worn"
        assert generated.user_id == user_id and generated.status == "completed"
        query.all.return_value = [generated]
        service._sync_wear_calendar(user_id, outfit, day, True)
        db.add.assert_called_once()
        service._sync_wear_calendar(user_id, outfit, day, False)
        db.delete.assert_called_once_with(generated)
        plan = CalendarEvent(event_type="planned_outfit", event_source="tailorbird", title="Worn: conference", status="scheduled")
        query.all.return_value = [plan]
        service._sync_wear_calendar(user_id, outfit, day, True)
        assert plan.status == "completed"
        service._sync_wear_calendar(user_id, outfit, day, False)
        assert plan.status == "scheduled"
        db.delete.assert_called_once()


def test_calendar_single_garment_uses_active_log_only():
    from datetime import date, datetime, timezone
    from app.services.calendar_service import CalendarService
    from app.schemas.calendar import CalendarEventResponse
    from app.api.routes.laundry import WearUndoRequest

    db = MagicMock()
    service = CalendarService(db)
    service.repo = MagicMock(_has_table=False)
    service.repo.list_for_user.side_effect = lambda **kw: []
    day = date(2026, 12, 14)
    assert WearUndoRequest(date=day.isoformat()).date == day
    user = uuid4()
    log = SimpleNamespace(id=uuid4(), outfit_id=None, item_id=uuid4(), worn_on=day,
                          undone_at=None, created_at=datetime.now(timezone.utc))
    db.query.return_value.filter.return_value.all.return_value = [(log.item_id, "Blue shirt")]
    with patch("app.repositories.laundry_repository.LaundryRepository.get_wear_logs", return_value=[log]):
        events = service.list_events(user, day, day)
        assert CalendarEventResponse.model_validate(events[0]).worn_item_id == log.item_id
        assert service.list_events(user, day, day, source_filter="google") == []
        log.undone_at = datetime.now(timezone.utc)
        assert service.list_events(user, day, day) == []


def test_shared_garment_stays_counted_when_standalone_wear_is_removed():
    from datetime import date
    from app.services.laundry_service import LaundryService

    db = MagicMock()
    user, shared, solo, outfit = uuid4(), uuid4(), uuid4(), uuid4()
    day = date(2026, 12, 14)
    service = LaundryService(db)
    service.repo = MagicMock()
    service.repo.undo_wear_logs.return_value = [solo]
    db.query.return_value.join.return_value.filter.return_value.all.return_value = [(shared, outfit)]
    db.query.return_value.filter.return_value.all.return_value = []
    with patch("app.repositories.suggestion_cache_repository.SuggestionCacheRepository"):
        service.undo_wear(user, item_ids=[shared, solo], target_date=day)
    service.repo.attach_shared_logs.assert_called_once_with(user, day, {shared: outfit})
    service.repo.undo_wear_logs.assert_called_once_with(user, [solo], day)
