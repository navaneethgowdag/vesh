import logging
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, Tuple
from urllib.parse import urlencode, quote, urlsplit
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from jose import jwt, JWTError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.user_identity_service import UserIdentityService

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
GOOGLE_SCOPES = "openid email profile"

# In-memory single-use ticket store for secure frontend token handoff (60-second TTL)
_TICKET_STORE: Dict[str, Dict[str, Any]] = {}


def _cleanup_expired_tickets() -> None:
    now = time.time()
    expired = [k for k, v in _TICKET_STORE.items() if v.get("exp", 0) < now]
    for k in expired:
        _TICKET_STORE.pop(k, None)


def store_exchange_ticket(
    user_id: str,
    username: str,
    destination: str = "/home",
    is_new_user: bool = False,
) -> str:
    """Create a single-use exchange ticket valid for 60 seconds (Redis + in-memory fallback)."""
    _cleanup_expired_tickets()
    ticket = secrets.token_urlsafe(32)
    payload = {
        "user_id": user_id,
        "username": username,
        "destination": destination,
        "is_new_user": bool(is_new_user),
        "exp": time.time() + 60,
    }
    _TICKET_STORE[ticket] = payload
    try:
        from app.services.cache_service import cache_service
        cache_service.set(f"oauth_ticket:{ticket}", payload, ttl_seconds=60)
    except Exception:
        pass
    return ticket


def consume_exchange_ticket(ticket: str) -> Optional[Dict[str, Any]]:
    """Retrieve and immediately invalidate a single-use exchange ticket."""
    _cleanup_expired_tickets()
    data = _TICKET_STORE.pop(ticket, None)
    if data is None:
        try:
            from app.services.cache_service import cache_service
            key = f"oauth_ticket:{ticket}"
            data = cache_service.get(key)
            if data is not None:
                cache_service.delete(key)
        except Exception:
            data = None
    if not data:
        return None
    if data.get("exp", 0) < time.time():
        return None
    return data


class AccountCollisionException(Exception):
    """Raised when Google email matches an existing password account that is not yet linked."""
    def __init__(self, email: str, sub: str, name: Optional[str] = None):
        self.email = email
        self.sub = sub
        self.name = name
        super().__init__(f"An account with email '{email}' already exists. Please log in with password to link Google.")


PRODUCTION_BACKEND_CALLBACK = "https://api.tailorbird.tech/api/v1/auth/google/callback"
LOCAL_BACKEND_CALLBACK = "http://localhost:8000/api/v1/auth/google/callback"


def is_allowed_frontend_origin(origin: Optional[str]) -> bool:
    """Validate if an origin URL is a permitted frontend application host via exact parsed netloc/host check."""
    if not origin or not isinstance(origin, str):
        return False
    clean = origin.strip().rstrip("/").lower()
    try:
        parsed = urlsplit(clean)
        port = parsed.port  # Validates numeric port if present (rejects 'localhost:5173.attacker.com')
    except Exception:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    if parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        return False
    host = parsed.hostname.lower()
    expected_netloc = f"{host}:{port}" if port is not None else host
    if parsed.netloc.lower() != expected_netloc:
        return False

    if host in ("localhost", "127.0.0.1") and parsed.scheme == "http":
        return True

    allowed_hosts = {
        "tailorbird.tech",
        "www.tailorbird.tech",
        "vesh.onrender.com",
        "vesh-backend-5sx2.onrender.com",
    }
    configured_origins: set = set()
    extra_raw = [settings.FRONTEND_URL or "", os.getenv("ADDITIONAL_CORS_ORIGINS", "")]
    for entry in extra_raw:
        for item in entry.split(","):
            candidate = item.strip().rstrip("/").lower()
            if not candidate:
                continue
            c_parsed = urlsplit(candidate)
            if c_parsed.hostname:
                configured_origins.add((c_parsed.scheme, c_parsed.hostname.lower()))
                allowed_hosts.add(c_parsed.hostname.lower())

    if (parsed.scheme, host) in configured_origins:
        return True
    return parsed.scheme == "https" and host in allowed_hosts


