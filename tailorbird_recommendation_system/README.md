# TailorBird Recommendation System — Synthetic Bootstrap v1

A standalone, reproducible recommendation-model training project. It generates 100,000 **synthetic outfit-candidate examples**, trains a ranking-score regressor, evaluates it, and exposes a small inference API.

## Important scope

The supplied item shape is an **individual garment**:

```json
{
  "article_type": "Shirt",
  "season": "All Seasons",
  "usage": ["Casual", "Smart Casual", "Formal"],
  "color": "White",
  "pattern": "Solid"
}
```

A recommendation model needs examples of multiple garments assembled into candidate outfits plus context (occasion, season/weather context, etc.). Therefore this project generates candidate outfits from synthetic garment records. It does **not** claim to train on real users, real wardrobes, or observed outfit preferences.

The synthetic target score is produced by transparent heuristic rules. A trained model can learn to approximate those rules, but high test metrics only show that it learned the synthetic generator. They do not prove real-world fashion quality. Keep deterministic eligibility and compatibility rules in production; evaluate any ML reranker against real user feedback before relying on it.

## Features

- Canonical `season`: `All Seasons`, `Summer`, `Winter`, `Spring`, `Autumn`, `Unknown`.
- Canonical multi-value `usage`: `Casual`, `Ethnic`, `Formal`, `Party`, `Sports`, `Smart Casual`.
- Garment attributes: article type, season, usage, color, pattern.
- No clothing-level gender or age-group features.
- Synthetic outfit candidates with top, bottom, footwear, optional outerwear, and context.
- 100,000 rows by default, reproducible seed.
- Train/validation/test split, one-hot encoding, HistGradientBoosting-compatible dense pipeline via ExtraTreesRegressor.
- Metrics: MAE, RMSE, R²; ranking NDCG@K and pairwise ordering accuracy.
- Inference ranks valid candidate outfits from caller-provided candidate combinations.

## Install

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
```

## Generate 100,000 synthetic examples

```bash
python -m src.generate_data --rows 100000 --seed 42
```

Creates:
- `data/synthetic_outfits.csv`
- `data/dataset_metadata.json`

## Train and evaluate

```bash
python -m src.train --data data/synthetic_outfits.csv
```

Creates:
- `models/recommendation_model.joblib`
- `models/model_metadata.json`
- `reports/evaluation.json`
- `reports/feature_importance.csv`

## Run inference

```bash
python -m src.demo
```

Or use the Python API:

```python
from src.recommender import OutfitRanker

ranker = OutfitRanker("models/recommendation_model.joblib")
ranked = ranker.rank_candidates(candidate_outfits, context)
```

Candidate shape:

```python
candidate_outfits = [
    {
        "top": {
            "article_type": "Shirt",
            "season": "All Seasons",
            "usage": ["Casual", "Smart Casual", "Formal"],
            "color": "White",
            "pattern": "Solid"
        },
        "bottom": {
            "article_type": "Trousers",
            "season": "All Seasons",
            "usage": ["Formal", "Smart Casual"],
            "color": "Navy",
            "pattern": "Solid"
        },
        "footwear": {
            "article_type": "Loafers",
            "season": "All Seasons",
            "usage": ["Formal", "Smart Casual"],
            "color": "Brown",
            "pattern": "Solid"
        },
        "outerwear": None
    }
]
context = {
    "occasion": "Smart Casual",
    "season": "Autumn",
    "weather": "Mild",
    "preferred_style": "Minimal",
    "preferred_colors": ["Neutral", "Earthy"],
    "disliked_colors": [],
    "comfort_preference": "Balanced"
}
```

## Dataset columns

Each row represents one outfit candidate and contains:
- item attributes for top, bottom, footwear, optional outerwear;
- context: occasion, season, weather, style preference, comfort preference;
- engineered compatibility features;
- `target_score` in [0, 1], generated from transparent synthetic rules.

`target_score` is not a human rating. The data generator is the source of the target.

## Model design

The baseline uses `ExtraTreesRegressor` inside a preprocessing pipeline. It is chosen as a robust tabular baseline, not as a claim that it is the best possible production ranker. The model predicts a candidate score; the caller sorts candidates by predicted score.

## Production integration guidance

When integrating with TailorBird:
1. Use actual authenticated user's wardrobe rows as candidate source.
2. Keep all hard eligibility checks outside the ML model.
3. Use the same canonical taxonomy and provenance fields.
4. Preserve the existing colour harmony matrix as the authoritative colour source; replace the synthetic colour heuristic in production feature engineering with that service.
5. Use actual occasion, user preferences, and weather from existing services.
6. Store only recommendation metadata and stable item IDs in the database; do not place image bytes in Redis jobs.
7. Log impressions only after the frontend successfully displays recommendations.
8. Keep generated recommendations separate from confirmed wear events.
9. Evaluate with real-user feedback and temporal/user-separated validation before enabling ML reranking.
10. Never treat missing feedback as a negative label.

## Limitations

- Synthetic labels are heuristic labels.
- Synthetic users/items do not represent real user distributions.
- The model does not infer fabric, fit, brand, price, warmth, or care instructions.
- Season and usage suitability can be uncertain; unknown values remain unknown.
- Multi-use `usage` is supported, but the model's original EfficientNet checkpoint predicts one usage class. Additional usages should come from user confirmation or validated rules.
- This project does not alter your existing TailorBird repository or database.
