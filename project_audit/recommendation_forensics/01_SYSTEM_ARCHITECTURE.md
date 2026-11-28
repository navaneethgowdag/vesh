# 01_SYSTEM_ARCHITECTURE.md

# TailorBird Recommendation System — Forensic Architecture Report

**Audit Date:** 2026-11-27  
**Workspace Root:** `C:\Users\user 2\Desktop\ai-wardrobe`  
**Database:** PostgreSQL on Neon (44 tables, SQLAlchemy 2.0, Alembic head `w2m0936p7n5j`)  
**Redis:** Upstash Redis + RQ (Redis Queue)  
**Frontend:** React 18 + TypeScript + Vite SPA  
**Backend:** FastAPI 0.142.2 (225 operations across 26 active routers)

---

## 1. System Topology

TailorBird is a three-tier AI personal wardrobe and styling platform:

### Tier 1 — Frontend (`frontend/`)
- React 18 + TypeScript + Vite
- `AppContext` — global state for wardrobe, dailyFit, weather, user
- Typed API client — communicates over `/api/v1/*` with bearer tokens
- Recommendation pages: `DailyFit.tsx`, `Home.tsx`
- Recommendation components: `DailyEditRecommendation.tsx`, `DailySuggestionsSections`

### Tier 2 — Backend API (`backend/app/`)
FastAPI service exposing **197 OpenAPI paths / 225 operations**.

**Key recommendation services:**
| Service | File | Purpose |
|---------|------|---------|
| `RecommendationService` | `services/recommendation_service.py` (3,903 lines) | Main recommendation engine — deterministic scoring, archetype generation, occasion filtering |
| `WeeklyPlannerService` | `services/weekly_planner_service.py` (978 lines) | 7-day outfit plan via beam search |
| `RotationPolicyService` | `services/rotation_policy_service.py` (192 lines) | Garment rotation roles, outfit fingerprinting, cooldowns |
| `ExtraTreesRankerService` | `services/extratrees_ranker_service.py` (465 lines) | Wraps `recommendation_model.joblib` (ExtraTreesRegressor) |
| `RecommendationMLService` | `services/recommendation_ml_service.py` (941 lines) | Optional 3-ranker HistGradientBoosting system |
| `DailySuggestionsService` | `services/daily_suggestions_service.py` (493 lines) | Complements, weather essentials, gaps, product discovery |

**API Routes:**
| Route | File | Methods |
|-------|------|---------|
| `/api/v1/recommendations/*` | `api/routes/recommendations.py` | POST /generate, POST /generate-async, GET /jobs/{id}, GET /taxonomy, GET /active, GET /, GET /daily-fit, POST /feedback, GET /feedback, POST /{id}/wear, POST /{id}/wear/undo, GET /{id}, POST /{id}/accept, POST /{id}/dismiss, POST /{id}/schedule |
| `/api/v1/planner/*` | Weekly planner routes | Weekly plan CRUD, day regeneration |
| `/api/v1/wardrobe/*` | Wardrobe routes | Clothing item management |

**Worker:**
- `backend/app/worker.py` — RQ worker on `stylesphere-default` queue (SimpleWorker on Windows, Worker on Linux, `with_scheduler=True`)
- `backend/app/jobs/recommendation_jobs.py` — RQ tasks: `process_daily_recommendation_job`, `process_weekly_plan_job`

### Tier 3 — Infrastructure
- **PostgreSQL on Neon** via SQLAlchemy 2 + Psycopg 3 — 44 tables
- **Upstash Redis** — caching, rate limiting, RQ job broker
- **Backblaze B2** — S3-compatible object storage for garment images
- **ML Stack:** EfficientNet-B0 classifier, u2netp segmentation, ExtraTrees outfit ranker, RAG with Groq LLM fallback

---

## 2. Recommendation Data Flow — End to End

