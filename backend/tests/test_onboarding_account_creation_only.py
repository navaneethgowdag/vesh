"""
Tests guaranteeing that onboarding data collection runs ONLY during new account creation
and redirects cleanly to /home after completion (while returning logins go straight to /home).
"""

import pathlib
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import Request

from app.models.user import User
from app.services.google_oauth_service import store_exchange_ticket, consume_exchange_ticket
from app.api.routes.auth import google_oauth_callback, exchange_google_ticket
from app.schemas.auth import GoogleExchangeRequest


def test_exchange_ticket_carries_is_new_user_flag():
    t_new = store_exchange_ticket(user_id=str(uuid.uuid4()), username="newu", destination="/onboarding", is_new_user=True)
    d_new = consume_exchange_ticket(t_new)
    assert d_new is not None
    assert d_new["is_new_user"] is True
    assert d_new["destination"] == "/onboarding"

    t_old = store_exchange_ticket(user_id=str(uuid.uuid4()), username="oldu", destination="/home", is_new_user=False)
    d_old = consume_exchange_ticket(t_old)
    assert d_old is not None
    assert d_old["is_new_user"] is False
    assert d_old["destination"] == "/home"


@pytest.mark.asyncio
async def test_google_oauth_routes_only_new_accounts_to_onboarding():
    existing_user = User(id=uuid.uuid4(), username="returning_user", email="ret@example.com", password_hash="h", is_active=True)
    new_user = User(id=uuid.uuid4(), username="fresh_user", email="new@example.com", password_hash="h", is_active=True)

    dummy_request = MagicMock(spec=Request)
    dummy_request.url.scheme = "http"
    dummy_request.headers = {}

    db_mock = MagicMock()

    # Case 1: Existing user clicks "Sign up with Google" (which requests destination="/onboarding")
    with patch("app.api.routes.auth.GoogleOAuthService") as MockServiceCls:
        svc = MockServiceCls.return_value
        svc.verify_state.return_value = {
            "dest": "/onboarding",
            "action": "signup",
            "frontend_url": "http://localhost:5173",
            "redirect_uri": "http://localhost:8000/api/v1/auth/google/callback",
        }
        svc.exchange_code_for_tokens = AsyncMock(return_value={"id_token": "tok"})
        svc.verify_id_token.return_value = {"sub": "sub1", "email": "ret@example.com", "email_verified": True}
        svc.authenticate_or_register_google_user.return_value = (existing_user, False)

        resp = await google_oauth_callback(request=dummy_request, code="code1", state="st1", db=db_mock)
        assert resp.status_code == 302
        loc = resp.headers["location"]
        assert "destination=/home" in loc
        assert "destination=/onboarding" not in loc

    # Case 2: Newly created Google user (is_new=True) goes to /onboarding
    with patch("app.api.routes.auth.GoogleOAuthService") as MockServiceCls:
        svc = MockServiceCls.return_value
        svc.verify_state.return_value = {
            "dest": "/home",
            "action": "login",
            "frontend_url": "http://localhost:5173",
            "redirect_uri": "http://localhost:8000/api/v1/auth/google/callback",
        }
        svc.exchange_code_for_tokens = AsyncMock(return_value={"id_token": "tok"})
        svc.verify_id_token.return_value = {"sub": "sub2", "email": "new@example.com", "email_verified": True}
        svc.authenticate_or_register_google_user.return_value = (new_user, True)

        resp = await google_oauth_callback(request=dummy_request, code="code2", state="st2", db=db_mock)
        assert resp.status_code == 302
        assert "destination=/onboarding" in resp.headers["location"]


def test_frontend_guards_scope_onboarding_to_account_creation():
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    protected = (repo_root / "frontend" / "src" / "components" / "auth" / "ProtectedRoute.tsx").read_text(encoding="utf-8")
    app_ctx = (repo_root / "frontend" / "src" / "context" / "AppContext.tsx").read_text(encoding="utf-8")
    onboarding = (repo_root / "frontend" / "src" / "pages" / "Onboarding.tsx").read_text(encoding="utf-8")
    oauth_cb = (repo_root / "frontend" / "src" / "pages" / "OAuthCallback.tsx").read_text(encoding="utf-8")

    assert "tailorbird_onboarding_session" in protected
    assert "!onboardingActive && location.pathname === '/onboarding'" in protected
    assert "sessionStorage.setItem('tailorbird_onboarding_session', 'true')" in oauth_cb
    assert "auth.register(" not in app_ctx
    assert "<InitialProfile" in onboarding
    assert "sessionStorage.removeItem('tailorbird_onboarding_session')" in app_ctx
    assert "sessionStorage.removeItem('tailorbird_onboarding_session')" in onboarding
    assert "navigate('/daily-fit', { replace: true })" in onboarding
    assert "res.is_new_user" in oauth_cb
