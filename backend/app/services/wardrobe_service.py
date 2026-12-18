from typing import Optional, List
from uuid import UUID
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.models.clothing import Clothing
from app.repositories.wardrobe_repository import WardrobeRepository
from app.repositories.suggestion_cache_repository import SuggestionCacheRepository


class WardrobeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = WardrobeRepository(db)

    def get_wardrobe(
        self,
        user_id: UUID,
        category: Optional[str] = None,
        style: Optional[str] = None,
        color: Optional[str] = None,
        season: Optional[str] = None,
        pattern: Optional[str] = None,
        fabric: Optional[str] = None,
        occasion: Optional[str] = None,
        is_favorite: Optional[bool] = None,
        review_status: Optional[str] = None,
        wardrobe_group: Optional[str] = None,
        wear_tier: Optional[str] = None,
        is_luxury: Optional[bool] = None,
        reserved_status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Clothing]:
        return self.repo.list_for_user(
            user_id=user_id,
            category=category,
            style=style,
            color=color,
            season=season,
            pattern=pattern,
            fabric=fabric,
            occasion=occasion,
            is_favorite=is_favorite,
            review_status=review_status,
            wardrobe_group=wardrobe_group,
            wear_tier=wear_tier,
            is_luxury=is_luxury,
            reserved_status=reserved_status,
            limit=limit,
            offset=offset,
        )

    def get_item(self, item_id: UUID, user_id: UUID) -> Clothing:
        item = self.repo.get_by_id(item_id)
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
        if item.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this wardrobe item")
        return item

    def add_item(self, user_id: UUID, **data) -> Clothing:
        created = self.repo.create(user_id=user_id, **data)
        SuggestionCacheRepository(self.db).invalidate_user_caches(user_id)
        return created

    def update_item(self, item_id: UUID, user_id: UUID, **data) -> Clothing:
        item = self.get_item(item_id, user_id)
        updated = self.repo.update(item, **data)
        SuggestionCacheRepository(self.db).invalidate_user_caches(user_id)
        return updated

    def delete_item(self, item_id: UUID, user_id: UUID) -> None:
        item = self.get_item(item_id, user_id)
        if item.media_asset_id:
            from app.services.clothing_image_service import ClothingImageService
            ClothingImageService(self.db).delete_images_for_clothing(item_id, user_id)
        self.repo.delete(item)
        SuggestionCacheRepository(self.db).invalidate_user_caches(user_id)

    def bulk_delete_items(self, item_ids: List[UUID], user_id: UUID) -> dict:
        """Delete multiple owned garments safely, returning per-item results."""
        deleted_ids: List[str] = []
        failed_ids: List[str] = []
        seen = set()

        from app.services.clothing_image_service import ClothingImageService
        img_service = ClothingImageService(self.db)

        for raw_id in item_ids:
            if raw_id in seen:
                continue
            seen.add(raw_id)
            try:
                item = self.get_item(raw_id, user_id)
                if item.media_asset_id:
                    img_service.delete_images_for_clothing(raw_id, user_id)
                self.repo.delete(item)
                deleted_ids.append(str(raw_id))
            except Exception:
                failed_ids.append(str(raw_id))

        if deleted_ids:
            SuggestionCacheRepository(self.db).invalidate_user_caches(user_id)

        return {
            "deleted_ids": deleted_ids,
            "failed_ids": failed_ids,
            "deleted_count": len(deleted_ids),
            "failed_count": len(failed_ids),
        }

    def search_items(self, user_id: UUID, query: str, limit: int = 50, offset: int = 0) -> List[Clothing]:
        return self.repo.search(user_id=user_id, query=query, limit=limit, offset=offset)

