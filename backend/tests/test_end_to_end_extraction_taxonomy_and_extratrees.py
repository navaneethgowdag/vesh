"""
Comprehensive End-to-End Verification Suite for:
1. Canonical Clothing Taxonomy & Attribute Normalization (`clothing_taxonomy.py`).
2. Wardrobe Extraction, Non-Wardrobe Rejection, Provenance Preservation & DB Migration `w2m0936p7n5j`.
3. ExtraTreesRegressor Integration (`extratrees_ranker_service.py`) & Real-DB Recommendation Engine.
"""

import asyncio
import importlib.util
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from app.ai.fashion_model import FashionModelService
from app.core.clothing_taxonomy import (
    FEATURE_SCHEMA_VERSION,
    clean_raw_label,
    is_supported_wardrobe_class,
    normalize_extracted_attributes,
    normalize_seasons,
    normalize_usages,
)
from app.core.database import Base
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.user import User
from app.models.user_preference import UserPreference
from app.schemas.wardrobe import ClothingAttributesUpdateRequest
from app.services.clothing_prediction_service import ClothingPredictionService
from app.services.extratrees_ranker_service import (
    ExtraTreesRankerService,
    extratrees_ranker_service,
    prepare_features,
)
from app.services.recommendation_service import RecommendationService
from app.services.weather_service import weather_service


@pytest.fixture
def db_ctx():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db, engine, SessionLocal
    finally:
        db.close()
        engine.dispose()


def _mk_user(db, suffix: str) -> User:
    u = User(
        id=uuid.uuid4(),
        username=f"e2e_{suffix}_{uuid.uuid4().hex[:6]}",
        email=f"e2e_{suffix}_{uuid.uuid4().hex[:6]}@example.com",
        password_hash="hashed",
    )
    db.add(u)
    db.commit()
    return u


def _add_garment(db, user_id, name, category, color, *, article_type=None, seasons=None, usages=None, pattern="Solid"):
    c = Clothing(
        id=uuid.uuid4(),
        user_id=user_id,
        name=name,
        category=category,
        subcategory=article_type or category,
        article_type=article_type or category,
        master_category="Footwear" if category == "footwear" else "Apparel",
        color=color,
        pattern=pattern,
        season=seasons[0] if seasons else "All Seasons",
        seasons=seasons or ["All Seasons"],
        usages=usages or ["Casual", "Smart Casual"],
        occasion=(usages[0] if usages else "Casual"),
        classification_status="completed",
        attribute_confirmation_status="confirmed",
    )
    db.add(c)
    db.flush()
    db.add(
        ClothingAnalysis(
            clothing_id=c.id,
            detected_category=category,
            detected_colors=[color],
            feature_vector={
                "processing_status": "completed",
                "processing_stage": "completed",
                "review_required": False,
                "is_finalized": True,
                "vault": {"suitable_occasions": ["everyday", "office", "casual_outing"]},
            },
        )
    )
    db.commit()
    return c


# -------------------------------------------------------------------------
# 1. Feature Extraction & Canonical Taxonomy Tests
# -------------------------------------------------------------------------

def test_01_valid_wardrobe_extraction_and_nan_normalization():
    raw_pred = {
        "model_version": "1.0.0",
        "article_type": {"prediction": "Shirts", "confidence": 0.91},
        "master_category": {"prediction": "Apparel", "confidence": 0.98},
        "sub_category": {"prediction": "Topwear", "confidence": 0.96},
        "base_colour": {"prediction": "Navy Blue", "confidence": 0.52},  # < 0.60 -> flagged
        "pattern": {"prediction": "Checked", "confidence": 0.87},
        "season": {"prediction": "Fall", "confidence": 0.78},
        "usage": {"prediction": "nan", "confidence": 0.30},
        "gender": {"prediction": "Men", "confidence": 0.95},
        "age_group": {"prediction": "Adults-Men", "confidence": 0.95},
    }
    norm = normalize_extracted_attributes(raw_pred)
    assert norm["is_supported"] is True
    assert norm["article_type"] == "Shirts"
    assert norm["master_category"] == "Apparel"
    assert norm["subcategory"] == "Shirts"
    assert norm["color"] == "Navy"
    assert norm["pattern"] == "Checked"
    assert norm["season"] == ["Autumn"]  # Fall -> Autumn
    assert norm["usage"] == []  # 'nan' must NOT become 'Casual'
    assert "color" in norm["low_confidence_attributes"]
    assert norm["attribute_source"]["season"] == "model_predicted"
    assert norm["attribute_source"]["usage"] == "unknown"
    assert "gender" not in norm and "age_group" not in norm
    assert clean_raw_label("nan") is None
    assert normalize_seasons("nan", allow_all_seasons=False) == []
    assert normalize_usages(["Home", "Travel", "nan"]) == []


