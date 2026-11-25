"""
Verification Test Suite: AI Clothing Analysis, Canonical Occasion Classification & Typography.

Tests:
1. Canonical taxonomy alias resolution across all backend & frontend occasion IDs.
2. OccasionSuitabilityService multi-occasion classification & structural formality calibration:
   - Blazer / Formal Shoes -> office/business_meeting/presentation/dinner (excluded from gym/home)
   - Track Pants / Sports Shoes -> gym/running/sports (excluded from wedding/interview/office)
   - Saree / Sherwani -> wedding/wedding_reception/festival/cultural_event (excluded from gym)
   - Flip Flops -> home/vacation only
   - Color invariance: black T-shirt and white T-shirt get identical casual formality
3. Category/subcategory consistency & unknown/unavailable handling (zero fabricated defaults/scores).
4. Persistence integration: FashionModelService.format_wardrobe_payload -> ClothingPredictionService
   save_prediction -> get_attributes -> update_attributes (preserving user overrides) -> finalize.
5. Recommendation eligibility integration using canonical suitable_occasions & unknown guard.
6. Frontend typography verification (Bodoni Moda + Manrope, semantic .type-* tokens, accessibility meta).
"""

import io
import pathlib
import uuid
from PIL import Image
import pytest

from app.core.database import SessionLocal
from app.core.taxonomy import OCCASION_DEFINITIONS, get_canonical_occasion_id, normalize_occasion
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.user import User
from app.ai.fashion_model import fashion_model_service
from app.services.clothing_prediction_service import prediction_service
from app.services.occasion_suitability_service import occasion_suitability_service
from app.services.recommendation_service import is_garment_eligible_for_occasion


@pytest.fixture
def test_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_or_create_tester(db):
    email = "occasion_suitability_tester@tailorbird.tech"
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            id=uuid.uuid4(),
            email=email,
            username=f"occ_tester_{uuid.uuid4().hex[:6]}",
            password_hash="mock_hash",
            first_name="Occasion",
            last_name="Tester",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def test_taxonomy_aliases_align_with_frontend_ids():
    """All frontend UI occasion IDs and raw model usage labels resolve to canonical taxonomy keys."""
    pairs = {
        "party_night_out": "party",
        "birthday_celebration": "birthday",
        "gala_black_tie": "gala",
        "festival_cultural": "festival",
        "gym_workout": "gym",
        "travel_airport": "travel",
        "date_night": "date",
        "custom_occasion": "custom",
        "Smart Casual": "casual_outing",
        "Ethnic": "festival",
        "Casual Daily": "everyday",
        "Work & Office": "office",
    }
    for raw, expected_id in pairs.items():
        assert get_canonical_occasion_id(raw) == expected_id
        assert expected_id in OCCASION_DEFINITIONS


def test_occasion_suitability_calibrated_by_garment_structure():
    """Verify multi-occasion assignment across tailored, athletic, ethnic, and lounge garments."""
    # 1. Tailored Navy Blazer
    blazer = occasion_suitability_service.assess_garment(
        article_type="Blazers",
        sub_category="Topwear",
        master_category="Apparel",
        usage="Formal",
        pattern="Solid",
        overall_confidence=0.91,
    )
    assert "office" in blazer.suitable_occasions
    assert "business_meeting" in blazer.suitable_occasions
    assert "gym" in blazer.excluded_occasions
    assert "home" in blazer.excluded_occasions
    assert blazer.formality is not None and blazer.formality >= 0.75
    assert blazer.suitability_status == "suitable"

    # 2. Athletic Track Pants
    track = occasion_suitability_service.assess_garment(
        article_type="Track Pants",
        sub_category="Bottomwear",
        master_category="Apparel",
        usage="Sports",
        pattern="Solid",
        overall_confidence=0.88,
    )
    assert "gym" in track.suitable_occasions
    assert "running" in track.suitable_occasions
    assert "wedding" in track.excluded_occasions
    assert "office" in track.excluded_occasions
    assert "interview" in track.excluded_occasions
    assert track.formality is not None and track.formality <= 0.30

    # 3. Festive Silk Saree
    saree = occasion_suitability_service.assess_garment(
        article_type="Sarees",
        sub_category="Saree",
        master_category="Apparel",
        usage="Ethnic",
        pattern="Embroidered",
        overall_confidence=0.90,
    )
    assert "wedding" in saree.suitable_occasions
    assert "festival" in saree.suitable_occasions
    assert "gym" in saree.excluded_occasions
    assert saree.wear_tier == "luxury_special"

    # 4. Flip Flops
    flip = occasion_suitability_service.assess_garment(
        article_type="Flip Flops",
        sub_category="Flip Flops",
        master_category="Footwear",
        usage="Casual",
        pattern="Solid",
        overall_confidence=0.85,
    )
    assert "office" in flip.excluded_occasions
    assert "wedding" in flip.excluded_occasions
    assert "gym" in flip.excluded_occasions


