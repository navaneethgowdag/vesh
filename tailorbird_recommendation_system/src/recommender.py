import joblib
import pandas as pd
from .features import prepare_features

class OutfitRanker:
    def __init__(self, model_path="models/recommendation_model.joblib"):
        self.model=joblib.load(model_path)

    def rank_candidates(self, candidates, context):
        rows=[]
        for idx,c in enumerate(candidates):
            row={}
            for role in ("top","bottom","footwear"):
                item=c.get(role) or {}
                for key in ("article_type","season","color","pattern"):
                    row[f"{role}_{key}"]=item.get(key,"Unknown")
                row[f"{role}_usage"]="|".join(item.get("usage",[]) or [])
            outer=c.get("outerwear")
            for key in ("article_type","season","color","pattern"):
                row[f"outerwear_{key}"]=(outer or {}).get(key,"None" if key=="article_type" or key=="color" else "Unknown")
            row["outerwear_usage"]="|".join((outer or {}).get("usage",[]) or [])
            row["has_outerwear"]=int(outer is not None)
            for key in ("occasion","season","weather","preferred_style","comfort_preference"):
                row[key]=context.get(key,"Unknown")
            rows.append(row)
        frame=pd.DataFrame(rows)
        X=prepare_features(frame)
        scores=self.model.predict(X)
        result=[]
        for i,(candidate,score) in enumerate(zip(candidates,scores)):
            result.append({"candidate_index":i,"predicted_score":float(score),"candidate":candidate})
        return sorted(result,key=lambda x:x["predicted_score"],reverse=True)