def test_02_unsupported_non_wardrobe_classes_rejected():
    for art, sub, mst in [
        ("Lipstick", "Lips", "Personal Care"),
        ("Cushion Covers", "Home Furnishing", "Home"),
        ("Gift Voucher", "Free Gifts", "Free Items"),
        ("Basketballs", "Sports Equipment", "Sporting Goods"),
    ]:
        ok, reason = is_supported_wardrobe_class(art, sub, mst)
        assert ok is False
        assert reason


def test_03_user_confirmed_attributes_not_overwritten_by_low_confidence_prediction(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t03")
    item = Clothing(id=uuid.uuid4(), user_id=user.id, name="Blue Shirt", category="top", color="Blue")
    db.add(item)
    db.commit()

    pred_svc = ClothingPredictionService()
    pred_svc.update_attributes(
        db,
        item,
        user.id,
        {
            "color": "Navy",
            "seasons": ["Summer", "Spring"],
            "usages": ["Casual", "Smart Casual"],
        },
    )
    assert item.color == "Navy"
    assert item.seasons == ["Summer", "Spring"]
    assert item.usages == ["Casual", "Smart Casual"]
    assert item.attribute_provenance["color"] == "user_confirmed"

    # Re-run save_prediction (even with force_refresh=True) -> user_confirmed attributes must remain intact
    low_conf_payload = {
        "model_name": "EfficientNet-B0",
        "model_version": "1.0.0",
        "input_image_source": "original",
        "predicted_category": "Shirts",
        "category_group": "Apparel",
        "category_score": 0.41,
        "predicted_attributes": {"article_type": "Shirts", "base_colour": "Black", "season": "Winter", "usage": "Formal"},
        "normalized_attributes": {
            "article_type": "Shirts",
            "master_category": "Apparel",
            "subcategory": "Shirts",
            "color": "Black",
            "pattern": "Solid",
            "season": ["Winter"],
            "usage": ["Formal"],
            "confidence": {"color": 0.25},
            "attribute_source": {"color": "model_predicted", "season": "model_predicted", "usage": "model_predicted"},
            "classifier_version": "1.0.0",
            "feature_schema_version": FEATURE_SCHEMA_VERSION,
            "is_supported": True,
        },
        "prediction_scores": {},
        "review_required": True,
    }
    pred_svc.save_prediction(db, item, low_conf_payload, user.id, force_refresh=True)
    db.refresh(item)
    assert item.color == "Navy"
    assert item.seasons == ["Summer", "Spring"]
    assert item.usages == ["Casual", "Smart Casual"]


def test_04_attribute_update_schema_validation_and_finalize(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t04")
    item = Clothing(id=uuid.uuid4(), user_id=user.id, name="Test Shirt", category="top", color="White")
    db.add(item)
    db.commit()

    # Invalid canonical season raises validation error
    with pytest.raises(ValueError):
        ClothingAttributesUpdateRequest(seasons=["Monsoon"])

    req = ClothingAttributesUpdateRequest(
        master_category="Apparel",
        subcategory="Shirts",
        color="White",
        seasons=["Summer", "Spring"],
        usages=["Casual", "Smart Casual"],
    )
    pred_svc = ClothingPredictionService()
    res = pred_svc.finalize_clothing(db, item, user.id, req.model_dump(exclude_unset=True))
    assert res["is_finalized"] is True
    assert item.attribute_confirmation_status == "confirmed"
    assert item.seasons == ["Summer", "Spring"]
    assert item.usages == ["Casual", "Smart Casual"]


# -------------------------------------------------------------------------
# 2. Alembic Migration `w2m0936p7n5j` Upgrade / Downgrade & Ownership
# -------------------------------------------------------------------------

def test_05_alembic_migration_w2m0936p7n5j_preserves_existing_records():
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import text

    mig_path = (
        Path(__file__).resolve().parent.parent
        / "alembic"
        / "versions"
        / "w2m0936p7n5j_add_canonical_clothing_attributes.py"
    )
    spec = importlib.util.spec_from_file_location("w2m0936p7n5j_mig", str(mig_path))
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.revision == "w2m0936p7n5j" and mig.down_revision == "v1l9825o6m4i"

    eng = create_engine("sqlite:///:memory:")
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE clothing ("
                "id TEXT PRIMARY KEY, user_id TEXT, name TEXT, category TEXT, subcategory TEXT, "
                "color TEXT, season TEXT, occasion TEXT)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO clothing (id, user_id, name, category, subcategory, color, season, occasion) "
                "VALUES ('c1', 'u1', 'Legacy Tee', 'top', 'Shirts', 'White', 'Fall', 'Casual')"
            )
        )
        ctx = MigrationContext.configure(conn)
        mig.op = Operations(ctx)
        mig.upgrade()

        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(clothing)")).fetchall()}
        for expected in (
            "article_type",
            "master_category",
            "seasons",
            "usages",
            "attribute_confidence",
            "attribute_provenance",
            "classification_status",
            "attribute_confirmation_status",
            "classifier_version",
            "feature_schema_version",
        ):
            assert expected in cols

        row = conn.execute(
            text("SELECT master_category, seasons, usages, classification_status FROM clothing WHERE id = 'c1'")
        ).fetchone()
        assert row[0] == "Apparel"
        assert "Autumn" in str(row[1])
        assert "Casual" in str(row[2])
        assert row[3] == "completed"

        mig.downgrade()
        cols_after = {r[1] for r in conn.execute(text("PRAGMA table_info(clothing)")).fetchall()}
        assert "attribute_confidence" not in cols_after
    eng.dispose()


# -------------------------------------------------------------------------
# 3. ExtraTrees Integration, Feature Parity, Fallback & Real-DB Ranking
# -------------------------------------------------------------------------

def test_06_extratrees_model_loads_once_and_matches_training_feature_schema():
    svc = ExtraTreesRankerService()
    assert svc.load() is True
    assert svc.is_loaded is True
    first_model = svc.model
    assert svc.load() is True
    assert svc.model is first_model  # singleton, not reloaded

    # Exact feature parity against tailorbird_recommendation_system/src/features.py
    spec = importlib.util.spec_from_file_location(
        "standalone_features",
        str(Path(__file__).resolve().parents[2] / "tailorbird_recommendation_system" / "src" / "features.py"),
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    sample = pd.DataFrame([{
        "top_article_type": "Shirt", "top_season": "All Seasons", "top_usage": "Casual|Smart Casual", "top_color": "White", "top_pattern": "Solid",
        "bottom_article_type": "Trousers", "bottom_season": "All Seasons", "bottom_usage": "Formal|Smart Casual", "bottom_color": "Navy", "bottom_pattern": "Solid",
        "footwear_article_type": "Loafers", "footwear_season": "All Seasons", "footwear_usage": "Formal|Smart Casual", "footwear_color": "Brown", "footwear_pattern": "Solid",
        "outerwear_article_type": "None", "outerwear_season": "Unknown", "outerwear_usage": "", "outerwear_color": "None", "outerwear_pattern": "Unknown",
        "occasion": "Smart Casual", "season": "Autumn", "weather": "Mild", "preferred_style": "Minimal", "comfort_preference": "Balanced",
        "has_outerwear": 0,
    }])
    df_backend = prepare_features(sample)
    df_train = mod.prepare_features(sample)
    assert list(df_backend.columns) == list(df_train.columns)
    assert df_backend.equals(df_train)


def test_07_extratrees_graceful_fallback_when_model_missing(monkeypatch):
    svc = ExtraTreesRankerService()
    monkeypatch.setattr(svc, "_resolve_paths", lambda: (None, None))
    assert svc.load() is False
    assert svc.is_loaded is False
    res = svc.predict_candidate_scores([], occasion="Casual", season="Summer", weather=None, weather_available=False)
    assert res == []


def test_08_real_db_recommendation_with_extratrees_and_cross_user_isolation(db_ctx):
    db, _, _ = db_ctx
    user_a = _mk_user(db, "ua")
    user_b = _mk_user(db, "ub")

    db.add(UserPreference(user_id=user_a.id, preferred_styles=["Minimal"], preferred_colors=["White", "Navy"], preferred_fits={"comfort_priority": 0.8}))
    db.commit()

    a_top1 = _add_garment(db, user_a.id, "White Oxford Shirt", "topwear", "White", article_type="Shirt")
    a_top2 = _add_garment(db, user_a.id, "Olive Polo", "topwear", "Olive", article_type="Polo")
    a_btm = _add_garment(db, user_a.id, "Navy Chinos", "bottomwear", "Navy", article_type="Chinos")
    a_shoe = _add_garment(db, user_a.id, "White Sneakers", "footwear", "White", article_type="Sneakers")

    b_top = _add_garment(db, user_b.id, "User B Red Hoodie", "topwear", "Red", article_type="Hoodie")
    b_btm = _add_garment(db, user_b.id, "User B Black Jeans", "bottomwear", "Black", article_type="Jeans")

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", AsyncMock(return_value={"temp": 22.0, "feels_like": 22.0, "humidity": 50, "rain_probability": 0, "wind_speed": 5.0, "condition": "Clear"})):
        recs_a = asyncio.run(svc.generate_recommendations(user_id=user_a.id, occasion="Everyday", limit=1))

    assert len(recs_a) == 1
    rec_a = recs_a[0]
    assert rec_a.status == "active"
    rec_item_ids = {i.id for i in rec_a.outfit.clothing_items}
    assert b_top.id not in rec_item_ids and b_btm.id not in rec_item_ids
    assert rec_item_ids.issubset({a_top1.id, a_top2.id, a_btm.id, a_shoe.id})
    assert rec_a.reasoning.get("extratrees_active") is True
    assert rec_a.reasoning.get("extratrees_feature_version") == "1.0"

    # Unsupported occasion must fail with HTTP 422 rather than silently converting to Everyday
    with pytest.raises(HTTPException) as exc_info:
        with patch.object(weather_service, "get_current_weather", AsyncMock(return_value={"temp": 22.0, "feels_like": 22.0, "humidity": 50, "rain_probability": 0, "wind_speed": 5.0, "condition": "Clear"})):
            asyncio.run(svc.generate_recommendations(user_id=user_a.id, occasion="Astronaut Spacewalk", limit=1))
    assert exc_info.value.status_code == 422


def test_09_extratrees_corrupt_incompatible_and_non_predict_artifacts_trigger_safe_fallback(tmp_path):
    import joblib
    from sklearn.dummy import DummyRegressor

    # 1. Corrupt joblib file
    corrupt_path = tmp_path / "corrupt.joblib"
    corrupt_path.write_text("not a valid pickle", encoding="utf-8")
    svc_corrupt = ExtraTreesRankerService()
    with patch.object(svc_corrupt, "_resolve_paths", return_value=(corrupt_path, None)):
        assert svc_corrupt.load() is False
        assert svc_corrupt.is_loaded is False

    # 2. Incorrect model type (object without predict)
    bad_type_path = tmp_path / "bad_type.joblib"
    joblib.dump({"not_a_model": True}, bad_type_path)
    svc_bad = ExtraTreesRankerService()
    with patch.object(svc_bad, "_resolve_paths", return_value=(bad_type_path, None)):
        assert svc_bad.load() is False
        assert svc_bad.is_loaded is False

    # 3. Feature schema mismatch
    import pandas as pd
    mismatch_model = DummyRegressor(strategy="constant", constant=0.5)
    mismatch_model.fit(pd.DataFrame({"wrong_col_a": [1.0, 2.0]}), [0.5, 0.5])
    mismatch_path = tmp_path / "mismatch.joblib"
    joblib.dump(mismatch_model, mismatch_path)
    svc_mismatch = ExtraTreesRankerService()
    with patch.object(svc_mismatch, "_resolve_paths", return_value=(mismatch_path, None)):
        assert svc_mismatch.load() is False
        assert svc_mismatch.is_loaded is False


def test_10_public_health_reports_explicit_model_states_without_filesystem_paths():
    from app.ai.model_manager import model_manager

    extratrees_ranker_service.load()
    pub = model_manager.get_public_status()
    assert pub["outfit_ranker"]["status"] == "available"
    assert pub["outfit_ranker"]["source"] == "recommendation_model.joblib"
    assert "complement_ranker" not in pub
    assert "product_ranker" not in pub

    # Never leak Windows/Linux local paths in public status
    serialized = str(pub)
    assert "Users" not in serialized and "tailorbird_recommendation_system" not in serialized


def test_11_grouped_ranking_evaluation_metrics_and_no_response_handling():
    from app.services.recommendation_evaluation_service import (
        evaluate_grouped_ranking,
        split_train_val_test_by_group,
    )

    records = [
        {"group_id": "u1_s1", "user_id": "u1", "event": "worn", "y_pred": 0.92},
        {"group_id": "u1_s1", "user_id": "u1", "event": "rejected", "y_pred": 0.20},
        {"group_id": "u1_s1", "user_id": "u1", "event": "shown", "y_pred": 0.85},       # unlabeled
        {"group_id": "u1_s1", "user_id": "u1", "event": "no_response", "y_pred": 0.40}, # unlabeled
        {"group_id": "u2_s1", "user_id": "u2", "event": "liked", "y_pred": 0.88},
        {"group_id": "u2_s1", "user_id": "u2", "event": "skipped", "y_pred": 0.30},
    ]
    metrics = evaluate_grouped_ranking(records)
    assert metrics["group_count"] == 2
    assert metrics["labeled_count"] == 4
    assert metrics["ndcg_at_5"] == 1.0
    assert metrics["ndcg_at_10"] == 1.0
    assert metrics["mae"] < 0.2

    splits = split_train_val_test_by_group([{"user_id": f"u{i}"} for i in range(10)], group_key="user_id")
    assert len(splits["train"]) == 7
    assert len(splits["val"]) >= 1 and len(splits["test"]) >= 1

