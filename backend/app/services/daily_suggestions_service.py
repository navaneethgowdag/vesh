"""
Daily Suggestions Enrichment Service.
Separates responsibilities for:
1. Complementary wardrobe items & styling suggestions (deterministic compatibility & harmony)
2. Weather-aware optional essentials (using real weather data & wardrobe existence checks)
3. Contextual wardrobe gaps & real external product discovery

Strictly enforces:
- Accessories/perfumes are optional enhancements, NEVER mandatory outfit parts.
- Owned items use real database IDs, names, and image URLs.
- Missing items clearly state they are not in the user's wardrobe without fabricating items/brands/prices.
- Weather unavailability never fabricates weather conditions or blocks outfits.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.taxonomy import extract_garment_occasion_profile, normalize_occasion
from app.models.clothing import Clothing
from app.services.color_coordination_service import ColorCoordinationService
from app.services.extratrees_ranker_service import extratrees_ranker_service
from app.services.rotation_policy_service import classify_rotation_role
from app.services.shopping.shopping_service import ShoppingRecommendationService
from app.services.wardrobe_gap_service import WardrobeGapService

logger = logging.getLogger("tailorbird.daily_suggestions")


def _classify_item_type_and_role(item: Clothing) -> Tuple[str, str]:
    atype = extratrees_ranker_service._map_article_type(item)
    role = classify_rotation_role(item)
    combined = f"{getattr(item, 'name', '') or ''} {getattr(item, 'category', '') or ''} {getattr(item, 'subcategory', '') or ''}".lower()
    if any(k in combined for k in ("perfume", "fragrance", "cologne", "mist")):
        return "Perfume and Body Mist", "personal_care"
    if any(k in combined for k in ("chain", "necklace", "pendant", "locket", "choker")):
        return "Chains", "accessory_complement"
    if any(k in combined for k in ("watch", "wristwatch", "smartwatch", "timepiece")):
        return "Watches", "accessory_complement"
    if any(k in combined for k in ("backpack", "handbag", "tote", "crossbody", "satchel", "sling", "messenger", "duffel", "purse", "clutch", "briefcase", "bag")):
        return "Bags", "accessory_complement"
    if any(k in combined for k in ("umbrella", "parasol")):
        return "Umbrellas", "accessory_complement"
    if any(k in combined for k in ("raincoat", "rain jacket", "windbreaker", "waterproof")):
        return "Rain Jacket", "outerwear"
    if role == "accessory":
        return atype, "accessory_complement"
    return atype, role


def _normalize_occasion_key(occasion: Optional[str]) -> str:
    raw = (occasion or "everyday").strip().lower().replace(" ", "_").replace("-", "_")
    canon = normalize_occasion(occasion)
    if canon and canon.id:
        raw = canon.id
    alias_map = {
        "casual_daily": "everyday",
        "daily": "everyday",
        "casual": "everyday",
        "casual_outing": "weekend_outing",
        "office": "work",
        "office_work": "work",
        "workday": "work",
        "presentation": "business_meeting",
        "date": "date_night",
        "dinner": "date_night",
        "travel_trip": "travel",
        "gym": "sports",
        "workout": "sports",
        "gym_workout": "sports",
    }
    return alias_map.get(raw, raw)


def _contextual_bag_label(norm_occ: str) -> str:
    if norm_occ in ("work", "business_meeting", "conference"):
        return "Structured Work Bag / Briefcase"
    if norm_occ in ("college", "travel", "sports", "outdoor"):
        return "Everyday Backpack"
    if norm_occ in ("date_night", "party", "gala", "wedding", "wedding_reception", "cultural_event", "festival"):
        return "Slim Crossbody / Clutch Bag"
    return "Crossbody or Canvas Tote Bag"


def _contextual_chain_label(norm_occ: str) -> str:
    if norm_occ in ("wedding", "wedding_reception", "cultural_event", "festival", "gala"):
        return "Statement Chain / Necklace"
    return "Minimal Pendant Chain"


# Complement taxonomy pools keyed by normalized occasion style (always prioritizes Watch, Chain, Bag)
CANONICAL_COMPLEMENT_TYPES = [
    {"article_type": "Watches", "role": "accessory_complement", "label": "Classic Wristwatch", "occasions": {"everyday", "work", "business_meeting", "conference", "college", "weekend_outing", "date_night", "party", "wedding", "wedding_reception", "cultural_event", "festival", "gala", "travel"}},
    {"article_type": "Chains", "role": "accessory_complement", "label": "Minimal Pendant Chain", "occasions": {"everyday", "college", "weekend_outing", "date_night", "party", "wedding", "wedding_reception", "cultural_event", "festival", "gala", "travel", "work"}},
    {"article_type": "Bags", "role": "accessory_complement", "label": "Crossbody or Tote Bag", "occasions": {"everyday", "work", "business_meeting", "conference", "college", "weekend_outing", "date_night", "party", "wedding", "travel", "sports", "outdoor"}},
    {"article_type": "Belts", "role": "accessory_complement", "label": "Leather Belt", "occasions": {"everyday", "work", "business_meeting", "conference", "college", "weekend_outing", "date_night", "party"}},
    {"article_type": "Sunglasses", "role": "accessory_complement", "label": "UV Sunglasses", "occasions": {"everyday", "college", "weekend_outing", "travel", "date_night"}},
    {"article_type": "Perfume and Body Mist", "role": "personal_care", "label": "Signature Fragrance", "occasions": {"everyday", "work", "business_meeting", "date_night", "party", "wedding", "wedding_reception", "gala", "cultural_event"}},
    {"article_type": "Ties", "role": "accessory_complement", "label": "Silk Necktie", "occasions": {"work", "business_meeting", "conference", "gala", "wedding"}},
    {"article_type": "Jewellery Set", "role": "accessory_complement", "label": "Statement Jewellery", "occasions": {"wedding", "wedding_reception", "cultural_event", "festival", "gala"}},
    {"article_type": "Scarves", "role": "accessory_complement", "label": "Woven Scarf / Stole", "occasions": {"everyday", "work", "weekend_outing", "travel", "cultural_event"}},
]


class DailySuggestionsService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _best_complement_color(outfit_items: List[Clothing], target_occasion: str) -> str:
        colors = [(getattr(it, "color", None) or "").lower() for it in outfit_items]
        if any(c in ("navy", "navy blue", "blue", "beige", "tan", "cream") for c in colors):
            return "Brown"
        if any(c in ("black", "charcoal", "grey", "gray") for c in colors):
            return "Black"
        if "wedding" in target_occasion.lower() or "festive" in target_occasion.lower():
            return "Gold"
        return "Dark Brown"

    @staticmethod
    def _item_matches_article_type(item: Clothing, target_article_type: str) -> bool:
        mapped_type, _ = _classify_item_type_and_role(item)
        if mapped_type.lower() == target_article_type.lower():
            return True
        combined = f"{item.name or ''} {item.category or ''} {item.subcategory or ''}".lower()
        key = target_article_type.lower().rstrip("s")
        if key == "perfume and body mist":
            return any(k in combined for k in ["perfume", "fragrance", "cologne", "mist"])
        if key == "jewellery set":
            return any(k in combined for k in ["jewel", "earring", "necklace", "bracelet", "bangle", "ring", "pendant"])
        return key in combined

    def recommend_complements(
        self,
        outfit_items: List[Clothing],
        user_wardrobe: List[Clothing],
        user: Any,
        user_pref: Any,
        target_occasion: str,
        max_items: int = 4,
        weather: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Rank complementary accessories & contextual styling additions for the outfit
        using deterministic color harmony, occasion suitability, and user affinity.
        Distinguishes between owned wardrobe accessories and missing accessory alerts.
        """
        if not outfit_items:
            return {"items": [], "ml_active": False, "scoring_method": "none"}

        norm_occ = _normalize_occasion_key(target_occasion)
        outfit_ids = {it.id for it in outfit_items if getattr(it, "id", None)}
        outfit_colors = [(getattr(it, "color", None) or "neutral").lower() for it in outfit_items]
        recommended_accent = self._best_complement_color(outfit_items, target_occasion)
        pref_colors = [c.lower() for c in (getattr(user_pref, "preferred_colors", None) or [])]

        # 1. Identify eligible owned accessories (excluding items already in the outfit & weather-only gear)
        owned_accessories: List[Clothing] = []
        for item in user_wardrobe:
            if item.id in outfit_ids:
                continue
            atype, role = _classify_item_type_and_role(item)
            if atype in ("Umbrellas", "Rain Jacket"):
                continue
            cat_l = (item.category or "").lower()
            name_l = (item.name or "").lower()
            if (
                role in ("accessory_complement", "personal_care")
                or any(k in cat_l or k in name_l for k in ("accessor", "bag", "watch", "belt", "chain", "necklace", "pendant", "jewel"))
            ):
                owned_accessories.append(item)

        candidates: List[Dict[str, Any]] = []
        seen_types: set[str] = set()

        # First evaluate owned accessory items directly
        for acc in owned_accessories:
            atype, role = _classify_item_type_and_role(acc)
            if atype in seen_types:
                continue
            seen_types.add(atype)
            acc_col = (acc.color or "Black").lower()
            col_compat = max(
                (ColorCoordinationService.get_harmony_score(acc_col, oc) for oc in outfit_colors),
                default=0.78,
            )
            occ_profile = extract_garment_occasion_profile(acc)
            target_def = normalize_occasion(target_occasion)
            target_canon = target_def.id if target_def else norm_occ
            if target_canon in occ_profile["all_exact_occasions"]:
                occ_compat = 0.90
            elif target_canon in occ_profile["possible_occasions"]:
                occ_compat = 0.80
            elif any(
                norm_occ in (s.lower() if isinstance(s, str) else "")
                for s in (getattr(acc, "suitable_occasions", None) or [acc.occasion or ""])
            ):
                occ_compat = 0.88
            else:
                occ_compat = 0.72
            user_aff = 0.88 if acc_col in pref_colors else 0.70

            candidates.append({
                "is_owned": True,
                "wardrobe_item": acc,
                "article_type": atype,
                "role": role,
                "color": acc.color or "Neutral",
                "style": getattr(acc, "style", None) or acc.occasion or "Classic",
                "colour_compat": col_compat,
                "style_compat": 0.80,
                "occasion_compat": occ_compat,
                "formality_compat": 0.82,
                "user_affinity": user_aff,
            })

        # Determine if sky conditions are overcast/rainy so unowned sunglasses aren't suggested on cloudy days
        skip_sunglasses_complement = False
        if weather and weather.get("available", True) and not weather.get("weather_ignored"):
            w_cond = str(weather.get("condition") or "").lower()
            w_rain = int(weather.get("rain_probability") or 0)
            w_precip = float(weather.get("precipitation") or 0.0)
            is_wet_w = w_rain >= 40 or w_precip > 0.2 or any(k in w_cond for k in ["rain", "drizzle", "storm", "shower"])
            is_strict_cloudy_w = (
                w_cond in ("cloudy", "overcast", "foggy")
                or ("cloudy" in w_cond and "partly" not in w_cond)
                or any(k in w_cond for k in ["fog", "mist", "snow"])
            )
            if is_wet_w or is_strict_cloudy_w:
                skip_sunglasses_complement = True

        # Also add canonical complements that are NOT yet owned for occasion finishing touches
        for entry in CANONICAL_COMPLEMENT_TYPES:
            atype = entry["article_type"]
            if atype in seen_types:
                continue
            if atype == "Sunglasses" and skip_sunglasses_complement:
                continue
            # Check occasion suitability for non-owned suggestion
            if norm_occ not in entry["occasions"] and norm_occ != "everyday":
                continue
            # Skip Ties if occasion isn't formal/business/wedding
            if atype == "Ties" and norm_occ not in ("work", "business_meeting", "conference", "gala", "wedding"):
                continue

            seen_types.add(atype)
            is_personal_care = entry["role"] == "personal_care"
            custom_label = entry["label"]
            occ_boost = 0.86
            if atype == "Bags":
                custom_label = _contextual_bag_label(norm_occ)
                occ_boost = 0.94
            elif atype == "Chains":
                custom_label = _contextual_chain_label(norm_occ)
                occ_boost = 0.93
            elif atype == "Watches":
                occ_boost = 0.96

            candidates.append({
                "is_owned": False,
                "wardrobe_item": None,
                "article_type": atype,
                "role": entry["role"],
                "label": custom_label,
                "color": recommended_accent if not is_personal_care else "Fresh",
                "style": "Classic",
                "colour_compat": 0.55 if is_personal_care else 0.84,
                "style_compat": 0.80,
                "occasion_compat": occ_boost,
                "formality_compat": 0.82,
                "user_affinity": 0.78,
            })

        if not candidates:
            return {"items": [], "ml_active": False, "scoring_method": "none"}

        # 2. Score candidates deterministically by harmony, occasion, formality & ownership
        scored_complements: List[Dict[str, Any]] = []
        ml_used = False

        for idx, c in enumerate(candidates):
            final_score = round(
                0.30 * c["colour_compat"]
                + 0.25 * c["occasion_compat"]
                + 0.20 * c["formality_compat"]
                + 0.15 * c["style_compat"]
                + 0.10 * c["user_affinity"]
                + (0.08 if c["is_owned"] else 0.0),
                4,
            )

            atype = c["article_type"]
            if c["is_owned"] and c["wardrobe_item"] is not None:
                acc: Clothing = c["wardrobe_item"]
                img_url = getattr(acc, "preferred_image_url", None) or getattr(acc, "image_url", None)
                scored_complements.append({
                    "id": str(acc.id),
                    "clothing_id": str(acc.id),
                    "name": acc.name,
                    "category": acc.category or atype,
                    "article_type": atype,
                    "role": c["role"],
                    "color": acc.color,
                    "image_url": img_url,
                    "is_owned": True,
                    "is_optional": True,
                    "suggestion_type": "owned_accessory",
                    "score": min(1.0, final_score),
                    "reason": f"Your {acc.color or ''} {acc.name} complements this {target_occasion} look.".strip(),
                })
            else:
                is_perfume = c["role"] == "personal_care" or atype == "Perfume and Body Mist"
                if is_perfume:
                    msg = "A fresh signature scent finishes the outfit."
                elif atype == "Chains":
                    msg = f"Adds a subtle neckline finish for this {target_occasion} look."
                elif atype == "Watches":
                    msg = f"A {recommended_accent.lower()} or metallic wristwatch sharpens your {target_occasion} outfit."
                elif atype == "Bags":
                    msg = f"Practical everyday carry matched to {target_occasion}."
                else:
                    msg = f"Pairs well in {recommended_accent.lower()} with today's {target_occasion} outfit."
                scored_complements.append({
                    "id": f"missing-{atype.lower().replace(' ', '-')}",
                    "clothing_id": None,
                    "name": c.get("label", atype),
                    "category": "Personal Care" if is_perfume else "Accessory",
                    "article_type": atype,
                    "role": c["role"],
                    "color": c["color"],
                    "image_url": None,
                    "is_owned": False,
                    "is_optional": True,
                    "suggestion_type": "contextual_product" if is_perfume else "missing_accessory",
                    "score": min(1.0, final_score),
                    "reason": msg,
                })

        scored_complements.sort(key=lambda x: (x["is_owned"], x["score"]), reverse=True)
        return {
            "items": scored_complements[:max_items],
            "ml_active": ml_used,
            "model_version": comp_slot.model_version if ml_used else "deterministic_fallback",
            "scoring_method": "complement_ranker_ml" if ml_used else "deterministic_fallback",
        }

    def generate_weather_essentials(
        self,
        weather: Optional[Dict[str, Any]],
        user_wardrobe: List[Clothing],
        outfit_items: Optional[List[Clothing]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Produces optional weather-related suggestions ONLY when real weather data is available.
        Checks user's wardrobe for matching items (umbrella, raincoat, sunglasses, outerwear, scarf)
        and displays real owned items when found or honest unowned alerts when missing.
        """
        if not weather or not weather.get("available", True) or weather.get("weather_ignored"):
            return []

        temp = weather.get("temp")
        feels_like = weather.get("feels_like", temp)
        rain_prob = int(weather.get("rain_probability") or 0)
        precip = float(weather.get("precipitation") or 0.0)
        wind_speed = float(weather.get("wind_speed") or 0.0)
        uv_index = float(weather.get("uv_index") or 0.0)
        condition = str(weather.get("condition") or "").lower()

        if temp is None:
            return []

        outfit_ids = {it.id for it in (outfit_items or []) if getattr(it, "id", None)}
        suggestions: List[Dict[str, Any]] = []

        def _find_owned(keywords: List[str], article_types: List[str]) -> Optional[Clothing]:
            atype_targets = {a.lower() for a in article_types}
            for item in user_wardrobe:
                if item.id in outfit_ids:
                    continue
                atype, _ = _classify_item_type_and_role(item)
                if atype.lower() in atype_targets:
                    return item
                txt = f"{item.name or ''} {item.category or ''} {item.subcategory or ''}".lower()
                if any(k in txt for k in keywords):
                    return item
            return None

        # 1. Rain Check (Umbrella + Raincoat)
        is_rainy = rain_prob >= 40 or precip > 0.2 or any(k in condition for k in ["rain", "drizzle", "storm", "shower"])
        if is_rainy:
            owned_umbrella = _find_owned(["umbrella", "parasol"], ["Umbrellas", "Umbrella"])
            if owned_umbrella:
                suggestions.append({
                    "id": str(owned_umbrella.id),
                    "clothing_id": str(owned_umbrella.id),
                    "type": "umbrella",
                    "title": owned_umbrella.name,
                    "weather_trigger": f"Rain expected ({rain_prob}% chance)",
                    "is_owned": True,
                    "image_url": getattr(owned_umbrella, "preferred_image_url", None) or owned_umbrella.image_url,
                    "message": f"Rain expected ({rain_prob}% chance). Bring your {owned_umbrella.name}.",
                })
            else:
                suggestions.append({
                    "id": "weather-umbrella-alert",
                    "clothing_id": None,
                    "type": "umbrella",
                    "title": "Compact Umbrella",
                    "weather_trigger": f"Rain expected ({rain_prob}% chance)",
                    "is_owned": False,
                    "image_url": None,
                    "message": "Carry an umbrella to stay dry in today's rain.",
                })

            owned_raincoat = _find_owned(
                ["raincoat", "rain jacket", "waterproof", "windbreaker", "trench"],
                ["Rain Jacket", "Jackets", "Jacket", "Coat", "Coats"],
            )
            has_rain_shell_in_outfit = any(
                any(k in f"{i.name or ''} {i.category or ''} {i.subcategory or ''}".lower() for k in ("raincoat", "rain jacket", "waterproof", "trench", "windbreaker"))
                for i in (outfit_items or [])
            )
            if not has_rain_shell_in_outfit:
                if owned_raincoat:
                    suggestions.append({
                        "id": str(owned_raincoat.id),
                        "clothing_id": str(owned_raincoat.id),
                        "type": "raincoat",
                        "title": owned_raincoat.name,
                        "weather_trigger": "Wet weather protection",
                        "is_owned": True,
                        "image_url": getattr(owned_raincoat, "preferred_image_url", None) or owned_raincoat.image_url,
                        "message": f"Layer your {owned_raincoat.name} for water-resistant cover.",
                    })
                else:
                    suggestions.append({
                        "id": "weather-raincoat-alert",
                        "clothing_id": None,
                        "type": "raincoat",
                        "title": "Waterproof Raincoat",
                        "weather_trigger": "Wet weather protection",
                        "is_owned": False,
                        "image_url": None,
                        "message": "A lightweight waterproof raincoat or shell helps block rain and wind.",
                    })

        # 2. Sunlight / Bright Sky Check (NEVER suggest sunglasses on Cloudy, Overcast, Foggy, Rainy, or Snowy days!)
        is_partly_cloudy = "partly cloudy" in condition
        is_strict_cloudy = (
            bool(weather.get("is_cloudy"))
            or condition in ("cloudy", "overcast", "foggy")
            or ("cloudy" in condition and not is_partly_cloudy)
            or any(k in condition for k in ["fog", "mist", "snow"])
        )
        is_sunny_bright = (
            not is_rainy
            and not is_strict_cloudy
            and (
                "sunny" in condition
                or "clear" in condition
                or bool(weather.get("is_sunny"))
                or (is_partly_cloudy and uv_index >= 6.0 and float(temp) >= 24.0 and rain_prob < 35)
            )
        )
        if is_sunny_bright:
            owned_shades = _find_owned(["sunglass", "shades", "eyewear"], ["Sunglasses"])
            if owned_shades:
                suggestions.append({
                    "id": str(owned_shades.id),
                    "clothing_id": str(owned_shades.id),
                    "type": "sunglasses",
                    "title": owned_shades.name,
                    "weather_trigger": f"Sunny ({int(temp)}°C)",
                    "is_owned": True,
                    "image_url": getattr(owned_shades, "preferred_image_url", None) or owned_shades.image_url,
                    "message": f"Bright skies ({int(temp)}°C). Pair with your {owned_shades.name}.",
                })
            else:
                suggestions.append({
                    "id": "weather-sunglasses-alert",
                    "clothing_id": None,
                    "type": "sunglasses",
                    "title": "UV Sunglasses",
                    "weather_trigger": f"Sunny ({int(temp)}°C)",
                    "is_owned": False,
                    "image_url": None,
                    "message": "Clear bright daylight today; carry UV sunglasses.",
                })

        # 3. Cool / Cold / Windy Check -> Sweater / Knit Layer / Warm Coat
        is_cold = float(temp) <= 18.0 or (feels_like is not None and float(feels_like) <= 17.0)
        is_windy = wind_speed >= 20.0
        if is_cold or is_windy:
            has_warm_layer_in_outfit = any(
                _classify_item_type_and_role(i)[0] in (
                    "Jacket", "Jackets", "Blazer", "Blazers", "Sweater", "Sweaters",
                    "Cardigan", "Cardigans", "Coat", "Coats", "Hoodie", "Hoodies", "Sweatshirts", "Rain Jacket"
                )
                for i in (outfit_items or [])
            )
            if not has_warm_layer_in_outfit:
                owned_layer = _find_owned(
                    ["sweater", "cardigan", "pullover", "hoodie", "sweatshirt", "jacket", "coat", "scarf"],
                    ["Sweater", "Sweaters", "Cardigan", "Cardigans", "Hoodie", "Hoodies", "Sweatshirts", "Jacket", "Jackets", "Coat", "Coats", "Scarves"],
                )
                if owned_layer:
                    layer_txt = f"{owned_layer.name or ''} {owned_layer.category or ''}".lower()
                    w_type = "sweater" if any(k in layer_txt for k in ("sweater", "knit", "cardigan", "pullover", "hoodie", "sweatshirt")) else "outerwear"
                    suggestions.append({
                        "id": str(owned_layer.id),
                        "clothing_id": str(owned_layer.id),
                        "type": w_type,
                        "title": owned_layer.name,
                        "weather_trigger": f"Cool/windy ({int(temp)}°C, {int(wind_speed)} km/h wind)" if is_windy else f"Cool ({int(temp)}°C)",
                        "is_owned": True,
                        "image_url": getattr(owned_layer, "preferred_image_url", None) or owned_layer.image_url,
                        "message": f"At {int(temp)}°C, layer with your {owned_layer.name}.",
                    })
                else:
                    heavy = float(temp) <= 12.0
                    suggestions.append({
                        "id": "weather-layer-alert",
                        "clothing_id": None,
                        "type": "sweater",
                        "title": "Warm Sweater or Coat" if heavy else "Light Sweater / Cardigan",
                        "weather_trigger": f"Cool ({int(temp)}°C)",
                        "is_owned": False,
                        "image_url": None,
                        "message": (
                            f"Temperatures are cool at {int(temp)}°C; bring a warm sweater or outer layer."
                            if not is_windy
                            else f"Breezy {int(temp)}°C weather ({int(wind_speed)} km/h wind); add a sweater or jacket."
                        ),
                    })

        # 4. Hot / High-Humidity Check
        humidity = float(weather.get("humidity") or 0.0)
        if float(temp) >= 28.0:
            owned_cap = _find_owned(["cap", "hat", "bucket"], ["Caps", "Hats", "Cap", "Hat"])
            if owned_cap:
                suggestions.append({
                    "id": str(owned_cap.id),
                    "clothing_id": str(owned_cap.id),
                    "type": "sun_hat",
                    "title": owned_cap.name,
                    "weather_trigger": f"Warm ({int(temp)}°C)",
                    "is_owned": True,
                    "image_url": getattr(owned_cap, "preferred_image_url", None) or owned_cap.image_url,
                    "message": f"Warm at {int(temp)}°C. Bring your {owned_cap.name} for shade.",
                })
            elif not is_rainy:
                suggestions.append({
                    "id": "weather-cap-alert",
                    "clothing_id": None,
                    "type": "sun_hat",
                    "title": "Lightweight Cap / Hat",
                    "weather_trigger": f"Warm ({int(temp)}°C)",
                    "is_owned": False,
                    "image_url": None,
                    "message": f"Warm {int(temp)}°C afternoon; a cap or sun hat adds comfortable shade.",
                })
        elif humidity >= 75.0 and not is_rainy:
            suggestions.append({
                "id": "weather-humidity-tip",
                "clothing_id": None,
                "type": "breathable_tip",
                "title": "Breathable Cotton / Linen",
                "weather_trigger": f"Humid ({int(humidity)}%)",
                "is_owned": False,
                "image_url": None,
                "message": f"Humidity is {int(humidity)}%; breathable cotton or linen stays comfortable.",
            })

        return suggestions

    def get_contextual_gaps_and_products(
        self,
        user_id: UUID,
        target_occasion: str,
        gap_warning: Optional[str] = None,
        suggested_gap_category: Optional[str] = None,
        preloaded_wardrobe: Optional[List[Clothing]] = None,
    ) -> Dict[str, Any]:
        """
        Gathers concise wardrobe-gap alerts cleanly without blocking on unconfigured shopping queries.
        """
        gaps_out: List[Dict[str, Any]] = []
        if gap_warning:
            gaps_out.append({
                "gap_id": "occasion-contextual-gap",
                "title": f"{suggested_gap_category or 'Wardrobe'} Enhancement",
                "category": suggested_gap_category or "Essentials",
                "priority": "High",
                "reason": gap_warning,
            })

        try:
            gap_service = WardrobeGapService(self.db)
            analysis = gap_service.analyze_wardrobe(user_id=user_id, preloaded_items=preloaded_wardrobe)
            for g in analysis.get("gaps", [])[:2]:
                gaps_out.append({
                    "gap_id": g.get("gap_id") or g.get("title"),
                    "title": g.get("title"),
                    "category": g.get("category"),
                    "priority": g.get("priority", "Medium"),
                    "reason": g.get("reason"),
                    "suggested_garments": g.get("suggested_garments", [])[:2],
                })
        except Exception as exc:
            logger.debug(f"[DailySuggestions] Gap analysis notice: {exc}")

        discover_products: List[Dict[str, Any]] = []
        provider_status: Dict[str, Any] = {
            "is_live_configured": False,
            "status": "unavailable",
            "message": "External product catalogue is not configured.",
        }
        try:
            from app.core.config import settings
            has_live_shopping = bool(getattr(settings, "SHOPPING_API_KEY", None) or getattr(settings, "SERPAPI_API_KEY", None))
            if has_live_shopping:
                shop_service = ShoppingRecommendationService(self.db)
                shop_res = shop_service.get_gap_recommendations(user_id=user_id, limit=4)
                discover_products = shop_res.get("recommendations", [])
                provider_status = shop_res.get("provider_status", provider_status)
        except Exception as exc:
            logger.debug(f"[DailySuggestions] Product discovery notice: {exc}")

        return {
            "wardrobe_gaps": gaps_out[:3],
            "discover_products": discover_products,
            "product_discovery_status": provider_status,
        }
