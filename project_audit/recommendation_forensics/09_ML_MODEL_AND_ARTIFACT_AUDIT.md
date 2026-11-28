# 09_ML_MODEL_AND_ARTIFACT_AUDIT.md

# TailorBird ML Model & Artifact Audit — Forensic Report

**Source:** `tailorbird_recommendation_system/`, `backend/app/services/extratrees_ranker_service.py`, `backend/app/services/recommendation_ml_service.py`, `backend/app/worker.py`

---

## 1. Model Inventory

| Artifact | Path | Size | Format | Status |
|----------|------|------|--------|--------|
| ExtraTrees Outfit Ranker | `tailorbird_recommendation_system/models/recommendation_model.joblib` | 220 MB | Scikit-learn Pipeline | LOADED lazily |
| ExtraTrees Metadata | `tailorbird_recommendation_system/models/model_metadata.json` | 184 B | JSON | Present |
| Evaluation Report | `tailorbird_recommendation_system/reports/evaluation.json` | 306 B | JSON | Present |
| Feature Importance | `tailorbird_recommendation_system/reports/feature_importance.csv` | 9 KB | CSV | Present |
| Synthetic Training Data | `tailorbird_recommendation_system/data/synthetic_outfits.csv` | 21 MB | CSV | 100,000 rows |
| EfficientNet-B0 | `backend/artifacts/best_model.pt` | 17.8 MB | PyTorch | Active |
| Segmentation | `backend/ai_models/u2netp.onnx` | 4.6 MB | ONNX | Active |
| HistGradientBoosting Rankers | `recommendation_engine/models/*.joblib` | NOT PRESENT | — | Deleted |

---


**Feature schema** (`features.py`):
```
Categorical (21): top_article_type, top_season, top_usage, top_color, top_pattern,
  bottom_article_type, bottom_season, bottom_usage, bottom_color, bottom_pattern,
  footwear_article_type, footwear_season, footwear_usage, footwear_color, footwear_pattern,
  outerwear_article_type, outerwear_season, outerwear_usage, outerwear_color, outerwear_pattern,
  occasion, season, weather, preferred_style, comfort_preference
Numeric (1): has_outerwear

Usage labels: Casual, Ethnic, Formal, Party, Sports, Smart Casual
Seasons: All Seasons, Summer, Winter, Spring, Autumn, Unknown
Weather: Hot, Mild, Cold, Rainy
Styles: Minimal, Classic, Streetwear, Traditional, Sporty, Experimental
Comfort: Comfort, Balanced, Style
```
## 2. ExtraTrees Model Details

**Metadata** (`model_metadata.json`):
- model_type: ExtraTreesRegressor
- target: "synthetic heuristic outfit score"
- feature_version: "1.0"
- synthetic_training_data: true
- training_rows: 70000

**Evaluation** (`evaluation.json`):
- test_rows: 15000, validation_rows: 15000
- MAE: 0.0419, RMSE: 0.0529, R²: 0.5832, NDCG@10: 0.8403
- Warning: "These metrics measure imitation of synthetic heuristic labels, not real-world user satisfaction."

**Training** (`train.py`):
- Algorithm: ExtraTreesRegressor(n_estimators=220, min_samples_leaf=2, max_features=0.9)
- Pipeline: ColumnTransformer (OneHotEncoder + SimpleImputer) + ExtraTreesRegressor
- Split: 70/15/15 train/validation/test (random_state=42)
- Target: target_score (synthetic heuristic label, range 0-1)

---

## 3. Integration Status

**Is the ExtraTrees model integrated into the backend?** YES, but as an OPTIONAL scoring layer.

**Integration path:**
1. `backend/app/services/extratrees_ranker_service.py` — `ExtraTreesRankerService` singleton
2. `backend/app/services/recommendation_service.py` — calls `extratrees_ranker_service.predict_candidate_scores()` optionally after deterministic scoring
3. `backend/app/worker.py` — preloads model at startup via `model_manager.load_recommendation_model()`
4. Cold load time: ~15.3 seconds (220 MB joblib deserialization)
5. Inference time: ~22.87 ms for 3 candidates

