"""Lightweight scoring helpers for trained TailorBird ranker bundles.

Callers must construct candidate feature rows using the same feature names and
normalization conventions recorded in each model bundle. Apply hard eligibility
filters before calling these scorers.
"""
from pathlib import Path
import joblib
import pandas as pd

MODEL_FILES={
    'outfit':'tailorbird_outfit_ranker.joblib',
    'product':'tailorbird_product_ranker.joblib',
    'complement':'tailorbird_complement_ranker.joblib',
}

def load_ranker(kind: str, model_dir='models'):
    if kind not in MODEL_FILES:
        raise ValueError(f"kind must be one of {sorted(MODEL_FILES)}")
    path=Path(model_dir)/MODEL_FILES[kind]
    bundle=joblib.load(path)
    if bundle.get('ranker_kind') != kind:
        raise ValueError(f"Expected {kind} ranker, found {bundle.get('ranker_kind')}")
    return bundle

def score_candidates(candidates: pd.DataFrame, bundle: dict, top_k: int=10) -> pd.DataFrame:
    """Return candidates sorted by predicted synthetic preference/compatibility score."""
    if top_k < 1:
        raise ValueError('top_k must be >= 1')
    features=bundle['features']
    missing=[c for c in features if c not in candidates.columns]
    if missing:
        raise ValueError(f'Missing model feature columns: {missing}')
    result=candidates.copy()
    result['predicted_score']=bundle['model'].predict(result[features])
    result['predicted_score']=result['predicted_score'].clip(0,1)
    return result.sort_values('predicted_score',ascending=False).head(top_k).reset_index(drop=True)

if __name__=='__main__':
    print('Import load_ranker(kind) and score_candidates(candidates, bundle, top_k).')
