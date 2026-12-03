"""
TailorBird Wardrobe Gap Analysis Service.
Analyzes user's actual wardrobe, confirmed AI attributes, wear history, and upcoming calendar
events to identify actionable gaps and underrepresented clothing categories.
Features:
- Deterministic analysis grounded in actual user data.
- User-confirmed attributes take precedence over model predictions.
- Accounts for upcoming calendar formality requirements.
- Zero external LLM or AI inference calls.
- In-memory caching with explicit refresh capability.
- User-level data isolation strictly enforced.
"""

from datetime import datetime, timezone, timedelta, date
import logging
from typing import Dict, Any, List, Optional, Tuple
from uuid import UUID
from sqlalchemy import func as sa_func
from sqlalchemy.orm import Session

from app.models.clothing import Clothing
from app.models.wear_history import WearHistory
from app.repositories.calendar_repository import CalendarRepository
from app.services.color_coordination_service import ColorCoordinationService
from app.services.recommendation_service import classify_garment, get_garment_formality

logger = logging.getLogger(__name__)


class WardrobeGapService:
    # In-memory cache: user_id -> (timestamp, wardrobe_sig, result_dict)
    _CACHE: Dict[str, Tuple[datetime, str, Dict[str, Any]]] = {}

    def __init__(self, db: Session):
        self.db = db
        self.calendar_repo = CalendarRepository(db)

    def analyze_wardrobe(
        self,
        user_id: UUID,
        force_refresh: bool = False,
        preloaded_items: Optional[List[Clothing]] = None,
    ) -> Dict[str, Any]:
        """
        Performs comprehensive wardrobe gap analysis for authenticated user.
        Uses cached results if wardrobe has not changed and analysis is < 6 hours old.
        Reuses `preloaded_items` when provided to avoid duplicate DB scans during Daily Fit generation.
        """
        user_key = str(user_id)
        excluded_statuses = ("queued", "processing", "ready_for_review", "manual_review_required", "failed")

        items: Optional[List[Clothing]] = None
        if preloaded_items is not None:
            items = [
                i for i in preloaded_items
                if not getattr(i, "review_required", False)
                and getattr(i, "processing_status", "completed") not in excluded_statuses
            ]
            wardrobe_sig = "|".join(
                sorted(f"{i.id}:{getattr(i, 'category', '')}:{getattr(i, 'color', '')}:{getattr(i, 'updated_at', '')}" for i in items)
            )
            if not force_refresh and user_key in self._CACHE:
                cached_time, cached_sig, cached_data = self._CACHE[user_key]
                if cached_sig == wardrobe_sig and (datetime.now(timezone.utc) - cached_time) < timedelta(hours=6):
                    return cached_data
        else:
            # Fast lightweight signature check before full ORM hydration when cache exists
            if not force_refresh and user_key in self._CACHE:
                try:
                    sig_rows = (
                        self.db.query(
                            Clothing.id,
                            Clothing.category,
                            Clothing.color,
                            Clothing.updated_at,
                            Clothing.review_required,
                            Clothing.processing_status,
                        )
                        .filter(Clothing.user_id == user_id)
                        .all()
                    )
                    wardrobe_sig_fast = "|".join(
                        sorted(
                            f"{r[0]}:{r[1] or ''}:{r[2] or ''}:{r[3] or ''}"
                            for r in sig_rows
                            if not bool(r[4]) and (r[5] or "completed") not in excluded_statuses
                        )
                    )
                    cached_time, cached_sig, cached_data = self._CACHE[user_key]
                    if cached_sig == wardrobe_sig_fast and (datetime.now(timezone.utc) - cached_time) < timedelta(hours=6):
                        return cached_data
                except Exception:
                    pass

            raw_items = (
                self.db.query(Clothing)
                .filter(Clothing.user_id == user_id)
                .all()
            )
            items = [
                i for i in raw_items
                if not getattr(i, "review_required", False)
                and getattr(i, "processing_status", "completed") not in excluded_statuses
            ]
            wardrobe_sig = "|".join(
                sorted(f"{i.id}:{getattr(i, 'category', '')}:{getattr(i, 'color', '')}:{getattr(i, 'updated_at', '')}" for i in items)
            )
            if not force_refresh and user_key in self._CACHE:
                cached_time, cached_sig, cached_data = self._CACHE[user_key]
                if cached_sig == wardrobe_sig and (datetime.now(timezone.utc) - cached_time) < timedelta(hours=6):
                    return cached_data

        item_count = len(items)

        # 3. Handle Empty Wardrobe
        if item_count == 0:
            result = {
                "total_items": 0,
                "category_distribution": {},
                "formality_distribution": {"casual": 0, "smart_casual": 0, "formal": 0},
                "color_distribution": {"neutrals": 0, "accents": 0},
                "wear_stats": {"recently_worn": 0, "never_or_rarely_worn": 0},
                "gaps": [
                    {
                        "category": "Everyday Essentials",
                        "title": "Build Wardrobe Foundation",
                        "priority": "High",
                        "reason": "Your wardrobe is currently empty. Upload everyday staples to unlock AI outfit recommendations.",
                        "evidence": "0 clothing items cataloged in your wardrobe.",
                        "occasions": ["Casual Daily", "Work & Office"],
                        "suggested_garments": [
                            "Solid White or Black Cotton T-Shirt",
                            "Dark Indigo or Black Denim Jeans",
                            "Everyday Neutral Sneakers",
                            "Versatile Button-Down Shirt",
                        ],
                        "confidence": 1.0,
                    }
                ],
                "last_analyzed_at": datetime.now(timezone.utc).isoformat(),
                "is_balanced": False,
            }
            self._CACHE[user_key] = (datetime.now(timezone.utc), wardrobe_sig, result)
            return result

        # 4. Attribute Breakdown & Taxonomy Counting
        categories: Dict[str, int] = {}
        colors: Dict[str, int] = {}
        formalities = {"casual": 0, "smart_casual": 0, "formal": 0}
        occasions: Dict[str, int] = {}
        neutral_count = 0
        accent_count = 0

        tops_count = 0
        bottoms_count = 0
        outerwear_count = 0
        footwear_count = 0
        formal_count = 0

        for item in items:
            # Archetype classification
            arch = classify_garment(item)
            cat_name = (item.category or "Other").title()
            categories[cat_name] = categories.get(cat_name, 0) + 1

            if arch in ("western_top", "indian_kurti", "indian_kurta", "indian_blouse"):
                tops_count += 1
            elif arch in ("western_bottom", "indian_bottom"):
                bottoms_count += 1
            elif arch == "outerwear":
                outerwear_count += 1
            elif arch == "footwear":
                footwear_count += 1

            # Formality
            f_val = get_garment_formality(item)
            if f_val < 0.45:
                formalities["casual"] += 1
            elif f_val <= 0.70:
                formalities["smart_casual"] += 1
            else:
                formalities["formal"] += 1
                formal_count += 1

            # Occasion
            occ = item.occasion or "Casual Daily"
            occasions[occ] = occasions.get(occ, 0) + 1

            # Color
            c_name = ColorCoordinationService.normalize_color_name(item.color or "Gray")
            colors[c_name.title()] = colors.get(c_name.title(), 0) + 1
            if ColorCoordinationService.is_neutral(c_name):
                neutral_count += 1
            else:
                accent_count += 1

        # 5. Wear History Analysis
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=30)
        recent_wears = (
            self.db.query(WearHistory)
            .filter(WearHistory.user_id == user_id, WearHistory.worn_at >= cutoff_date)
            .count()
        )
        never_worn = sum(1 for i in items if (i.wear_count or 0) == 0)

        # User profile & preferences for lifestyle tailoring
        from app.models.user_preference import UserPreference
        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        pref_styles = pref.preferred_styles if (pref and pref.preferred_styles) else ["smart_casual", "classic"]
        pref_colors = pref.preferred_colors if (pref and pref.preferred_colors) else ["Navy", "Charcoal", "White", "Olive"]
        fits_dict = pref.preferred_fits if (pref and isinstance(pref.preferred_fits, dict)) else {}
        avoided_colors = [c.lower() for c in fits_dict.get("avoided_colors", [])]

        def filter_colors(candidates: List[str]) -> List[str]:
            return [c for c in candidates if c.lower() not in avoided_colors][:4]

        # Extract top owned garment names for combination pairings
        top_items_sample = [f"{i.color or 'Neutral'} {i.name or i.category or 'Garment'}" for i in items if classify_garment(i) in ("western_top", "indian_kurta")][:3]
        bottom_items_sample = [f"{i.color or 'Neutral'} {i.name or i.category or 'Garment'}" for i in items if classify_garment(i) in ("western_bottom", "indian_bottom")][:3]

        # 6. Upcoming Calendar Context
        upcoming_events = self.calendar_repo.list_by_user_and_date_range(
            user_id=user_id,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=14),
        )
        formal_events_count = sum(
            1 for e in upcoming_events
            if any(k in (e.event_type or "").lower() for k in ["interview", "meeting", "wedding", "formal", "business"])
            or any(k in (e.notes or "").lower() for k in ["formal", "black tie", "suit", "business"])
        )

        # 7. Identify Gaps
        gaps: List[Dict[str, Any]] = []

        # Gap A: Ratio of Tops to Bottoms
        if tops_count >= 3 and bottoms_count < 2:
            combos = [f"Pairs with your {t} for a refined everyday rotation" for t in top_items_sample[:2]]
            if not combos:
                combos = ["Pairs with your existing tops to immediately double your weekly rotation"]
            gaps.append({
                "gap_id": "gap_bottoms_rotation_1",
                "category": "Everyday Essentials",
                "title": "Limited Bottoms for Rotation",
                "priority": "High" if bottoms_count == 0 else "Medium",
                "reason": f"Your wardrobe has {tops_count} tops but only {bottoms_count} bottoms, restricting outfit variety.",
                "evidence": f"{tops_count} tops vs {bottoms_count} bottoms in active wardrobe.",
                "occasions": ["Casual Daily", "Work & Office"],
                "suggested_item_type": "Tailored Dark Chinos / Dark Selvedge Denim",
                "suggested_garments": [
                    "Tailored Dark Chinos (Navy or Charcoal)",
                    "Classic Slim / Straight Dark Jeans",
                    "Versatile Neutral Trousers",
                ],
                "existing_coverage": f"{bottoms_count} bottomwear piece(s) owned",
                "potential_combinations": combos,
                "recommended_colors": filter_colors(["Navy", "Charcoal", "Dark Indigo", "Olive"]),
                "recommended_styles": [s for s in pref_styles if s in ("smart_casual", "classic", "minimalist")] or ["smart_casual"],
                "budget_suitability": "Foundational Rotation Essential",
                "citations": [
                    "[Modern Wardrobe Protocol — Optimal Category Ratios in Capsule Planning]",
                    "[TailorBird Editorial Styling Guild — The Rule of 3s for Garment Versatility]",
                ],
                "confidence": 0.95,
            })

        # Gap B: Missing Formal Attire for Calendar Events
        if formal_events_count > 0 and formal_count < 2:
            combos = [f"Pairs over your {b} with dress shirts for executive meetings" for b in bottom_items_sample[:2]]
            gaps.append({
                "gap_id": "gap_formal_calendar_1",
                "category": "Formal & Occasion Wear",
                "title": "Insufficient Formal Attire for Upcoming Events",
                "priority": "High",
                "reason": f"You have {formal_events_count} professional/formal event(s) in your upcoming schedule, but only {formal_count} formal pieces.",
                "evidence": f"{formal_events_count} upcoming calendar event(s) require formal/business attire, but wardrobe has {formal_count} formal items.",
                "occasions": ["Work & Office", "Formal Event"],
                "suggested_item_type": "Structured Tailored Blazer",
                "suggested_garments": [
                    "Structured Tailored Blazer",
                    "Crisp White or Light Blue Oxford Shirt",
                    "Formal Pressed Dress Trousers",
                    "Classic Leather Dress Shoes or Loafers",
                ],
                "existing_coverage": f"{formal_count} formal pieces cataloged",
                "potential_combinations": combos or ["Pairs with tailored bottoms for boardrooms and client dinners"],
                "recommended_colors": filter_colors(["Navy", "Charcoal", "Midnight Blue"]),
                "recommended_styles": ["business_formal", "tailored"],
                "budget_suitability": "High-ROI Investment Piece",
                "citations": [
                    "[Modern Wardrobe Protocol — Business Formal vs Business Casual Standards]",
                    "[TailorBird Conscious Discovery Guild — The High-ROI Wardrobe Gap Hierarchy]",
                ],
                "confidence": 0.96,
            })
        elif formal_count == 0 and item_count >= 5:
            combos = [f"Elevates your {t} for smart-casual dining and presentations" for t in top_items_sample[:2]]
            gaps.append({
                "gap_id": "gap_formal_capsule_1",
                "category": "Formal & Occasion Wear",
                "title": "Missing Formal Capsule",
                "priority": "Medium",
                "reason": "Your wardrobe is entirely casual. Adding 1-2 formal staples ensures readiness for unexpected meetings or dinners.",
                "evidence": f"0 of {item_count} items are classified as formal.",
                "occasions": ["Work & Office", "Formal Event"],
                "suggested_item_type": "Structured Unlined Blazer",
                "suggested_garments": [
                    "Dark Navy or Charcoal Blazer",
                    "Tailored Formal Pants",
                ],
                "existing_coverage": "0 formal items cataloged",
                "potential_combinations": combos or ["Instantly bridges casual and smart-casual settings"],
                "recommended_colors": filter_colors(["Navy", "Charcoal", "Black"]),
                "recommended_styles": ["smart_casual", "classic"],
                "budget_suitability": "Wardrobe Elevating Staple",
                "citations": [
                    "[Modern Wardrobe Protocol — The Smart Casual Spectrum and Hybrid Work]",
                ],
                "confidence": 0.88,
            })

        # Gap C: Missing Layering / Outerwear
        if outerwear_count == 0 and item_count >= 4:
            combos = [f"Layers over your {t} for architectural depth and trans-seasonal comfort" for t in top_items_sample[:2]]
            gaps.append({
                "gap_id": "gap_outerwear_layering_1",
                "category": "Outerwear & Layering",
                "title": "No Layering or Outerwear Pieces",
                "priority": "Medium",
                "reason": "Outerwear expands outfit combinations significantly and provides weather adaptability.",
                "evidence": f"{item_count} items cataloged with 0 jackets, coats, or cardigans.",
                "occasions": ["Casual Daily", "Travel & Airport"],
                "suggested_item_type": "Cotton-Twill Overshirt or Tailored Wool Coat",
                "suggested_garments": [
                    "Lightweight Denim or Utility Overshirt",
                    "Tailored Wool Blend Coat or Trench",
                    "Neutral Cardigan or Zip Bomber",
                ],
                "existing_coverage": "0 outerwear items cataloged",
                "potential_combinations": combos or ["Expands layering combinations across spring, autumn, and winter"],
                "recommended_colors": filter_colors(["Olive", "Navy", "Camel", "Charcoal"]),
                "recommended_styles": ["minimalist", "smart_casual"],
                "budget_suitability": "Trans-seasonal Longevity Piece",
                "citations": [
                    "[Textile Guild Standards — Trans-seasonal Layering with Midweight Fabrics]",
                    "[TailorBird Color Architecture — Neutral Anchoring: Navy, Charcoal, Olive, and Camel]",
                ],
                "confidence": 0.92,
            })

        # Gap D: Missing Footwear
        if footwear_count == 0:
            gaps.append({
                "gap_id": "gap_footwear_anchor_1",
                "category": "Footwear",
                "title": "Wardrobe Missing Cataloged Footwear",
                "priority": "Medium",
                "reason": "No shoes are currently in your digital wardrobe, limiting full-look recommendations.",
                "evidence": "0 pairs of shoes found in wardrobe.",
                "occasions": ["Casual Daily", "Work & Office"],
                "suggested_item_type": "Clean Minimalist Leather Sneaker or Suede Loafer",
                "suggested_garments": [
                    "Clean Minimalist White Sneakers",
                    "Dark Leather Loafers or Boots",
                ],
                "existing_coverage": "0 pairs of shoes cataloged",
                "potential_combinations": ["Anchors every bottom and top combination in your existing wardrobe"],
                "recommended_colors": filter_colors(["White", "Dark Brown", "Black", "Tan"]),
                "recommended_styles": ["minimalist", "classic"],
                "budget_suitability": "Daily Foundation Anchor",
                "citations": [
                    "[Modern Wardrobe Protocol — Occasion Footwear Harmony Rules]",
                ],
                "confidence": 0.94,
            })

        # Gap D2: Occasion-Specific Pairing Gaps (Part 9)
        # Check formal shirts vs casual tops
        has_formal_shirt = any(classify_garment(i) == "western_top" and get_garment_formality(i) >= 0.65 for i in items)
        if tops_count >= 3 and not has_formal_shirt:
            gaps.append({
                "gap_id": "gap_formal_shirts_1",
                "category": "Formal & Occasion Wear",
                "title": "Casual Tops Predominant, Missing Formal Shirts",
                "priority": "High" if formal_events_count > 0 else "Medium",
                "reason": "You have casual tops but no suitable formal office shirts or tailored blouses for business meetings.",
                "evidence": f"{tops_count} tops cataloged with 0 formal shirts.",
                "occasions": ["Office", "Business meeting", "Interview"],
                "suggested_item_type": "Crisp Tailored Oxford Dress Shirt",
                "suggested_garments": [
                    "Tailored White Button-Down Dress Shirt",
                    "Crisp Light Blue Oxford Cotton Shirt",
                ],
                "existing_coverage": f"{tops_count} casual tops vs 0 formal shirts",
                "potential_combinations": [f"Coordinates with your {b} for professional polish" for b in bottom_items_sample[:2]] or ["Pairs with tailored trousers for office rotation"],
                "recommended_colors": filter_colors(["White", "Light Blue", "French Blue"]),
                "recommended_styles": ["formal", "classic"],
                "budget_suitability": "Professional Foundation",
                "citations": [
                    "[Modern Wardrobe Protocol — Business Formal vs Business Casual Standards]",
                    "[Textile Guild Standards — Natural Fibers vs Synthetics: Breathability and Drape]",
                ],
                "confidence": 0.93,
            })

        # Check ethnic garments vs traditional footwear
        has_ethnic_clothing = any(classify_garment(i) in ("indian_saree", "indian_kurta", "indian_lehenga", "indian_sherwani") for i in items)
        has_ethnic_shoes = any(classify_garment(i) == "footwear" and any(k in (i.name or "").lower() for k in ["mojari", "jutti", "kolhapuri", "ethnic", "traditional"]) for i in items)
        if has_ethnic_clothing and not has_ethnic_shoes:
            gaps.append({
                "gap_id": "gap_ethnic_footwear_1",
                "category": "Traditional & Festive",
                "title": "Traditional Outfits Missing Compatible Ethnic Footwear",
                "priority": "Medium",
                "reason": "You have wedding and festival outfits but no matching traditional footwear (juttis or mojaris).",
                "evidence": "Ethnic garments present in wardrobe with 0 ethnic footwear pairs.",
                "occasions": ["Wedding", "Festival"],
                "suggested_item_type": "Handcrafted Leather Mojari or Jutti",
                "suggested_garments": [
                    "Handcrafted Leather Mojari or Jutti",
                    "Embellished Ethnic Flat or Block Heel",
                ],
                "existing_coverage": "Traditional attire present without compatible footwear",
                "potential_combinations": ["Completes your festive Kurtas and traditional wear ensembles"],
                "recommended_colors": filter_colors(["Tan Leather", "Antique Gold", "Black"]),
                "recommended_styles": ["traditional", "festive"],
                "budget_suitability": "Ceremonial Essential",
                "citations": [
                    "[Modern Wardrobe Protocol — Traditional and Festive Attire Coordination]",
                ],
                "confidence": 0.91,
            })

        # Check formal trousers vs formal footwear
        has_formal_bottoms = any(classify_garment(i) in ("western_bottom", "indian_bottom") and get_garment_formality(i) >= 0.70 for i in items)
        has_dress_shoes = any(classify_garment(i) == "footwear" and any(k in (i.name or "").lower() for k in ["oxford", "derby", "formal", "dress shoe", "pump", "heel"]) for i in items)
        if has_formal_bottoms and not has_dress_shoes:
            gaps.append({
                "gap_id": "gap_formal_shoes_1",
                "category": "Professional & Academic",
                "title": "Formal Trousers Present Without Formal Shoes",
                "priority": "High",
                "reason": "You have formal trousers but no compatible formal leather shoes or dress heels to anchor office attire.",
                "evidence": "Formal bottoms present with only casual or athletic shoes.",
                "occasions": ["Office", "Business meeting", "Interview"],
                "suggested_item_type": "Classic Leather Oxfords or Dress Loafers",
                "suggested_garments": [
                    "Classic Leather Oxfords or Derbies",
                    "Polished Leather Penny Loafers",
                ],
                "existing_coverage": "Formal bottoms present with 0 dress shoes",
                "potential_combinations": [f"Anchors your {b} for executive and professional settings" for b in bottom_items_sample[:2]] or ["Anchors formal trousers for boardrooms"],
                "recommended_colors": filter_colors(["Dark Brown", "Black", "Burgundy"]),
                "recommended_styles": ["business_formal", "classic"],
                "budget_suitability": "Enduring Leather Investment",
                "citations": [
                    "[Modern Wardrobe Protocol — Occasion Footwear Harmony Rules]",
                ],
                "confidence": 0.95,
            })

        # Gap E: Color Balance & Neutral Saturation
        if item_count >= 6 and (neutral_count / item_count) >= 0.90:
            gaps.append({
                "gap_id": "gap_color_balance_1",
                "category": "Color Balance",
                "title": "High Concentration of Neutrals",
                "priority": "Low",
                "reason": "Over 90% of your wardrobe consists of dark neutrals. Introducing subtle color accents can invigorate daily styling.",
                "evidence": f"{neutral_count} of {item_count} items are neutral shades.",
                "occasions": ["Casual Daily", "Weekend Outing"],
                "suggested_item_type": "Subtle Earthy Accent Shirt or Layer",
                "suggested_garments": [
                    "Olive, Sage, or Terracotta Accent Shirt",
                    "Mustard or Burgundy Layering Piece",
                ],
                "existing_coverage": f"{neutral_count} neutral garments cataloged (>{int(neutral_count/item_count*100)}% of wardrobe)",
                "potential_combinations": [f"Adds tonal depth when layered over your {t}" for t in top_items_sample[:2]] or ["Layers over monochrome staples"],
                "recommended_colors": filter_colors(["Olive", "Terracotta", "Sage", "Rust"]),
                "recommended_styles": ["smart_casual", "tonal"],
                "budget_suitability": "Accent Piece (30% Rule)",
                "citations": [
                    "[TailorBird Editorial Styling Guild — The 70/30 Neutral Foundation Rule]",
                    "[TailorBird Color Architecture — Tonal Layering and Monochromatic Elegance]",
                ],
                "confidence": 0.82,
            })

        # Gap F: Underutilized Garments
        if never_worn >= 4 and item_count >= 8:
            gaps.append({
                "gap_id": "gap_utilization_1",
                "category": "Wardrobe Utilization",
                "title": "Multiple Unworn Garments",
                "priority": "Low",
                "reason": f"You have {never_worn} items that have never been logged in wear history. Consider styling them or adding versatile companions.",
                "evidence": f"{never_worn} of {item_count} garments have 0 logged wears.",
                "occasions": ["Casual Daily"],
                "suggested_item_type": "Versatile Neutral Base T-Shirt or Chino",
                "suggested_garments": [
                    "Neutral Base T-Shirts to pair with unworn statement pieces",
                ],
                "existing_coverage": f"{never_worn} unworn garments cataloged",
                "potential_combinations": ["Provides simple neutral anchor to unlock your unworn statement pieces"],
                "recommended_colors": filter_colors(["White", "Charcoal", "Black", "Ecru"]),
                "recommended_styles": ["minimalist", "classic"],
                "budget_suitability": "Wardrobe Unlocker",
                "citations": [
                    "[TailorBird Editorial Styling Guild — The Rule of 3s for Garment Versatility]",
                    "[Textile Guild Standards — Cost-Per-Wear Calculus and Quality Investment]",
                ],
                "confidence": 0.80,
            })

        # Sort gaps by priority: High -> Medium -> Low
        priority_order = {"High": 0, "Medium": 1, "Low": 2}
        gaps.sort(key=lambda x: priority_order.get(x["priority"], 3))

        result = {
            "total_items": item_count,
            "category_distribution": categories,
            "formality_distribution": formalities,
            "color_distribution": {
                "neutrals": neutral_count,
                "accents": accent_count,
                "breakdown": colors,
            },
            "occasions_distribution": occasions,
            "wear_stats": {
                "recently_worn_30_days": recent_wears,
                "unworn_garments": never_worn,
            },
            "gaps": gaps,
            "last_analyzed_at": datetime.now(timezone.utc).isoformat(),
            "is_balanced": len(gaps) == 0,
        }

        self._CACHE[user_key] = (datetime.now(timezone.utc), wardrobe_sig, result)
        return result
