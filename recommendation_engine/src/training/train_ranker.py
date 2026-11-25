#!/usr/bin/env python3
"""Train one TailorBird ranker with user-disjoint train/test data."""
import argparse, json
from pathlib import Path
from datetime import datetime, timezone
import joblib, numpy as np, pandas as pd, sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, ndcg_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

PROFILE_CAT=['occupation','student_campus_dress','professional_industry','professional_dress_code','professional_work_mode','freelancer_field','freelancer_meeting_frequency','general_routine_style','weekly_routine_profile','selected_styles','disliked_styles','preferred_colors','disliked_colors','selected_fits','comfort_vs_appearance','simple_vs_experimental','selected_occasions','budget_tier','shopping_philosophy','preferred_categories','familiar_vs_new','repeat_frequency','variety_preference']
PROFILE_NUM=['comfort_priority']
CONFIG={
 'outfit':{'file':'outfit_interactions.csv.gz','target':'synthetic_preference_score','cat':PROFILE_CAT+['target_occasion','top_article_type','top_colour','bottom_article_type','bottom_colour','footwear_article_type','footwear_colour','top_style_tag','bottom_style_tag','footwear_style_tag','outfit_style','outfit_fit'],'num':['target_formality','outfit_formality','color_harmony_score','fit_match','style_match_score','color_preference_affinity','occasion_score','comfort_match']},
 'product':{'file':'product_interactions.csv.gz','target':'synthetic_preference_score','cat':PROFILE_CAT+['article_type','recommendation_role','product_colour','product_style_tag','target_occasion'],'num':['product_price','style_preference_match','colour_preference_match','category_preference_match','budget_match','novelty_match','usage_match']},
 'complement':{'file':'complement_interactions.csv.gz','target':'synthetic_compatibility_score','cat':PROFILE_CAT+['outfit_article_types','outfit_style','outfit_colours','article_type','recommendation_role','target_occasion'],'num':['colour_compatibility','style_compatibility','occasion_compatibility','formality_compatibility','season_compatibility','category_role_compatibility','user_preference_affinity']}}

