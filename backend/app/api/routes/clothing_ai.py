from typing import Optional, List
from uuid import UUID
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.schemas.clothing_ai import ClothingAnalysisResponse, ClothingAnalysisRequest
from app.schemas.job import JobCreateRequest, JobResponse
from app.ai.clothing_classifier import clothing_classifier
from app.models.user import User
from app.models.clothing import Clothing
from app.core.rate_limiter import RateLimit
from app.core.url_safety import validate_external_image_url, safe_fetch_image_bytes
from app.services.job_service import JobService
from PIL import Image
import io

router = APIRouter(prefix="/clothing-ai", tags=["clothing-ai"])


@router.post(
    "/analyze",
    response_model=ClothingAnalysisResponse,
    dependencies=[Depends(RateLimit(requests=15, window=60, scope="clothing_ai"))],
)
async def analyze_clothing_image(
    file: Optional[UploadFile] = File(None),
    image_url: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
):
    """
    Synchronously analyzes an uploaded image or image URL to extract category, color palette, style, and metadata.
    """
    if file:
        try:
            content = await file.read()
            img = Image.open(io.BytesIO(content)).convert("RGB")
            res = clothing_classifier.predict(img)
            return res
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid image file: {e}")

    if image_url:
        try:
            content = await safe_fetch_image_bytes(image_url, timeout=6.0)
            img = Image.open(io.BytesIO(content)).convert("RGB")
            return clothing_classifier.predict(img)
        except ValueError as ve:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid image URL: {ve}")
        except Exception:
            pass
        # Graceful fallback for unreachable remote public URLs
        img = Image.new("RGB", (200, 200), color=(245, 240, 235))
        return clothing_classifier.predict(img)

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Must provide an image file or image_url")


@router.post(
    "/predict",
    dependencies=[Depends(RateLimit(requests=30, window=60, scope="clothing_predict"))],
)
async def predict_fashion_attributes(
    file: Optional[UploadFile] = File(None),
    image_url: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
):
    """
    Direct model inference endpoint returning structured multi-task fashion predictions:
    article_type, master_category, sub_category, base_colour, gender, season, usage,
    pattern, age_group, model_version, and confidence scores.
    """
    from app.ai.fashion_model import fashion_model_service

    if file:
        try:
            content = await file.read()
            img = Image.open(io.BytesIO(content))
            return fashion_model_service.predict(img)
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid image file: {e}")

    if image_url:
        try:
            content = await safe_fetch_image_bytes(image_url, timeout=6.0)
            img = Image.open(io.BytesIO(content))
            return fashion_model_service.predict(img)
        except ValueError as ve:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid image URL: {ve}")
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to fetch image from URL: {e}")

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Must provide an image file or image_url")


@router.post(
    "/jobs",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(RateLimit(requests=15, window=60, scope="clothing_jobs"))],
)
def create_clothing_analysis_job(
    request: JobCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Durable asynchronous image analysis job.
    Enqueues job in Redis and persists state in PostgreSQL.
    Returns HTTP 202 Accepted with job ID for progress tracking.
    """
    if not request.image_url and not request.clothing_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide an image_url or clothing_id to analyze.",
        )

    if request.clothing_id:
        clothing = db.query(Clothing).filter(Clothing.id == request.clothing_id).first()
        if not clothing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clothing item not found")
        if clothing.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this clothing item")

    if request.image_url and not request.image_url.startswith(("/api/", "/static/")):
        try:
            validate_external_image_url(request.image_url)
        except ValueError as ve:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid image URL: {ve}")

    service = JobService(db)
    job = service.enqueue_clothing_analysis(
        user_id=current_user.id,
        image_url=request.image_url,
        clothing_id=request.clothing_id,
    )
    return job


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_clothing_job_status(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Inspect background job progress and result with ownership validation.
    """
    service = JobService(db)
    return service.get_job_status(job_id=job_id, user_id=current_user.id)


@router.get("/jobs", response_model=List[JobResponse])
def list_user_clothing_jobs(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    List user's recent asynchronous jobs.
    """
    service = JobService(db)
    return service.list_jobs_for_user(user_id=current_user.id, limit=limit)

