"""
Specialized Fashion AI Multi-Task Classification Model.
Architecture: EfficientNet-B0 Backbone with 9 Multi-Task Classification Heads:
1. articleType (142 classes)
2. masterCategory (7 classes)
3. subCategory (45 classes)
4. gender (5 classes)
5. baseColour (47 classes)
6. season (5 classes)
7. usage (9 classes)
8. pattern (16 classes)
9. ageGroup (6 classes)

Evaluation mode inference with torch.inference_mode().
Supports CPU and GPU execution.
Zero dependencies on external generative AI, FashionCLIP, or vision-language models.
"""

import os
import io
import json
import logging
import threading
from typing import Dict, Any, List, Optional, Union
from PIL import Image
import numpy as np
import torch
import torch.nn as nn
from torchvision.models import efficientnet_b0
import torchvision.transforms as T
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

# Control PyTorch CPU threads once during process initialization to avoid oversubscribing CPU cores
_target_cpu_threads = max(1, (os.cpu_count() or 4) // 2)
if torch.get_num_threads() > _target_cpu_threads:
    try:
        torch.set_num_threads(_target_cpu_threads)
    except Exception:
        pass

# Concurrency semaphore: serializes CPU model forward passes to eliminate context-switching thrashing
_inference_semaphore = threading.Semaphore(1)

TASK_SNAKE_MAP: Dict[str, str] = {
    "articleType": "article_type",
    "masterCategory": "master_category",
    "subCategory": "sub_category",
    "gender": "gender",
    "baseColour": "base_colour",
    "season": "season",
    "usage": "usage",
    "pattern": "pattern",
    "ageGroup": "age_group",
}

CATEGORY_MAP_HINTS = {
    # Topwear
    "topwear": "top",
    "shirts": "top",
    "tshirts": "top",
    "tops": "top",
    "sweaters": "top",
    "sweatshirts": "top",
    "hoodies": "top",
    "kurtas": "top",
    "kurtis": "top",
    "tunics": "top",
    "jackets": "outerwear",
    "blazers": "outerwear",
    "coats": "outerwear",
    "waistcoat": "outerwear",
    "shrug": "outerwear",
    # Bottomwear
    "bottomwear": "bottom",
    "jeans": "bottom",
    "trousers": "bottom",
    "pants": "bottom",
    "track pants": "bottom",
    "shorts": "bottom",
    "skirts": "bottom",
    "salwar": "bottom",
    "churidar": "bottom",
    "leggings": "bottom",
    "capris": "bottom",
    # Dress & Sets
    "dress": "dress",
    "dresses": "dress",
    "jumpsuit": "dress",
    "sarees": "dress",
    "lehenga choli": "dress",
    "kurta sets": "top",
    # Footwear
    "footwear": "shoes",
    "shoes": "shoes",
    "casual shoes": "shoes",
    "formal shoes": "shoes",
    "sports shoes": "shoes",
    "flats": "shoes",
    "heels": "shoes",
    "sandals": "shoes",
    "flip flops": "shoes",
    # Accessories
    "accessories": "accessory",
    "bags": "accessory",
    "handbags": "accessory",
    "backpacks": "accessory",
    "clutches": "accessory",
    "wallets": "accessory",
    "belts": "accessory",
    "watches": "accessory",
}


class MultiTaskEfficientNetB0(nn.Module):
    """
    Multi-task classification model matching the exact training implementation:
    - Backbone: torchvision.models.efficientnet_b0.features (1280 channels)
    - Pooling: AdaptiveAvgPool2d(1) -> Flatten
    - Heads: nn.ModuleDict with an nn.Linear(1280, num_classes) for each task
    """

    def __init__(self, tasks: List[str], num_classes: Dict[str, int]):
        super().__init__()
        base_model = efficientnet_b0(weights=None)
        self.features = base_model.features
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.heads = nn.ModuleDict({
            task: nn.Linear(1280, num_classes[task])
            for task in tasks
        })

    def forward(self, x: torch.Tensor) -> Dict[str, torch.Tensor]:
        feat = self.features(x)
        feat = self.pool(feat)
        feat = torch.flatten(feat, 1)
        return {task: head(feat) for task, head in self.heads.items()}


_BASE_COLOUR_HEX: Dict[str, str] = {
    "beige": "#D8C8B8",
    "black": "#1C1B1A",
    "blue": "#2D5DA1",
    "bronze": "#8C6239",
    "brown": "#6F4E37",
    "burgundy": "#6E2634",
    "charcoal": "#36454F",
    "coffee brown": "#4B3621",
    "copper": "#B87333",
    "cream": "#F5EFE6",
    "fluorescent green": "#39FF14",
    "gold": "#C5A059",
    "green": "#3B6E4C",
    "grey": "#8A8D8F",
    "grey melange": "#9A9D9F",
    "khaki": "#C3B091",
    "lavender": "#B5A6C9",
    "lime green": "#84BD00",
    "magenta": "#B8336A",
    "maroon": "#6C222D",
    "mauve": "#9C7A8C",
    "metallic": "#A5A9B0",
    "multi": "#8A7968",
    "mushroom brown": "#9E8D7C",
    "mustard": "#C9972C",
    "navy blue": "#1E2D4A",
    "nude": "#D9B99B",
    "off white": "#F4F0E8",
    "olive": "#556B2F",
    "orange": "#D97236",
    "peach": "#EBB59F",
    "pink": "#DFA1AC",
    "purple": "#6B4C7B",
    "red": "#A63434",
    "rose": "#C26A77",
    "rust": "#9E472A",
    "sea green": "#4E8D7C",
    "silver": "#C0C4C8",
    "skin": "#DFC0A5",
    "steel": "#6D7A86",
    "tan": "#B9916B",
    "taupe": "#8B7D73",
    "teal": "#2C6E75",
    "turquoise blue": "#3E9CA8",
    "white": "#F7F5F0",
    "yellow": "#DFB848",
}


class FashionModelService:
    """
    Production-grade singleton service for fashion garment attribute prediction.
    - Loads trained model artifacts once on startup.
    - Sets model to eval mode and uses torch.inference_mode() for predictions.
    - Automatically uses CUDA when available, falling back to CPU.
    - Preprocessing matches training: RGBA solid-white compositing, 224x224 resize, ImageNet normalization.
    - Gracefully handles missing artifacts without crashing FastAPI startup.
    """

    def __init__(self, artifacts_dir: Optional[str] = None):
        self.artifacts_dir = artifacts_dir or self._discover_artifacts_dir()
        self._device: Optional[torch.device] = None
        self.model: Optional[MultiTaskEfficientNetB0] = None
        self.model_config: Dict[str, Any] = {}
        self.preprocessing_config: Dict[str, Any] = {}
        self.class_mappings: Dict[str, Any] = {}
        self.model_version: str = "1.0.0"
        self.model_name: str = "efficientnet_b0_multitask"
        self.is_loaded: bool = False
        self.is_loading: bool = False
        self._startup_thread: Optional[threading.Thread] = None
        self.load_error: Optional[str] = None
        self.transform: Optional[T.Compose] = None
        self.confidence_threshold: float = 0.40

    @property
    def device(self) -> torch.device:
        if self._device is None:
            # Enforce CPU execution on Render and CPU-only cloud instances to prevent CUDA init stalls
            if os.getenv("RENDER") == "true" or bool(os.getenv("RENDER_SERVICE_ID")) or os.getenv("FORCE_CPU", "false").lower() == "true":
                self._device = torch.device("cpu")
            else:
                self._device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        return self._device

    def _discover_artifacts_dir(self) -> str:
        """Find the artifacts directory reliably across different working directories and cloud deployments."""
        from pathlib import Path

        explicit_path = os.getenv("FASHION_MODEL_PATH")
        if explicit_path:
            p = Path(explicit_path).resolve()
            if p.is_file():
                return str(p.parent)
            if p.is_dir():
                return str(p)

        explicit_dir = os.getenv("ARTIFACTS_DIR")
        if explicit_dir and os.path.isdir(explicit_dir):
            return str(Path(explicit_dir).resolve())

        base_file = Path(__file__).resolve()
        candidates = [
            Path("/var/data/artifacts"),
            Path("/opt/render/project/src/artifacts"),
            Path("/opt/render/project/src/backend/artifacts"),
            base_file.parents[3] / "artifacts",           # repo root / artifacts
            base_file.parents[2] / "artifacts",           # backend / artifacts
            Path.cwd() / "artifacts",
            Path.cwd() / "backend" / "artifacts",
        ]
        for c in candidates:
            if c.is_dir() and (c / "best_model.pt").exists():
                return str(c)

        for c in candidates:
            if c.is_dir() and (c / "class_mappings.json").exists():
                return str(c)

        return str(base_file.parents[2] / "artifacts")

    def _ensure_model_artifact_downloaded(self, target_checkpoint: str) -> bool:
        """
        Download model artifact if missing and FASHION_MODEL_DOWNLOAD_URL is configured.
        Performs streaming download to a temporary file, verifies size and SHA256 checksum (if set),
        then atomically renames into target_checkpoint.
        """
        if os.path.exists(target_checkpoint) and os.path.getsize(target_checkpoint) > 1024 * 1024:
            return True

        download_url = os.getenv("FASHION_MODEL_DOWNLOAD_URL")
        if not download_url:
            return False

        logger.info(f"[FashionModelService] Model artifact not found locally. Initiating controlled download from: {download_url}")
        tmp_path = target_checkpoint + ".tmp"
        os.makedirs(os.path.dirname(target_checkpoint), exist_ok=True)

        try:
            import urllib.request
            import hashlib

            with urllib.request.urlopen(download_url, timeout=90) as response, open(tmp_path, "wb") as out_file:
                chunk_size = 1024 * 1024  # 1MB
                downloaded = 0
                hasher = hashlib.sha256()
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    out_file.write(chunk)
                    hasher.update(chunk)
                    downloaded += len(chunk)

            # Verification: size
            min_expected = int(os.getenv("FASHION_MODEL_EXPECTED_SIZE", str(10 * 1024 * 1024)))
            if downloaded < min_expected:
                raise ValueError(f"Downloaded file size too small: {downloaded} bytes (expected >= {min_expected} bytes)")

            # Verification: sha256 if provided
            expected_sha = os.getenv("FASHION_MODEL_SHA256")
            if expected_sha and hasher.hexdigest().lower() != expected_sha.strip().lower():
                raise ValueError(f"Checksum mismatch: got {hasher.hexdigest()} but expected {expected_sha}")

            # Atomic move
            os.replace(tmp_path, target_checkpoint)
            logger.info(f"[FashionModelService] Successfully downloaded and verified {target_checkpoint} ({downloaded} bytes).")
            return True

        except Exception as dl_err:
            logger.error(f"[FashionModelService] Download failed from {download_url}: {dl_err}")
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            return False

    def get_model_readiness(self) -> Dict[str, Any]:
        """
        Return structured non-sensitive readiness information for health checks and diagnostics.
        """
        checkpoint_path = os.path.join(self.artifacts_dir, "best_model.pt")
        exists = os.path.exists(checkpoint_path)
        size_bytes = os.path.getsize(checkpoint_path) if exists else None

        status_str = "loaded" if self.is_loaded else ("initializing" if self.is_loading else "unavailable")
        if self.load_error and not self.is_loaded:
            status_str = "failed"

        return {
            "artifact_configured": bool(self.artifacts_dir),
            "artifact_exists": exists,
            "artifact_size_bytes": size_bytes,
            "load_status": status_str,
            "device": str(self.device),
            "model_version": self.model_version,
            "inference_ready": self.is_loaded and self.model is not None,
            "load_error": self.load_error,
        }

    def load_model(self, checkpoint_override: Optional[str] = None) -> bool:
        """
        Load the trained fashion AI model checkpoint and configuration files.
        Prioritizes the designated production model from current_production_model.json.
        Fails safely back to baseline best_model.pt if candidate or custom checkpoint fails.
        """
        prod_meta_path = os.path.join(self.artifacts_dir, "current_production_model.json")
        active_checkpoint = os.path.join(self.artifacts_dir, "best_model.pt")
        active_version = "1.0.0"

        if checkpoint_override and os.path.exists(checkpoint_override):
            active_checkpoint = checkpoint_override
            active_version = "candidate"
        elif os.path.exists(prod_meta_path):
            try:
                with open(prod_meta_path, "r", encoding="utf-8") as pf:
                    prod_info = json.load(pf)
                    cand_path = prod_info.get("checkpoint_path", "")
                    # Resolve relative to artifacts_dir or fall back to basename in artifacts_dir
                    resolved_cand = None
                    if cand_path:
                        if not os.path.isabs(cand_path):
                            candidate = os.path.normpath(os.path.join(self.artifacts_dir, cand_path))
                            if os.path.exists(candidate):
                                resolved_cand = candidate
                        elif os.path.exists(cand_path):
                            resolved_cand = cand_path
                        else:
                            # If path is an absolute path from another machine (e.g. Windows on Linux)
                            base_name = os.path.basename(cand_path.replace("\\", "/"))
                            fallback = os.path.join(self.artifacts_dir, base_name)
                            if os.path.exists(fallback):
                                resolved_cand = fallback

                    if resolved_cand:
                        active_checkpoint = resolved_cand
                        raw_tag = prod_info.get("version_tag", "1.0.0")
                        active_version = "1.0.0" if raw_tag in ("v1.0.0", "1.0.0") else raw_tag
            except Exception as pe:
                logger.warning(f"[FashionModelService] Error reading current_production_model.json: {pe}")

        model_path = active_checkpoint
        self._ensure_model_artifact_downloaded(model_path)

        config_path = os.path.join(self.artifacts_dir, "model_config.json")
        prep_path = os.path.join(self.artifacts_dir, "preprocessing.json")
        mappings_path = os.path.join(self.artifacts_dir, "class_mappings.json")

        for p, name in [
            (model_path, f"Checkpoint {model_path}"),
            (config_path, "model_config.json"),
            (prep_path, "preprocessing.json"),
            (mappings_path, "class_mappings.json"),
        ]:
            if not os.path.exists(p):
                logger.warning(f"[FashionModelService] Required artifact file not found: {p} ({name})")
                self.is_loaded = False
                return False

        self.is_loading = True
        self.load_error = None
        try:
            logger.info(f"[FashionModelService] Loading model artifacts from: {self.artifacts_dir} (Checkpoint: {model_path}, Version: {active_version})")
            with open(config_path, "r", encoding="utf-8") as f:
                self.model_config = json.load(f)
            with open(prep_path, "r", encoding="utf-8") as f:
                self.preprocessing_config = json.load(f)
            with open(mappings_path, "r", encoding="utf-8") as f:
                self.class_mappings = json.load(f)

            tasks = self.model_config.get("tasks", [])
            num_classes = self.model_config.get("num_classes", {})
            self.model_version = active_version

            # Initialize architecture
            self.model = MultiTaskEfficientNetB0(tasks=tasks, num_classes=num_classes)

            # Load checkpoint state dict
            checkpoint = torch.load(model_path, map_location=self.device)
            state_dict = checkpoint.get("model_state_dict", checkpoint)
            self.model.load_state_dict(state_dict, strict=True)

            self.model.to(self.device)
            self.model.eval()

            # Build inference transform matching preprocessing.json
            mean = self.preprocessing_config.get("mean", [0.485, 0.456, 0.406])
            std = self.preprocessing_config.get("std", [0.229, 0.224, 0.225])
            image_size = self.preprocessing_config.get("image_size", [224, 224])
            if isinstance(image_size, (list, tuple)):
                target_h, target_w = image_size[0], image_size[1]
            else:
                target_h = target_w = int(image_size)

            self.transform = T.Compose([
                T.Resize((target_h, target_w)),
                T.ToTensor(),
                T.Normalize(mean=mean, std=std),
            ])

            self.is_loaded = True
            logger.info(
                f"[FashionModelService] MultiTaskEfficientNetB0 successfully loaded. "
                f"Device: {self.device}, Tasks: {len(tasks)}, Version: {self.model_version}"
            )
            return True

        except Exception as e:
            self.load_error = str(e)
            logger.warning(f"[FashionModelService] Failed to load fashion model: {e}")
            self.is_loaded = False
            return False
        finally:
            self.is_loading = False

    def load_model_in_background(self) -> None:
        """
        Load model asynchronously in a background thread during application startup.
        Prevents model initialization from delaying Uvicorn port binding on Render.
        """
        if self.is_loaded or self.is_loading:
            return
        import threading

        def _bg_worker():
            try:
                self.load_model()
            except Exception as exc:
                logger.warning(f"[FashionModelService] Background initialization error: {exc}")

        bg_thread = threading.Thread(target=_bg_worker, name="fashion-model-init", daemon=True)
        self._startup_thread = bg_thread
        bg_thread.start()
        logger.info("[FashionModelService] Dispatched non-blocking model load thread.")

    def reload_model(self) -> bool:
        """Hot reload active model without restarting process."""
        self.is_loaded = False
        self.model = None
        return self.load_model()

    def _prepare_image(self, image_input: Union[Image.Image, bytes, np.ndarray]) -> Image.Image:
        """
        Normalize incoming image to RGB PIL image:
        - Handles mobile phone EXIF orientation tags (e.g. portrait/landscape rotation).
        - Decodes bytes or converts numpy array.
        - Composites RGBA images on a solid white background to avoid transparent artifacts.
        """
        from PIL import ImageOps

        if isinstance(image_input, bytes):
            img = Image.open(io.BytesIO(image_input))
        elif isinstance(image_input, np.ndarray):
            img = Image.fromarray(image_input)
        elif isinstance(image_input, Image.Image):
            img = image_input.copy()
        else:
            raise ValueError(f"Unsupported image input type: {type(image_input)}")

        # Correct EXIF rotation metadata (phone camera orientation)
        try:
            transposed = ImageOps.exif_transpose(img)
            if transposed is not None:
                img = transposed
        except Exception as exif_err:
            logger.debug(f"[FashionModelService] EXIF transpose notice: {exif_err}")

        # Pre-scale extraordinarily large images to save CPU and memory before model transformation
        orig_max = max(img.size)
        if orig_max > 1600:
            scale = 1600.0 / orig_max
            new_size = (max(1, int(img.size[0] * scale)), max(1, int(img.size[1] * scale)))
            img = img.resize(new_size, Image.Resampling.BILINEAR)

        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            return bg
        else:
            return img.convert("RGB")

    def predict(self, image_input: Union[Image.Image, bytes, np.ndarray]) -> Dict[str, Any]:
        """
        Execute multi-task fashion attribute classification.
        Returns snake_case response following API conventions with predictions,
        confidence scores, top alternatives, and review indicators.
        """
        import time

        # A first upload can arrive between port binding and checkpoint readiness.
        worker = self._startup_thread
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=10)

        if self.is_loading:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Fashion AI model is initializing in background. Please retry shortly.",
            )

        if not self.is_loaded or self.model is None or self.transform is None:
            # Attempt lazy loading if not yet initialized
            if not self.load_model():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Fashion AI model is unavailable ({self.load_error or 'artifacts missing'}).",
                )

        t_start = time.perf_counter()
        pil_img = self._prepare_image(image_input)
        orig_w, orig_h = pil_img.size
        tensor = self.transform(pil_img).unsqueeze(0).to(self.device)

        with _inference_semaphore:
            with torch.inference_mode():
                outputs = self.model(tensor)

        task_results: Dict[str, Any] = {}
        confidences: List[float] = []
        any_review_required = False

        for task, logits in outputs.items():
            snake_key = TASK_SNAKE_MAP.get(task, task.lower())
            probs = torch.softmax(logits, dim=1)[0]
            k_val = min(5, probs.shape[0])
            top_probs, top_indices = torch.topk(probs, k=k_val)

            mapping = self.class_mappings.get(task, {})
            idx_to_label = mapping.get("idx_to_label", {})

            # Filter out NaN/None/Null labels and private/intimate/underwear classes
            _suppressed_private = {
                "bra", "briefs", "boxers", "baby dolls", "bath robe", "camisoles",
                "innerwear vests", "night suits", "nightdress", "shapewear",
                "stockings", "swimwear", "trunk", "innerwear", "loungewear and nightwear",
            }
            valid_candidates = []
            for p, idx in zip(top_probs, top_indices):
                lbl = idx_to_label.get(str(idx.item()), "Unknown")
                lbl_low = lbl.strip().lower()
                if lbl_low in ("nan", "none", "null", ""):
                    continue
                if snake_key in ("article_type", "sub_category") and lbl_low in _suppressed_private:
                    continue
                valid_candidates.append((lbl, round(float(p.item()), 4)))

            if valid_candidates:
                best_label, best_conf = valid_candidates[0]
                alt_candidates = valid_candidates[1:4]
                is_low_conf = best_conf < self.confidence_threshold
            else:
                best_label = None
                best_conf = round(float(top_probs[0].item()), 4)
                alt_candidates = []
                is_low_conf = True

            # Retain all checkpoint logits but base the review signal only on wardrobe fields.
            if snake_key not in ("gender", "age_group"):
                confidences.append(best_conf)
            if is_low_conf and snake_key not in ("gender", "age_group"):
                any_review_required = True

            alternatives = [
                {"label": alt_lbl, "confidence": alt_c}
                for alt_lbl, alt_c in alt_candidates
            ]

            task_results[snake_key] = {
                "prediction": best_label,
                "confidence": best_conf,
                "review_required": is_low_conf,
                "alternatives": alternatives,
            }

        avg_confidence = round(float(np.mean(confidences)), 4) if confidences else 0.0
        elapsed_ms = round((time.perf_counter() - t_start) * 1000, 2)

        # Diagnostic logging of inference performance and top attributes
        logger.info(
            f"[FashionModel:Inference] InputSize={orig_w}x{orig_h}, Device={self.device}, "
            f"Latency={elapsed_ms}ms, AvgConfidence={avg_confidence}, "
            f"ArticleType='{task_results.get('article_type', {}).get('prediction')}' ({task_results.get('article_type', {}).get('confidence')}), "
            f"Color='{task_results.get('base_colour', {}).get('prediction')}', "
            f"Season='{task_results.get('season', {}).get('prediction')}', "
            f"Usage='{task_results.get('usage', {}).get('prediction')}'"
        )

        response = {
            **task_results,
            "model_version": self.model_version,
            "model_name": self.model_name,
            "overall_confidence": avg_confidence,
            "review_required": any_review_required,
        }
        return response

    def map_wardrobe_category(self, article_type: str, sub_category: str, master_category: str) -> str:
        """
        Map model predictions into standard wardrobe categories for outfit slot classification.
        """
        a_lower = (article_type or "").lower().strip()
        s_lower = (sub_category or "").lower().strip()
        m_lower = (master_category or "").lower().strip()

        if a_lower in CATEGORY_MAP_HINTS:
            return CATEGORY_MAP_HINTS[a_lower]
        if s_lower in CATEGORY_MAP_HINTS:
            return CATEGORY_MAP_HINTS[s_lower]

        if "footwear" in m_lower or "shoes" in s_lower:
            return "shoes"
        if "accessories" in m_lower or "bags" in s_lower:
            return "accessory"
        if "bottomwear" in s_lower:
            return "bottom"
        if "topwear" in s_lower:
            return "top"
        if "dress" in s_lower:
            return "dress"

        return a_lower or "top"

    def format_wardrobe_payload(
        self,
        prediction_res: Dict[str, Any],
        image_source: str = "original",
    ) -> Dict[str, Any]:
        """
        Format prediction result into standard schema payload for ClothingPrediction
        and ClothingPredictionService.save_prediction.
        Integrates OccasionSuitabilityService to derive grounded canonical occasion tags
        instead of passing raw `usage` directly as `occasion`.
        """
        from app.core.clothing_taxonomy import (
            clean_raw_label,
            normalize_extracted_attributes,
        )
        from app.services.occasion_suitability_service import occasion_suitability_service

        norm = normalize_extracted_attributes(prediction_res, classifier_version=self.model_version)

        article_type = norm["article_type"] or "Clothing"
        article_conf = float(norm["confidence"].get("article_type") or 0.5)
        raw_alts = prediction_res.get("article_type", {}).get("alternatives", [])

        raw_master = clean_raw_label(prediction_res.get("master_category", {}).get("prediction")) or "Apparel"
        raw_sub = clean_raw_label(prediction_res.get("sub_category", {}).get("prediction")) or ""

        master_cat = norm["master_category"] or raw_master
        sub_cat = norm["subcategory"] or raw_sub or article_type
        base_colour = norm["color"]
        season_list = norm["season"]
        usage_list = norm["usage"]
        season = ", ".join(season_list) if season_list else None
        usage = usage_list[0] if usage_list else None
        pattern = norm["pattern"]
        overall_conf = prediction_res.get("overall_confidence")

        mapped_category = self.map_wardrobe_category(article_type, raw_sub or sub_cat, raw_master or master_cat)

        suitability = occasion_suitability_service.assess_garment(
            article_type=article_type if article_type != "Clothing" else None,
            sub_category=raw_sub or sub_cat,
            master_category=raw_master or master_cat,
            usage=usage or "",
            pattern=pattern or "",
            season=season or "",
            prediction_scores=prediction_res,
            overall_confidence=float(overall_conf) if overall_conf is not None else article_conf,
            classification_source="efficientnet_b0",
        )

        category_alternatives = []
        for alt in raw_alts:
            alt_lbl = clean_raw_label(alt.get("label"))
            if not alt_lbl:
                continue
            mapped_alt = self.map_wardrobe_category(alt_lbl, raw_sub or sub_cat, raw_master or master_cat)
            category_alternatives.append({
                "category": mapped_alt,
                "display_name": alt_lbl,
                "score": alt.get("confidence", 0.0),
            })

        predicted_attributes = {
            "category": mapped_category,
            "category_display": article_type,
            "subcategory": sub_cat,
            "article_type": norm["article_type"],
            "master_category": master_cat,
            "sub_category": sub_cat,
            "base_colour": base_colour,
            "primary_color": base_colour,
            "color": base_colour,
            "season": season,
            "seasons": season_list,
            "occasion": suitability.primary_occasion or "Unclassified",
            "usage": usage,
            "usages": usage_list,
            "suitable_occasions": suitability.suitable_occasions,
            "possibly_suitable_occasions": suitability.possibly_suitable_occasions,
            "suitability_status": suitability.suitability_status,
            "suitability_score": suitability.suitability_score,
            "formality": suitability.formality,
            "wear_tier": suitability.wear_tier,
            "wardrobe_groups": suitability.wardrobe_groups,
            "pattern": pattern,
            "style": usage,
            "fit": None,
            "fabric": None,
            "fabric_uncertain": True,
            "confidence": norm["confidence"],
            "attribute_source": norm["attribute_source"],
            "classifier_version": norm["classifier_version"],
            "feature_schema_version": norm["feature_schema_version"],
        }

        color_name = base_colour or "Unknown"
        colour_hex = _BASE_COLOUR_HEX.get(color_name.lower()) if base_colour else None
        color_palette = (
            [{"name": base_colour, "hex": colour_hex or "#8A8D8F", "percentage": 85.0}]
            if base_colour
            else []
        )

        needs_review = (
            bool(prediction_res.get("review_required", False))
            or bool(norm["low_confidence_attributes"])
            or not norm["is_supported"]
            or (suitability.suitability_status in ("requires_review", "unknown"))
        )

        return {
            "model_name": self.model_name,
            "model_version": self.model_version,
            "input_image_source": image_source,
            "predicted_category": article_type,
            "category_group": master_cat,
            "category_score": article_conf,
            "category_alternatives": category_alternatives,
            "predicted_attributes": predicted_attributes,
            "normalized_attributes": norm,
            "prediction_scores": prediction_res,
            "color_palette": color_palette,
            "occasion_suitability": suitability.to_dict(),
            "review_required": needs_review,
        }

    def get_attribute_options(self) -> Dict[str, List[str]]:
        """
        Return canonical attribute options alongside supported article types
        from class_mappings.json, excluding 'nan', empty, and non-wardrobe classes.
        """
        from app.core.clothing_taxonomy import (
            get_canonical_attribute_options,
            is_supported_wardrobe_class,
        )

        if not self.class_mappings:
            mappings_path = os.path.join(self.artifacts_dir, "class_mappings.json")
            if os.path.exists(mappings_path):
                try:
                    with open(mappings_path, "r", encoding="utf-8") as f:
                        self.class_mappings = json.load(f)
                except Exception as e:
                    logger.warning(f"Could not read class_mappings.json: {e}")

        canonical = get_canonical_attribute_options()
        article_classes = (self.class_mappings or {}).get("articleType", {}).get("classes", [])
        _suppressed_private = {
            "bra", "briefs", "boxers", "baby dolls", "bath robe", "camisoles",
            "innerwear vests", "night suits", "nightdress", "shapewear",
            "stockings", "swimwear", "trunk", "innerwear", "loungewear and nightwear",
        }
        supported_articles = [
            c for c in article_classes
            if str(c).strip().lower() not in ("nan", "none", "null", "")
            and str(c).strip().lower() not in _suppressed_private
            and is_supported_wardrobe_class(str(c))[0]
        ]

        return {
            "article_type": supported_articles,
            "master_category": canonical["master_category"],
            "subcategory": canonical["subcategory"],
            "sub_category": canonical["subcategory"],
            "color": canonical["color"],
            "base_colour": canonical["color"],
            "pattern": canonical["pattern"],
            "season": canonical["season"],
            "usage": canonical["usage"],
        }


# Global singleton instance
fashion_model_service = FashionModelService()
