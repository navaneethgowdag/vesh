"""
TailorBird Shopping Recommendation & Product Ranking Service.
Analyzes user's accepted wardrobe, detected gaps, and personalized style profile
to recommend and rank intelligent fashion purchases using `tailorbird_product_ranker.joblib`
when a live product provider is configured (zero fabricated products).
"""

from typing import List, Dict, Any, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.user_preference import UserPreference
from app.models.clothing import Clothing
from app.services.wardrobe_gap_service import WardrobeGapService
from app.services.recommendation_ml_service import recommendation_ml_service
from app.services.shopping.product_provider import (
    ProductDiscoveryService,
    ProductSearchRequest,
    ProductResult,
)


class ProductRankingService:
    """
    Ranks shopping discovery products against the user's specific styling profile
    using `tailorbird_product_ranker.joblib` (with deterministic fallback when unavailable).
    """

    @staticmethod
    def score_product_deterministic(
        product: ProductResult,
        user_pref: Optional[UserPreference],
        user_clothing: List[Clothing],
        gap_id: Optional[str] = None,
    ) -> float:
        score = 0.50
        if not user_pref:
            return score

        fits_dict = user_pref.preferred_fits if isinstance(user_pref.preferred_fits, dict) else {}
        preferred_styles = [s.lower() for s in (user_pref.preferred_styles or [])]
        preferred_colors = [c.lower() for c in (user_pref.preferred_colors or [])]
        avoided_colors = [c.lower() for c in fits_dict.get("avoided_colors", [])]
        budget_tier = fits_dict.get("budget_preference") or (
            user_pref.shopping_preferences.get("budget_tier") if user_pref.shopping_preferences else "mid_range"
        )

        p_style = (product.style or "").lower()
        p_color = (product.color or "").lower()

        if product.gap_id and product.gap_id == gap_id:
            score += 0.25
        elif product.gap_id:
            score += 0.15

        if p_style and any(s in p_style or p_style in s for s in preferred_styles):
            score += 0.15

        if p_color:
            if any(c in p_color or p_color in c for c in preferred_colors):
                score += 0.15
            if any(c in p_color or p_color in c for c in avoided_colors):
                score -= 0.30

        if budget_tier and product.budget_tier.lower() == str(budget_tier).lower():
            score += 0.10

        cat_lower = product.category.lower()
        if "blazer" in cat_lower or "outerwear" in cat_lower:
            if any("shirt" in (c.category or "").lower() or "trouser" in (c.category or "").lower() for c in user_clothing):
                score += 0.10
        elif "footwear" in cat_lower:
            score += 0.08

        return max(0.1, min(1.0, round(score, 4)))

    @staticmethod
    def rank_products(
        products: List[ProductResult],
        user_pref: Optional[UserPreference],
        user_clothing: List[Clothing],
        target_occasion: str = "everyday",
        user: Any = None,
    ) -> List[tuple[float, ProductResult, str]]:
        """
        Rank products using `tailorbird_product_ranker.joblib` when available,
        combined with deterministic gap/safety scoring.
        Returns list of (score, product, scoring_method).
        """
        if not products:
            return []

        det_scores = [
            ProductRankingService.score_product_deterministic(p, user_pref, user_clothing, p.gap_id)
            for p in products
        ]

        # Build feature rows for product ranker
        ml_scores: Optional[List[float]] = None
        if recommendation_ml_service.rankers["product"].is_loaded:
            feature_rows = []
            fits_dict = user_pref.preferred_fits if (user_pref and isinstance(user_pref.preferred_fits, dict)) else {}
            pref_styles = [s.lower() for s in (getattr(user_pref, "preferred_styles", None) or [])]
            pref_colors = [c.lower() for c in (getattr(user_pref, "preferred_colors", None) or [])]
            avoided_colors = [c.lower() for c in fits_dict.get("avoided_colors", [])]

            for idx, p in enumerate(products):
                p_col = (p.color or "").lower()
                p_sty = (p.style or "").lower()
                c_match = 0.85 if any(c in p_col for c in pref_colors) else (0.20 if any(c in p_col for c in avoided_colors) else 0.65)
                s_match = 0.85 if any(s in p_sty for s in pref_styles) else 0.65
                feature_rows.append(
                    recommendation_ml_service.construct_product_features(
                        product=p,
                        user=user,
                        user_pref=user_pref,
                        target_occasion=target_occasion,
                        style_match=s_match,
                        colour_match=c_match,
                        category_match=0.80 if p.gap_id else 0.60,
                        budget_match=0.80,
                        novelty_match=0.65,
                        usage_match=0.75,
                    )
                )
            ml_scores = recommendation_ml_service.predict_product_scores(feature_rows)

        ranked: List[tuple[float, ProductResult, str]] = []
        for idx, p in enumerate(products):
            if ml_scores is not None and idx < len(ml_scores):
                final_score = round(0.65 * ml_scores[idx] + 0.35 * det_scores[idx], 4)
                method = "product_ranker_ml"
            else:
                final_score = det_scores[idx]
                method = "deterministic_fallback"
            ranked.append((final_score, p, method))

        ranked.sort(key=lambda x: x[0], reverse=True)
        return ranked


