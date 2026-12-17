import argparse, json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from .features import prepare_features

def ndcg_at_k(y_true, y_pred, k=10):
    order=np.argsort(y_pred)[::-1][:k]
    ideal=np.argsort(y_true)[::-1][:k]
    gains=(2**np.asarray(y_true)[order]-1)
    discounts=np.log2(np.arange(2,len(order)+2))
    dcg=np.sum(gains/discounts)
    ig=(2**np.asarray(y_true)[ideal]-1)
    idcg=np.sum(ig/discounts)
    return float(dcg/idcg) if idcg else 0.0

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data",default="data/synthetic_outfits.csv")
    ap.add_argument("--model-out",default="models/recommendation_model.joblib")
    args=ap.parse_args()
    df=pd.read_csv(args.data)
    Path(args.model_out).parent.mkdir(parents=True, exist_ok=True)
    Path("models").mkdir(parents=True, exist_ok=True)
    Path("reports").mkdir(parents=True, exist_ok=True)
    y=df["target_score"].astype(float)
    X=prepare_features(df)
    X_train,X_temp,y_train,y_temp=train_test_split(X,y,test_size=.30,random_state=42)
    X_val,X_test,y_val,y_test=train_test_split(X_temp,y_temp,test_size=.50,random_state=42)
    cat_cols = X.select_dtypes(
    include=["object", "str", "category"]
    ).columns.tolist()

    num_cols = X.select_dtypes(
        include=["number", "bool"]
    ).columns.tolist()
    prep=ColumnTransformer([
        ("cat",Pipeline([("imputer",SimpleImputer(strategy="most_frequent")),
                         ("onehot",OneHotEncoder(handle_unknown="ignore"))]),cat_cols),
        ("num",Pipeline([("imputer",SimpleImputer(strategy="median"))]),num_cols)
    ])
    model=Pipeline([("preprocess",prep),("ranker",ExtraTreesRegressor(
        n_estimators=60,max_depth=12, min_samples_leaf=10,max_features=.5,n_jobs=-1,random_state=42
    ))])
    model.fit(X_train,y_train)
    pred=model.predict(X_test)
    metrics={
        "test_rows":len(y_test),
        "mae":float(mean_absolute_error(y_test,pred)),
        "rmse":float(np.sqrt(mean_squared_error(y_test,pred))),
        "r2":float(r2_score(y_test,pred)),
        "ndcg_at_10_global":ndcg_at_k(y_test.to_numpy(),pred,10),
        "validation_rows":len(y_val),
        "warning":"These metrics measure imitation of synthetic heuristic labels, not real-world user satisfaction."
    }
    Path(args.model_out).parent.mkdir(parents=True,exist_ok=True)
    joblib.dump(model,args.model_out)
    Path("models/model_metadata.json").write_text(json.dumps({
        "model_type":"ExtraTreesRegressor",
        "target":"synthetic heuristic outfit score",
        "feature_version":"1.0",
        "synthetic_training_data":True,
        "training_rows":len(X_train)
    },indent=2))
    
    reports_dir = Path("reports")
    reports_dir.mkdir(parents=True, exist_ok=True)

    (reports_dir / "evaluation.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8"
    )
    # Global permutation-like impurity importances after preprocessing.
    names=model.named_steps["preprocess"].get_feature_names_out()
    imps=model.named_steps["ranker"].feature_importances_
    pd.DataFrame({"feature":names,"importance":imps}).sort_values("importance",ascending=False).to_csv("reports/feature_importance.csv",index=False)
    print(json.dumps(metrics,indent=2))
    print(f"Saved model: {args.model_out}")
if __name__=="__main__": main()
