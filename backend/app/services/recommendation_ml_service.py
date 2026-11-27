"""
Recommendation Machine Learning Service (3-Ranker Architecture).
Integrates the three trained HistGradientBoostingRegressor ranker bundles from
`recommendation_engine/models/`:
1. Outfit Ranker (`tailorbird_outfit_ranker.joblib`) — 43 features
2. Complement Ranker (`tailorbird_complement_ranker.joblib`) — 36 features
3. Product Ranker (`tailorbird_product_ranker.joblib`) — 35 features

Responsibilities:
- Cross-platform discovery of `recommendation_engine/models/` and `taxonomy/`.
- Independent loading, metadata validation, and in-process caching per ranker.
- Safe scikit-learn compatibility handling without silently substituting legacy models.
- Exact feature mapping from TailorBird DB models (UserPreference, Clothing, ProductResult)
  to each ranker's expected feature schema.
- Observability & diagnostics for health probes and Admin Dashboard.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import sys
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from app.core.config import settings
from app.models.clothing import Clothing
from app.services.color_coordination_service import ColorCoordinationService

logger = logging.getLogger("tailorbird.ml.recommendation")

RANKER_FILENAMES: Dict[str, Tuple[str, str]] = {
    "outfit": ("tailorbird_outfit_ranker.joblib", "tailorbird_outfit_ranker.json"),
    "complement": ("tailorbird_complement_ranker.joblib", "tailorbird_complement_ranker.json"),
    "product": ("tailorbird_product_ranker.joblib", "tailorbird_product_ranker.json"),
}

# Exact profile categorical features shared across all 3 new rankers (23 columns)
PROFILE_CATEGORICAL_FEATURES: List[str] = [
    "occupation",
    "student_campus_dress",
    "professional_industry",
    "professional_dress_code",
    "professional_work_mode",
    "freelancer_field",
    "freelancer_meeting_frequency",
    "general_routine_style",
    "weekly_routine_profile",
    "selected_styles",
    "disliked_styles",
    "preferred_colors",
    "disliked_colors",
    "selected_fits",
    "comfort_vs_appearance",
    "simple_vs_experimental",
    "selected_occasions",
    "budget_tier",
    "shopping_philosophy",
    "preferred_categories",
    "familiar_vs_new",
    "repeat_frequency",
    "variety_preference",
]

# Expected feature lists from the trained JSON metadata (used for validation & schema inspection)
OUTFIT_FEATURES: List[str] = PROFILE_CATEGORICAL_FEATURES + [
    "target_occasion",
    "top_article_type",
    "top_colour",
    "bottom_article_type",
    "bottom_colour",
    "footwear_article_type",
    "footwear_colour",
    "top_style_tag",
    "bottom_style_tag",
    "footwear_style_tag",
    "outfit_style",
    "outfit_fit",
    "target_formality",
    "outfit_formality",
    "color_harmony_score",
    "fit_match",
    "style_match_score",
    "color_preference_affinity",
    "occasion_score",
    "comfort_match",
]

COMPLEMENT_FEATURES: List[str] = PROFILE_CATEGORICAL_FEATURES + [
    "outfit_article_types",
    "outfit_style",
    "outfit_colours",
    "article_type",
    "recommendation_role",
    "target_occasion",
    "colour_compatibility",
    "style_compatibility",
    "occasion_compatibility",
    "formality_compatibility",
    "season_compatibility",
    "category_role_compatibility",
    "user_preference_affinity",
]

PRODUCT_FEATURES: List[str] = PROFILE_CATEGORICAL_FEATURES + [
    "article_type",
    "recommendation_role",
    "product_colour",
    "product_style_tag",
    "target_occasion",
    "product_price",
    "style_preference_match",
    "colour_preference_match",
    "category_preference_match",
    "budget_match",
    "novelty_match",
    "usage_match",
]

EXPECTED_RANKER_FEATURES: Dict[str, List[str]] = {
    "outfit": OUTFIT_FEATURES,
    "complement": COMPLEMENT_FEATURES,
    "product": PRODUCT_FEATURES,
}

# Mapping from TailorBird occasion display strings to training occasion tokens
OCCASION_VOCAB_MAP: Dict[str, str] = {
    "everyday": "everyday",
    "casual daily": "everyday",
    "casual": "everyday",
    "office": "work",
    "work": "work",
    "work & office": "work",
    "college": "everyday",
    "business meeting": "business_meeting",
    "interview": "business_meeting",
    "presentation": "conference",
    "conference": "conference",
    "casual outing": "weekend_outing",
    "weekend outing": "weekend_outing",
    "family gathering": "family_gathering",
    "festival & cultural": "cultural_event",
    "festival": "cultural_event",
    "cultural event": "cultural_event",
    "wedding": "wedding",
    "wedding reception": "wedding_reception",
    "party": "party",
    "party & night out": "party",
    "gala": "gala",
    "gala & black tie": "gala",
    "formal event": "gala",
    "gym & workout": "sports",
    "gym": "sports",
    "sports": "sports",
    "running": "running",
    "travel & airport": "travel",
    "travel": "travel",
    "date night": "date_night",
    "dinner": "date_night",
}


def _register_sklearn_pickle_compat() -> None:
    """
    HistGradientBoostingRegressor saved with scikit-learn 1.8.0 references Cython
    module `_loss` during unpickling on scikit-learn 1.9.x. Register `sklearn._loss._loss`
    as `_loss` in sys.modules if not already present so bundles unpickle cleanly.
    """
    if "_loss" not in sys.modules:
        try:
            import sklearn._loss._loss as _sk_loss  # type: ignore

            sys.modules.setdefault("_loss", _sk_loss)
        except Exception as exc:
            logger.debug(f"[RecommendationML] Optional sklearn _loss shim notice: {exc}")


@dataclass
class RankerSlot:
    """Encapsulates state, metadata, and metrics for one independent ranker."""

    kind: str
    model_path: Optional[str] = None
    metadata_path: Optional[str] = None
    pipeline: Any = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    features: List[str] = field(default_factory=list)
    categorical_features: List[str] = field(default_factory=list)
    numerical_features: List[str] = field(default_factory=list)
    is_loaded: bool = False
    model_version: str = "unavailable"
    model_name: str = ""
    algorithm: str = "HistGradientBoostingRegressor"
    last_error: Optional[str] = None
    inference_count: int = 0
    total_latency_ms: float = 0.0

    def to_status_dict(self) -> Dict[str, Any]:
        avg_latency = (
            round(self.total_latency_ms / max(1, self.inference_count), 3)
            if self.inference_count > 0
            else 0.0
        )
        return {
            "ranker_kind": self.kind,
            "model_name": self.model_name or f"TailorBird {self.kind.title()} Ranker",
            "algorithm": self.algorithm,
            "model_version": self.model_version if self.is_loaded else "unavailable",
            "status": "active" if self.is_loaded else "unavailable",
            "is_loaded": self.is_loaded,
            "model_path": self.model_path,
            "metadata_path": self.metadata_path,
            "feature_count": len(self.features),
            "features": self.features,
            "categorical_features": self.categorical_features,
            "numerical_features": self.numerical_features,
            "target": self.metadata.get("target", "synthetic_preference_score"),
            "sklearn_version": self.metadata.get("sklearn_version", "unknown"),
            "metrics": self.metadata.get("metrics", {}),
            "train_rows": self.metadata.get("train_rows", 0),
            "validation_rows": self.metadata.get("validation_rows", 0),
            "test_rows": self.metadata.get("test_rows", 0),
            "trained_at": self.metadata.get("trained_at"),
            "inference_count": self.inference_count,
            "avg_latency_ms": avg_latency,
            "last_error": self.last_error,
        }


class RecommendationMLService:
    """
    Unified manager for TailorBird's 3-ranker ML recommendation system:
    - outfit ranker (`tailorbird_outfit_ranker.joblib`)
    - complement ranker (`tailorbird_complement_ranker.joblib`)
    - product ranker (`tailorbird_product_ranker.joblib`)
    """

    def __init__(self, model_dir: Optional[str] = None, taxonomy_dir: Optional[str] = None):
        self.model_dir = self._discover_model_dir(model_dir)
        self.taxonomy_dir = self._discover_taxonomy_dir(taxonomy_dir)
        self.rankers: Dict[str, RankerSlot] = {
            kind: RankerSlot(kind=kind) for kind in RANKER_FILENAMES
        }
        self.article_taxonomy: Dict[str, Dict[str, Any]] = {}
        self.compatibility_rules: Dict[str, Any] = {}

        self._load_taxonomy()
        self.load_all_models()

    @staticmethod
    def _discover_model_dir(explicit: Optional[str] = None) -> str:
        if explicit:
            return str(Path(explicit).resolve())
        env_dir = getattr(settings, "RECOMMENDATION_MODEL_DIR", None) or os.getenv("RECOMMENDATION_MODEL_DIR")
        base_file = Path(__file__).resolve()
        candidates: List[Path] = []
        if env_dir:
            candidates.append(Path(env_dir))

        # Check local workspace & Render relative roots (Linux + Windows compatible)
        for parent_idx in (1, 2, 3, 4):
            if parent_idx < len(base_file.parents):
                candidates.append(base_file.parents[parent_idx] / "recommendation_engine" / "models")

        candidates.extend([
            Path.cwd() / "recommendation_engine" / "models",
            Path.cwd().parent / "recommendation_engine" / "models",
            Path("/opt/render/project/src/recommendation_engine/models"),
            Path("/var/data/recommendation_engine/models"),
            Path.cwd() / "recommendation_models",
        ])

        for cand in candidates:
            if cand.is_dir():
                return str(cand.resolve())

        return str((Path.cwd() / "recommendation_engine" / "models").resolve())

    def _discover_taxonomy_dir(self, explicit: Optional[str] = None) -> str:
        if explicit and Path(explicit).is_dir():
            return str(Path(explicit).resolve())
        model_parent = Path(self.model_dir).parent
        tax_cand = model_parent / "taxonomy"
        if tax_cand.is_dir():
            return str(tax_cand.resolve())

        base_file = Path(__file__).resolve()
        for parent_idx in (1, 2, 3, 4):
            if parent_idx < len(base_file.parents):
                p = base_file.parents[parent_idx] / "recommendation_engine" / "taxonomy"
                if p.is_dir():
                    return str(p.resolve())
        return str(tax_cand)

    def _load_taxonomy(self) -> None:
        csv_path = Path(self.taxonomy_dir) / "article_type_mapping.csv"
        if csv_path.exists():
            try:
                with open(csv_path, "r", encoding="utf-8") as f:
                    for row in csv.DictReader(f):
                        atype = row.get("article_type", "").strip()
                        if atype:
                            self.article_taxonomy[atype.lower()] = {
                                "article_type": atype,
                                "master_category": row.get("master_category", ""),
                                "sub_category": row.get("sub_category", ""),
                                "recommendation_role": row.get("recommendation_role", "accessory_complement"),
                                "outfit_component_eligible": row.get("outfit_component_eligible", "").lower() == "true",
                                "complement_candidate_eligible": row.get("complement_candidate_eligible", "").lower() == "true",
                                "standalone_discovery_eligible": row.get("standalone_discovery_eligible", "").lower() == "true",
                            }
                logger.info(f"[RecommendationML] Loaded {len(self.article_taxonomy)} taxonomy entries from {csv_path}")
            except Exception as exc:
                logger.warning(f"[RecommendationML] Could not read taxonomy CSV {csv_path}: {exc}")

        rules_path = Path(self.taxonomy_dir) / "compatibility_rules.json"
        if rules_path.exists():
            try:
                with open(rules_path, "r", encoding="utf-8") as f:
                    self.compatibility_rules = json.load(f)
            except Exception as exc:
                logger.warning(f"[RecommendationML] Could not read compatibility rules {rules_path}: {exc}")

    def load_ranker(self, kind: str, force: bool = False) -> bool:
        """Independently load and validate one ranker ('outfit', 'complement', or 'product')."""
        if kind not in RANKER_FILENAMES:
            raise ValueError(f"Unsupported ranker kind: {kind}")

        slot = self.rankers[kind]
        if not force and slot.is_loaded and slot.pipeline is not None:
            return True
        joblib_name, json_name = RANKER_FILENAMES[kind]
        model_path = Path(self.model_dir) / joblib_name
        meta_path = Path(self.model_dir) / json_name

        slot.model_path = str(model_path)
        slot.metadata_path = str(meta_path) if meta_path.exists() else None
        slot.is_loaded = False
        slot.pipeline = None

        if not model_path.exists():
            slot.last_error = f"Model file not found at {model_path}"
            logger.warning(f"[RecommendationML:{kind}] {slot.last_error}")
            return False

        # Load external JSON metadata if present for cross-validation
        json_meta: Dict[str, Any] = {}
        if meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    json_meta = json.load(f)
            except Exception as exc:
                logger.warning(f"[RecommendationML:{kind}] Metadata JSON warning at {meta_path}: {exc}")

        try:
            _register_sklearn_pickle_compat()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                bundle = joblib.load(model_path)

            if not isinstance(bundle, dict) or "model" not in bundle:
                slot.last_error = f"Invalid model bundle format in {model_path} (missing 'model' key)"
                logger.error(f"[RecommendationML:{kind}] {slot.last_error}")
                return False

            bundle_kind = bundle.get("ranker_kind")
            if bundle_kind != kind:
                slot.last_error = f"Ranker mismatch: expected '{kind}', found '{bundle_kind}'"
                logger.error(f"[RecommendationML:{kind}] {slot.last_error}")
                return False

            features = list(bundle.get("features") or json_meta.get("features") or [])
            if not features:
                slot.last_error = f"Bundle missing feature schema in {model_path}"
                logger.error(f"[RecommendationML:{kind}] {slot.last_error}")
                return False

            # Validate against JSON metadata features if present
            if json_meta.get("features") and list(json_meta["features"]) != features:
                slot.last_error = "Bundle features differ from metadata JSON features"
                logger.error(f"[RecommendationML:{kind}] {slot.last_error}")
                return False

            slot.pipeline = bundle["model"]
            slot.metadata = {k: v for k, v in bundle.items() if k != "model"}
            if not slot.metadata and json_meta:
                slot.metadata = json_meta
            slot.features = features
            slot.categorical_features = list(bundle.get("categorical_features") or [])
            slot.numerical_features = list(bundle.get("numerical_features") or [])
            slot.model_version = str(bundle.get("model_version") or json_meta.get("model_version") or "1.0.0")
            slot.model_name = str(bundle.get("model_name") or f"TailorBird {kind.title()} Ranker")
            slot.algorithm = "HistGradientBoostingRegressor"
            slot.is_loaded = True
            slot.last_error = None

            logger.info(
                f"[RecommendationML:{kind}] Loaded {slot.model_name} v{slot.model_version} "
                f"({len(slot.features)} features) from {model_path}"
            )
            return True

        except Exception as exc:
            slot.is_loaded = False
            slot.pipeline = None
            slot.last_error = str(exc)
            logger.error(f"[RecommendationML:{kind}] Failed to load {model_path}: {exc}", exc_info=True)
            return False

    def load_all_models(self, force: bool = False) -> Dict[str, bool]:
        """Load all three ranker models independently. Never loads legacy models."""
        results = {}
        for kind in RANKER_FILENAMES:
            results[kind] = self.load_ranker(kind, force=force)
        return results

    # Backward-compatible property accessors (for Outfit Ranker)
    @property
    def is_loaded(self) -> bool:
        return self.rankers["outfit"].is_loaded

    @property
    def active_version(self) -> str:
        slot = self.rankers["outfit"]
        return slot.model_version if slot.is_loaded else "deterministic_fallback"

    @property
    def pipeline(self) -> Any:
        return self.rankers["outfit"].pipeline

    @property
    def last_load_error(self) -> Optional[str]:
        return self.rankers["outfit"].last_error

    def get_all_models_status(self) -> Dict[str, Any]:
        """Health & diagnostic summary across all three rankers."""
        return {
            "model_dir": self.model_dir,
            "taxonomy_loaded": bool(self.article_taxonomy),
            "taxonomy_count": len(self.article_taxonomy),
            "outfit_ranker": self.rankers["outfit"].to_status_dict(),
            "complement_ranker": self.rankers["complement"].to_status_dict(),
            "product_ranker": self.rankers["product"].to_status_dict(),
        }

    def get_info(self) -> Dict[str, Any]:
        """Compatibility diagnostic method for Admin Console & health endpoints."""
        outfit_status = self.rankers["outfit"].to_status_dict()
        return {
            **outfit_status,
            "active_version": outfit_status["model_version"],
            "data_type": "synthetic",
            "rankers": {
                k: v.to_status_dict() for k, v in self.rankers.items()
            },
        }

    # ------------------------------------------------------------------
    # Mapping Helpers: TailorBird Entities -> Model Feature Vocabulary
    # ------------------------------------------------------------------
    @staticmethod
    def _pipe_join(vals: Any, default: str = "__MISSING__") -> str:
        if isinstance(vals, list):
            clean = [str(v).strip() for v in vals if v is not None and str(v).strip()]
            return "|".join(clean[:5]) if clean else default
        if isinstance(vals, str) and vals.strip():
            return vals.strip()
        return default

    @staticmethod
    def normalize_occasion(occasion: Optional[str]) -> str:
        if not occasion:
            return "everyday"
        key = str(occasion).strip().lower()
        if key in OCCASION_VOCAB_MAP:
            return OCCASION_VOCAB_MAP[key]
        for k, v in OCCASION_VOCAB_MAP.items():
            if k in key:
                return v
        return key.replace(" ", "_")

    def map_item_to_article_type(self, item: Any) -> Tuple[str, str]:
        """
        Maps a TailorBird Clothing or Product dict/model into `(article_type, recommendation_role)`
        matching `recommendation_engine/taxonomy/article_type_mapping.csv`.
        """
        if isinstance(item, dict):
            cat = str(item.get("category") or "").lower().strip()
            sub = str(item.get("subcategory") or "").lower().strip()
            name = str(item.get("name") or item.get("title") or "").lower().strip()
        else:
            cat = str(getattr(item, "category", "") or "").lower().strip()
            sub = str(getattr(item, "subcategory", "") or "").lower().strip()
            name = str(getattr(item, "name", "") or "").lower().strip()

        combined = f"{name} {sub} {cat}".strip()

        # Direct exact match against CSV taxonomy
        for token in (sub, cat, name):
            if token and token in self.article_taxonomy:
                entry = self.article_taxonomy[token]
                return entry["article_type"], entry["recommendation_role"]

        # Specific keyword mappings aligned with the 142-class taxonomy
        if "umbrella" in combined:
            return "Umbrellas", "accessory_complement"
        if "perfume" in combined or "cologne" in combined or "fragrance" in combined or "body mist" in combined:
            return "Perfume and Body Mist", "personal_care"
        if "deodorant" in combined:
            return "Deodorant", "personal_care"
        if "sunscreen" in combined:
            return "Sunscreen", "personal_care"
        if "watch" in combined:
            return "Watches", "accessory_complement"
        if "belt" in combined:
            return "Belts", "accessory_complement"
        if "sunglass" in combined or "eyewear" in combined:
            return "Sunglasses", "accessory_complement"
        if "backpack" in combined:
            return "Backpacks", "accessory_complement"
        if "handbag" in combined or "tote" in combined or "purse" in combined:
            return "Handbags", "accessory_complement"
        if "clutch" in combined:
            return "Clutches", "accessory_complement"
        if "wallet" in combined:
            return "Wallets", "accessory_complement"
        if "scarf" in combined or "scarves" in combined:
            return "Scarves", "accessory_complement"
        if "stole" in combined:
            return "Stoles", "accessory_complement"
        if "tie" in combined.split():
            return "Ties", "accessory_complement"
        if "cufflink" in combined:
            return "Cufflinks", "accessory_complement"
        if "cap" in combined.split() or "baseball cap" in combined:
            return "Caps", "accessory_complement"
        if "hat" in combined.split():
            return "Hat", "accessory_complement"
        if "glove" in combined:
            return "Gloves", "accessory_complement"
        if "earring" in combined:
            return "Earrings", "accessory_complement"
        if "necklace" in combined or "chain" in combined:
            return "Necklace and Chains", "accessory_complement"
        if "bracelet" in combined:
            return "Bracelet", "accessory_complement"
        if "jewellery" in combined or "jewelry" in combined:
            return "Jewellery Set", "accessory_complement"

        # Footwear
        if any(k in combined for k in ["oxford", "derby", "formal shoe", "brogue", "loafer", "dress shoe"]):
            return "Formal Shoes", "footwear"
        if any(k in combined for k in ["running shoe", "trainer", "sports shoe", "athletic shoe"]):
            return "Sports Shoes", "footwear"
        if any(k in combined for k in ["heel", "pump", "stiletto"]):
            return "Heels", "footwear"
        if any(k in combined for k in ["boot", "bootie"]):
            return "Booties", "footwear"
        if any(k in combined for k in ["sandal", "mojari", "jutti", "kolhapuri"]):
            return "Sandals", "footwear"
        if any(k in combined for k in ["flat", "ballet"]):
            return "Flats", "footwear"
        if any(k in combined for k in ["flip flop", "slipper"]):
            return "Flip Flops", "footwear"
        if any(k in combined for k in ["sneaker", "shoe", "footwear"]):
            return "Casual Shoes", "footwear"

        # Apparel - Ethnic
        if "saree" in combined or "sari" in combined:
            return "Sarees", "clothing"
        if "lehenga" in combined:
            return "Lehenga Choli", "clothing"
        if "kurti" in combined:
            return "Kurtis", "clothing"
        if "kurta" in combined:
            return "Kurtas", "clothing"
        if "salwar" in combined or "churidar" in combined:
            return "Salwar", "clothing"
        if "patiala" in combined:
            return "Patiala", "clothing"
        if "dupatta" in combined:
            return "Dupatta", "clothing"

        # Apparel - Outerwear & Tops
        if "blazer" in combined:
            return "Blazers", "clothing"
        if "rain jacket" in combined or "raincoat" in combined:
            return "Rain Jacket", "clothing"
        if any(k in combined for k in ["jacket", "coat", "trench", "bomber", "parka", "overshirt", "outerwear"]):
            return "Jackets", "clothing"
        if any(k in combined for k in ["sweater", "knit", "cardigan", "pullover"]):
            return "Sweaters", "clothing"
        if "sweatshirt" in combined or "hoodie" in combined:
            return "Sweatshirts", "clothing"
        if any(k in combined for k in ["t-shirt", "t_shirt", "tshirt", "tee", "polo"]):
            return "Tshirts", "clothing"
        if "shirt" in combined or "oxford" in combined:
            return "Shirts", "clothing"
        if "dress" in combined and "dress shirt" not in combined:
            return "Dresses", "clothing"

        # Apparel - Bottoms
        if any(k in combined for k in ["jean", "denim"]):
            return "Jeans", "clothing"
        if any(k in combined for k in ["track pant", "jogger", "sweatpant"]):
            return "Track Pants", "clothing"
        if "legging" in combined:
            return "Leggings", "clothing"
        if "short" in combined:
            return "Shorts", "clothing"
        if "skirt" in combined:
            return "Skirts", "clothing"
        if any(k in combined for k in ["trouser", "chino", "pant", "slack", "bottom"]):
            return "Trousers", "clothing"

        if "top" in combined or "blouse" in combined:
            return "Tops", "clothing"
        if "accessor" in combined or "bag" in combined:
            return "Handbags", "accessory_complement"

        return "Tops", "clothing"

    def extract_user_profile_features(self, user: Any, user_pref: Any) -> Dict[str, str]:
        """Extract the 23 profile categorical features matching training schema."""
        fits_dict = {}
        if user_pref and isinstance(getattr(user_pref, "preferred_fits", None), dict):
            fits_dict = user_pref.preferred_fits
        shopping_dict = {}
        if user_pref and isinstance(getattr(user_pref, "shopping_preferences", None), dict):
            shopping_dict = user_pref.shopping_preferences

        lifestyle = fits_dict.get("lifestyle_occupation", {}) if isinstance(fits_dict.get("lifestyle_occupation"), dict) else {}
        occupation = fits_dict.get("occupation") or lifestyle.get("category") or "Working Professional"
        student_details = fits_dict.get("studentDetails", {}) if isinstance(fits_dict.get("studentDetails"), dict) else {}
        work_details = fits_dict.get("workDetails", {}) if isinstance(fits_dict.get("workDetails"), dict) else {}
        freelance_details = fits_dict.get("freelancerDetails", {}) if isinstance(fits_dict.get("freelancerDetails"), dict) else {}

        pref_styles = getattr(user_pref, "preferred_styles", None) or ["Casual", "Smart casual"]
        disliked_styles = fits_dict.get("disliked_styles") or fits_dict.get("dislikedStyles") or []
        pref_colors = getattr(user_pref, "preferred_colors", None) or ["Black", "White", "Navy Blue"]
        disliked_colors = fits_dict.get("avoided_colors") or fits_dict.get("disliked_colors") or []
        sel_fits = fits_dict.get("fits") or fits_dict.get("selectedFits") or ["Regular"]
        sel_occs = getattr(user_pref, "occasions", None) or ["everyday", "work"]

        return {
            "occupation": str(occupation),
            "student_campus_dress": str(student_details.get("campusDress") or "__MISSING__"),
            "professional_industry": str(work_details.get("industry") or lifestyle.get("industry") or "__MISSING__"),
            "professional_dress_code": str(work_details.get("dressCode") or lifestyle.get("dress_code") or "Smart casual"),
            "professional_work_mode": str(work_details.get("workMode") or fits_dict.get("work_mode") or "Hybrid"),
            "freelancer_field": str(freelance_details.get("field") or "__MISSING__"),
            "freelancer_meeting_frequency": str(freelance_details.get("meetingFrequency") or "__MISSING__"),
            "general_routine_style": str(fits_dict.get("generalRoutineStyle") or lifestyle.get("workplace_type") or "Smart casual"),
            "weekly_routine_profile": str(fits_dict.get("weeklyRoutineProfile") or "balanced"),
            "selected_styles": self._pipe_join(pref_styles),
            "disliked_styles": self._pipe_join(disliked_styles),
            "preferred_colors": self._pipe_join(pref_colors),
            "disliked_colors": self._pipe_join(disliked_colors),
            "selected_fits": self._pipe_join(sel_fits),
            "comfort_vs_appearance": str(fits_dict.get("comfortVsAppearance") or "balanced"),
            "simple_vs_experimental": str(fits_dict.get("simpleVsExperimental") or "classic"),
            "selected_occasions": self._pipe_join([self.normalize_occasion(o) for o in sel_occs]),
            "budget_tier": str(fits_dict.get("budget_preference") or shopping_dict.get("budget_tier") or "mid_range"),
            "shopping_philosophy": str(shopping_dict.get("shopping_frequency") or fits_dict.get("shoppingPhilosophy") or "quality_over_quantity"),
            "preferred_categories": self._pipe_join(shopping_dict.get("preferred_categories") or ["Apparel", "Footwear"]),
            "familiar_vs_new": str(fits_dict.get("familiarVsNew") or "balanced"),
            "repeat_frequency": str(fits_dict.get("repeatFrequency") or "normal"),
            "variety_preference": str(fits_dict.get("varietyPreference") or "moderate"),
        }

    # ------------------------------------------------------------------
    # 1. Outfit Ranker (`tailorbird_outfit_ranker.joblib`, 43 features)
    # ------------------------------------------------------------------
    def construct_outfit_features(
        self,
        items: List[Clothing],
        user: Any,
        user_pref: Any,
        target_occasion: str,
        occasion_prof: Dict[str, Any],
        color_analysis: Dict[str, Any],
        score_occasion: float,
    ) -> Dict[str, Any]:
        """Build the exact 43 features required by `tailorbird_outfit_ranker.joblib`."""
        profile = self.extract_user_profile_features(user, user_pref)

        top_item = None
        bottom_item = None
        footwear_item = None

        for it in items:
            atype, role = self.map_item_to_article_type(it)
            if role == "footwear" and footwear_item is None:
                footwear_item = it
            elif atype in ("Jeans", "Trousers", "Shorts", "Skirts", "Track Pants", "Leggings", "Capris", "Salwar", "Patiala") and bottom_item is None:
                bottom_item = it
            elif role == "clothing" and top_item is None:
                top_item = it

        if not top_item and items:
            top_item = items[0]
        if not bottom_item:
            bottom_item = items[1] if len(items) > 1 else top_item
        if not footwear_item:
            footwear_item = items[2] if len(items) > 2 else None

        top_type = self.map_item_to_article_type(top_item)[0] if top_item else "__MISSING__"
        top_colour = str(getattr(top_item, "color", None) or "White") if top_item else "__MISSING__"
        top_style = str(getattr(top_item, "style", None) or getattr(top_item, "occasion", None) or "Casual") if top_item else "__MISSING__"

        bot_type = self.map_item_to_article_type(bottom_item)[0] if bottom_item else "__MISSING__"
        bot_colour = str(getattr(bottom_item, "color", None) or "Navy Blue") if bottom_item else "__MISSING__"
        bot_style = str(getattr(bottom_item, "style", None) or getattr(bottom_item, "occasion", None) or "Casual") if bottom_item else "__MISSING__"

        shoe_type = self.map_item_to_article_type(footwear_item)[0] if footwear_item else "__MISSING__"
        shoe_colour = str(getattr(footwear_item, "color", None) or "Black") if footwear_item else "__MISSING__"
        shoe_style = str(getattr(footwear_item, "style", None) or getattr(footwear_item, "occasion", None) or "Casual") if footwear_item else "__MISSING__"

        from app.services.recommendation_service import get_garment_formality

        formalities = [get_garment_formality(i) for i in items]
        outfit_formality = sum(formalities) / len(formalities) if formalities else 0.50
        target_formality = float(occasion_prof.get("target_formality", 0.50))

        pref_styles = [s.lower() for s in (getattr(user_pref, "preferred_styles", None) or [])]
        pref_colors = [c.lower() for c in (getattr(user_pref, "preferred_colors", None) or [])]

        style_match = 0.85 if any(s in top_style.lower() for s in pref_styles) else 0.65
        color_affinity = 0.85 if any((getattr(i, "color", "") or "").lower() in pref_colors for i in items) else 0.65

        row = {
            **profile,
            "target_occasion": self.normalize_occasion(target_occasion),
            "top_article_type": str(top_type),
            "top_colour": str(top_colour),
            "bottom_article_type": str(bot_type),
            "bottom_colour": str(bot_colour),
            "footwear_article_type": str(shoe_type),
            "footwear_colour": str(shoe_colour),
            "top_style_tag": str(top_style),
            "bottom_style_tag": str(bot_style),
            "footwear_style_tag": str(shoe_style),
            "outfit_style": str(top_style),
            "outfit_fit": str(getattr(top_item, "fit", None) or "Regular") if top_item else "Regular",
            "target_formality": float(target_formality),
            "outfit_formality": float(outfit_formality),
            "color_harmony_score": float(color_analysis.get("score", 0.85)),
            "fit_match": 0.82,
            "style_match_score": float(style_match),
            "color_preference_affinity": float(color_affinity),
            "occasion_score": float(score_occasion),
            "comfort_match": 0.80,
        }
        return row

    def _prepare_dataframe(self, rows: List[Dict[str, Any]], slot: RankerSlot) -> pd.DataFrame:
        df = pd.DataFrame(rows)
        for col in slot.categorical_features:
            if col not in df.columns:
                df[col] = "__MISSING__"
            df[col] = df[col].fillna("__MISSING__").astype(str)
        for col in slot.numerical_features:
            if col not in df.columns:
                df[col] = 0.5
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.5)
        return df[slot.features]

    def predict_outfit_score(self, features_dict: Dict[str, Any]) -> Optional[float]:
        scores = self.predict_outfit_scores([features_dict])
        return scores[0] if scores else None

    def predict_outfit_scores(self, feature_rows: List[Dict[str, Any]]) -> Optional[List[float]]:
        slot = self.rankers["outfit"]
        if not slot.is_loaded or slot.pipeline is None or not feature_rows:
            return None
        t0 = time.time()
        try:
            df = self._prepare_dataframe(feature_rows, slot)
            preds = np.clip(slot.pipeline.predict(df), 0.0, 1.0)
            latency = (time.time() - t0) * 1000.0
            slot.inference_count += len(feature_rows)
            slot.total_latency_ms += latency
            return [round(float(p), 4) for p in preds]
        except Exception as exc:
            logger.warning(f"[RecommendationML:outfit] Inference failed: {exc}")
            return None

    # ------------------------------------------------------------------
    # 2. Complement Ranker (`tailorbird_complement_ranker.joblib`, 36 features)
    # ------------------------------------------------------------------
    def construct_complement_features(
        self,
        outfit_items: List[Clothing],
        candidate_article_type: str,
        candidate_role: str,
        candidate_colour: str,
        candidate_style: str,
        user: Any,
        user_pref: Any,
        target_occasion: str,
        colour_compat: float = 0.80,
        style_compat: float = 0.78,
        occasion_compat: float = 0.80,
        formality_compat: float = 0.82,
        season_compat: float = 0.80,
        user_affinity: float = 0.75,
    ) -> Dict[str, Any]:
        """Build the exact 36 features required by `tailorbird_complement_ranker.joblib`."""
        profile = self.extract_user_profile_features(user, user_pref)
        outfit_types = [self.map_item_to_article_type(it)[0] for it in outfit_items[:3]]
        outfit_colours = [str(getattr(it, "color", None) or "Neutral") for it in outfit_items[:3]]
        outfit_style = str(getattr(outfit_items[0], "style", None) or getattr(outfit_items[0], "occasion", None) or "Casual") if outfit_items else "Casual"

        return {
            **profile,
            "outfit_article_types": "|".join(outfit_types) if outfit_types else "__MISSING__",
            "outfit_style": outfit_style,
            "outfit_colours": "|".join(outfit_colours) if outfit_colours else "__MISSING__",
            "article_type": str(candidate_article_type),
            "recommendation_role": str(candidate_role),
            "target_occasion": self.normalize_occasion(target_occasion),
            "colour_compatibility": float(colour_compat),
            "style_compatibility": float(style_compat),
            "occasion_compatibility": float(occasion_compat),
            "formality_compatibility": float(formality_compat),
            "season_compatibility": float(season_compat),
            "category_role_compatibility": 1.0,
            "user_preference_affinity": float(user_affinity),
        }

    def predict_complement_scores(self, feature_rows: List[Dict[str, Any]]) -> Optional[List[float]]:
        slot = self.rankers["complement"]
        if not slot.is_loaded or slot.pipeline is None or not feature_rows:
            return None
        t0 = time.time()
        try:
            df = self._prepare_dataframe(feature_rows, slot)
            preds = np.clip(slot.pipeline.predict(df), 0.0, 1.0)
            latency = (time.time() - t0) * 1000.0
            slot.inference_count += len(feature_rows)
            slot.total_latency_ms += latency
            return [round(float(p), 4) for p in preds]
        except Exception as exc:
            logger.warning(f"[RecommendationML:complement] Inference failed: {exc}")
            return None

    # ------------------------------------------------------------------
    # 3. Product Ranker (`tailorbird_product_ranker.joblib`, 35 features)
    # ------------------------------------------------------------------
    def construct_product_features(
        self,
        product: Any,
        user: Any,
        user_pref: Any,
        target_occasion: str = "everyday",
        style_match: float = 0.72,
        colour_match: float = 0.72,
        category_match: float = 0.75,
        budget_match: float = 0.75,
        novelty_match: float = 0.65,
        usage_match: float = 0.70,
    ) -> Dict[str, Any]:
        """Build the exact 35 features required by `tailorbird_product_ranker.joblib`."""
        profile = self.extract_user_profile_features(user, user_pref)
        atype, role = self.map_item_to_article_type(product)
        p_colour = (product.get("color") if isinstance(product, dict) else getattr(product, "color", None)) or "Black"
        p_style = (product.get("style") if isinstance(product, dict) else getattr(product, "style", None)) or "Casual"
        p_price = float((product.get("price") if isinstance(product, dict) else getattr(product, "price", None)) or 1999.0)

        return {
            **profile,
            "article_type": str(atype),
            "recommendation_role": str(role),
            "product_colour": str(p_colour),
            "product_style_tag": str(p_style),
            "target_occasion": self.normalize_occasion(target_occasion),
            "product_price": p_price,
            "style_preference_match": float(style_match),
            "colour_preference_match": float(colour_match),
            "category_preference_match": float(category_match),
            "budget_match": float(budget_match),
            "novelty_match": float(novelty_match),
            "usage_match": float(usage_match),
        }

    def predict_product_scores(self, feature_rows: List[Dict[str, Any]]) -> Optional[List[float]]:
        slot = self.rankers["product"]
        if not slot.is_loaded or slot.pipeline is None or not feature_rows:
            return None
        t0 = time.time()
        try:
            df = self._prepare_dataframe(feature_rows, slot)
            preds = np.clip(slot.pipeline.predict(df), 0.0, 1.0)
            latency = (time.time() - t0) * 1000.0
            slot.inference_count += len(feature_rows)
            slot.total_latency_ms += latency
            return [round(float(p), 4) for p in preds]
        except Exception as exc:
            logger.warning(f"[RecommendationML:product] Inference failed: {exc}")
            return None


# Global singleton cached in process
recommendation_ml_service = RecommendationMLService()
