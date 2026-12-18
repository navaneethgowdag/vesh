import io
import time
import logging
from app.services.storage_service import StorageError
from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime, timezone
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.services.clothing_image_service import ClothingImageService
from app.services.garment_classifier_service import garment_classifier
from app.services.clothing_prediction_service import prediction_service

logger = logging.getLogger(__name__)


class ClothingProcessingService:
    """
    End-to-end pipeline coordinator for garment attribute analysis on original images.
    Executes:
    1. Worker Claim & State Initialization
    2. Original Image Retrieval from Backblaze B2 (or legacy BYTEA fallback)
    3. EXIF Orientation Correction & Input Validation
    4. Multi-Task EfficientNet-B0 Garment Understanding & Attribute Extraction (with CV fallback)
    5. Ready-for-Review Transition & Persisted Metrics
    """

    def __init__(self, db: Session):
        self.db = db
        self.image_service = ClothingImageService(db)

    def _update_metadata(
        self,
        clothing: Clothing,
        status: str,
        stage: str,
        review_required: bool = False,
        error_message: Optional[str] = None,
        duration: Optional[float] = None,
        claimed_at: Optional[str] = None,
        commit: bool = True,
    ) -> None:
        """Persist state transitions and metadata into database."""
        analysis = self.db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
        if not analysis:
            analysis = ClothingAnalysis(
                clothing_id=clothing.id,
                detected_category=clothing.category,
                feature_vector={},
            )
            self.db.add(analysis)

        fv = dict(analysis.feature_vector) if isinstance(analysis.feature_vector, dict) else {}
        # Never overwrite accepted user-confirmed attributes during retries or pipeline runs
        if fv.get("is_finalized"):
            status = "accepted"
            stage = "completed"
            review_required = False

        fv["processing_status"] = status
        fv["processing_stage"] = stage
        fv["review_required"] = review_required
        if claimed_at:
            fv["processing_claimed_at"] = claimed_at
        if error_message:
            fv["error_message"] = error_message
        if duration is not None:
            fv["processing_duration"] = duration

        analysis.feature_vector = fv
        clothing.updated_at = datetime.now(timezone.utc)
        if commit:
            self.db.commit()
        else:
            self.db.flush()

    def predict_original_garment(
        self,
        clothing_id: UUID,
        user_id: UUID,
        job_id: Optional[str] = None,
        upload_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute AI garment attribute prediction on the ORIGINAL uploaded photograph:
        1. Read the authorized upload handoff or fetch the image from storage.
        2. Correct mobile EXIF orientation and validate dimensions.
        3. Pass ORIGINAL image directly to MultiTaskEfficientNetB0.
        4. Extract 9 classification heads (articleType, masterCategory, subCategory,
           gender, baseColour, season, usage, pattern, ageGroup).
        5. Persist predictions in Neon database (ClothingPrediction and ClothingAnalysis).
        6. Transition state to 'ready_for_review' (review_required=True).
        Returns predicted attributes, scores, and alternatives for immediate user review.
        """
        t0 = time.time()
        start_iso = datetime.now(timezone.utc).isoformat()
        clothing = self.db.query(Clothing).filter(Clothing.id == clothing_id).first()
        if not clothing:
            raise ValueError("Clothing item not found")
        if clothing.user_id != user_id:
            raise PermissionError("Access denied to this clothing item")

        # Determine upload type if not provided
        if not upload_type:
            analysis_rec = self.db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing_id).first()
            if analysis_rec and isinstance(analysis_rec.feature_vector, dict) and analysis_rec.feature_vector.get("batch_id"):
                upload_type = "batch"
            else:
                upload_type = "single"

        # 1. Fetch original image binary from Neon
        try:
            orig_res = self.image_service.get_image(clothing_id, user_id, image_type="original")
        except StorageError as exc:
            self._update_metadata(clothing, status="failed", stage="failed", error_message=str(exc), commit=True)
            return {"status": "failed", "error": str(exc)}
        if not orig_res:
            self._update_metadata(
                clothing,
                status="failed",
                stage="failed",
                error_message="Original image not found in storage.",
                commit=True,
            )
            logger.error(
                f"[AIClothingAnalysis] clothing_id={clothing_id} job_id={job_id or 'none'} "
                f"upload_type={upload_type} inference_status=failed error='Original image not found'"
            )
            return {"status": "failed", "error": "Original image not found"}

        image_bytes, mime_type = orig_res

        try:
            self._update_metadata(clothing, status="processing", stage="analyzing_clothing", commit=True)

            raw_img = Image.open(io.BytesIO(image_bytes))
            pil_img = ImageOps.exif_transpose(raw_img).convert("RGB")

            orig_w, orig_h = pil_img.size
            if orig_w < 32 or orig_h < 32:
                raise ValueError(f"Image dimensions too small: {orig_w}x{orig_h}. Minimum required is 32x32.")

            from app.ai.fashion_model import fashion_model_service

            # Predict on the ORIGINAL image using the trained Multi-task EfficientNet-B0 model
            model_pred = fashion_model_service.predict(pil_img)
            prediction_res = fashion_model_service.format_wardrobe_payload(
                prediction_res=model_pred,
                image_source="original",
            )

            # Persist predictions in database
            saved_pred = prediction_service.save_prediction(
                db=self.db,
                clothing=clothing,
                prediction_result=prediction_res,
                user_id=user_id,
            )

            dur = round(time.time() - t0, 3)
            end_iso = datetime.now(timezone.utc).isoformat()

            # Mark analysis completed and ready for review
            self._update_metadata(
                clothing=clothing,
                status="ready_for_review",
                stage="analysis_completed",
                review_required=True,
                duration=dur,
                commit=True,
            )

            logger.info(
                f"[AIClothingAnalysis] clothing_id={clothing_id} job_id={job_id or 'none'} "
                f"upload_type={upload_type} checkpoint_id={fashion_model_service.model_version} "
                f"start_time={start_iso} end_time={end_iso} duration_seconds={dur} "
                f"inference_status=success persistence_status=persisted "
                f"article_type='{model_pred.get('article_type', {}).get('prediction')}' "
                f"color='{model_pred.get('base_colour', {}).get('prediction')}' "
                f"overall_confidence={model_pred.get('overall_confidence', 0.0)}"
            )

            return {
                "status": "ready_for_review",
                "stage": "analysis_completed",
                "review_required": True,
                "duration_seconds": dur,
                "prediction": saved_pred,
            }

        except ValueError as ve:
            # Clear validation error (e.g. image too small / corrupt)
            logger.warning(f"[Pipeline] Image validation failure for clothing {clothing_id}: {ve}")
            dur = round(time.time() - t0, 3)
            self._update_metadata(
                clothing=clothing,
                status="failed",
                stage="failed",
                review_required=False,
                error_message=str(ve),
                duration=dur,
                commit=True,
            )
            logger.error(
                f"[AIClothingAnalysis] clothing_id={clothing_id} job_id={job_id or 'none'} "
                f"upload_type={upload_type} duration_seconds={dur} inference_status=failed error='{ve}'"
            )
            return {
                "status": "failed",
                "stage": "failed",
                "review_required": False,
                "error": str(ve),
                "duration_seconds": dur,
            }

        except Exception as e:
            logger.warning(f"[Pipeline] Automatic classification unavailable for clothing {clothing_id}: {e}")
            dur = round(time.time() - t0, 3)
            # Mark manual_review_required so user is aware AI classification was unavailable
            self._update_metadata(
                clothing=clothing,
                status="manual_review_required",
                stage="manual_review_required",
                review_required=True,
                error_message=f"Automatic classification unavailable ({e}). Manual attribute review required.",
                duration=dur,
                commit=True,
            )
            logger.error(
                f"[AIClothingAnalysis] clothing_id={clothing_id} job_id={job_id or 'none'} "
                f"upload_type={upload_type} duration_seconds={dur} inference_status=failed error='{e}'"
            )
            return {
                "status": "manual_review_required",
                "stage": "manual_review_required",
                "review_required": True,
                "error": str(e),
                "duration_seconds": dur,
            }

    def process_clothing_item(
        self,
        clothing_id: UUID,
        user_id: UUID,
        job_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Garment pipeline coordinator for batch upload and queue workers:
        Runs AI attribute extraction using EfficientNet-B0 on ORIGINAL image.
        """
        t0 = time.time()
        clothing = self.db.query(Clothing).filter(Clothing.id == clothing_id).first()
        if not clothing:
            raise ValueError("Clothing item not found")
        if clothing.user_id != user_id:
            raise PermissionError("Access denied to this clothing item")

        now_iso = datetime.now(timezone.utc).isoformat()
        self._update_metadata(
            clothing,
            status="processing",
            stage="claimed_by_worker",
            claimed_at=now_iso,
            commit=True,
        )

        # AI Prediction directly on the ORIGINAL uploaded photo
        pred_res = self.predict_original_garment(
            clothing_id=clothing_id,
            user_id=user_id,
            job_id=job_id,
            upload_type="batch",
        )

        # Set image_url to original image
        clothing.image_url = f"/api/v1/clothing/{clothing.id}/image/original"

        total_dur = round(time.time() - t0, 2)
        pred_status = pred_res.get("status", "failed")
        if pred_status == "ready_for_review":
            final_status = "ready_for_review"
            final_stage = "analysis_completed"
            review_required = True
        elif pred_status == "manual_review_required":
            final_status = "manual_review_required"
            final_stage = "manual_review_required"
            review_required = True
        else:
            final_status = "failed"
            final_stage = "failed"
            review_required = False

        self._update_metadata(
            clothing=clothing,
            status=final_status,
            stage=final_stage,
            review_required=review_required,
            duration=total_dur,
            error_message=pred_res.get("error") if final_status in ("failed", "manual_review_required") else None,
            commit=True,
        )

        result: Dict[str, Any] = {
            "status": final_status,
            "stage": final_stage,
            "duration_seconds": total_dur,
            "review_required": review_required,
            "prediction": pred_res,
        }
        if pred_res.get("error"):
            result["error"] = pred_res["error"]
        return result