def resolve_oauth_redirect_uri(
    frontend_url: Optional[str] = None,
    request: Optional[Any] = None,
) -> str:
    """
    Intelligently resolves the Google OAuth callback redirect URI based on:
    1. Render runtime environment (RENDER_EXTERNAL_URL or RENDER=true)
    2. Origin / Referer / explicit frontend_url (production domains -> production backend callback)
    3. Host / X-Forwarded-Host request headers
    4. Production application environment settings
    5. Fallback to settings.google_redirect_uri
    """
    # 1. Render runtime environment
    render_external = os.getenv("RENDER_EXTERNAL_URL")
    if render_external and render_external.strip():
        return f"{render_external.strip().rstrip('/')}/api/v1/auth/google/callback"
    if os.getenv("RENDER") == "true" or os.getenv("RENDER_SERVICE_ID"):
        return PRODUCTION_BACKEND_CALLBACK

    # 2. Origin/frontend domain detection
    if frontend_url:
        f_lower = frontend_url.lower()
        if any(prod in f_lower for prod in ("tailorbird.tech", "vesh.onrender.com")):
            return PRODUCTION_BACKEND_CALLBACK
        if "localhost" in f_lower or "127.0.0.1" in f_lower:
            return LOCAL_BACKEND_CALLBACK

    # 3. Request headers detection (Host, X-Forwarded-Host, Origin, Referer)
    if request:
        try:
            host = (
                request.headers.get("x-forwarded-host")
                or request.headers.get("host")
                or ""
            ).lower()
            if "onrender.com" in host or "tailorbird.tech" in host:
                return PRODUCTION_BACKEND_CALLBACK

            origin = (request.headers.get("origin") or request.headers.get("referer") or "").lower()
            if "tailorbird.tech" in origin or "vesh.onrender.com" in origin:
                return PRODUCTION_BACKEND_CALLBACK
            if "localhost" in origin or "127.0.0.1" in origin:
                return LOCAL_BACKEND_CALLBACK
        except Exception:
            pass

    # 4. Production application environment
    if settings.APP_ENV.lower() == "production":
        return PRODUCTION_BACKEND_CALLBACK

    # 5. Fallback to configured settings.google_redirect_uri
    return settings.google_redirect_uri


