#!/usr/bin/env python3
"""Validate row counts, exact class coverage, legacy schema and split integrity."""
import argparse, json
from pathlib import Path
import pandas as pd

def main():
 p=argparse.ArgumentParser(); p.add_argument('--data-dir',default='data/generated'); p.add_argument('--source-dir',default='data/source'); p.add_argument('--report',default='data/reports/validation_report.json'); a=p.parse_args()
 d=Path(a.data_dir); s=Path(a.source_dir)
 users=pd.read_csv(d/'users.csv.gz'); products=pd.read_csv(d/'products.csv.gz'); mappings=json.loads((s/'class_mappings.json').read_text()); expected=set(mappings['articleType']['classes']); allowed_master=set(mappings['masterCategory']['classes']); allowed_sub=set(mappings['subCategory']['classes'])
 source_cols=set(pd.read_csv(s/'synthetic_outfit_preferences.csv',nrows=0).columns)
 report={'users':len(users),'unique_users':int(users.synthetic_user_id.nunique()),'product_catalogue_rows':len(products),'article_type_classes_expected':len(expected),'article_type_classes_in_catalogue':int(products.article_type.nunique()),'missing_article_types':sorted(expected-set(products.article_type)),'master_categories_outside_source_vocab':sorted(set(products.master_category)-allowed_master),'subcategories_outside_source_vocab':sorted(set(products.sub_category)-allowed_sub),'datasets':{},'checks':{}}
 for name in ['outfit_interactions.csv.gz','product_interactions.csv.gz','complement_interactions.csv.gz']:
  df=pd.read_csv(d/name); report['datasets'][name]={'rows':len(df),'unique_users':int(df.synthetic_user_id.nunique()),'split_rows':df.split.value_counts().to_dict(),'article_types_present_in_task':int(df.article_type.nunique()) if 'article_type' in df else None}
  if name.startswith('outfit'):
   report['legacy_outfit_columns_expected']=len(source_cols); report['legacy_outfit_columns_present']=len(source_cols & set(df.columns)); report['legacy_outfit_columns_missing']=sorted(source_cols-set(df.columns))
  session_check=True
  if 'recommendation_session_id' in df.columns:
   sg=df.groupby('recommendation_session_id')
   session_check=bool((sg.size()==5).all() and (sg.synthetic_user_id.nunique()==1).all() and (sg.target_occasion.nunique()==1).all())
   if name.startswith('complement'): session_check=session_check and bool((sg.outfit_id.nunique()==1).all())
  report['datasets'][name]['five_candidate_sessions_valid']=session_check
  sets={k:set(df.loc[df.split==k,'synthetic_user_id']) for k in ['train','validation','test']}
  report['datasets'][name]['split_user_counts']={k:len(v) for k,v in sets.items()}
  report['datasets'][name]['splits_disjoint']=not(bool(sets['train']&sets['validation'] or sets['train']&sets['test'] or sets['validation']&sets['test']))
 report['checks']={
  'exact_20000_users':len(users)==20000 and users.synthetic_user_id.nunique()==20000,
  'all_142_article_types_catalogued':len(expected)==142 and set(products.article_type)==expected,
  'master_and_subcategories_use_source_vocab':set(products.master_category)<=allowed_master and set(products.sub_category)<=allowed_sub,
  'all_142_article_types_in_product_interactions':set(pd.read_csv(d/'product_interactions.csv.gz',usecols=['article_type']).article_type)==expected,
  'exact_500000_interactions':sum(x['rows'] for x in report['datasets'].values())==500000,
  'legacy_55_column_schema_preserved':report.get('legacy_outfit_columns_present',0)==55,
  'all_splits_user_disjoint':all(x['splits_disjoint'] for x in report['datasets'].values()),
  'five_candidate_sessions_valid':all(x['five_candidate_sessions_valid'] for x in report['datasets'].values()),
  'complement_candidates_are_eligible_roles':set(pd.read_csv(d/'complement_interactions.csv.gz',usecols=['recommendation_role']).recommendation_role)<= {'accessory_complement','personal_care'}
 }
 report['passed']=all(report['checks'].values())
 Path(a.report).parent.mkdir(parents=True,exist_ok=True); Path(a.report).write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
 if not report['passed']: raise SystemExit(2)
if __name__=='__main__': main()
