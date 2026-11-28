# TailorBird — API & Security Audit Report

**OpenAPI Surface:** **197 paths / 225 operations** across 26 mounted routers (`ENABLE_COMMUNITIES=False`, `ENABLE_MESSAGES=False`, `ENABLE_EXPLORE=False` intentionally unmounted)  
**Security Middleware:** CORS strict explicit allowlist (no wildcard `*.onrender.com` regex), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `X-Process-Time-Ms` slow-request logging (`>= 500 ms`).

---

## 1. Endpoint Domain Inventory (225 Operations)

| Domain Tag | Operations | Auth Posture | Notes / Hardening Status |
|---|---|---|---|
| **Admin Authentication** | 3 | `login`/`logout` public; `/me` requires `get_current_admin_user` | Hardened: fail-closed in `production` when `ADMIN_PASSWORD` unset (`HTTP 503`), `hmac.compare_digest`, generic `"admin"` alias removed, bounded login throttle (`2048` keys) |
| **Admin Dashboard & Training & Models** | 20 | All require `get_current_admin_user` |Verified admin-only role enforcement |
| **Model Learning** | 14 | Authenticated user for personal review/dataset/training; `promote`/`reject`/`rollback` locked to `get_current_admin_user` | Fixed privilege escalation where regular users could promote/rollback global checkpoints |
| **Auth (`/api/v1/auth/*`)** | 11 | `login`, `register`, Google OAuth callbacks public; `/me`, `/logout`, `/google/status|unlink|login` authenticated | Hardened: `register` reserves `ADMIN_USERNAME`, `admin`, `*@tailorbird.internal` (`HTTP 403`); issues explicit `role="user"` JWT; strict `urlsplit` host + numeric port validation on OAuth origins |
| **Users (`/api/v1/users/*`)** | 14 | All `/me/*` & avatar/profile mutations require `get_current_user`; `/{username}` & `/search` optional viewer | Hardened: `/{username}` returns `PublicUserResponse` omitting private `email` unless `viewer_id == user.id`; external `http*` avatar URLs rejected |
| **Clothing (`/api/v1/clothing/*`)** | 24 | Public metadata (`/attribute-options`, `/occasions`); all item, batch, image, and mutation routes require `get_current_user` | Hardened: `/image/original|processed|thumbnail` switched from optional auth to `get_current_user` + strict owner check + `Cache-Control: private`; `/upload` & `/batch-upload` rate-limited; fixed failure persistence indentation & retry `sequence_order` |
| **Wardrobe (`/api/v1/wardrobe/*`)** | 13 | All require `get_current_user` | Strict `Clothing.user_id == current_user.id` isolation (`GET /wardrobe` live latency `1748.72 ms` for 44 items) |
| **Wardrobe Gap & RAG (`/api/v1/wardrobe/gap-analysis*`, `shopping-*`, `knowledge/sources`)** | 9 | All require `get_current_user` | Hardened: added `RateLimit` (`20/60s` on `/gap-analysis/ask`, `15/60s` on `/gap-analysis/refresh`); `PromptSecurityGuard` + sanitized DB wardrobe fields |
| **Clothing AI (`/api/v1/clothing-ai/*`)** | 5 | All require `get_current_user` + `RateLimit` | Hardened: added SSRF URL validator (`url_safety.py`) on `/analyze`, `/predict`, `/jobs`; added owner verification on `clothing_id` in `/jobs` |
| **Recommendations (`/api/v1/recommendations/*`)** | 15 | `/taxonomy` public; all generation, feedback, accept/dismiss/wear require `get_current_user` | Enforces 7-day history avoidance window & user isolation |
| **Planner (`/api/v1/planner/*`)** | 7 | All require `get_current_user` | Fixed `regenerate_day` `SimpleNamespace` persistence bug, wardrobe fingerprint check, 7-day history window & Phase 2 beam pre-seeding |
| **Outfits (`/api/v1/outfits/*`)** | 7 | All require `get_current_user` | Fixed `TypeError` (`get_outfit(outfit_id, user_id)`) on `PATCH` / `DELETE` and scoped `OutfitRepository.update` clothing query to `outfit.user_id` |
| **Calendar (`/api/v1/calendar/*`)** | 15 | OAuth callback public (HMAC state); all event & Google sync routes require `get_current_user` | Reuses strict `is_allowed_frontend_origin` host check |
| **Media (`/api/v1/media/*`)** | 9 | Upload/sign/delete require `get_current_user`; `/signed-url` enforces asset-type privacy | Private `wardrobe` assets require owner (`401`/`403`) |
| **Social (`posts`, `comments`, `social`, `saved`, `notifications`, `moments`, `polls`)** | 37 | Authenticated (`get_current_user`) | Active feed, moments, polls, follow & notification routes |
| **Occasion Vault & Laundry (`vault`, `laundry_and_wear`)** | 12 | All require `get_current_user` | Multi-occasion readiness & simulated laundry state |
| **Health, Weather & Root** | 10 | Public (`/`, `/health`, `/ready`, `/health/db`, `/health/redis`, `/api/v1/health*`, `/api/v1/weather/current`) | `/ready` exposes component status (`database`, `redis`, `ai_model`, `recommendation_models`, `background_worker`) without leaking local filesystem paths or credentials |

---

## 2. Security Verification Matrix (`test_security_and_hardening_audit.py` — 7/7 Passed)

| Check | Outcome | Verified Behavior |
|---|---|---|
| Security headers & origin validation | **PASS** | `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy` present; `http://localhost:5173.attacker.com` & `https://attacker.onrender.com` rejected |
| Admin registration & production fail-closed | **PASS** | `/auth/register` rejects `admin` and `*@tailorbird.internal` (`403`); prod missing `ADMIN_PASSWORD` returns `503`; generic `"admin"` alias fails (`401`) |
| Global model checkpoint RBAC | **PASS** | Regular user receives `403` on `/model-learning/versions/*/promote`, `/reject`, and `/rollback` |
| SSRF & `/clothing-ai/jobs` IDOR | **PASS** | `169.254.169.254`, `127.0.0.1`, `localhost`, `10.0.0.1`, `file://`, userinfo URLs rejected (`400`); foreign `clothing_id` returns `403` |
| Private garment images & public profile email | **PASS** | Anonymous `/image/original|thumbnail` -> `401`; non-owner `/image/processed` -> `403`; `GET /users/{username}` masks `email` for anonymous/non-owner (`None`) and preserves `email` for owner |
| Outfit & batch ownership | **PASS** | Foreign `PATCH`/`DELETE /outfits/{id}` -> `403`; foreign clothing IDs stripped on update; unauthorized `retry_failed_items`/`cancel_batch` raises `PermissionError` before DB mutation |
| Wardrobe gap metadata cache invalidation | **PASS** | Editing item category/color without changing item count invalidates `_CACHE` |