def main():
 p=argparse.ArgumentParser(); p.add_argument('--kind',choices=CONFIG,required=True); p.add_argument('--data-dir',default='data/generated'); p.add_argument('--out-dir',default='models'); p.add_argument('--seed',type=int,default=42); p.add_argument('--max-iter',type=int,default=160); p.add_argument('--max-rows',type=int,default=0); a=p.parse_args()
 c=CONFIG[a.kind]; path=Path(a.data_dir)/c['file']; df=pd.read_csv(path)
 if a.max_rows:
  rng=np.random.default_rng(a.seed); keep=[]
  for _,part in df.groupby('split'):
   if 'recommendation_session_id' in part.columns:
    sessions=part.recommendation_session_id.unique(); take=max(1,min(len(sessions),int(np.ceil(a.max_rows/5)))); chosen=rng.choice(sessions,size=take,replace=False); keep.append(part[part.recommendation_session_id.isin(chosen)])
   else: keep.append(part.sample(min(len(part),a.max_rows),random_state=a.seed))
  df=pd.concat(keep,ignore_index=True)
 target=c['target']; cats=[x for x in c['cat'] if x in df.columns]; nums=[x for x in c['num'] if x in df.columns]; features=cats+nums
 required={'synthetic_user_id','split',target}; missing=required-set(df.columns)
 if missing: raise ValueError(f'Missing columns: {sorted(missing)}')
 train=df[df.split=='train']; validation=df[df.split=='validation']; test=df[df.split=='test']
 assert set(train.synthetic_user_id).isdisjoint(set(validation.synthetic_user_id))
 assert set(train.synthetic_user_id).isdisjoint(set(test.synthetic_user_id))
 assert set(validation.synthetic_user_id).isdisjoint(set(test.synthetic_user_id))
 Xtr=train[features].copy(); Xva=validation[features].copy(); Xte=test[features].copy(); ytr=train[target].astype(float); yva=validation[target].astype(float); yte=test[target].astype(float)
 for col in cats:
  Xtr[col]=Xtr[col].fillna('__MISSING__').astype(str); Xva[col]=Xva[col].fillna('__MISSING__').astype(str); Xte[col]=Xte[col].fillna('__MISSING__').astype(str)
 for col in nums:
  Xtr[col]=pd.to_numeric(Xtr[col],errors='coerce'); Xva[col]=pd.to_numeric(Xva[col],errors='coerce'); Xte[col]=pd.to_numeric(Xte[col],errors='coerce')
 prep=ColumnTransformer([('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),('encode',OrdinalEncoder(handle_unknown='use_encoded_value',unknown_value=-1))]),cats),('num',Pipeline([('impute',SimpleImputer(strategy='median'))]),nums)],remainder='drop',sparse_threshold=0)
 estimator=HistGradientBoostingRegressor(max_iter=a.max_iter,max_leaf_nodes=24,learning_rate=.07,l2_regularization=1.5,random_state=a.seed)
 model=Pipeline([('preprocessor',prep),('model',estimator)]); model.fit(Xtr,ytr); pred_val=np.clip(model.predict(Xva),0,1); pred=np.clip(model.predict(Xte),0,1)
 metrics={'validation':{'mae':float(mean_absolute_error(yva,pred_val)),'rmse':float(np.sqrt(mean_squared_error(yva,pred_val))),'r2':float(r2_score(yva,pred_val))},'test':{'mae':float(mean_absolute_error(yte,pred)),'rmse':float(np.sqrt(mean_squared_error(yte,pred))),'r2':float(r2_score(yte,pred))}}
 # Ranking metrics grouped by five-candidate recommendation session on the held-out test partition.
 rel_col='relevance_label'
 if rel_col in test.columns:
  ndcg5=[]; ndcg10=[]; recall5=[]; recall10=[]; hits5=[]
  group_col='recommendation_session_id' if 'recommendation_session_id' in test.columns else 'synthetic_user_id'
  tmp=pd.DataFrame({'group':test[group_col].to_numpy(),'rel':test[rel_col].to_numpy(),'pred':pred})
  for _,g in tmp.groupby('group'):
   if len(g)<2: continue
   yrel=g.rel.to_numpy(dtype=float); yscore=g.pred.to_numpy(dtype=float)
   order=np.argsort(-yscore); relevant=int(np.sum(yrel>=3))
   for k,arr in [(5,ndcg5),(10,ndcg10)]:
    kk=min(k,len(g)); arr.append(float(ndcg_score(yrel.reshape(1,-1),yscore.reshape(1,-1),k=kk)))
   top5=order[:min(5,len(g))]; top10=order[:min(10,len(g))]
   recall5.append(float(np.sum(yrel[top5]>=3)/relevant) if relevant else 0.0)
   recall10.append(float(np.sum(yrel[top10]>=3)/relevant) if relevant else 0.0)
   hits5.append(float(np.any(yrel[top5]>=3)))
  metrics.update({'ndcg_at_5':float(np.mean(ndcg5)) if ndcg5 else None,'ndcg_at_10':float(np.mean(ndcg10)) if ndcg10 else None,'recall_at_5':float(np.mean(recall5)) if recall5 else None,'recall_at_10':float(np.mean(recall10)) if recall10 else None,'hit_rate_at_5':float(np.mean(hits5)) if hits5 else None,'ranking_group':group_col,'relevance_threshold':3})
 outdir=Path(a.out_dir); outdir.mkdir(parents=True,exist_ok=True); outfile=outdir/f'tailorbird_{a.kind}_ranker.joblib'
 bundle={'model':model,'model_name':f'TailorBird {a.kind.title()} Ranker','model_version':'1.0.0','ranker_kind':a.kind,'target':target,'features':features,'categorical_features':cats,'numerical_features':nums,'metrics':metrics,'train_rows':len(train),'validation_rows':len(validation),'test_rows':len(test),'train_users':int(train.synthetic_user_id.nunique()),'validation_users':int(validation.synthetic_user_id.nunique()),'test_users':int(test.synthetic_user_id.nunique()),'dataset':path.name,'trained_at':datetime.now(timezone.utc).isoformat(),'sklearn_version':sklearn.__version__,'label_provenance':'synthetic heuristic labels; not observed user behaviour','split_policy':'shared user-disjoint 80/10/10 split; train rows used for fitting, validation for model selection, test held out; ranking metrics grouped by recommendation_session_id'}
 joblib.dump(bundle,outfile,compress=3); meta={k:v for k,v in bundle.items() if k!='model'}; outfile.with_suffix('.json').write_text(json.dumps(meta,indent=2))
 print(json.dumps({'model':str(outfile),'metrics':metrics,'features':len(features),'train_rows':len(train),'validation_rows':len(validation),'test_rows':len(test),'train_users':bundle['train_users'],'validation_users':bundle['validation_users'],'test_users':bundle['test_users']},indent=2))
if __name__=='__main__': main()
