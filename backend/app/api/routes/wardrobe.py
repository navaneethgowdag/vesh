import logging
import time
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from app.api.deps import get_db, get_current_user
from app.schemas.wardrobe import ClothingCreate, ClothingUpdate, ClothingResponse
from app.services.cache_service import cache_service, TTL_WARDROBE
from app.services.wardrobe_service import WardrobeService
from app.models.user import User

logger = logging.getLogger("tailorbird.wardrobe")
router = APIRouter(prefix="/wardrobe", tags=["wardrobe"])


@router.get("", response_model=List[ClothingResponse])
def get_wardrobe(
    category: Optional[str] = Query(None),
    style: Optional[str] = Query(None),
    color: Optional[str] = Query(None),
    season: Optional[str] = Query(None),
    pattern: Optional[str] = Query(None),
    fabric: Optional[str] = Query(None),
    occasion: Optional[str] = Query(None),
    is_favorite: Optional[bool] = Query(None),
    review_status: Optional[str] = Query(None, description="'all', 'pending', or 'accepted'"),
    wardrobe_group: Optional[str] = Query(None, description="'daily_work', 'party_evening', 'luxury_special'"),
    wear_tier: Optional[str] = Query(None, description="'daily', 'elevated', 'luxury_special'"),
    is_luxury: Optional[bool] = Query(None),
    reserved_status: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    t0 = time.perf_counter()
    # User-scoped Redis cache for standard unfiltered paginated wardrobe loads
    has_filters = any(
        v is not None
        for v in (category, style, color, season, pattern, fabric, occasion, is_favorite, wardrobe_group, wear_tier, is_luxury, reserved_status)
    )
    cache_key = (
        cache_service.build_key("wardrobe", f"{current_user.id}:list:{limit}:{offset}:{review_status or 'all'}")
        if not has_filters
        else None
    )
    if cache_key:
        cached_payload = cache_service.get(cache_key)
        if isinstance(cached_payload, list):
            logger.info(
                "[WardrobeTrace] user_id=%s count=%d cache_hit=true total_ms=%.2f",
                current_user.id,
                len(cached_payload),
                (time.perf_counter() - t0) * 1000.0,
            )
            return cached_payload

    service = WardrobeService(db)
    try:
        items = service.get_wardrobe(
            user_id=current_user.id,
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
        t_query = time.perf_counter()
        serialized = [ClothingResponse.model_validate(it) for it in items]
        if cache_key:
            cache_service.set(
                cache_key,
                [item.model_dump(mode="json") for item in serialized],
                ttl_seconds=TTL_WARDROBE,
            )
        t_end = time.perf_counter()
        logger.info(
            "[WardrobeTrace] user_id=%s count=%d cache_hit=false query_ms=%.2f serialize_ms=%.2f total_ms=%.2f",
            current_user.id,
            len(serialized),
            (t_query - t0) * 1000.0,
            (t_end - t_query) * 1000.0,
            (t_end - t0) * 1000.0,
        )
        return serialized
    except (OperationalError, SQLAlchemyError) as db_err:
        try:
            db.rollback()
        except Exception:
            pass
        logger.error(f"[Wardrobe] Database error retrieving wardrobe for user={current_user.id}: {db_err}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Wardrobe data is temporarily unavailable. Please retry.",
            headers={"Retry-After": "2"},
        )


@router.post("", response_model=ClothingResponse, status_code=status.HTTP_201_CREATED)
def add_clothing_item(
    item_in: ClothingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = WardrobeService(db)
    data = item_in.model_dump()
    return service.add_item(user_id=current_user.id, **data)


@router.get("/search", response_model=List[ClothingResponse])
def search_wardrobe(
    q: str = Query(..., min_length=1),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = WardrobeService(db)
    return service.search_items(user_id=current_user.id, query=q, limit=limit, offset=offset)


@router.get("/{item_id}", response_model=ClothingResponse)
def get_clothing_item(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = WardrobeService(db)
    return service.get_item(item_id=item_id, user_id=current_user.id)


@router.patch("/{item_id}", response_model=ClothingResponse)
def update_clothing_item(
    item_id: UUID,
    update_in: ClothingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = WardrobeService(db)
    data = update_in.model_dump(exclude_unset=True)
    return service.update_item(item_id=item_id, user_id=current_user.id, **data)


class BulkDeleteRequest(BaseModel):
    item_ids: List[UUID] = Field(..., min_length=1, max_length=100)


class BulkDeleteResponse(BaseModel):
    deleted_ids: List[str]
    failed_ids: List[str]
    deleted_count: int
    failed_count: int


@router.post("/bulk-delete", response_model=BulkDeleteResponse)
def bulk_delete_clothing_items(
    payload: BulkDeleteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = WardrobeService(db)
    result = service.bulk_delete_items(item_ids=payload.item_ids, user_id=current_user.id)
    if result["deleted_count"] > 0:
        cache_service.invalidate_user_wardrobe(current_user.id)
    return result


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clothing_item(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = WardrobeService(db)
    service.delete_item(item_id=item_id, user_id=current_user.id)
    return None


# Mount wardrobe aliases for garment image endpoints
from app.api.routes.clothing import (
    upload_clothing_image,
    get_processing_status,
    get_original_image,
)

router.add_api_route("/upload", upload_clothing_image, methods=["POST"], status_code=status.HTTP_202_ACCEPTED)
router.add_api_route("/{item_id}/processing-status", get_processing_status, methods=["GET"])
router.add_api_route("/{item_id}/image/original", get_original_image, methods=["GET"])


