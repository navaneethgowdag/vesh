# TailorBird — Final System Architecture Audit

**Audit Date:** 2026-11-27  
**Workspace Root:** `c:\Users\user 2\Desktop\ai-wardrobe`  
**Database State:** Neon PostgreSQL (`alembic_version = w2m0936p7n5j`, 44 tables)  
**Frontend Build:** Vite 6.4.3 / TypeScript (`npm --prefix frontend run build` passed, exit code 0)

---

## 1. System Topology & Layered Architecture

TailorBird is structured as a three-tier AI personal wardrobe and styling platform:

1. **Frontend (`frontend/`)**: React 18 + TypeScript + Vite SPA using `AppContext` (`context/AppContext.tsx`), `ThemeContext`, and a typed `api` client (`services/api.ts`) communicating over `/api/v1/*` with bearer tokens / `HttpOnly` session cookies (`stylesphere_session`, `tailorbird_admin_session`).
2. **Backend API (`backend/app/main.py`)**: FastAPI 0.142.2 service exposing **197 OpenAPI paths / 225 operations** across 26 active route modules (3 optional modules gated off by default: `ENABLE_COMMUNITIES=False`, `ENABLE_MESSAGES=False`, `ENABLE_EXPLORE=False`).
3. **Stateful Infrastructure & Workers**:
   - **PostgreSQL on Neon** via SQLAlchemy 2 + Psycopg 3 (`sync_database_url`, Alembic head `w2m0936p7n5j`).
   - **Upstash Redis + RQ (`backend/app/worker.py`)**: Sliding-window rate limiter, profile/weather cache, and `stylesphere-default` RQ queue (`SimpleWorker` on Windows, `Worker` on POSIX, with `with_scheduler=True` enabled for retry backoff). When Redis or active RQ workers are absent, `JobService` uses bounded daemon threads (`_FALLBACK_THREAD_SEMAPHORE = BoundedSemaphore(4)`).
   - **Backblaze B2 (`StorageService` / `MediaService`)**: S3-compatible object storage with `< 500 KB` client/server image optimization and short-lived signed delivery URLs (`307 Temporary Redirect` or signed payloads).
   - **ML & RAG Stack**:
     - Vision classifier: `MultiTaskEfficientNetB0` (`backend/artifacts/best_model.pt`, 9 heads, CPU inference).
     - Segmentation: `u2netp.onnx` (`backend/ai_models/u2netp.onnx`, with OpenCV fallback).
     - Outfit Ranker: `ExtraTreesRegressor` (`tailorbird_recommendation_system/models/recommendation_model.joblib`, version `extratrees-v1.0`) loaded by `ModelManager` alongside heuristic/preference/history re-ranking.
     - Wardrobe Intelligence & RAG: `WardrobeGapService`, `RAGOrchestrator`, `VectorRepository` (`fashion_knowledge_documents` / `fashion_knowledge_chunks`), `PromptSecurityGuard`, and provider-agnostic `LLMProvider` (`GroqLLMAdapter` -> `FallbackLLMAdapter`).

---

## 2. End-to-End Request & Background Flows

```mermaid
flowchart LR
    U[React 18 SPA] -->|HTTPS / Bearer + Cookie| API[FastAPI App + Security Middleware]
    API -->|Sliding Window ZSET| REDIS[(Upstash Redis)]
    API -->|SQLAlchemy 2 / Psycopg 3| DB[(Neon PostgreSQL - 44 Tables)]
    API -->|Presigned / Optimized Asset <500KB| B2[(Backblaze B2)]
    API -->|Enqueue RQ Job| Q[RQ Queue: stylesphere-default]
    Q -->|Worker Process| W[backend/app/worker.py]
    API -.->|No Worker Fallback: BoundedSemaphore 4| T[Background Daemon Thread]
    W --> ML[EfficientNet-B0 + u2netp.onnx + ExtraTrees]
    W --> DB
    API --> RAG[RAGOrchestrator + PromptSecurityGuard]
    RAG --> DB
    RAG --> LLM[GroqLLMAdapter -> FallbackLLMAdapter]
```

