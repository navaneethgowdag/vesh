import random
from datetime import datetime, date, timezone, timedelta
from types import SimpleNamespace
from typing import List, Dict, Any, Optional, Tuple, Set
import uuid
from uuid import UUID
from sqlalchemy.orm import Session, joinedload
from fastapi import HTTPException, status

from app.models.recommendation import Recommendation
from app.models.outfit import Outfit, outfit_clothing
from app.models.clothing import Clothing
from app.models.calendar_event import CalendarEvent
from app.repositories.user_repository import UserRepository
from app.repositories.wardrobe_repository import WardrobeRepository
from app.repositories.outfit_repository import OutfitRepository
from app.repositories.recommendation_repository import RecommendationRepository
from app.repositories.calendar_repository import CalendarRepository
from app.repositories.suggestion_cache_repository import SuggestionCacheRepository, compute_wardrobe_fingerprint
from app.services.weather_service import weather_service
from app.services.personalization_service import PersonalizationService
from app.services.color_coordination_service import ColorCoordinationService
from app.services.laundry_service import LaundryService
from app.services.extratrees_ranker_service import extratrees_ranker_service
from app.core.occasion_profiles import get_occasion_profile, OCCASION_PROFILES
import logging

logger = logging.getLogger(__name__)


def _build_readonly_outfit_dto(
    *,
    outfit_id: UUID,
    user_id: UUID,
    name: str,
    description: Optional[str],
    occasion: Optional[str],
    season: Optional[str],
    items: List[Clothing],
    image_url: Optional[str] = None,
    created_at: Optional[datetime] = None,
    updated_at: Optional[datetime] = None,
) -> SimpleNamespace:
    """Builds a detached outfit DTO safe for Pydantic serialization without triggering SQLAlchemy backref warnings."""
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        id=outfit_id,
        user_id=user_id,
        name=name,
        description=description,
        occasion=occasion or "Casual Daily",
        season=season or "All-Season",
        image_url=image_url,
        created_at=created_at or now,
        updated_at=updated_at or created_at or now,
        clothing_items=list(items or []),
    )


def _build_readonly_recommendation_dto(
    *,
    rec_id: UUID,
    user_id: UUID,
    outfit: Optional[Any],
    occasion: Optional[str],
    recommendation_score: Optional[float] = 0.9,
    temperature: Optional[float] = None,
    feels_like_temperature: Optional[float] = None,
    humidity: Optional[float] = None,
    weather_condition: Optional[str] = None,
    rain_probability: Optional[float] = None,
    season: Optional[str] = "All-Season",
    model_version: str = "deterministic-v1",
    created_at: Optional[datetime] = None,
    status_val: str = "active",
    can_wear: Optional[bool] = None,
    worn_status: str = "suggested",
    reasoning: Optional[Dict[str, Any]] = None,
    context: Optional[Dict[str, Any]] = None,
    reasons: Optional[List[str]] = None,
    empty_reason: Optional[Dict[str, Any]] = None,
    missing_slots: Optional[List[str]] = None,
    missing_components: Optional[List[Dict[str, Any]]] = None,
    filter_counts: Optional[Dict[str, Any]] = None,
    complements: Optional[List[Any]] = None,
    weather_suggestions: Optional[List[Any]] = None,
    wardrobe_gaps: Optional[List[Any]] = None,
    discover_products: Optional[List[Any]] = None,
    product_discovery_status: Optional[Any] = None,
    weather_status: Optional[Dict[str, Any]] = None,
    is_reused: bool = False,
    reused_reason: Optional[str] = None,
    fresh_alternatives_available: bool = True,
    history_window_days: int = 7,
    shown_to_user: bool = False,
) -> SimpleNamespace:
    """Builds a detached recommendation DTO matching RecommendationResponse without mutating ORM sessions."""
    score_val = float(recommendation_score if recommendation_score is not None else 0.9)
    resolved_reasons = list(reasons or [])
    resolved_reasoning = dict(reasoning or {
        "style_match": 0.95,
        "color_match": 0.92,
        "weather_match": 0.94,
        "occasion_match": 0.90,
        "learned_preference_match": 0.85,
        "compatibility": score_val,
    })
    resolved_context = dict(context or {
        "weather": weather_condition or "Sunny",
        "temperature": temperature if temperature is not None else 22,
        "occasion": occasion or "Casual Daily",
        "reasons": resolved_reasons,
    })
    return SimpleNamespace(
        id=rec_id,
        user_id=user_id,
        outfit_id=getattr(outfit, "id", None) if outfit is not None else None,
        outfit=outfit,
        recommendation_score=score_val,
        score=score_val,
        total_score=score_val,
        temperature=temperature,
        feels_like_temperature=feels_like_temperature,
        humidity=humidity,
        weather_condition=weather_condition,
        rain_probability=rain_probability,
        occasion=occasion or "Casual Daily",
        season=season or "All-Season",
        model_version=model_version,
        created_at=created_at or datetime.now(timezone.utc),
        status=status_val,
        can_wear=bool(status_val == "active") if can_wear is None else bool(can_wear),
        worn_status=worn_status,
        reasoning=resolved_reasoning,
        context=resolved_context,
        reasons=resolved_reasons,
        score_breakdown={"reasoning": resolved_reasoning},
        _custom_reasoning=resolved_reasoning,
        _custom_context=resolved_context,
        _custom_reasons=resolved_reasons,
        empty_reason=empty_reason,
        missing_slots=missing_slots,
        missing_components=list(missing_components or []),
        filter_counts=filter_counts,
        complements=list(complements or []),
        weather_suggestions=list(weather_suggestions or []),
        wardrobe_gaps=list(wardrobe_gaps or []),
        discover_products=list(discover_products or []),
        product_discovery_status=product_discovery_status,
        weather_status=weather_status,
        is_reused=is_reused,
        reused_reason=reused_reason,
        fresh_alternatives_available=fresh_alternatives_available,
        history_window_days=history_window_days,
        shown_to_user=shown_to_user,
        model_diagnostics={"outfit_ranker": extratrees_ranker_service.health()},
    )


def _analyze_recommendation_history(
    recent_recs: List[Any],
    reference_date: date,
    window_days: int = 7,
    force_include_target_date: Optional[date] = None,
    items_by_id: Optional[Dict[UUID, Clothing]] = None,
) -> Dict[str, Any]:
    """
    Analyze previous N-day recommendation history BEFORE candidate ranking.
    Inspects complete outfit fingerprints, main-garment combinations, individual items,
    user feedback (save/like/reject/skip/wear), and whether the recommendation was actually shown.
    Unviewed recommendations and absent feedback are never treated as worn or negative
    unless explicitly included for same-day regeneration deduplication.
    """
    from app.services.rotation_policy_service import (
        classify_rotation_role,
        compute_main_garments_fingerprint,
        compute_outfit_fingerprint,
    )

    shown_complete_fps: Set[str] = set()
    shown_main_combo_fps: Set[str] = set()
    rejected_fps: Set[str] = set()
    liked_saved_item_ids: Set[UUID] = set()
    recent_item_rec_counts: Dict[UUID, int] = {}
    recent_item_rec_weights: Dict[UUID, float] = {}
    yesterday_shown_top_ids: Set[UUID] = set()
    yesterday_shown_shoe_ids: Set[UUID] = set()
    shown_count = 0
    unviewed_count = 0
    yesterday_dt = reference_date - timedelta(days=1)

    cutoff_dt = datetime.combine(reference_date - timedelta(days=max(1, window_days)), datetime.min.time(), tzinfo=timezone.utc)

    for rec in (recent_recs or []):
        created = getattr(rec, "created_at", None)
        if created:
            c_dt = created if created.tzinfo else created.replace(tzinfo=timezone.utc)
            if c_dt < cutoff_dt:
                continue

        feedback_entries = list(getattr(rec, "feedback", None) or [])
        actions = {str(getattr(fb, "action", "") or "").lower() for fb in feedback_entries}
        was_shown = bool(getattr(rec, "shown_to_user", False)) or bool(actions & {"view", "like", "save", "wear", "reject", "skip"})
        is_same_target_regen = bool(force_include_target_date and getattr(rec, "target_date", None) == force_include_target_date)

        outfit_obj = getattr(rec, "outfit", None)
        items = list(getattr(outfit_obj, "clothing_items", None) or []) if outfit_obj else []
        raw_ids = list(getattr(rec, "item_ids", None) or [])
        item_uuids: List[UUID] = []
        if items:
            item_uuids = [ci.id for ci in items if getattr(ci, "id", None)]
        elif raw_ids:
            for rid in raw_ids:
                try:
                    item_uuids.append(UUID(str(rid)))
                except Exception:
                    pass
            if items_by_id and item_uuids:
                items = [items_by_id[u] for u in item_uuids if u in items_by_id]

        fp = getattr(rec, "outfit_fingerprint", None) or compute_outfit_fingerprint(items or item_uuids)
        main_fp = compute_main_garments_fingerprint(items) if items else ""

        if "reject" in actions or "skip" in actions:
            if fp:
                rejected_fps.add(fp)

        if "like" in actions or "save" in actions:
            liked_saved_item_ids.update(item_uuids)

        if not was_shown and not is_same_target_regen:
            unviewed_count += 1
            continue

        shown_count += 1
        if fp:
            shown_complete_fps.add(fp)
        if main_fp:
            shown_main_combo_fps.add(main_fp)

        days_ago = max(0, (reference_date - (created.date() if created else reference_date)).days)
        recency_weight = round(1.0 / (1.0 + 0.35 * days_ago), 3)
        rec_effective_date = getattr(rec, "target_date", None) or (created.date() if created else None)

        item_by_uuid_map = {ci.id: ci for ci in items if getattr(ci, "id", None)}
        for cid in item_uuids:
            ci_obj = item_by_uuid_map.get(cid)
            role = classify_rotation_role(ci_obj) if ci_obj is not None else "primary_top"
            if role == "accessory":
                continue
            recent_item_rec_counts[cid] = recent_item_rec_counts.get(cid, 0) + 1
            recent_item_rec_weights[cid] = round(recent_item_rec_weights.get(cid, 0.0) + recency_weight, 3)
            if rec_effective_date == yesterday_dt and role in ("primary_top", "one_piece"):
                yesterday_shown_top_ids.add(cid)
            if rec_effective_date == yesterday_dt and role == "footwear":
                yesterday_shown_shoe_ids.add(cid)

    return {
        "shown_complete_fps": shown_complete_fps,
        "shown_main_combo_fps": shown_main_combo_fps,
        "rejected_fps": rejected_fps,
        "liked_saved_item_ids": liked_saved_item_ids,
        "recent_item_rec_counts": recent_item_rec_counts,
        "recent_item_rec_weights": recent_item_rec_weights,
        "yesterday_shown_top_ids": yesterday_shown_top_ids,
        "yesterday_shown_shoe_ids": yesterday_shown_shoe_ids,
        "shown_count": shown_count,
        "unviewed_count": unviewed_count,
    }


# -------------------------------------------------------------------------
# Taxonomy & Archetype Classification Helpers
# -------------------------------------------------------------------------

NEUTRAL_COLORS = {
    "black", "white", "grey", "gray", "beige", "cream", "tan", "navy",
    "brown", "cognac", "denim blue", "khaki", "off-white", "charcoal", "ivory"
}

HARMONIOUS_COLOR_PAIRS = {
    ("olive", "terracotta"),
    ("terracotta", "olive"),
    ("navy", "cognac"),
    ("cognac", "navy"),
    ("burgundy", "navy"),
    ("navy", "burgundy"),
    ("sage", "brown"),
    ("brown", "sage"),
    ("denim blue", "terracotta"),
    ("terracotta", "denim blue"),
    ("pastel pink", "grey"),
    ("grey", "pastel pink"),
    ("olive", "cream"),
    ("cream", "olive"),
    ("gold", "maroon"),
    ("maroon", "gold"),
    ("gold", "navy"),
    ("navy", "gold"),
    ("emerald", "gold"),
    ("gold", "emerald"),
    ("mustard", "navy"),
    ("navy", "mustard"),
}


def classify_garment(item: Clothing) -> str:
    """Classifies a wardrobe item into distinct recommendation archetypes."""
    cat = (item.category or "").lower().strip()
    sub = (item.subcategory or "").lower().strip()
    grp = (getattr(item, "category_group", None) or "").lower().strip()
    name = (item.name or "").lower().strip()

    # 1. Indian Ethnic
    if ("blouse" in cat or "blouse" in sub or "blouse" in name or "choli" in name) and (grp == "indian" or "choli" in name or "saree" in name or "lehenga" in name or "ethnic" in name):
        return "indian_blouse"
    if "saree" in cat or "saree" in sub or "sari" in cat or "sari" in sub or "saree" in name:
        return "indian_saree"
    if "kurti" in cat or "kurti" in sub or "kurti" in name:
        return "indian_kurti"
    if "kurta" in cat or "kurta" in sub or "kurta" in name:
        return "indian_kurta"
    if any(k in cat or k in sub or k in name for k in ["salwar", "churidar", "dhoti", "palazzo", "patiala"]):
        return "indian_bottom"
    if "lehenga" in cat or "lehenga" in sub or "lehenga" in name:
        return "indian_lehenga"
    if "dupatta" in cat or "dupatta" in sub or "dupatta" in name:
        return "indian_dupatta"
    if "sherwani" in cat or "sherwani" in sub or "sherwani" in name:
        return "indian_sherwani"

    # 2. Outerwear
    if any(k in cat or k in sub or k in name for k in ["outerwear", "jacket", "blazer", "coat", "cardigan", "trench", "overshirt"]):
        return "outerwear"

    # 3. Western Dress
    is_dress_shirt = "dress shirt" in name or ("shirt" in name and "dress" in name)
    is_explicit_top = any(k in cat or k in sub for k in ["shirt", "top", "tops", "t_shirt", "t-shirt", "tee"])
    if not is_dress_shirt and not is_explicit_top:
        if any(k in cat or k in sub or k in name for k in ["dress", "western_dress", "dresses", "gown", "frock"]):
            return "western_dress"

    # 4. Western Bottom
    if any(k in cat or k in sub or k in name for k in [
        "jeans", "pants", "trousers", "skirt", "shorts", "bottoms", "bottomwear",
        "slacks", "chinos", "jogger", "joggers", "sweatpants", "track pants", "leggings",
    ]):
        return "western_bottom"

    # 5. Accessories & Personal Care (check BEFORE western_top so "Laptop Bag" / "Bag" never matches "top"!)
    if any(
        k in cat or k in sub or k in name
        for k in [
            "accessories", "accessory", "bag", "bags", "handbag", "backpack", "tote", "clutch",
            "duffel", "messenger", "satchel", "sling", "briefcase", "pouch", "rucksack",
            "belt", "watch", "scarf", "scarves", "stole", "jewelry", "jewellery",
            "earring", "necklace", "bracelet", "bangle", "ring", "pendant",
            "sunglasses", "eyewear", "umbrella", "perfume", "fragrance", "cologne",
            "body mist", "deodorant", "sunscreen", "wallet", "tie", "cufflink",
            "cap", "hat", "glove", "muffler", "socks",
        ]
    ):
        return "accessory"

    # 6. Western Top
    if any(k in cat or k in sub or k in name for k in ["shirt", "t_shirt", "t-shirt", "tee", "top", "tops", "sweater", "hoodie", "tank", "polo"]):
        return "western_top"

    # 7. Footwear
    if any(k in cat or k in sub or k in name for k in ["shoes", "sneakers", "sandals", "heels", "flats", "formal_shoes", "boots", "loafers", "mojaris", "juttis", "footwear"]):
        return "footwear"

    # Fallbacks based on category_group or standard category
    if grp == "western":
        return "western_top"
    elif grp == "indian":
        return "indian_kurta"
    elif grp == "footwear":
        return "footwear"
    elif grp in ("accessories", "personal care", "personal_care"):
        return "accessory"

    return "western_top"


def get_garment_formality(item: Clothing) -> float:
    """Extracts or derives formality score (0.0 to 1.0) for a garment."""
    # 1. Direct attribute on model
    if hasattr(item, "formality") and item.formality is not None:
        try:
            f = float(item.formality)
            if 0.0 <= f <= 1.0:
                return round(f, 2)
        except Exception:
            pass

    # 2. Verified attributes from Phase 2
    va = getattr(item, "verified_attributes", {}) or {}
    if "formality" in va:
        try:
            f = float(va["formality"])
            if 0.0 <= f <= 1.0:
                return round(f, 2)
        except Exception:
            pass

    # 3. Category & style defaults
    c_type = classify_garment(item)
    style = (item.style or "").lower()
    name = (item.name or "").lower()
    cat = (item.category or "").lower()
    sub = (item.subcategory or "").lower()
    occ = (item.occasion or "").lower()

    base = 0.50
    if c_type in ("indian_sherwani", "indian_lehenga", "indian_saree"):
        base = 0.85
    elif c_type == "outerwear" and ("blazer" in cat or "blazer" in sub or "blazer" in name):
        base = 0.80
    elif c_type == "footwear" and any(k in name or k in sub for k in ["formal", "oxford", "derby", "heels"]):
        base = 0.75
    elif c_type == "western_dress":
        base = 0.70
    elif c_type in ("indian_kurta", "indian_kurti", "indian_blouse", "indian_bottom"):
        base = 0.60
    elif c_type == "western_top" and ("shirt" in name or "button" in name):
        base = 0.65
    elif c_type == "western_bottom" and ("pants" in name or "trousers" in name or "slacks" in name):
        base = 0.65
    elif c_type == "western_bottom" and "jeans" in name:
        base = 0.40
    elif c_type == "western_top" and ("t-shirt" in name or "tee" in name or "hoodie" in name):
        base = 0.25
    elif c_type == "western_bottom" and "shorts" in name:
        base = 0.20
    elif c_type == "footwear" and ("sneakers" in name or "sandals" in name):
        base = 0.35

    if "formal" in style or "black tie" in style or "formal" in name or "work" in occ or "office" in occ:
        base = min(1.0, base + 0.15)
    elif "casual" in style or "relaxed" in style or "casual" in occ:
        base = max(0.1, base - 0.10)

    return round(base, 2)


def is_garment_eligible_for_occasion(
    item: Clothing,
    occasion: str,
    allow_possibly_suitable: bool = False,
) -> Tuple[bool, str]:
    """
    Enforces HARD occasion eligibility constraints BEFORE candidate combination and ML ranking.
    Uses canonical occasion normalization (`taxonomy.normalize_occasion`), inspects all
    predefined multi-occasion tags/usages on the garment, and prevents unsuitable items
    from polluting strict occasions.
    """
    from app.core.taxonomy import extract_garment_occasion_profile, normalize_occasion

    occ_def = normalize_occasion(occasion)
    canon_occ = occ_def.id if occ_def else (occasion or "").lower().strip()
    occ = (occasion or "").lower().strip()
    c_type = classify_garment(item)
    cat = (item.category or "").lower().strip()
    sub = (getattr(item, "subcategory", "") or "").lower().strip()
    name = (item.name or "").lower().strip()
    style = (getattr(item, "style", "") or getattr(item, "occasion", "") or "").lower().strip()
    f = get_garment_formality(item)

    occ_prof = extract_garment_occasion_profile(item)
    canon_suit_occs = occ_prof["explicit_whitelist"]
    possible_occs = occ_prof["possible_occasions"]
    all_exact_occs = occ_prof["all_exact_occasions"]
    all_text = f"{cat} {sub} {name} {style} {' '.join(sorted(all_exact_occs))}"

    # Protect strict occasions from unanalyzed / unknown-suitability garments
    strict_occasions = {
        "gym", "running", "sports", "wedding", "wedding_reception", "engagement",
        "gala", "formal_event", "interview", "business_meeting", "presentation", "office",
    }
    suit_status = getattr(item, "suitability_status", None)
    if suit_status == "unknown" and not canon_suit_occs and canon_occ in strict_occasions:
        return False, "Garment occasion suitability is unknown and requires review for strict occasions"

    # When predefined canonical occasion whitelist is populated on garment, respect all of its predefined occasions
    if canon_suit_occs and occ_def and canon_occ not in ("custom",):
        in_exact = canon_occ in canon_suit_occs
        in_possible = allow_possibly_suitable and (canon_occ in possible_occs)
        if not in_exact and not in_possible:
            return False, f"Garment suitable_occasions {sorted(canon_suit_occs)} excludes '{canon_occ}'"

    # 1. Gym / Sports / Workout / Fitness / Athletic
    if any(k in occ for k in ["gym", "workout", "sport", "fitness", "athletic", "training"]):
        prohibited = [
            "blazer", "suit", "oxford", "trousers", "slacks", "chinos", "dress shirt",
            "loafer", "derby", "heels", "saree", "kurta", "lehenga", "sherwani",
            "dupatta", "blouse", "choli", "tie", "leather", "formal", "pencil skirt",
            "boots", "sandals", "jeans", "denim"
        ]
        if any(p in all_text for p in prohibited):
            return False, "Non-athletic garment prohibited for gym/workout"
        if f > 0.45:
            return False, "Formality too high for athletic activity"

        is_athletic = any(
            w in all_text
            for w in [
                "athletic", "gym", "sport", "workout", "runner", "running", "track",
                "jogger", "sweat", "shorts", "tank", "tee", "t-shirt", "t_shirt",
                "activewear", "performance", "sneaker", "trainer", "hoodie", "compression"
            ]
        )
        if not is_athletic:
            return False, "Garment is not recognized as athletic activewear"
        return True, ""

    # 2. Wedding / Traditional / Festive / Matrimonial Ceremonies
    elif any(k in occ for k in ["wedding", "marriage", "reception", "ceremony", "festive", "traditional", "festival", "sangeet", "mehendi", "roka", "gala"]):
        prohibited = [
            "gym", "athletic", "runner", "track pants", "jogger", "sweatpants",
            "shorts", "flip_flop", "flip-flop", "slider", "distressed", "ripped",
            "hoodie", "tank top", "tank_top"
        ]
        if any(p in all_text for p in prohibited):
            return False, "Casual/athletic garment prohibited for wedding or ceremonial events"

        is_ethnic = c_type in ("indian_saree", "indian_lehenga", "indian_sherwani", "indian_blouse", "indian_dupatta", "indian_kurta", "indian_kurti") or any(w in all_text for w in ["ethnic", "traditional", "saree", "kurta", "lehenga", "sherwani", "anarkali", "dhoti"])
        is_formal = any(w in all_text for w in ["blazer", "suit", "tuxedo", "formal", "dress shirt", "oxford", "gown", "cocktail"]) or (c_type == "western_dress" and f >= 0.65) or (c_type == "footwear" and any(w in all_text for w in ["jutti", "mojari", "loafer", "oxford", "derby", "heels", "formal"]))

        if not is_ethnic and not is_formal:
            if f < 0.60 or any(w in all_text for w in ["t-shirt", "t_shirt", "tee", "jeans", "denim"]):
                return False, "Casual wear is not appropriate for wedding or ceremonial events"
        return True, ""

    # 3. Office / Work / Business Meeting / Interview / Presentation
    elif any(k in occ for k in ["office", "work", "business", "meeting", "interview", "presentation", "corporate"]):
        prohibited = [
            "gym", "athletic", "track pants", "jogger", "sweatpants", "shorts",
            "flip_flop", "slider", "distressed", "ripped", "graphic tee", "tank top",
            "beach", "loungewear", "sleepwear"
        ]
        if any(p in all_text for p in prohibited):
            return False, "Garment not suitable for professional office environment"

        is_pro = any(
            w in all_text
            for w in [
                "shirt", "oxford", "button", "trousers", "slacks", "chinos", "blazer",
                "formal", "smart", "polo", "knit", "sweater", "cardigan", "kurta",
                "kurti", "dress", "sheath", "pencil", "loafer", "derby", "flat", "heel"
            ]
        )
        if f < 0.40 and not is_pro:
            return False, "Formality too low for professional office wear"
        return True, ""

    # 4. Party / Evening / Nightlife
    elif any(k in occ for k in ["party", "nightlife", "club", "cocktail"]):
        prohibited = ["gym", "athletic", "track pants", "sweatpants", "flip_flop", "beach"]
        if any(p in all_text for p in prohibited):
            return False, "Athletic/beach wear prohibited for party"
        return True, ""

    # 5. Everyday / Casual Outing / College
    elif any(k in occ for k in ["everyday", "casual", "outing", "college", "campus", "errands"]):
        if c_type in ("indian_sherwani", "indian_lehenga") or any(w in all_text for w in ["tuxedo", "ballgown", "bridal"]):
            return False, "Ceremonial bridal/tuxedo attire too elevated for everyday casual wear"
        return True, ""

    return True, ""


