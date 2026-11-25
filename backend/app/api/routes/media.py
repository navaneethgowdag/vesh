import os
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, status, Depends
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, get_current_user_optional
from app.models.media_asset import MediaAsset
from app.models.user import User
from app.schemas.media import (
    MediaUploadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
    CompleteUploadRequest,
    SignedMediaDeliveryResponse,
    BatchSignedUrlsRequest,
    BatchSignedUrlsResponse,
    MediaAssetStatusResponse,
)
from app.services.image_service import UPLOAD_DIR
from app.services.media_service import MediaService

router = APIRouter(prefix="/media", tags=["media"])


@router.post("/upload", response_model=MediaUploadResponse)
async def upload_image(
    file: UploadFile = File(...),
    asset_type: str = Form("media"),
    upload_id: Optional[str] = Form(None),
    entity_id: Optional[UUID] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Validate, optimize strictly below 500 KB (<= 511,999 bytes), and upload ONCE
    to private Backblaze B2 storage. Idempotent when `upload_id` is supplied.
    Returns a stable `/api/v1/media/{media_id}` path plus a short-lived signed GET URL.
    """
    if not file.content_type or not (
        file.content_type.startswith("image/")
        or (file.filename and file.filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")))
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only valid image files (JPEG, PNG, WebP, GIF) are accepted.",
        )

    content = await file.read()
    media_svc = MediaService(db)
    asset, opt = media_svc.upload_optimized_image(
        user_id=current_user.id,
        raw_bytes=content,
        asset_type=asset_type or "media",
        upload_id=upload_id,
        entity_id=entity_id,
    )
    signed = media_svc.storage.generate_signed_get_url(asset.object_key)
    stable_ref = f"/api/v1/media/{asset.id}"

    return MediaUploadResponse(
        media_id=asset.id,
        image_url=stable_ref,
        thumbnail_url=stable_ref,
        signed_url=signed["signed_url"],
        expires_in=signed["expires_in"],
        expires_at=signed["expires_at"],
        mime_type=asset.mime_type,
        file_size=asset.file_size,
        original_size=asset.original_size,
        compression_ratio=asset.compression_ratio,
        width=asset.width,
        height=asset.height,
        was_compressed=bool(opt.was_compressed) if opt else bool(asset.compression_ratio),
        asset_type=asset.asset_type,
    )


@router.post("/upload-url", response_model=PresignedUploadResponse)
def authorize_presigned_upload(
    payload: PresignedUploadRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Issue a short-lived Backblaze B2 presigned PUT URL ONLY after validating
    client-optimized file size (<= 511,999 bytes) and upload idempotency.
    """
    media_svc = MediaService(db)
    res = media_svc.initiate_presigned_upload(
        user_id=current_user.id,
        asset_type=payload.asset_type,
        mime_type=payload.mime_type,
        file_size=payload.file_size,
        upload_id=payload.upload_id,
        width=payload.width,
        height=payload.height,
        checksum=payload.checksum,
        entity_id=payload.entity_id,
    )
    return PresignedUploadResponse(**res)


@router.post("/{media_id}/complete", response_model=SignedMediaDeliveryResponse)
def complete_presigned_upload(
    media_id: UUID,
    payload: Optional[CompleteUploadRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Idempotent completion endpoint verifying the uploaded object in Backblaze B2
    satisfies size constraints before marking the media asset ready.
    """
    media_svc = MediaService(db)
    res = media_svc.complete_presigned_upload(
        media_id=media_id,
        user_id=current_user.id,
        entity_id=payload.entity_id if payload else None,
    )
    return SignedMediaDeliveryResponse(**res)


@router.get("/{media_id}/signed-url", response_model=SignedMediaDeliveryResponse)
def get_signed_media_url(
    media_id: UUID,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Authenticate requester, authorize ownership or social visibility rules,
    and return a short-lived signed Backblaze B2 GET URL (never stored in Neon).
    """
    media_svc = MediaService(db)
    viewer_id = current_user.id if current_user else None
    res = media_svc.authorize_and_sign_get(media_id=media_id, viewer_id=viewer_id)
    return SignedMediaDeliveryResponse(**res)


@router.post("/signed-urls", response_model=BatchSignedUrlsResponse)
def get_batch_signed_media_urls(
    payload: BatchSignedUrlsRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """Batch-renew signed B2 GET URLs for multiple authorized media IDs."""
    media_svc = MediaService(db)
    viewer_id = current_user.id if current_user else None
    signed_map = media_svc.sign_many(media_ids=payload.media_ids, viewer_id=viewer_id)
    return BatchSignedUrlsResponse(
        urls={k: SignedMediaDeliveryResponse(**v) for k, v in signed_map.items()}
    )


@router.get("/{media_id}/status", response_model=MediaAssetStatusResponse)
def get_media_asset_status(
    media_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Inspect status and optimization metadata for an owned media asset."""
    asset = (
        db.query(MediaAsset)
        .filter(MediaAsset.id == media_id, MediaAsset.deleted_at.is_(None))
        .first()
    )
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
    if asset.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this media asset.")
    return MediaAssetStatusResponse(
        media_id=asset.id,
        asset_type=asset.asset_type,
        status=asset.status,
        mime_type=asset.mime_type,
        file_size=asset.file_size,
        original_size=asset.original_size,
        width=asset.width,
        height=asset.height,
        checksum=asset.checksum,
        compression_ratio=asset.compression_ratio,
        optimization_metadata=asset.optimization_metadata,
        created_at=asset.created_at,
        updated_at=asset.updated_at,
    )


@router.delete("/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media_asset(
    media_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Authorize ownership and delete object from Backblaze B2 and Neon metadata."""
    media_svc = MediaService(db)
    media_svc.delete_media_asset(media_id=media_id, user_id=current_user.id)
    return None


@router.get("/uploads/{filename}")
@router.get("/{identifier}")
async def get_media_or_redirect(
    identifier: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    If `identifier` is a MediaAsset UUID, authorize access and 307-redirect
    to the short-lived signed Backblaze B2 URL (never proxies bytes through FastAPI).
    Otherwise falls back cleanly to legacy local `/static/uploads` files if present.
    """
    try:
        media_uuid = UUID(identifier)
    except ValueError:
        media_uuid = None

    if media_uuid is not None:
        media_svc = MediaService(db)
        viewer_id = current_user.id if current_user else None
        res = media_svc.authorize_and_sign_get(media_id=media_uuid, viewer_id=viewer_id)
        return RedirectResponse(
            url=res["signed_url"],
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Cache-Control": "private, max-age=240"},
        )

    clean_filename = os.path.basename(identifier)
    file_path = os.path.join(UPLOAD_DIR, clean_filename)

    if not os.path.exists(file_path) or not os.path.isfile(file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")

    content_type = "image/webp"
    if clean_filename.endswith(".png"):
        content_type = "image/png"
    elif clean_filename.endswith((".jpg", ".jpeg")):
        content_type = "image/jpeg"

    return FileResponse(
        file_path,
        media_type=content_type,
        headers={
            "Cache-Control": "public, max-age=86400",
            "Access-Control-Allow-Origin": "*",
        },
    )