### Synchronous vs. Asynchronous Execution Paths

```mermaid
sequenceDiagram
    participant FE as Frontend SPA
    participant API as FastAPI Backend
    participant DB as Neon PostgreSQL
    participant B2 as Backblaze B2
    participant RQ as Redis / RQ Worker

    FE->>API: POST /api/v1/clothing/batch-upload (RateLimited)
    API->>API: Validate & optimize images (< 500 KB WebP)
    API->>B2: Upload valid images once -> media_assets
    API->>DB: Persist Clothing, UploadBatch, ClothingAnalysis (success & failed)
    API->>RQ: enqueue_garment_processing_batch (FIFO sequence_order)
    API-->>FE: HTTP 202 {batch_id, status_url}
    RQ->>DB: Run EfficientNet-B0 + u2netp.onnx -> ready_for_review
    FE->>API: GET /api/v1/clothing/batches/{batch_id}
    API-->>FE: Item predictions + stage progress

    FE->>API: POST /api/v1/planner/weekly/generate-async
    API->>RQ: Enqueue tailorbird.rec_jobs weekly task
    API-->>FE: HTTP 202 {job_id}
    RQ->>DB: WeeklyPlannerService (7-day history window, Phase 2 beam, single atomic commit)
    FE->>API: GET /api/v1/planner/jobs/{job_id} -> GET /api/v1/planner/weekly
    API-->>FE: Persisted 7-day plan + explanations
```

---

## 3. Confirmed Findings & Hardening Changes Applied

