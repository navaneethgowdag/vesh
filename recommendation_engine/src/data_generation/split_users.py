#!/usr/bin/env python3
"""Apply one reproducible, shared user-disjoint 80/10/10 split using chunks."""
import argparse, json, os
from pathlib import Path
import numpy as np, pandas as pd

def main():
 p=argparse.ArgumentParser(); p.add_argument('--data-dir',default='data/generated'); p.add_argument('--seed',type=int,default=20261125); p.add_argument('--chunksize',type=int,default=50000); a=p.parse_args()
 d=Path(a.data_dir); users=pd.read_csv(d/'users.csv.gz'); ids=users.synthetic_user_id.to_numpy().copy(); rng=np.random.default_rng(a.seed); rng.shuffle(ids)
 n=len(ids); ntr=int(n*.8); nva=int(n*.1); mapping={u:('train' if i<ntr else 'validation' if i<ntr+nva else 'test') for i,u in enumerate(ids)}
 users['split']=users.synthetic_user_id.map(mapping); users.to_csv(d/'users.csv.gz',index=False,compression='gzip')
 report={'seed':a.seed,'users':n,'counts':{s:sum(v==s for v in mapping.values()) for s in ('train','validation','test')},'user_disjoint':True,'datasets':{}}
 for name in ['outfit_interactions.csv.gz','product_interactions.csv.gz','complement_interactions.csv.gz']:
  src=d/name; tmp=d/(name+'.tmp'); first=True; rows=0; counts={'train':0,'validation':0,'test':0}; seen=set()
  for chunk in pd.read_csv(src,chunksize=a.chunksize):
   chunk['split']=chunk.synthetic_user_id.map(mapping)
   if chunk['split'].isna().any(): raise ValueError(f'Unassigned users in {name}')
   counts.update({k:counts[k]+int(v) for k,v in chunk['split'].value_counts().to_dict().items()})
   rows+=len(chunk); seen.update(chunk.synthetic_user_id.unique())
   chunk.to_csv(tmp,index=False,compression='gzip',mode='wt' if first else 'at',header=first); first=False
  os.replace(tmp,src)
  report['datasets'][name]={'rows':rows,'split_rows':counts,'unique_users':len(seen)}
 (Path('data/reports')/'split_report.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
if __name__=='__main__': main()