**Is it used by daily recommendations?** Optionally — the deterministic scoring is primary, ExtraTrees is an additional scoring layer.

**Is it used by weekly recommendations?** Not directly — weekly planner uses `RecommendationService.generate_recommendations()` which uses deterministic scoring. ExtraTrees is not called in the weekly planner code path.

**Is it actually loaded at runtime?** Lazily — `extratrees_ranker_service.load()` is called on first `predict_candidate_scores()` invocation. If load fails, graceful fallback to rule-based scoring.

---

## 4. 3-Ranker HistGradientBoosting System (INACTIVE)

**File:** `backend/app/services/recommendation_ml_service.py`

**Expected models** (NOT on disk — deleted per git status):
1. `tailorbird_outfit_ranker.joblib` — 43 features
2. `tailorbird_complement_ranker.joblib` — 36 features
3. `tailorbird_product_ranker.joblib` — 35 features

**Expected directory:** `recommendation_engine/models/` — DOES NOT EXIST

**Fallback:** `RecommendationMLService.load_ranker()` returns False with error message; `predict_outfit_scores()` returns None when model not loaded; deterministic scoring used instead.

---

## 5. Model Training Audit

**Training dataset:** `synthetic_outfits.csv` — 100,000 synthetic outfit candidates

**Target variable:** `target_score` — synthetic heuristic outfit score (NOT real user feedback)

**Split:** 70/15/15 train/validation/test (random_state=42)

**Train rows:** 70,000 | **Validation rows:** 15,000 | **Test rows:** 15,000

**Metrics against synthetic labels:**
- MAE: 0.0419 | RMSE: 0.0529 | R²: 0.5832 | NDCG@10: 0.8403

**Critical limitation:** These metrics measure imitation of synthetic heuristic labels, NOT real-world user satisfaction. The model cannot provide real user personalization because:
1. Training targets are heuristic-generated, not derived from user interactions
2. No real user feedback in training data
3. No cross-user patterns (collaborative filtering)
4. No temporal patterns (time-aware ranking)

---

## 6. Feature Compatibility — Standalone Model vs Backend

**Standalone model features** (from `tailorbird_recommendation_system/src/features.py`):
- top/bottom/footwear/outerwear: article_type, season, usage, color, pattern
- Context: occasion, season, weather, preferred_style, comfort_preference
- Numeric: has_outerwear

**Backend implementation** (`extratrees_ranker_service.py`):
- Exact replica of `prepare_features()` from standalone `features.py`
- Same `CATEGORICAL_COLUMNS` and `NUMERIC_COLUMNS`
- Same `USAGE_LABELS` expansion into binary columns
- Feature schema version "1.0"

**Compatibility:** ✅ Feature schemas match exactly.

**Mapping differences:** Backend adds `_map_article_type()`, `_map_season()`, `_map_usages()`, `_map_occasion_label()`, `_map_weather_label()` to convert database Clothing objects to the model's expected feature vocabulary.

---

## 7. Synthetic Target Score — Real User Personalization?

**NO.** The synthetic target score CANNOT provide real user personalization because:

1. **No user signal:** Training targets are heuristic-generated from synthetic data, not derived from user interactions (likes, saves, wears, rejects)
2. **No cross-user learning:** Cannot learn that User A prefers User B's style
3. **No temporal adaptation:** Cannot learn that preferences change over time
4. **No context-outcome pairing:** Cannot learn that a specific outfit in a specific context led to a positive outcome
5. **R² = 0.5832:** Even against synthetic labels, the model explains only ~58% of variance

**What the model CAN do:** Predict outfit compatibility scores based on garment attributes and context — useful as a scoring signal, not as a personalization model.

**What is needed for real personalization:** Real user feedback data (currently only 5 feedback records, 0 wear events).