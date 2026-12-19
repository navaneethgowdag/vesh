from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator


class UserPreferenceBase(BaseModel):
    styles: List[str] = Field(default_factory=list)
    preferred_styles: List[str] = Field(default_factory=list)
    favorite_colors: List[str] = Field(default_factory=list)
    preferred_colors: List[str] = Field(default_factory=list)
    disliked_colors: List[str] = Field(default_factory=list)
    avoided_colors: List[str] = Field(default_factory=list)
    disliked_styles: List[str] = Field(default_factory=list)
    personalization_enabled: bool = True
    diversity_preference: str = "balanced"
    avoid_recently_worn_days: int = 7
    comfort_priority: float = 0.5
    preferred_categories: List[str] = Field(default_factory=list)
    preferred_fits: List[str] = Field(default_factory=list)
    preferred_patterns: List[str] = Field(default_factory=list)
    preferred_materials: List[str] = Field(default_factory=list)
    preferred_brands: List[str] = Field(default_factory=list)
    favorite_occasions: List[str] = Field(default_factory=list)
    preferred_occasions: List[str] = Field(default_factory=list)
    preferred_seasons: List[str] = Field(default_factory=list)
    fashion_goals: List[str] = Field(default_factory=list)
    climate_preference: Optional[str] = "Moderate"


class UserPreferenceResponse(BaseModel):
    id: UUID
    user_id: UUID
    preferred_styles: List[str] = Field(default_factory=list)
    preferred_colors: List[str] = Field(default_factory=list)
    preferred_categories: List[str] = Field(default_factory=list)
    preferred_fits: List[str] = Field(default_factory=list)
    preferred_patterns: List[str] = Field(default_factory=list)
    preferred_materials: List[str] = Field(default_factory=list)
    preferred_occasions: List[str] = Field(default_factory=list)
    preferred_seasons: List[str] = Field(default_factory=list)
    styles: List[str] = Field(default_factory=list)
    favorite_colors: List[str] = Field(default_factory=list)
    disliked_colors: List[str] = Field(default_factory=list)
    avoided_colors: List[str] = Field(default_factory=list)
    disliked_styles: List[str] = Field(default_factory=list)
    personalization_enabled: bool = True
    diversity_preference: str = "balanced"
    avoid_recently_worn_days: int = 7
    comfort_priority: float = 0.5
    favorite_occasions: List[str] = Field(default_factory=list)
    gender: Optional[str] = None
    avatar_style: Optional[str] = None
    styling_preference: Optional[str] = None
    budget_preference: Optional[str] = None
    country: Optional[str] = None
    preferred_language: Optional[str] = None
    onboarding_completed: bool = False
    created_at: datetime
    updated_at: datetime

    @field_validator("preferred_fits", mode="before")
    @classmethod
    def parse_preferred_fits(cls, v):
        if isinstance(v, dict):
            return v.get("fits", [])
        if isinstance(v, list):
            return v
        return []

    model_config = {"from_attributes": True}


class LearnedPreferenceResponse(BaseModel):
    id: UUID
    user_id: UUID
    style_scores: Dict[str, float] = Field(default_factory=dict)
    color_scores: Dict[str, float] = Field(default_factory=dict)
    category_scores: Dict[str, float] = Field(default_factory=dict)
    fit_scores: Dict[str, float] = Field(default_factory=dict)
    pattern_scores: Dict[str, float] = Field(default_factory=dict)
    material_scores: Dict[str, float] = Field(default_factory=dict)
    occasion_scores: Dict[str, float] = Field(default_factory=dict)
    season_scores: Dict[str, float] = Field(default_factory=dict)
    weather_scores: Dict[str, float] = Field(default_factory=dict)
    confidence_score: float = 0.1
    interaction_count: int = 0
    confidence: float = 0.1
    total_interactions: int = 0
    evidence_summary: Optional[Dict[str, Any]] = None
    top_styles: Optional[List[Dict[str, Any]]] = None
    top_colors: Optional[List[Dict[str, Any]]] = None
    created_at: datetime
    updated_at: datetime

    def model_post_init(self, __context: Any) -> None:
        if self.confidence is None or (self.confidence == 0.1 and self.confidence_score != 0.1):
            self.confidence = self.confidence_score
        if self.total_interactions is None or (self.total_interactions == 0 and self.interaction_count != 0):
            self.total_interactions = self.interaction_count

    model_config = {"from_attributes": True}


class PersonalizationResetResponse(BaseModel):
    user_id: UUID
    success: bool = True
    message: str = "Learned personalization preferences have been reset to baseline."
    confidence_score: float = 0.05
    interaction_count: int = 0


class UserBase(BaseModel):
    username: str
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    profile_image_url: Optional[str] = None
    avatar_media_id: Optional[UUID] = None
    avatar_signed_url: Optional[str] = None
    avatar_signed_expires_at: Optional[datetime] = None
    location: Optional[str] = None


class UserUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    profile_image_url: Optional[str] = None
    avatar_media_id: Optional[UUID] = None
    avatar_signed_url: Optional[str] = None
    avatar_signed_expires_at: Optional[datetime] = None
    location: Optional[str] = None
    gender: Optional[str] = None
    age_range: Optional[str] = None


