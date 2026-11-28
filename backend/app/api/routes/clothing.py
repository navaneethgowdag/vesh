import io
import uuid
import logging
import hashlib
import threading
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from uuid import UUID
from PIL import Image

from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    File,
    Form,
    HTTPException,
    Response,
    status,
)
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.redis import get_rq_redis_client
from app.api.deps import get_db, get_current_user, get_current_user_optional
from app.core.rate_limiter import RateLimit
from app.models.user import User
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.schemas.wardrobe import (
    ClothingResponse,
    ClothingUploadResponse,
    ClothingProcessingStatusResponse,
    ClothingImageActionResponse,
    ClothingPredictionResponse,
    ClothingAttributesUpdateRequest,
    ClothingAttributesResponse,
    ClothingFinalizeRequest,
    BulkFinalizeRequest,
    BulkFinalizeResponse,
    ClothingReanalyzeResponse,
    ClothingAvatarAttributesResponse,
    BatchUploadResponse,
    BatchStatusResponse,
)
from app.services.clothing_image_service import ClothingImageService
from app.services.job_service import JobService, DEFAULT_QUEUE_NAME
from app.services.batch_upload_service import BatchUploadService
from app.services.garment_classifier_service import garment_classifier
from app.services.clothing_prediction_service import prediction_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/clothing", tags=["clothing"])

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB limit


