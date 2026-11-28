import pandas as pd

CATEGORICAL = [
    "top_article_type","top_season","top_usage","top_color","top_pattern",
    "bottom_article_type","bottom_season","bottom_usage","bottom_color","bottom_pattern",
    "footwear_article_type","footwear_season","footwear_usage","footwear_color","footwear_pattern",
    "outerwear_article_type","outerwear_season","outerwear_usage","outerwear_color","outerwear_pattern",
    "occasion","season","weather","preferred_style","comfort_preference"
]
NUMERIC = ["has_outerwear"]

def prepare_features(df):
    X=df[CATEGORICAL+NUMERIC].copy()
    # Expand multi-label usage strings into deterministic binary columns.
    for role in ("top","bottom","footwear","outerwear"):
        col=f"{role}_usage"
        vals=X[col].fillna("")
        for usage in ["Casual","Ethnic","Formal","Party","Sports","Smart Casual"]:
            X[f"{role}_usage_{usage}"]=vals.apply(lambda x: int(usage in x.split("|")))
        X=X.drop(columns=[col])
    return X

def feature_columns():
    return CATEGORICAL, NUMERIC
