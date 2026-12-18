"""
Centralized Canonical Clothing Taxonomy & Attribute Normalization Service.

Single source of truth for:
- Supported wardrobe vs. non-wardrobe class filtering (rejects cosmetics, home
  furnishings, vouchers, free gifts, and non-wearable sports equipment).
- Canonical normalization of EfficientNet-B0 9-head outputs into TailorBird's
  application-level schema (`article_type`, `master_category`, `subcategory`,
  `color`, `pattern`, `season[]`, `usage[]`, `confidence{}`, `attribute_source{}`).
- Strict provenance tracking (`model_predicted`, `user_confirmed`, `rule_derived`, `unknown`).
- Prevention of `"nan"` literal persistence and protection of `user_confirmed` values.
"""

from typing import Any, Dict, List, Optional, Tuple

FEATURE_SCHEMA_VERSION = "1.0"

# Canonical attribute vocabularies
CANONICAL_MASTER_CATEGORIES: List[str] = ["Apparel", "Footwear", "Accessories"]

CANONICAL_SEASONS: List[str] = ["All Seasons", "Summer", "Winter", "Spring", "Autumn"]

CANONICAL_USAGES: List[str] = [
    "Casual",
    "Ethnic",
    "Formal",
    "Party",
    "Sports",
    "Smart Casual",
]

CANONICAL_PATTERNS: List[str] = [
    "Solid",
    "Checked",
    "Striped",
    "Printed",
    "Embroidered",
    "Embellished",
    "Textured",
    "Self Design",
    "Colourblocked",
    "Washed",
    "Other",
]

# Compatible with ColorCoordinationService.COLOR_HSV_MAP & HARMONIOUS_PAIRS
CANONICAL_COLORS: List[str] = [
    "Black",
    "White",
    "Navy",
    "Blue",
    "Light Blue",
    "Denim Blue",
    "Grey",
    "Charcoal",
    "Cream",
    "Beige",
    "Tan",
    "Khaki",
    "Brown",
    "Cognac",
    "Red",
    "Maroon",
    "Burgundy",
    "Pink",
    "Green",
    "Olive",
    "Yellow",
    "Mustard",
    "Orange",
    "Terracotta",
    "Purple",
    "Gold",
    "Silver",
    "Multi",
]

# Canonical wardrobe subcategories (matches TailorBird + recommendation schema)
CANONICAL_SUBCATEGORIES: List[str] = [
    "Shirts",
    "T-Shirts",
    "Polos",
    "Tops",
    "Blouses",
    "Sweaters",
    "Hoodies",
    "Sweatshirts",
    "Kurtas",
    "Tunics",
    "Trousers",
    "Jeans",
    "Chinos",
    "Shorts",
    "Skirts",
    "Track Pants",
    "Leggings",
    "Ethnic Bottoms",
    "Dresses",
    "Jumpsuits",
    "Sarees",
    "Lehengas",
    "Jackets",
    "Blazers",
    "Coats",
    "Cardigans",
    "Ethnic Jackets",
    "Sneakers",
    "Sports Shoes",
    "Formal Shoes",
    "Loafers",
    "Heels",
    "Flats",
    "Sandals",
    "Boots",
    "Watches",
    "Bags",
    "Belts",
    "Eyewear",
    "Jewellery",
    "Scarves",
    "Caps",
    "Ties",
]

# Non-wardrobe rejections
_UNSUPPORTED_MASTER_CATEGORIES = {
    "personal care",
    "home",
    "free items",
    "sporting goods",
}

_UNSUPPORTED_SUBCATEGORIES = {
    "bath and body",
    "beauty accessories",
    "eyes",
    "fragrance",
    "free gifts",
    "home furnishing",
    "lips",
    "makeup",
    "nails",
    "skin care",
    "perfumes",
    "hair",
    "vouchers",
}

_UNSUPPORTED_ARTICLE_TYPES = {
    "accessory gift set",
    "basketballs",
    "beauty accessory",
    "body lotion",
    "body wash and scrub",
    "compact",
    "concealer",
    "cushion covers",
    "deodorant",
    "eyeshadow",
    "face moisturisers",
    "face wash and cleanser",
    "footballs",
    "foundation and primer",
    "fragrance gift set",
    "free gifts",
    "gift voucher",
    "hair colour",
    "highlighter and blush",
    "kajal and eyeliner",
    "lip balm",
    "lip care",
    "lip gloss",
    "lip liner",
    "lipstick",
    "mascara",
    "nail essentials",
    "nail polish",
    "perfume and body mist",
    "sunscreen",
    "toner",
    "water bottle",
}