@router.post(
    "/upload",
    response_model=ClothingUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(RateLimit(requests=20, window=60, scope="clothing_upload"))],
)
async def upload_clothing_image(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    category: Optional[str] = Form("Tops"),
    color: Optional[str] = Form("White"),
    secondary_color: Optional[str] = Form(None),
    pattern: Optional[str] = Form("Solid"),
    material: Optional[str] = Form(None),
    fit: Optional[str] = Form("Regular"),
    brand: Optional[str] = Form(None),
    size: Optional[str] = Form(None),
    season: Optional[str] = Form("All-Season"),
    occasion: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    upload_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Accepts garment photograph, validates and optimizes it strictly below 500 KB
    before a single Backblaze B2 upload, persists metadata in Neon PostgreSQL,
    and executes EfficientNet-B0 attribute extraction directly from the optimized asset.
    Idempotent across retries when `upload_id` is supplied.
    """
    if not file.content_type or not (
        file.content_type.startswith("image/")
        or (file.filename and file.filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".heic", ".avif")))
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image format. Supported formats: JPEG, PNG, WebP.",
        )

    image_bytes = await file.read()
    if len(image_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    # Idempotency check: if upload_id already completed for an owned Clothing item, return it without re-uploading
    if upload_id:
        from app.models.media_asset import MediaAsset
        existing_asset = (
            db.query(MediaAsset)
            .filter(
                MediaAsset.user_id == current_user.id,
                MediaAsset.upload_id == upload_id,
                MediaAsset.status == "ready",
                MediaAsset.deleted_at.is_(None),
            )
            .first()
        )
        if existing_asset and existing_asset.entity_id:
            existing_clothing = (
                db.query(Clothing)
                .filter(Clothing.id == existing_asset.entity_id, Clothing.user_id == current_user.id)
                .first()
            )
            if existing_clothing:
                signed_delivery = ClothingImageService(db).get_signed_delivery(
                    existing_clothing.id, current_user.id
                )
                return ClothingUploadResponse(
                    item_id=existing_clothing.id,
                    status=existing_clothing.processing_status or "ready_for_review",
                    stage=existing_clothing.processing_stage or "analysis_completed",
                    original_image_url=f"/api/v1/media/{existing_asset.id}",
                    media_asset_id=existing_asset.id,
                    signed_image_url=signed_delivery["signed_url"] if signed_delivery else None,
                    signed_url_expires_at=signed_delivery["expires_at"] if signed_delivery else None,
                    status_url=f"/api/v1/clothing/{existing_clothing.id}/processing-status",
                    prediction=prediction_service.get_prediction(db, existing_clothing, current_user.id),
                )

    # 1. Validate & optimize (< 500 KB) BEFORE creating Clothing or touching B2
    from app.services.image_optimization_service import image_optimization_service
    try:
        image_optimization_service.validate_decoded_image(image_bytes)
    except ValueError as img_err:
        code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE if "exceeds maximum input limit" in str(img_err) else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(img_err))

    # 1b. Pre-flight non-wardrobe class rejection (prevents orphan DB/B2 objects for cosmetics/vouchers/home items)
    from app.ai.fashion_model import fashion_model_service
    from app.core.clothing_taxonomy import is_supported_wardrobe_class
    if fashion_model_service.is_loaded:
        try:
            pre_pred = fashion_model_service.predict(image_bytes)
            art_lbl = (pre_pred.get("article_type") or {}).get("prediction")
            sub_lbl = (pre_pred.get("sub_category") or {}).get("prediction")
            mst_lbl = (pre_pred.get("master_category") or {}).get("prediction")
            supported, rejection_reason = is_supported_wardrobe_class(art_lbl, sub_lbl, mst_lbl)
            if not supported:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=rejection_reason or "Unsupported non-wardrobe item.",
                )
        except HTTPException:
            raise
        except Exception:
            pass

    # 2. Create Clothing record in Neon PostgreSQL
    resolved_name = (name or "").strip()
    if not resolved_name:
        if file.filename:
            resolved_name = file.filename.rsplit(".", 1)[0].replace("-", " ").replace("_", " ").title()
        else:
            resolved_name = f"{color or 'New'} {category or 'Piece'}"

    clothing = Clothing(
        user_id=current_user.id,
        name=resolved_name,
        category=category or "Tops",
        color=color or "White",
        secondary_color=secondary_color,
        pattern=pattern or "Solid",
        material=material,
        fit=fit or "Regular",
        brand=brand.strip() if brand else None,
        size=size,
        season=season or "All-Season",
        occasion=occasion or "Unclassified",
        description=description.strip() if description else None,
    )
    db.add(clothing)
    db.flush()

    # 3. Optimize (< 500 KB) & upload ONCE to Backblaze B2 (never stores binary in Neon)
    image_service = ClothingImageService(db)
    try:
        media_asset = image_service.store_image(
            clothing_id=clothing.id,
            user_id=current_user.id,
            image_bytes=image_bytes,
            image_type="original",
            mime_type=file.content_type or "image/webp",
            upload_id=upload_id,
            commit=True,
        )
    except Exception:
        db.rollback()
        raise

    # 4. Run AI attribute prediction on the optimized image read from B2 in memory
    from app.services.clothing_processing_service import ClothingProcessingService
    processor = ClothingProcessingService(db)
    pred_res = processor.predict_original_garment(clothing_id=clothing.id, user_id=current_user.id)

    db.refresh(clothing)
    signed_delivery = image_service.media_service.try_sign_asset(media_asset)
    logger.info(
        f"Clothing {clothing.id} created, optimized image stored in B2 (media_id={media_asset.id}, "
        f"size={media_asset.file_size}B), classified with status={clothing.processing_status}."
    )

    return ClothingUploadResponse(
        item_id=clothing.id,
        status=clothing.processing_status or "predictions_ready",
        stage=clothing.processing_stage or "predictions_ready",
        original_image_url=f"/api/v1/media/{media_asset.id}",
        media_asset_id=media_asset.id,
        signed_image_url=signed_delivery["signed_url"] if signed_delivery else None,
        signed_url_expires_at=signed_delivery["expires_at"] if signed_delivery else None,
        status_url=f"/api/v1/clothing/{clothing.id}/processing-status",
        prediction=pred_res.get("prediction"),
    )


@router.post(
    "/batch-upload",
    response_model=BatchUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(RateLimit(requests=6, window=60, scope="clothing_batch_upload"))],
)
async def batch_upload_clothing_images(
    files: List[UploadFile] = File(...),
    category: Optional[str] = Form("Tops"),
    color: Optional[str] = Form("White"),
    season: Optional[str] = Form("All-Season"),
    occasion: Optional[str] = Form(None),
    upload_ids_json: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Accepts multiple garment photographs in a single request.
    Validates & optimizes each unique image strictly below 500 KB, uploads ONCE to Backblaze B2,
    initializes sequential queue state, and enqueues items for AI attribute extraction.
    """
    if not files or len(files) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files provided for batch upload.",
        )

    if len(files) > 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Batch size exceeds maximum limit of 20 images (received {len(files)}).",
        )

    parsed_upload_ids: List[Optional[str]] = []
    if upload_ids_json:
        try:
            import json
            raw_ids = json.loads(upload_ids_json)
            if isinstance(raw_ids, list):
                parsed_upload_ids = [str(u) if u else None for u in raw_ids]
        except Exception:
            parsed_upload_ids = []

    batch_id = uuid.uuid4()
    batch_svc = BatchUploadService(db)
    batch_svc.create_batch(current_user.id, len(files), batch_id=batch_id)
    image_service = ClothingImageService(db)
    from app.services.image_optimization_service import image_optimization_service

    first_valid_clothing_id = None
    valid_clothing_ids: List[UUID] = []
    seen_hashes_in_batch = set()

    for idx, file in enumerate(files):
        is_valid_format = bool(
            file.content_type
            and (
                file.content_type.startswith("image/")
                or (file.filename and file.filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".heic", ".avif")))
            )
        )

        image_bytes = await file.read()
        is_valid_size = 0 < len(image_bytes) <= MAX_IMAGE_BYTES

        img_hash = hashlib.sha256(image_bytes).hexdigest() if image_bytes else None
        is_duplicate = False
        if img_hash:
            if img_hash in seen_hashes_in_batch:
                is_duplicate = True
            else:
                seen_hashes_in_batch.add(img_hash)

        validation_err: Optional[str] = None
        is_readable = False
        if is_valid_format and is_valid_size and not is_duplicate:
            try:
                image_optimization_service.validate_decoded_image(image_bytes)
                is_readable = True
            except Exception as verr:
                is_readable = False
                validation_err = str(verr)

        raw_fn = file.filename or f"Item {idx + 1}"
        resolved_name = raw_fn.rsplit(".", 1)[0].replace("-", " ").replace("_", " ").title()

        clothing = Clothing(
            user_id=current_user.id,
            name=resolved_name,
            category=category or "Tops",
            color=color or "White",
            season=season or "All-Season",
            occasion=occasion or "Unclassified",
        )
        db.add(clothing)
        db.flush()

        mime_type = file.content_type or "image/webp"
        item_upload_id = parsed_upload_ids[idx] if idx < len(parsed_upload_ids) else None

        if is_readable:
            try:
                media_asset = image_service.store_image(
                    clothing_id=clothing.id,
                    user_id=current_user.id,
                    image_bytes=image_bytes,
                    image_type="original",
                    mime_type=mime_type,
                    upload_id=item_upload_id,
                    commit=False,
                )
                clothing.image_url = f"/api/v1/media/{media_asset.id}"

                analysis = db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
                if not analysis:
                    analysis = ClothingAnalysis(
                        clothing_id=clothing.id,
                        detected_category=clothing.category,
                        feature_vector={},
                    )
                    db.add(analysis)

                fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
                fv.update({
                    "batch_id": str(batch_id),
                    "sequence_order": idx,
                    "filename": raw_fn,
                    "image_hash": img_hash,
                    "media_asset_id": str(media_asset.id),
                    "processing_status": "queued",
                    "processing_stage": "queued",
                    "review_required": False,
                    "has_processed": False,
                })
                analysis.feature_vector = fv

                valid_clothing_ids.append(clothing.id)
                if first_valid_clothing_id is None:
                    first_valid_clothing_id = clothing.id
                continue
            except HTTPException as he:
                validation_err = str(he.detail)
                is_readable = False
            except Exception as err:
                validation_err = str(err)
                is_readable = False

        if is_duplicate:
            error_reason = "Duplicate image detected in upload batch"
        elif validation_err:
            error_reason = validation_err
        elif not is_readable and is_valid_size:
            error_reason = "Corrupt or unreadable image file"
        else:
            error_reason = "Image exceeds 10MB limit"

        analysis = db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
        if not analysis:
            analysis = ClothingAnalysis(
                clothing_id=clothing.id,
                detected_category=clothing.category,
                feature_vector={},
            )
            db.add(analysis)

        fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
        fv.update({
            "batch_id": str(batch_id),
            "sequence_order": idx,
            "filename": raw_fn,
            "image_hash": img_hash,
            "processing_status": "failed",
            "processing_stage": "failed",
            "error_message": error_reason,
            "review_required": False,
            "has_processed": False,
        })
        analysis.feature_vector = fv

    # Single transactional commit for all clothing records and BYTEA payloads in the batch
    db.commit()

    # Enqueue valid items in a single optimized pass reusing Redis connection and worker state
    if valid_clothing_ids:
        job_service = JobService(db)
        items_payload = [
            {
                "user_id": current_user.id,
                "clothing_id": cid,
                "batch_id": batch_id,
                "sequence_order": seq_idx,
            }
            for seq_idx, cid in enumerate(valid_clothing_ids)
        ]
        job_service.enqueue_garment_processing_batch(items_payload)
        logger.info(f"[BatchUpload] Batch {batch_id} created with {len(files)} items. Enqueued {len(valid_clothing_ids)} items for AI processing.")

    return BatchUploadResponse(
        batch_id=batch_id,
        status="queued",
        total_items=len(files),
        status_url=f"/api/v1/clothing/batches/{batch_id}",
    )


