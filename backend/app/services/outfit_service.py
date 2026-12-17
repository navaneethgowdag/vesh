from typing import Optional, List
from uuid import UUID
from sqlalchemy.orm import Session, joinedload
from fastapi import HTTPException, status
from app.models.outfit import Outfit
from app.models.recommendation import Recommendation
from app.models.recommendation_feedback import RecommendationFeedback
from app.repositories.outfit_repository import OutfitRepository
from app.repositories.wardrobe_repository import WardrobeRepository
from app.ai.outfit_compatibility import compatibility_engine


class OutfitService:
    def __init__(self, db: Session):
        self.db = db
        self.outfit_repo = OutfitRepository(db)
        self.wardrobe_repo = WardrobeRepository(db)

    def list_outfits(self, user_id: UUID, limit: int = 50, offset: int = 0) -> List[Outfit]:
        return self.outfit_repo.list_for_user(user_id, limit=limit, offset=offset)

    def list_saved_outfits(self, user_id: UUID, limit: int = 50, offset: int = 0) -> List[Outfit]:
        """Return deduplicated outfits explicitly saved by the authenticated user."""
        rows = (
            self.db.query(RecommendationFeedback)
            .join(Recommendation, RecommendationFeedback.recommendation_id == Recommendation.id)
            .join(Outfit, Recommendation.outfit_id == Outfit.id)
            .options(joinedload(RecommendationFeedback.recommendation).joinedload(Recommendation.outfit).joinedload(Outfit.clothing_items))
            .filter(
                RecommendationFeedback.user_id == user_id,
                RecommendationFeedback.action == "save",
                Outfit.user_id == user_id,
            )
            .order_by(RecommendationFeedback.created_at.desc())
            .all()
        )
        seen_ids = set()
        seen_combos = set()
        saved: List[Outfit] = []
        for fb in rows:
            rec = getattr(fb, "recommendation", None)
            outfit = getattr(rec, "outfit", None) if rec else None
            if not outfit or outfit.id in seen_ids:
                continue
            item_sig = tuple(sorted(str(it.id) for it in (outfit.clothing_items or [])))
            if item_sig and item_sig in seen_combos:
                continue
            seen_ids.add(outfit.id)
            if item_sig:
                seen_combos.add(item_sig)
            saved.append(outfit)
        return saved[offset : offset + limit]

    def unsave_outfit(self, outfit_id: UUID, user_id: UUID) -> None:
        """Remove saved status for an outfit without deleting historical recommendation records."""
        outfit = self.get_outfit(outfit_id, user_id)
        rec_ids = [
            r[0]
            for r in self.db.query(Recommendation.id)
            .filter(Recommendation.user_id == user_id, Recommendation.outfit_id == outfit.id)
            .all()
        ]
        if rec_ids:
            (
                self.db.query(RecommendationFeedback)
                .filter(
                    RecommendationFeedback.user_id == user_id,
                    RecommendationFeedback.action == "save",
                    RecommendationFeedback.recommendation_id.in_(rec_ids),
                )
                .delete(synchronize_session=False)
            )
            self.db.commit()

    def get_outfit(self, outfit_id: UUID, user_id: UUID) -> Outfit:
        """Fetch one outfit enforcing per-user ownership (403 on other users' outfits)."""
        outfit = self.outfit_repo.get_by_id(outfit_id)
        if not outfit:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outfit not found")
        if outfit.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this outfit")
        return outfit

    def create_outfit(
        self,
        user_id: UUID,
        clothing_item_ids: List[UUID],
        name: str,
        description: Optional[str] = None,
        occasion: str = "Casual Daily",
        season: str = "All-Season",
        style: str = "Minimal",
        image_url: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> Outfit:
        items = [self.wardrobe_repo.get_by_id(cid) for cid in clothing_item_ids]
        items = [i for i in items if i is not None]

        # Outfits may only reference the creator's own wardrobe items.
        foreign = [i for i in items if i.user_id != user_id]
        if foreign:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Outfits can only include your own wardrobe items",
            )

        # Calculate compatibility score
        eval_res = compatibility_engine.evaluate_compatibility(
            items=items,
            target_occasion=occasion,
            target_season=season,
        )

        return self.outfit_repo.create(
            user_id=user_id,
            clothing_item_ids=[i.id for i in items],
            name=name,
            description=description,
            occasion=occasion,
            season=season,
            style=style,
            compatibility_score=eval_res["overall_score"],
            image_url=image_url or (items[0].image_url if items else None),
            tags=tags or [],
        )

    def update_outfit(self, outfit_id: UUID, user_id: UUID, **kwargs) -> Outfit:
        outfit = self.get_outfit(outfit_id, user_id)
        return self.outfit_repo.update(outfit, **kwargs)

    def delete_outfit(self, outfit_id: UUID, user_id: UUID) -> None:
        outfit = self.get_outfit(outfit_id, user_id)
        self.outfit_repo.delete(outfit)