```
Frontend (DailyFit.tsx / Home.tsx)
  │
  ├─► api.recommendations.generate() or generateAsync()
  │      POST /api/v1/recommendations/generate
  │      POST /api/v1/recommendations/generate-async (RQ enqueue)
  │
  ▼
Backend — RecommendationService.generate_recommendations()
  │
  ├─► Resolve occasion (calendar sentiment → explicit → routine → occupation → default)
  ├─► Load user preferences + learned preferences + wardrobe (limit=300)
  ├─► Apply occasion hard filter (is_garment_eligible_for_occasion)
  ├─► Bucket garments by archetype (classify_garment)
  ├─► Generate archetype candidates (_generate_archetype_candidates)
  │     Western two-piece, dress, suit, saree, kurta, kurti, lehenga, sherwani, fusion
  ├─► Score each candidate (_score_candidate_deterministic)
  │     Occasion 25% • Category 20% • Color 20% • Style 15% • Formality 10%
  │     Season 5% • Preference/Rotation 5%
  ├─► Optional: ExtraTrees model scoring (predict_candidate_scores)
  ├─► Apply rotation policy (evaluate_candidate_rotation)
  ├─► Create Outfit row + Recommendation row (shown_to_user=mark_shown_on_create)
  ├─► Enrich: DailySuggestionsService (complements, weather, gaps, products)
  ├─► Cache: SuggestionCacheRepository.save_daily_suggestion()
  │
  ▼
Response → User actions (Wear/Like/Reject/Save/Dismiss) → Feedback stored → Learned preferences updated
```

---

## 3. Database Tables Relevant to Recommendations

| Table | Purpose | Row Count | Actively Used |
|-------|---------|-----------|---------------|
| `users` | User accounts | 243 | Yes |
| `user_preferences` | Explicit onboarding preferences | 86 | Yes |
| `learned_preferences` | Learned preference weights from feedback | 123 | Yes |
| `clothing` | Wardrobe garments & attributes | 301 | Yes |
| `clothing_analysis` | Feature vectors, AI predictions, provenance | 209 | Yes |
| `clothing_predictions` | Raw EfficientNet-B0 9-head predictions | 101 | Yes |
| `outfits` | Generated and user-curated outfits | 175 | Yes |
| `outfit_clothing` | Outfit-to-garment association | 487 | Yes |
| `recommendations` | Daily recommendations + 7-day history | 62 | Yes |
| `recommendation_feedback` | Like/save/reject/wear/skip signals | 5 | Yes |
| `daily_cloth_suggestions` | Date-keyed daily outfit cache | 19 | Yes |
| `weekly_plans` | Weekly 7-day plan headers | 16 | Yes |
| `weekly_plan_days` | Per-day outfit bindings | 112 | Yes |
| `wear_history` | Confirmed wear events | **0** | Code exists, no data |
| `calendar_events` | Calendar events for occasion context | 31 | Yes |

---

## 4. Model Artifacts

| Artifact | Path | Size | Type | Status |
|----------|------|------|------|--------|
| ExtraTrees Regressor | `tailorbird_recommendation_system/models/recommendation_model.joblib` | 220 MB | Scikit-learn Pipeline | Loaded lazily, ~15.3s cold load |
| EfficientNet-B0 | `backend/artifacts/best_model.pt` | 17.8 MB | MultiTaskEfficientNetB0 (9 heads) | Active, CPU |
| Segmentation | `backend/ai_models/u2netp.onnx` | 4.6 MB | ONNX u2netp | Active with OpenCV fallback |

---

## 5. Key Design Decisions Observed

1. **Hard eligibility before ranking:** `is_garment_eligible_for_occasion()` enforces strict occasion constraints before candidate generation.
2. **Deterministic scoring primary, ML secondary:** Rule-based scoring (7 weighted dimensions). ExtraTrees is optional additional scoring.
3. **7-day history window:** 2-day cooldown for main garments (tops/bottoms), shoe/accessory reuse allowed, no exact outfit repeats on consecutive days.
4. **Beam search weekly planner:** `beam_width=4` over 7 days, pre-seeding preserved days to prevent hindsight blind spots.
5. **Synthetic training data:** ExtraTrees trained on 100K synthetic outfit candidates with heuristic labels. R² = 0.5832 against synthetic targets — not real user satisfaction.
6. **Cache-first daily suggestions:** `SuggestionCacheRepository` caches in PostgreSQL or JSONB fallback.
7. **RAG role:** Used for wardrobe gap queries and fashion knowledge, NOT for outfit ranking.