class ShoppingRecommendationService:
    def __init__(self, db: Session):
        self.db = db
        self.gap_service = WardrobeGapService(db)
        self.discovery_service = ProductDiscoveryService()
        self.ranking_service = ProductRankingService()

    def get_gap_recommendations(self, user_id: UUID, limit: int = 8) -> Dict[str, Any]:
        """
        Generates personalized shopping recommendations directly linked to identified wardrobe gaps.
        Never fabricates fake products when external provider is unconfigured.
        """
        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        accepted_items = self.db.query(Clothing).filter(Clothing.user_id == user_id).all()
        active_items = [i for i in accepted_items if not getattr(i, "review_required", False)]

        provider_status = self.discovery_service.get_status()
        prod_slot = recommendation_ml_service.rankers["product"]

        if not provider_status.is_live_configured:
            return {
                "user_id": str(user_id),
                "recommendations": [],
                "total_count": 0,
                "provider_status": provider_status.model_dump(),
                "product_ranker_status": prod_slot.to_status_dict(),
            }

        gap_analysis = self.gap_service.analyze_wardrobe(user_id=user_id)
        gaps = gap_analysis.get("gaps", [])

        dismissed_ids = set(pref.dismissed_products if pref else [])
        saved_ids = set(pref.saved_products if pref else [])

        all_recommendations: List[ProductResult] = []
        for idx, gap in enumerate(gaps[:3]):
            gap_id = gap.get("gap_id") or f"gap-{idx}"
            query = gap.get("title") or gap.get("category") or "essentials"
            suggested = gap.get("suggested_garments", [])
            search_q = suggested[0] if suggested else query

            req = ProductSearchRequest(
                query=search_q,
                category=gap.get("category"),
                budget_tier=pref.shopping_preferences.get("budget_tier", "mid_range") if (pref and pref.shopping_preferences) else "mid_range",
                gap_id=gap_id,
                gap_title=gap.get("title"),
                limit=4,
            )
            results = self.discovery_service.search_products(req)
            for r in results:
                if r.id in dismissed_ids:
                    continue
                r.is_saved = r.id in saved_ids
                r.gap_id = gap_id
                r.match_reason = (
                    f"Directly resolves your '{gap.get('title')}' gap. "
                    f"Completes versatile outfits across {', '.join(gap.get('occasions', ['Daily styling'])[:2])}."
                )
                all_recommendations.append(r)

        if len(all_recommendations) < 3:
            req = ProductSearchRequest(
                query="white shirt oxford sneakers",
                budget_tier=pref.shopping_preferences.get("budget_tier", "mid_range") if (pref and pref.shopping_preferences) else "mid_range",
                limit=4,
            )
            for r in self.discovery_service.search_products(req):
                if r.id not in dismissed_ids and r.id not in [x.id for x in all_recommendations]:
                    r.is_saved = r.id in saved_ids
                    r.match_reason = "Core wardrobe building block that unlocks multiple outfit combinations."
                    all_recommendations.append(r)

        ranked_tuples = self.ranking_service.rank_products(
            products=all_recommendations,
            user_pref=pref,
            user_clothing=active_items,
            target_occasion="everyday",
        )
        ranked = [p for _, p, _ in ranked_tuples[:limit]]

        return {
            "user_id": str(user_id),
            "recommendations": [p.model_dump() for p in ranked],
            "total_count": len(ranked),
            "provider_status": provider_status.model_dump(),
            "product_ranker_status": prod_slot.to_status_dict(),
        }

    def get_trending_in_your_style(self, user_id: UUID, limit: int = 6) -> Dict[str, Any]:
        return {
            "user_id": str(user_id),
            "trending_products": [],
            "style_theme": "",
            "provider_status": {
                "is_live_configured": False,
                "status": "blocked",
                "message": "Trending clothing discovery is deferred behind feature flag.",
            },
        }

    def save_product(self, user_id: UUID, product_id: str, product_data: Optional[Dict[str, Any]] = None) -> bool:
        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        if not pref:
            pref = UserPreference(user_id=user_id)
            self.db.add(pref)
        saved = list(pref.saved_products or [])
        if product_id not in saved:
            saved.append(product_id)
            pref.saved_products = saved
            self.db.commit()
        return True

    def dismiss_product(self, user_id: UUID, product_id: str) -> bool:
        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        if not pref:
            pref = UserPreference(user_id=user_id)
            self.db.add(pref)
        dismissed = list(pref.dismissed_products or [])
        if product_id not in dismissed:
            dismissed.append(product_id)
            pref.dismissed_products = dismissed
            self.db.commit()
        return True

    def mark_already_owned(self, user_id: UUID, product_id: str, gap_category: Optional[str] = None) -> bool:
        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        if not pref:
            pref = UserPreference(user_id=user_id)
            self.db.add(pref)
        dismissed = list(pref.dismissed_products or [])
        if product_id not in dismissed:
            dismissed.append(product_id)
            pref.dismissed_products = dismissed
            self.db.commit()
        return True
