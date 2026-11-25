import logging
from typing import Any, Dict

from app.ai.recommendation_model import recommendation_model
from app.services.recommendation_ml_service import recommendation_ml_service

logger = logging.getLogger("tailorbird.model_manager")


class ModelManager:
    """
    Coordinates ML model initialization and diagnostics at application startup.
    Delegates recommendation ML loading to the 3-ranker RecommendationMLService
    (`recommendation_engine/models/`). Does NOT load obsolete legacy models.
    """

    def __init__(self):
        self.recommendation_model = recommendation_model
        self.ml_service = recommendation_ml_service

    def get_model(self):
        """Return deterministic scoring wrapper / model diagnostics."""
        return self.recommendation_model

    def load_recommendation_model(self) -> Dict[str, bool]:
        """Load and validate all three recommendation rankers in memory."""
        statuses = self.ml_service.load_all_models()
        outfit_slot = self.ml_service.rankers.get("outfit")
        if outfit_slot and outfit_slot.is_loaded:
            recommendation_model.model = outfit_slot.pipeline
            recommendation_model.is_trained = True
            logger.info(
                f"[ModelManager] Outfit ranker active: {outfit_slot.model_name} "
                f"v{outfit_slot.model_version} ({outfit_slot.model_path})"
            )
        else:
            recommendation_model.model = None
            recommendation_model.is_trained = False
            logger.warning("[ModelManager] Outfit ranker unavailable; deterministic fallback active.")
        return statuses

    def get_status(self) -> Dict[str, Any]:
        return self.ml_service.get_all_models_status()


model_manager = ModelManager()
