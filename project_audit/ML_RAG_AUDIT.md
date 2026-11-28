# TailorBird — ML & RAG Architecture Audit Report

**Audit Date:** 2026-11-27  
**Target Environment:** CPU Inference (`FORCE_CPU=true`) + Neon PostgreSQL + Upstash Redis

---

## 1. Active ML Models & Observed Artifacts

| Component | Active Artifact Path | Size | Format / Architecture | Verification Status |
|---|---|---|---|---|
| **Garment Classifier** | `backend/artifacts/best_model.pt` + `class_mappings.json` | 17,775,241 B | PyTorch `MultiTaskEfficientNetB0` (9 heads, ImageNet normalization) | **Active** — loaded cleanly (`device=cpu`, 9 heads) |
| **Garment Segmentation** | `backend/ai_models/u2netp.onnx` | 4,574,861 B | ONNX Runtime `u2netp` (OpenCV fallback) | **Active** — duplicate root copy removed |
| **Semantic Tagging** | `backend/ai_models/clip_vision_quantized.onnx`, `clip_text_quantized.onnx`, `tokenizer.json`, `fashion_taxonomy_embeddings.npz` | ~156 MB total | Quantized CLIP ONNX encoders + taxonomy embeddings | **Active** |
| **Outfit Ranker** | `tailorbird_recommendation_system/models/recommendation_model.joblib` + `model_metadata.json` | 220,123,411 B | Scikit-Learn `ExtraTreesRegressor` (`extratrees-v1.0`, 70,000 training rows) | **Active** — loads lazily in `15,327.75 ms`, scores 3 candidates in `22.87 ms` |
| **Legacy Ranker Slot Warnings** | `recommendation_engine/models/tailorbird_{outfit,complement,product}_ranker.joblib` | Not present | Optional `HistGradientBoostingRegressor` slots | Graceful fallback (`rule_based` / `ExtraTreesRanker` active for outfit scoring) |

### Offline Evaluation Metrics (Verified from Artifact Reports)

1. **EfficientNet-B0 Multi-Task Classifier (`backend/artifacts/evaluation_report.json`):**
   - `articleType`: `86.12%` top-1 accuracy (`97.33%` top-3, `98.69%` top-5, weighted F1 `0.8519`)
   - `masterCategory`: `98.83%` accuracy (`macro_f1 = 0.7916`)
   - `subCategory`: `95.30%` accuracy (`macro_f1 = 0.7059`)
   - `gender`: `89.22%` accuracy (`macro_f1 = 0.7453`)
   - `usage`: `89.63%` accuracy (`macro_f1 = 0.4548`)
   - `ageGroup`: `89.91%` accuracy (`macro_f1 = 0.7506`)
   - `pattern`: `83.87%` accuracy (`macro_f1 = 0.4759`)
   - `season`: `69.28%` accuracy (`macro_f1 = 0.6663`)
   - `baseColour`: `61.59%` accuracy (`weighted_f1 = 0.5922`, `macro_f1 = 0.2707`) — mitigated via CIELAB color extraction in `clothing_classifier.py`.

2. **ExtraTrees Outfit Ranker (`tailorbird_recommendation_system/reports/evaluation.json`):**
   - Test rows: `15,000` | Validation rows: `15,000`
   - `MAE = 0.0419`, `RMSE = 0.0529`, `R² = 0.5832`, `NDCG@10 (global) = 0.8403`
   - *Model Caveat (`evaluation.json`):* "These metrics measure imitation of synthetic heuristic labels, not real-world user satisfaction." Live service supplements ranker scores with 7-day history cooldowns (`RecommendationRepository.get_recent_history_window`), learned preferences, weather, and occasion context.

---

## 2. Recommendation & Weekly Planner Improvements Verified

1. **7-Day History Window:** Weekly planner switched from `list_history(limit=20)` to `get_recent_history_window(user_id, window_days=7, reference_date=start, limit=100)` with eager-loaded `outfit.clothing_items` and `feedback`.
2. **Forward-Looking Beam Constraints:** Phase 2 beam search pre-seeds future `accepted`/`worn` `preserved_days` before scoring Day 0..Day 6, preventing earlier days from picking items locked later in the week.
3. **Wardrobe Fingerprint Invalidations:** `WeeklyPlannerService.get_or_generate_plan` now verifies `wardrobe_fingerprint` (`compute_wardrobe_fingerprint`) before returning cached DB plans, and `WardrobeGapService._CACHE` keys by item metadata signature (`id:category:color:updated_at`) rather than just item count.
4. **Weekly Day Regeneration Isolation:** `regenerate_day` passes `persist_recommendations=False` so daily recommendation cache is never overwritten, while properly materializing a SQLAlchemy `Outfit` ORM row via `outfit_repo.create(..., commit=False)` instead of assigning a non-ORM `SimpleNamespace`.
5. **Cold-Load Latency Note:** First-call `recommendation_model.joblib` deserialization (`220 MB`) takes ~`15.3 s` (captured at `load_ms=15327.75` during `bench_audit.py`), whereas subsequent scored inferences take ~`22.87 ms`. Pre-loading or warming `ModelManager` asynchronously during FastAPI startup (as already done for `fashion_model_service`) avoids user-facing cold-start latency on the first daily/weekly recommendation request.

---

## 3. RAG Pipeline & Security Hardening

- **Curated Knowledge Auto-Ingestion (`VectorRepository.search_similar_chunks`):** When `fashion_knowledge_chunks` in PostgreSQL is empty (`0` rows prior to audit), `VectorRepository` now invokes `KnowledgeIngestionService.sync_curated_knowledge()` on first un-filtered query — verified post-run with **5 documents and 15 chunks persisted in Neon**.
- **Dimension Safety & Hybrid Reranking:** Cosine search now skips vectors with mismatched dimensions (`len(emb) != len(query_embedding)`) and blends bounded lexical/metadata overlap boosts (`<= 0.15`) from `chunk_metadata`.
- **LLM Failover Efficiency (`GroqLLMAdapter`):** Non-404 API failures (e.g., `400 Bad Request`, `401`, `429`, timeouts) now `break` immediately to `FallbackLLMAdapter` instead of retrying all 4 model candidates (`5.19 s` observed end-to-end vs. up to `100 s` worst case).
- **Prompt Injection Defense (`RAGOrchestrator`):** Expanded wardrobe sample context to up to 24 owned garments and sanitized DB-derived `name`/`color`/`fabric_type` and lifestyle strings with `PromptSecurityGuard.normalize_text` and `<`/`>` delimiter stripping before prompt assembly.
- **Test Verification:** `test_rag_and_wardrobe_gap.py` (`11/11` passed), `test_end_to_end_extraction_taxonomy_and_extratrees.py` (`11/11` passed), and `test_weekly_outfit_planner.py` (`5/5` passed).
