"""
ExtraTrees Candidate Outfit Ranker Service.

Integrates `tailorbird_recommendation_system/models/recommendation_model.joblib`
into TailorBird's FastAPI backend:
- Singleton loaded once at application startup (no per-request reloading, no retraining).
- Reuses exact `prepare_features` column schema and ordering from training.
- Maps real PostgreSQL `Clothing` items + `UserPreference` + weather/occasion context
  into the model's expected schema without fabricating fake items.
- Graceful fallback when model artifacts are missing or incompatible.
- Logs inference duration and model/feature versions without sensitive user data.
"""

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from app.core.clothing_taxonomy import (
    CANONICAL_USAGES,
    clean_raw_label,
    normalize_color,
    normalize_pattern,
    normalize_seasons,
    normalize_usages,
)
from app.core.config import settings
from app.models.clothing import Clothing
from app.services.rotation_policy_service import classify_rotation_role

logger = logging.getLogger("tailorbird.extratrees_ranker")

FEATURE_SCHEMA_VERSION = "1.0"

# Exact feature columns from tailorbird_recommendation_system/src/features.py
CATEGORICAL_COLUMNS: List[str] = [
    "top_article_type", "top_season", "top_usage", "top_color", "top_pattern",
    "bottom_article_type", "bottom_season", "bottom_usage", "bottom_color", "bottom_pattern",
    "footwear_article_type", "footwear_season", "footwear_usage", "footwear_color", "footwear_pattern",
    "outerwear_article_type", "outerwear_season", "outerwear_usage", "outerwear_color", "outerwear_pattern",
    "occasion", "season", "weather", "preferred_style", "comfort_preference",
]
NUMERIC_COLUMNS: List[str] = ["has_outerwear"]
USAGE_LABELS: List[str] = ["Casual", "Ethnic", "Formal", "Party", "Sports", "Smart Casual"]

# Expected schema.json article_type mappings
_ROLE_ARTICLE_MAP: Dict[str, str] = {
    "shirt": "Shirt",
    "shirts": "Shirt",
    "formal shirt": "Shirt",
    "casual shirt": "Shirt",
    "t-shirt": "T-Shirt",
    "t-shirts": "T-Shirt",
    "tshirt": "T-Shirt",
    "tshirts": "T-Shirt",
    "tee": "T-Shirt",
    "polo": "Polo",
    "polos": "Polo",
    "blouse": "Blouse",
    "blouses": "Blouse",
    "top": "Blouse",
    "tops": "Blouse",
    "kurta": "Kurta",
    "kurtas": "Kurta",
    "kurti": "Kurta",
    "kurtis": "Kurta",
    "sweater": "Sweater",
    "sweaters": "Sweater",
    "hoodie": "Hoodie",
    "hoodies": "Hoodie",
    "sweatshirt": "Hoodie",
    "trousers": "Trousers",
    "trouser": "Trousers",
    "pants": "Trousers",
    "jeans": "Jeans",
    "chinos": "Chinos",
    "skirt": "Skirt",
    "skirts": "Skirt",
    "shorts": "Shorts",
    "churidar": "Ethnic Bottom",
    "salwar": "Ethnic Bottom",
    "ethnic bottom": "Ethnic Bottom",
    "ethnic bottoms": "Ethnic Bottom",
    "sneakers": "Sneakers",
    "casual shoes": "Sneakers",
    "loafers": "Loafers",
    "formal shoes": "Formal Shoes",
    "sandals": "Sandals",
    "flip flops": "Sandals",
    "heels": "Sandals",
    "flats": "Loafers",
    "boots": "Boots",
    "sports shoes": "Sports Shoes",
    "jacket": "Jacket",
    "jackets": "Jacket",
    "blazer": "Blazer",
    "blazers": "Blazer",
    "cardigan": "Cardigan",
    "cardigans": "Cardigan",
    "coat": "Coat",
    "coats": "Coat",
}