_SEASON_MAP: Dict[str, str] = {
    "fall": "Autumn",
    "autumn": "Autumn",
    "spring": "Spring",
    "summer": "Summer",
    "winter": "Winter",
    "all seasons": "All Seasons",
    "all-season": "All Seasons",
    "all season": "All Seasons",
}

_USAGE_MAP: Dict[str, str] = {
    "casual": "Casual",
    "ethnic": "Ethnic",
    "formal": "Formal",
    "party": "Party",
    "sports": "Sports",
    "smart casual": "Smart Casual",
    "smart_casual": "Smart Casual",
}

_PATTERN_MAP: Dict[str, str] = {
    "solid": "Solid",
    "checked": "Checked",
    "striped": "Striped",
    "printed": "Printed",
    "embroidered": "Embroidered",
    "embellished": "Embellished",
    "textured": "Textured",
    "self design": "Self Design",
    "self_design": "Self Design",
    "colourblocked": "Colourblocked",
    "colorblocked": "Colourblocked",
    "washed": "Washed",
    "dyed": "Solid",
    "patterned": "Printed",
    "lace": "Embellished",
    "perforations": "Textured",
    "satin finish": "Textured",
    "woven design": "Textured",
    "other": "Other",
}

_COLOR_MAP: Dict[str, str] = {
    "black": "Black",
    "white": "White",
    "off white": "Cream",
    "off-white": "Cream",
    "cream": "Cream",
    "ivory": "Cream",
    "beige": "Beige",
    "tan": "Tan",
    "taupe": "Beige",
    "khaki": "Khaki",
    "nude": "Beige",
    "skin": "Beige",
    "navy": "Navy",
    "navy blue": "Navy",
    "blue": "Blue",
    "turquoise blue": "Blue",
    "teal": "Blue",
    "light blue": "Light Blue",
    "denim blue": "Denim Blue",
    "grey": "Grey",
    "gray": "Grey",
    "grey melange": "Grey",
    "silver": "Silver",
    "steel": "Grey",
    "charcoal": "Charcoal",
    "brown": "Brown",
    "coffee brown": "Brown",
    "mushroom brown": "Brown",
    "bronze": "Brown",
    "copper": "Brown",
    "rust": "Terracotta",
    "cognac": "Cognac",
    "terracotta": "Terracotta",
    "red": "Red",
    "maroon": "Maroon",
    "burgundy": "Burgundy",
    "magenta": "Pink",
    "pink": "Pink",
    "rose": "Pink",
    "peach": "Pink",
    "coral": "Orange",
    "orange": "Orange",
    "green": "Green",
    "lime green": "Green",
    "fluorescent green": "Green",
    "sea green": "Green",
    "olive": "Olive",
    "yellow": "Yellow",
    "mustard": "Mustard",
    "gold": "Gold",
    "purple": "Purple",
    "lavender": "Purple",
    "mauve": "Purple",
    "multi": "Multi",
    "multicolor": "Multi",
    "metallic": "Silver",
}

