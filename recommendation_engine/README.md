# TailorBird Personalization Recommendation Dataset v1.0

A reproducible synthetic training package for TailorBird's three-ranker recommendation architecture.

## Generated assets

| Asset | Size / count | Purpose |
|---|---:|---|
| `data/generated/users.csv.gz` | 20,000 users | User profiles sampled from the supplied 500-row profile dataset, with unique IDs and modest multi-select variation |
| `data/generated/products.csv.gz` | 2,340 synthetic SKUs | Catalogue with all 142 exact `articleType` labels from the supplied `class_mappings.json` |
| `data/generated/outfit_interactions.csv.gz` | 200,000 rows | Outfit preference ranker |
| `data/generated/product_interactions.csv.gz` | 150,000 rows | Individual product preference ranker; all 142 article types represented |
| `data/generated/complement_interactions.csv.gz` | 150,000 rows | Outfit-to-complement compatibility ranker |
| `taxonomy/article_type_mapping.csv` | 142 rows | Exact article type plus operational recommendation role |
| `taxonomy/compatibility_rules.json` | rules | Candidate eligibility and compatibility rules |

Total: **500,000 interactions**. Each interaction table is organized into five-candidate recommendation sessions. The three tables share one user-disjoint partition: 16,000 train users, 2,000 validation users, and 2,000 test users.

## Source fidelity and interpretation

- `data/source/synthetic_users.csv` and `feature_source_mapping.csv` are from the supplied recommendation-engine ZIP. The original 24 profile fields (plus `synthetic_user_id`) are preserved in `users.csv.gz`.
- `data/source/synthetic_outfit_preferences.csv` is the original 55-column outfit schema. All 55 columns are present in `outfit_interactions.csv.gz`; additional product IDs, session IDs and expanded product attributes are added.
- `data/source/class_mappings.json` is copied from the supplied model class mapping. Its 142 `articleType` class labels are preserved exactly in the product catalogue and product-interaction dataset.
- The supplied mapping defines separate vocabularies for article type, master category and subcategory; it does **not** itself define a complete article-type-to-role compatibility map. `taxonomy/article_type_mapping.csv` adds a proposed, manually assigned operational role mapping for this recommendation project. Review this mapping before production use.
- Synthetic catalogue items, IDs, prices, brands, styles and labels are generated examples, not real retail inventory.

## Architecture

1. **Outfit ranker** — ranks complete outfit candidates against profile preferences, fit, colour affinity, comfort, occasion and formality.
2. **Product ranker** — ranks individual catalogue products against user preferences, category interest, budget, novelty and usage context.
3. **Complement ranker** — ranks a candidate product in the context of one selected outfit and occasion. Its candidate pool is restricted to the complement roles in `compatibility_rules.json` (accessories and selected contextual personal-care products). It does not use all 142 types as outfit complements.

All three models use `HistGradientBoostingRegressor` as a baseline and save a scikit-learn/joblib pipeline.

## Reproduce the data

Run from this repository root with Python 3.10+:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python src/data_generation/generate_all.py \
  --source-users data/source/synthetic_users.csv \
  --class-mappings data/source/class_mappings.json \
  --out-dir data/generated \
  --report-dir data/reports \
  --users 20000 \
  --seed 20261125

python src/data_generation/split_users.py \
  --data-dir data/generated \
  --seed 20261125

python src/evaluation/validate_dataset.py
```

The generator uses fixed seeds and the original supplied profile file. The split script creates one shared user-level split and writes the same split assignment to every interaction dataset. Interaction counts must be divisible by five because each recommendation session contains five candidates.

## Train the three rankers

```bash
python src/training/train_all.py
```

Or train individually:

```bash
python src/training/train_ranker.py --kind outfit
python src/training/train_ranker.py --kind product
python src/training/train_ranker.py --kind complement
```

Outputs are written to `models/`:

- `tailorbird_outfit_ranker.joblib` and `.json`
- `tailorbird_product_ranker.joblib` and `.json`
- `tailorbird_complement_ranker.joblib` and `.json`

For a quick smoke test, use `--max-rows 1000 --max-iter 5`. This samples complete five-candidate sessions. Do not use smoke-test models for production.

The training script reports MAE/RMSE/R² for validation and test data, plus NDCG@5/10, Recall@5/10 and Hit Rate@5 grouped by `recommendation_session_id`. The validation split is reserved for model selection; the test split is held out. `src/inference/recommendation_service.py` provides `load_ranker()` and `score_candidates()` helpers; callers must apply hard eligibility rules and build feature rows matching the selected ranker's recorded schema before scoring.

## Important limitations

- All target scores and relevance labels are generated by transparent heuristics plus controlled noise. They are **not observed customer preferences**, purchases, clicks or human fashion judgments.
- The 20,000 user profiles are resampled from the supplied 500 synthetic source profiles with unique IDs and modest multi-select perturbations. They are not 20,000 independently collected or independently authored people.
- Synthetic metrics measure agreement with the generator's rules. They do not establish real-world recommendation quality.
- `nan` class values represent unknown/missing classifier output and must not be interpreted as a real preference.
- The image classifier is not retrained by this package. The package preserves its class mapping and the supplied production-model metadata as integration references.
- The operational role taxonomy and compatibility rules are a first-pass proposal. Validate them against real catalogue metadata, user feedback, regional fashion context and product policy before deployment.

## Validation

`data/reports/validation_report.json` records the automated checks. Expected checks include:

- 20,000 unique user IDs.
- All 142 article types in the product catalogue.
- All 142 article types in individual product interactions.
- Exactly 500,000 interactions (200k / 150k / 150k).
- All 55 original outfit schema columns preserved.
- Five candidates per recommendation session, with one user per session.
- User-disjoint train/validation/test splits.
- Complement candidate roles restricted to accessory and selected personal-care roles.
