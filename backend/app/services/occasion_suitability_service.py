"""
Occasion Suitability Service — Canonical Garment-to-Occasion Classification & Compatibility Layer.

Reuses TailorBird's single source of truth in `app.core.taxonomy` (`OCCASION_DEFINITIONS`)
to map raw 9-head MultiTaskEfficientNetB0 predictions (or manual/CV attributes) into:
  - canonical `suitable_occasions` (list of canonical IDs from `OCCASION_DEFINITIONS`)
  - `possibly_suitable_occasions` (borderline canonical IDs flagged for review)
  - `excluded_occasions` (explicitly incompatible canonical IDs)
  - calibrated `formality` grounded strictly in garment structure, silhouette, pattern & usage
  - explicit `suitability_status` (`suitable` | `requires_review` | `unknown`)
  - attribute coherence checks & honest handling when AI inference is unavailable/low-confidence.

Never fabricates classifier confidence, material attributes, or default `"everyday"` tags on unknown items.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.taxonomy import (
    OCCASION_DEFINITIONS,
    OccasionDefinition,
    normalize_occasion,
)

# Tokens representing missing / placeholder / unknown values
_UNKNOWN_TOKENS: Set[str] = {
    "",
    "nan",
    "none",
    "null",
    "unknown",
    "unclassified",
    "n/a",
    "na",
}

# Usage class normalization from MultiTaskEfficientNetB0 `usage` head -> compatibility bucket
_USAGE_MAP: Dict[str, str] = {
    "casual": "casual",
    "casual daily": "casual",
    "everyday": "casual",
    "smart casual": "smart_casual",
    "smart_casual": "smart_casual",
    "formal": "formal",
    "work": "formal",
    "office": "formal",
    "business": "formal",
    "ethnic": "ethnic",
    "traditional": "ethnic",
    "festive": "ethnic",
    "party": "party",
    "evening": "party",
    "sports": "sports",
    "sport": "sports",
    "gym": "sports",
    "active": "sports",
    "home": "home",
    "lounge": "home",
    "loungewear": "home",
    "travel": "travel",
}

# Coherent (master_category -> valid sub_category keywords) consistency table
_MASTER_SUB_EXPECTATIONS: Dict[str, Set[str]] = {
    "footwear": {"shoes", "sandal", "flip flops", "shoe accessories", "socks"},
    "apparel": {"topwear", "bottomwear", "dress", "saree", "apparel set", "innerwear", "loungewear and nightwear"},
    "accessories": {
        "accessories", "bags", "belts", "cufflinks", "eyewear", "gloves", "headwear",
        "jewellery", "mufflers", "scarves", "stoles", "ties", "umbrellas", "wallets", "watches",
    },
    "sporting goods": {"sports equipment", "sports accessories", "water bottle", "wristbands"},
}


def _clean(val: Any) -> str:
    if val is None:
        return ""
    text = str(val).strip()
    return "" if text.lower() in _UNKNOWN_TOKENS else text


def _clean_lower(val: Any) -> str:
    return _clean(val).lower()


@dataclass
class OccasionSuitabilityResult:
    """Structured canonical suitability output for a garment."""

    suitable_occasions: List[str] = field(default_factory=list)
    possibly_suitable_occasions: List[str] = field(default_factory=list)
    excluded_occasions: List[str] = field(default_factory=list)
    primary_occasion_id: Optional[str] = None
    primary_occasion: Optional[str] = None
    suitability_status: str = "unknown"  # suitable | requires_review | unknown
    suitability_score: Optional[float] = None
    formality: Optional[float] = None
    canonical_category: str = "unknown"
    wear_tier: str = "daily"
    wardrobe_groups: List[str] = field(default_factory=lambda: ["daily_work"])
    classification_source: str = "unknown"
    review_reasons: List[str] = field(default_factory=list)
    attribute_consistency: Dict[str, Any] = field(default_factory=dict)
    occasion_evaluations: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "suitable_occasions": list(self.suitable_occasions),
            "possibly_suitable_occasions": list(self.possibly_suitable_occasions),
            "excluded_occasions": list(self.excluded_occasions),
            "primary_occasion_id": self.primary_occasion_id,
            "primary_occasion": self.primary_occasion,
            "suitability_status": self.suitability_status,
            "suitability_score": self.suitability_score,
            "formality": self.formality,
            "canonical_category": self.canonical_category,
            "wear_tier": self.wear_tier,
            "wardrobe_groups": list(self.wardrobe_groups),
            "classification_source": self.classification_source,
            "review_reasons": list(self.review_reasons),
            "attribute_consistency": dict(self.attribute_consistency),
            "occasion_evaluations": dict(self.occasion_evaluations),
        }


class OccasionSuitabilityService:
    """
    Grounds raw model/CV/manual garment attributes into canonical TailorBird occasion
    suitability assignments compatible with `app.core.taxonomy` and `RecommendationService`.
    """

    @staticmethod
    def canonicalize_occasion_list(raw_occasions: Optional[List[str]]) -> List[str]:
        """Normalizes any list of display names or aliases to deduplicated canonical IDs."""
        if not raw_occasions:
            return []
        result: List[str] = []
        seen: Set[str] = set()
        for raw in raw_occasions:
            occ_def = normalize_occasion(raw)
            if occ_def and occ_def.id != "custom" and occ_def.id not in seen:
                seen.add(occ_def.id)
                result.append(occ_def.id)
            elif isinstance(raw, str) and raw.strip().lower() == "custom" and "custom" not in seen:
                seen.add("custom")
                result.append("custom")
        return result

    @staticmethod
    def infer_canonical_category(
        article_type: str,
        sub_category: str,
        master_category: str,
        name: str = "",
    ) -> str:
        """
        Deterministically maps raw model heads / garment labels to TailorBird's
        canonical recommendation archetype category.
        """
        at = _clean_lower(article_type)
        sub = _clean_lower(sub_category)
        mc = _clean_lower(master_category)
        nm = _clean_lower(name)
        text = f"{at} {sub} {nm}".strip()

        if not text and not mc:
            return "unknown"

        # 1. Indian Ethnic
        if any(k in text for k in ("sherwani", "bandhgala", "nehru jacket", "achkan")):
            return "indian_sherwani"
        if any(k in text for k in ("saree", "sarees", "sari")):
            return "indian_saree"
        if any(k in text for k in ("lehenga", "chaniya", "ghagra")):
            return "indian_lehenga"
        if any(k in text for k in ("dupatta", "stole", "stoles")):
            return "indian_dupatta"
        if "kurti" in text or "tunic" in text or "anarkali" in text:
            return "indian_kurti"
        if "kurta" in text:
            return "indian_kurta"
        if any(k in text for k in ("churidar", "salwar", "patiala", "dhoti", "palazzo", "ethnic bottom")):
            return "indian_bottom"
        if "blouse" in text and ("saree" in text or "ethnic" in text):
            return "indian_blouse"

        # 2. Outerwear / Tailored Coats & Suits
        if any(k in text for k in ("blazer", "suit", "suits", "tuxedo", "jacket", "coat", "cardigan", "trench", "waistcoat", "shrug")):
            return "outerwear"

        # 3. Footwear
        if mc == "footwear" or sub in ("shoes", "sandal", "flip flops") or any(
            k in text
            for k in (
                "shoes", "shoe", "sneaker", "sandal", "heel", "flat", "boot", "bootie",
                "loafer", "oxford", "derby", "brogue", "flip flop", "flip-flop", "mojari", "jutti", "slipper",
            )
        ):
            return "footwear"

        # 4. Dress (excluding dress shirt)
        is_dress_shirt = "dress shirt" in text or ("shirt" in text and "dress" in text)
        if not is_dress_shirt and (
            sub == "dress" or any(k in text for k in ("dresses", "dress", "gown", "jumpsuit", "romper", "frock", "nightdress"))
        ):
            return "western_dress"

        # 5. Bottoms
        if sub == "bottomwear" or any(
            k in text
            for k in (
                "jeans", "trousers", "pants", "shorts", "skirt", "leggings", "jeggings",
                "capris", "track pants", "joggers", "sweatpants", "chinos", "slacks", "pyjama", "lounge pants",
            )
        ):
            return "western_bottom"

        # 6. Tops
        if sub == "topwear" or any(
            k in text
            for k in (
                "shirt", "shirts", "tshirt", "t-shirt", "t_shirt", "tee", "top", "tops",
                "sweater", "sweatshirt", "hoodie", "polo", "camisole", "tank", "blouse",
            )
        ):
            return "western_top"

        # 7. Loungewear / Nightwear / Innerwear
        if "loungewear" in sub or "nightwear" in sub or any(k in text for k in ("night suit", "pyjama", "bath robe", "loungewear", "boxer", "brief", "bra")):
            return "loungewear"

        # 8. Accessories & Equipment
        if mc in ("accessories", "personal care", "sporting goods", "home", "free items") or sub in (
            "accessories", "bags", "belts", "cufflinks", "eyewear", "gloves", "headwear",
            "jewellery", "mufflers", "scarves", "ties", "umbrellas", "wallets", "watches",
            "sports equipment", "sports accessories", "fragrance", "perfumes",
        ):
            return "accessory"

        if mc == "apparel":
            return "western_top"
        return "unknown"

    @staticmethod
    def validate_attribute_consistency(
        article_type: str,
        sub_category: str,
        master_category: str,
        usage: str,
        prediction_scores: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Validates semantic coherence across predicted heads and flags missing/conflicting attributes."""
        at = _clean_lower(article_type)
        sub = _clean_lower(sub_category)
        mc = _clean_lower(master_category)
        usg = _clean_lower(usage)

        warnings: List[str] = []
        missing_heads: List[str] = []
        low_conf_heads: List[str] = []

        if not at:
            missing_heads.append("article_type")
        if not mc:
            missing_heads.append("master_category")
        if not sub:
            missing_heads.append("sub_category")

        # Check master_category <-> sub_category mismatch
        if mc in _MASTER_SUB_EXPECTATIONS and sub:
            expected_subs = _MASTER_SUB_EXPECTATIONS[mc]
            if sub not in expected_subs:
                warnings.append(f"Category mismatch: '{master_category}' vs '{sub_category}'")

        # Check obvious structural conflict (e.g. Footwear article under Topwear subCategory)
        if ("shoe" in at or "sandal" in at or "heel" in at or "flip flop" in at) and sub in ("topwear", "bottomwear", "dress"):
            warnings.append(f"Article '{article_type}' conflicts with subcategory '{sub_category}'")
        if ("blazer" in at or "saree" in at or "sherwani" in at or "suit" in at) and usg == "sports":
            warnings.append(f"Formal/ethnic garment '{article_type}' conflicts with usage 'Sports'")
        if ("flip flop" in at or "track pant" in at or "sweatshirt" in at) and usg == "formal":
            warnings.append(f"Casual/athletic garment '{article_type}' conflicts with usage 'Formal'")

        # Check per-head model confidences if provided
        if isinstance(prediction_scores, dict) and prediction_scores:
            for head in ("article_type", "sub_category", "master_category", "usage"):
                head_data = prediction_scores.get(head)
                if isinstance(head_data, dict):
                    conf = head_data.get("confidence")
                    if isinstance(conf, (int, float)) and float(conf) < 0.45:
                        low_conf_heads.append(head)

        return {
            "is_coherent": len(warnings) == 0 and len(missing_heads) == 0,
            "warnings": warnings,
            "missing_heads": missing_heads,
            "low_confidence_heads": low_conf_heads,
        }

    @staticmethod
    def calibrate_formality(
        canonical_category: str,
        article_type: str,
        sub_category: str,
        usage: str,
        pattern: str = "",
        name: str = "",
        explicit_formality: Optional[float] = None,
        preserve_explicit_formality: bool = False,
    ) -> Optional[float]:
        """
        Calibrates garment formality [0.0..1.0] purely from structural garment type,
        silhouette, pattern richness, and usage — never from color alone or arbitrary item names.
        """
        if preserve_explicit_formality and explicit_formality is not None:
            try:
                val = float(explicit_formality)
                if 0.0 <= val <= 1.0:
                    return round(val, 2)
            except (ValueError, TypeError):
                pass

        if canonical_category == "unknown":
            return None

        at = _clean_lower(article_type)
        sub = _clean_lower(sub_category)
        pat = _clean_lower(pattern)
        usg = _USAGE_MAP.get(_clean_lower(usage), "")
        struct_text = f"{at} {sub}".strip()
        if not struct_text:
            struct_text = _clean_lower(name)

        base: float = 0.45

        # Strong garment-structure anchors
        if canonical_category in ("indian_sherwani", "indian_lehenga") or "tuxedo" in struct_text:
            base = 0.90
        elif "gown" in struct_text:
            base = 0.85
        elif canonical_category == "indian_saree":
            base = 0.80
        elif "blazer" in struct_text or ("suits" == at or "suit" in struct_text.split()):
            base = 0.82
        elif canonical_category == "outerwear":
            if any(k in struct_text for k in ("trench", "overcoat", "nehru", "waistcoat")):
                base = 0.72
            elif "hoodie" in struct_text or "sweatshirt" in struct_text:
                base = 0.22
            else:
                base = 0.48
        elif canonical_category == "footwear":
            if any(k in struct_text for k in ("formal", "oxford", "derby", "brogue", "heels")):
                base = 0.78
            elif any(k in struct_text for k in ("loafer", "boot")):
                base = 0.62
            elif any(k in struct_text for k in ("sports shoe", "running", "trainer")):
                base = 0.15
            elif any(k in struct_text for k in ("flip flop", "flip-flop", "slider", "slipper")):
                base = 0.10
            elif "sandal" in struct_text:
                base = 0.35
            else:  # casual shoes / sneakers
                base = 0.32
        elif canonical_category == "western_dress":
            base = 0.68
        elif canonical_category in ("indian_kurta", "indian_kurti", "indian_blouse", "indian_dupatta", "indian_bottom"):
            base = 0.62
        elif canonical_category == "western_top":
            if "dress shirt" in struct_text or ("shirt" in struct_text and "tshirt" not in struct_text and "t-shirt" not in struct_text and "sweatshirt" not in struct_text):
                base = 0.64
            elif "polo" in struct_text or "sweater" in struct_text:
                base = 0.48
            elif any(k in struct_text for k in ("tshirt", "t-shirt", "t_shirt", "tee", "tank", "camisole")):
                base = 0.25
            elif any(k in struct_text for k in ("hoodie", "sweatshirt")):
                base = 0.20
            else:
                base = 0.42
        elif canonical_category == "western_bottom":
            if any(k in struct_text for k in ("trousers", "slacks", "chinos")):
                base = 0.66
            elif "skirt" in struct_text:
                base = 0.55
            elif "jeans" in struct_text:
                base = 0.38
            elif any(k in struct_text for k in ("track pant", "jogger", "sweatpant", "shorts", "capris")):
                base = 0.18
            elif "leggings" in struct_text:
                base = 0.24
            else:
                base = 0.40
        elif canonical_category == "loungewear":
            base = 0.10
        elif canonical_category == "accessory":
            if any(k in struct_text for k in ("tie", "cufflink")):
                base = 0.85
            elif any(k in struct_text for k in ("clutch", "jewellery", "watch")):
                base = 0.60
            elif any(k in struct_text for k in ("cap", "backpack", "sports")):
                base = 0.25
            else:
                base = 0.45

        # Pattern sophistication refinements (never let pattern turn track pants formal)
        if pat in ("embellished", "embroidered", "satin finish", "lace") and base >= 0.40:
            base = min(0.95, base + 0.08)
        elif pat in ("washed", "printed") and canonical_category in ("western_top", "western_bottom") and base < 0.65:
            base = max(0.15, base - 0.05)

        # Usage calibration (bounded shift — garment structure always dominates)
        if usg == "formal" and base >= 0.45:
            base = min(0.95, max(base, 0.72) + 0.05)
        elif usg == "smart_casual":
            base = max(base, 0.50) if base >= 0.35 else base
        elif usg == "ethnic":
            base = max(base, 0.62)
        elif usg == "sports" and base <= 0.45:
            base = min(base, 0.20)
        elif usg == "home":
            base = min(base, 0.18)
        elif usg == "party" and base >= 0.40:
            base = max(base, 0.60)

        return round(max(0.05, min(0.98, base)), 2)

    @classmethod
    def _evaluate_single_occasion(
        cls,
        occ_def: OccasionDefinition,
        canonical_category: str,
        formality: float,
        usage_bucket: str,
        article_type: str,
        sub_category: str,
        pattern: str,
    ) -> Tuple[str, float, str]:
        """
        Evaluates one garment against one canonical OccasionDefinition.
        Returns (status: 'suitable'|'possibly_suitable'|'not_suitable', score: [0..1], reason: str).
        """
        at = _clean_lower(article_type)
        sub = _clean_lower(sub_category)
        pat = _clean_lower(pattern)
        tokens = f"{at} {sub}".strip()

        # 1. Check hard disallowed category / prohibited keyword exclusions
        if canonical_category in occ_def.disallowed_categories:
            return "not_suitable", 0.0, f"{canonical_category} excluded for {occ_def.display_name}"

        for p_word in occ_def.prohibited_items:
            p_clean = p_word.lower().strip()
            if p_clean and p_clean in tokens:
                return "not_suitable", 0.0, f"'{p_word}' prohibited for {occ_def.display_name}"

        # Extra strict domain guards aligning garment types accurately
        if occ_def.id in ("gym", "running", "sports"):
            if canonical_category in (
                "indian_kurta", "indian_kurti", "indian_saree", "indian_lehenga",
                "indian_sherwani", "indian_blouse", "indian_dupatta", "indian_bottom",
                "western_dress",
            ):
                return "not_suitable", 0.0, "Non-athletic silhouette unsuitable for activewear"
            if any(k in tokens for k in ("flip flop", "flip-flop", "sandal", "heel", "loafer", "oxford", "derby", "boot", "jeans", "blazer", "suit", "trousers", "chinos", "dress shirt", "shirt")):
                if "tshirt" not in tokens and "t-shirt" not in tokens and "sweatshirt" not in tokens:
                    return "not_suitable", 0.0, f"'{article_type or canonical_category}' unsuitable for athletic activity"
            is_active = (
                usage_bucket == "sports"
                or any(k in tokens for k in ("sports", "track", "jogger", "sweatpant", "shorts", "tshirt", "t-shirt", "tank", "hoodie", "sweatshirt", "leggings", "running", "casual shoe", "sneaker"))
            )
            if not is_active:
                return "not_suitable", 0.0, "Not recognized as athletic or activewear"

        if occ_def.id in ("office", "business_meeting", "presentation", "interview", "conference", "professional_event"):
            if canonical_category in ("loungewear", "indian_sherwani", "indian_lehenga"):
                return "not_suitable", 0.0, "Inappropriate garment category for professional workplace"
            if any(k in tokens for k in ("tshirt", "t-shirt", "t_shirt", "tee", "hoodie", "sweatshirt", "shorts", "track", "jogger", "flip flop", "flip-flop", "sandal", "camisole", "tank")):
                return "not_suitable", 0.0, "Casual/lounge silhouette unsuitable for professional attire"
            if occ_def.id in ("business_meeting", "interview", "presentation", "professional_event") and "jeans" in tokens:
                return "not_suitable", 0.0, "Denim jeans unsuitable for formal professional setting"
            if occ_def.id == "office" and "jeans" in tokens and formality < 0.45:
                return "possibly_suitable", 0.42, "Smart dark denim may suit casual office dress codes only"

        if occ_def.id in ("wedding", "wedding_reception", "engagement", "gala", "formal_event"):
            if canonical_category in ("loungewear",):
                return "not_suitable", 0.0, "Loungewear unsuitable for formal ceremonial events"
            if any(k in tokens for k in ("tshirt", "t-shirt", "hoodie", "sweatshirt", "shorts", "jeans", "track", "flip flop", "flip-flop", "sports shoe", "sneaker")):
                return "not_suitable", 0.0, "Casual/athletic item unsuitable for formal occasion"
            if occ_def.id in ("wedding", "wedding_reception", "gala") and canonical_category == "footwear":
                if not any(k in tokens for k in ("formal", "oxford", "derby", "heel", "loafer", "boot", "sandal", "jutti", "mojari")):
                    return "not_suitable", 0.0, "Informal footwear unsuitable for formal ceremony"

        if occ_def.id in ("festival", "cultural_event"):
            if any(k in tokens for k in ("shorts", "track", "jogger", "sports shoe", "flip flop", "flip-flop", "loungewear")):
                return "not_suitable", 0.0, "Athletic/lounge garment unsuitable for festive cultural occasion"

        if occ_def.id in ("everyday", "college", "casual_outing", "weekend_outing", "travel", "vacation"):
            if canonical_category in ("indian_sherwani", "indian_lehenga") or "tuxedo" in tokens or "gown" in tokens:
                return "not_suitable", 0.0, "Ceremonial/black-tie garment too elevated for casual routines"
            if "blazer" in tokens and occ_def.id in ("everyday", "vacation"):
                return "not_suitable", 0.0, "Structured tailoring less suited for relaxed everyday/vacation"

        if occ_def.id == "home":
            if formality > 0.40 or canonical_category in ("outerwear", "indian_saree", "indian_lehenga", "indian_sherwani"):
                return "not_suitable", 0.0, "Structured/formal garment unsuitable for home loungewear"

        if occ_def.id in ("party", "date", "dinner", "birthday"):
            if canonical_category == "loungewear" or usage_bucket == "sports" or any(k in tokens for k in ("sports shoe", "track", "jogger", "flip flop", "flip-flop", "lounge")):
                return "not_suitable", 0.0, "Athletic/home item unsuitable for social evening occasion"

        # 2. Score formalities & usage alignment
        score = 0.45

        # Formality proximity vs target_formality within [min_formality, max_formality]
        min_f = occ_def.min_formality
        max_f = occ_def.max_formality
        if min_f <= formality <= max_f:
            dist = abs(formality - occ_def.target_formality)
            span = max(0.25, max_f - min_f)
            score += max(0.05, 0.35 * (1.0 - min(1.0, dist / span)))
        elif min_f - 0.12 <= formality <= max_f + 0.12:
            score += 0.05  # borderline
        else:
            return "not_suitable", 0.10, (
                f"Formality ({formality:.2f}) outside {occ_def.display_name} range [{min_f:.2f}, {max_f:.2f}]"
            )

        # Preferred category boost
        if canonical_category in occ_def.preferred_categories:
            score += 0.15
        elif any(pref in tokens for pref in occ_def.preferred_items):
            score += 0.12

        # Usage tag affinity
        compat_usages = {_USAGE_MAP.get(u.lower(), u.lower()) for u in occ_def.compatible_usages}
        if usage_bucket and usage_bucket in compat_usages:
            score += 0.12
        elif usage_bucket == "ethnic" and occ_def.id in ("festival", "cultural_event", "wedding", "wedding_reception", "engagement", "family_gathering"):
            score += 0.15

        # Embellished / silk boost for festive/wedding/evening
        if pat in ("embellished", "embroidered", "satin finish") and occ_def.id in ("wedding", "wedding_reception", "engagement", "festival", "cultural_event", "party", "gala"):
            score += 0.08

        score = round(min(0.98, max(0.0, score)), 2)

        if score >= 0.62:
            return "suitable", score, f"Strong attribute and formality alignment ({score:.2f})"
        elif score >= 0.48:
            return "possibly_suitable", score, f"Moderate alignment ({score:.2f}); verify context/styling"
        return "not_suitable", score, f"Insufficient alignment ({score:.2f}) for {occ_def.display_name}"

    @classmethod
    def assess_garment(
        cls,
        *,
        article_type: Any = None,
        sub_category: Any = None,
        master_category: Any = None,
        usage: Any = None,
        pattern: Any = None,
        season: Any = None,
        style: Any = None,
        name: Any = None,
        explicit_formality: Optional[float] = None,
        preserve_explicit_formality: bool = False,
        prediction_scores: Optional[Dict[str, Any]] = None,
        overall_confidence: Optional[float] = None,
        classification_source: str = "efficientnet_b0",
        existing_suitable_occasions: Optional[List[str]] = None,
        preserve_user_occasions: bool = False,
    ) -> OccasionSuitabilityResult:
        """
        Computes complete canonical occasion suitability for a garment.
        When key model attributes are missing/unavailable or overall confidence is below
        usability floor (< 0.25 with unavailable model), returns `suitability_status="unknown"`
        instead of fabricating an `"everyday"` default.
        """
        at = _clean(article_type)
        sub = _clean(sub_category)
        mc = _clean(master_category)
        usg_raw = _clean(usage) or _clean(style)
        pat = _clean(pattern)
        nm = _clean(name)

        usage_bucket = _USAGE_MAP.get(usg_raw.lower(), "")
        canon_cat = cls.infer_canonical_category(at, sub, mc, nm)
        consistency = cls.validate_attribute_consistency(at, sub, mc, usg_raw, prediction_scores)

        # Detect truly unknown / unanalyzed / model-unavailable inputs
        is_unavailable = classification_source in ("unavailable", "unknown") or (
            canon_cat == "unknown" and not at and not sub and not mc
        )
        if is_unavailable:
            kept_occs = cls.canonicalize_occasion_list(existing_suitable_occasions) if preserve_user_occasions else []
            primary_id = kept_occs[0] if kept_occs else None
            primary_name = OCCASION_DEFINITIONS[primary_id].display_name if primary_id and primary_id in OCCASION_DEFINITIONS else None
            return OccasionSuitabilityResult(
                suitable_occasions=kept_occs,
                possibly_suitable_occasions=[],
                excluded_occasions=[],
                primary_occasion_id=primary_id,
                primary_occasion=primary_name,
                suitability_status="suitable" if kept_occs else "unknown",
                suitability_score=None,
                formality=explicit_formality if preserve_explicit_formality else None,
                canonical_category=canon_cat,
                wear_tier="daily",
                wardrobe_groups=["daily_work"],
                classification_source=classification_source,
                review_reasons=["Classification unavailable or missing key garment attributes."],
                attribute_consistency=consistency,
                occasion_evaluations={},
            )

        formality = cls.calibrate_formality(
            canonical_category=canon_cat,
            article_type=at,
            sub_category=sub,
            usage=usg_raw,
            pattern=pat,
            name=nm,
            explicit_formality=explicit_formality,
            preserve_explicit_formality=preserve_explicit_formality,
        )
        effective_formality = formality if formality is not None else 0.45

        evaluations: Dict[str, Dict[str, Any]] = {}
        suitable_ranked: List[Tuple[str, float]] = []
        possibly_ranked: List[Tuple[str, float]] = []
        excluded: List[str] = []

        for occ_id, occ_def in OCCASION_DEFINITIONS.items():
            if occ_id == "custom":
                continue
            status, score, reason = cls._evaluate_single_occasion(
                occ_def=occ_def,
                canonical_category=canon_cat,
                formality=effective_formality,
                usage_bucket=usage_bucket,
                article_type=at,
                sub_category=sub,
                pattern=pat,
            )
            evaluations[occ_id] = {
                "display_name": occ_def.display_name,
                "status": status,
                "score": score,
                "reason": reason,
            }
            if status == "suitable":
                suitable_ranked.append((occ_id, score))
            elif status == "possibly_suitable":
                possibly_ranked.append((occ_id, score))
            else:
                excluded.append(occ_id)

        suitable_ranked.sort(key=lambda x: x[1], reverse=True)
        possibly_ranked.sort(key=lambda x: x[1], reverse=True)

        suitable_ids = [occ_id for occ_id, _ in suitable_ranked]
        possibly_ids = [occ_id for occ_id, _ in possibly_ranked]

        # Respect explicit user overrides when requested
        if preserve_user_occasions and existing_suitable_occasions:
            user_canon = cls.canonicalize_occasion_list(existing_suitable_occasions)
            if user_canon:
                suitable_ids = user_canon

        review_reasons: List[str] = list(consistency.get("warnings") or [])
        if consistency.get("low_confidence_heads"):
            review_reasons.append(
                f"Low confidence on {', '.join(consistency['low_confidence_heads'])}."
            )
        if not suitable_ids and possibly_ids:
            review_reasons.append("Only borderline occasion matches found; user confirmation recommended.")
        elif not suitable_ids and not possibly_ids:
            review_reasons.append("No confident canonical occasion match found for these attributes.")

        # Grounded suitability status without fabricating certainty
        if classification_source == "cv_fallback":
            suitability_status = "requires_review"
        elif overall_confidence is not None and overall_confidence < 0.40:
            suitability_status = "requires_review"
        elif not suitable_ids:
            suitability_status = "requires_review" if possibly_ids else "unknown"
        elif review_reasons:
            suitability_status = "requires_review"
        else:
            suitability_status = "suitable"

        # Primary occasion derived strictly from ranked suitable (never silently forced to everyday)
        primary_id: Optional[str] = None
        if suitable_ids:
            primary_id = suitable_ids[0]
        elif possibly_ids and suitability_status == "requires_review":
            primary_id = possibly_ids[0]

        primary_name = (
            OCCASION_DEFINITIONS[primary_id].display_name
            if primary_id and primary_id in OCCASION_DEFINITIONS
            else None
        )

        # Suitabilty score grounded in model confidence & match score (None for CV/unavailable unless scored)
        top_match_score = (
            suitable_ranked[0][1]
            if suitable_ranked
            else (possibly_ranked[0][1] if possibly_ranked else None)
        )
        if classification_source == "unavailable":
            suitability_score = None
        elif top_match_score is not None and overall_confidence is not None and overall_confidence > 0:
            suitability_score = round(min(0.99, 0.65 * top_match_score + 0.35 * float(overall_confidence)), 3)
        elif top_match_score is not None:
            suitability_score = round(top_match_score, 3)
        else:
            suitability_score = None

        # Derive wear tier & wardrobe groups coherently
        wear_tier = "daily"
        if canon_cat in ("indian_sherwani", "indian_lehenga", "indian_saree") or any(
            k in _clean_lower(at) for k in ("tuxedo", "ballgown", "bridal")
        ):
            wear_tier = "luxury_special"
        elif effective_formality >= 0.72:
            wear_tier = "elevated"

        groups: List[str] = []
        if any(o in suitable_ids for o in ("wedding", "wedding_reception", "gala", "formal_event")) or wear_tier == "luxury_special":
            groups.append("luxury_special")
        if any(o in suitable_ids for o in ("festival", "cultural_event")):
            groups.append("traditional_festive")
        if any(o in suitable_ids for o in ("party", "date", "dinner", "birthday")):
            groups.append("party_evening")
        if any(o in suitable_ids for o in ("everyday", "office", "business_meeting", "college", "casual_outing", "gym", "travel")):
            groups.append("daily_work")
        if not groups:
            groups = ["daily_work"] if wear_tier == "daily" else ["luxury_special"]

        return OccasionSuitabilityResult(
            suitable_occasions=suitable_ids,
            possibly_suitable_occasions=possibly_ids,
            excluded_occasions=excluded,
            primary_occasion_id=primary_id,
            primary_occasion=primary_name,
            suitability_status=suitability_status,
            suitability_score=suitability_score,
            formality=formality,
            canonical_category=canon_cat,
            wear_tier=wear_tier,
            wardrobe_groups=groups,
            classification_source=classification_source,
            review_reasons=review_reasons,
            attribute_consistency=consistency,
            occasion_evaluations=evaluations,
        )


occasion_suitability_service = OccasionSuitabilityService()
