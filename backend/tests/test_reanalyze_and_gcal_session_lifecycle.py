"""
Tests for:
1. Re-analyzing already finalized / user-reviewed wardrobe clothing items (`force_refresh=True`)
   so re-analysis updates `verified_attributes`, top-level columns, and canonical `suitable_occasions`.
2. Google Calendar connection persistence while logged in and automatic disconnect on `/auth/logout`.
"""

import pathlib
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.encryption import encrypt_token, decrypt_token
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.google_calendar_connection import GoogleCalendarConnection
from app.models.user import User
from app.services.clothing_prediction_service import prediction_service
from app.services.google_calendar_service import GoogleCalendarService
from app.api.routes.auth import logout as auth_logout
from fastapi import HTTPException, Response


class _MemQuery:
    def __init__(self, rows):
        self._rows = list(rows)

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None


class _MemSession:
    def __init__(self, analyses=None):
        self.analyses = list(analyses or [])
        self.added = []
        self.committed = False

    def add(self, obj):
        self.added.append(obj)
        if isinstance(obj, ClothingAnalysis) and obj not in self.analyses:
            self.analyses.append(obj)

    def flush(self):
        pass

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def refresh(self, obj):
        pass

    def get_bind(self):
        return None

    def query(self, model):
        if model is ClothingAnalysis:
            return _MemQuery(self.analyses)
        return _MemQuery([])


def test_reanalyze_force_refresh_updates_finalized_clothing(monkeypatch):
    """Re-analyzing a finalized garment with `force_refresh=True` refreshes attributes and canonical occasions."""
    monkeypatch.setattr(prediction_service, "_has_table", lambda db, t: False)
    user_id = uuid.uuid4()
    clothing = Clothing(
        id=uuid.uuid4(),
        user_id=user_id,
        name="Old Placeholder Tee",
        category="top",
        subcategory="Tshirts",
        color="White",
        season="Summer",
        occasion="Everyday",
        brand="Acme",
    )
    analysis = ClothingAnalysis(
        id=uuid.uuid4(),
        clothing_id=clothing.id,
        feature_vector={
            "is_finalized": True,
            "verified_attributes": {
                "article_type": "Tshirts",
                "base_colour": "White",
                "usage": "Casual",
                "occasion": "Everyday",
                "suitable_occasions": ["everyday"],
                "brand": "Acme",
            },
            "vault": {"suitable_occasions": ["everyday"]},
            "user_corrections": [{"attribute_name": "usage", "corrected_value": "Casual"}],
        },
    )
    clothing.analysis = analysis
    db = _MemSession(analyses=[analysis])

    new_payload = {
        "model_name": "multitask_efficientnet_b0",
        "model_version": "1.0.0",
        "input_image_source": "original",
        "predicted_category": "Blazers",
        "category_group": "Apparel",
        "category_score": 0.94,
        "category_alternatives": [],
        "predicted_attributes": {
            "category": "outerwear",
            "category_display": "Blazers",
            "subcategory": "Blazers",
            "article_type": "Blazers",
            "master_category": "Apparel",
            "sub_category": "Topwear",
            "gender": "Men",
            "base_colour": "Navy Blue",
            "primary_color": "Navy Blue",
            "color": "Navy Blue",
            "season": "Fall",
            "usage": "Formal",
            "pattern": "Solid",
            "age_group": "Adults-Men",
            "style": "Formal",
        },
        "prediction_scores": {},
        "color_palette": [{"name": "Navy Blue", "hex": "#1E2D4A", "percentage": 85.0}],
    }

    prediction_service.save_prediction(db, clothing, new_payload, user_id, force_refresh=True)

    assert clothing.subcategory == "Blazers"
    assert clothing.color == "Navy Blue"
    assert clothing.brand == "Acme"
    assert "office" in clothing.suitable_occasions
    assert "gym" not in clothing.suitable_occasions
    assert analysis.feature_vector["verified_attributes"]["article_type"] == "Blazers"
    assert "office" in analysis.feature_vector["verified_attributes"]["suitable_occasions"]
    assert analysis.feature_vector["is_finalized"] is True


@pytest.mark.asyncio
async def test_google_calendar_stays_connected_until_logout():
    """
    Google Calendar stays linked across requests and transient Google API errors,
    and disconnects cleanly when the user invokes `/auth/logout`.
    """
    mock_db = MagicMock()
    svc = GoogleCalendarService.__new__(GoogleCalendarService)
    svc.db = mock_db
    svc._has_conn_table = True
    svc.calendar_repo = MagicMock()
    svc.calendar_repo.count_for_user.return_value = 3

    user_id = uuid.uuid4()
    conn = GoogleCalendarConnection(
        id=uuid.uuid4(),
        user_id=user_id,
        encrypted_refresh_token=encrypt_token("fake-refresh-token"),
        google_email="stylist@example.com",
        selected_calendars=["primary"],
        sync_tokens={},
        sync_status="success",
        is_connected=True,
    )
    svc._get_connection_record = MagicMock(return_value=conn)
    svc._save_connection_record = MagicMock()

    status_before = svc.get_status(user_id)
    assert status_before["is_connected"] is True
    assert status_before["google_email"] == "stylist@example.com"

    # Transient token refresh failure must raise 502 (not 401 session wipe) & keep is_connected=True
    mock_client = MagicMock()
    mock_client.post = AsyncMock(return_value=MagicMock(status_code=503, text="unavailable"))
    mock_client_cm = MagicMock()
    mock_client_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client_cm.__aexit__ = AsyncMock(return_value=False)
    with patch("app.services.google_calendar_service.httpx.AsyncClient", return_value=mock_client_cm):
        with pytest.raises(HTTPException) as exc_info:
            await svc.get_valid_access_token(user_id)
        assert exc_info.value.status_code == 502
    assert conn.is_connected is True

    # User logs out -> Google Calendar disconnects cleanly
    fake_user = MagicMock(spec=User)
    fake_user.id = user_id
    response = Response()
    with patch("app.services.google_calendar_service.GoogleCalendarService") as gcal_cls:
        mock_inst = MagicMock()
        mock_inst.disconnect = AsyncMock(return_value=True)
        gcal_cls.return_value = mock_inst
        res = await auth_logout(response=response, db=mock_db, current_user=fake_user)
        assert res["message"] == "Successfully logged out"
        mock_inst.disconnect.assert_awaited_once_with(user_id=user_id)


def test_frontend_reanalyze_and_gcal_guard_present():
    """Verify frontend api.ts protects session on Google Calendar 401 and invalidates caches on reanalyze/logout."""
    root = pathlib.Path(__file__).resolve().parents[2]
    api_ts = (root / "frontend" / "src" / "services" / "api.ts").read_text(encoding="utf-8")
    clothing_card = (root / "frontend" / "src" / "components" / "wardrobe" / "ClothingCard.tsx").read_text(encoding="utf-8")

    assert "!endpoint.startsWith('/calendar/google')" in api_ts
    assert "apiCache.invalidate('clothing')" in api_ts
    assert "getAttributes(itemId: string): Promise<any> {\n      return request<any>('/clothing/' + itemId + '/attributes', { bypassCache: true });" in api_ts
    assert "handleReanalyze" in clothing_card