_STYLE_MAP: Dict[str, str] = {
    "minimal": "Minimal",
    "minimalist": "Minimal",
    "classic": "Classic",
    "smart casual": "Classic",
    "streetwear": "Streetwear",
    "traditional": "Traditional",
    "ethnic": "Traditional",
    "sporty": "Sporty",
    "athletic": "Sporty",
    "experimental": "Experimental",
    "boho": "Experimental",
}


def prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Exact replica of `tailorbird_recommendation_system/src/features.py:prepare_features`.
    Preserves column names, ordering, types, and binary usage expansion.
    """
    X = df[CATEGORICAL_COLUMNS + NUMERIC_COLUMNS].copy()
    for role in ("top", "bottom", "footwear", "outerwear"):
        col = f"{role}_usage"
        vals = X[col].fillna("")
        for usage in USAGE_LABELS:
            X[f"{role}_usage_{usage}"] = vals.apply(lambda x: int(usage in str(x).split("|")))
        X = X.drop(columns=[col])
    return X


def _map_article_type(item: Clothing) -> str:
    """Maps a Clothing item's article_type, subcategory, or category to a canonical ExtraTrees article_type."""
    for raw in (getattr(item, "article_type", None), item.subcategory, item.category):
        cleaned = clean_raw_label(raw)
        if not cleaned:
            continue
        mapped = _ROLE_ARTICLE_MAP.get(cleaned.lower())
        if mapped:
            return mapped
    return "Unknown"


