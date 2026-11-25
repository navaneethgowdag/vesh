from datetime import datetime
from typing import Optional, Dict, List, Any
from uuid import UUID
from pydantic import BaseModel, Field


class MediaUploadResponse(BaseModel):
    media_id: UUID
    image_url: str
    thumbnail_url: str
    signed_url: str
    expires_in: int
    expires_at: datetime
    mime_type: str
    file_size: int
    original_size: Optional[int] = None
    compression_ratio: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    was_compressed: bool = False
    asset_type: str = "media"


class PresignedUploadRequest(BaseModel):
    asset_type: str = Field(default="media", description="wardrobe | profile | post | moment | media")
    mime_type: str = Field(..., description="image/webp | image/jpeg | image/png | image/gif")
    file_size: int = Field(..., gt=0, description="Final optimized byte count (must be <= 511999)")
    upload_id: str = Field(..., min_length=8, max_length=128)
    width: Optional[int] = None
    height: Optional[int] = None
    checksum: Optional[str] = None
    entity_id: Optional[UUID] = None


class PresignedUploadResponse(BaseModel):
    media_id: str
    upload_id: str
    status: str
    already_uploaded: bool = False
    object_key: str
    upload_url: Optional[str] = None
    required_headers: Dict[str, str] = Field(default_factory=dict)
    signed_url: Optional[str] = None
    expires_in: Optional[int] = None
    expires_at: Optional[datetime] = None


class CompleteUploadRequest(BaseModel):
    entity_id: Optional[UUID] = None


class SignedMediaDeliveryResponse(BaseModel):
    media_id: str
    asset_type: str
    mime_type: str
    file_size: int
    width: Optional[int] = None
    height: Optional[int] = None
    status: str
    signed_url: str
    expires_in: int
    expires_at: datetime


class BatchSignedUrlsRequest(BaseModel):
    media_ids: List[UUID] = Field(..., min_length=1, max_length=100)


class BatchSignedUrlsResponse(BaseModel):
    urls: Dict[str, SignedMediaDeliveryResponse] = Field(default_factory=dict)


class MediaAssetStatusResponse(BaseModel):
    media_id: UUID
    asset_type: str
    status: str
    mime_type: str
    file_size: int
    original_size: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    checksum: Optional[str] = None
    compression_ratio: Optional[float] = None
    optimization_metadata: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
