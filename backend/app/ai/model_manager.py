import logging
from typing import Any, Dict

from app.ai.recommendation_model import recommendation_model
from app.services.extratrees_ranker_service import extratrees_ranker_service

logger = logging.getLogger("tailorbird.model_manager")


class ModelManager:
    """
    Coordinates unified ML model initialization and diagnostics at application startup.
    Uses `tailorbird_recommendation_system/models/recommendation_model.joblib` (ExtraTreesRegressor)
    as the single recommendation prediction model.
    """

    def __init__(self):
        self.recommendation_model = recommendation_model

    def get_model(self):
        """Return deterministic scoring wrapper / model diagnostics."""
        return self.recommendation_model

    def load_recommendation_model(self) -> Dict[str, bool]:
        """Load and validate the unified ExtraTrees recommendation ranker once at startup."""
        et_loaded = extratrees_ranker_service.load()
        if et_loaded:
            recommendation_model.model = extratrees_ranker_service.model
            recommendation_model.is_trained = True
            logger.info(
                f"[ModelManager] Unified ExtraTrees outfit ranker active: "
                f"{extratrees_ranker_service.model_version} "
                f"(source={extratrees_ranker_service.artifact_source})"
            )
        else:
            recommendation_model.model = None
            recommendation_model.is_trained = False
            logger.warning("[ModelManager] Unified outfit ranker unavailable; deterministic fallback active.")
        return {"extratrees": et_loaded}

    def get_status(self) -> Dict[str, Any]:
        et_health = extratrees_ranker_service.health()
        return {"outfit_ranker": et_health, "extratrees": et_health}

    def get_public_status(self) -> Dict[str, Any]:
        """Sanitized availability states for `/ready` (never exposes local filesystem paths)."""
        et_health = extratrees_ranker_service.health()
        outfit_available = bool(et_health["is_loaded"])
        return {
            "outfit_ranker": {
                "status": "available" if outfit_available else "unavailable",
                "source": et_health["source"] if outfit_available else None,
                "model_version": et_health["model_version"] if outfit_available else "unavailable",
                "feature_version": et_health["feature_version"] if outfit_available else None,
                "fallback": None if outfit_available else "rule_based",
            }
        }


model_manager = ModelManager()