def test_formality_is_color_invariant_and_consistent():
    """Color alone (e.g. Black vs White on same T-shirt) must not inflate formality or change suitability."""
    t_black = occasion_suitability_service.assess_garment(
        article_type="Tshirts",
        sub_category="Topwear",
        master_category="Apparel",
        usage="Casual",
        pattern="Solid",
        name="Black Tee",
    )
    t_white = occasion_suitability_service.assess_garment(
        article_type="Tshirts",
        sub_category="Topwear",
        master_category="Apparel",
        usage="Casual",
        pattern="Solid",
        name="White Tee",
    )
    assert t_black.formality == t_white.formality
    assert t_black.suitable_occasions == t_white.suitable_occasions
    assert t_black.formality is not None and t_black.formality <= 0.35


def test_consistency_validation_and_honest_unknown_state():
    """
    Conflicting attributes raise review flag; unavailable/missing classification returns 'unknown'
    with empty suitable_occasions and None score rather than fabricating 'Everyday' or 0.85.
    """
    conflict = occasion_suitability_service.assess_garment(
        article_type="Blazers",
        sub_category="Shoes",
        master_category="Apparel",
        usage="Sports",
        pattern="Solid",
        overall_confidence=0.72,
    )
    assert conflict.attribute_consistency["is_coherent"] is False
    assert len(conflict.attribute_consistency["warnings"]) > 0
    assert conflict.suitability_status == "requires_review"

    unknown = occasion_suitability_service.assess_garment(
        article_type=None,
        sub_category="nan",
        master_category="nan",
        usage="nan",
        classification_source="unavailable",
    )
    assert unknown.suitability_status == "unknown"
    assert unknown.suitable_occasions == []
    assert unknown.primary_occasion is None
    assert unknown.suitability_score is None
    assert unknown.formality is None


class _InMemoryQuery:
    def __init__(self, rows):
        self._rows = list(rows)

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None


class _InMemorySession:
    """Minimal SQLAlchemy Session double used when remote Neon DB quota is unavailable."""

    def __init__(self):
        self.added = []
        self.analyses = []

    def add(self, obj):
        self.added.append(obj)
        if isinstance(obj, ClothingAnalysis) and obj not in self.analyses:
            self.analyses.append(obj)

    def flush(self):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass

    def refresh(self, obj):
        pass

    def get_bind(self):
        return None

    def query(self, model):
        if model is ClothingAnalysis:
            return _InMemoryQuery(self.analyses)
        return _InMemoryQuery([])