def score_garment_for_occasion(item: Clothing, occasion: str, custom_text: Optional[str] = None) -> float:
    """
    Computes an occasion-alignment score (0.05 to 0.99) for an individual wardrobe item,
    incorporating all predefined multi-occasion metadata from upload alongside category
    and formality alignment. Used to sort candidate buckets before combination generation.
    """
    from app.core.taxonomy import extract_garment_occasion_profile, normalize_occasion

    occ = (occasion or "").lower()
    occ_def = normalize_occasion(occasion)
    canon_occ = occ_def.id if occ_def else occ.strip()

    c_type = classify_garment(item)
    name = (item.name or "").lower()
    sub = (getattr(item, "subcategory", "") or "").lower()
    style = (getattr(item, "style", "") or "").lower()
    f = get_garment_formality(item)
    occ_prof = extract_garment_occasion_profile(item)

    score = 0.50

    # 1. Gym / Sports
    if any(k in occ for k in ["sport", "gym", "workout", "athletic", "fitness"]):
        if any(w in name or w in style or w in sub for w in ["athletic", "gym", "sport", "workout", "runner", "track", "shorts", "sweat", "jogger", "training"]):
            score += 0.45
        elif any(w in name or w in sub for w in ["t-shirt", "t_shirt", "tee", "tank", "sneakers"]):
            score += 0.30
        if f > 0.55 or any(w in name or w in sub for w in ["blazer", "suit", "oxford", "trousers", "slacks", "loafer", "dress", "saree"]):
            score -= 0.40

    # 2. Office / Work
    elif any(k in occ for k in ["work", "office"]):
        if any(w in name or w in sub or w in style for w in ["shirt", "oxford", "trousers", "slacks", "chinos", "blazer", "formal", "smart", "polo"]):
            score += 0.42
        elif c_type in ("indian_kurta", "indian_kurti", "western_dress") and f >= 0.60:
            score += 0.35
        elif c_type == "footwear" and any(w in name or w in sub for w in ["loafer", "derby", "oxford", "formal"]):
            score += 0.35
        if f < 0.40 or any(w in name for w in ["gym", "athletic", "distressed", "ripped", "sweat"]):
            score -= 0.35

    # 3. Business meeting / Presentation / Interview / Formal event
    elif any(k in occ for k in ["business", "presentation", "interview", "formal"]):
        if any(w in name or w in sub or w in style for w in ["blazer", "suit", "tuxedo", "oxford", "formal", "dress shirt", "tailored"]):
            score += 0.45
        elif any(w in name or w in sub for w in ["trousers", "slacks", "loafer", "derby"]):
            score += 0.35
        if f < 0.60 or any(w in name for w in ["gym", "casual", "t-shirt", "tee", "shorts", "sneakers", "hoodie"]):
            score -= 0.40

    # 4. Wedding / Festival
    elif any(k in occ for k in ["wedding", "festive", "traditional", "festival"]):
        if c_type in ("indian_saree", "indian_lehenga", "indian_sherwani", "indian_blouse", "indian_dupatta"):
            score += 0.50
        elif c_type in ("indian_kurta", "indian_kurti") or any(w in style for w in ["ethnic", "traditional"]):
            score += 0.40
        elif "blazer" in name or "suit" in name or f >= 0.85:
            score += 0.30
        if any(w in name for w in ["gym", "sport", "shorts", "distressed"]):
            score -= 0.40

    # 5. Party
    elif "party" in occ:
        if any(w in style or w in name for w in ["party", "chic", "bold", "leather", "black", "silk", "cocktail", "blazer", "chelsea", "statement"]):
            score += 0.42
        elif c_type in ("western_dress", "outerwear"):
            score += 0.30
        if any(w in name for w in ["gym", "athletic", "sweatpants", "lounge"]):
            score -= 0.35

    # 6. Date
    elif "date" in occ:
        if any(w in style or w in name for w in ["chic", "elegant", "smart", "knit", "blazer", "fitted", "dark denim", "chelsea", "loafer"]):
            score += 0.38
        elif c_type in ("western_dress", "western_top") and f >= 0.50:
            score += 0.25
        if any(w in name for w in ["gym", "sweatpants", "flip", "distressed"]):
            score -= 0.35

    # 7. College / Everyday / Casual outing / Travel
    elif any(k in occ for k in ["college", "everyday", "outing", "travel", "casual"]):
        if any(w in name or w in sub or w in style for w in ["tee", "t_shirt", "jeans", "chinos", "sneakers", "casual", "hoodie", "polo", "kurti", "flats"]):
            score += 0.35
        if f > 0.85 or any(w in name for w in ["tuxedo", "ballgown", "sherwani"]):
            score -= 0.35

    # Predefined multi-occasion & upload-evaluation calibration
    if canon_occ in occ_prof["explicit_whitelist"]:
        score = max(score + 0.14, 0.84)
        ev_data = occ_prof["occasion_evals"].get(canon_occ)
        if isinstance(ev_data, dict) and ev_data.get("score") is not None:
            try:
                score = max(score, 0.78 + 0.20 * float(ev_data["score"]))
            except (TypeError, ValueError):
                pass
        # Mild specificity tie-breaker: specialist items lead on dedicated days so
        # versatile multi-occasion items stay available for cross-occasion rotation.
        v_count = occ_prof["versatility_count"]
        if v_count == 1:
            score += 0.025
        elif v_count >= 3:
            score -= 0.005 * min(4, v_count - 2)
    elif canon_occ in occ_prof["all_exact_occasions"]:
        score = max(score + 0.10, 0.78)
    elif canon_occ in occ_prof["possible_occasions"]:
        score = max(min(score + 0.05, 0.80), 0.68)

    return max(0.05, min(0.99, round(score, 4)))


# -------------------------------------------------------------------------
# RecommendationService
# -------------------------------------------------------------------------