@router.get(
    "/batches/{batch_id}",
    response_model=BatchStatusResponse,
)
def get_batch_processing_status(
    batch_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Poll overall batch progress and individual item stages.
    Returns calculated progress, current item being processed, and individual item thumbnails.
    Includes auto-healing: resumes orphaned batches if no worker is actively running.
    """
    batch_svc = BatchUploadService(db)
    try:
        status_dict = batch_svc.get_batch_status(batch_id=batch_id, user_id=current_user.id)
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this batch.")

    if status_dict.get("status") == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found.")

    # Auto-healing guard: if batch has queued items but no active thread or worker, resume processing
    if status_dict.get("status") in ("queued", "processing") and status_dict.get("queued_items", 0) > 0:
        batch_id_prefix = str(batch_id)[:8]
        is_thread_alive = any(t.name.startswith(f"batch-seq-{batch_id_prefix}") and t.is_alive() for t in threading.enumerate())
        if not is_thread_alive:
            redis_client = get_rq_redis_client() if settings.REDIS_ENABLED else None
            has_workers = JobService._has_active_workers(redis_client, DEFAULT_QUEUE_NAME) if redis_client else False
            if not has_workers:
                queued_analyses = (
                    db.query(ClothingAnalysis)
                    .filter(
                        ClothingAnalysis.feature_vector["batch_id"].astext == str(batch_id),
                        ClothingAnalysis.feature_vector["processing_status"].astext == "queued",
                    )
                    .all()
                )
                if queued_analyses:
                    items_payload = [
                        {
                            "user_id": current_user.id,
                            "clothing_id": a.clothing_id,
                            "batch_id": batch_id,
                            "sequence_order": int((a.feature_vector or {}).get("sequence_order", 0)),
                        }
                        for a in queued_analyses
                    ]
                    job_svc = JobService(db)
                    job_svc.enqueue_garment_processing_batch(items_payload)
                    logger.info(f"[BatchAutoResume] Resumed {len(items_payload)} queued items for batch {batch_id}.")
                    # Refresh status after initiating processing
                    status_dict = batch_svc.get_batch_status(batch_id=batch_id, user_id=current_user.id)

    return BatchStatusResponse(**status_dict)


@router.post(
    "/batches/{batch_id}/retry-failed",
    response_model=BatchStatusResponse,
)
def retry_failed_batch_items(
    batch_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retry failed images in a batch without re-uploading.
    Idempotent: resets failed items to queued and re-enqueues the first retried item.
    """
    batch_svc = BatchUploadService(db)
    try:
        retry_res = batch_svc.retry_failed_items(batch_id=batch_id, user_id=current_user.id)
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this batch.")

    retried_items = retry_res.get("retried_items") or []
    retried_ids = retry_res.get("retried_clothing_ids") or []
    if retried_items or retried_ids:
        job_service = JobService(db)
        items_payload = [
            {
                "user_id": current_user.id,
                "clothing_id": item["clothing_id"],
                "batch_id": batch_id,
                "sequence_order": item["sequence_order"],
            }
            for item in retried_items
        ] if retried_items else [
            {
                "user_id": current_user.id,
                "clothing_id": cid,
                "batch_id": batch_id,
                "sequence_order": seq_idx,
            }
            for seq_idx, cid in enumerate(retried_ids)
        ]
        job_service.enqueue_garment_processing_batch(items_payload)
        logger.info(f"[BatchUpload] Retrying batch {batch_id}: enqueued {len(items_payload)} items.")

    return BatchStatusResponse(**retry_res["batch_status"])


@router.post(
    "/batches/{batch_id}/cancel",
    response_model=BatchStatusResponse,
)
def cancel_batch_upload(
    batch_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cancel remaining queued items in a batch.
    """
    batch_svc = BatchUploadService(db)
    try:
        status_res = batch_svc.cancel_batch(batch_id=batch_id, user_id=current_user.id)
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this batch.")

    return BatchStatusResponse(**status_res)


@router.get(
    "/pending-review",
    response_model=List[ClothingResponse],
)
def get_pending_review_clothing(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve all garments belonging to the authenticated user that require AI review,
    are actively being processed, or have failed analysis.
    """
    items = (
        db.query(Clothing)
        .options(joinedload(Clothing.analysis), joinedload(Clothing.media_asset))
        .filter(Clothing.user_id == current_user.id)
        .order_by(Clothing.created_at.desc())
        .all()
    )
    # Filter to items requiring review, in progress, or failed (not yet finalized)
    pending_items = [
        item for item in items
        if not item.is_finalized or item.review_required or item.processing_status in ("predictions_ready", "ready_for_review", "manual_review_required", "queued", "processing", "failed")
    ]

    # Auto-resume stalled queued items for this user if no active worker/thread is currently processing them
    stalled_queued = [
        it for it in pending_items
        if it.processing_status == "queued" and not (it.analysis and it.analysis.feature_vector and it.analysis.feature_vector.get("ai_predictions"))
    ]
    if stalled_queued:
        redis_client = get_rq_redis_client() if settings.REDIS_ENABLED else None
        has_workers = JobService._has_active_workers(redis_client, DEFAULT_QUEUE_NAME) if redis_client else False
        if not has_workers:
            any_batch_thread = any(t.name.startswith("batch-seq-") and t.is_alive() for t in threading.enumerate())
            if not any_batch_thread:
                items_payload = [
                    {
                        "user_id": current_user.id,
                        "clothing_id": it.id,
                        "batch_id": (it.analysis.feature_vector or {}).get("batch_id") if it.analysis else None,
                        "sequence_order": int((it.analysis.feature_vector or {}).get("sequence_order", 0)) if it.analysis else 0,
                    }
                    for it in stalled_queued
                ]
                job_svc = JobService(db)
                job_svc.enqueue_garment_processing_batch(items_payload)
                logger.info(f"[PendingReviewAutoResume] Dispatched processing for {len(items_payload)} stalled queued items.")

    return pending_items


@router.post(
    "/bulk-finalize",
    response_model=BulkFinalizeResponse,
)
def bulk_finalize_clothing(
    req: BulkFinalizeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Bulk accept and finalize multiple garments whose AI predictions have completed.
    Enforces strict user ownership verification per item.
    """
    if not req.item_ids:
        return BulkFinalizeResponse(finalized_count=0, message="No item IDs provided.")

    items_by_id = {
        c.id: c
        for c in (
            db.query(Clothing)
            .options(joinedload(Clothing.analysis))
            .filter(Clothing.id.in_(req.item_ids), Clothing.user_id == current_user.id)
            .all()
        )
    }

    count = 0
    for item_id in req.item_ids:
        clothing = items_by_id.get(item_id)
        if not clothing:
            continue
        try:
            prediction_service.finalize_clothing(db, clothing, current_user.id)
            count += 1
        except Exception as e:
            logger.warning(f"[BulkFinalize] Failed to finalize clothing {item_id}: {e}")

    return BulkFinalizeResponse(
        finalized_count=count,
        message=f"Successfully accepted {count} garment(s) into your wardrobe."
    )


@router.get(
    "/{item_id}/processing-status",
    response_model=ClothingProcessingStatusResponse,
)
def get_processing_status(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Poll processing status, stage, and quality review flag for an uploaded garment.
    Enforces strict user ownership authorization with automatic self-healing for stalled queue items.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    # Auto-heal: if single upload (or long-stalled batch item >120s) has been queued without worker claiming it
    if clothing.processing_status == "queued" and clothing.created_at:
        now = datetime.now(timezone.utc)
        created_time = clothing.created_at.replace(
            tzinfo=timezone.utc if clothing.created_at.tzinfo is None else clothing.created_at.tzinfo
        )
        fv_check = (clothing.analysis.feature_vector or {}) if clothing.analysis and isinstance(clothing.analysis.feature_vector, dict) else {}
        stale_threshold_sec = 120 if fv_check.get("batch_id") else 15
        if (now - created_time).total_seconds() > stale_threshold_sec:
            logger.info(
                f"[AutoHeal] Garment {item_id} has been queued for {round((now - created_time).total_seconds(), 1)}s. "
                "Triggering background processing fallback."
            )
            job_service = JobService(db)
            job_service.enqueue_garment_processing(user_id=current_user.id, clothing_id=clothing.id)
            db.refresh(clothing)

    is_proc = clothing.is_processed_available
    return ClothingProcessingStatusResponse(
        item_id=clothing.id,
        status=clothing.processing_status,
        stage=clothing.processing_stage,
        review_required=clothing.review_required,
        is_processed_available=is_proc,
        duration_seconds=clothing.processing_duration,
        error_message=clothing.processing_error or None,
        original_image_url=f"/api/v1/clothing/{clothing.id}/image/original",
        processed_image_url=f"/api/v1/clothing/{clothing.id}/image/processed" if is_proc else None,
    )


@router.post(
    "/{item_id}/remove-background",
    response_model=ClothingProcessingStatusResponse,
)
def remove_garment_background(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Execute garment segmentation and neutral white catalog image composition
    on the original image after attribute review.
    Decoupled from initial upload and prediction.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    from app.services.clothing_processing_service import ClothingProcessingService
    processor = ClothingProcessingService(db)
    res = processor.remove_garment_background(clothing_id=item_id, user_id=current_user.id)

    db.refresh(clothing)
    is_proc = clothing.is_processed_available
    return ClothingProcessingStatusResponse(
        item_id=clothing.id,
        status=clothing.processing_status or res.get("status", "ready_for_review"),
        stage=clothing.processing_stage or res.get("stage", "image_processing_completed"),
        review_required=clothing.review_required,
        is_processed_available=is_proc,
        duration_seconds=clothing.processing_duration or res.get("duration_seconds", 0.0),
        error_message=clothing.processing_error or res.get("error"),
        original_image_url=f"/api/v1/clothing/{clothing.id}/image/original",
        processed_image_url=f"/api/v1/clothing/{clothing.id}/image/processed" if is_proc else None,
    )


@router.post(
    "/{item_id}/retry-processing",
    response_model=ClothingProcessingStatusResponse,
)
def retry_processing(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Explicitly retry background processing for a garment that failed or was stalled.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    # Reset analysis state
    analysis = db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
    if analysis:
        fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
        fv["processing_status"] = "queued"
        fv["processing_stage"] = "queued"
        fv.pop("error_message", None)
        analysis.feature_vector = fv
        clothing.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(clothing)

    job_service = JobService(db)
    job_service.enqueue_garment_processing(user_id=current_user.id, clothing_id=clothing.id)
    logger.info(f"[RetryProcessing] Re-enqueued processing for clothing {item_id}")

    return ClothingProcessingStatusResponse(
        item_id=clothing.id,
        status="queued",
        stage="queued",
        review_required=False,
        is_processed_available=False,
        duration_seconds=0.0,
        original_image_url=f"/api/v1/clothing/{clothing.id}/image/original",
        processed_image_url=None,
    )


@router.get("/{item_id}/image/original")
def get_original_image(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Authorize requester and return a 307 Redirect to the signed Backblaze B2 URL
    when backed by `media_assets` (never proxies bytes through FastAPI).
    Falls back to legacy PostgreSQL BYTEA stream for older records.
    """
    image_service = ClothingImageService(db)
    user_id = current_user.id
    signed = image_service.get_signed_delivery(clothing_id=item_id, user_id=user_id, image_type="original")
    if signed:
        return RedirectResponse(
            url=signed["signed_url"],
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Cache-Control": "private, max-age=240"},
        )

    res = image_service.get_image(clothing_id=item_id, user_id=user_id, image_type="original")
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original image not found")

    image_bytes, mime_type = res
    return Response(
        content=image_bytes,
        media_type=mime_type,
        headers={
            "Cache-Control": "private, max-age=240",
        },
    )


@router.get("/{item_id}/image/processed")
def get_processed_image(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Serve processed catalog image binary or signed B2 redirect to the authenticated owner.
    """
    image_service = ClothingImageService(db)
    user_id = current_user.id
    signed = image_service.get_signed_delivery(clothing_id=item_id, user_id=user_id, image_type="processed")
    if signed:
        return RedirectResponse(
            url=signed["signed_url"],
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Cache-Control": "private, max-age=240"},
        )

    res = image_service.get_image(clothing_id=item_id, user_id=user_id, image_type="processed")
    if not res:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Processed catalog image not ready or does not exist",
        )

    image_bytes, mime_type = res
    return Response(
        content=image_bytes,
        media_type=mime_type,
        headers={
            "Cache-Control": "private, max-age=240",
        },
    )


@router.get("/{item_id}/image/thumbnail")
def get_thumbnail_image(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    For B2-backed garments, redirect directly to the single optimized signed B2 URL.
    Falls back to legacy PostgreSQL BYTEA thumbnails only for pre-B2 historical items.
    """
    image_service = ClothingImageService(db)
    user_id = current_user.id
    signed = image_service.get_signed_delivery(clothing_id=item_id, user_id=user_id, image_type="original")
    if signed:
        return RedirectResponse(
            url=signed["signed_url"],
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Cache-Control": "private, max-age=240"},
        )

    res = image_service.get_or_create_thumbnail(clothing_id=item_id, user_id=user_id)
    if not res:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thumbnail image not found",
        )

    image_bytes, mime_type = res
    etag = f'"{hashlib.md5(image_bytes).hexdigest()}"'

    return Response(
        content=image_bytes,
        media_type=mime_type,
        headers={
            "Cache-Control": "private, max-age=240",
            "ETag": etag,
        },
    )


@router.post(
    "/{item_id}/image/accept",
    response_model=ClothingImageActionResponse,
)
def accept_processed_image(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Accept AI-processed catalog image: sets it as the primary garment image,
    marks processing as completed, and removes the review flag.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    image_service = ClothingImageService(db)
    if not image_service.has_image(item_id, current_user.id, image_type="processed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Processed catalog image is not yet available to accept.",
        )

    # Set processed image as the item's primary image
    clothing.image_url = f"/api/v1/clothing/{item_id}/image/processed"

    # Update metadata in Neon
    analysis = db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
    if analysis:
        fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
        fv["processing_status"] = "completed"
        fv["processing_stage"] = "completed"
        fv["review_required"] = False
        analysis.feature_vector = fv

    db.commit()
    db.refresh(clothing)

    return ClothingImageActionResponse(
        status="completed",
        item_id=clothing.id,
        image_url=clothing.image_url,
        message="Catalog-style garment image accepted and set as primary.",
    )


@router.post(
    "/{item_id}/image/reject",
    response_model=ClothingImageActionResponse,
)
def reject_processed_image(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Reject AI-processed catalog image: keeps the original uploaded photograph
    as primary and removes the review flag.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    # Revert primary image to original
    clothing.image_url = f"/api/v1/clothing/{item_id}/image/original"

    # Update metadata
    analysis = db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
    if analysis:
        fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
        fv["processing_status"] = "rejected_original_kept"
        fv["processing_stage"] = "completed"
        fv["review_required"] = False
        analysis.feature_vector = fv

    db.commit()
    db.refresh(clothing)

    return ClothingImageActionResponse(
        status="rejected_original_kept",
        item_id=clothing.id,
        image_url=clothing.image_url,
        message="Original photograph retained as primary garment image.",
    )


@router.post(
    "/{item_id}/image/retry",
    response_model=ClothingImageActionResponse,
)
def retry_processed_image(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Re-enqueue garment segmentation and catalog preparation for this item.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    # Reset status
    analysis = db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
    if analysis:
        fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
        fv["processing_status"] = "queued"
        fv["processing_stage"] = "queued"
        fv["review_required"] = False
        analysis.feature_vector = fv

    db.commit()

    # Enqueue job
    job_service = JobService(db)
    job_service.enqueue_garment_processing(user_id=current_user.id, clothing_id=clothing.id)

    return ClothingImageActionResponse(
        status="queued",
        item_id=clothing.id,
        image_url=clothing.image_url or f"/api/v1/clothing/{item_id}/image/original",
        message="Garment image processing re-enqueued.",
    )


# ---------------------------------------------------------
# Phase 2: Garment Understanding, Predictions & Attributes
# ---------------------------------------------------------

@router.get(
    "/occasions",
    response_model=Dict[str, List[dict]],
)
def get_canonical_occasions():
    """
    Returns TailorBird's canonical occasion taxonomy grouped by category,
    shared as the single source of truth across classification and recommendations.
    """
    from app.core.taxonomy import list_grouped_occasions
    return list_grouped_occasions()


@router.get(
    "/attribute-options",
    response_model=Dict[str, List[str]],
)
def get_clothing_attribute_options():
    """
    Returns verified clean class options for all 9 model prediction heads:
    article_type, master_category, sub_category, base_colour, gender, season, usage, pattern, age_group.
    """
    from app.ai.fashion_model import fashion_model_service
    return fashion_model_service.get_attribute_options()


@router.get(
    "/{item_id}/predictions",
    response_model=ClothingPredictionResponse,
)
def get_clothing_predictions(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve original AI predictions, confidence scores, and alternatives for a garment.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    pred = prediction_service.get_prediction(db, clothing, current_user.id)
    if not pred:
        # Generate on-demand if image exists
        image_service = ClothingImageService(db)
        img_res = image_service.get_image(clothing.id, current_user.id, "processed")
        source = "processed"
        if not img_res:
            img_res = image_service.get_image(clothing.id, current_user.id, "original")
            source = "original"
        if img_res:
            try:
                from app.ai.fashion_model import fashion_model_service
                m_pred = fashion_model_service.predict(img_res[0])
                res = fashion_model_service.format_wardrobe_payload(m_pred, image_source=source)
            except Exception as me:
                logger.warning(f"Fashion model on-demand prediction fallback: {me}")
                res = garment_classifier.analyze_garment(img_res[0], image_source=source)
            pred = prediction_service.save_prediction(db, clothing, res, current_user.id)
        else:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No predictions available for this clothing item")
    return pred


@router.get(
    "/{item_id}/attributes",
    response_model=ClothingAttributesResponse,
)
def get_clothing_attributes(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve current verified and predicted attributes along with audit trail of user corrections.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    return prediction_service.get_attributes(db, clothing, current_user.id)


@router.patch(
    "/{item_id}/attributes",
    response_model=ClothingAttributesResponse,
)
def update_clothing_attributes(
    item_id: UUID,
    updates: ClothingAttributesUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    User corrects or edits clothing attributes.
    Preserves original AI prediction while logging user corrections and updating verified attributes.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    update_dict = updates.model_dump(exclude_unset=True)
    return prediction_service.update_attributes(db, clothing, current_user.id, update_dict)


@router.post(
    "/{item_id}/finalize",
    response_model=ClothingAttributesResponse,
)
def finalize_clothing_item(
    item_id: UUID,
    finalize_req: Optional[ClothingFinalizeRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Finalize garment after review. Marks item active and ready in user's wardrobe.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    v_attrs = None
    if finalize_req:
        if finalize_req.verified_attributes:
            v_attrs = dict(finalize_req.verified_attributes)
        else:
            extras = finalize_req.model_extra or {}
            if extras:
                v_attrs = dict(extras)
    return prediction_service.finalize_clothing(db, clothing, current_user.id, v_attrs)


@router.post(
    "/{item_id}/reanalyze",
    response_model=ClothingReanalyzeResponse,
)
def reanalyze_clothing_item(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Re-run AI garment understanding and attribute extraction using MultiTaskEfficientNetB0
    on the original (or processed) image, deriving grounded canonical occasion suitability.
    Falls back to the CV pipeline only when the EfficientNet checkpoint is unavailable.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    image_service = ClothingImageService(db)
    proc_res = image_service.get_image(clothing.id, current_user.id, "original")
    source = "original"
    if not proc_res:
        proc_res = image_service.get_image(clothing.id, current_user.id, "processed")
        source = "processed"

    if not proc_res:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No image available for reanalysis")

    from app.ai.fashion_model import fashion_model_service
    from app.services.clothing_processing_service import ClothingProcessingService

    prediction_res = None
    if fashion_model_service.is_loaded or fashion_model_service.load_model():
        try:
            model_pred = fashion_model_service.predict(proc_res[0])
            prediction_res = fashion_model_service.format_wardrobe_payload(model_pred, image_source=source)
        except Exception as model_err:
            logger.warning(f"[Reanalyze] EfficientNet inference failed for {item_id}: {model_err}")

    if prediction_res is None:
        prediction_res = garment_classifier.analyze_garment(proc_res[0], image_source=source)

    saved = prediction_service.save_prediction(
        db,
        clothing,
        prediction_res,
        current_user.id,
        force_refresh=True,
    )

    processor = ClothingProcessingService(db)
    # Always require explicit user approval after AI re-analysis before treating attributes as finalized.
    processor._update_metadata(
        clothing=clothing,
        status="ready_for_review",
        stage="analysis_completed",
        review_required=True,
        commit=True,
    )

    return ClothingReanalyzeResponse(
        status="ready_for_review",
        message="Garment reanalyzed. Please review and approve the updated attributes.",
        review_required=True,
        requires_approval=True,
        prediction=saved,
    )


@router.get(
    "/{item_id}/avatar-attributes",
    response_model=ClothingAvatarAttributesResponse,
)
def get_clothing_avatar_attributes(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Expose finalized attributes formatted specifically for 2D avatar sprite selection and configuration.
    Includes category, subcategory, dominant color, secondary colors, pattern,
    silhouette, garment-specific attributes, processed image reference, and sprite key.
    """
    clothing = db.query(Clothing).filter(Clothing.id == item_id).first()
    if not clothing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
    if clothing.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    return prediction_service.get_avatar_attributes(db, clothing, current_user.id)