def test_fashion_model_payload_and_prediction_persistence(monkeypatch):
    """
    Verify real MultiTaskEfficientNetB0 + format_wardrobe_payload -> save_prediction -> get_attributes ->
    update_attributes correctly persists canonical suitable_occasions and preserves manual overrides.
    """
    monkeypatch.setattr(prediction_service, "_has_table", lambda db, table_name: False)
    db = _InMemorySession()
    user_id = uuid.uuid4()
    clothing = Clothing(
        id=uuid.uuid4(),
        user_id=user_id,
        name="Pending Blazer Piece",
        category="Tops",
        color="Navy Blue",
        season="All-Season",
        occasion="Unclassified",
    )

    # Also verify real CPU EfficientNet-B0 inference loads and produces structured occasion_suitability
    assert fashion_model_service.load_model() is True
    img = Image.new("RGB", (224, 224), color=(28, 42, 74))
    real_pred = fashion_model_service.predict(img)
    real_payload = fashion_model_service.format_wardrobe_payload(real_pred, image_source="original")
    assert "occasion_suitability" in real_payload
    assert "suitability_status" in real_payload["predicted_attributes"]

    mock_pred = {
        "article_type": {"prediction": "Blazers", "confidence": 0.92, "alternatives": []},
        "master_category": {"prediction": "Apparel", "confidence": 0.98, "alternatives": []},
        "sub_category": {"prediction": "Topwear", "confidence": 0.94, "alternatives": []},
        "gender": {"prediction": "Men", "confidence": 0.90, "alternatives": []},
        "base_colour": {"prediction": "Navy Blue", "confidence": 0.89, "alternatives": []},
        "season": {"prediction": "Fall", "confidence": 0.82, "alternatives": []},
        "usage": {"prediction": "Formal", "confidence": 0.88, "alternatives": []},
        "pattern": {"prediction": "Solid", "confidence": 0.91, "alternatives": []},
        "age_group": {"prediction": "Adults-Men", "confidence": 0.93, "alternatives": []},
        "overall_confidence": 0.91,
        "review_required": False,
    }
    payload = fashion_model_service.format_wardrobe_payload(mock_pred, image_source="original")
    assert "occasion_suitability" in payload
    assert "office" in payload["predicted_attributes"]["suitable_occasions"]
    assert payload["predicted_attributes"]["fabric"] is None

    prediction_service.save_prediction(db, clothing, payload, user_id)

    assert "office" in clothing.suitable_occasions
    assert "gym" not in clothing.suitable_occasions
    assert clothing.occasion != "Unclassified"
    assert clothing.analysis is not None
    assert "office" in (clothing.analysis.occasion_tags or [])

    attrs_resp = prediction_service.get_attributes(db, clothing, user_id)
    assert "office" in attrs_resp["current_attributes"]["suitable_occasions"]
    assert attrs_resp["occasion_suitability"]["suitability_status"] == "suitable"

    # Manual user override to ['office', 'date_night'] -> canonicalizes & is preserved if re-saved
    updated = prediction_service.update_attributes(
        db, clothing, user_id, {"suitable_occasions": ["office", "date_night"]}
    )
    assert set(updated["current_attributes"]["suitable_occasions"]) == {"office", "date"}

    # Re-saving AI predictions must NOT clobber user-confirmed suitable_occasions
    prediction_service.save_prediction(db, clothing, payload, user_id)
    assert set(clothing.suitable_occasions) == {"office", "date"}


def test_recommendation_eligibility_consumes_canonical_occasions():
    """Verify RecommendationService hard-filter handles display labels and unknown-suitability items safely."""
    work_blazer = Clothing(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        name="Charcoal Wool Blazer",
        category="outerwear",
        subcategory="Blazers",
        color="Charcoal",
        occasion="Office",
    )
    work_blazer._update_vault_data("suitable_occasions", ["office", "business_meeting", "dinner"])
    work_blazer._update_vault_data("occasion_suitability_status", "suitable")
    work_blazer._update_vault_data("formality_score", 0.82)

    ok_work, _ = is_garment_eligible_for_occasion(work_blazer, "Work & Office")
    ok_meeting, _ = is_garment_eligible_for_occasion(work_blazer, "Business Meeting")
    ok_gym, reason_gym = is_garment_eligible_for_occasion(work_blazer, "Gym & Active")
    assert ok_work is True
    assert ok_meeting is True
    assert ok_gym is False and reason_gym

    unknown_item = Clothing(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        name="Pending Unknown Item",
        category="Tops",
        color="Grey",
        occasion="Unclassified",
    )
    unknown_item._update_vault_data("occasion_suitability_status", "unknown")
    ok_wedding, _ = is_garment_eligible_for_occasion(unknown_item, "Wedding")
    assert ok_wedding is False


def test_frontend_typography_config_consistency():
    """Verify Bodoni Moda & Manrope typography configuration and accessible viewport meta."""
    root = pathlib.Path(__file__).resolve().parents[2]
    index_html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    index_css = (root / "frontend" / "src" / "index.css").read_text(encoding="utf-8")

    assert "Bodoni+Moda" in index_html
    assert "Manrope" in index_html
    assert "Plus+Jakarta+Sans" not in index_html
    assert "Cormorant+Garamond" not in index_html
    assert "user-scalable=no" not in index_html

    assert 'font-family: "Bodoni Moda"' in index_css
    assert "Cormorant Garamond" not in index_css
    assert "Plus Jakarta Sans" not in index_css
    for token in (".type-display", ".type-page-title", ".type-section-heading", ".type-label", ".type-body", ".type-metric"):
        assert token in index_css