class RecommendationService:
    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)
        self.wardrobe_repo = WardrobeRepository(db)
        self.outfit_repo = OutfitRepository(db)
        self.rec_repo = RecommendationRepository(db)
        self.calendar_repo = CalendarRepository(db)
        self.personalization_service = PersonalizationService(db)

    @staticmethod
    def _occasion_gap_suggestions(target_occasion: str, missing_slots: Optional[List[str]] = None) -> List[str]:
        """Return occasion-appropriate clothing type suggestions for WARDROBE_GAP responses."""
        occ_l = (target_occasion or "").lower()
        if any(k in occ_l for k in ("gym", "workout", "sport", "fitness", "athletic", "running")):
            base = ["performance t-shirt", "athletic shorts or joggers", "training sneakers"]
        elif any(k in occ_l for k in ("wedding", "festive", "traditional", "ceremony", "ethnic")):
            base = ["ethnic kurta or saree", "festive formal attire", "traditional footwear"]
        elif any(k in occ_l for k in ("office", "work", "business", "interview", "formal", "gala", "presentation")):
            base = ["formal shirt", "tailored trousers", "blazer", "dress shoes"]
        elif any(k in occ_l for k in ("party", "date", "dinner")):
            base = ["smart button-down or blouse", "dark trousers or evening dress", "loafers or dress shoes"]
        else:
            base = ["casual shirt or t-shirt", "jeans or chinos", "everyday sneakers"]

        if missing_slots == ["bottom"]:
            return [s for s in base if any(k in s for k in ("trouser", "jean", "chino", "short", "jogger", "bottom", "attire"))] or base
        if missing_slots == ["top"]:
            return [s for s in base if any(k in s for k in ("shirt", "top", "blouse", "kurta", "blazer", "attire"))] or base
        return base

    def _build_wardrobe_gap_recommendation(
        self,
        *,
        user_id: UUID,
        target_occasion: str,
        target_season: str,
        target_date: date,
        msg: str,
        action_type: str,
        filter_counts: Dict[str, Any],
        laundry_service: LaundryService,
        temp: float,
        feels_like: float,
        humidity: float,
        condition: str,
        rain_prob: float,
        weather_available: bool,
        weather: Dict[str, Any],
        weather_status: Dict[str, Any],
        raw_wardrobe: List[Clothing],
        eligible_wardrobe: List[Clothing],
        daily_sug_service: Any,
        missing_clothing_slots: Optional[List[str]] = None,
        earliest_str: str = "",
    ) -> Recommendation:
        """Build a standardized WARDROBE_GAP recommendation without fabricating items or IDs."""
        missing_slots = list(missing_clothing_slots or [])
        if not missing_slots:
            missing_slots = ["top", "bottom"]

        suggested_additions = self._occasion_gap_suggestions(target_occasion, missing_clothing_slots)
        partial_items = [
            {
                "id": str(it.id),
                "name": it.name,
                "category": it.category,
                "image_url": getattr(it, "image_url", None),
            }
            for it in (eligible_wardrobe or [])[:6]
            if getattr(it, "id", None) is not None
        ]
        filter_counts_serializable = {
            k: (v.isoformat() if isinstance(v, date) else v)
            for k, v in filter_counts.items()
        }

        empty_rec = Recommendation(
            id=uuid.uuid4(),
            user_id=user_id,
            outfit_id=None,
            temperature=temp if weather_available else None,
            feels_like_temperature=feels_like if weather_available else None,
            humidity=float(humidity) if weather_available else None,
            weather_condition=condition if weather_available else None,
            rain_probability=float(rain_prob) if weather_available else None,
            occasion=target_occasion,
            season=target_season,
            recommendation_score=0.0,
            shown_to_user=False,
        )
        empty_rec.status = "no_items"
        empty_rec.can_wear = False
        empty_rec.missing_slots = missing_clothing_slots or None
        empty_rec.empty_reason = {
            "status": "WARDROBE_GAP",
            "requested_occasion": target_occasion,
            "missing_categories": missing_slots,
            "reason": msg,
            "suggested_additions": suggested_additions,
            "partial_items": partial_items,
            "message": msg,
            "action": action_type,
            "earliest_return": earliest_str,
            "missing_slots": missing_clothing_slots or [],
            "filter_counts": filter_counts_serializable,
        }
        empty_rec.filter_counts = filter_counts_serializable
        empty_rec._custom_reasons = [msg]
        empty_rec._custom_context = {
            "occasion": target_occasion,
            "reasons": [msg],
            "status": "no_items",
            "recommendation_status": "WARDROBE_GAP",
            "fallback_level": "wardrobe_gap",
            "empty_reason": empty_rec.empty_reason,
            "wardrobe_gap": empty_rec.empty_reason,
            "weather_available": weather_available,
        }
        empty_rec._custom_reasoning = {
            "compatibility": 0.0,
            "occasion": target_occasion,
            "ml_active": False,
            "ml_model_version": "unavailable",
        }

        try:
            empty_rec.weather_suggestions = daily_sug_service.generate_weather_essentials(
                weather=weather if weather_available else None,
                user_wardrobe=eligible_wardrobe or (raw_wardrobe or []),
                outfit_items=[],
            )
        except Exception:
            empty_rec.weather_suggestions = []

        try:
            gap_prod = daily_sug_service.get_contextual_gaps_and_products(
                user_id=user_id,
                target_occasion=target_occasion,
                gap_warning=msg,
            )
            empty_rec.wardrobe_gaps = gap_prod["wardrobe_gaps"]
            empty_rec.discover_products = gap_prod["discover_products"]
            empty_rec.product_discovery_status = gap_prod["product_discovery_status"]
        except Exception:
            empty_rec.wardrobe_gaps = [{
                "occasion": target_occasion,
                "missing_categories": missing_slots,
                "reason": msg,
                "suggested_additions": suggested_additions,
            }]
            empty_rec.discover_products = []
            empty_rec.product_discovery_status = None

        empty_rec.weather_status = weather_status
        empty_rec.model_diagnostics = {"outfit_ranker": extratrees_ranker_service.health()}

        laundry_service.repo.save_daily_recommendation(
            user_id=user_id,
            rec_date=target_date,
            occasion=target_occasion,
            item_ids=[],
            status="no_items",
            empty_reason=empty_rec.empty_reason,
            regenerate_counter=0,
        )
        logger.warning(
            "[RecPipeline:WardrobeGap] user_id=%s occasion=%s missing_categories=%s partial_items=%d reason=%s",
            user_id,
            target_occasion,
            missing_slots,
            len(partial_items),
            msg,
        )
        return empty_rec

    def _filter_wardrobe_for_occasion(
        self,
        *,
        raw_wardrobe: List[Clothing],
        target_date: date,
        laundry_service: LaundryService,
        laundry_settings: Any,
        eval_occasion: str,
        eval_prof: Dict[str, Any],
        requested_disallowed: Set[str],
        temp: float,
        rain_prob: float,
        wardrobe_group: Optional[str] = None,
        include_luxury: bool = False,
        formality_margin: float = 0.15,
        allow_possibly_suitable: bool = False,
    ) -> Tuple[List[Clothing], Dict[str, Any], Dict[str, List[Clothing]], bool]:
        """Filter raw_wardrobe for a target or related occasion and bucketize eligible items."""
        from app.core.taxonomy import extract_garment_occasion_profile, normalize_occasion as _norm_occ

        filter_counts: Dict[str, Any] = {
            "pending_review": 0,
            "not_accepted": 0,
            "in_laundry": 0,
            "unavailable": 0,
            "category_mismatch": 0,
            "formality_mismatch": 0,
            "weather_rule": 0,
            "earliest_laundry_return": None,
        }
        eligible_wardrobe: List[Clothing] = []
        target_occ_def = _norm_occ(eval_occasion)
        canon_target_occ = target_occ_def.id if target_occ_def else eval_occasion.lower().strip()

        for item in (raw_wardrobe or []):
            if getattr(item, "review_required", False):
                filter_counts["pending_review"] += 1
                continue

            if getattr(item, "processing_status", "completed") in (
                "queued", "processing", "ready_for_review", "manual_review_required", "failed"
            ):
                filter_counts["not_accepted"] += 1
                continue

            is_avail, avail_reason, avail_from = laundry_service.is_available(item, target_date, laundry_settings)
            if not is_avail:
                if avail_reason == "in_laundry":
                    filter_counts["in_laundry"] += 1
                    if avail_from and (
                        filter_counts["earliest_laundry_return"] is None or avail_from < filter_counts["earliest_laundry_return"]
                    ):
                        filter_counts["earliest_laundry_return"] = avail_from
                else:
                    filter_counts["unavailable"] += 1
                continue

            if wardrobe_group:
                wg = wardrobe_group.lower().strip()
                if wg == "luxury_vault":
                    if not bool(getattr(item, "is_vault_item", False)):
                        filter_counts["category_mismatch"] += 1
                        continue
                elif wg == "daily_rotation":
                    if bool(getattr(item, "is_vault_item", False)):
                        filter_counts["category_mismatch"] += 1
                        continue
                else:
                    item_groups = [g.lower() for g in getattr(item, "wardrobe_groups", [])]
                    if wg not in item_groups:
                        continue

            if getattr(item, "reserved_status", "available") in ("reserved", "in_care"):
                filter_counts["unavailable"] += 1
                continue

            is_special = (
                bool(getattr(item, "is_vault_item", False))
                or (getattr(item, "wear_tier", "daily") == "luxury_special")
                or getattr(item, "is_luxury", False)
            )
            is_vault_scope = (wardrobe_group or "").lower().strip() == "luxury_vault"
            is_daily_scope = (
                (wardrobe_group or "").lower().strip() == "daily_rotation"
                or eval_prof["target_formality"] < 0.85
            )
            # Luxury / Occasion Vault garments must NEVER be used in daily recommendations
            if is_special and not is_vault_scope and not include_luxury and is_daily_scope:
                filter_counts["category_mismatch"] += 1
                continue

            occ_profile = extract_garment_occasion_profile(item)
            spec_rest = getattr(item, "special_use_restriction", "none")
            if spec_rest == "special_occasions_only":
                if eval_prof["target_formality"] < 0.75 and not include_luxury:
                    filter_counts["category_mismatch"] += 1
                    continue
            elif spec_rest == "custom_occasions_only":
                suit_occs_raw = [s.lower() for s in (getattr(item, "suitable_occasions", []) or [])]
                if not suit_occs_raw:
                    suit_occs_raw = sorted(occ_profile["all_exact_occasions"])
                if suit_occs_raw and canon_target_occ not in suit_occs_raw and not any(k in eval_occasion.lower() for k in suit_occs_raw) and not include_luxury:
                    filter_counts["category_mismatch"] += 1
                    continue

            suit_occs = occ_profile["explicit_whitelist"]
            possible_occs = occ_profile["possible_occasions"]
            if suit_occs and not include_luxury:
                in_exact = canon_target_occ in suit_occs or any(
                    k in eval_occasion.lower() or eval_occasion.lower() in k for k in suit_occs
                )
                in_possible = allow_possibly_suitable and (canon_target_occ in possible_occs)
                if not in_exact and not in_possible:
                    filter_counts["category_mismatch"] += 1
                    continue

            is_occ_eligible, _ = is_garment_eligible_for_occasion(
                item,
                eval_occasion,
                allow_possibly_suitable=allow_possibly_suitable,
            )
            if not is_occ_eligible:
                filter_counts["category_mismatch"] += 1
                continue

            c_type = classify_garment(item)
            cat_name = (item.category or "").lower()
            subcat_name = (item.subcategory or "").lower()
            disallowed = eval_prof.get("disallowed_categories", set()) | requested_disallowed
            if c_type in disallowed or any(d in cat_name or d in subcat_name for d in disallowed):
                filter_counts["category_mismatch"] += 1
                continue

            item_form = getattr(item, "formality", None)
            if item_form is not None:
                if item_form < eval_prof["min_formality"] - formality_margin or item_form > eval_prof["max_formality"] + formality_margin:
                    if c_type not in eval_prof.get("preferred_categories", set()):
                        filter_counts["formality_mismatch"] += 1
                        continue

            if rain_prob > 40 and c_type == "footwear":
                if any(k in subcat_name or k in (item.name or "").lower() for k in ["sandal", "flip_flop", "slider", "open"]):
                    filter_counts["weather_rule"] += 1
                    continue
            if temp < 15 and c_type == "western_bottom":
                is_active_occasion = any(k in (eval_occasion or "").lower() for k in ["gym", "sport", "workout", "athletic", "fitness"])
                if ("short" in subcat_name or "short" in (item.name or "").lower()) and not is_active_occasion:
                    filter_counts["weather_rule"] += 1
                    continue

            eligible_wardrobe.append(item)

        buckets: Dict[str, List[Clothing]] = {
            "western_top": [],
            "western_bottom": [],
            "western_dress": [],
            "outerwear": [],
            "indian_saree": [],
            "indian_blouse": [],
            "indian_kurta": [],
            "indian_kurti": [],
            "indian_bottom": [],
            "indian_lehenga": [],
            "indian_dupatta": [],
            "indian_sherwani": [],
            "footwear": [],
            "accessory": [],
        }
        for item in eligible_wardrobe:
            c_type = classify_garment(item)
            if c_type in buckets:
                buckets[c_type].append(item)

        any_archetype_possible = any([
            bool(buckets["western_top"] and buckets["western_bottom"]),
            bool(buckets["western_dress"]),
            bool(buckets["indian_saree"]),
            bool(buckets["indian_kurta"] and (buckets["indian_bottom"] or buckets["western_bottom"])),
            bool(buckets["indian_kurti"] and (buckets["indian_bottom"] or buckets["western_bottom"])),
            bool(buckets["indian_lehenga"]),
            bool(buckets["indian_sherwani"] and (buckets["indian_bottom"] or buckets["western_bottom"])),
        ])
        return eligible_wardrobe, filter_counts, buckets, any_archetype_possible

    # ---------------------------------------------------------------------
    # Wardrobe-Based AI Outfit Recommendation Generator
    # ---------------------------------------------------------------------
    async def generate_recommendations(
        self,
        user_id: UUID,
        calendar_event_id: Optional[UUID] = None,
        recommendation_mode: str = "general",
        occasion: Optional[str] = None,
        custom_occasion: Optional[str] = None,
        target_date: Optional[date] = None,
        target_time: Optional[str] = None,
        location_context: Optional[str] = None,
        dress_code: Optional[str] = None,
        weather_preference: str = "automatic",
        additional_context: Optional[str] = None,
        excluded_item_ids: Optional[List[UUID]] = None,
        preferred_item_ids: Optional[List[UUID]] = None,
        outfit_preference: Optional[str] = "any",
        formality: Optional[float] = None,
        preferred_colors: Optional[List[str]] = None,
        avoided_colors: Optional[List[str]] = None,
        specific_clothing_id: Optional[UUID] = None,
        limit: int = 1,
        city: str = "New York",
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        item_ids_worn_yesterday: Optional[Set[UUID]] = None,
        force_regenerate: bool = False,
        include_luxury: bool = False,
        attendee_role: str = "guest",
        wardrobe_group: Optional[str] = None,
        persist_recommendations: bool = True,
        preloaded_context: Optional[Dict[str, Any]] = None,
        history_window_days: Optional[int] = None,
        mark_shown_on_create: bool = True,
    ) -> List[Recommendation]:
        """
        Wardrobe-Based AI Outfit Recommendation Engine.
        Supports three flexible paths:
        - Path A: Calendar-assisted recommendations (optional calendar_event_id with user occasion override).
        - Path B: Manual occasion-based recommendations (13 controlled occasions, date, context).
        - Path C: General outfit recommendations (frictionless 'Suggest an outfit for me').
        
        Guaranteed properties:
        - Recommends ONLY actual user clothing items (no mocks).
        - Footwear is optional when absent from the wardrobe.
        - Weather is optional and gracefully handles offline/ignored mode.
        - Strict user isolation.
        """
        # 1. MODE & CONTEXT RESOLUTION (Calendar is OPTIONAL, Event Awareness Enforced)
        from app.services.event_classifier_service import EventClassifierService
        from app.models.wear_history import WearHistory
        from datetime import timedelta

        pre_ctx = preloaded_context or {}
        event: Optional[CalendarEvent] = None
        event_notes = ""
        target_date = target_date or date.today()

        pre_sentiment = pre_ctx.get("pre_resolved_sentiment")
        day_events: List[Any] = list(pre_ctx.get("preloaded_day_events") or []) if pre_sentiment else []
        if pre_sentiment:
            if calendar_event_id and day_events:
                event = next((e for e in day_events if getattr(e, "id", None) == calendar_event_id), day_events[0])
                event_notes = getattr(event, "notes", None) or ""
            day_event_context = EventClassifierService.resolve_day_events(day_events)
            cal_sentiment = pre_sentiment
        else:
            if calendar_event_id:
                event = self.calendar_repo.get_by_id(calendar_event_id, user_id=user_id)
                if not event or event.user_id != user_id:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Specified calendar event was not found or does not belong to you.",
                    )
                target_date = event.event_date or target_date
                location_context = location_context or getattr(event, "location", None)
                event_notes = event.notes or ""
                day_events = [event]
            elif recommendation_mode == "calendar":
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Calendar event ID is required when recommendation_mode is 'calendar'.",
                )
            else:
                # Query scheduled calendar events only when Google Calendar is connected (or manual TailorBird events)
                try:
                    from app.services.google_calendar_service import GoogleCalendarService
                    gcal_conn = GoogleCalendarService(self.db)._get_connection_record(user_id)
                    gcal_connected = bool(gcal_conn and getattr(gcal_conn, "is_connected", False))
                except Exception:
                    gcal_connected = False

                try:
                    raw_events = self.calendar_repo.list_for_user(
                        user_id=user_id,
                        start_date=target_date,
                        end_date=target_date,
                        limit=10,
                    )
                    day_events = list(raw_events or [])
                except Exception:
                    day_events = []

            # Multi-event resolution & RAG Calendar Sentiment Analysis
            from app.services.calendar_sentiment_service import CalendarSentimentService

            day_event_context = EventClassifierService.resolve_day_events(day_events)
            use_cal_llm = bool(
                (calendar_event_id or (day_events and not any(getattr(e, "occasion", None) for e in day_events)))
                and locals().get("gcal_connected", False)
            )
            cal_sentiment = CalendarSentimentService(self.db).analyze_day_events(day_events, use_llm=use_cal_llm)
        if cal_sentiment.get("has_calendar_plan"):
            target_event_category = day_event_context["category"]
            target_event_tone = cal_sentiment.get("sentiment") or day_event_context["tone"]
            target_event_dress_code = dress_code or cal_sentiment.get("dress_code") or day_event_context["dress_code"]
            target_event_formality = formality if formality is not None else cal_sentiment.get("formality", day_event_context["formality"])
            event_rationale = cal_sentiment.get("rationale") or day_event_context["rationale"]
        else:
            target_event_category = day_event_context["category"]
            target_event_tone = day_event_context["tone"]
            target_event_dress_code = dress_code or day_event_context["dress_code"]
            target_event_formality = formality if formality is not None else day_event_context["formality"]
            event_rationale = day_event_context["rationale"]

        # -----------------------------------------------------------------
        # CONTEXT PRIORITY RESOLUTION:
        # 1. Explicit non-default user occasion override
        # 2. RAG Calendar Sentiment occasional match (when day has calendar plan)
        # 3. User styling preferences & Weekly routine
        # 4. Lifestyle & occupation / Default "Everyday"
        # -----------------------------------------------------------------
        user_pref = pre_ctx["user_pref"] if "user_pref" in pre_ctx else self.user_repo.get_preferences(user_id)
        weekday_name = target_date.strftime("%A") if target_date else datetime.now().strftime("%A")

        routine_entry = None
        if user_pref and user_pref.weekly_routine:
            for r in user_pref.weekly_routine:
                if isinstance(r, dict) and r.get("day", "").lower() == weekday_name.lower():
                    routine_entry = r
                    break

        lifestyle = user_pref.lifestyle_occupation if user_pref else {}
        occupation = (lifestyle.get("occupation") or "").lower() if isinstance(lifestyle, dict) else ""

        occ_clean = str(occasion or "").strip()
        is_default_or_empty_occ = occ_clean.lower() in ("", "general", "everyday", "casual daily")
        has_explicit_occasion = bool(occ_clean and not is_default_or_empty_occ)

        from app.core.taxonomy import normalize_occasion

        if cal_sentiment.get("has_calendar_plan") and (recommendation_mode == "calendar" or is_default_or_empty_occ) and cal_sentiment.get("occasion"):
            target_occasion = cal_sentiment["occasion"]
        elif has_explicit_occasion:
            if occ_clean in ("Custom occasion", "Custom") or custom_occasion:
                target_occasion = custom_occasion or "Custom occasion"
            else:
                canon_def = normalize_occasion(occ_clean)
                if not canon_def:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Unsupported occasion: '{occasion}'. Please select a valid occasion from the supported taxonomy.",
                    )
                target_occasion = canon_def.display_name
        elif event and event.occasion:
            canon_def = normalize_occasion(event.occasion)
            target_occasion = canon_def.display_name if canon_def else event.occasion
        elif day_events and target_event_category != "other":
            canon_def = normalize_occasion(target_event_category)
            target_occasion = canon_def.display_name if canon_def else target_event_category.replace("_", " ").title()
        elif routine_entry:
            act = routine_entry.get("activity", "")
            dc = routine_entry.get("dress_code", "")
            if act in ("Work", "Office"):
                target_occasion = "Office"
            elif act in ("College", "Study"):
                target_occasion = "College"
            elif act in ("Gym", "Sports", "Workout"):
                target_occasion = "Gym"
            elif act in ("Outing", "Party"):
                target_occasion = "Casual Outing"
            elif dc:
                canon_dc = normalize_occasion(dc)
                target_occasion = canon_dc.display_name if canon_dc else dc
            else:
                target_occasion = "Everyday"
            if dc and not target_event_dress_code:
                target_event_dress_code = dc
        elif occupation:
            if occupation == "student":
                target_occasion = "College"
            elif occupation in ("working_professional", "freelancer"):
                target_occasion = "Office"
            else:
                target_occasion = "Everyday"
        else:
            target_occasion = "Everyday"

        # Align event classifier parameters with resolved target occasion
        occ_lower = target_occasion.lower()
        if any(k in occ_lower for k in ["gym", "sport", "workout", "athletic"]):
            target_event_category = "sports_fitness"
            target_event_dress_code = target_event_dress_code or "athletic"
            target_event_formality = 0.15 if formality is None else formality
        elif any(k in occ_lower for k in ["business meeting", "interview"]):
            target_event_category = "business_meeting"
            target_event_dress_code = target_event_dress_code or "formal"
            target_event_formality = 0.85 if formality is None else formality
        elif any(k in occ_lower for k in ["office", "work", "presentation"]):
            target_event_category = "work_office"
            target_event_dress_code = target_event_dress_code or "smart_casual"
            target_event_formality = 0.75 if formality is None else formality
        elif any(k in occ_lower for k in ["wedding"]):
            target_event_category = "wedding"
            target_event_dress_code = target_event_dress_code or "festive"
            target_event_formality = 0.95 if formality is None else formality
        elif any(k in occ_lower for k in ["festival", "festive"]):
            target_event_category = "festival"
            target_event_dress_code = target_event_dress_code or "festive"
            target_event_formality = 0.90 if formality is None else formality
        elif any(k in occ_lower for k in ["party"]):
            target_event_category = "party_nightlife"
            target_event_dress_code = target_event_dress_code or "party"
            target_event_formality = 0.70 if formality is None else formality
        elif any(k in occ_lower for k in ["date"]):
            target_event_category = "date_romantic"
            target_event_dress_code = target_event_dress_code or "smart_casual"
            target_event_formality = 0.65 if formality is None else formality
        elif any(k in occ_lower for k in ["formal event", "black tie", "gala"]):
            target_event_category = "formal_event"
            target_event_dress_code = target_event_dress_code or "black_tie"
            target_event_formality = 0.95 if formality is None else formality
        elif any(k in occ_lower for k in ["travel"]):
            target_event_category = "travel_trip"
            target_event_dress_code = target_event_dress_code or "comfortable_casual"
            target_event_formality = 0.40 if formality is None else formality
        elif any(k in occ_lower for k in ["college"]):
            target_event_category = "college_campus"
            target_event_dress_code = target_event_dress_code or "casual"
            target_event_formality = 0.35 if formality is None else formality
        elif any(k in occ_lower for k in ["casual outing", "family"]):
            target_event_category = "casual_outing"
            target_event_dress_code = target_event_dress_code or "casual"
            target_event_formality = 0.45 if formality is None else formality
        else:
            target_event_category = "casual_daily"
            target_event_dress_code = target_event_dress_code or "casual"
            target_event_formality = 0.40 if formality is None else formality

        # 1. CONTEXT RESOLUTION & LAUNDRY LAZY RETURNS
        laundry_service = LaundryService(self.db)
        if not pre_ctx.get("skip_lazy_returns"):
            laundry_service.apply_lazy_returns(user_id, target_date)
        laundry_settings = pre_ctx.get("laundry_settings") or laundry_service.get_settings(user_id)
        occasion_prof = get_occasion_profile(target_occasion)

        # Check for unexpired cached daily suggestion matching current wardrobe fingerprint
        wardrobe_fp = pre_ctx.get("wardrobe_fp") or compute_wardrobe_fingerprint(self.db, user_id)
        if not force_regenerate and not pre_ctx.get("skip_active_cache_check") and limit == 1 and not preferred_item_ids and not excluded_item_ids and not specific_clothing_id and not include_luxury and not wardrobe_group:
            active_rec = self.get_active_recommendation(
                user_id=user_id,
                occasion=target_occasion,
                target_date=target_date,
                calendar_event_id=calendar_event_id,
                wardrobe_fingerprint=wardrobe_fp,
            )
            if active_rec:
                if mark_shown_on_create and getattr(active_rec, "shown_to_user", None) is False and getattr(active_rec, "id", None):
                    try:
                        self.rec_repo.mark_shown(active_rec.id, user_id)
                        active_rec.shown_to_user = True
                    except Exception:
                        pass
                return [active_rec]

        # 2. WEATHER CALIBRATION (Step 1)
        weather_available = False
        weather_status: Dict[str, Any] = {"available": False, "city": city, "status": "unavailable"}

        if weather_preference == "ignore":
            temp = 22.0
            feels_like = 22.0
            humidity = 50
            rain_prob = 0
            wind_speed = 5.0
            condition = "Ignored"
            target_season = "All-Season"
            weather_available = False
            weather = {
                "available": False,
                "city": city,
                "temp": None,
                "feels_like": None,
                "humidity": None,
                "rain_probability": None,
                "wind_speed": None,
                "condition": None,
                "weather_ignored": True,
            }
            weather_status = {"available": False, "city": city, "status": "ignored"}
        elif not pre_ctx.get("weather_data") and not (city and str(city).strip()) and (latitude is None or longitude is None):
            temp = 22.0
            feels_like = 22.0
            humidity = 50
            rain_prob = 0
            wind_speed = 0.0
            condition = ""
            target_season = "All-Season"
            weather_available = False
            weather = {
                "available": False,
                "city": None,
                "status": "location_required",
            }
            weather_status = {
                "available": False,
                "city": None,
                "status": "location_required",
                "message": "Turn on location or select a city for weather-based outfit predictions.",
            }
        else:
            try:
                if pre_ctx.get("weather_data"):
                    weather = dict(pre_ctx["weather_data"])
                else:
                    weather = await weather_service.get_current_weather(
                        city=city,
                        latitude=latitude,
                        longitude=longitude,
                    )
                temp = float(weather.get("temp", 22.0))
                feels_like = float(weather.get("feels_like", temp))
                humidity = int(weather.get("humidity", 50))
                rain_prob = int(weather.get("rain_probability", 0))
                wind_speed = float(weather.get("wind_speed", 0.0))
                condition = weather.get("condition", "Clear")
                weather["available"] = True
                weather_available = True

                from app.services.weather_profile_service import build_daily_weather_profile
                has_outdoor = any(
                    k in (target_occasion or "").lower()
                    for k in ("outing", "travel", "sport", "walk", "outdoor", "festival")
                )
                w_profile = build_daily_weather_profile(
                    weather,
                    target_date=target_date,
                    activity_window=(6, 22),
                    has_outdoor_activity=has_outdoor,
                )
                if w_profile.representative_temp is not None:
                    feels_like = float(w_profile.representative_temp)
                if w_profile.max_rain_probability is not None:
                    rain_prob = int(w_profile.max_rain_probability)
                weather["weather_profile"] = w_profile.to_dict()

                weather_status = {
                    "available": True,
                    "city": weather.get("city", city),
                    "temp": temp,
                    "feels_like": feels_like,
                    "humidity": humidity,
                    "condition": condition,
                    "icon": weather.get("icon"),
                    "uv_index": weather.get("uv_index"),
                    "high_temp": weather.get("high_temp"),
                    "low_temp": weather.get("low_temp"),
                    "rain_probability": rain_prob,
                    "wind_speed": wind_speed,
                    "is_rainy": bool(w_profile.umbrella_action == "recommended" or w_profile.rainwear_action == "recommended"),
                    "is_cloudy": bool(weather.get("is_cloudy", False)),
                    "weather_profile": weather["weather_profile"],
                    "is_sunny": bool(weather.get("is_sunny", False)),
                    "status": "live",
                }
            except Exception as w_err:
                logger.warning(f"[RecommendationService] Live weather unavailable for {city}: {w_err}")
                # Do NOT fabricate weather data or show fake weather suggestions;
                # use neutral season/scoring defaults internally so outfit generation is never blocked.
                temp = 22.0
                feels_like = 22.0
                humidity = 50
                rain_prob = 0
                wind_speed = 0.0
                condition = ""
                weather_available = False
                weather = {
                    "available": False,
                    "city": city,
                    "status": "unavailable",
                }
                weather_status = {
                    "available": False,
                    "city": city,
                    "status": "unavailable",
                    "message": "Live weather data is currently unavailable; outfit generated without weather additions.",
                }

            if weather_available:
                if temp >= 25.0:
                    target_season = "Summer"
                elif temp <= 12.0:
                    target_season = "Winter"
                elif temp <= 18.0:
                    target_season = "Autumn"
                else:
                    target_season = "Spring"
            else:
                target_season = "All-Season"

        # Query wear history in the past 14 days for repetition avoidance (eager-load outfit items)
        from sqlalchemy.orm import joinedload
        from app.services.rotation_policy_service import (
            compute_outfit_fingerprint,
            evaluate_candidate_rotation,
            is_small_wardrobe,
        )

        cutoff_date = datetime.now(timezone.utc) - timedelta(days=14)
        if "recent_wears" in pre_ctx:
            recent_wears = pre_ctx["recent_wears"] or []
        else:
            recent_wears = []
            try:
                recent_wears = (
                    self.db.query(WearHistory)
                    .options(joinedload(WearHistory.outfit).joinedload(Outfit.clothing_items))
                    .filter(
                        WearHistory.user_id == user_id,
                        WearHistory.worn_at >= cutoff_date,
                    )
                    .all()
                )
            except Exception as we_err:
                logger.warning(f"Could not load wear history: {we_err}")

        outfit_ids_worn_yesterday = set()
        outfit_ids_worn_2_3_days = set()
        item_ids_worn_yesterday_set = set(item_ids_worn_yesterday) if item_ids_worn_yesterday else set()
        worn_items_by_date: Dict[date, Set[UUID]] = {}
        worn_fingerprints_by_date: Dict[date, Set[str]] = {}

        for w in recent_wears:
            if not w.worn_at:
                continue
            w_date = w.worn_at.date()
            days_ago = (target_date - w_date).days
            if w.outfit and w.outfit.clothing_items:
                w_item_ids = {ci.id for ci in w.outfit.clothing_items}
                worn_items_by_date.setdefault(w_date, set()).update(w_item_ids)
                fp = compute_outfit_fingerprint(w.outfit.clothing_items)
                if fp:
                    worn_fingerprints_by_date.setdefault(w_date, set()).add(fp)
                if days_ago == 1:
                    item_ids_worn_yesterday_set.update(w_item_ids)
            if days_ago == 1 and w.outfit_id:
                outfit_ids_worn_yesterday.add(w.outfit_id)
            elif 2 <= days_ago <= 3 and w.outfit_id:
                outfit_ids_worn_2_3_days.add(w.outfit_id)

        item_ids_worn_yesterday = item_ids_worn_yesterday_set

        planned_items_by_date: Dict[date, Set[UUID]] = pre_ctx.get("planned_items_by_date") or {}
        planned_fingerprints_by_date: Dict[date, Set[str]] = pre_ctx.get("planned_fingerprints_by_date") or {}
        if not pre_ctx.get("skip_weekly_plan_check") and not planned_items_by_date:
            try:
                from app.repositories.weekly_plan_repository import WeeklyPlanRepository
                wk_start = target_date - timedelta(days=target_date.weekday())
                wk_plan = WeeklyPlanRepository(self.db).get_by_week(user_id, wk_start)
                if wk_plan and wk_plan.days:
                    for d in wk_plan.days:
                        if (
                            d.plan_date != target_date
                            and getattr(d, "status", None) not in ("rejected", "needs_manual_selection")
                            and d.outfit
                            and d.outfit.clothing_items
                        ):
                            d_ids = {ci.id for ci in d.outfit.clothing_items}
                            planned_items_by_date.setdefault(d.plan_date, set()).update(d_ids)
                            fp = compute_outfit_fingerprint(d.outfit.clothing_items)
                            if fp:
                                planned_fingerprints_by_date.setdefault(d.plan_date, set()).add(fp)
            except Exception:
                pass

        # 3. WARDROBE RETRIEVAL & STEP 2 HARD FILTERS (with removal counters & Case C related-occasion fallback)
        raw_wardrobe = pre_ctx["raw_wardrobe"] if "raw_wardrobe" in pre_ctx else self.wardrobe_repo.list_for_user(user_id, limit=300)
        from app.core.taxonomy import build_cached_occasion_profiles, clear_cached_occasion_profiles

        owns_occ_cache = not bool(pre_ctx.get("preloaded_occ_profiles"))
        if owns_occ_cache:
            build_cached_occasion_profiles(raw_wardrobe)

        owns_worn_cache = not bool(pre_ctx.get("preloaded_last_worn_resolved"))
        if owns_worn_cache:
            from app.services.rotation_policy_service import preload_last_worn_cache
            preload_last_worn_cache(raw_wardrobe, recent_wears)

        try:
            return await self._execute_recommendation_pipeline(
                user_id=user_id,
                calendar_event_id=calendar_event_id,
                recommendation_mode=recommendation_mode,
                occasion=occasion,
                custom_occasion=custom_occasion,
                target_date=target_date,
                weather_preference=weather_preference,
                additional_context=additional_context,
                excluded_item_ids=excluded_item_ids,
                preferred_item_ids=preferred_item_ids,
                outfit_preference=outfit_preference,
                formality=formality,
                dress_code=dress_code,
                preferred_colors=preferred_colors,
                avoided_colors=avoided_colors,
                specific_clothing_id=specific_clothing_id,
                limit=limit,
                city=city,
                force_regenerate=force_regenerate,
                history_window_days=history_window_days,
                include_luxury=include_luxury,
                attendee_role=attendee_role,
                wardrobe_group=wardrobe_group,
                persist_recommendations=persist_recommendations,
                mark_shown_on_create=mark_shown_on_create,
                pre_ctx=pre_ctx,
                laundry_service=laundry_service,
                laundry_settings=laundry_settings,
                target_occasion=target_occasion,
                occasion_prof=occasion_prof,
                wardrobe_fp=wardrobe_fp,
                temp=temp,
                feels_like=feels_like,
                humidity=humidity,
                rain_prob=rain_prob,
                wind_speed=wind_speed,
                condition=condition,
                weather_available=weather_available,
                weather=weather,
                weather_status=weather_status,
                target_season=target_season,
                cal_sentiment=cal_sentiment,
                target_event_category=target_event_category,
                target_event_dress_code=target_event_dress_code,
                target_event_tone=target_event_tone,
                target_event_formality=target_event_formality,
                event_rationale=event_rationale,
                worn_items_by_date=worn_items_by_date,
                worn_fingerprints_by_date=worn_fingerprints_by_date,
                item_ids_worn_yesterday=item_ids_worn_yesterday,
                planned_items_by_date=planned_items_by_date,
                planned_fingerprints_by_date=planned_fingerprints_by_date,
                raw_wardrobe=raw_wardrobe,
            )
        finally:
            if owns_occ_cache:
                clear_cached_occasion_profiles(raw_wardrobe)
            if owns_worn_cache:
                from app.services.rotation_policy_service import clear_last_worn_cache
                clear_last_worn_cache(raw_wardrobe)

    async def _execute_recommendation_pipeline(
        self,
        *,
        user_id: UUID,
        calendar_event_id: Optional[UUID],
        recommendation_mode: str,
        occasion: Optional[str],
        custom_occasion: Optional[str],
        target_date: date,
        weather_preference: str,
        additional_context: Optional[str],
        excluded_item_ids: Optional[List[UUID]],
        preferred_item_ids: Optional[List[UUID]],
        outfit_preference: Optional[str],
        formality: Optional[str],
        dress_code: Optional[str],
        preferred_colors: Optional[List[str]],
        avoided_colors: Optional[List[str]],
        specific_clothing_id: Optional[UUID],
        limit: int,
        city: str,
        force_regenerate: bool,
        history_window_days: Optional[int],
        include_luxury: bool,
        attendee_role: str,
        wardrobe_group: Optional[str],
        persist_recommendations: bool,
        mark_shown_on_create: bool,
        pre_ctx: Dict[str, Any],
        laundry_service: LaundryService,
        laundry_settings: Any,
        target_occasion: str,
        occasion_prof: Dict[str, Any],
        wardrobe_fp: str,
        temp: float,
        feels_like: float,
        humidity: int,
        rain_prob: int,
        wind_speed: float,
        condition: str,
        weather_available: bool,
        weather: Dict[str, Any],
        weather_status: Dict[str, Any],
        target_season: str,
        cal_sentiment: Dict[str, Any],
        target_event_category: str,
        target_event_dress_code: str,
        target_event_tone: str,
        target_event_formality: float,
        event_rationale: str,
        worn_items_by_date: Dict[date, Set[UUID]],
        worn_fingerprints_by_date: Dict[date, Set[str]],
        item_ids_worn_yesterday: Set[UUID],
        planned_items_by_date: Dict[date, Set[UUID]],
        planned_fingerprints_by_date: Dict[date, Set[str]],
        raw_wardrobe: List[Clothing],
    ) -> List[Recommendation]:
        from app.services.event_classifier_service import EventClassifierService
        from app.services.rotation_policy_service import (
            compute_outfit_fingerprint,
            evaluate_candidate_rotation,
            is_small_wardrobe,
        )

        requested_disallowed = occasion_prof.get("disallowed_categories", set())

        eligible_wardrobe, filter_counts, buckets, any_archetype_possible = self._filter_wardrobe_for_occasion(
            raw_wardrobe=raw_wardrobe,
            target_date=target_date,
            laundry_service=laundry_service,
            laundry_settings=laundry_settings,
            eval_occasion=target_occasion,
            eval_prof=occasion_prof,
            requested_disallowed=requested_disallowed,
            temp=temp,
            rain_prob=rain_prob,
            wardrobe_group=wardrobe_group,
            include_luxury=include_luxury,
            formality_margin=0.15,
        )

        fallback_level = "exact"
        alternative_occasion_used: Optional[str] = None
        effective_eval_occasion = target_occasion

        # Case C: No exact occasion match -> first unlock borderline possibly_suitable items
        # for target_occasion, then search closely related occasions & adjacent formality.
        if (not eligible_wardrobe or not any_archetype_possible) and raw_wardrobe and not specific_clothing_id:
            all_blocked_by_status = (
                filter_counts["in_laundry"] + filter_counts["pending_review"] + filter_counts["not_accepted"]
            ) >= len(raw_wardrobe)
            if not all_blocked_by_status:
                poss_eligible, poss_counts, poss_buckets, poss_possible = self._filter_wardrobe_for_occasion(
                    raw_wardrobe=raw_wardrobe,
                    target_date=target_date,
                    laundry_service=laundry_service,
                    laundry_settings=laundry_settings,
                    eval_occasion=target_occasion,
                    eval_prof=occasion_prof,
                    requested_disallowed=requested_disallowed,
                    temp=temp,
                    rain_prob=rain_prob,
                    wardrobe_group=wardrobe_group,
                    include_luxury=include_luxury,
                    formality_margin=0.20,
                    allow_possibly_suitable=True,
                )
                if poss_eligible and poss_possible:
                    eligible_wardrobe = poss_eligible
                    buckets = poss_buckets
                    any_archetype_possible = True
                    fallback_level = "alternative_occasion"
                    alternative_occasion_used = f"{target_occasion} (smart match)"
                    effective_eval_occasion = target_occasion
                else:
                    from app.core.taxonomy import get_related_occasions, get_occasion_profile_dict
                    for rel_def in get_related_occasions(target_occasion):
                        rel_prof = get_occasion_profile_dict(rel_def.id)
                        rel_eligible, rel_counts, rel_buckets, rel_possible = self._filter_wardrobe_for_occasion(
                            raw_wardrobe=raw_wardrobe,
                            target_date=target_date,
                            laundry_service=laundry_service,
                            laundry_settings=laundry_settings,
                            eval_occasion=rel_def.display_name,
                            eval_prof=rel_prof,
                            requested_disallowed=requested_disallowed,
                            temp=temp,
                            rain_prob=rain_prob,
                            wardrobe_group=wardrobe_group,
                            include_luxury=include_luxury,
                            formality_margin=0.25,
                            allow_possibly_suitable=True,
                        )
                        if rel_eligible and rel_possible:
                            eligible_wardrobe = rel_eligible
                            buckets = rel_buckets
                            any_archetype_possible = True
                            fallback_level = "alternative_occasion"
                            alternative_occasion_used = rel_def.display_name
                            effective_eval_occasion = rel_def.display_name
                            logger.info(
                                "[RecPipeline:AlternativeOccasion] user_id=%s requested=%s fallback_occasion=%s matched_items=%d",
                                user_id,
                                target_occasion,
                                alternative_occasion_used,
                                len(eligible_wardrobe),
                            )
                            break

        logger.info(
            "[RecPipeline:Filter] user_id=%s occasion=%s wardrobe_count=%d eligible_count=%d fallback_level=%s any_archetype=%s",
            user_id,
            target_occasion,
            len(raw_wardrobe or []),
            len(eligible_wardrobe),
            fallback_level,
            any_archetype_possible,
        )

        # RULE 4.4a: NO ITEMS FOUND / LAYER 4 HONEST EMPTY STATE (Case D: WARDROBE_GAP)
        from app.services.daily_suggestions_service import DailySuggestionsService
        daily_sug_service = DailySuggestionsService(self.db)

        if not eligible_wardrobe or not any_archetype_possible:
            earliest_dt = filter_counts["earliest_laundry_return"]
            earliest_str = earliest_dt.strftime("%a") if isinstance(earliest_dt, date) else ""

            has_any_top = bool(buckets["western_top"] or buckets["indian_kurta"] or buckets["indian_kurti"])
            has_any_bottom = bool(buckets["western_bottom"] or buckets["indian_bottom"])
            missing_clothing_slots = []
            if not has_any_top and not bool(buckets["western_dress"]) and not bool(buckets["indian_saree"]) and not bool(buckets["indian_lehenga"]):
                missing_clothing_slots.append("top")
            if has_any_top and not has_any_bottom:
                missing_clothing_slots.append("bottom")

            if filter_counts["in_laundry"] > 0 and (not eligible_wardrobe or filter_counts["in_laundry"] >= len(eligible_wardrobe)):
                msg = f"All your {target_occasion} clothes are in laundry or unavailable."
                if earliest_str:
                    msg += f" Back on {earliest_str}."
                action_type = "laundry"
            elif filter_counts["pending_review"] > 0 and not eligible_wardrobe:
                msg = f"You have {filter_counts['pending_review']} items waiting for review."
                action_type = "review_pending"
            elif filter_counts["weather_rule"] > 0 and not eligible_wardrobe:
                msg = f"No clothes found for {target_occasion} suitable for current weather conditions."
                action_type = "weather"
            elif not raw_wardrobe:
                msg = (
                    "No suitable outfit is currently available from your wardrobe. "
                    "Add clothing items to your wardrobe to receive personalized recommendations."
                )
                action_type = "add_items"
            elif missing_clothing_slots == ["bottom"]:
                msg = "We couldn't create a complete outfit because your wardrobe does not contain an eligible bottom."
                action_type = "gap_analysis"
            elif missing_clothing_slots == ["top"]:
                msg = "We couldn't create a complete outfit because your wardrobe does not contain an eligible top or dress."
                action_type = "gap_analysis"
            else:
                msg = (
                    f"Your wardrobe currently lacks suitable {target_occasion.lower()} clothing for this occasion. "
                    "Consider adding matching pieces to complete this look."
                )
                action_type = "gap_analysis"

            return [
                self._build_wardrobe_gap_recommendation(
                    user_id=user_id,
                    target_occasion=target_occasion,
                    target_season=target_season,
                    target_date=target_date,
                    msg=msg,
                    action_type=action_type,
                    filter_counts=filter_counts,
                    laundry_service=laundry_service,
                    temp=temp,
                    feels_like=feels_like,
                    humidity=humidity,
                    condition=condition,
                    rain_prob=rain_prob,
                    weather_available=weather_available,
                    weather=weather,
                    weather_status=weather_status,
                    raw_wardrobe=raw_wardrobe or [],
                    eligible_wardrobe=eligible_wardrobe,
                    daily_sug_service=daily_sug_service,
                    missing_clothing_slots=missing_clothing_slots,
                    earliest_str=earliest_str,
                )
            ]

        from app.core.config import get_settings as _get_settings
        eff_window_days = (
            history_window_days
            if history_window_days is not None
            else getattr(_get_settings(), "RECOMMENDATION_HISTORY_WINDOW_DAYS", 7)
        )
        recent_recs = (
            pre_ctx["recent_recs"]
            if "recent_recs" in pre_ctx
            else self.rec_repo.get_recent_history_window(
                user_id=user_id,
                window_days=eff_window_days,
                reference_date=target_date,
                limit=100,
            )
        )
        items_by_id = {i.id: i for i in (raw_wardrobe or []) if getattr(i, "id", None)}
        history_ctx = _analyze_recommendation_history(
            recent_recs=recent_recs,
            reference_date=target_date,
            window_days=eff_window_days,
            force_include_target_date=(target_date if force_regenerate and not pre_ctx.get("skip_history_gate") else None),
            items_by_id=items_by_id,
        )

        # When explicitly regenerating today's daily suggestion, never repeat what is
        # currently displayed in DailyRecommendation, SuggestionCache, or today's WeeklyPlan.
        if force_regenerate and not pre_ctx.get("skip_history_gate"):
            from app.services.rotation_policy_service import (
                classify_rotation_role as _hist_role,
                compute_main_garments_fingerprint as _hist_main_fp,
            )

            def _record_active_daily_ids(raw_ids: List[Any]) -> None:
                uuids: List[UUID] = []
                for raw in (raw_ids or []):
                    try:
                        uuids.append(UUID(str(raw)))
                    except Exception:
                        pass
                if not uuids:
                    return
                matched_items = [items_by_id[u] for u in uuids if u in items_by_id]
                fp = compute_outfit_fingerprint(matched_items or uuids)
                if not fp or fp in history_ctx["shown_complete_fps"]:
                    return
                history_ctx["shown_complete_fps"].add(fp)
                history_ctx["shown_count"] += 1
                if matched_items:
                    mfp = _hist_main_fp(matched_items)
                    if mfp:
                        history_ctx["shown_main_combo_fps"].add(mfp)
                    for ci in matched_items:
                        c_role = _hist_role(ci)
                        if c_role != "accessory":
                            history_ctx["recent_item_rec_counts"][ci.id] = history_ctx["recent_item_rec_counts"].get(ci.id, 0) + 1
                            history_ctx["recent_item_rec_weights"][ci.id] = round(
                                history_ctx["recent_item_rec_weights"].get(ci.id, 0.0) + 1.0,
                                3,
                            )
                        if c_role == "footwear":
                            history_ctx.setdefault("yesterday_shown_shoe_ids", set()).add(ci.id)

            try:
                stored_daily = laundry_service.repo.get_daily_recommendation(user_id, target_date, target_occasion)
                if stored_daily and getattr(stored_daily, "status", None) != "no_items" and getattr(stored_daily, "item_ids", None):
                    _record_active_daily_ids(stored_daily.item_ids)
            except Exception:
                pass

            try:
                cached_entry = SuggestionCacheRepository(self.db).get_daily_suggestion(
                    user_id=user_id,
                    suggestion_date=target_date,
                    occasion=target_occasion,
                    expected_fingerprint=wardrobe_fp,
                    calendar_event_id=calendar_event_id,
                )
                if cached_entry and cached_entry.get("status") != "no_items" and cached_entry.get("item_ids"):
                    _record_active_daily_ids(cached_entry["item_ids"])
            except Exception:
                pass

            if not pre_ctx.get("skip_weekly_plan_check") and calendar_event_id is None:
                try:
                    from app.repositories.weekly_plan_repository import WeeklyPlanRepository
                    wk_start = target_date - timedelta(days=target_date.weekday())
                    wk_plan = WeeklyPlanRepository(self.db).get_by_week(user_id, wk_start)
                    if wk_plan and wk_plan.days:
                        plan_day = next((d for d in wk_plan.days if d.plan_date == target_date), None)
                        if plan_day and plan_day.outfit and plan_day.outfit.clothing_items and plan_day.status in ("planned", "accepted", "worn"):
                            _record_active_daily_ids([ci.id for ci in plan_day.outfit.clothing_items])
                except Exception:
                    pass

        recent_outfit_ids = {r.outfit_id for r in recent_recs if getattr(r, "outfit_id", None)}

        # Combine worn/planned/recommended yesterday top & shoe IDs for strict today -> tomorrow rotation
        yesterday_dt = target_date - timedelta(days=1)
        yesterday_top_ids: Set[UUID] = set(history_ctx.get("yesterday_shown_top_ids") or set())
        yesterday_shoe_ids: Set[UUID] = set(history_ctx.get("yesterday_shown_shoe_ids") or set())
        if worn_items_by_date.get(yesterday_dt):
            yesterday_top_ids.update(worn_items_by_date[yesterday_dt])
            yesterday_shoe_ids.update(worn_items_by_date[yesterday_dt])
        if planned_items_by_date.get(yesterday_dt):
            yesterday_top_ids.update(planned_items_by_date[yesterday_dt])
            yesterday_shoe_ids.update(planned_items_by_date[yesterday_dt])

        # 4. CANDIDATE COMBINATION GENERATOR (prioritize fresh items not in 7-day history)
        candidates = self._generate_archetype_candidates(
            buckets=buckets,
            outfit_preference=(outfit_preference or "any").lower(),
            temp=temp,
            rain_prob=rain_prob,
            target_occasion=target_occasion,
            custom_occasion=custom_occasion,
            excluded_item_ids=set(excluded_item_ids or []),
            deprioritized_item_ids=set(history_ctx["recent_item_rec_counts"].keys()) | yesterday_top_ids | yesterday_shoe_ids,
            fast_mode=bool(pre_ctx.get("weekly_fast_mode")),
        )

        if not candidates:
            earliest_dt = filter_counts.get("earliest_laundry_return")
            earliest_str = earliest_dt.strftime("%a") if isinstance(earliest_dt, date) else ""

            occ_l = target_occasion.lower()
            if any(k in occ_l for k in ["gym", "workout", "sport", "fitness", "athletic"]):
                msg = "Your wardrobe does not currently have activewear or athletic items suitable for the gym. Add performance tops and athletic bottoms to curate a gym fit."
            elif any(k in occ_l for k in ["wedding", "festive", "traditional", "ceremony"]):
                msg = "Your wardrobe does not currently have formal or ethnic pieces suitable for a wedding. Add festive ethnic wear or tailored formal attire to curate this look."
            elif any(k in occ_l for k in ["office", "work", "business", "interview"]):
                msg = "Your wardrobe does not currently have professional attire suitable for the office. Add button-down shirts, blazers, or tailored trousers to curate an office look."
            else:
                msg = (
                    "No suitable outfit is currently available from your wardrobe. "
                    "Check your laundry status or add more clothing items to receive recommendations."
                )

            return [
                self._build_wardrobe_gap_recommendation(
                    user_id=user_id,
                    target_occasion=target_occasion,
                    target_season=target_season,
                    target_date=target_date,
                    msg=msg,
                    action_type="gap_analysis",
                    filter_counts=filter_counts,
                    laundry_service=laundry_service,
                    temp=temp,
                    feels_like=feels_like,
                    humidity=humidity,
                    condition=condition,
                    rain_prob=rain_prob,
                    weather_available=weather_available,
                    weather=weather,
                    weather_status=weather_status,
                    raw_wardrobe=raw_wardrobe or [],
                    eligible_wardrobe=eligible_wardrobe,
                    daily_sug_service=daily_sug_service,
                    earliest_str=earliest_str,
                )
            ]

        # 5. HARD FILTERING
        user_pref = pre_ctx["user_pref"] if "user_pref" in pre_ctx else self.user_repo.get_preferences(user_id)
        learned_pref = pre_ctx["learned_pref"] if "learned_pref" in pre_ctx else self.user_repo.get_or_create_learned_preferences(user_id)

        filtered_candidates = []
        avoided_colors_set = set(c.lower().strip() for c in (avoided_colors or []))
        excluded_set = set(excluded_item_ids or [])
        preferred_set = set(preferred_item_ids or [])

        for items in candidates:
            # A. Excluded Items Hard Filter
            if excluded_set and any(i.id in excluded_set for i in items):
                continue

            # B. Specific Clothing ID Lock-In
            if specific_clothing_id and not any(i.id == specific_clothing_id for i in items):
                continue

            # C. Avoided Colors Exclusion
            if avoided_colors_set:
                has_avoided = False
                for it in items:
                    c1 = (it.color or "").lower().strip()
                    c2 = (it.secondary_color or "").lower().strip()
                    if c1 in avoided_colors_set or c2 in avoided_colors_set:
                        has_avoided = True
                        break
                if has_avoided:
                    continue

            # D. Formality Delta Filter: max delta <= 0.40
            formalities = [get_garment_formality(i) for i in items]
            delta_formality = max(formalities) - min(formalities) if formalities else 0.0
            if delta_formality > 0.40:
                continue

            # E. Dress Code / Target Formality Filter
            avg_formality = sum(formalities) / len(formalities) if formalities else 0.5
            effective_formality = formality if formality is not None else target_event_formality
            if effective_formality is not None:
                if abs(avg_formality - effective_formality) > 0.30:
                    continue
            effective_dc = dress_code or target_event_dress_code
            if effective_dc:
                dc_norm = effective_dc.lower().replace("_", " ").replace("-", " ").strip()
                is_work_context = any(k in (target_occasion or "").lower() for k in ["office", "work", "business", "presentation", "conference"])
                if any(k in dc_norm for k in ["formal", "black tie"]):
                    if avg_formality < 0.60:
                        continue
                elif any(k in dc_norm for k in ["smart casual", "business casual"]):
                    if avg_formality < 0.40 or avg_formality > 0.85:
                        continue
                elif any(k in dc_norm for k in ["casual", "relaxed"]):
                    max_cas_f = 0.78 if is_work_context else 0.65
                    if avg_formality > max_cas_f:
                        continue

            # F. Occasion Clash Hard Filter
            if not self._passes_occasion_hard_filter(items, target_occasion):
                continue

            # G. Weather Suitability Hard Filter (if weather not ignored)
            if weather_preference != "ignore":
                if temp < 14.0:
                    # Cold weather: reject sleeveless outfits without outerwear
                    has_outerwear = any(classify_garment(i) == "outerwear" for i in items)
                    has_sleeveless_without_layer = any(
                        (getattr(i, "sleeve_type", None) or "").lower() == "sleeveless"
                        for i in items
                    ) and not has_outerwear
                    if has_sleeveless_without_layer:
                        continue

                if rain_prob > 50:
                    # High rain probability: avoid suede/silk footwear
                    has_vulnerable_shoes = any(
                        classify_garment(i) == "footwear" and (i.material or "").lower() in ("suede", "silk")
                        for i in items
                    )
                    if has_vulnerable_shoes:
                        continue

            # H. Strict Indian Saree rule: NO western pants/jeans paired with a Saree!
            is_saree = any(classify_garment(i) == "indian_saree" for i in items)
            if is_saree:
                has_western_pants = any(classify_garment(i) in ("western_bottom", "western_top") for i in items)
                if has_western_pants:
                    continue

            filtered_candidates.append(items)

        if not filtered_candidates:
            # If hard filters removed all candidates, check if any candidate can pass with a principled relaxation
            # NEVER relax across incompatible occasions or violate luxury isolation!
            relaxed = []
            for items in candidates:
                if excluded_set and any(i.id in excluded_set for i in items):
                    continue
                if avoided_colors_set and any(
                    (it.color or "").lower().strip() in avoided_colors_set or
                    (it.secondary_color or "").lower().strip() in avoided_colors_set
                    for it in items
                ):
                    continue
                if any(classify_garment(i) == "indian_saree" for i in items) and any(classify_garment(i) in ("western_bottom", "western_top") for i in items):
                    continue

                # Hard constraint 1: NEVER bypass occasion hard filter during relaxation
                if not self._passes_occasion_hard_filter(items, target_occasion):
                    continue

                # Hard constraint 2: Protect luxury items from being relaxed into casual wear
                if any((getattr(i, "wear_tier", "daily") == "luxury_special" or getattr(i, "is_luxury", False)) for i in items):
                    if occasion_prof["target_formality"] < 0.75 and not include_luxury:
                        continue

                # Hard constraint 3: Strict minimum formality for formal events/interviews/business meetings
                formalities = [get_garment_formality(i) for i in items]
                avg_f = sum(formalities) / len(formalities) if formalities else 0.5
                if occasion_prof["target_formality"] >= 0.80 and avg_f < 0.65:
                    continue  # Interviews, formal events, business meetings reject casual wear even in relaxation

                delta_formality = max(formalities) - min(formalities) if formalities else 0.0
                if delta_formality <= 0.40:
                    relaxed.append(items)

            if relaxed:
                from app.services.rotation_policy_service import (
                    classify_rotation_role as _rel_role,
                    compute_main_garments_fingerprint as _rel_main_fp,
                )
                # Preserve diversity across unique shirts/tops and main combinations even in fallback
                diverse_relaxed: List[List[Clothing]] = []
                seen_rel_tops: Set[UUID] = set()
                seen_rel_fps: Set[str] = set()
                max_rel = 24 if limit > 5 else 8
                for r_items in relaxed:
                    top_ids = [ci.id for ci in r_items if _rel_role(ci) in ("primary_top", "one_piece")]
                    if top_ids and not any(tid in seen_rel_tops for tid in top_ids):
                        seen_rel_tops.update(top_ids)
                        mfp = _rel_main_fp(r_items)
                        if mfp:
                            seen_rel_fps.add(mfp)
                        diverse_relaxed.append(r_items)
                        if len(diverse_relaxed) >= max_rel:
                            break
                if len(diverse_relaxed) < max_rel:
                    for r_items in relaxed:
                        mfp = _rel_main_fp(r_items)
                        if mfp and mfp not in seen_rel_fps:
                            seen_rel_fps.add(mfp)
                            diverse_relaxed.append(r_items)
                            if len(diverse_relaxed) >= max_rel:
                                break
                filtered_candidates = diverse_relaxed or relaxed[:max_rel]
            else:
                earliest_dt = filter_counts["earliest_laundry_return"]
                earliest_str = earliest_dt.strftime("%a") if isinstance(earliest_dt, date) else ""
                msg = f"Your wardrobe has no {target_occasion}-suitable clothes yet."
                return [
                    self._build_wardrobe_gap_recommendation(
                        user_id=user_id,
                        target_occasion=target_occasion,
                        target_season=target_season,
                        target_date=target_date,
                        msg=msg,
                        action_type="gap_analysis",
                        filter_counts=filter_counts,
                        laundry_service=laundry_service,
                        temp=temp,
                        feels_like=feels_like,
                        humidity=humidity,
                        condition=condition,
                        rain_prob=rain_prob,
                        weather_available=weather_available,
                        weather=weather,
                        weather_status=weather_status,
                        raw_wardrobe=raw_wardrobe or [],
                        eligible_wardrobe=eligible_wardrobe,
                        daily_sug_service=daily_sug_service,
                        earliest_str=earliest_str,
                    )
                ]

        logger.info(
            "[RecPipeline:Candidates] user_id=%s occasion=%s before_filter=%d after_filter=%d fallback_level=%s",
            user_id,
            target_occasion,
            len(candidates),
            len(filtered_candidates),
            fallback_level,
        )

        # Bounded diversity cap before ML / deterministic feature extraction:
        # keeps all unique top/bottom/dress pairs represented while eliminating redundant layer/shoe duplicates
        MAX_SCORED_CANDIDATES = 140 if pre_ctx.get("weekly_fast_mode") else 200
        if len(filtered_candidates) > MAX_SCORED_CANDIDATES:
            from app.services.rotation_policy_service import compute_main_garments_fingerprint as _cap_main_fp

            capped: List[List[Clothing]] = []
            seen_main_caps: Dict[str, int] = {}
            for cand_items in filtered_candidates:
                mfp = _cap_main_fp(cand_items)
                cnt = seen_main_caps.get(mfp, 0)
                if cnt == 0:
                    seen_main_caps[mfp] = 1
                    capped.append(cand_items)
                    if len(capped) >= MAX_SCORED_CANDIDATES:
                        break
            if len(capped) < MAX_SCORED_CANDIDATES:
                capped_sigs = {frozenset(i.id for i in c) for c in capped}
                for cand_items in filtered_candidates:
                    sig = frozenset(i.id for i in cand_items)
                    if sig in capped_sigs:
                        continue
                    mfp = _cap_main_fp(cand_items)
                    if seen_main_caps.get(mfp, 0) < 2:
                        seen_main_caps[mfp] = seen_main_caps.get(mfp, 0) + 1
                        capped_sigs.add(sig)
                        capped.append(cand_items)
                        if len(capped) >= MAX_SCORED_CANDIDATES:
                            break
            filtered_candidates = capped

        # 6. DETERMINISTIC SCORING & EVENT-AWARE PERSONALIZED RANKING (LAYER 1 ML + LAYER 2 FALLBACK)
        personalization_enabled = getattr(user_pref, "personalization_enabled", True) if user_pref else True
        learned_pref = None
        if personalization_enabled:
            if "learned_pref" in pre_ctx:
                learned_pref = pre_ctx["learned_pref"]
            else:
                try:
                    learned_pref = self.personalization_service.get_learned_preferences(user_id)
                except Exception:
                    learned_pref = None
        if "user" in pre_ctx:
            user = pre_ctx["user"]
        elif not pre_ctx.get("weather_data") and not (city and str(city).strip()) and (pre_ctx.get("latitude") is None or pre_ctx.get("longitude") is None):
            temp = 22.0
            feels_like = 22.0
            humidity = 50
            rain_prob = 0
            wind_speed = 0.0
            condition = ""
            target_season = "All-Season"
            weather_available = False
            weather = {
                "available": False,
                "city": None,
                "status": "location_required",
            }
            weather_status = {
                "available": False,
                "city": None,
                "status": "location_required",
                "message": "Turn on location or select a city for weather-based outfit predictions.",
            }
        else:
            try:
                user = self.user_repo.get_by_id(user_id)
            except Exception:
                user = None

        preliminary_entries: List[Dict[str, Any]] = []

        for items in filtered_candidates:
            # Layer 0 validation before scoring: reject duplicates, cross-user items, accessory-only sets
            is_valid_outfit, _invalid_reason = self._validate_complete_outfit(
                items=items,
                user_id=user_id,
                occasion=target_occasion,
            )
            if not is_valid_outfit:
                continue

            # 1. Garment Compatibility score
            score_category = self._compute_category_balance_score(items)
            score_color, color_explanation = self._compute_color_harmony_score(items)
            score_style = self._compute_style_compatibility_score(items)
            formalities = [get_garment_formality(i) for i in items]
            delta_formality = max(formalities) - min(formalities) if formalities else 0.0
            score_formality = max(0.5, 1.0 - delta_formality)
            compat_score = round(
                0.35 * score_color + 0.30 * score_category + 0.20 * score_style + 0.15 * score_formality,
                3,
            )

            # 2. Event Suitability score
            score_event = EventClassifierService.compute_event_suitability(
                items=items,
                target_category=target_event_category,
                target_dress_code=target_event_dress_code,
                target_formality=target_event_formality,
            )

            # 3. Weather Suitability score (neutral 0.75 if live weather unavailable)
            if weather_available:
                score_weather = self._compute_season_score(
                    items=items,
                    target_season=target_season,
                    temp=temp,
                    feels_like=feels_like,
                    humidity=humidity,
                    wind_speed=wind_speed,
                    rain_prob=rain_prob,
                    condition=condition,
                )
            else:
                score_weather = 0.75

            # 4. Personalization & Diversity (pass preloaded learned_pref to avoid N-query DB hits per candidate)
            if personalization_enabled:
                s_pref, s_div, p_breakdown, p_rationales = self.personalization_service.score_candidate_personalization(
                    items=items,
                    target_occasion=target_occasion,
                    user_id=user_id,
                    user_pref=user_pref,
                    recent_outfit_ids=recent_outfit_ids,
                    learned_pref=learned_pref,
                )
            else:
                s_pref, s_div, p_breakdown, p_rationales = 0.50, 0.50, {}, []

            # 5. Occasion Suitability & Color Harmony
            score_occasion = self._compute_occasion_score(items, target_occasion, custom_occasion)
            color_analysis = ColorCoordinationService.analyze_palette(items)
            score_color = color_analysis["score"]
            color_explanation = color_analysis["explanation"]

            # Layer 2 Deterministic Score
            base_score = round(
                0.35 * score_occasion +
                0.25 * compat_score +
                0.15 * score_weather +
                0.10 * score_color +
                0.10 * s_pref +
                0.05 * s_div,
                3,
            )

            preliminary_entries.append({
                "items": items,
                "score_category": score_category,
                "score_style": score_style,
                "delta_formality": delta_formality,
                "score_formality": score_formality,
                "compat_score": compat_score,
                "score_event": score_event,
                "score_weather": score_weather,
                "s_pref": s_pref,
                "s_div": s_div,
                "p_breakdown": p_breakdown,
                "p_rationales": p_rationales,
                "score_occasion": score_occasion,
                "color_analysis": color_analysis,
                "score_color": score_color,
                "color_explanation": color_explanation,
                "base_score": base_score,
            })

        # Layer 1: Batch-score candidates with unified ExtraTreesRegressor (CPU pipeline, graceful fallback)
        batch_et_scores: Dict[int, Optional[float]] = {}
        if preliminary_entries:
            try:
                pref_style = None
                if user_pref and getattr(user_pref, "preferred_styles", None):
                    pref_style = user_pref.preferred_styles[0]
                comfort_label = "Comfort" if (
                    isinstance(getattr(user_pref, "comfort_priority", 0.5), (int, float))
                    and float(getattr(user_pref, "comfort_priority", 0.5)) >= 0.65
                ) else "Balanced"
                et_preds = extratrees_ranker_service.predict_candidate_scores(
                    [e["items"] for e in preliminary_entries],
                    occasion=target_occasion,
                    season=target_season,
                    weather=weather,
                    weather_available=weather_available,
                    preferred_style=pref_style,
                    comfort_preference=comfort_label,
                )
                if et_preds and len(et_preds) == len(preliminary_entries):
                    for idx, et_val in enumerate(et_preds):
                        batch_et_scores[idx] = et_val
            except Exception as et_err:
                logger.warning(f"[RecommendationService] ExtraTrees ranker fallback: {et_err}")

        et_active = bool(batch_et_scores)
        ml_active = et_active
        ml_preference_score = None

        small_wardrobe_mode = is_small_wardrobe(eligible_wardrobe)
        shown_complete_fps: Set[str] = history_ctx["shown_complete_fps"]
        shown_main_combo_fps: Set[str] = history_ctx["shown_main_combo_fps"]
        rejected_fps: Set[str] = history_ctx["rejected_fps"]
        liked_saved_item_ids: Set[UUID] = history_ctx["liked_saved_item_ids"]
        recent_item_rec_weights: Dict[UUID, float] = history_ctx["recent_item_rec_weights"]

        from app.services.rotation_policy_service import (
            classify_rotation_role as _classify_role,
            compute_main_garments_fingerprint as _compute_main_fp,
        )

        # User fit & comfort preferences (integrated into ranking prior to final selection)
        pref_fits_raw = getattr(user_pref, "fits", None) or []
        pref_fits_set = {str(f).lower().strip() for f in pref_fits_raw if f}
        try:
            comfort_prio_raw = getattr(user_pref, "comfort_priority", 0.5) if user_pref else 0.5
        except Exception:
            comfort_prio_raw = 0.5
        prefer_comfort = (
            (isinstance(comfort_prio_raw, (int, float)) and float(comfort_prio_raw) >= 0.65)
            or ("comfort" in str(comfort_prio_raw or "").lower())
        )

        def _finalize_scored_candidates(repeat_tier: str) -> List[Tuple[List[Clothing], Dict[str, Any]]]:
            """
            repeat_tier:
              - "fresh": zero overlap with 7-day shown outfits, main-garment combos, or rejected outfits
              - "partial_reuse": allows main-garment/item reuse when alternatives are limited, still blocks exact complete duplicates
              - "exhausted_fallback": allows exact repeat when all valid combinations were already shown in the 7-day window
            """
            allow_exact_repeat = repeat_tier == "exhausted_fallback"
            out: List[Tuple[List[Clothing], Dict[str, Any]]] = []
            for idx, entry in enumerate(preliminary_entries):
                items = entry["items"]
                fp = compute_outfit_fingerprint(items)
                main_fp = _compute_main_fp(items)

                # Enforce 7-day history gates BEFORE ranking selection (unless caller handles global optimization)
                if not pre_ctx.get("skip_history_gate"):
                    if repeat_tier == "fresh":
                        if (fp and fp in shown_complete_fps) or (main_fp and main_fp in shown_main_combo_fps) or (fp and fp in rejected_fps):
                            continue
                    elif repeat_tier == "partial_reuse":
                        if (fp and fp in shown_complete_fps) or (fp and fp in rejected_fps):
                            continue

                compat_score = entry["compat_score"]
                score_event = entry["score_event"]
                score_weather = entry["score_weather"]
                s_pref = entry["s_pref"]
                s_div = entry["s_div"]
                p_breakdown = entry["p_breakdown"]
                p_rationales = entry["p_rationales"]
                score_occasion = entry["score_occasion"]
                color_analysis = entry["color_analysis"]
                score_color = entry["score_color"]
                color_explanation = entry["color_explanation"]
                delta_formality = entry["delta_formality"]
                base_score = entry["base_score"]

                rot_ok, rot_penalty, rot_reasons = evaluate_candidate_rotation(
                    candidate_items=items,
                    target_date=target_date,
                    worn_items_by_date=worn_items_by_date,
                    worn_fingerprints_by_date=worn_fingerprints_by_date,
                    planned_items_by_date=planned_items_by_date,
                    planned_fingerprints_by_date=planned_fingerprints_by_date,
                    small_wardrobe_mode=small_wardrobe_mode,
                    allow_exact_repeat=allow_exact_repeat,
                )
                if not rot_ok:
                    continue

                et_score = batch_et_scores.get(idx)
                if et_score is not None:
                    blended_score = round(0.40 * et_score + 0.60 * base_score, 3)
                else:
                    blended_score = base_score

                # Boost preferred items
                if preferred_set and any(i.id in preferred_set for i in items):
                    blended_score = min(0.99, round(blended_score + 0.10, 3))

                # Boost comfort & fit preferences
                if pref_fits_set:
                    item_fits = [str(getattr(i, "fit", "") or "").lower().strip() for i in items if getattr(i, "fit", None)]
                    if item_fits and any(any(pf in f or f in pf for pf in pref_fits_set) for f in item_fits):
                        blended_score = min(0.99, round(blended_score + 0.03, 3))
                if prefer_comfort:
                    breathable = ("cotton", "linen", "modal", "knit", "jersey", "wool", "silk")
                    if any(any(bm in str(getattr(i, "material", "") or "").lower() for bm in breathable) for i in items):
                        blended_score = min(0.99, round(blended_score + 0.03, 3))

                # Affinity boost for items from previously liked/saved looks (when not rejected)
                if liked_saved_item_ids and fp not in rejected_fps:
                    if any(i.id in liked_saved_item_ids for i in items):
                        blended_score = min(0.99, round(blended_score + 0.04, 3))

                # Separate 7-day recommendation history novelty & item deprioritization from WearHistory
                main_items = [i for i in items if _classify_role(i) in ("primary_top", "primary_bottom", "one_piece")]
                rec_repeat_weight = sum(recent_item_rec_weights.get(i.id, 0.0) for i in main_items)
                if main_items and rec_repeat_weight == 0.0:
                    blended_score = min(0.99, round(blended_score + 0.07, 3))

                rec_history_penalty = min(0.24, round(rec_repeat_weight * 0.08, 3))
                if fp and fp in rejected_fps:
                    rec_history_penalty = min(0.40, rec_history_penalty + 0.25)

                # Wear history recency penalty (kept separate from recommendation display history)
                recency_penalty = rot_penalty
                if not worn_items_by_date and item_ids_worn_yesterday:
                    items_worn_yesterday_count = sum(1 for i in items if i.id in item_ids_worn_yesterday)
                    if items_worn_yesterday_count > 0:
                        recency_penalty = max(recency_penalty, min(0.20, items_worn_yesterday_count * 0.08))

                max_wear = max((getattr(i, "wear_count", 0) or 0) for i in items) if items else 0
                if max_wear >= 6:
                    recency_penalty += 0.05

                # Guard against repeating yesterday/today's shirt/top tomorrow
                yesterday_top_hits = sum(
                    1
                    for i in main_items
                    if i.id in yesterday_top_ids and _classify_role(i) in ("primary_top", "one_piece")
                )
                if yesterday_top_hits > 0:
                    rec_history_penalty = min(0.55, rec_history_penalty + 0.28 * yesterday_top_hits)

                # Rotate footwear across days so users don't get the exact same shoes daily
                shoe_items = [i for i in items if _classify_role(i) == "footwear"]
                if shoe_items and len(buckets.get("footwear", [])) >= 2:
                    shoe_rec_weight = sum(recent_item_rec_weights.get(i.id, 0.0) for i in shoe_items)
                    if shoe_rec_weight == 0.0:
                        blended_score = min(0.99, round(blended_score + 0.05, 3))
                    else:
                        rec_history_penalty = min(0.65, rec_history_penalty + min(0.18, round(shoe_rec_weight * 0.06, 3)))
                    if any(i.id in yesterday_shoe_ids for i in shoe_items):
                        rec_history_penalty = min(0.65, rec_history_penalty + 0.22)

                total_penalty = recency_penalty + rec_history_penalty
                final_score = max(0.20, min(0.99, round(blended_score - total_penalty, 3)))

                score_data = {
                    "total_score": final_score,
                    "repeat_tier": repeat_tier,
                    "reasons": [],
                    "explanations": {},
                    "context": {},
                    "_exp_ctx": {
                        "entry": entry,
                        "main_items": main_items,
                        "rec_repeat_weight": rec_repeat_weight,
                        "rot_reasons": rot_reasons,
                        "score_color": score_color,
                        "color_explanation": color_explanation,
                        "score_occasion": score_occasion,
                        "delta_formality": delta_formality,
                    },
                    "reasoning": {
                        "compatibility": round(compat_score, 2),
                        "event_suitability": round(score_event, 2),
                        "weather_suitability": round(score_weather, 2),
                        "personalization": round(s_pref, 2),
                        "color_coordination": round(score_color, 2),
                        "diversity": round(s_div, 2),
                        "recency_penalty": round(recency_penalty, 2),
                        "history_novelty_penalty": round(rec_history_penalty, 2),
                        "event_category": target_event_category,
                        "event_dress_code": target_event_dress_code,
                        "event_tone": target_event_tone,
                        "is_personalized": personalization_enabled,
                        "ml_active": ml_active,
                        "ml_model_version": extratrees_ranker_service.model_version if et_active else "deterministic_fallback",
                        "ml_score": et_score,
                        "extratrees_active": et_active,
                        "extratrees_model_version": extratrees_ranker_service.model_version if et_active else None,
                        "extratrees_feature_version": extratrees_ranker_service.feature_version if et_active else None,
                        "extratrees_score": et_score,
                    },
                    "score_breakdown": {
                        "compatibility": compat_score,
                        "occasion_suitability": score_occasion,
                        "event_suitability": score_event,
                        "weather_suitability": score_weather,
                        "style_compatibility": entry["score_style"],
                        "personalization": p_breakdown,
                        "preference_score": s_pref,
                        "diversity_score": s_div,
                        "color_coordination": score_color,
                        "recency_penalty": recency_penalty,
                        "history_novelty_penalty": rec_history_penalty,
                    },
                }

                out.append((items, score_data))
            return out

        fresh_candidates = _finalize_scored_candidates("fresh")
        fresh_candidates.sort(key=lambda x: x[1]["total_score"], reverse=True)

        partial_reuse_candidates: List[Tuple[List[Clothing], Dict[str, Any]]] = []
        exhausted_candidates: List[Tuple[List[Clothing], Dict[str, Any]]] = []

        if len(fresh_candidates) < limit:
            partial_reuse_candidates = _finalize_scored_candidates("partial_reuse")
            partial_reuse_candidates.sort(key=lambda x: x[1]["total_score"], reverse=True)

        if not fresh_candidates and not partial_reuse_candidates and preliminary_entries:
            exhausted_candidates = _finalize_scored_candidates("exhausted_fallback")
            exhausted_candidates.sort(key=lambda x: x[1]["total_score"], reverse=True)

        # 7. DEDUPLICATION & SELECTION ACROSS FRESH -> PARTIAL REUSE -> EXHAUSTED FALLBACK
        distinct_combinations: List[Tuple[List[Clothing], Dict[str, Any]]] = []
        seen_signatures: Set[frozenset] = set()
        seen_main_fps: Set[str] = set()
        seen_primary_items: Set[UUID] = set()
        seen_top_items: Set[UUID] = set()
        shoe_combo_counts: Dict[UUID, int] = {}

        if limit > 5:
            # Pass 1a: ensure candidate pool covers disjoint (top, bottom) pairs first
            for pool in (fresh_candidates, partial_reuse_candidates, exhausted_candidates):
                for items, score_data in pool:
                    sig = frozenset(i.id for i in items)
                    main_fp = _compute_main_fp(items)
                    primary_ids = {
                        i.id for i in items
                        if _classify_role(i) in ("primary_top", "primary_bottom", "one_piece")
                    }
                    top_ids = {
                        i.id for i in items
                        if _classify_role(i) in ("primary_top", "one_piece")
                    }
                    shoe_ids = [i.id for i in items if _classify_role(i) == "footwear"]
                    if sig not in seen_signatures and primary_ids and primary_ids.isdisjoint(seen_primary_items):
                        seen_signatures.add(sig)
                        if main_fp:
                            seen_main_fps.add(main_fp)
                        seen_primary_items.update(primary_ids)
                        seen_top_items.update(top_ids)
                        for sid in shoe_ids:
                            shoe_combo_counts[sid] = shoe_combo_counts.get(sid, 0) + 1
                        distinct_combinations.append((items, score_data))
                        if len(distinct_combinations) >= limit:
                            break
                if len(distinct_combinations) >= limit:
                    break

        if limit > 5 and len(distinct_combinations) < limit:
            # Pass 1b: ensure EVERY distinct eligible shirt / top / one-piece appears at least once
            for pool in (fresh_candidates, partial_reuse_candidates, exhausted_candidates):
                for items, score_data in pool:
                    sig = frozenset(i.id for i in items)
                    main_fp = _compute_main_fp(items)
                    top_ids = {
                        i.id for i in items
                        if _classify_role(i) in ("primary_top", "one_piece")
                    }
                    shoe_ids = [i.id for i in items if _classify_role(i) == "footwear"]
                    if sig not in seen_signatures and top_ids and top_ids.isdisjoint(seen_top_items):
                        seen_signatures.add(sig)
                        if main_fp:
                            seen_main_fps.add(main_fp)
                        seen_top_items.update(top_ids)
                        for sid in shoe_ids:
                            shoe_combo_counts[sid] = shoe_combo_counts.get(sid, 0) + 1
                        distinct_combinations.append((items, score_data))
                        if len(distinct_combinations) >= limit:
                            break
                if len(distinct_combinations) >= limit:
                    break

        if limit > 5 and len(distinct_combinations) < limit:
            # Pass 1b-shoes: ensure EVERY distinct eligible shoe appears across candidate outfits
            # (up to 3 pairings per shoe) so the weekly beam search can alternate shoes cleanly.
            for target_per_shoe in (1, 2, 3):
                for pool in (fresh_candidates, partial_reuse_candidates, exhausted_candidates):
                    for items, score_data in pool:
                        sig = frozenset(i.id for i in items)
                        shoe_ids = [i.id for i in items if _classify_role(i) == "footwear"]
                        if sig not in seen_signatures and shoe_ids and any(shoe_combo_counts.get(sid, 0) < target_per_shoe for sid in shoe_ids):
                            seen_signatures.add(sig)
                            main_fp = _compute_main_fp(items)
                            if main_fp:
                                seen_main_fps.add(main_fp)
                            for sid in shoe_ids:
                                shoe_combo_counts[sid] = shoe_combo_counts.get(sid, 0) + 1
                            distinct_combinations.append((items, score_data))
                            if len(distinct_combinations) >= limit:
                                break
                    if len(distinct_combinations) >= limit:
                        break
                if len(distinct_combinations) >= limit:
                    break

        if limit > 5 and len(distinct_combinations) < limit:
            # Pass 1c: maximize distinct (top, bottom) main-garment combinations
            for pool in (fresh_candidates, partial_reuse_candidates, exhausted_candidates):
                for items, score_data in pool:
                    sig = frozenset(i.id for i in items)
                    main_fp = _compute_main_fp(items)
                    if sig not in seen_signatures and (not main_fp or main_fp not in seen_main_fps):
                        seen_signatures.add(sig)
                        if main_fp:
                            seen_main_fps.add(main_fp)
                        distinct_combinations.append((items, score_data))
                        if len(distinct_combinations) >= limit:
                            break
                if len(distinct_combinations) >= limit:
                    break

        if len(distinct_combinations) < limit:
            for pool in (fresh_candidates, partial_reuse_candidates, exhausted_candidates):
                for items, score_data in pool:
                    sig = frozenset(i.id for i in items)
                    if sig not in seen_signatures:
                        seen_signatures.add(sig)
                        distinct_combinations.append((items, score_data))
                        if len(distinct_combinations) >= limit:
                            break
                if len(distinct_combinations) >= limit:
                    break

        has_fresh_alternatives = bool(fresh_candidates)
        no_fresh_msg = (
            "No more fresh outfit combinations are available within your 7-day history window; "
            "some wardrobe pieces are repeated because there are limited alternatives for this occasion. "
            "Add more clothes to your wardrobe to get more varied recommendations."
        )
        partial_reuse_msg = (
            "Some wardrobe pieces are repeated because there are limited alternatives for this occasion; "
            "an alternative combination was selected to avoid repeating a complete outfit."
        )

        # Build natural-language explanations and context ONLY for the selected top combinations
        for sel_items, s_data in distinct_combinations:
            exp_ctx = s_data.pop("_exp_ctx", None)
            if not exp_ctx:
                continue
            c_entry = exp_ctx["entry"]
            color_analysis = c_entry["color_analysis"]
            p_rationales = c_entry["p_rationales"]
            explanations = self._generate_deterministic_explanations(
                items=sel_items,
                target_occasion=target_occasion,
                temp=temp,
                condition=condition if weather_available else "Neutral",
                delta_formality=exp_ctx["delta_formality"],
                color_explanation=exp_ctx["color_explanation"],
                score_occasion=exp_ctx["score_occasion"],
            )
            reasons_list: List[str] = []
            if alternative_occasion_used:
                reasons_list.append(
                    f"Alternative recommendation: no exact {target_occasion} match was found; selected a compatible {alternative_occasion_used} outfit."
                )
            if event_rationale and event_rationale not in reasons_list:
                reasons_list.append(event_rationale)
            if exp_ctx["main_items"] and exp_ctx["rec_repeat_weight"] == 0.0 and history_ctx["shown_count"] > 0:
                reasons_list.append("Prioritizes pieces not shown in your past 7 days.")
            for rr in exp_ctx["rot_reasons"]:
                if rr not in reasons_list:
                    reasons_list.append(rr)
            if p_rationales:
                reasons_list.extend(p_rationales[:2])
            if exp_ctx["color_explanation"] and exp_ctx["color_explanation"] not in reasons_list:
                reasons_list.append(exp_ctx["color_explanation"])
            reasons_list.extend([r for r in explanations.get("reasons", []) if r not in reasons_list])

            s_data["explanations"] = explanations
            s_data["reasons"] = reasons_list[:4]
            s_data["context"] = {
                "weather": condition if weather_available else None,
                "temperature": temp if weather_available else None,
                "weather_available": weather_available,
                "occasion": target_occasion,
                "fallback_level": fallback_level,
                "alternative_occasion": alternative_occasion_used,
                "is_alternative": bool(alternative_occasion_used),
                "season": target_season,
                "event_category": target_event_category,
                "dress_code": target_event_dress_code,
                "delta_formality": round(exp_ctx["delta_formality"], 2),
                "color_harmony": color_analysis["harmony_type"],
                "color_explanation": exp_ctx["color_explanation"],
                "color_swatches": color_analysis["swatches"],
                "contrast_balance": color_analysis.get("contrast_balance"),
                "calendar_sentiment": cal_sentiment,
                "history_window_days": eff_window_days,
                "repeat_tier": s_data.get("repeat_tier", "fresh"),
                "reasons": reasons_list[:4],
            }

        created_recommendations: List[Recommendation] = []

        # Check occasion-specific wardrobe gap deficiency
        has_blazer = any("blazer" in (i.name or "").lower() or (i.category or "").lower() == "outerwear" for i in eligible_wardrobe)
        has_ethnic = any(classify_garment(i) in ("indian_saree", "indian_kurta", "indian_lehenga", "indian_sherwani") for i in eligible_wardrobe)
        has_formal_shoe = any(classify_garment(i) == "footwear" and any(k in (i.name or "").lower() for k in ["oxford", "derby", "loafer", "formal"]) for i in eligible_wardrobe)

        gap_warning = None
        suggested_gap_cat = None
        if target_occasion in ("Business meeting", "Office", "Interview", "Presentation") and not has_blazer:
            gap_warning = "Your wardrobe is missing a formal blazer to complete authoritative professional looks."
            suggested_gap_cat = "Outerwear & Blazers"
        elif target_occasion in ("Wedding", "Festival") and not has_ethnic:
            gap_warning = "Your wardrobe is missing traditional festive ethnic wear for this celebration."
            suggested_gap_cat = "Indian Ethnic"
        elif target_occasion in ("Business meeting", "Formal event", "Interview") and not has_formal_shoe:
            gap_warning = "A classic dress shoe or leather loafer would elevate this formal outfit."
            suggested_gap_cat = "Footwear"

        for idx, (selected_items, s_data) in enumerate(distinct_combinations):
            if gap_warning:
                s_data["context"]["gap_warning"] = gap_warning
                s_data["context"]["suggested_gap_category"] = suggested_gap_cat

            # Check if footwear slot is filled & construct missing components alerts (Part 8)
            missing_components: List[Dict[str, Any]] = []
            has_footwear = any(classify_garment(i) == "footwear" for i in selected_items)
            if not has_footwear:
                rec_status = "partial_outfit"
                missing_slots = ["footwear"]
                can_wear = False
                notice = f"No footwear found for {target_occasion}"
                missing_components.append({
                    "slot": "footwear",
                    "type": "shoes",
                    "severity": "important" if occasion_prof["target_formality"] >= 0.60 else "recommended",
                    "message": f"No suitable footwear found in your wardrobe for {target_occasion}.",
                })
                if notice not in s_data["reasons"]:
                    s_data["reasons"] = [notice] + s_data["reasons"]
                s_data["context"]["missing_slots"] = missing_slots
                s_data["context"]["can_wear"] = False
                s_data["context"]["notice"] = notice
                empty_reason_data = {"missing_slots": missing_slots, "message": notice}
            else:
                rec_status = "active"
                missing_slots = None
                can_wear = True
                empty_reason_data = None

            # Cold weather outerwear check (only when real weather is available)
            if weather_available and temp < 15.0:
                has_outerwear = any(classify_garment(i) == "outerwear" for i in selected_items)
                if not has_outerwear:
                    missing_components.append({
                        "slot": "outerwear",
                        "type": "outerwear",
                        "severity": "weather_warning",
                        "message": f"Ambient temperature is {int(temp)}°C. Layering an outerwear piece or coat is recommended.",
                    })

            s_data["context"]["missing_components"] = missing_components

            # Stage 7: Automatically include up to 2 compatible accessories from the SAME collection scope
            is_vault_scope = (wardrobe_group or "").lower().strip() == "luxury_vault"
            selected_ids = {i.id for i in selected_items}
            acc_keywords = (
                "belt", "watch", "tie", "cufflink", "bag", "handbag",
                "jewel", "earring", "necklace", "scarf", "sunglass", "dupatta",
            )
            acc_picked: List[Clothing] = []
            seen_acc_types: Set[str] = set()
            occ_low = (target_occasion or "").lower()
            for cand_acc in (raw_wardrobe or []):
                if cand_acc.id in selected_ids:
                    continue
                if bool(getattr(cand_acc, "is_vault_item", False)) != is_vault_scope:
                    continue
                if getattr(cand_acc, "reserved_status", "available") in ("reserved", "in_care"):
                    continue
                if not getattr(cand_acc, "is_finalized", True) or getattr(cand_acc, "review_required", False):
                    continue
                avail = laundry_service.is_available(cand_acc, target_date, laundry_settings)[0]
                if not avail:
                    continue
                cat_low = f"{getattr(cand_acc, 'category', '')} {getattr(cand_acc, 'subcategory', '')}".lower()
                if not any(k in cat_low for k in acc_keywords):
                    continue
                if "sunglass" in cat_low:
                    wp_dict = weather.get("weather_profile") if isinstance(weather, dict) else None
                    sg_action = wp_dict.get("sunglasses_action") if isinstance(wp_dict, dict) else None
                    if not weather_available or sg_action not in ("recommended", "optional"):
                        continue
                if "tie" in cat_low or "cufflink" in cat_low:
                    if not any(k in occ_low for k in ("office", "business", "formal", "wedding", "gala", "interview")):
                        continue
                    # Never pair a tie or cufflinks with T-shirts, polos, hoodies, sweatshirts, or casual tops
                    has_collared_formal = False
                    for sel in selected_items:
                        sel_txt = f"{getattr(sel, 'category', '')} {getattr(sel, 'subcategory', '')} {getattr(sel, 'name', '')}".lower()
                        is_casual_top = any(cw in sel_txt for cw in ("tshirt", "t-shirt", "t shirt", "tee", "polo", "hoodie", "sweatshirt", "tank", "camisole", "kurta", "kurti"))
                        if not is_casual_top and any(fw in sel_txt for fw in ("shirt", "blazer", "suit", "tuxedo", "waistcoat")):
                            has_collared_formal = True
                            break
                    if not has_collared_formal:
                        continue
                acc_bucket = next((k for k in acc_keywords if k in cat_low), cat_low)
                if acc_bucket in seen_acc_types:
                    continue
                seen_acc_types.add(acc_bucket)
                acc_picked.append(cand_acc)
                selected_ids.add(cand_acc.id)
                if len(acc_picked) >= 2:
                    break
            if acc_picked:
                selected_items = list(selected_items) + acc_picked

            outfit_name = f"{target_occasion} Look" if len(distinct_combinations) == 1 else f"{target_occasion} Look {idx + 1}"
            clothing_ids = [i.id for i in selected_items]
            combo_tier = s_data.get("repeat_tier", "fresh")
            is_reused_flag = combo_tier in ("partial_reuse", "exhausted_fallback")
            reused_reason_text = None
            if combo_tier == "exhausted_fallback":
                reused_reason_text = no_fresh_msg
                if rec_status == "active":
                    rec_status = "no_fresh_combinations"
                empty_reason_data = {"message": no_fresh_msg, "action": "exhausted_fresh_combinations"}
                s_data["context"]["reused_reason"] = no_fresh_msg
            elif combo_tier == "partial_reuse":
                reused_reason_text = partial_reuse_msg
                if rec_status == "active":
                    rec_status = "reused"
                s_data["context"]["reused_reason"] = partial_reuse_msg

            if not persist_recommendations:
                from types import SimpleNamespace
                now_utc = datetime.now(timezone.utc)
                mem_outfit = SimpleNamespace(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    name=outfit_name,
                    description=s_data.get("explanations", {}).get("overall_rationale", f"{target_occasion} Look"),
                    occasion=target_occasion,
                    season=target_season,
                    created_at=now_utc,
                    updated_at=now_utc,
                    clothing_items=list(selected_items),
                )
                mem_rec = SimpleNamespace(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    outfit_id=mem_outfit.id,
                    recommendation_score=s_data["total_score"],
                    score=s_data["total_score"],
                    temperature=temp if weather_available else None,
                    feels_like_temperature=feels_like if weather_available else None,
                    humidity=float(humidity) if weather_available else None,
                    weather_condition=condition if weather_available else None,
                    rain_probability=float(rain_prob) if weather_available else None,
                    occasion=target_occasion,
                    season=target_season,
                    model_version=s_data["reasoning"].get("ml_model_version", "deterministic_fallback"),
                    status=rec_status,
                    is_reused=is_reused_flag,
                    reused_reason=reused_reason_text,
                    fresh_alternatives_available=has_fresh_alternatives,
                    history_window_days=eff_window_days,
                    shown_to_user=False,
                    can_wear=can_wear,
                    missing_slots=missing_slots,
                    missing_components=missing_components,
                    empty_reason=empty_reason_data,
                    reasoning=s_data["reasoning"],
                    score_breakdown=s_data["score_breakdown"],
                    context=s_data["context"],
                    reasons=s_data["reasons"],
                    outfit=mem_outfit,
                    weather_status=weather_status,
                )
                created_recommendations.append(mem_rec)
                continue

            # Create persistent Outfit + Recommendation in Neon PostgreSQL (preserve hydrated session state)
            outfit_fp = compute_outfit_fingerprint(selected_items)
            prev_expire = getattr(self.db, "expire_on_commit", True)
            try:
                self.db.expire_on_commit = False
                outfit = self.outfit_repo.create(
                    user_id=user_id,
                    clothing_item_ids=clothing_ids,
                    name=outfit_name,
                    description=s_data.get("explanations", {}).get("overall_rationale", f"{target_occasion} Look"),
                    occasion=target_occasion,
                    season=target_season,
                )

                rec = self.rec_repo.create(
                    user_id=user_id,
                    outfit_id=outfit.id,
                    recommendation_score=s_data["total_score"],
                    temperature=temp if weather_available else None,
                    feels_like_temperature=feels_like if weather_available else None,
                    humidity=float(humidity) if weather_available else None,
                    weather_condition=condition if weather_available else None,
                    rain_probability=float(rain_prob) if weather_available else None,
                    occasion=target_occasion,
                    season=target_season,
                    model_version=s_data["reasoning"].get("ml_model_version", "deterministic_fallback"),
                    target_date=target_date,
                    shown_to_user=mark_shown_on_create,
                    outfit_fingerprint=outfit_fp,
                    item_ids=[str(cid) for cid in clothing_ids],
                    db_status=rec_status,
                )
            finally:
                self.db.expire_on_commit = prev_expire

            # Attach transient deterministic explanations for API serialization
            rec.status = rec_status
            rec.is_reused = is_reused_flag
            rec.reused_reason = reused_reason_text
            rec.fresh_alternatives_available = has_fresh_alternatives
            rec.history_window_days = eff_window_days
            rec.can_wear = can_wear
            rec.missing_slots = missing_slots
            rec.missing_components = missing_components
            rec.empty_reason = empty_reason_data
            rec._custom_reasoning = s_data["reasoning"]
            rec._custom_context = s_data["context"]
            rec._custom_reasons = s_data["reasons"]
            # Avoid mutating ORM collections redundantly when outfit_repo.create already saved clothing_items
            if not outfit.clothing_items:
                outfit.clothing_items = list(selected_items)
            if rec.outfit is None:
                rec.outfit = outfit

            # Expand Daily Suggestions Sections (Complements + Weather + Gaps + Discover Products)
            # Failures in optional enrichments NEVER block or invalidate the primary clothing outfit.
            try:
                comp_res = daily_sug_service.recommend_complements(
                    outfit_items=selected_items,
                    user_wardrobe=eligible_wardrobe,
                    user=user,
                    user_pref=user_pref,
                    target_occasion=target_occasion,
                    weather=weather if weather_available else None,
                )
                rec.complements = comp_res.get("items", [])
                s_data["reasoning"]["complement_ml_active"] = comp_res.get("ml_active", False)
                s_data["reasoning"]["complement_model_version"] = comp_res.get("model_version", "deterministic_fallback")
            except Exception as comp_err:
                logger.warning(f"[DailySuggestions] Complement ranking fallback: {comp_err}")
                rec.complements = []

            try:
                rec.weather_suggestions = daily_sug_service.generate_weather_essentials(
                    weather=weather if weather_available else None,
                    user_wardrobe=eligible_wardrobe,
                    outfit_items=selected_items,
                )
            except Exception as weath_err:
                logger.warning(f"[DailySuggestions] Weather suggestions error: {weath_err}")
                rec.weather_suggestions = []

            try:
                gap_prod = daily_sug_service.get_contextual_gaps_and_products(
                    user_id=user_id,
                    target_occasion=target_occasion,
                    gap_warning=gap_warning,
                    suggested_gap_category=suggested_gap_cat,
                    preloaded_wardrobe=eligible_wardrobe,
                )
                rec.wardrobe_gaps = gap_prod["wardrobe_gaps"]
                rec.discover_products = gap_prod["discover_products"]
                rec.product_discovery_status = gap_prod["product_discovery_status"]
            except Exception as gp_err:
                logger.warning(f"[DailySuggestions] Gaps/products notice: {gp_err}")
                rec.wardrobe_gaps = []
                rec.discover_products = []

            rec.weather_status = weather_status
            rec.model_diagnostics = {"outfit_ranker": extratrees_ranker_service.health()}

            # Persist active recommendation in daily_recommendations & dedicated daily_cloth_suggestions cache
            laundry_service.repo.save_daily_recommendation(
                user_id=user_id,
                rec_date=target_date,
                occasion=target_occasion,
                item_ids=[str(i.id) for i in selected_items],
                status=rec_status,
                empty_reason=empty_reason_data,
                outfit_hash=str(outfit.id),
                regenerate_counter=1 if force_regenerate else 0,
            )
            if idx == 0 and not include_luxury and not wardrobe_group:
                try:
                    SuggestionCacheRepository(self.db).save_daily_suggestion(
                        user_id=user_id,
                        suggestion_date=target_date,
                        occasion=target_occasion,
                        wardrobe_fingerprint=wardrobe_fp,
                        recommendation_obj=rec,
                        outfit_items=selected_items,
                        weather_city=weather_status.get("city") or city,
                        calendar_event_id=calendar_event_id,
                    )
                except Exception as cache_err:
                    logger.debug(f"[SuggestionCache] Save skipped: {cache_err}")

            created_recommendations.append(rec)

        logger.info(
            "[RecPipeline:Complete] user_id=%s occasion=%s outfit_count=%d persist=%s fallback_level=%s statuses=%s",
            user_id,
            target_occasion,
            len(created_recommendations),
            persist_recommendations,
            fallback_level,
            [getattr(r, "status", "active") for r in created_recommendations],
        )
        return created_recommendations

    # ---------------------------------------------------------------------
    # Hard Outfit Combination Validation
    # ---------------------------------------------------------------------
    def _validate_complete_outfit(
        self,
        items: List[Clothing],
        user_id: UUID,
        occasion: str,
    ) -> Tuple[bool, str]:
        """
        Verifies mandatory outfit invariants before returning any combination:
        - Every item belongs to authenticated user_id
        - No duplicate items
        - At least one primary clothing archetype (NEVER accessory-only!)
        - Valid clothing combination (e.g., Top+Bottom, Dress, Saree, Kurta+Bottom, etc.)
        - Passes occasion hard filter & Saree western-bottom prohibition
        """
        if not items:
            return False, "Outfit contains no items."

        seen_ids = set()
        archetypes = []
        for it in items:
            if getattr(it, "user_id", None) and it.user_id != user_id:
                return False, "Cross-user item rejected."
            if it.id in seen_ids:
                return False, "Duplicate item in outfit."
            seen_ids.add(it.id)
            archetypes.append(classify_garment(it))

        # Reject accessory-only or footwear-only sets
        non_acc_arch = [a for a in archetypes if a not in ("accessory", "footwear")]
        if not non_acc_arch:
            return False, "Cannot construct an outfit purely from accessories or footwear."

        has_top = any(a in ("western_top", "indian_kurta", "indian_kurti", "outerwear") for a in archetypes)
        has_bottom = any(a in ("western_bottom", "indian_bottom") for a in archetypes)
        has_full = any(a in ("western_dress", "indian_saree", "indian_lehenga", "indian_sherwani") for a in archetypes)

        if not has_full and not (has_top and has_bottom):
            return False, "Incomplete clothing silhouette (missing paired top or bottom)."

        if "indian_saree" in archetypes and any(a in ("western_bottom", "western_top") for a in archetypes):
            return False, "Incompatible western garments paired with Saree."

        if not self._passes_occasion_hard_filter(items, occasion):
            return False, f"Failed occasion hard filter for {occasion}."

        return True, "valid"

    # ---------------------------------------------------------------------
    # Archetype Combination Generators (Clothing + Footwear Only; Complements Separate)
    # ---------------------------------------------------------------------
    def _generate_archetype_candidates(
        self,
        buckets: Dict[str, List[Clothing]],
        outfit_preference: str,
        temp: float,
        rain_prob: int,
        target_occasion: str = "Everyday",
        custom_occasion: Optional[str] = None,
        excluded_item_ids: Optional[Set[UUID]] = None,
        deprioritized_item_ids: Optional[Set[UUID]] = None,
        fast_mode: bool = False,
    ) -> List[List[Clothing]]:
        candidates = []
        excluded = excluded_item_ids or set()
        deprioritized = deprioritized_item_ids or set()

        # Pre-sort items in each bucket: eligible & non-recently-recommended items first, then occasion score
        for b_name in buckets:
            buckets[b_name].sort(
                key=lambda it: (
                    it.id not in excluded,
                    it.id not in deprioritized,
                    score_garment_for_occasion(it, target_occasion, custom_occasion),
                ),
                reverse=True,
            )

        shoes = buckets["footwear"][:(5 if fast_mode else 6)] if buckets["footwear"] else [None]
        top_limit = 10 if fast_mode else 12
        btm_limit = 8 if fast_mode else 12
        include_casual_layers = bool(buckets["outerwear"]) and temp < 20.0

        # 1. Western Two-Piece Archetype: Top + Bottom (+ Footwear + Cold-Weather Layering)
        if outfit_preference in ("any", "western"):
            for top in buckets["western_top"][:top_limit]:
                for btm in buckets["western_bottom"][:btm_limit]:
                    for shoe in shoes:
                        base_combo = [top, btm]
                        if shoe is not None:
                            base_combo.append(shoe)
                        candidates.append(base_combo)

                        if include_casual_layers:
                            for out in buckets["outerwear"][:(2 if fast_mode else 3)]:
                                layered_combo = [top, btm]
                                if shoe is not None:
                                    layered_combo.append(shoe)
                                layered_combo.append(out)
                                candidates.append(layered_combo)

        # 2. Western Dress Archetype: Dress (+ Footwear + Cold-Weather Outerwear)
        if outfit_preference in ("any", "western"):
            for dress in buckets["western_dress"][:6]:
                for shoe in shoes:
                    base_combo = [dress]
                    if shoe is not None:
                        base_combo.append(shoe)
                    candidates.append(base_combo)

                    if include_casual_layers:
                        for out in buckets["outerwear"][:2]:
                            layered_combo = [dress]
                            if shoe is not None:
                                layered_combo.append(shoe)
                            layered_combo.append(out)
                            candidates.append(layered_combo)

        # 3. Western Formal Suit Archetype: Blazer + Top + Trousers (+ Footwear)
        if outfit_preference in ("any", "western"):
            blazers = [
                i for i in buckets["outerwear"]
                if "blazer" in (i.category or "").lower() or "blazer" in (i.subcategory or "").lower() or "blazer" in (i.name or "").lower()
            ]
            trousers = [
                i for i in buckets["western_bottom"]
                if any(k in (i.name or "").lower() or k in (i.subcategory or "").lower() or k in (i.category or "").lower() for k in ["pants", "trouser", "slacks", "chino", "suit"])
            ]
            if blazers and trousers:
                for blz in blazers[:3]:
                    for top in buckets["western_top"][:5]:
                        for tr in trousers[:4]:
                            for shoe in shoes[:3]:
                                c = [blz, top, tr]
                                if shoe is not None:
                                    c.append(shoe)
                                candidates.append(c)

        # 4. Indian Saree Archetype: Saree (+ Blouse + Footwear)
        if outfit_preference in ("any", "indian"):
            blouses = buckets["indian_blouse"][:3] or [None]
            saree_shoes = [
                i for i in buckets["footwear"]
                if classify_garment(i) == "footwear" and not ("sneakers" in (i.name or "").lower() or "boots" in (i.name or "").lower())
            ]
            s_shoes = saree_shoes[:2] if saree_shoes else shoes[:2]

            for saree in buckets["indian_saree"][:4]:
                for blouse in blouses:
                    for shoe in s_shoes:
                        combo = [saree]
                        if blouse is not None:
                            combo.append(blouse)
                        if shoe is not None:
                            combo.append(shoe)
                        candidates.append(combo)

        # 5. Indian Kurta Archetype: Kurta + Bottom (Indian or Western) (+ Footwear + Dupatta)
        if outfit_preference in ("any", "indian"):
            k_bottoms = buckets["indian_bottom"] or buckets["western_bottom"]
            for kurta in buckets["indian_kurta"][:3]:
                for btm in k_bottoms[:3]:
                    for shoe in shoes[:2]:
                        combo = [kurta, btm]
                        if shoe is not None:
                            combo.append(shoe)
                        if buckets["indian_dupatta"]:
                            combo.append(buckets["indian_dupatta"][0])
                        candidates.append(combo)

        # 6. Indian Kurti Archetype: Kurti + Bottom (+ Footwear + Dupatta)
        if outfit_preference in ("any", "indian"):
            k_bottoms = buckets["indian_bottom"] or buckets["western_bottom"]
            for kurti in buckets["indian_kurti"][:3]:
                for btm in k_bottoms[:3]:
                    for shoe in shoes[:2]:
                        combo = [kurti, btm]
                        if shoe is not None:
                            combo.append(shoe)
                        if buckets["indian_dupatta"]:
                            combo.append(buckets["indian_dupatta"][0])
                        candidates.append(combo)

        # 7. Indian Lehenga Archetype: Lehenga (+ Blouse + Dupatta + Footwear)
        if outfit_preference in ("any", "indian"):
            blouses = buckets["indian_blouse"][:2] or [None]
            for leh in buckets["indian_lehenga"][:2]:
                for blz in blouses:
                    for dup in (buckets["indian_dupatta"][:2] or [None]):
                        for shoe in shoes[:2]:
                            combo = [leh]
                            if blz is not None:
                                combo.append(blz)
                            if dup is not None:
                                combo.append(dup)
                            if shoe is not None:
                                combo.append(shoe)
                            candidates.append(combo)

        # 8. Indian Sherwani Archetype: Sherwani + Bottom (+ Footwear)
        if outfit_preference in ("any", "indian"):
            s_bottoms = buckets["indian_bottom"] or buckets["western_bottom"]
            for sher in buckets["indian_sherwani"][:2]:
                for btm in s_bottoms[:2]:
                    for shoe in shoes[:2]:
                        combo = [sher, btm]
                        if shoe is not None:
                            combo.append(shoe)
                        candidates.append(combo)

        # 9. Fusion Kurti + Denim Archetype: Kurti + Jeans (+ Footwear)
        if outfit_preference in ("any", "fusion"):
            jeans = [i for i in buckets["western_bottom"] if "jeans" in (i.name or "").lower() or "jeans" in (i.category or "").lower() or "denim" in (getattr(i, "material", None) or "").lower()] or buckets["western_bottom"][:2]
            for kurti in (buckets["indian_kurti"] or buckets["indian_kurta"])[:3]:
                for jn in jeans[:2]:
                    for shoe in shoes[:2]:
                        combo = [kurti, jn]
                        if shoe is not None:
                            combo.append(shoe)
                        candidates.append(combo)

        # 10. Fusion Blazer + Kurta Archetype: Blazer + Kurta + Trousers (+ Footwear)
        if outfit_preference in ("any", "fusion"):
            blazers = [
                i for i in buckets["outerwear"]
                if "blazer" in (i.name or "").lower() or "blazer" in (i.category or "").lower()
            ]
            for blz in blazers[:2]:
                for kurta in buckets["indian_kurta"][:2]:
                    for btm in (buckets["indian_bottom"] or buckets["western_bottom"])[:2]:
                        for shoe in shoes[:2]:
                            combo = [blz, kurta, btm]
                            if shoe is not None:
                                combo.append(shoe)
                            candidates.append(combo)

        return candidates

    # ---------------------------------------------------------------------
    # Occasion Hard Filtering
    # ---------------------------------------------------------------------
    def _passes_occasion_hard_filter(self, items: List[Clothing], occasion: str) -> bool:
        occ = (occasion or "").lower()

        # 1. Office / Business meeting / Interview / Presentation (avoid matching 'work' inside 'workout')
        if (
            any(k in occ for k in ["office", "formal", "business", "interview", "presentation"])
            or ("work" in occ and "workout" not in occ)
        ):
            for i in items:
                style = (getattr(i, "style", "") or "").lower()
                name = (i.name or "").lower()
                cat = (i.category or "").lower()
                sub = (getattr(i, "subcategory", "") or "").lower()
                if any(w in name or w in style or w in sub for w in ["gym", "athletic", "sport", "distressed", "ripped", "swim", "sweat"]):
                    return False
                if cat == "shorts" or "shorts" in name or sub == "shorts":
                    return False
                if cat == "shoes" and any(w in name or w in sub for w in ["running", "sport", "trainer", "flip-flop", "sandal"]):
                    return False
                if any(k in occ for k in ["formal", "business", "interview"]) and ("t-shirt" in name or "tee" in name or "hoodie" in name):
                    return False

        # 2. Sports / Gym settings reject non-athletic wear (suits, blazers, sarees, lehengas, sherwanis, dress shoes, loafers, jeans, chinos)
        if any(k in occ for k in ["sport", "gym", "workout", "athletic", "fitness"]):
            for i in items:
                c_type = classify_garment(i)
                name = (i.name or "").lower()
                style = (getattr(i, "style", "") or "").lower()
                sub = (getattr(i, "subcategory", "") or "").lower()
                cat = (i.category or "").lower()
                all_t = f"{name} {style} {sub} {cat}"
                if c_type in ("indian_saree", "indian_lehenga", "indian_sherwani", "indian_blouse", "indian_kurta", "indian_kurti"):
                    return False
                if any(w in all_t for w in ["blazer", "suit", "tuxedo", "oxford", "loafer", "tie", "formal shirt", "chinos", "slacks", "jeans", "denim", "trouser", "heels", "boots", "sandals"]):
                    return False
                is_active = any(w in all_t for w in ["athletic", "gym", "sport", "workout", "runner", "running", "track", "jogger", "sweat", "shorts", "tank", "tee", "t-shirt", "t_shirt", "activewear", "performance", "sneaker", "trainer", "hoodie", "compression"])
                if not is_active:
                    return False

        # 3. Wedding / Festival / Festive settings prefer ethnic or high formality; reject pure gym wear, casual shorts, casual t-shirts & jeans
        if any(k in occ for k in ["wedding", "festive", "traditional", "festival", "function"]):
            for i in items:
                c_type = classify_garment(i)
                name = (i.name or "").lower()
                style = (getattr(i, "style", "") or "").lower()
                sub = (getattr(i, "subcategory", "") or "").lower()
                cat = (i.category or "").lower()
                all_t = f"{name} {style} {sub} {cat}"
                if any(w in all_t for w in ["gym", "sport", "shorts", "distressed", "ripped", "sweatpants", "flip-flop", "runner", "sneakers", "hoodie", "tank top"]):
                    return False
                if any(w in all_t for w in ["t-shirt", "t_shirt", "tee", "jeans", "denim"]):
                    return False

        # 4. Casual Daily / Everyday / College / Travel settings reject heavy bridal lehengas or black-tie sherwanis
        if any(k in occ for k in ["casual", "college", "daily", "errands", "everyday", "travel"]):
            for i in items:
                c_type = classify_garment(i)
                name = (i.name or "").lower()
                if c_type in ("indian_sherwani", "indian_lehenga"):
                    return False
                if any(w in name for w in ["tuxedo", "ballgown"]):
                    return False

        # 5. Party / Date settings reject gym wear and slovenly clothes
        if any(k in occ for k in ["party", "date"]):
            for i in items:
                name = (i.name or "").lower()
                style = (getattr(i, "style", "") or "").lower()
                if any(w in name or w in style for w in ["gym", "sweatpants", "running", "athletic shorts"]):
                    return False

        return True

    # ---------------------------------------------------------------------
    # Deterministic Scoring (Occasion 25%, Cat 20%, Color 20%, Style 15%,
    # Formality 10%, Season 5%, Pref/Rotation 5%)
    # ---------------------------------------------------------------------
    def _score_candidate_deterministic(
        self,
        items: List[Clothing],
        target_occasion: str,
        target_season: str,
        temp: float,
        rain_prob: int,
        condition: str,
        user_pref: Any,
        learned_pref: Any,
        preferred_colors: List[str],
        recent_outfit_ids: Set[UUID],
        feels_like: float = 22.0,
        humidity: int = 50,
        wind_speed: float = 5.0,
    ) -> Dict[str, Any]:
        # 1. Occasion Match (Weight: 25% / 0.25)
        score_occasion = self._compute_occasion_score(items, target_occasion)

        # 2. Category Balance & Completeness (Weight: 20% / 0.20)
        score_category = self._compute_category_balance_score(items)

        # 3. Color Harmony (Weight: 20% / 0.20)
        score_color, color_explanation = self._compute_color_harmony_score(items)

        # 4. Style Compatibility (Weight: 15% / 0.15)
        score_style = self._compute_style_compatibility_score(items)

        # 5. Formality Alignment (Weight: 10% / 0.10)
        formalities = [get_garment_formality(i) for i in items]
        delta_formality = max(formalities) - min(formalities) if formalities else 0.0
        score_formality = max(0.5, 1.0 - delta_formality)

        # 6. Season & Climate Calibration (Weight: 5% / 0.05)
        score_season = self._compute_season_score(
            items=items,
            target_season=target_season,
            temp=temp,
            feels_like=feels_like,
            humidity=humidity,
            wind_speed=wind_speed,
            rain_prob=rain_prob,
            condition=condition,
        )

        # 7. Personal Preference & Underused Rotation Bonus (Weight: 5% / 0.05)
        score_pref = self._compute_preference_rotation_bonus(items, preferred_colors, user_pref)

        # Total Weighted Aggregation
        total = (
            score_occasion * 0.25 +
            score_category * 0.20 +
            score_color * 0.20 +
            score_style * 0.15 +
            score_formality * 0.10 +
            score_season * 0.05 +
            score_pref * 0.05
        )

        # Apply Repetition Penalty if identical items were recently recommended
        outfit_sig_ids = [i.id for i in items]
        if any(oid in recent_outfit_ids for oid in outfit_sig_ids):
            total -= 0.10

        total_clamped = max(0.55, min(0.99, round(total, 3)))

        # Natural Language Explanations
        explanations = self._generate_deterministic_explanations(
            items=items,
            target_occasion=target_occasion,
            temp=temp,
            condition=condition,
            delta_formality=delta_formality,
            color_explanation=color_explanation,
            score_occasion=score_occasion,
        )

        reasoning = {
            "occasion_match": round(score_occasion, 2),
            "category_completeness": round(score_category, 2),
            "color_harmony": round(score_color, 2),
            "style_compatibility": round(score_style, 2),
            "formality_alignment": round(score_formality, 2),
            "season_suitability": round(score_season, 2),
            "preference_rotation": round(score_pref, 2),
            "compatibility": total_clamped,
        }

        context = {
            "weather": condition,
            "temperature": temp,
            "occasion": target_occasion,
            "season": target_season,
            "delta_formality": round(delta_formality, 2),
            "reasons": explanations["reasons"],
        }

        return {
            "total_score": total_clamped,
            "reasoning": reasoning,
            "score_breakdown": dict(reasoning),
            "context": context,
            "reasons": explanations["reasons"],
            "explanations": explanations,
        }

    # ---------------------------------------------------------------------
    # Individual Scoring Dimensions
    # ---------------------------------------------------------------------
    def _compute_occasion_score(self, items: List[Clothing], occasion: str, custom_occasion: Optional[str] = None) -> float:
        from app.core.taxonomy import extract_garment_occasion_profile, normalize_occasion

        occ = (occasion or "").lower()
        canon_def = normalize_occasion(occasion)
        canon_occ = canon_def.id if canon_def else occ.strip()
        custom_txt = (custom_occasion or "").lower()
        scores = []
        for i in items:
            it_occ = (i.occasion or "").lower()
            it_style = (getattr(i, "style", "") or "").lower()
            c_type = classify_garment(i)
            name = (i.name or "").lower()
            sub = (getattr(i, "subcategory", "") or "").lower()
            f = get_garment_formality(i)
            occ_prof = extract_garment_occasion_profile(i)

            # 1. Business meeting: structured, formal, commanding
            if "business" in occ:
                if c_type == "outerwear" and "blazer" in name:
                    scores.append(0.99)
                elif c_type == "western_top" and any(k in name or k in sub for k in ["shirt", "oxford", "button"]):
                    scores.append(0.98)
                elif c_type == "western_bottom" and any(k in name or k in sub for k in ["trouser", "pant", "slacks", "chino"]):
                    scores.append(0.97)
                elif c_type == "footwear" and any(k in name or k in sub for k in ["oxford", "derby", "loafer", "formal"]):
                    scores.append(0.98)
                elif f >= 0.70:
                    scores.append(0.88)
                elif f >= 0.50:
                    scores.append(0.60)
                else:
                    scores.append(0.20)

            # 2. Presentation: neat, authoritative, well-coordinated
            elif "presentation" in occ:
                if c_type == "outerwear" and "blazer" in name:
                    scores.append(0.98)
                elif c_type in ("western_top", "western_dress") and any(k in name or k in it_style or k in sub for k in ["shirt", "blouse", "formal", "tailored"]):
                    scores.append(0.97)
                elif c_type in ("western_bottom", "indian_kurta"):
                    scores.append(0.95)
                elif f >= 0.65:
                    scores.append(0.88)
                else:
                    scores.append(0.30)

            # 3. Interview: conservative, highly polished, formal
            elif "interview" in occ:
                if c_type == "outerwear" and any(k in name for k in ["blazer", "suit"]):
                    scores.append(0.99)
                elif c_type == "western_top" and any(k in name or k in sub for k in ["shirt", "white", "blue", "formal"]):
                    scores.append(0.98)
                elif c_type == "western_bottom" and any(k in name or k in sub for k in ["trouser", "pant", "slacks"]):
                    scores.append(0.98)
                elif f >= 0.75:
                    scores.append(0.90)
                else:
                    scores.append(0.20)

            # 4. Formal event: black-tie, high elegance, gala
            elif any(k in occ for k in ["formal event", "black tie", "gala"]):
                if c_type in ("indian_saree", "indian_lehenga", "indian_sherwani"):
                    scores.append(0.99)
                elif c_type == "outerwear" and any(k in name for k in ["blazer", "suit", "tuxedo"]):
                    scores.append(0.98)
                elif c_type == "western_dress" and f >= 0.80:
                    scores.append(0.98)
                elif f >= 0.80:
                    scores.append(0.92)
                else:
                    scores.append(0.25)

            # 5. Office / Work: smart casual, polished everyday professional
            elif any(k in occ for k in ["work", "office"]):
                if c_type in ("outerwear", "western_top", "western_bottom") and any(k in name or k in sub for k in ["shirt", "pants", "trousers", "blazer", "chino", "polo"]):
                    scores.append(0.98)
                elif c_type in ("indian_kurti", "indian_kurta"):
                    scores.append(0.95)
                elif c_type == "western_dress" and f >= 0.60:
                    scores.append(0.96)
                elif c_type == "western_bottom" and "jeans" in name and not any(k in name for k in ["ripped", "distressed"]):
                    scores.append(0.75)
                elif f >= 0.55:
                    scores.append(0.85)
                else:
                    scores.append(0.25)

            # 6. Wedding: rich textures, ethnic attire, high celebration
            elif "wedding" in occ:
                if c_type in ("indian_saree", "indian_lehenga", "indian_sherwani", "indian_blouse", "indian_dupatta"):
                    scores.append(0.99)
                elif c_type in ("indian_kurta", "indian_kurti"):
                    scores.append(0.95)
                elif c_type == "outerwear" and any(k in name for k in ["blazer", "suit"]):
                    scores.append(0.92)
                elif f >= 0.85:
                    scores.append(0.85)
                else:
                    scores.append(0.25)

            # 7. Festival: festive ethnic, vibrant drapes & kurtas
            elif any(k in occ for k in ["festival", "festive", "traditional"]):
                if c_type in ("indian_kurta", "indian_kurti", "indian_saree", "indian_bottom"):
                    scores.append(0.98)
                elif "ethnic" in it_style or "traditional" in it_style:
                    scores.append(0.96)
                elif f >= 0.70:
                    scores.append(0.85)
                else:
                    scores.append(0.35)

            # 8. Party: chic statement pieces, evening elegance
            elif "party" in occ:
                if c_type in ("western_dress", "outerwear") or any(k in it_style for k in ["party", "chic", "bold"]):
                    scores.append(0.98)
                elif any(k in name for k in ["blazer", "jacket", "leather", "black", "silk", "chelsea", "boot"]):
                    scores.append(0.96)
                elif c_type == "western_bottom" and any(k in name for k in ["black", "dark"]):
                    scores.append(0.90)
                elif f >= 0.50 and not any(k in name for k in ["gym", "athletic", "track"]):
                    scores.append(0.80)
                else:
                    scores.append(0.25)

            # 9. Date: flattering, coordinated, elegant
            elif any(k in occ for k in ["date", "dinner"]):
                if "chic" in it_style or "elegant" in it_style or c_type in ("western_dress", "indian_saree"):
                    scores.append(0.98)
                elif c_type in ("outerwear", "western_top") and any(k in name for k in ["blazer", "shirt", "blouse", "knit", "polo"]):
                    scores.append(0.96)
                elif c_type in ("western_bottom", "footwear") and any(k in name for k in ["chino", "trouser", "dark", "chelsea", "loafer"]):
                    scores.append(0.95)
                elif f >= 0.45 and not any(k in name for k in ["gym", "sweat"]):
                    scores.append(0.80)
                else:
                    scores.append(0.25)

            # 10. Family gathering: comfortable smart-casual or neat ethnic
            elif "family" in occ:
                if c_type in ("indian_kurta", "indian_kurti", "western_dress") or any(k in it_style for k in ["modest", "casual", "smart"]):
                    scores.append(0.97)
                elif any(k in name for k in ["polo", "shirt", "chino"]):
                    scores.append(0.95)
                elif f >= 0.40 and f <= 0.75:
                    scores.append(0.88)
                else:
                    scores.append(0.40)

            # 11. Gym / Sports: activewear, athletic tees, track pants
            elif any(k in occ for k in ["sport", "gym", "workout", "athletic", "fitness"]):
                if any(k in name or k in it_style or k in sub for k in ["athletic", "gym", "sport", "runner", "sneakers", "hoodie", "shorts", "tee", "active", "track"]):
                    scores.append(0.99)
                elif c_type in ("western_top", "western_bottom") and f <= 0.35:
                    scores.append(0.85)
                else:
                    scores.append(0.15)

            # 12. Travel: breathable, stretchy, comfortable layers
            elif "travel" in occ:
                if any(k in name or k in it_style or k in sub for k in ["casual", "sneakers", "jeans", "hoodie", "jacket", "comfortable", "overshirt", "chinos"]):
                    scores.append(0.98)
                elif f <= 0.55:
                    scores.append(0.88)
                else:
                    scores.append(0.25)

            # 13. College: youth, casual ease, denim, sneakers, kurtis
            elif "college" in occ:
                if any(k in name or k in it_style or k in sub for k in ["casual", "sneakers", "jeans", "tee", "kurti", "hoodie", "streetwear", "polo", "chinos"]):
                    scores.append(0.98)
                elif f <= 0.60:
                    scores.append(0.88)
                else:
                    scores.append(0.25)

            # 14. Casual outing: relaxed weekend aesthetics, smart casual
            elif any(k in occ for k in ["outing", "casual outing"]):
                if any(k in name or k in it_style or k in sub for k in ["casual", "smart", "sneakers", "jeans", "overshirt", "polo", "linen", "chino"]):
                    scores.append(0.98)
                elif f <= 0.65:
                    scores.append(0.88)
                else:
                    scores.append(0.30)

            # 15. Custom occasion: keyword-driven scoring
            elif "custom" in occ and custom_txt:
                if any(w in custom_txt for w in ["beach", "pool", "summer"]) and any(w in name for w in ["shorts", "linen", "tee", "sandal"]):
                    scores.append(0.98)
                elif any(w in custom_txt for w in ["gala", "dinner", "formal"]) and f >= 0.75:
                    scores.append(0.98)
                elif any(w in custom_txt for w in ["hike", "trek", "outdoor"]) and any(w in name for w in ["sport", "athletic", "sneaker", "jacket"]):
                    scores.append(0.98)
                elif f <= 0.65:
                    scores.append(0.88)
                else:
                    scores.append(0.50)

            # 16. Everyday: comfortable versatile capsule
            else:
                if f <= 0.60 and not any(k in name for k in ["tuxedo", "bridal", "sherwani"]):
                    scores.append(0.96)
                elif f <= 0.80:
                    scores.append(0.75)
                else:
                    scores.append(0.25)

            # Calibrate with predefined multi-occasion metadata stored at upload/edit time
            if scores:
                heur = scores[-1]
                if canon_occ in occ_prof["explicit_whitelist"] and heur >= 0.40:
                    cal = max(heur, 0.92)
                    ev = occ_prof["occasion_evals"].get(canon_occ)
                    if isinstance(ev, dict) and ev.get("score") is not None:
                        try:
                            cal = max(cal, min(0.99, 0.86 + 0.12 * float(ev["score"])))
                        except (TypeError, ValueError):
                            pass
                    v_count = occ_prof["versatility_count"]
                    if v_count == 1:
                        cal = min(0.99, cal + 0.015)
                    elif v_count >= 3:
                        cal = max(0.85, cal - 0.004 * min(4, v_count - 2))
                    scores[-1] = round(cal, 4)
                elif canon_occ in occ_prof["all_exact_occasions"] and heur >= 0.40:
                    scores[-1] = round(max(heur, 0.88), 4)
                elif canon_occ in occ_prof["possible_occasions"] and heur >= 0.35:
                    scores[-1] = round(max(min(heur, 0.84), 0.74), 4)

        return sum(scores) / len(scores) if scores else 0.85

    def _compute_category_balance_score(self, items: List[Clothing]) -> float:
        types = set(classify_garment(i) for i in items)
        has_footwear = "footwear" in types

        # Saree ensemble
        if "indian_saree" in types:
            if "indian_blouse" in types:
                return 0.98 if has_footwear else 0.95
            return 0.94 if has_footwear else 0.91

        # Lehenga ensemble
        if "indian_lehenga" in types:
            return 0.98 if ("indian_blouse" in types and has_footwear) else 0.94

        # Western formal suit
        if "outerwear" in types and "western_top" in types and "western_bottom" in types:
            return 0.98 if has_footwear else 0.95

        # Western two-piece
        if "western_top" in types and "western_bottom" in types:
            base = 0.96 if ("outerwear" in types or "accessory" in types) else 0.93
            return base if has_footwear else (base - 0.02)

        # Western dress
        if "western_dress" in types:
            base = 0.96 if ("outerwear" in types or "accessory" in types) else 0.93
            return base if has_footwear else (base - 0.02)

        # Kurta / Kurti
        if ("indian_kurta" in types or "indian_kurti" in types) and ("indian_bottom" in types or "western_bottom" in types):
            base = 0.96 if "indian_dupatta" in types else 0.93
            return base if has_footwear else (base - 0.02)

        return 0.88

    def _compute_color_harmony_score(self, items: List[Clothing]) -> Tuple[float, str]:
        colors = [c.lower().strip() for c in (i.color for i in items if i.color)]
        if not colors:
            return 0.90, "Neutral and balanced tones"

        unique_colors = list(dict.fromkeys(colors))
        non_neutrals = [c for c in unique_colors if c not in NEUTRAL_COLORS]

        # All neutrals
        if len(non_neutrals) == 0:
            return 0.97, f"Monochromatic neutral palette of {' & '.join([c.title() for c in unique_colors])}"

        # 1 Accent + Neutrals
        if len(non_neutrals) == 1:
            accent = non_neutrals[0].title()
            return 0.94, f"Neutral palette anchored by an expressive {accent} accent"

        # 2 Non-neutrals: check harmonious / complementary pairs
        if len(non_neutrals) == 2:
            pair = (non_neutrals[0], non_neutrals[1])
            if pair in HARMONIOUS_COLOR_PAIRS:
                return 0.95, f"Complementary harmony between {pair[0].title()} and {pair[1].title()}"
            return 0.88, f"Dual accent contrast between {non_neutrals[0].title()} and {non_neutrals[1].title()}"

        # 3+ Non-neutrals: visual dissonance risk
        return 0.72, f"Multi-color assemblage ({', '.join([c.title() for c in non_neutrals])})"

    def _compute_style_compatibility_score(self, items: List[Clothing]) -> float:
        styles = [getattr(i, "style", None) or "Casual" for i in items]
        unique_styles = set(s.lower() for s in styles)
        if len(unique_styles) <= 1:
            return 0.98
        elif len(unique_styles) == 2:
            return 0.92
        return 0.82

    def _compute_season_score(
        self,
        items: List[Clothing],
        target_season: str,
        temp: float = 22.0,
        feels_like: float = 22.0,
        humidity: int = 50,
        wind_speed: float = 5.0,
        rain_prob: int = 10,
        condition: str = "Pleasant",
    ) -> float:
        tgt = target_season.lower()
        matches = 0
        for i in items:
            season = (i.season or "All-Season").lower()
            if "all" in season or tgt in season:
                matches += 1
        base_score = matches / len(items) if items else 0.85

        # Micro-climate adjustment based on deterministic weather rules
        adj = 0.0
        cond_l = (condition or "").lower()
        is_rain = rain_prob >= 40 or any(k in cond_l for k in ("rain", "drizzle", "storm", "shower"))

        # Hot weather (>=26°C or feels_like >=27°C): prefer breathable fabrics & light colors, penalize heavy layers
        if temp >= 26.0 or feels_like >= 27.0:
            for it in items:
                mat = (getattr(it, "material", None) or getattr(it, "fabric", "") or "").lower()
                name_cat = f"{getattr(it, 'name', '') or ''} {getattr(it, 'category', '') or ''} {getattr(it, 'subcategory', '') or ''}".lower()
                col = (getattr(it, "color", "") or "").lower()
                if any(b in mat for b in ("linen", "cotton", "silk", "rayon", "viscose", "chambray")):
                    adj += 0.04
                if any(lc in col for lc in ("white", "beige", "cream", "pastel", "light blue", "ivory", "khaki")):
                    adj += 0.02
                if classify_garment(it) == "outerwear" or any(h in mat or h in name_cat for h in ("wool", "cashmere", "fleece", "corduroy", "down", "puffer", "parka", "heavy coat", "sweater", "hoodie")):
                    adj -= 0.14
        # Cold weather (<=15°C or feels_like <=14°C): require/reward layering and warm fabrics
        elif temp <= 15.0 or feels_like <= 14.0:
            has_layer = any(
                classify_garment(it) in ("outerwear", "layer")
                or (getattr(it, "category", "") or "").lower() in ("jackets", "coats", "sweaters", "cardigans", "outerwear")
                or any(k in (getattr(it, "name", "") or "").lower() for k in ("jacket", "coat", "sweater", "hoodie", "blazer", "cardigan"))
                for it in items
            )
            adj += 0.14 if has_layer else -0.12
            for it in items:
                mat = (getattr(it, "material", None) or getattr(it, "fabric", "") or "").lower()
                if any(w in mat for w in ("wool", "cashmere", "fleece", "denim", "leather", "corduroy")):
                    adj += 0.03
        # Rainy / Wet weather: reward water-resistant & closed shoes, penalize suede/silk/open sandals
        if is_rain:
            for it in items:
                mat = (getattr(it, "material", None) or getattr(it, "fabric", "") or "").lower()
                name_sub = f"{getattr(it, 'name', '') or ''} {getattr(it, 'subcategory', '') or ''}".lower()
                if any(r in mat or r in name_sub for r in ("nylon", "polyester", "waterproof", "leather", "trench", "rain", "boots")):
                    adj += 0.05
                elif any(v in mat or v in name_sub for v in ("suede", "raw silk", "velvet", "sandal", "flip_flop", "open")):
                    adj -= 0.12
        # High humidity (>=65%): reward breathable relaxed silhouettes
        if humidity >= 65:
            for it in items:
                fit = (getattr(it, "fit", "") or "").lower()
                if "loose" in fit or "oversized" in fit or "relaxed" in fit:
                    adj += 0.03
        # High wind (>=20 km/h): reward outerwear
        if wind_speed >= 20.0:
            if any(classify_garment(it) == "outerwear" for it in items):
                adj += 0.05

        return max(0.35, min(1.0, round(base_score + adj, 3)))

    def _compute_preference_rotation_bonus(
        self,
        items: List[Clothing],
        preferred_colors: List[str],
        user_pref: Any,
    ) -> float:
        bonus = 0.75

        # 1. Preferred colors match
        pref_set = set(c.lower().strip() for c in preferred_colors)
        if user_pref and getattr(user_pref, "preferred_colors", None):
            for c in user_pref.preferred_colors:
                pref_set.add(c.lower().strip())

        if pref_set:
            has_pref = any((i.color or "").lower().strip() in pref_set for i in items)
            if has_pref:
                bonus += 0.08

        # 2. Preferred styles match from onboarding
        if user_pref and getattr(user_pref, "preferred_styles", None):
            user_styles = set(s.lower().strip() for s in user_pref.preferred_styles)
            # Map common onboarding styles
            has_style_match = False
            for i in items:
                it_style = (getattr(i, "style", None) or "").lower().strip()
                cat = (getattr(i, "category", None) or "").lower().strip()
                name = (getattr(i, "name", None) or "").lower().strip()

                if it_style in user_styles:
                    has_style_match = True
                    break
                if "minimalist" in user_styles and (it_style in ("minimal", "minimalist", "clean") or (getattr(i, "pattern", "") or "").lower() == "solid"):
                    has_style_match = True
                    break
                if any(es in user_styles for es in ("traditional indian", "ethnic fusion")) and any(k in name or k in cat for k in ("saree", "kurta", "kurti", "lehenga", "ethnic")):
                    has_style_match = True
                    break
                if "streetwear" in user_styles and any(k in name or k in cat for k in ("sneaker", "hoodie", "tee", "cargo", "oversized")):
                    has_style_match = True
                    break
            if has_style_match:
                bonus += 0.08

        # 3. Preferred categories match
        if user_pref and getattr(user_pref, "preferred_categories", None):
            user_cats = set(c.lower().strip() for c in user_pref.preferred_categories)
            if any((getattr(i, "category", "") or "").lower().strip() in user_cats or (getattr(i, "name", "") or "").lower().strip() in user_cats for i in items):
                bonus += 0.05

        # 4. Underused wear rotation bonus: reward unworn pieces (wear_count <= 1)
        unworn_count = sum(1 for i in items if (getattr(i, "wear_count", 0) or 0) <= 1)
        if unworn_count > 0:
            bonus += 0.06  # Encourages capsule wardrobe rotation

        return min(1.0, bonus)

    # ---------------------------------------------------------------------
    # Deterministic Natural Language Explanations
    # ---------------------------------------------------------------------
    def _generate_deterministic_explanations(
        self,
        items: List[Clothing],
        target_occasion: str,
        temp: float,
        condition: str,
        delta_formality: float,
        color_explanation: str,
        score_occasion: float,
    ) -> Dict[str, Any]:
        # Formality description
        if delta_formality <= 0.15:
            formality_desc = f"Exceptional formality coherence (variance: {delta_formality:.2f}) delivering effortless polish."
        else:
            formality_desc = f"Smart formality balance (variance: {delta_formality:.2f}) aligning top and bottom silhouettes."

        # Climate description (only reference live climate when weather was actually fetched)
        if not condition or condition in ("Neutral", "Ignored"):
            climate_desc = "Versatile all-season composition suitable for indoor and transitional settings."
        elif temp < 14.0:
            climate_desc = f"Layered thermal protection calibrated for cool {temp:.1f}°C {condition}."
        elif temp > 24.0:
            climate_desc = f"Lightweight breathability calibrated for warm {temp:.1f}°C {condition}."
        else:
            climate_desc = f"Optimal climate balance calibrated for pleasant {temp:.1f}°C {condition}."

        # Occasion description
        occasion_desc = f"Silhouette tailored specifically for {target_occasion}."

        # Underused rotation notice
        least_worn = min(items, key=lambda x: getattr(x, "wear_count", 0) or 0)
        wear_desc = f"Rotates your staple {least_worn.name} ({getattr(least_worn, 'wear_count', 0) or 0} recorded wears)."

        reasons = [
            color_explanation,
            occasion_desc,
            climate_desc,
            wear_desc,
        ]

        overall_rationale = (
            f"Curated {target_occasion} look. {color_explanation}. {climate_desc}"
        )

        return {
            "color_explanation": color_explanation,
            "occasion_explanation": occasion_desc,
            "weather_explanation": climate_desc,
            "formality_explanation": formality_desc,
            "reasons": reasons,
            "overall_rationale": overall_rationale,
        }

    # ---------------------------------------------------------------------
    # Listing & Single Retrieval
    # ---------------------------------------------------------------------
    def list_recommendations(
        self, user_id: UUID, limit: int = 20, offset: int = 0
    ) -> List[Recommendation]:
        recs = (
            self.db.query(Recommendation)
            .options(joinedload(Recommendation.outfit).joinedload(Outfit.clothing_items))
            .filter(Recommendation.user_id == user_id)
            .order_by(Recommendation.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return recs

    def get_recommendation(self, recommendation_id: UUID, user_id: UUID) -> Recommendation:
        rec = (
            self.db.query(Recommendation)
            .options(joinedload(Recommendation.outfit).joinedload(Outfit.clothing_items))
            .filter(Recommendation.id == recommendation_id)
            .first()
        )
        if not rec:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recommendation not found",
            )
        if rec.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view this recommendation",
            )
        return rec

    # ---------------------------------------------------------------------
    # Phase 3 Accept Recommendation (Associates with Calendar Event Idempotently)
    # ---------------------------------------------------------------------
    def accept_recommendation(
        self,
        recommendation_id: UUID,
        user_id: UUID,
        calendar_event_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Idempotently accepts a recommendation and associates outfit_id and recommendation_id
        to the target calendar event in Neon PostgreSQL. Does not duplicate events.
        """
        rec = self.get_recommendation(recommendation_id, user_id)

        target_event: Optional[CalendarEvent] = None

        if calendar_event_id:
            target_event = self.calendar_repo.get_by_id(calendar_event_id, user_id=user_id)
            if not target_event or target_event.user_id != user_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Specified calendar event was not found",
                )

        if not target_event:
            # Check if this recommendation is already attached to a calendar event
            existing_event = self.calendar_repo.get_by_recommendation_and_date(
                recommendation_id=rec.id,
                event_date=date.today(),
                user_id=user_id,
            )
            if existing_event:
                target_event = existing_event

        if not target_event:
            # Look for an upcoming or today's scheduled event to associate
            events = self.calendar_repo.list_for_user(
                user_id=user_id,
                start_date=date.today(),
                status="scheduled",
                limit=1,
            )
            if events:
                target_event = events[0]

        if not target_event:
            # Create a planned calendar event for today
            target_event = self.calendar_repo.create(
                user_id=user_id,
                event_date=date.today(),
                event_type="planned_outfit",
                outfit_id=rec.outfit_id,
                recommendation_id=rec.id,
                occasion=rec.occasion or "Casual Daily",
                notes=f"Accepted AI Recommendation ({rec.score * 100:.0f}% match)",
                status="scheduled",
            )
        else:
            # Idempotently update existing calendar event
            target_event = self.calendar_repo.update(
                target_event,
                outfit_id=rec.outfit_id,
                recommendation_id=rec.id,
                occasion=target_event.occasion or rec.occasion or "Casual Daily",
                status="scheduled",
            )

        # Record acceptance in feedback + update learned preferences
        self.rec_repo.save_feedback(
            user_id=user_id,
            recommendation_id=rec.id,
            action="accept",
            feedback_value=1.0,
        )
        try:
            self.personalization_service.record_feedback(
                user_id=user_id,
                recommendation=rec,
                action="save",
            )
        except Exception:
            pass

        calendar_dict = {
            "id": str(target_event.id),
            "event_date": str(target_event.event_date),
            "start_time": str(target_event.start_time) if target_event.start_time else None,
            "occasion": target_event.occasion,
            "status": target_event.status,
            "outfit_id": str(target_event.outfit_id) if target_event.outfit_id else None,
            "recommendation_id": str(target_event.recommendation_id) if target_event.recommendation_id else None,
        }

        return {
            "recommendation_id": rec.id,
            "calendar_event_id": target_event.id,
            "outfit_id": rec.outfit_id,
            "status": "accepted",
            "message": "Recommendation accepted and associated with calendar event in Neon PostgreSQL",
            "recommendation": rec,
            "calendar_event": calendar_dict,
        }

    # ---------------------------------------------------------------------
    # Phase 3 Dismiss Recommendation
    # ---------------------------------------------------------------------
    def dismiss_recommendation(
        self,
        recommendation_id: UUID,
        user_id: UUID,
    ) -> Dict[str, Any]:
        rec = self.get_recommendation(recommendation_id, user_id)
        self.rec_repo.save_feedback(
            user_id=user_id,
            recommendation_id=rec.id,
            action="reject",
            feedback_value=-1.0,
        )
        try:
            self.personalization_service.record_feedback(
                user_id=user_id,
                recommendation=rec,
                action="reject",
            )
            SuggestionCacheRepository(self.db).invalidate_user_caches(user_id)
        except Exception:
            pass
        return {
            "status": "dismissed",
            "recommendation_id": rec.id,
            "message": "Recommendation dismissed successfully",
        }

    # ---------------------------------------------------------------------
    # Legacy / Daily Fit Backward Compatibility
    # ---------------------------------------------------------------------
    async def generate_daily_fit(
        self,
        user_id: UUID,
        city: str = "New York",
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        occasion: str = "Casual Daily",
        variation_seed: int = 0,
    ) -> Recommendation:
        """
        Legacy Daily Fit endpoint. Auto-finds or schedules today's calendar event
        and generates recommendations with the Phase 3 engine.
        """
        # Ensure a calendar event exists for today
        events = self.calendar_repo.list_for_user(
            user_id=user_id,
            start_date=date.today(),
            end_date=date.today(),
            limit=1,
        )
        if events:
            ev = events[0]
        else:
            ev = self.calendar_repo.create(
                user_id=user_id,
                event_date=date.today(),
                event_type="planned_outfit",
                occasion=occasion,
                notes="Daily Fit auto-scheduled session",
                status="scheduled",
            )

        recs = await self.generate_recommendations(
            user_id=user_id,
            calendar_event_id=ev.id,
            occasion=occasion,
            limit=1,
            city=city,
            latitude=latitude,
            longitude=longitude,
        )

        if not recs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unable to generate daily fit recommendations for your wardrobe.",
            )

        idx = variation_seed % len(recs)
        selected = recs[idx]

        # Auto-associate selected outfit with today's event
        self.calendar_repo.update(
            ev,
            outfit_id=selected.outfit_id,
            recommendation_id=selected.id,
        )

        return selected

    # ---------------------------------------------------------------------
    # Phase 4 Wear & Feedback Integration
    # ---------------------------------------------------------------------
    def mark_outfit_as_worn(
        self,
        user_id: UUID,
        outfit_id: UUID,
        recommendation_id: Optional[UUID] = None,
        temperature: Optional[float] = None,
        feels_like: Optional[float] = None,
        humidity: Optional[float] = None,
        weather_condition: Optional[str] = None,
        rain_probability: Optional[float] = None,
        occasion: Optional[str] = None,
        season: Optional[str] = None,
        user_rating: Optional[int] = None,
        target_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        """
        Phase 4: Marks an outfit as worn.
        - Persists wear entry in wear_history in Neon PostgreSQL.
        - Idempotently prevents duplicate wear submissions on the same calendar day.
        - Increments wear count for all constituent clothing items.
        - Feeds the wear event into PersonalizationService for continuous learning.
        """
        outfit = self.outfit_repo.get_by_id(outfit_id, user_id=user_id)
        if not outfit:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Outfit not found or access denied",
            )

        # 1. Record wear entry in repository (idempotent per calendar date; LaundryService handles wear_count increment)
        wear_entry = self.rec_repo.record_wear(
            user_id=user_id,
            outfit_id=outfit_id,
            temperature=temperature,
            feels_like_temperature=feels_like,
            humidity=humidity,
            weather_condition=weather_condition,
            rain_probability=rain_probability,
            occasion=occasion or outfit.occasion,
            season=season or outfit.season,
            user_rating=user_rating,
            increment_wear_count=False,
        )

        is_new = getattr(wear_entry, "_is_new", True)

        # 2. Feed positive signal into personalization service ONLY if newly worn
        if is_new:
            self.personalization_service.record_feedback(
                user_id=user_id,
                outfit=outfit,
                action="wear",
                reason=None,
            )

        # 3. Synchronize with Laundry & Wear Tracking Service (Rule 3.1 & 3.4)
        worn_date = target_date or date.today()
        laundry_service = LaundryService(self.db)
        laundry_res = laundry_service.record_wear(
            user_id=user_id,
            outfit_id=outfit.id,
            target_date=worn_date,
            source="daily_fit",
        )
        try:
            SuggestionCacheRepository(self.db).mark_daily_worn(user_id, worn_date, outfit_id=outfit.id)
        except Exception:
            pass

        # 4. Synchronize actual worn outfit to CalendarEvent (idempotent, never overwrites planned outfit with a different outfit)
        try:
            from app.models.calendar_event import CalendarEvent
            cal_occ = occasion or outfit.occasion or "Everyday"
            existing_cal = (
                self.db.query(CalendarEvent)
                .filter(
                    CalendarEvent.user_id == user_id,
                    CalendarEvent.event_date == worn_date,
                    CalendarEvent.outfit_id == outfit.id,
                )
                .first()
            )
            if existing_cal:
                existing_cal.status = "completed"
                if not existing_cal.occasion:
                    existing_cal.occasion = cal_occ
                if recommendation_id and not existing_cal.recommendation_id:
                    existing_cal.recommendation_id = recommendation_id
            else:
                planned_match = None
                if recommendation_id:
                    planned_match = (
                        self.db.query(CalendarEvent)
                        .filter(
                            CalendarEvent.user_id == user_id,
                            CalendarEvent.event_date == worn_date,
                            CalendarEvent.recommendation_id == recommendation_id,
                        )
                        .first()
                    )
                if planned_match and (planned_match.outfit_id is None or planned_match.outfit_id == outfit.id):
                    planned_match.outfit_id = outfit.id
                    planned_match.status = "completed"
                else:
                    self.db.add(
                        CalendarEvent(
                            user_id=user_id,
                            event_date=worn_date,
                            outfit_id=outfit.id,
                            recommendation_id=recommendation_id,
                            occasion=cal_occ,
                            status="completed",
                            event_source="manual",
                            title=f"Worn: {cal_occ}",
                        )
                    )
            self.db.commit()
        except Exception:
            self.db.rollback()

        item_ids = [item.id for item in (outfit.clothing_items or [])]
        return {
            "success": True,
            "outfit_id": outfit.id,
            "user_id": user_id,
            "worn_at": wear_entry.worn_at if wear_entry else datetime.now(timezone.utc),
            "wear_count_updated": is_new,
            "clothing_items_updated": item_ids if is_new else [],
            "laundry_notifications": laundry_res.get("laundry_notifications", []),
            "message": "Outfit marked as worn. Wear history and personalization updated." if is_new else "Outfit was already marked as worn today.",
        }

    def undo_mark_outfit_as_worn(
        self,
        user_id: UUID,
        outfit_id: UUID,
        recommendation_id: Optional[UUID] = None,
        target_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        """
        Reverts a worn outfit log for the target date (defaults to today):
        - Removes WearHistory entry if present.
        - Undoes WearLog + decrements wear counts and restores clean laundry status.
        - Reverts DailyClothSuggestion status back to active/suggested.
        """
        outfit = self.outfit_repo.get_by_id(outfit_id, user_id=user_id)
        if not outfit:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Outfit not found or access denied",
            )

        undo_date = target_date or date.today()
        history_removed = self.rec_repo.undo_wear(user_id=user_id, outfit_id=outfit_id, worn_on=undo_date)

        laundry_service = LaundryService(self.db)
        laundry_res = laundry_service.undo_wear(
            user_id=user_id,
            outfit_id=outfit.id,
            target_date=undo_date,
        )
        try:
            SuggestionCacheRepository(self.db).unmark_daily_worn(user_id, undo_date, outfit_id=outfit.id)
        except Exception:
            pass

        # Revert CalendarEvent sync for this worn outfit on undo_date
        try:
            from app.models.calendar_event import CalendarEvent
            worn_events = (
                self.db.query(CalendarEvent)
                .filter(
                    CalendarEvent.user_id == user_id,
                    CalendarEvent.event_date == undo_date,
                    CalendarEvent.outfit_id == outfit.id,
                    CalendarEvent.status == "completed",
                )
                .all()
            )
            for ev in worn_events:
                if (ev.title or "").startswith("Worn:"):
                    self.db.delete(ev)
                else:
                    ev.status = "scheduled"
            if worn_events:
                self.db.commit()
        except Exception:
            self.db.rollback()

        undone_items = [UUID(item["id"]) for item in laundry_res.get("items", []) if item.get("id")]
        return {
            "success": True,
            "outfit_id": outfit.id,
            "user_id": user_id,
            "worn_at": datetime.now(timezone.utc),
            "wear_count_updated": bool(undone_items or history_removed),
            "clothing_items_updated": undone_items,
            "message": "Wear log undone and wardrobe wear counts restored.",
        }

    def get_feedback_history(self, user_id: UUID, limit: int = 50) -> List[Any]:
        return self.rec_repo.get_feedback_for_user(user_id=user_id, limit=limit)

    def _enrich_cached_recommendation(
        self,
        rec: Recommendation,
        user_id: UUID,
        occasion: str,
        outfit_items: List[Clothing],
        include_gaps: bool = True,
        include_weather_if_missing: bool = False,
    ) -> Recommendation:
        """Attach complements, weather essentials (when real/cached weather available), gaps, and diagnostics."""
        try:
            from app.services.daily_suggestions_service import DailySuggestionsService
            from app.services.weather_service import weather_service

            daily_sug = DailySuggestionsService(self.db)
            user_wardrobe = self.wardrobe_repo.list_for_user(user_id, limit=250) or []
            user_pref = self.user_repo.get_preferences(user_id)
            try:
                user = self.user_repo.get_by_id(user_id)
            except Exception:
                user = None

            weather_dict: Optional[Dict[str, Any]] = None
            if rec.temperature is not None and rec.weather_condition:
                weather_dict = {
                    "available": True,
                    "temp": rec.temperature,
                    "feels_like": rec.feels_like_temperature or rec.temperature,
                    "rain_probability": rec.rain_probability or 0,
                    "condition": rec.weather_condition,
                }
                rec.weather_suggestions = daily_sug.generate_weather_essentials(
                    weather=weather_dict,
                    user_wardrobe=user_wardrobe,
                    outfit_items=outfit_items,
                )
                rec.weather_status = {"available": True, "temp": rec.temperature, "condition": rec.weather_condition, "status": "live"}
            elif include_weather_if_missing:
                pref_city = getattr(user_pref, "location", None) or getattr(user_pref, "city", None)
                cached_w = weather_service.get_cached_weather_sync(pref_city) if pref_city else None
                if cached_w:
                    weather_dict = dict(cached_w)
                    weather_dict["available"] = True
                    rec.temperature = cached_w.get("temp")
                    rec.feels_like_temperature = cached_w.get("feels_like", cached_w.get("temp"))
                    rec.humidity = cached_w.get("humidity")
                    rec.weather_condition = cached_w.get("weather_condition") or cached_w.get("condition")
                    rec.rain_probability = cached_w.get("rain_probability", 0)
                    rec.weather_suggestions = daily_sug.generate_weather_essentials(
                        weather=weather_dict,
                        user_wardrobe=user_wardrobe,
                        outfit_items=outfit_items,
                    )
                    rec.weather_status = {
                        "available": True,
                        "temp": rec.temperature,
                        "condition": rec.weather_condition,
                        "city": cached_w.get("city") or pref_city,
                        "status": "cached",
                    }
                else:
                    rec.weather_suggestions = []
                    rec.weather_status = {"available": False, "status": "unavailable"}
            else:
                rec.weather_suggestions = []
                rec.weather_status = {"available": False, "status": "unavailable"}

            if outfit_items:
                comp_res = daily_sug.recommend_complements(
                    outfit_items=outfit_items,
                    user_wardrobe=user_wardrobe,
                    user=user,
                    user_pref=user_pref,
                    target_occasion=occasion,
                    weather=weather_dict,
                )
                rec.complements = comp_res.get("items", [])

            if include_gaps:
                gp = daily_sug.get_contextual_gaps_and_products(
                    user_id=user_id,
                    target_occasion=occasion,
                    preloaded_wardrobe=user_wardrobe,
                )
                rec.wardrobe_gaps = gp["wardrobe_gaps"]
                rec.discover_products = gp["discover_products"]
                rec.product_discovery_status = gp["product_discovery_status"]
            rec.model_diagnostics = {"outfit_ranker": extratrees_ranker_service.health()}
        except Exception as exc:
            logger.debug(f"[RecommendationService] Cached enrichment notice: {exc}")
        return rec

    def _hydrate_from_cached_entry(
        self,
        cached_entry: Dict[str, Any],
        user_id: UUID,
        occasion: str,
    ) -> Optional[Recommendation]:
        """Hydrate full Recommendation payload straight from DB without re-running ML or gap analysis."""
        fp = cached_entry.get("full_payload") or {}
        if not fp:
            return None

        status_val = fp.get("status") or cached_entry.get("status") or "active"
        item_ids_raw = fp.get("item_ids") or cached_entry.get("item_ids") or []
        items: List[Clothing] = []
        if item_ids_raw:
            try:
                uuids = [UUID(str(i)) for i in item_ids_raw]
                fetched = (
                    self.db.query(Clothing)
                    .options(joinedload(Clothing.analysis), joinedload(Clothing.media_asset))
                    .filter(Clothing.user_id == user_id, Clothing.id.in_(uuids))
                    .all()
                )
                by_id = {c.id: c for c in fetched}
                items = [by_id[u] for u in uuids if u in by_id]
                if len(items) != len(uuids):
                    return None  # Item was deleted; force clean rebuild
            except Exception:
                return None

        rec_id_raw = fp.get("recommendation_id") or cached_entry.get("id")
        try:
            rec_uuid = UUID(str(rec_id_raw)) if rec_id_raw else uuid.uuid4()
        except Exception:
            rec_uuid = uuid.uuid4()

        outfit = None
        if status_val != "no_items" and items:
            oid_raw = fp.get("outfit_id")
            try:
                oid = UUID(str(oid_raw)) if oid_raw else uuid.uuid4()
            except Exception:
                oid = uuid.uuid4()
            outfit = _build_readonly_outfit_dto(
                outfit_id=oid,
                user_id=user_id,
                name=fp.get("outfit_name") or f"{occasion} Look",
                description=fp.get("outfit_description"),
                occasion=fp.get("outfit_occasion") or occasion,
                season=fp.get("outfit_season") or "All-Season",
                items=items,
            )

        rec = _build_readonly_recommendation_dto(
            rec_id=rec_uuid,
            user_id=user_id,
            outfit=outfit,
            occasion=occasion,
            recommendation_score=fp.get("score", 0.9),
            temperature=fp.get("temperature"),
            feels_like_temperature=fp.get("feels_like_temperature"),
            humidity=fp.get("humidity"),
            weather_condition=fp.get("weather_condition"),
            rain_probability=fp.get("rain_probability"),
            season=fp.get("outfit_season") or "All-Season",
            status_val=status_val,
            can_wear=bool(fp.get("can_wear", status_val == "active")),
            worn_status=fp.get("worn_status", "suggested"),
            reasoning=fp.get("reasoning") or {},
            context=fp.get("context") or {"occasion": occasion, "reasons": fp.get("reasons") or []},
            reasons=fp.get("reasons") or [],
            empty_reason=fp.get("empty_reason"),
            missing_slots=fp.get("missing_slots"),
            missing_components=fp.get("missing_components") or [],
            filter_counts=fp.get("filter_counts"),
            complements=fp.get("complements") or [],
            weather_suggestions=fp.get("weather_suggestions") or [],
            wardrobe_gaps=fp.get("wardrobe_gaps") or [],
            discover_products=fp.get("discover_products") or [],
            product_discovery_status=fp.get("product_discovery_status"),
            weather_status=fp.get("weather_status"),
            is_reused=bool(fp.get("is_reused", status_val in ("reused", "limited", "no_fresh_combinations"))),
            reused_reason=fp.get("reused_reason"),
            fresh_alternatives_available=bool(fp.get("fresh_alternatives_available", status_val == "active")),
            history_window_days=int(fp.get("history_window_days", 7) or 7),
            shown_to_user=bool(fp.get("shown_to_user", True)),
        )
        if status_val != "no_items" and items and fp.get("suggestions_version") != 2:
            self._enrich_cached_recommendation(
                rec,
                user_id,
                occasion,
                items,
                include_gaps=not bool(fp.get("wardrobe_gaps")),
                include_weather_if_missing=(rec.temperature is None),
            )
        return rec

    def get_occasion_availability(
        self,
        user_id: UUID,
        scope: str = "daily_rotation",
    ) -> Dict[str, Any]:
        """
        Lightweight, data-driven occasion availability analysis using the user's actual
        garments and existing occasion eligibility rules (no expensive generation calls).
        """
        is_vault_scope = (scope or "").lower().strip() == "luxury_vault"
        all_items = self.clothing_repo.get_user_wardrobe(user_id, limit=500)
        laundry_service = LaundryService(self.db)
        laundry_settings = laundry_service.get_settings(user_id)
        today_dt = date.today()

        pool: List[Clothing] = []
        for it in all_items:
            if not getattr(it, "is_finalized", True) or getattr(it, "review_required", False):
                continue
            avail = laundry_service.is_available(it, today_dt, laundry_settings)[0]
            if not avail:
                continue
            in_vault = bool(getattr(it, "is_vault_item", False))
            if is_vault_scope and not in_vault:
                continue
            if not is_vault_scope and in_vault:
                continue
            pool.append(it)

        if is_vault_scope:
            occasions_to_check = [
                ("Wedding", "Wedding"),
                ("Festival & Cultural", "Festival"),
                ("Formal Event", "Formal"),
                ("Gala & Black Tie", "Gala"),
                ("Party & Night Out", "Party"),
                ("Dinner", "Dinner"),
            ]
        else:
            occasions_to_check = [
                ("Everyday", "Everyday"),
                ("Casual Outing", "Casual"),
                ("Office & Work", "Office"),
                ("Business Meeting", "Business"),
                ("Smart Casual", "Smart Casual"),
                ("Formal Event", "Formal"),
                ("Party & Night Out", "Party"),
                ("Wedding", "Wedding"),
                ("Festival & Cultural", "Festival"),
                ("Travel & Airport", "Travel"),
                ("Dinner", "Dinner"),
            ]

        results: List[Dict[str, Any]] = []
        for occ_value, occ_label in occasions_to_check:
            tops = 0
            bottoms = 0
            one_pieces = 0
            footwear = 0
            for item in pool:
                elig, _ = is_garment_eligible_for_occasion(
                    item, occ_value, allow_possibly_suitable=True
                )
                if not elig:
                    continue
                slot = classify_garment(item)
                if slot in ("western_top", "indian_kurta", "indian_kurti", "indian_sherwani"):
                    tops += 1
                elif slot in ("western_bottom", "indian_bottom", "indian_blouse"):
                    bottoms += 1
                elif slot in ("western_dress", "indian_saree", "indian_lehenga"):
                    one_pieces += 1
                elif slot == "footwear":
                    footwear += 1

            has_complete = ((tops >= 1 and bottoms >= 1) or one_pieces >= 1) and footwear >= 1
            missing_category: Optional[str] = None
            message: Optional[str] = None
            if has_complete:
                combo_count = (tops * bottoms) + one_pieces
                avail_status = "available" if combo_count >= 2 else "limited"
            else:
                avail_status = "insufficient"
                target_noun = "Occasion Vault" if is_vault_scope else "wardrobe"
                if (tops == 0 or bottoms == 0) and one_pieces == 0:
                    if tops == 0:
                        missing_category = "top"
                        message = f"Your {target_noun} needs a suitable top or one-piece for {occ_label}."
                    else:
                        missing_category = "bottom"
                        message = f"Your {target_noun} needs suitable bottoms for {occ_label}."
                else:
                    missing_category = "footwear"
                    message = f"Your {target_noun} needs suitable footwear for {occ_label}."

            results.append({
                "occasion": occ_value,
                "label": occ_label,
                "status": avail_status,
                "missing_category": missing_category,
                "message": message,
            })

        return {
            "scope": "luxury_vault" if is_vault_scope else "daily_rotation",
            "total_eligible_items": len(pool),
            "occasions": results,
        }

    def get_active_recommendation(
        self,
        user_id: UUID,
        occasion: str = "Everyday",
        target_date: Optional[date] = None,
        calendar_event_id: Optional[UUID] = None,
        wardrobe_fingerprint: Optional[str] = None,
        fast_cache_only: bool = False,
    ) -> Optional[Recommendation]:
        """
        Retrieves the active persisted recommendation for this user, date, and occasion.
        Respects today's Weekly Planner outfit if already planned, and ensures stability
        across page navigation without re-analyzing unchanged wardrobes.
        """
        import uuid
        target_date = target_date or date.today()
        laundry_service = LaundryService(self.db)
        laundry_service.apply_lazy_returns(user_id, target_date)

        # 0. Dedicated Daily Cloth Suggestion fast-path cache (returns full payload straight from DB)
        expected_fp = wardrobe_fingerprint or compute_wardrobe_fingerprint(self.db, user_id)
        try:
            cache_repo = SuggestionCacheRepository(self.db)
            cached_entry = cache_repo.get_daily_suggestion(
                user_id=user_id,
                suggestion_date=target_date,
                occasion=occasion,
                expected_fingerprint=expected_fp,
                calendar_event_id=calendar_event_id,
            )
            if cached_entry:
                hydrated = self._hydrate_from_cached_entry(cached_entry, user_id, occasion)
                if hydrated is not None:
                    return hydrated
        except Exception as cache_err:
            logger.debug(f"[SuggestionCache] Fast read notice: {cache_err}")

        # 0b. Respect active Weekly Plan for target_date if no daily suggestion is cached
        if calendar_event_id is None:
            try:
                from app.repositories.weekly_plan_repository import WeeklyPlanRepository
                wk_start = target_date - timedelta(days=target_date.weekday())
                wk_plan = WeeklyPlanRepository(self.db).get_by_week(user_id, wk_start)
                if wk_plan and wk_plan.days:
                    plan_day = next((d for d in wk_plan.days if d.plan_date == target_date), None)
                    if plan_day and plan_day.outfit and plan_day.outfit.clothing_items and plan_day.status in ("planned", "accepted", "worn"):
                        plan_items = list(plan_day.outfit.clothing_items)
                        laundry_settings = laundry_service.get_settings(user_id)
                        all_clean = all(laundry_service.is_available(it, target_date, laundry_settings)[0] for it in plan_items)
                        occ_req = (occasion or "Everyday").strip().lower()
                        plan_occ = (plan_day.outfit.occasion or "Everyday").strip().lower()
                        occ_matches = occ_req in ("", "general", "everyday", "casual daily") or occ_req == plan_occ
                        if all_clean and occ_matches:
                            reasons = ["Aligned with your planned outfit for today in Weekly Planner."]
                            resolved_occ = plan_day.outfit.occasion or occasion
                            outfit_dto = _build_readonly_outfit_dto(
                                outfit_id=plan_day.outfit.id,
                                user_id=user_id,
                                name=plan_day.outfit.name,
                                description=plan_day.outfit.description,
                                occasion=resolved_occ,
                                season=plan_day.outfit.season or "All-Season",
                                items=plan_items,
                                image_url=getattr(plan_day.outfit, "image_url", None),
                                created_at=getattr(plan_day.outfit, "created_at", None),
                                updated_at=getattr(plan_day.outfit, "updated_at", None),
                            )
                            rec = _build_readonly_recommendation_dto(
                                rec_id=plan_day.id,
                                user_id=user_id,
                                outfit=outfit_dto,
                                occasion=resolved_occ,
                                recommendation_score=0.92,
                                status_val="active",
                                can_wear=True,
                                worn_status="worn" if plan_day.status == "worn" else "suggested",
                                reasons=reasons,
                                reasoning={"compatibility": 0.92, "occasion": resolved_occ, "from_weekly_plan": True},
                                context={"occasion": resolved_occ, "reasons": reasons, "from_weekly_plan": True},
                            )
                            return self._enrich_cached_recommendation(
                                rec,
                                user_id,
                                resolved_occ,
                                plan_items,
                                include_gaps=True,
                                include_weather_if_missing=True,
                            )
            except Exception as wk_err:
                logger.debug(f"[GetActiveRec] Weekly plan check notice: {wk_err}")

        if fast_cache_only:
            return None

        # 1. Check daily_recommendations persistent storage (Rule 4.3)
        stored = laundry_service.repo.get_daily_recommendation(user_id, target_date, occasion)
        if stored:
            if stored.status == "no_items":
                empty_rec = Recommendation(
                    id=stored.id,
                    user_id=user_id,
                    outfit_id=None,
                    occasion=occasion,
                    recommendation_score=0.0,
                    shown_to_user=False,
                )
                empty_rec.status = "no_items"
                empty_rec.can_wear = False
                empty_rec.empty_reason = stored.empty_reason
                msg = (stored.empty_reason or {}).get("message") or f"No clothes found for {occasion}."
                empty_rec._custom_reasons = [msg]
                empty_rec._custom_context = {
                    "occasion": occasion,
                    "reasons": [msg],
                    "status": "no_items",
                    "empty_reason": stored.empty_reason,
                }
                empty_rec.filter_counts = (stored.empty_reason or {}).get("filter_counts")
                return self._enrich_cached_recommendation(empty_rec, user_id, occasion, [])
            elif stored.status in ("active", "partial_outfit", "stale"):
                if stored.item_ids:
                    items = (
                        self.db.query(Clothing)
                        .options(joinedload(Clothing.analysis), joinedload(Clothing.media_asset))
                        .filter(
                            Clothing.user_id == user_id,
                            Clothing.id.in_([UUID(i) for i in stored.item_ids]),
                        )
                        .all()
                    )
                    if len(items) == len(stored.item_ids):
                        laundry_settings = laundry_service.get_settings(user_id)
                        is_stale = stored.status == "stale" or any(
                            not laundry_service.is_available(it, target_date, laundry_settings)[0]
                            for it in items
                        )
                        db_outfit = None
                        if stored.outfit_hash:
                            try:
                                db_outfit = self.outfit_repo.get_by_id(UUID(stored.outfit_hash), user_id=user_id)
                            except Exception:
                                db_outfit = None
                        outfit_id_val = db_outfit.id if db_outfit else (UUID(stored.outfit_hash) if stored.outfit_hash else uuid.uuid4())
                        outfit_dto = _build_readonly_outfit_dto(
                            outfit_id=outfit_id_val,
                            user_id=user_id,
                            name=getattr(db_outfit, "name", None) or f"{occasion} Look",
                            description=getattr(db_outfit, "description", None),
                            occasion=getattr(db_outfit, "occasion", None) or occasion,
                            season=getattr(db_outfit, "season", None) or "All-Season",
                            items=items,
                            image_url=getattr(db_outfit, "image_url", None),
                            created_at=getattr(db_outfit, "created_at", None),
                            updated_at=getattr(db_outfit, "updated_at", None),
                        )
                        existing_rec = self.db.query(Recommendation).filter(Recommendation.outfit_id == outfit_id_val).first()
                        resolved_status = "stale" if is_stale else stored.status
                        resolved_can_wear = resolved_status == "active"
                        resolved_reasons = [f"Active curated look for {occasion}."]
                        rec = _build_readonly_recommendation_dto(
                            rec_id=existing_rec.id if existing_rec else stored.id,
                            user_id=user_id,
                            outfit=outfit_dto,
                            occasion=occasion,
                            recommendation_score=getattr(existing_rec, "recommendation_score", None) or 0.92,
                            temperature=getattr(existing_rec, "temperature", None),
                            feels_like_temperature=getattr(existing_rec, "feels_like_temperature", None),
                            humidity=getattr(existing_rec, "humidity", None),
                            weather_condition=getattr(existing_rec, "weather_condition", None),
                            rain_probability=getattr(existing_rec, "rain_probability", None),
                            season=outfit_dto.season,
                            created_at=getattr(existing_rec, "created_at", None),
                            status_val=resolved_status,
                            can_wear=resolved_can_wear,
                            missing_slots=(stored.empty_reason or {}).get("missing_slots"),
                            empty_reason=stored.empty_reason,
                            reasons=resolved_reasons,
                            context={
                                "occasion": occasion,
                                "reasons": resolved_reasons,
                                "status": resolved_status,
                                "can_wear": resolved_can_wear,
                            },
                        )
                        return self._enrich_cached_recommendation(rec, user_id, occasion, items)

        # 2. Fallback to querying recent recommendation records
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        query = (
            self.db.query(Recommendation)
            .filter(
                Recommendation.user_id == user_id,
                Recommendation.occasion == occasion,
                Recommendation.shown_to_user.is_(True),
                Recommendation.created_at >= cutoff,
            )
        )
        if calendar_event_id:
            try:
                event = self.calendar_repo.get_by_id(calendar_event_id, user_id=user_id)
                if event and getattr(event, "recommendation_id", None):
                    query = query.filter(Recommendation.id == event.recommendation_id)
            except Exception:
                pass
        rec = query.order_by(Recommendation.created_at.desc()).first()
        if rec and rec.outfit and rec.outfit.clothing_items:
            items = rec.outfit.clothing_items
            if all(
                getattr(i, "processing_status", "completed")
                not in ("queued", "processing", "ready_for_review", "manual_review_required", "failed")
                and not getattr(i, "review_required", False)
                for i in items
            ):
                rec._custom_reasoning = getattr(rec, "_custom_reasoning", {}) or {
                    "compatibility": round(rec.recommendation_score or 0.9, 2),
                    "occasion": occasion,
                }
                rec._custom_context = getattr(rec, "_custom_context", {}) or {
                    "occasion": occasion,
                    "reasons": [f"Active curated look for {occasion}."],
                }
                rec._custom_reasons = getattr(rec, "_custom_reasons", []) or [f"Active curated look for {occasion}."]
                return self._enrich_cached_recommendation(rec, user_id, occasion, items)
        return None