_SUBCATEGORY_MAP: Dict[str, str] = {
    "shirts": "Shirts",
    "shirt": "Shirts",
    "tshirts": "T-Shirts",
    "t-shirts": "T-Shirts",
    "t-shirt": "T-Shirts",
    "tshirt": "T-Shirts",
    "polo": "Polos",
    "polos": "Polos",
    "tops": "Tops",
    "top": "Tops",
    "blouse": "Blouses",
    "blouses": "Blouses",
    "tunics": "Tunics",
    "tunic": "Tunics",
    "sweaters": "Sweaters",
    "sweater": "Sweaters",
    "hoodies": "Hoodies",
    "hoodie": "Hoodies",
    "sweatshirts": "Sweatshirts",
    "sweatshirt": "Sweatshirts",
    "kurtas": "Kurtas",
    "kurta": "Kurtas",
    "kurtis": "Kurtas",
    "trousers": "Trousers",
    "trouser": "Trousers",
    "formal trousers": "Trousers",
    "jeans": "Jeans",
    "chinos": "Chinos",
    "shorts": "Shorts",
    "skirts": "Skirts",
    "skirt": "Skirts",
    "track pants": "Track Pants",
    "joggers": "Track Pants",
    "leggings": "Leggings",
    "churidar": "Ethnic Bottoms",
    "salwar": "Ethnic Bottoms",
    "patiala": "Ethnic Bottoms",
    "dhoti": "Ethnic Bottoms",
    "ethnic bottom": "Ethnic Bottoms",
    "dresses": "Dresses",
    "dress": "Dresses",
    "jumpsuit": "Jumpsuits",
    "jumpsuits": "Jumpsuits",
    "sarees": "Sarees",
    "saree": "Sarees",
    "lehenga choli": "Lehengas",
    "lehenga": "Lehengas",
    "jackets": "Jackets",
    "jacket": "Jackets",
    "blazers": "Blazers",
    "blazer": "Blazers",
    "coats": "Coats",
    "coat": "Coats",
    "cardigan": "Cardigans",
    "cardigans": "Cardigans",
    "nehru jackets": "Ethnic Jackets",
    "casual shoes": "Sneakers",
    "sneakers": "Sneakers",
    "sports shoes": "Sports Shoes",
    "formal shoes": "Formal Shoes",
    "loafers": "Loafers",
    "heels": "Heels",
    "flats": "Flats",
    "sandals": "Sandals",
    "flip flops": "Sandals",
    "boots": "Boots",
    "watches": "Watches",
    "handbags": "Bags",
    "backpacks": "Bags",
    "clutches": "Bags",
    "wallets": "Bags",
    "belts": "Belts",
    "sunglasses": "Eyewear",
    "eyewear": "Eyewear",
    "jewellery": "Jewellery",
    "earrings": "Jewellery",
    "necklace and chains": "Jewellery",
    "bracelet": "Jewellery",
    "bangle": "Jewellery",
    "scarves": "Scarves",
    "stoles": "Scarves",
    "dupatta": "Scarves",
    "caps": "Caps",
    "ties": "Ties",
}


def clean_raw_label(value: Any) -> Optional[str]:
    """Strip whitespace and normalize missing/nan tokens to None. Never returns 'nan'."""
    if value is None:
        return None
    s = str(value).strip()
    if s.lower() in ("", "nan", "none", "null", "n/a", "na", "unknown"):
        return None
    return s


