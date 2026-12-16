from app.core.database import Base
from app.models.user import User
from app.models.user_preference import UserPreference
from app.models.learned_preference import LearnedPreference
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.clothing_image import ClothingImage
from app.models.clothing_prediction import ClothingPrediction
from app.models.clothing_correction import ClothingCorrection
from app.models.outfit import Outfit, outfit_clothing
from app.models.recommendation import Recommendation
from app.models.recommendation_feedback import RecommendationFeedback
from app.models.wear_history import WearHistory
from app.models.calendar_event import CalendarEvent
from app.models.background_job import BackgroundJob
from app.models.upload_batch import UploadBatch
from app.models.user_identity import UserIdentity
from app.models.google_calendar_connection import GoogleCalendarConnection
from app.models.weekly_plan import WeeklyPlan, WeeklyPlanDay
from app.models.daily_suggestion import DailyClothSuggestion
from app.models.model_version import ModelVersion
from app.models.fashion_knowledge import FashionKnowledgeDocument, FashionKnowledgeChunk
from app.models.media_asset import MediaAsset

__all__ = [
    "Base",
    "User",
    "UserIdentity",
    "GoogleCalendarConnection",
    "WeeklyPlan",
    "WeeklyPlanDay",
    "DailyClothSuggestion",
    "UploadBatch",
    "UserPreference",
    "LearnedPreference",
    "Clothing",
    "ClothingAnalysis",
    "ClothingImage",
    "ClothingPrediction",
    "ClothingCorrection",
    "Outfit",
    "outfit_clothing",
    "Recommendation",
    "RecommendationFeedback",
    "WearHistory",
    "CalendarEvent",
    "BackgroundJob",
    "ModelVersion",
    "FashionKnowledgeDocument",
    "FashionKnowledgeChunk",
    "MediaAsset",
]
