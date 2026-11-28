# 02_RECOMMENDATION_CODE_MAP.md

# TailorBird Recommendation System — Code Map (Forensic)

Every recommendation implementation discovered, with exact file paths, class names, function names, and line numbers.

---

## 1. Implementation A: Main Recommendation Engine (ACTIVE — PRIMARY)

**File:** `backend/app/services/recommendation_service.py`  
**Class:** `RecommendationService` (line 634)  
**Key Method:** `generate_recommendations()` (line 647) — 3,903 lines total  
**Status:** ACTIVE — Primary recommendation path used at runtime.

**Sub-methods:**
- `_build_readonly_outfit_dto()` (line 31)
- `_build_readonly_recommendation_dto()` (line 60)
- `_analyze_recommendation_history()` (line 160) — 7-day history analysis before ranking
- `classify_garment()` (line 289) — Wardrobe item archetype classification
- `get_garment_formality()` (line 367) — Formality score (0.0-1.0)
- `is_garment_eligible_for_occasion()` (line 428) — HARD occasion constraint BEFORE ranking
- `score_garment_for_occasion()` (line 548) — Occasion-alignment score (0.05-0.99)
- `_score_candidate_deterministic()` (line 2641) — Deterministic scoring: Occasion 25% + Category 20% + Color 20% + Style 15% + Formality 10% + Season 5% + Pref/Rotation 5%
- `_compute_occasion_score()` (line 2750)
- `_generate_archetype_candidates()` (line 2378) — Outfit combinations by archetype
- `_validate_complete_outfit()` (line 2328)
- `_passes_occasion_hard_filter()` (line 2564)

**API Routes** (`backend/app/api/routes/recommendations.py`):
- `POST /generate` (line 31) → `service.generate_recommendations()`
- `POST /generate-async` (line 87) → RQ enqueue → `process_daily_recommendation_job()`
- `GET /active` (line 266) → `service.get_active_recommendation()`
- `GET /daily-fit` (line 312) → `service.generate_daily_fit()`
- `POST /feedback` (line 337) → `FeedbackService.process_feedback()`
- `POST /{id}/wear` (line 383) → `service.mark_outfit_as_worn()`
- `POST /{id}/accept` (line 451) → `service.accept_recommendation()`

---

## 2. Implementation B: Weekly Planner (ACTIVE — SECONDARY)

**File:** `backend/app/services/weekly_planner_service.py`  
**Class:** `WeeklyPlannerService` (line 35)

**Key Methods:**
- `get_or_generate_plan()` (line 215) — Database-first, generates if missing
- `generate_weekly_plan()` (line 248) — Beam search (beam_width=4) over 7 days
- `regenerate_day()` (line 765) — Regenerates individual day
- `update_day_outfit()` (line 867) — Manual override of day outfit

**Flow:** For each of 7 days:
1. Resolve occasion context (calendar sentiment or daily routine)
2. Generate up to 5 candidates per day via `RecommendationService.generate_recommendations()`
3. Beam search (beam_width=4) selecting best combination across all 7 days
4. Apply rotation policy via `evaluate_candidate_rotation()`
5. Persist in single atomic transaction

---

## 3. Implementation C: ExtraTrees Ranker (ACTIVE — OPTIONAL ML SCORING)

**File:** `backend/app/services/extratrees_ranker_service.py`  
**Class:** `ExtraTreesRankerService` (line 141)  
**Singleton:** `extratrees_ranker_service` (line 467)

**Key Methods:**
- `load()` (line 220) — Loads `recommendation_model.joblib` (~15.3s cold load)
- `predict_candidate_scores()` (line 415) — Batch-predict candidate scores
- `_build_candidate_row()` (line 350) — Builds 21 categorical + 1 numeric feature row
- `prepare_features()` (line 126) — Exact replica of `tailorbird_recommendation_system/src/features.py`