def is_supported_wardrobe_class(
    article_type: Optional[str],
    sub_category: Optional[str] = None,
    master_category: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Validate that the detected class belongs to wearable wardrobe items.
    Rejects cosmetics/personal care, home furnishings, vouchers, free gifts,
    and unrelated sports equipment.
    """
    m = (clean_raw_label(master_category) or "").lower()
    s = (clean_raw_label(sub_category) or "").lower()
    a = (clean_raw_label(article_type) or "").lower()

    if m in _UNSUPPORTED_MASTER_CATEGORIES:
        return False, f"Unsupported non-wardrobe category '{master_category}'."
    if s in _UNSUPPORTED_SUBCATEGORIES:
        return False, f"Unsupported non-wardrobe subcategory '{sub_category}'."
    if a in _UNSUPPORTED_ARTICLE_TYPES:
        return False, f"Unsupported non-wardrobe item type '{article_type}'."
    return True, None


def normalize_master_category(
    master_category: Optional[str],
    sub_category: Optional[str] = None,
    article_type: Optional[str] = None,
) -> Optional[str]:
    m = (clean_raw_label(master_category) or "").lower()
    if m in ("apparel", "clothing", "topwear", "bottomwear", "outerwear", "dress"):
        return "Apparel"
    if m in ("footwear", "shoes"):
        return "Footwear"
    if m in ("accessories", "accessory"):
        return "Accessories"

    s = (clean_raw_label(sub_category) or "").lower()
    a = (clean_raw_label(article_type) or "").lower()
    if any(k in s or k in a for k in ("shoe", "sneaker", "loafer", "boot", "sandal", "heel", "flat", "flip flop")):
        return "Footwear"
    if any(k in s or k in a for k in ("watch", "bag", "belt", "sunglass", "eyewear", "jewellery", "cap", "tie", "scarf")):
        return "Accessories"
    if a or s:
        return "Apparel"
    return None


def normalize_subcategory(
    article_type: Optional[str],
    sub_category: Optional[str] = None,
) -> Optional[str]:
    a = clean_raw_label(article_type)
    if a:
        mapped = _SUBCATEGORY_MAP.get(a.lower())
        if mapped:
            return mapped
        return a
    s = clean_raw_label(sub_category)
    if s:
        return _SUBCATEGORY_MAP.get(s.lower(), s)
    return None


def normalize_color(value: Optional[str]) -> Optional[str]:
    raw = clean_raw_label(value)
    if not raw:
        return None
    mapped = _COLOR_MAP.get(raw.lower())
    if mapped:
        return mapped
    # Preserve title-cased color if already canonical
    for c in CANONICAL_COLORS:
        if c.lower() == raw.lower():
            return c
    return raw.title()


def normalize_pattern(value: Optional[str]) -> Optional[str]:
    raw = clean_raw_label(value)
    if not raw:
        return None
    mapped = _PATTERN_MAP.get(raw.lower())
    if mapped:
        return mapped
    return "Other"


def normalize_seasons(
    values: Any,
    *,
    allow_all_seasons: bool = True,
) -> List[str]:
    """
    Normalize season value(s) into canonical list (`Summer`, `Winter`, `Spring`, `Autumn`, `All Seasons`).
    Missing / 'nan' values return [] (never silently converted to 'All Seasons').
    """
    if values is None:
        return []
    raw_items = values if isinstance(values, (list, tuple, set)) else [values]
    out: List[str] = []
    for item in raw_items:
        cleaned = clean_raw_label(item)
        if not cleaned:
            continue
        mapped = _SEASON_MAP.get(cleaned.lower())
        if not mapped:
            continue
        if mapped == "All Seasons" and not allow_all_seasons:
            continue
        if mapped not in out:
            out.append(mapped)
    return out


def normalize_usages(values: Any) -> List[str]:
    """
    Normalize usage value(s) into canonical list (`Casual`, `Ethnic`, `Formal`, `Party`, `Sports`, `Smart Casual`).
    Does NOT silently map 'Home' or 'Travel' to 'Casual', and never fabricates extra usages.
    """
    if values is None:
        return []
    raw_items = values if isinstance(values, (list, tuple, set)) else [values]
    out: List[str] = []
    for item in raw_items:
        cleaned = clean_raw_label(item)
        if not cleaned:
            continue
        mapped = _USAGE_MAP.get(cleaned.lower())
        if mapped and mapped not in out:
            out.append(mapped)
    return out


def normalize_extracted_attributes(
    raw_prediction: Dict[str, Any],
    *,
    classifier_version: Optional[str] = None,
    low_confidence_threshold: float = 0.45,
) -> Dict[str, Any]:
    """
    Normalize raw 9-head EfficientNet-B0 output into TailorBird's canonical extraction schema.
    Excludes `gender` and `age_group` from recommendation/eligibility attributes.
    """

    def _head(key: str) -> Tuple[Optional[str], Optional[float]]:
        val = raw_prediction.get(key)
        if isinstance(val, dict):
            return clean_raw_label(val.get("prediction")), (
                round(float(val["confidence"]), 4) if val.get("confidence") is not None else None
            )
        return clean_raw_label(val), None

    _suppressed_private = {
        "bra", "briefs", "boxers", "baby dolls", "bath robe", "camisoles",
        "innerwear vests", "night suits", "nightdress", "shapewear",
        "stockings", "swimwear", "trunk", "innerwear", "loungewear and nightwear",
    }
    raw_article, conf_article = _head("article_type")
    if raw_article and raw_article.lower() in _suppressed_private:
        alts = (raw_prediction.get("article_type") or {}).get("alternatives") or []
        replacement = next((a for a in alts if isinstance(a, dict) and str(a.get("label", "")).strip().lower() not in _suppressed_private), None)
        if replacement:
            raw_article = clean_raw_label(replacement.get("label"))
            conf_article = round(float(replacement["confidence"]), 4) if replacement.get("confidence") is not None else conf_article
        else:
            raw_article = "Tops"

    raw_master, conf_master = _head("master_category")
    raw_sub, conf_sub = _head("sub_category")
    if raw_sub and raw_sub.lower() in _suppressed_private:
        raw_sub = "Topwear"
    raw_color, conf_color = _head("base_colour")
    raw_pattern, conf_pattern = _head("pattern")
    raw_season, conf_season = _head("season")
    raw_usage, conf_usage = _head("usage")

    supported, rejection_reason = is_supported_wardrobe_class(raw_article, raw_sub, raw_master)

    article_type = raw_article
    master_category = normalize_master_category(raw_master, raw_sub, raw_article)
    subcategory = normalize_subcategory(raw_article, raw_sub)
    color = normalize_color(raw_color)
    pattern = normalize_pattern(raw_pattern)
    # Model outputs Fall/Spring/Summer/Winter/nan; never invent All Seasons from model output.
    season_list = normalize_seasons(raw_season, allow_all_seasons=False)
    # Model outputs 1 usage class; never fabricate extras or map Home/Travel to Casual.
    usage_list = normalize_usages(raw_usage)

    confidence: Dict[str, Optional[float]] = {
        "article_type": conf_article,
        "master_category": conf_master,
        "subcategory": conf_sub if conf_sub is not None else conf_article,
        "color": conf_color,
        "pattern": conf_pattern,
        "season": conf_season,
        "usage": conf_usage,
    }

    attribute_source: Dict[str, str] = {
        "article_type": "model_predicted" if article_type else "unknown",
        "master_category": "model_predicted" if raw_master else ("rule_derived" if master_category else "unknown"),
        "subcategory": "model_predicted" if subcategory else "unknown",
        "color": "model_predicted" if color else "unknown",
        "pattern": "model_predicted" if pattern else "unknown",
        "season": "model_predicted" if season_list else "unknown",
        "usage": "model_predicted" if usage_list else "unknown",
    }

    low_conf_attrs = [
        k for k, c in confidence.items() if c is not None and c < low_confidence_threshold
    ]
    if color and (conf_color is None or conf_color < 0.60) and "color" not in low_conf_attrs:
        # Color head is known to have weaker accuracy; flag sub-0.60 predictions for review.
        low_conf_attrs.append("color")

    return {
        "article_type": article_type,
        "master_category": master_category,
        "subcategory": subcategory,
        "color": color,
        "pattern": pattern,
        "season": season_list,
        "usage": usage_list,
        "confidence": confidence,
        "attribute_source": attribute_source,
        "classifier_version": classifier_version or raw_prediction.get("model_version") or "1.0.0",
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "is_supported": supported,
        "rejection_reason": rejection_reason,
        "low_confidence_attributes": low_conf_attrs,
    }


def merge_confirmed_attributes(
    existing_attrs: Dict[str, Any],
    existing_source: Dict[str, str],
    incoming_attrs: Dict[str, Any],
    *,
    incoming_source_label: str = "model_predicted",
    force_overwrite_confirmed: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """
    Merge new predictions or updates while ensuring `user_confirmed` values are
    never overwritten by later low-confidence predictions.
    """
    merged = dict(existing_attrs or {})
    merged_source = dict(existing_source or {})
    incoming_src_map = incoming_attrs.get("attribute_source") or {}

    for key in ("article_type", "master_category", "subcategory", "color", "pattern", "season", "usage"):
        if key not in incoming_attrs:
            continue
        cur_src = merged_source.get(key)
        if cur_src == "user_confirmed" and not force_overwrite_confirmed and incoming_source_label != "user_confirmed":
            continue
        val = incoming_attrs[key]
        if isinstance(val, str):
            val = clean_raw_label(val)
        if val is None or val == []:
            if incoming_source_label == "user_confirmed":
                merged[key] = [] if key in ("season", "usage") else None
                merged_source[key] = "unknown"
            continue
        merged[key] = val
        merged_source[key] = (
            "user_confirmed"
            if incoming_source_label == "user_confirmed"
            else (incoming_src_map.get(key) or incoming_source_label)
        )
    return merged, merged_source


def get_canonical_attribute_options() -> Dict[str, List[str]]:
    """Canonical attribute options returned by GET /api/v1/clothing/attribute-options."""
    return {
        "master_category": list(CANONICAL_MASTER_CATEGORIES),
        "subcategory": list(CANONICAL_SUBCATEGORIES),
        "color": list(CANONICAL_COLORS),
        "pattern": list(CANONICAL_PATTERNS),
        "season": list(CANONICAL_SEASONS),
        "usage": list(CANONICAL_USAGES),
    }
