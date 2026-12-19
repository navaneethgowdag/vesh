from typing import Optional, List
from uuid import UUID
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.models.user import User
from app.models.user_preference import UserPreference
from app.models.learned_preference import LearnedPreference
from app.repositories.user_repository import UserRepository
from app.services.cache_service import cache_service, TTL_USER_PROFILE


class UserService:
    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)

    def get_by_id(self, user_id: UUID) -> User:
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return user

    def _attach_signed_avatar(self, result: dict, user: Optional[User] = None) -> dict:
        """Dynamically attach a short-lived signed avatar URL without caching it in Redis/DB."""
        avatar_media_id = result.get("avatar_media_id")
        if user and getattr(user, "avatar_media_id", None):
            avatar_media_id = user.avatar_media_id
            result["avatar_media_id"] = avatar_media_id
        if avatar_media_id:
            try:
                from app.services.media_service import MediaService
                signed = MediaService(self.db).authorize_and_sign_get(avatar_media_id, viewer_id=result.get("id"))
                result["avatar_signed_url"] = signed["signed_url"]
                result["avatar_signed_expires_at"] = signed["expires_at"]
            except Exception:
                pass
        return result

    def get_by_username(self, username: str, viewer_id: Optional[UUID] = None) -> dict:
        # If unauthenticated viewer, check cache for public profile
        cache_key = cache_service.build_key("users:profile", username) if viewer_id is None else None
        if cache_key:
            cached = cache_service.get(cache_key)
            if cached is not None:
                return self._attach_signed_avatar(dict(cached))

        user = self.user_repo.get_by_username(username)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        from sqlalchemy import func
        from app.models.clothing import Clothing

        wardrobe_count = (
            self.db.query(func.count(Clothing.id))
            .filter(Clothing.user_id == user.id)
            .scalar()
            or 0
        )

        pref = user.preference
        pref_data = None
        if pref:
            pref_data = {
                "styles": pref.styles,
                "favorite_colors": pref.favorite_colors,
                "disliked_colors": pref.disliked_colors,
                "avoided_colors": pref.avoided_colors,
                "disliked_styles": pref.disliked_styles,
                "personalization_enabled": pref.personalization_enabled,
                "diversity_preference": pref.diversity_preference,
                "avoid_recently_worn_days": pref.avoid_recently_worn_days,
                "comfort_priority": pref.comfort_priority,
                "preferred_categories": pref.preferred_categories or [],
                "preferred_fits": pref.fits,
                "preferred_brands": [],
                "favorite_occasions": pref.favorite_occasions,
                "preferred_seasons": pref.preferred_seasons or [],
                "fashion_goals": [],
                "climate_preference": "Moderate",
                "gender": pref.gender,
                "avatar_style": pref.avatar_style,
                "styling_preference": pref.styling_preference,
                "budget_preference": pref.budget_preference,
                "country": pref.country,
                "preferred_language": pref.preferred_language,
                "onboarding_completed": pref.onboarding_completed,
            }

        is_owner = bool(viewer_id and viewer_id == user.id)
        result = {
            "id": user.id,
            "username": user.username,
            "email": user.email if is_owner else None,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "display_name": user.display_name,
            "avatar_url": user.avatar_url,
            "profile_image_url": user.profile_image_url,
            "avatar_media_id": getattr(user, "avatar_media_id", None),
            "location": user.location,
            "gender": user.gender,
            "avatar_style": user.avatar_style,
            "onboarding_completed": user.onboarding_completed,
            "weather_mode": (pref.recommendation_settings or {}).get("weather_mode") or "automatic" if is_owner and pref else "automatic",
            "weather_city": (pref.recommendation_settings or {}).get("weather_city") or "" if is_owner and pref else "",
            "setup_stage": (pref.preferred_fits.get("setup_stage")
                            if is_owner and pref and isinstance(pref.preferred_fits, dict)
                            and not pref.onboarding_completed else None),
            "has_password": (not str(user.password_hash or "").startswith("!oauth_google_")) if is_owner else None,
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "wardrobe_count": wardrobe_count,
            "preferences": pref_data,
            "created_at": user.created_at,
        }
        if cache_key:
            cache_service.set(cache_key, result, ttl_seconds=TTL_USER_PROFILE)
        return self._attach_signed_avatar(result, user=user)

    @staticmethod
    def _map_gender_to_defaults(gender_raw: str) -> dict:
        g_low = (gender_raw or "").lower().strip()
        if "female" in g_low or g_low == "woman":
            return {
                "avatar_style": "feminine",
                "styles": ["Minimal", "Smart Casual"],
                "preferred_categories": ["Tops & Shirts", "Dresses", "Bottoms & Jeans", "Footwear"],
            }
        if "male" in g_low or g_low == "man":
            return {
                "avatar_style": "masculine",
                "styles": ["Minimal", "Smart Casual"],
                "preferred_categories": ["Tops & Shirts", "Bottoms & Jeans", "Outerwear", "Footwear"],
            }
        if "non-binary" in g_low or "androgynous" in g_low:
            return {
                "avatar_style": "androgynous",
                "styles": ["Minimal", "Casual"],
                "preferred_categories": ["Tops & Shirts", "Bottoms & Jeans", "Outerwear", "Footwear"],
            }
        return {
            "avatar_style": "neutral",
            "styles": ["Minimal", "Casual"],
            "preferred_categories": ["Tops & Shirts", "Bottoms & Jeans", "Footwear"],
        }

    def update_profile(self, user: User, **kwargs) -> User:
        gender_val = kwargs.pop("gender", None)
        avatar_style_val = kwargs.pop("avatar_style", None)
        updated = self.user_repo.update(user, **kwargs) if kwargs else user
        if gender_val is not None or avatar_style_val is not None:
            pref = self.get_preferences(user.id)
            pref_updates = {}
            if gender_val is not None:
                clean_gender = str(gender_val).strip() or "prefer-not-to-say"
                defaults = self._map_gender_to_defaults(clean_gender)
                pref_updates["gender"] = clean_gender
                pref_updates["avatar_style"] = avatar_style_val or defaults["avatar_style"]
                if not getattr(pref, "styles", None):
                    pref_updates["styles"] = defaults["styles"]
                    pref_updates["preferred_styles"] = defaults["styles"]
                if not getattr(pref, "preferred_categories", None):
                    pref_updates["preferred_categories"] = defaults["preferred_categories"]
            elif avatar_style_val is not None:
                pref_updates["avatar_style"] = avatar_style_val
            if pref_updates:
                self.update_preferences(user.id, **pref_updates)
        cache_service.invalidate_user_profile(user.username)
        return updated

    def get_preferences(self, user_id: UUID) -> UserPreference:
        pref = self.user_repo.get_preferences(user_id)
        if not pref:
            pref = self.user_repo.update_preferences(user_id)
        return pref

    def update_preferences(self, user_id: UUID, **kwargs) -> UserPreference:
        return self.user_repo.update_preferences(user_id, **kwargs)

    def get_learned_preferences(self, user_id: UUID) -> LearnedPreference:
        return self.user_repo.get_or_create_learned_preferences(user_id)

    def reset_learned_preferences(self, user_id: UUID) -> LearnedPreference:
        return self.user_repo.reset_learned_preferences(user_id)