**Feature Schema (22 columns):** Categorical: top/bottom/footwear/outerwear (article_type, season, usage, color, pattern each), occasion, season, weather, preferred_style, comfort_preference. Numeric: has_outerwear.

**Model source:** `tailorbird_recommendation_system/models/recommendation_model.joblib`  
**Training:** 100,000 synthetic outfits, R²=0.5832 on synthetic targets

---

## 4. Implementation D: 3-Ranker HistGradientBoosting System (INACTIVE — MODELS NOT ON DISK)

**File:** `backend/app/services/recommendation_ml_service.py`  
**Class:** `RecommendationMLService` (line 239)

**Rankers (none found on disk — graceful fallback):**
1. Outfit Ranker: `tailorbird_outfit_ranker.joblib` (43 features)
2. Complement Ranker: `tailorbird_complement_ranker.joblib` (36 features)
3. Product Ranker: `tailorbird_product_ranker.joblib` (35 features)

**Expected model directory:** `recommendation_engine/models/` — DELETED (per git status)  
**Fallback:** Deterministic scoring when models unavailable

**Called from:** `predict_outfit_scores()`, `predict_complement_scores()`, `predict_product_scores()`

---

## 5. Implementation E: Daily Suggestions Enrichment (ACTIVE — ENRICHMENT LAYER)

**File:** `backend/app/services/daily_suggestions_service.py`  
**Class:** `DailySuggestionsService` (line 45)

**Key Methods:**
- `recommend_complements()` (line 73) — Complement ranking (ML or deterministic fallback)
- `generate_weather_essentials()` (line 285) — Weather-aware optional essentials
- `get_contextual_gaps_and_products()` (line 443) — Wardrobe gaps and product discovery

**Scoring:** ML score (0.65) + deterministic score (0.35) + ownership bonus (0.06)

**Called from:** `recommendation_service.py` — enrichment after primary recommendation

---

## 6. Implementation F: Rotation Policy (ACTIVE — REPETITION CONTROL)

**File:** `backend/app/services/rotation_policy_service.py`

**Key Functions:**
- `compute_outfit_fingerprint()` (line 27) — Order-independent outfit fingerprint
- `compute_main_garments_fingerprint()` (line 39) — Main garments only fingerprint
- `classify_rotation_role()` (line 52) — Role: primary_top, primary_bottom, one_piece, reusable_layer, footwear, accessory
- `is_small_wardrobe()` (line 94) — Wardrobes with <=2 tops or <=2 bottoms
- `evaluate_candidate_rotation()` (line 102) — Temporal wearability & repetition evaluation

**Default Policy:** primary_top/bottom/one_piece: avoid consecutive, 2-day cooldown. reusable_layer/footwear/accessory: no cooldown.

---

## 7. Unsupported / Deleted Implementations

Per git status: `recommendation_engine/` directory deleted (HistGradientBoosting rankers, taxonomy CSVs, training scripts). The `RecommendationMLService` references `recommendation_engine/models/` but artifacts are absent — graceful fallback to deterministic scoring.

---

## 8. Unused / Duplicated Code Paths

| Issue | Location | Details |
|-------|----------|---------|
| Dual daily suggestion caching | `suggestion_cache_repository.py` | PostgreSQL table OR JSONB fallback in `learned_preferences.weather_scores` |
| Two ML scoring systems | `extratrees_ranker_service.py` + `recommendation_ml_service.py` | ExtraTrees (synthetic, 22 features) vs 3-ranker HistGradientBoosting (not on disk) |
| Daily fit legacy endpoint | `recommendations.py` line 312 | `GET /daily-fit` — separate from main `generate_recommendations()` |
| Async + sync recommendation | `recommendations.py` lines 31-164 | Both POST /generate and POST /generate-async exist |
| `model_diagnostics` on every rec | `recommendation_service.py` line 156 | `get_all_models_status()` called even when ML not used |
- `POST /{id}/dismiss` (line 470) → `service.dismiss_recommendation()`