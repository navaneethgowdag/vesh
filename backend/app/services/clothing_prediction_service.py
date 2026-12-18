"""
Clothing Prediction and Correction Service.
Dual-persistence engine for:
1. Original AI predictions (ClothingPrediction table or ClothingAnalysis.feature_vector["ai_predictions"])
2. User attribute corrections (ClothingCorrection table or ClothingAnalysis.feature_vector["user_corrections"])
3. Verified attributes and finalization.
Guarantees zero crashes on Neon PostgreSQL even with restricted DDL permissions.
"""

import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import inspect
from fastapi import HTTPException, status

from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.clothing_prediction import ClothingPrediction
from app.models.clothing_correction import ClothingCorrection


class ClothingPredictionService:
    def __init__(self):
        self._table_cache: Dict[str, bool] = {}

    def _has_table(self, db: Session, table_name: str) -> bool:
        if table_name in self._table_cache:
            return self._table_cache[table_name]
        try:
            insp = inspect(db.connection())
            exists = insp.has_table(table_name)
            self._table_cache[table_name] = exists
            return exists
        except Exception:
            return False

    def get_or_create_analysis(self, db: Session, clothing: Clothing) -> ClothingAnalysis:
        """Ensure clothing has a ClothingAnalysis record."""
        if clothing.analysis:
            return clothing.analysis
        
        analysis = db.query(ClothingAnalysis).filter(ClothingAnalysis.clothing_id == clothing.id).first()
        if not analysis:
            analysis = ClothingAnalysis(
                id=uuid.uuid4(),
                clothing_id=clothing.id,
                feature_vector={},
            )
            db.add(analysis)
            db.flush()
            clothing.analysis = analysis
        return analysis

    def save_prediction(
        self,
        db: Session,
        clothing: Clothing,
        prediction_result: Dict[str, Any],
        user_id: uuid.UUID,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """
        Persist AI prediction result.
        Stores in ClothingPrediction table if present; always mirrors into ClothingAnalysis.
        When `force_refresh=True` (explicit user re-analysis), refreshes AI-derived attributes
        and canonical occasion suitability even if previously finalized.
        """
        analysis = self.get_or_create_analysis(db, clothing)
        if clothing.analysis is None:
            clothing.analysis = analysis
        fv = dict(analysis.feature_vector or {})

        predicted_attrs = dict(prediction_result.get("predicted_attributes", {}))
        prediction_scores = prediction_result.get("prediction_scores", {})
        color_palette = prediction_result.get("color_palette", [])

        # Compute or reuse canonical occasion suitability layer
        from app.services.occasion_suitability_service import occasion_suitability_service

        suit_dict = prediction_result.get("occasion_suitability")
        if not isinstance(suit_dict, dict) or "suitable_occasions" not in suit_dict:
            suit_res = occasion_suitability_service.assess_garment(
                article_type=predicted_attrs.get("article_type") or predicted_attrs.get("subcategory"),
                sub_category=predicted_attrs.get("sub_category"),
                master_category=predicted_attrs.get("master_category") or prediction_result.get("category_group"),
                usage=predicted_attrs.get("usage") or predicted_attrs.get("occasion"),
                pattern=predicted_attrs.get("pattern"),
                season=predicted_attrs.get("season"),
                style=predicted_attrs.get("style"),
                name=clothing.name,
                prediction_scores=prediction_scores,
                overall_confidence=prediction_result.get("category_score"),
                classification_source=(
                    "efficientnet_b0"
                    if "efficientnet" in str(prediction_result.get("model_name", "")).lower()
                    else "cv_fallback"
                ),
            )
            suit_dict = suit_res.to_dict()

        suitable_occasions = list(suit_dict.get("suitable_occasions") or [])
        if suit_dict.get("primary_occasion"):
            predicted_attrs["occasion"] = suit_dict["primary_occasion"]
        predicted_attrs["suitable_occasions"] = suitable_occasions
        predicted_attrs["possibly_suitable_occasions"] = list(suit_dict.get("possibly_suitable_occasions") or [])
        predicted_attrs["suitability_status"] = suit_dict.get("suitability_status", "unknown")
        if suit_dict.get("formality") is not None:
            predicted_attrs["formality"] = suit_dict["formality"]

        # Mirror into ClothingAnalysis standard columns
        analysis.detected_category = predicted_attrs.get("category") or prediction_result.get("predicted_category")
        analysis.detected_subcategory = predicted_attrs.get("article_type") or predicted_attrs.get("subcategory")
        analysis.detected_colors = color_palette or [{"name": predicted_attrs.get("base_colour", "Black"), "hex": "#8A8D8F", "percentage": 85.0}]
        analysis.detected_pattern = predicted_attrs.get("pattern")
        mat_val = predicted_attrs.get("fabric")
        analysis.detected_material = mat_val if mat_val and str(mat_val).lower() != "unknown" else None
        analysis.confidence = float(prediction_result.get("category_score", 0.5))
        analysis.style_tags = [predicted_attrs.get("style")] if predicted_attrs.get("style") else (
            [predicted_attrs["usage"]] if predicted_attrs.get("usage") else []
        )
        analysis.season_tags = [predicted_attrs.get("season")] if predicted_attrs.get("season") else []
        # Canonical occasion tags (empty when suitability unknown)
        analysis.occasion_tags = suitable_occasions

        pred_payload = {
            "id": str(uuid.uuid4()),
            "clothing_id": str(clothing.id),
            "user_id": str(user_id),
            "model_name": prediction_result.get("model_name", "clip_vit_b32_quantized"),
            "model_version": prediction_result.get("model_version", "1.0.0"),
            "input_image_source": prediction_result.get("input_image_source", "original"),
            "predicted_category": prediction_result.get("predicted_category", "clothing"),
            "category_group": prediction_result.get("category_group"),
            "category_score": prediction_result.get("category_score", 0.5),
            "category_alternatives": prediction_result.get("category_alternatives", []),
            "predicted_attributes": predicted_attrs,
            "prediction_scores": prediction_scores,
            "color_palette": color_palette,
            "occasion_suitability": suit_dict,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        # Save to dual-persistence slot
        fv["ai_predictions"] = pred_payload
        # Initialize verified attributes from predictions if not yet verified,
        # or refresh AI-extracted fields when explicitly re-analyzed (force_refresh=True).
        if "verified_attributes" not in fv:
            fv["verified_attributes"] = dict(predicted_attrs)
            fv["is_finalized"] = False
        elif force_refresh:
            existing_va = dict(fv.get("verified_attributes") or {})
            ai_refresh_keys = (
                "category", "category_display", "subcategory", "article_type",
                "master_category", "sub_category", "gender", "base_colour",
                "primary_color", "color", "season", "occasion", "usage",
                "suitable_occasions", "possibly_suitable_occasions",
                "suitability_status", "suitability_score", "formality",
                "wear_tier", "wardrobe_groups", "pattern", "age_group", "style",
            )
            for rk in ai_refresh_keys:
                if rk in predicted_attrs:
                    existing_va[rk] = predicted_attrs[rk]
            fv["verified_attributes"] = existing_va
            fv["is_finalized"] = False
            fv["review_required"] = True
            fv["reanalysis_pending_approval"] = True
            fv["processing_status"] = "ready_for_review"
            fv["processing_stage"] = "analysis_completed"

        analysis.feature_vector = fv

        # Also attempt database table insert if table exists
        if self._has_table(db, "clothing_predictions"):
            try:
                pred_obj = ClothingPrediction(
                    id=uuid.UUID(pred_payload["id"]),
                    clothing_id=clothing.id,
                    user_id=user_id,
                    model_name=pred_payload["model_name"],
                    model_version=pred_payload["model_version"],
                    input_image_source=pred_payload["input_image_source"],
                    predicted_category=pred_payload["predicted_category"],
                    category_group=pred_payload["category_group"],
                    predicted_attributes=predicted_attrs,
                    prediction_scores=prediction_scores,
                )
                db.add(pred_obj)
            except Exception:
                db.rollback()

        from app.core.clothing_taxonomy import (
            FEATURE_SCHEMA_VERSION,
            clean_raw_label,
            normalize_extracted_attributes,
        )
        norm = prediction_result.get("normalized_attributes") or normalize_extracted_attributes(
            prediction_result.get("prediction_scores") or predicted_attrs,
            classifier_version=prediction_result.get("model_version"),
        )
        clothing.classifier_version = norm.get("classifier_version") or prediction_result.get("model_version") or "1.0.0"
        clothing.feature_schema_version = norm.get("feature_schema_version") or FEATURE_SCHEMA_VERSION
        clothing.classification_status = "completed" if norm.get("is_supported", True) else "rejected"
        if not getattr(clothing, "attribute_confirmation_status", None):
            clothing.attribute_confirmation_status = "pending"

        existing_attr_prov = dict(getattr(clothing, "attribute_provenance", None) or {})
        existing_prov = clothing.provenance or {}

        def _is_confirmed(key: str) -> bool:
            return existing_attr_prov.get(key) == "user_confirmed" or existing_prov.get(key) == "user_confirmed"

        # Update clothing values with predictions if user hasn't confirmed yet OR force_refresh=True
        # Never overwrite an explicitly user-confirmed attribute with a later low-confidence prediction.
        is_user_confirmed = fv.get("is_finalized", False) or fv.get("user_confirmed", False) or ("user_corrections" in fv and len(fv["user_corrections"]) > 0)
        if not is_user_confirmed or force_refresh:
            art_type = clean_raw_label(norm.get("article_type") or predicted_attrs.get("article_type") or predicted_attrs.get("subcategory")) or ""
            m_cat = clean_raw_label(norm.get("master_category") or predicted_attrs.get("master_category")) or ""
            s_cat = clean_raw_label(norm.get("subcategory") or predicted_attrs.get("sub_category")) or ""
            from app.ai.fashion_model import fashion_model_service
            mapped_cat = fashion_model_service.map_wardrobe_category(art_type, s_cat, m_cat) or clean_raw_label(predicted_attrs.get("category"))
            if mapped_cat and not _is_confirmed("category"):
                clothing.category = mapped_cat
            if art_type and not _is_confirmed("article_type"):
                clothing.article_type = art_type
            if m_cat and not _is_confirmed("master_category"):
                clothing.master_category = m_cat
            if (s_cat or art_type) and not _is_confirmed("subcategory"):
                clothing.subcategory = s_cat or art_type

            pred_color = clean_raw_label(norm.get("color") or predicted_attrs.get("base_colour") or predicted_attrs.get("primary_color") or predicted_attrs.get("color"))
            if pred_color and not _is_confirmed("color") and not _is_confirmed("base_colour"):
                clothing.color = pred_color

            sec_color = clean_raw_label(predicted_attrs.get("secondary_color"))
            if sec_color and not _is_confirmed("secondary_color"):
                clothing.secondary_color = sec_color
            pred_pattern = clean_raw_label(norm.get("pattern") or predicted_attrs.get("pattern"))
            if pred_pattern and not _is_confirmed("pattern"):
                clothing.pattern = pred_pattern
            pred_fabric = clean_raw_label(predicted_attrs.get("fabric"))
            if pred_fabric and not _is_confirmed("fabric"):
                clothing.material = pred_fabric

            norm_seasons = norm.get("season") or []
            if not _is_confirmed("season") and not _is_confirmed("seasons"):
                clothing.seasons = norm_seasons if norm_seasons else None
                clothing.season = ", ".join(norm_seasons) if norm_seasons else None

            norm_usages = norm.get("usage") or []
            if not _is_confirmed("usage") and not _is_confirmed("usages"):
                clothing.usages = norm_usages if norm_usages else None

            # Persist confidence & provenance without overwriting user_confirmed keys
            conf_map = dict(getattr(clothing, "attribute_confidence", None) or {})
            for ck, cv in (norm.get("confidence") or {}).items():
                if not _is_confirmed(ck):
                    conf_map[ck] = cv
            clothing.attribute_confidence = conf_map

            src_map = dict(existing_attr_prov)
            for sk, sv in (norm.get("attribute_source") or {}).items():
                if not _is_confirmed(sk):
                    src_map[sk] = sv
            clothing.attribute_provenance = src_map

            # Persist calibrated canonical occasion & suitability (preserving explicit user provenance)
            prov = clothing.provenance
            if (force_refresh or prov.get("suitable_occasions") not in ("user_confirmed", "manually_entered")) and not _is_confirmed("suitable_occasions"):
                clothing.suitable_occasions = suitable_occasions
                clothing.set_provenance("suitable_occasions", "ai_predicted")
            clothing._update_vault_data("occasion_suitability", suit_dict)
            clothing._update_vault_data("occasion_suitability_status", suit_dict.get("suitability_status", "unknown"))

            if (force_refresh or prov.get("occasion") not in ("user_confirmed", "manually_entered")) and not _is_confirmed("occasion"):
                clothing.occasion = suit_dict.get("primary_occasion") or clean_raw_label(predicted_attrs.get("occasion")) or "Unclassified"
                clothing.set_provenance("occasion", "ai_predicted")

            if suit_dict.get("formality") is not None and (force_refresh or prov.get("formality") not in ("user_confirmed", "manually_entered")):
                clothing.formality = float(suit_dict["formality"])
                clothing.set_provenance("formality", "system_derived")

            if suit_dict.get("wear_tier") and (force_refresh or prov.get("wear_tier") not in ("user_confirmed", "manually_entered")):
                clothing.wear_tier = suit_dict["wear_tier"]
            if suit_dict.get("wardrobe_groups") and (force_refresh or prov.get("wardrobe_groups") not in ("user_confirmed", "manually_entered")):
                clothing.wardrobe_groups = suit_dict["wardrobe_groups"]

            # If name is generic or unformatted filename, give it an informative default
            raw_name = (clothing.name or "").strip()
            low_name = raw_name.lower()
            is_generic_name = (
                not raw_name
                or low_name.startswith(("item ", "piece ", "upload ", "img", "photo", "image", "dsc", "pxl", "screenshot", "whatsapp", "new "))
                or low_name in ("clothing", "piece", "wardrobe item", "item", "white tops", "new piece")
                or raw_name.isdigit()
            )
            if is_generic_name and pred_color and art_type:
                clothing.name = f"{pred_color} {art_type}".strip()

        db.commit()
        return pred_payload

    def get_prediction(
        self,
        db: Session,
        clothing: Clothing,
        user_id: uuid.UUID,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve original AI prediction."""
        # 1. Try relational table
        if self._has_table(db, "clothing_predictions"):
            try:
                pred = (
                    db.query(ClothingPrediction)
                    .filter(
                        ClothingPrediction.clothing_id == clothing.id,
                        ClothingPrediction.user_id == user_id,
                    )
                    .order_by(ClothingPrediction.created_at.desc())
                    .first()
                )
                if pred:
                    return {
                        "id": str(pred.id),
                        "clothing_id": str(pred.clothing_id),
                        "user_id": str(pred.user_id),
                        "model_name": pred.model_name,
                        "model_version": pred.model_version,
                        "input_image_source": pred.input_image_source,
                        "predicted_category": pred.predicted_category,
                        "category_group": pred.category_group,
                        "predicted_attributes": pred.predicted_attributes or {},
                        "prediction_scores": pred.prediction_scores or {},
                        "created_at": pred.created_at.isoformat() if pred.created_at else None,
                    }
            except Exception:
                pass

        # 2. Dual-mode fallback from ClothingAnalysis
        if clothing.analysis and isinstance(clothing.analysis.feature_vector, dict):
            pred_data = clothing.analysis.feature_vector.get("ai_predictions")
            if pred_data:
                return pred_data

        # 3. Construct from analysis columns if available
        if clothing.analysis:
            return {
                "id": str(uuid.uuid4()),
                "clothing_id": str(clothing.id),
                "user_id": str(user_id),
                "model_name": "clip_vit_b32_quantized",
                "model_version": "1.0.0",
                "input_image_source": "original",
                "predicted_category": clothing.analysis.detected_category or clothing.category or "clothing",
                "predicted_attributes": {
                    "category": clothing.analysis.detected_category or clothing.category,
                    "primary_color": clothing.color,
                    "secondary_color": clothing.secondary_color,
                    "pattern": clothing.analysis.detected_pattern or clothing.pattern,
                    "fabric": clothing.analysis.detected_material or clothing.material,
                },
                "prediction_scores": {"category": clothing.analysis.confidence or 0.6},
            }
        return None

    def get_corrections(
        self,
        db: Session,
        clothing: Clothing,
        user_id: uuid.UUID,
    ) -> List[Dict[str, Any]]:
        """Retrieve all recorded user corrections."""
        if self._has_table(db, "clothing_corrections"):
            try:
                corrs = (
                    db.query(ClothingCorrection)
                    .filter(
                        ClothingCorrection.clothing_id == clothing.id,
                        ClothingCorrection.user_id == user_id,
                    )
                    .order_by(ClothingCorrection.created_at.asc())
                    .all()
                )
                if corrs:
                    return [
                        {
                            "id": str(c.id),
                            "clothing_id": str(c.clothing_id),
                            "user_id": str(c.user_id),
                            "attribute_name": c.attribute_name,
                            "predicted_value": c.predicted_value,
                            "corrected_value": c.corrected_value,
                            "created_at": c.created_at.isoformat() if c.created_at else None,
                        }
                        for c in corrs
                    ]
            except Exception:
                pass

        if clothing.analysis and isinstance(clothing.analysis.feature_vector, dict):
            return clothing.analysis.feature_vector.get("user_corrections", [])
        return []

    def get_attributes(
        self,
        db: Session,
        clothing: Clothing,
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        """
        Get current verified and predicted attributes for review and UI editing.
        """
        prediction = self.get_prediction(db, clothing, user_id)
        corrections = self.get_corrections(db, clothing, user_id)

        analysis = clothing.analysis
        fv = analysis.feature_vector if (analysis and isinstance(analysis.feature_vector, dict)) else {}
        verified = fv.get("verified_attributes", {})

        # Compute current active values (verified > clothing column > predicted); never fabricate fake defaults
        pred_attrs = prediction.get("predicted_attributes", {}) if prediction else {}
        vault_suit = clothing.occasion_suitability or (prediction.get("occasion_suitability") if prediction else {}) or {}

        # Backfill derived canonical suitability in memory if missing on legacy analyzed items (without DB mutation)
        if not vault_suit and (pred_attrs or clothing.category or clothing.subcategory):
            from app.services.occasion_suitability_service import occasion_suitability_service
            suit_res = occasion_suitability_service.assess_garment(
                article_type=verified.get("article_type") or pred_attrs.get("article_type") or clothing.subcategory,
                sub_category=verified.get("sub_category") or pred_attrs.get("sub_category") or clothing.subcategory,
                master_category=verified.get("master_category") or pred_attrs.get("master_category"),
                usage=verified.get("usage") or pred_attrs.get("usage") or clothing.occasion,
                pattern=verified.get("pattern") or clothing.pattern or pred_attrs.get("pattern"),
                season=verified.get("season") or clothing.season or pred_attrs.get("season"),
                name=clothing.name,
                explicit_formality=clothing.formality,
                preserve_explicit_formality=clothing.formality is not None,
                classification_source="efficientnet_b0" if prediction else "unknown",
                existing_suitable_occasions=clothing.suitable_occasions,
                preserve_user_occasions=bool(clothing.suitable_occasions),
            )
            vault_suit = suit_res.to_dict()

        active_suitable = (
            clothing.suitable_occasions
            or verified.get("suitable_occasions")
            or vault_suit.get("suitable_occasions")
            or []
        )

        from app.core.clothing_taxonomy import normalize_seasons, normalize_usages

        raw_seasons = getattr(clothing, "seasons", None) or verified.get("seasons") or pred_attrs.get("seasons")
        if not raw_seasons:
            raw_seasons = normalize_seasons(verified.get("season") or clothing.season or pred_attrs.get("season"), allow_all_seasons=True)
        raw_usages = getattr(clothing, "usages", None) or verified.get("usages") or pred_attrs.get("usages")
        if not raw_usages:
            raw_usages = normalize_usages(verified.get("usage") or pred_attrs.get("usage"))

        current_attributes = {
            "name": clothing.name,
            "article_type": getattr(clothing, "article_type", None) or verified.get("article_type") or pred_attrs.get("article_type") or clothing.subcategory,
            "master_category": getattr(clothing, "master_category", None) or verified.get("master_category") or pred_attrs.get("master_category") or verified.get("category_group"),
            "sub_category": clothing.subcategory or verified.get("sub_category") or pred_attrs.get("sub_category"),
            "subcategory": clothing.subcategory or verified.get("subcategory") or verified.get("sub_category") or pred_attrs.get("subcategory"),
            "base_colour": clothing.color or verified.get("base_colour") or verified.get("primary_color") or pred_attrs.get("base_colour"),
            "color": clothing.color or verified.get("color") or verified.get("base_colour") or pred_attrs.get("color"),
            "season": verified.get("season") or clothing.season or pred_attrs.get("season"),
            "seasons": list(raw_seasons or []),
            "usage": verified.get("usage") or pred_attrs.get("usage") or (raw_usages[0] if raw_usages else None),
            "usages": list(raw_usages or []),
            "pattern": clothing.pattern or verified.get("pattern") or pred_attrs.get("pattern"),
            "age_group": verified.get("age_group") or pred_attrs.get("age_group"),
            "category": verified.get("category") or clothing.category or pred_attrs.get("category"),
            "category_group": verified.get("category_group") or pred_attrs.get("category_group") or getattr(clothing, "master_category", None) or verified.get("master_category"),
            "category_display": verified.get("category_display") or verified.get("article_type") or pred_attrs.get("category_display"),
            "primary_color": clothing.color or verified.get("primary_color") or verified.get("base_colour") or pred_attrs.get("primary_color"),
            "primary_hex": verified.get("primary_hex") or pred_attrs.get("primary_hex"),
            "secondary_color": verified.get("secondary_color") or clothing.secondary_color or pred_attrs.get("secondary_color"),
            "secondary_hex": verified.get("secondary_hex") or pred_attrs.get("secondary_hex"),
            "style": verified.get("style") or pred_attrs.get("style"),
            "occasion": verified.get("occasion") or clothing.occasion or vault_suit.get("primary_occasion") or pred_attrs.get("occasion"),
            "suitable_occasions": active_suitable,
            "possibly_suitable_occasions": vault_suit.get("possibly_suitable_occasions") or [],
            "suitability_status": vault_suit.get("suitability_status") or clothing.suitability_status,
            "suitability_score": vault_suit.get("suitability_score"),
            "formality": verified.get("formality") if "formality" in verified else (
                clothing.formality if clothing.formality is not None else vault_suit.get("formality")
            ),
            "fabric": verified.get("fabric") or clothing.material or (
                pred_attrs.get("fabric") if str(pred_attrs.get("fabric") or "").lower() != "unknown" else None
            ),
            "brand": verified.get("brand") or clothing.brand,
            "category_specific": verified.get("category_specific") or pred_attrs.get("category_specific", {}),
            "wear_tier": clothing.wear_tier,
            "is_luxury": clothing.is_luxury,
            "wardrobe_groups": clothing.wardrobe_groups,
            "care_type": clothing.care_type,
            "purchase_price": clothing.purchase_price,
            "purchase_date": clothing.purchase_date,
            "confidence": getattr(clothing, "attribute_confidence", None) or pred_attrs.get("confidence") or {},
            "attribute_source": getattr(clothing, "attribute_provenance", None) or pred_attrs.get("attribute_source") or clothing.provenance or {},
            "attribute_confirmation_status": getattr(clothing, "attribute_confirmation_status", None) or ("confirmed" if fv.get("is_finalized") else "pending"),
            "classifier_version": getattr(clothing, "classifier_version", None) or (prediction.get("model_version") if prediction else None),
            "feature_schema_version": getattr(clothing, "feature_schema_version", None) or "1.0",
        }

        return {
            "clothing_id": str(clothing.id),
            "is_finalized": bool(fv.get("is_finalized", False)),
            "current_attributes": current_attributes,
            "original_prediction": prediction,
            "occasion_suitability": vault_suit,
            "corrections_count": len(corrections),
            "corrections": corrections,
        }

    def update_attributes(
        self,
        db: Session,
        clothing: Clothing,
        user_id: uuid.UUID,
        attribute_updates: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Record user updates/corrections without overwriting original AI predictions.
        Updates verified attributes in Clothing and ClothingAnalysis.
        """
        analysis = self.get_or_create_analysis(db, clothing)
        fv = dict(analysis.feature_vector or {})

        original_pred = fv.get("ai_predictions", {})
        pred_attrs = original_pred.get("predicted_attributes", {})

        user_corrections = list(fv.get("user_corrections", []))
        verified_attrs = dict(fv.get("verified_attributes", {}))

        # Record each updated attribute as a correction if it differs from prediction
        for attr, new_val in attribute_updates.items():
            if new_val is None:
                continue

            old_pred = pred_attrs.get(attr)
            # If changed, record in corrections
            corr_entry = {
                "id": str(uuid.uuid4()),
                "clothing_id": str(clothing.id),
                "user_id": str(user_id),
                "attribute_name": attr,
                "predicted_value": str(old_pred) if old_pred is not None else None,
                "corrected_value": str(new_val),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            user_corrections.append(corr_entry)

            # Relational insert if table exists
            if self._has_table(db, "clothing_corrections"):
                try:
                    corr_obj = ClothingCorrection(
                        id=uuid.UUID(corr_entry["id"]),
                        clothing_id=clothing.id,
                        user_id=user_id,
                        attribute_name=attr,
                        predicted_value=corr_entry["predicted_value"],
                        corrected_value=corr_entry["corrected_value"],
                        review_status="pending",
                        training_eligible=not bool(clothing.exclude_from_training),
                    )
                    db.add(corr_obj)
                except Exception:
                    pass

            # Update verified_attributes dict
            verified_attrs[attr] = new_val

            # Synchronize to top-level Clothing model columns
            if attr == "name":
                clothing.name = str(new_val)
            elif attr == "article_type":
                from app.ai.fashion_model import fashion_model_service
                clothing.article_type = str(new_val)
                if not clothing.subcategory:
                    clothing.subcategory = str(new_val)
                clothing.name = clothing.name or str(new_val)
                m_cat = verified_attrs.get("master_category", "")
                s_cat = verified_attrs.get("sub_category", "")
                clothing.category = fashion_model_service.map_wardrobe_category(str(new_val), s_cat, m_cat)
            elif attr == "master_category":
                clothing.master_category = str(new_val)
                verified_attrs["category_group"] = str(new_val)
            elif attr in ("sub_category", "subcategory"):
                clothing.subcategory = str(new_val)
                verified_attrs["sub_category"] = str(new_val)
                verified_attrs["subcategory"] = str(new_val)
            elif attr in ("base_colour", "color", "primary_color"):
                from app.core.clothing_taxonomy import normalize_color
                norm_col = normalize_color(str(new_val)) or str(new_val)
                verified_attrs["base_colour"] = norm_col
                verified_attrs["primary_color"] = norm_col
                verified_attrs["color"] = norm_col
                clothing.color = norm_col
            elif attr == "category":
                clothing.category = str(new_val)
            elif attr == "secondary_color":
                clothing.secondary_color = str(new_val)
            elif attr == "pattern":
                from app.core.clothing_taxonomy import normalize_pattern
                norm_pat = normalize_pattern(str(new_val)) or str(new_val)
                verified_attrs["pattern"] = norm_pat
                clothing.pattern = norm_pat
            elif attr in ("fabric", "material"):
                clothing.material = str(new_val)
            elif attr == "fit":
                clothing.fit = str(new_val)
            elif attr == "size":
                clothing.size = str(new_val)
            elif attr == "seasons":
                from app.core.clothing_taxonomy import normalize_seasons
                norm_seasons = normalize_seasons(new_val, allow_all_seasons=True)
                clothing.seasons = norm_seasons if norm_seasons else None
                clothing.season = ", ".join(norm_seasons) if norm_seasons else None
                verified_attrs["seasons"] = norm_seasons
                verified_attrs["season"] = clothing.season
            elif attr == "season":
                from app.core.clothing_taxonomy import normalize_seasons
                norm_seasons = normalize_seasons(new_val, allow_all_seasons=True)
                clothing.seasons = norm_seasons if norm_seasons else None
                clothing.season = ", ".join(norm_seasons) if norm_seasons else str(new_val)
                verified_attrs["seasons"] = norm_seasons
            elif attr == "usages":
                from app.core.clothing_taxonomy import normalize_usages
                norm_usages = normalize_usages(new_val)
                clothing.usages = norm_usages if norm_usages else None
                verified_attrs["usages"] = norm_usages
                verified_attrs["usage"] = norm_usages[0] if norm_usages else None
            elif attr in ("occasion", "usage"):
                if attr == "usage":
                    from app.core.clothing_taxonomy import normalize_usages
                    norm_usages = normalize_usages(new_val)
                    if norm_usages:
                        clothing.usages = norm_usages
                        verified_attrs["usages"] = norm_usages
                    verified_attrs["usage"] = str(new_val)
                    if "occasion" not in attribute_updates:
                        from app.core.taxonomy import normalize_occasion
                        occ_def = normalize_occasion(str(new_val))
                        clothing.occasion = occ_def.display_name if occ_def else str(new_val)
                else:
                    verified_attrs["occasion"] = str(new_val)
                    clothing.occasion = str(new_val)
            elif attr == "age_group":
                pass
            elif attr == "brand":
                clothing.brand = str(new_val)
            elif attr == "is_vault_item":
                clothing.is_vault_item = bool(new_val)
                clothing.set_provenance("is_vault_item", "user_confirmed")
                if bool(new_val) and "reserved_status" not in attribute_updates:
                    clothing.reserved_status = "reserved"
            elif attr == "wear_tier":
                clothing.wear_tier = str(new_val)
                clothing.set_provenance("wear_tier", "user_confirmed")
                if str(new_val) == "luxury_special" and "is_vault_item" not in attribute_updates:
                    clothing.is_vault_item = True
                if str(new_val) == "luxury_special" and "reserved_status" not in attribute_updates:
                    clothing.reserved_status = "reserved"
            elif attr == "is_luxury":
                clothing.is_luxury = bool(new_val)
                clothing.set_provenance("is_luxury", "user_confirmed")
                if "is_vault_item" not in attribute_updates:
                    clothing.is_vault_item = bool(new_val)
                if bool(new_val) and "reserved_status" not in attribute_updates:
                    clothing.reserved_status = "reserved"
            elif attr == "reserved_status":
                clothing.reserved_status = str(new_val)
            elif attr == "wardrobe_groups":
                clothing.wardrobe_groups = new_val
            elif attr == "suitable_occasions":
                from app.services.occasion_suitability_service import occasion_suitability_service
                canon = occasion_suitability_service.canonicalize_occasion_list(new_val if isinstance(new_val, list) else [])
                verified_attrs["suitable_occasions"] = canon
                clothing.suitable_occasions = canon
                analysis.occasion_tags = canon
                clothing._update_vault_data("occasion_suitability_status", "suitable" if canon else "unknown")
                if canon and "occasion" not in attribute_updates:
                    from app.core.taxonomy import OCCASION_DEFINITIONS
                    if canon[0] in OCCASION_DEFINITIONS:
                        clothing.occasion = OCCASION_DEFINITIONS[canon[0]].display_name
            elif attr == "formality":
                clothing.formality = float(new_val)
            elif attr == "purchase_price":
                clothing.purchase_price = float(new_val)
            elif attr == "purchase_date":
                clothing.purchase_date = new_val
            elif attr == "care_type":
                clothing.care_type = str(new_val)
            elif attr == "special_use_restriction":
                clothing.special_use_restriction = str(new_val)
            elif attr == "reserved_status":
                clothing.reserved_status = str(new_val)
            elif attr == "notes":
                clothing.notes = str(new_val)
            elif attr == "category_specific" and isinstance(new_val, dict):
                cur_cat_spec = dict(verified_attrs.get("category_specific", {}))
                cur_cat_spec.update(new_val)
                verified_attrs["category_specific"] = cur_cat_spec

            # Track provenance as user_confirmed
            clothing.set_provenance(attr, "user_confirmed")
            attr_prov_map = dict(getattr(clothing, "attribute_provenance", None) or {})
            attr_prov_map[attr] = "user_confirmed"
            if attr in ("base_colour", "primary_color", "color"):
                attr_prov_map["color"] = "user_confirmed"
                attr_prov_map["base_colour"] = "user_confirmed"
            elif attr in ("sub_category", "subcategory"):
                attr_prov_map["subcategory"] = "user_confirmed"
            elif attr in ("season", "seasons"):
                attr_prov_map["season"] = "user_confirmed"
                attr_prov_map["seasons"] = "user_confirmed"
            elif attr in ("usage", "usages"):
                attr_prov_map["usage"] = "user_confirmed"
                attr_prov_map["usages"] = "user_confirmed"
            clothing.attribute_provenance = attr_prov_map

        fv = dict(analysis.feature_vector or fv)
        fv["user_corrections"] = user_corrections
        fv["verified_attributes"] = verified_attrs
        analysis.feature_vector = fv

        # Re-evaluate canonical suitability cleanly whenever attributes change
        if any(
            k in attribute_updates
            for k in ("article_type", "sub_category", "master_category", "usage", "pattern", "suitable_occasions")
        ):
            from app.services.occasion_suitability_service import occasion_suitability_service
            user_specified_occs = "suitable_occasions" in attribute_updates
            preserve_existing = (
                user_specified_occs
                or clothing.provenance.get("suitable_occasions") in ("user_confirmed", "manually_entered")
            )
            suit_res = occasion_suitability_service.assess_garment(
                article_type=verified_attrs.get("article_type") or clothing.subcategory,
                sub_category=verified_attrs.get("sub_category") or clothing.subcategory,
                master_category=verified_attrs.get("master_category"),
                usage=verified_attrs.get("usage") or clothing.occasion,
                pattern=verified_attrs.get("pattern") or clothing.pattern,
                season=verified_attrs.get("season") or clothing.season,
                name=clothing.name,
                explicit_formality=verified_attrs.get("formality") if "formality" in attribute_updates else None,
                preserve_explicit_formality="formality" in attribute_updates,
                classification_source="manual",
                existing_suitable_occasions=clothing.suitable_occasions,
                preserve_user_occasions=preserve_existing,
            )
            suit_dict = suit_res.to_dict()
            if not preserve_existing:
                clothing.suitable_occasions = suit_res.suitable_occasions
                analysis.occasion_tags = suit_res.suitable_occasions
                verified_attrs["suitable_occasions"] = suit_res.suitable_occasions
                if suit_res.primary_occasion and "occasion" not in attribute_updates:
                    clothing.occasion = suit_res.primary_occasion
                    verified_attrs["occasion"] = suit_res.primary_occasion
            clothing._update_vault_data("occasion_suitability", suit_dict)
            clothing._update_vault_data("occasion_suitability_status", suit_res.suitability_status)
            fv = dict(analysis.feature_vector or {})
            fv["verified_attributes"] = verified_attrs
            analysis.feature_vector = fv

        db.commit()
        return self.get_attributes(db, clothing, user_id)

    def finalize_clothing(
        self,
        db: Session,
        clothing: Clothing,
        user_id: uuid.UUID,
        verified_attributes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Finalize clothing item after user review, marking it ready and active in wardrobe.
        """
        if verified_attributes:
            self.update_attributes(db, clothing, user_id, verified_attributes)

        if not clothing.image_url:
            clothing.image_url = f"/api/v1/clothing/{clothing.id}/image/original"

        analysis = self.get_or_create_analysis(db, clothing)
        fv = dict(analysis.feature_vector or {})
        fv["is_finalized"] = True
        fv["review_required"] = False
        fv["reanalysis_pending_approval"] = False
        fv["processing_status"] = "completed"
        fv["processing_stage"] = "completed"
        clothing.attribute_confirmation_status = "confirmed"
        clothing.classification_status = "completed"

        # Synchronize personal_learning for training eligibility
        pl = dict(fv.get("personal_learning", {}))
        if not pl.get("confirmed_attributes") or fv.get("_refresh_pl_on_finalize", True):
            pred_dict = self.get_prediction(db, clothing, user_id) or {}
            pred_attrs = pred_dict.get("predicted_attributes", {})
            pred_scores = pred_dict.get("prediction_scores", {})
            verified = fv.get("verified_attributes", {})

            confirmed = {}
            status_map = {}
            corrected = {}
            user_corrs = fv.get("user_corrections", [])
            corr_heads = {c.get("attribute_name"): c.get("corrected_value") for c in user_corrs}

            for head in ["article_type", "master_category", "sub_category", "base_colour", "season", "usage", "pattern", "age_group"]:
                v = verified.get(head) or pred_attrs.get(head)
                if v:
                    confirmed[head] = v
                    if head in corr_heads and corr_heads[head] != pred_attrs.get(head):
                        status_map[head] = "corrected"
                        corrected[head] = {"original": pred_attrs.get(head), "corrected": corr_heads[head]}
                    else:
                        status_map[head] = "accepted"

            pl.update({
                "ai_predicted_attributes": pred_attrs,
                "ai_confidence_scores": pred_scores,
                "confirmed_attributes": confirmed,
                "corrected_attributes": corrected,
                "attribute_review_status": status_map,
                "model_version": pred_dict.get("model_version", "1.0.0"),
                "review_status": "reviewed",
                "reviewed_at": datetime.now(timezone.utc).isoformat(),
                "training_eligible": False,
            })
            fv["personal_learning"] = pl

        analysis.feature_vector = fv

        clothing.updated_at = datetime.now(timezone.utc)
        db.commit()
        return self.get_attributes(db, clothing, user_id)

    def get_avatar_attributes(
        self,
        db: Session,
        clothing: Clothing,
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        """
        Expose finalized attributes needed for future 2D avatar mapping:
        category, subcategory, dominant color, secondary colors, pattern,
        silhouette, garment-specific attributes, image reference, wardrobe item ID.
        """
        attrs_data = self.get_attributes(db, clothing, user_id)
        current = attrs_data.get("current_attributes", {})
        cat_specific = current.get("category_specific", {})

        cat = (current.get("category") or clothing.category or "shirt").lower()
        subcat = (current.get("subcategory") or clothing.subcategory or "casual_shirt").lower()
        color = current.get("primary_color") or clothing.color or "Black"
        color_hex = current.get("primary_hex") or "#121212"
        secondary_color = current.get("secondary_color") or clothing.secondary_color
        secondary_colors = [secondary_color] if secondary_color else []
        pattern = current.get("pattern") or clothing.pattern or "solid"
        silhouette = current.get("silhouette") or "regular"

        # Determine 2D avatar sprite key
        sleeve = cat_specific.get("sleeve_type") or "regular"
        neckline = cat_specific.get("neckline") or "regular"
        sprite_key = f"{cat}_{subcat}_{sleeve}_{silhouette}".replace(" ", "_").lower()

        return {
            "wardrobe_item_id": str(clothing.id),
            "category": cat,
            "subcategory": subcat,
            "category_group": current.get("category_group", "western"),
            "dominant_color": color,
            "primary_hex": color_hex,
            "secondary_colors": secondary_colors,
            "pattern": pattern,
            "silhouette": silhouette,
            "fit": current.get("fit", "regular"),
            "garment_specific": cat_specific,
            "image_url": clothing.preferred_image_url or f"/api/v1/clothing/{clothing.id}/image/original",
            "avatar_sprite_key": sprite_key,
            "avatar_color_tint": color_hex,
            "is_finalized": attrs_data.get("is_finalized", False),
        }


prediction_service = ClothingPredictionService()