| Domain | Confirmed Defect / Weakness | Resolution Applied | File(s) |
|---|---|---|---|
| **Admin Auth** | Plaintext `==` password compare; unconditional `"admin"` username alias; unbounded `_LOGIN_ATTEMPTS`; no prod fail-closed guard; regular `/auth/register` did not reserve admin identity | Enforced `HTTP 503` when `ADMIN_PASSWORD` missing in `production`, switched to `hmac.compare_digest`, removed generic `"admin"` alias, bounded `_LOGIN_ATTEMPTS` to 2048 entries, reserved `ADMIN_USERNAME`/`admin`/`*@tailorbird.internal` on register, verified JWT `role` in `get_current_admin_user` | [admin_auth.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/api/routes/admin_auth.py), [auth_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/auth_service.py), [dependencies.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/core/dependencies.py) |
| **Secrets & Encryption** | `CALENDAR_ENCRYPTION_KEY` undeclared on `Settings`; empty `JWT_SECRET_KEY` / encryption key could derive weak cipher or JWT | Declared `CALENDAR_ENCRYPTION_KEY` on `Settings`; fail-closed `_get_jwt_secret()` and `_get_fernet()` when secret missing | [config.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/core/config.py), [security.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/core/security.py), [encryption.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/core/encryption.py) |
| **IDOR & Ownership** | `/model-learning/versions/{tag}/promote|reject` & `/rollback` allowed any `get_current_user`; `/clothing/{id}/image/*` allowed `user_id=None` and returned original asset for `/processed`; `/clothing-ai/jobs` missed `clothing.user_id` check; `OutfitService.update/delete` crashed (`TypeError`) & `OutfitRepository.update` omitted `user_id`; `BatchUploadService.retry/cancel` committed before ownership check; `GET /users/{username}` exposed private `email` | Locked global model promotion/rejection/rollback to `get_current_admin_user`; enforced owner-only auth on `/clothing/{id}/image/*` + distinct `processed_media_asset_id` resolution; added ownership checks in `/clothing-ai/jobs`; fixed `OutfitService` (`get_outfit(outfit_id, user_id)`) & `OutfitRepository`; moved `get_batch_status` ownership gate before DB writes; added `PublicUserResponse` masking `email` for non-owners | [model_learning.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/api/routes/model_learning.py), [clothing_image_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/clothing_image_service.py), [clothing.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/api/routes/clothing.py), [outfit_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/outfit_service.py), [outfit_repository.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/repositories/outfit_repository.py), [batch_upload_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/batch_upload_service.py), [users.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/api/routes/users.py), [user.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/schemas/user.py), [user_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/user_service.py) |
| **SSRF & HTTP Hardening** | Unvalidated `image_url` fetching in `/clothing-ai/analyze`, `/predict`, `/jobs`, and `clothing_jobs`; wildcard `*.onrender.com` CORS/OAuth allowlists and `localhost:` prefix bug; missing security headers | Created `url_safety.py` rejecting internal/link-local/loopback/metadata IPs & non-HTTP schemes; wired into routes and RQ jobs; removed `allow_origin_regex`, fixed `urlsplit` host + numeric port validation, added `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy` | [url_safety.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/core/url_safety.py), [clothing_ai.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/api/routes/clothing_ai.py), [clothing_jobs.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/jobs/clothing_jobs.py), [main.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/main.py), [google_oauth_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/google_oauth_service.py), [google_calendar_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/google_calendar_service.py) |
| **Batch, Redis & RQ** | Failed duplicate/corrupt batch upload items mis-indented inside `else:`; retry overwrote `sequence_order`; >15s auto-heal re-triggered active batch items; sync `Retry` passed to `redis.asyncio`; no Redis fail-cooldown; ZSET member timestamp collisions; `with_scheduler=False` | Unindented failure `ClothingAnalysis` persistence; preserved original `sequence_order` on retry; raised batch auto-heal threshold to 120s; split async/sync Redis `Retry`, added 30s fail-cooldown & loop-safe `close_redis()`; added UUID suffix to rate-limiter ZSET member; rate-limited `/upload`, `/batch-upload`, `/gap-analysis/refresh`, `/gap-analysis/ask`; bounded fallback threads (`BoundedSemaphore(4)`); enabled `with_scheduler=True` in `worker.py` | [clothing.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/api/routes/clothing.py), [redis.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/core/redis.py), [rate_limiter.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/core/rate_limiter.py), [worker.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/worker.py), [job_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/job_service.py) |
| **Planner & RAG** | `get_or_generate_plan` skipped `wardrobe_fingerprint`; `list_history(limit=20)` lacked 7-day window; Phase 2 beam lacked future preserved days; `regenerate_day` clobbered daily cache (and returned non-ORM `SimpleNamespace` on `persist_recommendations=False`); `GroqLLMAdapter` retried 4×25s on HTTP 4xx; `WardrobeGapService._CACHE` ignored metadata edits; DB fields not sanitized in RAG prompt | Enforced fingerprint check; switched to `get_recent_history_window(window_days=7)`; pre-seeded preserved days into beam; persisted new `Outfit` row cleanly in `regenerate_day` with `persist_recommendations=False`; fast failover on Groq non-404; added dimension/lexical checks & auto-DB-sync in `VectorRepository`; sanitized wardrobe strings in `RAGOrchestrator`; keyed `_CACHE` by metadata signature | [weekly_planner_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/weekly_planner_service.py), [recommendation_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/recommendation_service.py), [llm_provider.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/ai/llm_provider.py), [vector_repository.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/ai/vector_repository.py), [rag_orchestrator.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/ai/rag_orchestrator.py), [wardrobe_gap_service.py](file:///c:/Users/user%202/Desktop/ai-wardrobe/backend/app/services/wardrobe_gap_service.py) |
| **Frontend & Infra** | Dead page imports (`Explore`, `Saved`, `Inbox`, `CommunityDetail`) in `App.tsx`; unhandled refresh failure in `Notifications.tsx`; missing `--proxy-headers` in `render.yaml` | Removed 4 unused page imports while keeping `<Navigate>` routes intact; added `try/catch` error state + Retry UI in `Notifications.tsx`; added `--proxy-headers` to `render.yaml` | [App.tsx](file:///c:/Users/user%202/Desktop/ai-wardrobe/frontend/src/App.tsx), [Notifications.tsx](file:///c:/Users/user%202/Desktop/ai-wardrobe/frontend/src/pages/Notifications.tsx), [render.yaml](file:///c:/Users/user%202/Desktop/ai-wardrobe/render.yaml) |