class ExtraTreesRankerService:
    """Managed singleton service for ExtraTrees outfit candidate ranking."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.model: Any = None
        self.is_loaded: bool = False
        self.load_error: Optional[str] = None
        self.model_version: str = "extratrees-1.0"
        self.feature_version: str = FEATURE_SCHEMA_VERSION
        self.synthetic_training_data: bool = True
        self.model_path: Optional[str] = None
        self.artifact_source: Optional[str] = None
        self.load_duration_ms: float = 0.0
        self.inference_count: int = 0
        self.total_latency_ms: float = 0.0

    @staticmethod
    def _resolve_relative_to_roots(raw_path: str, backend_dir: Path, repo_root: Path) -> Path:
        p = Path(raw_path)
        if p.is_absolute():
            return p
        # Resolve relative paths against backend_dir first, then repo_root (never cwd)
        cand_backend = (backend_dir / p).resolve()
        if cand_backend.exists():
            return cand_backend
        return (repo_root / p).resolve()

    def _resolve_paths(self) -> Tuple[Optional[Path], Optional[Path]]:
        model_candidates: List[Path] = []
        meta_candidates: List[Path] = []

        here = Path(__file__).resolve()
        backend_dir = here.parents[2]
        repo_root = here.parents[3]

        for env_val in (
            getattr(settings, "EXTRATREES_MODEL_PATH", None) or os.getenv("EXTRATREES_MODEL_PATH"),
        ):
            if env_val:
                resolved = self._resolve_relative_to_roots(str(env_val), backend_dir, repo_root)
                model_candidates.append(resolved)
                meta_candidates.append(resolved.parent / "model_metadata.json")

        if getattr(settings, "EXTRATREES_METADATA_PATH", None):
            meta_candidates.append(
                self._resolve_relative_to_roots(str(settings.EXTRATREES_METADATA_PATH), backend_dir, repo_root)
            )

        for base in (repo_root / "tailorbird_recommendation_system" / "models", backend_dir / "artifacts"):
            model_candidates.append(base / "recommendation_model.joblib")
            meta_candidates.append(base / "model_metadata.json")
        model_candidates.append(backend_dir / "artifacts" / "extratrees_recommendation_model.joblib")

        model_p = next((p for p in model_candidates if p.exists()), None)
        meta_p = next((p for p in meta_candidates if p.exists()), None)
        return model_p, meta_p

    def health(self) -> Dict[str, Any]:
        """Non-sensitive readiness/health payload (never exposes local filesystem paths)."""
        avg_ms = (
            round(self.total_latency_ms / max(1, self.inference_count), 3)
            if self.inference_count > 0
            else 0.0
        )
        return {
            "status": "available" if self.is_loaded else "unavailable",
            "is_loaded": self.is_loaded,
            "source": self.artifact_source if self.is_loaded else None,
            "model_version": self.model_version if self.is_loaded else "unavailable",
            "feature_version": self.feature_version,
            "synthetic_training_data": self.synthetic_training_data,
            "load_duration_ms": self.load_duration_ms,
            "inference_count": self.inference_count,
            "avg_latency_ms": avg_ms,
            "fallback": None if self.is_loaded else "rule_based",
        }

    def load(self) -> bool:
        with self._lock:
            if self.is_loaded and self.model is not None:
                return True
            rec_ml_logger = logging.getLogger("tailorbird.ml.recommendation")
            rec_ml_logger.info("[RecommendationML] Loading unified recommendation model...")
            model_p, meta_p = self._resolve_paths()
            if not model_p:
                self.is_loaded = False
                self.load_error = "ExtraTrees model artifact not found"
                rec_ml_logger.warning("[RecommendationML] Model artifact not found; deterministic fallback active.")
                return False

            try:
                t0 = time.perf_counter()
                model_type_name = "ExtraTreesRegressor"
                if meta_p:
                    meta = json.loads(meta_p.read_text(encoding="utf-8"))
                    model_type_name = str(meta.get("model_type") or "ExtraTreesRegressor")
                    self.feature_version = str(meta.get("feature_version") or FEATURE_SCHEMA_VERSION)
                    self.synthetic_training_data = bool(meta.get("synthetic_training_data", True))
                    self.model_version = f"extratrees-v{self.feature_version}"

                loaded = joblib.load(model_p)
                if not hasattr(loaded, "predict"):
                    raise TypeError("Loaded ExtraTrees artifact does not expose predict()")
                # Bound CPU concurrency: avoid spawning joblib/loky worker pools per inference call
                if hasattr(loaded, "named_steps") and "ranker" in loaded.named_steps:
                    if hasattr(loaded.named_steps["ranker"], "n_jobs"):
                        loaded.named_steps["ranker"].n_jobs = 1

                # Validate feature schema compatibility on a 1-row smoke DataFrame
                smoke_row = {col: "Unknown" for col in CATEGORICAL_COLUMNS}
                smoke_row["outerwear_article_type"] = "None"
                smoke_row["outerwear_color"] = "None"
                smoke_row["has_outerwear"] = 0
                smoke_df = prepare_features(pd.DataFrame([smoke_row]))
                if hasattr(loaded, "feature_names_in_"):
                    expected = list(loaded.feature_names_in_)
                    if list(smoke_df.columns) != expected:
                        raise ValueError("Feature schema mismatch against trained ExtraTrees pipeline")
                _ = loaded.predict(smoke_df)

                self.model = loaded
                self.model_path = str(model_p)
                self.artifact_source = model_p.name
                self.is_loaded = True
                self.load_error = None
                self.load_duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                try:
                    rel_artifact = str(model_p.relative_to(Path(__file__).resolve().parents[3])).replace("\\", "/")
                except ValueError:
                    rel_artifact = model_p.name
                rec_ml_logger.info(f"[RecommendationML] Model: {model_type_name}")
                rec_ml_logger.info(f"[RecommendationML] Artifact: {rel_artifact}")
                rec_ml_logger.info(f"[RecommendationML] Feature version: {self.feature_version}")
                rec_ml_logger.info("[RecommendationML] Model loaded successfully.")
                rec_ml_logger.info("[RecommendationML] Unified outfit recommendation engine ready.")
                logger.info(
                    f"[ExtraTreesRanker] Loaded source={self.artifact_source} "
                    f"model_version={self.model_version} feature_version={self.feature_version} "
                    f"path={self.model_path} load_ms={self.load_duration_ms}"
                )
                return True
            except Exception as exc:
                self.model = None
                self.is_loaded = False
                self.load_error = str(exc)
                logger.warning(f"[ExtraTreesRanker] Failed to load model; fallback active: {exc}")
                return False

    _map_article_type = staticmethod(_map_article_type)

    @staticmethod
    def _map_season(item: Clothing) -> str:
        seasons = getattr(item, "seasons", None)
        if isinstance(seasons, list) and seasons:
            norm = normalize_seasons(seasons, allow_all_seasons=True)
            if norm:
                return norm[0]
        norm_single = normalize_seasons(getattr(item, "season", None), allow_all_seasons=True)
        return norm_single[0] if norm_single else "Unknown"

    @staticmethod
    def _map_usages(item: Clothing) -> str:
        usages = getattr(item, "usages", None)
        if isinstance(usages, list) and usages:
            norm = normalize_usages(usages)
            if norm:
                return "|".join(norm)
        suitable = getattr(item, "suitable_occasions", None)
        if isinstance(suitable, list) and suitable:
            norm = normalize_usages(suitable)
            if norm:
                return "|".join(norm)
        occ = clean_raw_label(getattr(item, "occasion", None))
        norm_occ = normalize_usages(occ) if occ else []
        return "|".join(norm_occ) if norm_occ else ""

    @staticmethod
    def _map_weather_label(weather: Optional[Dict[str, Any]], weather_available: bool) -> str:
        if not weather_available or not weather:
            return "Mild"
        wp = weather.get("weather_profile")
        if isinstance(wp, dict) and wp.get("model_weather_label") in ("Hot", "Mild", "Cold", "Rainy"):
            return str(wp["model_weather_label"])
        rain = float(weather.get("rain_probability") or 0.0)
        cond = str(weather.get("condition") or "").lower()
        if rain >= 50.0 or any(k in cond for k in ("rain", "drizzle", "storm")):
            return "Rainy"
        temp = float(weather.get("temp") or 22.0)
        if temp >= 27.0:
            return "Hot"
        if temp <= 16.0:
            return "Cold"
        return "Mild"

    @staticmethod
    def _map_occasion_label(occasion: Optional[str]) -> str:
        cleaned = clean_raw_label(occasion)
        if not cleaned:
            return "Casual"
        low = cleaned.lower()
        if "smart" in low:
            return "Smart Casual"
        if "formal" in low or "business" in low or "office" in low or "interview" in low:
            return "Formal"
        if "ethnic" in low or "wedding" in low or "festival" in low:
            return "Ethnic"
        if "party" in low or "date" in low:
            return "Party"
        if "sport" in low or "gym" in low or "athletic" in low:
            return "Sports"
        if cleaned in CANONICAL_USAGES:
            return cleaned
        return "Casual"

    def _build_candidate_row(
        self,
        items: List[Clothing],
        *,
        occasion: Optional[str],
        season: Optional[str],
        weather: Optional[Dict[str, Any]],
        weather_available: bool,
        preferred_style: Optional[str],
        comfort_preference: str,
    ) -> Dict[str, Any]:
        top_item: Optional[Clothing] = None
        bottom_item: Optional[Clothing] = None
        footwear_item: Optional[Clothing] = None
        outerwear_item: Optional[Clothing] = None

        for item in items:
            role = classify_rotation_role(item)
            if role in ("primary_top", "one_piece") and top_item is None:
                top_item = item
            elif role == "primary_bottom" and bottom_item is None:
                bottom_item = item
            elif role == "footwear" and footwear_item is None:
                footwear_item = item
            elif role == "outerwear" and outerwear_item is None:
                outerwear_item = item

        row: Dict[str, Any] = {}
        for role_name, role_item in (("top", top_item), ("bottom", bottom_item), ("footwear", footwear_item)):
            if role_item is None:
                row[f"{role_name}_article_type"] = "Unknown"
                row[f"{role_name}_season"] = "Unknown"
                row[f"{role_name}_color"] = "Unknown"
                row[f"{role_name}_pattern"] = "Unknown"
                row[f"{role_name}_usage"] = ""
            else:
                row[f"{role_name}_article_type"] = self._map_article_type(role_item)
                row[f"{role_name}_season"] = self._map_season(role_item)
                row[f"{role_name}_color"] = normalize_color(getattr(role_item, "color", None)) or "Unknown"
                row[f"{role_name}_pattern"] = normalize_pattern(getattr(role_item, "pattern", None)) or "Unknown"
                row[f"{role_name}_usage"] = self._map_usages(role_item)

        if outerwear_item is None:
            row["outerwear_article_type"] = "None"
            row["outerwear_season"] = "Unknown"
            row["outerwear_color"] = "None"
            row["outerwear_pattern"] = "Unknown"
            row["outerwear_usage"] = ""
            row["has_outerwear"] = 0
        else:
            row["outerwear_article_type"] = self._map_article_type(outerwear_item)
            row["outerwear_season"] = self._map_season(outerwear_item)
            row["outerwear_color"] = normalize_color(getattr(outerwear_item, "color", None)) or "Unknown"
            row["outerwear_pattern"] = normalize_pattern(getattr(outerwear_item, "pattern", None)) or "Unknown"
            row["outerwear_usage"] = self._map_usages(outerwear_item)
            row["has_outerwear"] = 1

        ctx_seasons = normalize_seasons(season, allow_all_seasons=True)
        row["occasion"] = self._map_occasion_label(occasion)
        row["season"] = ctx_seasons[0] if ctx_seasons else "All Seasons"
        row["weather"] = self._map_weather_label(weather, weather_available)
        row["preferred_style"] = _STYLE_MAP.get(str(preferred_style or "").lower().strip(), "Classic")
        row["comfort_preference"] = comfort_preference if comfort_preference in ("Comfort", "Balanced", "Style") else "Balanced"
        return row

    @staticmethod
    def supports_extratrees_structure(items: List[Clothing]) -> bool:
        """Returns True only for Top + Bottom + Footwear (+ optional Outerwear) structures."""
        roles = [classify_rotation_role(i) for i in items]
        if "one_piece" in roles:
            return False
        has_top = "primary_top" in roles
        has_bottom = "primary_bottom" in roles
        has_footwear = "footwear" in roles
        return has_top and has_bottom and has_footwear

    def predict_candidate_scores(
        self,
        candidate_item_lists: List[List[Clothing]],
        *,
        occasion: Optional[str] = None,
        season: Optional[str] = None,
        weather: Optional[Dict[str, Any]] = None,
        weather_available: bool = False,
        preferred_style: Optional[str] = None,
        comfort_preference: str = "Balanced",
    ) -> Optional[List[float]]:
        """
        Batch-predict candidate scores using the loaded ExtraTreesRegressor pipeline.
        Only routes Top + Bottom + Footwear (+ optional Outerwear) candidates through the model;
        complete-garment structures (Dress, Saree, Lehenga, Jumpsuit) fall back cleanly to rule-based scoring.
        """
        if not candidate_item_lists:
            return []
        if not self.is_loaded and not self.load():
            return None

        supported_indices = [
            idx for idx, items in enumerate(candidate_item_lists)
            if self.supports_extratrees_structure(items)
        ]
        if not supported_indices:
            return None

        t0 = time.perf_counter()
        try:
            rows = [
                self._build_candidate_row(
                    candidate_item_lists[idx],
                    occasion=occasion,
                    season=season,
                    weather=weather,
                    weather_available=weather_available,
                    preferred_style=preferred_style,
                    comfort_preference=comfort_preference,
                )
                for idx in supported_indices
            ]
            frame = pd.DataFrame(rows)
            X = prepare_features(frame)
            raw_preds = self.model.predict(X)
            supported_scores = {
                idx: float(np.clip(float(val), 0.0, 1.0))
                for idx, val in zip(supported_indices, raw_preds)
            }
            # Neutral fallback score (0.5) for any unsupported complete-garment structures in mixed batches
            scores = [supported_scores.get(i, 0.5) for i in range(len(candidate_item_lists))]
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self.inference_count += 1
            self.total_latency_ms += elapsed_ms
            logger.info(
                f"[ExtraTreesRanker:Inference] candidates={len(scores)} "
                f"model_version={self.model_version} feature_version={self.feature_version} "
                f"duration_ms={elapsed_ms}"
            )
            return scores
        except Exception as exc:
            logger.warning(f"[ExtraTreesRanker] Inference fallback triggered: {exc}")
            return None


extratrees_ranker_service = ExtraTreesRankerService()
