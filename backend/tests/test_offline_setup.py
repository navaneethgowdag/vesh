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