class GoogleOAuthService:
    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)
        self.identity_service = UserIdentityService(db)

    def resolve_redirect_uri(
        self,
        frontend_url: Optional[str] = None,
        request: Optional[Any] = None,
    ) -> str:
        return resolve_oauth_redirect_uri(frontend_url=frontend_url, request=request)

    def generate_state_token(
        self,
        destination: str = "/home",
        action: str = "login",
        user_id: Optional[UUID] = None,
        frontend_url: Optional[str] = None,
        redirect_uri: Optional[str] = None,
    ) -> str:
        """Generate signed state token with 10-minute validity and CSRF protection."""
        safe_dest = destination if destination.startswith("/") and not destination.startswith("//") else "/home"
        safe_frontend = frontend_url.rstrip("/") if is_allowed_frontend_origin(frontend_url) else None
        effective_redirect = redirect_uri or self.resolve_redirect_uri(frontend_url=frontend_url)
        state_payload = {
            "csrf": secrets.token_urlsafe(24),
            "dest": safe_dest,
            "action": action,
            "user_id": str(user_id) if user_id else None,
            "frontend_url": safe_frontend,
            "redirect_uri": effective_redirect,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        }
        return jwt.encode(state_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

    def generate_authorization_url(
        self,
        destination: str = "/home",
        action: str = "login",
        user_id: Optional[UUID] = None,
        frontend_url: Optional[str] = None,
        request: Optional[Any] = None,
    ) -> str:
        """
        Generate Google OAuth 2.0 authorization URL with secure signed state.
        Validates that Google client ID is configured.
        """
        if not settings.GOOGLE_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google OAuth is not configured. Please set GOOGLE_CLIENT_ID in the environment.",
            )

        resolved_redirect = self.resolve_redirect_uri(frontend_url=frontend_url, request=request)

        signed_state = self.generate_state_token(
            destination=destination,
            action=action,
            user_id=user_id,
            frontend_url=frontend_url,
            redirect_uri=resolved_redirect,
        )

        params = {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": resolved_redirect,
            "response_type": "code",
            "scope": GOOGLE_SCOPES,
            "state": signed_state,
            "access_type": "offline",
            "prompt": "select_account",
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    def verify_state(self, state: str) -> Dict[str, Any]:
        """Verify the integrity, signature, and expiration of the OAuth state parameter."""
        try:
            # 10s clock skew leeway for state token validation
            payload = jwt.decode(
                state,
                settings.JWT_SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM],
                options={"leeway": 10},
            )
            return payload
        except JWTError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired OAuth state parameter.",
            )

    async def exchange_code_for_tokens(
        self,
        code: str,
        redirect_uri: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Exchange authorization code with Google's token endpoint.
        Uses POST with client_secret kept strictly on the backend.
        """
        if not settings.GOOGLE_CLIENT_SECRET or not settings.GOOGLE_CLIENT_ID:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google OAuth client credentials are not configured.",
            )

        effective_redirect = redirect_uri or self.resolve_redirect_uri()

        data = {
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": effective_redirect,
            "grant_type": "authorization_code",
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                response = await client.post(GOOGLE_TOKEN_URL, data=data)
            except Exception as e:
                logger.error(f"[GoogleOAuth] Network error communicating with Google token endpoint: {e}")
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to connect to Google authentication service.",
                )

        if response.status_code != 200:
            logger.error(f"[GoogleOAuth] Token exchange failed ({response.status_code}): {response.text}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to exchange authorization code with Google. The code may be invalid or expired.",
            )

        return response.json()

    def verify_id_token(self, id_token_str: str) -> Dict[str, Any]:
        """
        Verify Google's ID token using Google's trusted authentication library.
        Validates signature, issuer, audience, expiry, and email verification.
        Includes a 10-second clock skew tolerance to prevent premature token rejections.
        """
        try:
            req = google_requests.Request()
            id_info = google_id_token.verify_oauth2_token(
                id_token_str,
                req,
                audience=settings.GOOGLE_CLIENT_ID,
                clock_skew_in_seconds=10,
            )
        except Exception as e:
            logger.warning(f"[GoogleOAuth] ID token verification failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Google ID token verification failed: {str(e)}",
            )

        # 1. Validate issuer
        iss = id_info.get("iss")
        if iss not in GOOGLE_ISSUERS:
            logger.warning(f"[GoogleOAuth] Invalid token issuer: {iss}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid Google token issuer: {iss}",
            )

        # 2. Validate email is present and verified
        email = id_info.get("email")
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Google account did not provide an email address.",
            )

        if not id_info.get("email_verified", False):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Google account email address is not verified.",
            )

        # 3. Validate subject identifier (sub)
        sub = id_info.get("sub")
        if not sub:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Google account did not provide a stable subject identifier (sub).",
            )

        return id_info

    def _generate_unique_username(self, email: str, name: Optional[str] = None) -> str:
        """Derive a unique, URL-safe username from email or display name."""
        base = ""
        if name:
            clean_name = "".join(c for c in name.lower() if c.isalnum() or c in ("_", "-")).strip()
            if len(clean_name) >= 3:
                base = clean_name[:20]

        if not base:
            email_prefix = email.split("@")[0].lower()
            clean_prefix = "".join(c for c in email_prefix if c.isalnum() or c in ("_", "-")).strip()
            base = clean_prefix[:20] if len(clean_prefix) >= 3 else f"user_{secrets.token_hex(4)}"

        # Check availability
        from app.services.auth_service import _is_reserved_admin_identity
        if _is_reserved_admin_identity(base, email):
            base = f"user_{secrets.token_hex(6)}"
        candidate = base
        counter = 1
        while self.user_repo.get_by_username(candidate) is not None:
            suffix = f"_{counter}"
            candidate = f"{base[:25 - len(suffix)]}{suffix}"
            counter += 1

        return candidate

    def authenticate_or_register_google_user(self, id_info: Dict[str, Any]) -> Tuple[User, bool]:
        """
        Authenticates an existing Google-linked user, or creates a new user.
        If an account with this email already exists but is not linked to this Google sub,
        raises AccountCollisionException to prevent unauthorized account takeover.
        """
        sub = str(id_info["sub"]).strip()
        email = str(id_info["email"]).strip().lower()
        name = id_info.get("name") or ""
        picture = id_info.get("picture")

        # 1. Check if this Google sub is already linked
        existing_user = self.identity_service.find_user_by_provider_sub("google", sub)
        if existing_user:
            if not existing_user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is deactivated.",
                )
            # Update avatar if missing and provided by Google
            if picture and not existing_user.avatar_url:
                try:
                    existing_user.avatar_url = picture
                    self.db.commit()
                except Exception:
                    self.db.rollback()
            return existing_user, False

        # 2. Check if a user with this email already exists (Collision check)
        user_by_email = self.user_repo.get_by_email(email)
        if user_by_email:
            # Email collision: An existing account with this email exists with password auth!
            # REQUIREMENT: "Do not automatically link accounts solely because their email addresses match.
            # Require authentication to the existing account before linking another identity."
            logger.warning(
                f"[GoogleOAuth] Account collision: Email '{email}' exists but is not linked to Google sub '{sub}'."
            )
            raise AccountCollisionException(email=email, sub=sub, name=name)

        # 3. Create a brand new user
        username = self._generate_unique_username(email, name)
        # Unusable secure placeholder password hash for OAuth-only users
        unusable_pw = f"!oauth_google_{secrets.token_urlsafe(32)}"

        try:
            new_user = self.user_repo.create(
                username=username,
                email=email,
                password=unusable_pw,
                display_name=name or username,
                avatar_url=picture,
                google_signup=True,
            )
            # Set explicit OAuth sentinel hash to identify OAuth-only accounts
            new_user.password_hash = unusable_pw
            self.db.commit()
            self.db.refresh(new_user)

            # Link Google identity
            self.identity_service.link_identity(
                user_id=new_user.id,
                provider="google",
                provider_user_id=sub,
                email=email,
                provider_subject=sub,
            )
            logger.info(f"[GoogleOAuth] Successfully registered new user '{username}' ({email}) via Google.")
            return new_user, True
        except Exception as e:
            self.db.rollback()
            logger.error(f"[GoogleOAuth] Failed to create new Google user: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not create user account from Google authentication.",
            )

    def link_google_account_to_user(
        self,
        user_id: UUID,
        id_info: Dict[str, Any],
    ) -> None:
        """Link Google OAuth identity to an already-authenticated user."""
        sub = str(id_info["sub"]).strip()
        email = str(id_info.get("email", "")).strip().lower()

        # Check if Google sub is already linked to another user
        existing_owner = self.identity_service.find_user_by_provider_sub("google", sub)
        if existing_owner:
            if existing_owner.id == user_id:
                return  # already linked to this user
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This Google account is already linked to another TailorBird profile.",
            )

        self.identity_service.link_identity(
            user_id=user_id,
            provider="google",
            provider_user_id=sub,
            email=email,
            provider_subject=sub,
        )