class UserResponse(UserBase):
    id: UUID
    is_active: bool
    is_verified: bool
    wardrobe_count: int = 0
    preferences: Optional[UserPreferenceBase] = None
    gender: Optional[str] = None
    avatar_style: Optional[str] = None
    onboarding_completed: Optional[bool] = False
    has_password: Optional[bool] = None
    weather_mode: str = "automatic"
    weather_city: str = ""
    setup_stage: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class InitialProfile(BaseModel):
    full_name: str = Field(min_length=1, max_length=100)
    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-z0-9_]+$")
    gender: str = Field(pattern=r"^(male|female|non-binary|prefer-not-to-say)$")

    @field_validator("full_name", "username", mode="before")
    @classmethod
    def clean_identity(cls, value, info):
        if not isinstance(value, str):
            raise ValueError("Enter text")
        return value.strip().lower() if info.field_name == "username" else " ".join(value.split())


class OnboardingRequest(BaseModel):
    display_name: Optional[str] = None
    gender: Optional[str] = None
    gender_preference: Optional[str] = None
    avatar_style: Optional[str] = None
    preferred_styles: List[str] = Field(default_factory=list)
    disliked_styles: List[str] = Field(default_factory=list)
    favorite_colors: List[str] = Field(default_factory=list)
    preferred_colors: List[str] = Field(default_factory=list)
    disliked_colors: List[str] = Field(default_factory=list)
    avoided_colors: List[str] = Field(default_factory=list)
    preferred_categories: List[str] = Field(default_factory=list)
    preferred_occasions: List[str] = Field(default_factory=list)
    preferred_fits: List[str] = Field(default_factory=list)
    preferred_fit: Optional[str] = None
    wardrobe_staples: List[str] = Field(default_factory=list)
    lifestyle_occasions: List[str] = Field(default_factory=list)
    budget_preference: Optional[str] = None
    styling_preference: Optional[str] = None
    country: Optional[str] = None
    preferred_language: Optional[str] = None
    date_of_birth: Optional[str] = None

    # Extended personalized styling profile & weekly routine fields
    lifestyle_occupation: Optional[Dict[str, Any]] = None
    occupation_details: Optional[Dict[str, Any]] = None
    weekly_routine: Optional[List[Dict[str, Any]]] = None
    shopping_preferences: Optional[Dict[str, Any]] = None
    recommendation_settings: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Dedicated Personalized Styling Profile Schemas
# ---------------------------------------------------------------------------

class LifestyleOccupationData(BaseModel):
    occupation: str = "prefer_not_to_say"
    details: Dict[str, Any] = Field(default_factory=dict)


class DailyRoutineItem(BaseModel):
    day: str
    activity: str = "Work"
    time_range: Optional[str] = "09:00 - 17:00"
    dress_code: str = "Smart Casual"


class WeeklyRoutineData(BaseModel):
    routine: List[DailyRoutineItem] = Field(default_factory=list)


class FashionPreferencesData(BaseModel):
    styles: List[str] = Field(default_factory=list)
    disliked_styles: List[str] = Field(default_factory=list)
    preferred_colors: List[str] = Field(default_factory=list)
    disliked_colors: List[str] = Field(default_factory=list)
    fits: List[str] = Field(default_factory=list)
    comfort_vs_appearance: str = "balanced"
    simple_vs_experimental: str = "balanced"


class OccasionPreferencesData(BaseModel):
    regular_occasions: List[str] = Field(default_factory=list)
    occasion_notes: Dict[str, str] = Field(default_factory=dict)


class ShoppingPreferencesData(BaseModel):
    budget_tier: str = "mid_range"
    budget_per_item: Optional[str] = None
    shopping_philosophy: str = "balanced"
    preferred_categories: List[str] = Field(default_factory=list)
    preferred_platforms: List[str] = Field(default_factory=list)


class RecommendationSettingsData(BaseModel):
    weather_mode: str = Field(default="automatic", pattern="^(automatic|gps|city|off)$")
    weather_city: str = Field(default="", max_length=120)
    comfort_priority: float = 0.5
    familiar_vs_new: str = "balanced"
    repeat_frequency: str = "moderate"
    variety_preference: str = "balanced"


class StylingProfileResponse(BaseModel):
    user_id: UUID
    display_name: Optional[str] = None
    lifestyle_occupation: LifestyleOccupationData = Field(default_factory=LifestyleOccupationData)
    weekly_routine: List[DailyRoutineItem] = Field(default_factory=list)
    fashion_preferences: FashionPreferencesData = Field(default_factory=FashionPreferencesData)
    occasion_preferences: OccasionPreferencesData = Field(default_factory=OccasionPreferencesData)
    shopping_preferences: ShoppingPreferencesData = Field(default_factory=ShoppingPreferencesData)
    recommendation_settings: RecommendationSettingsData = Field(default_factory=RecommendationSettingsData)
    onboarding_completed: bool = False


class StylingProfileUpdate(BaseModel):
    display_name: Optional[str] = None
    lifestyle_occupation: Optional[LifestyleOccupationData] = None
    weekly_routine: Optional[List[DailyRoutineItem]] = None
    fashion_preferences: Optional[FashionPreferencesData] = None
    occasion_preferences: Optional[OccasionPreferencesData] = None
    shopping_preferences: Optional[ShoppingPreferencesData] = None
    recommendation_settings: Optional[RecommendationSettingsData] = None
    onboarding_completed: Optional[bool] = None
